## MODIFIED Requirements

### Requirement: The Service serves its counters on a port of its own
`devops serve --service` SHALL serve the registry of `GLOBAL_METRICS` from a prometheus-client server on its `--host` and `CONST_SERVICE_METRICS_PORT`, which runs until the process exits, with the process, garbage collector and platform series of prometheus-client. `create_service_app` with no metrics port SHALL start no metrics server.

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

#### Scenario: The real start serves the process, garbage collector and platform series
- **WHEN** `start_metrics_server` serves a registry on a loopback port that the test process binds
- **THEN** a GET of `/metrics` on that port holds `process_open_fds`, `python_gc_collections_total` and `python_info`
