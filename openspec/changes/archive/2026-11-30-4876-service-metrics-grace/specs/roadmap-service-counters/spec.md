## ADDED Requirements

### Requirement: The Service serves its counters on a port of its own
`devops serve --service` SHALL serve the registry of `GLOBAL_METRICS` from a prometheus-client server on its `--host` and `CONST_SERVICE_METRICS_PORT`, which runs until the process exits. `create_service_app` with no metrics port SHALL start no metrics server.

#### Scenario: The metrics server starts with the Service
- **WHEN** a test enters the lifespan of `create_service_app(metrics_host="127.0.0.1", metrics_port=8001)` with an in-memory `start_metrics`
- **THEN** the fake records host `127.0.0.1`, port 8001 and the registry of `GLOBAL_METRICS`

#### Scenario: No metrics server by default
- **WHEN** a test enters the lifespan of `create_service_app()` with an in-memory `start_metrics`
- **THEN** the fake records no call

#### Scenario: The serve command passes the metrics port
- **WHEN** `devops serve --service --host ::1` runs with a fake server starter
- **THEN** the factory of the Service gets `metrics_host` `::1` and `metrics_port` `CONST_SERVICE_METRICS_PORT`, and the dry run lists the bind of that port

#### Scenario: The real start serves the registry
- **WHEN** `start_metrics_server` serves `GLOBAL_METRICS` on a loopback port that the test process binds
- **THEN** a GET of `/metrics` on that port answers 200 with the counters of the registry

### Requirement: The Service waits one scrape interval after the drain
With a metrics port, the stop of the Service SHALL wait `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` after the drain and before the process exits, and SHALL NOT stop the metrics server. With no metrics port, the stop SHALL NOT wait.

#### Scenario: The stop waits one scrape interval
- **WHEN** a Service with a metrics port stops and its drain ends at once
- **THEN** its sleep records `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` after each worker thread ended, and the metrics server is not stopped before or after the wait

#### Scenario: No wait with no metrics port
- **WHEN** a Service with no metrics port stops
- **THEN** its sleep records no wait

#### Scenario: A rollout during a round
- **WHEN** a rollout of the Service starts while a round of the `implement` row runs, and a person compares the reports of that round in Loki with `sum by (pod) (devops_cli_service_implement_jobs_total)` of the old pod
- **THEN** the counter of the old pod counts each report of that round

### Requirement: Prometheus scrapes the Service on its metrics port
The Service pod SHALL carry the annotation `prometheus.io/port` with the value of `CONST_SERVICE_METRICS_PORT` and a container port `metrics` on that port. The NetworkPolicy of the pod SHALL admit that port, and not port 8000, from namespace `monitoring`.

#### Scenario: The manifests of the scrape
- **WHEN** `uv run devops ci --check --only k8s` runs
- **THEN** the row passes with the annotation `prometheus.io/port: "8001"`, the container port `metrics` and the ingress rule for TCP 8001 from `monitoring`
