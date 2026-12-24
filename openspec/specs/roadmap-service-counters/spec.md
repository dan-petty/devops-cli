# roadmap-service-counters Specification

## Purpose
The label sets of the counters of the roadmap Service, which the Service creates at zero when it starts, the labels that these counters carry, and the alerts that read them.

## Requirements

### Requirement: The Service starts the trigger counter at zero
The Service SHALL create each bounded label set of `devops_cli_service_triggers_total` at zero when it starts. The bounded label sets are: each repository of `service.repos` with each source `webhook` or `poll`.

#### Scenario: The trigger and chat counters exist at zero after start
- **WHEN** the Service starts with the repositories `example/app` and `example/tools`
- **THEN** the trigger counter exists at 0 for each repository with the sources `webhook` and `poll`

### Requirement: The Service starts the budget hold counter at zero
The Service SHALL create the one series of `devops_cli_service_budget_holds_total` at zero when it starts.

#### Scenario: The budget hold counter exists at zero after start
- **WHEN** the Service starts
- **THEN** the budget hold counter exists at 0 with no label

### Requirement: The job counter carries the row of the job
The pod that runs a row SHALL add 1 to `devops_cli_service_jobs_total` with the labels `repo`, `row`, `result`, `severity` and `class` for each row that ends, and for each repository of a metrics run. It SHALL NOT count a batch as one job, and it SHALL send no label `lane`. The label `result` SHALL be `success`, `error`, `stopped` or `held`. A row that a stop ends SHALL count under `stopped`, and not under `error`.

#### Scenario: A row that succeeds
- **WHEN** `run_metrics_sweep` collects the metrics of `example/app` with no error and no warning
- **THEN** the job counter for `repo` `example/app`, `row` `metrics`, `result` `success`, `severity` `ok` and `class` `none` grows by 1

#### Scenario: Two rows of one batch
- **WHEN** one round of `NO_MODEL_ROWS` runs the rows `watch` and `implement`, and both fail
- **THEN** the job counter for each row with `result` `error` grows by 1, and no series counts the batch

#### Scenario: A row that the stop of the Service ends
- **WHEN** a stop ends the row `implement` of `NO_MODEL_ROWS`
- **THEN** the job counter of that row with `result` `stopped` grows by 1, and the counter with `result` `error` does not change

#### Scenario: One repository of a metrics run fails
- **WHEN** `run_metrics_sweep` collects the metrics of `example/app`, which raises `GitNetworkError`, and then of `example/tools`
- **THEN** the job counter of the row `metrics` grows by 1 for `example/app` with `result` `error`, `severity` `handled_error` and `class` `network`, and by 1 for `example/tools` with `result` `success`

### Requirement: A query gives the true total over a pod change
A query of `sum(increase(devops_cli_service_implement_failures_total[1h] anchored))` SHALL give the counts of all pods in the window, including the counts of a pod that started during the window, and no extrapolated value.

#### Scenario: A new pod adds its counts
- **WHEN** `promtool test rules` evaluates the failure counter of a pod that counted 3 and of a new pod that counted 2 after a zero sample at its start
- **THEN** the sum of `increase()` over the `anchored` window is 5

#### Scenario: Two short pods
- **WHEN** `promtool test rules` evaluates the failure counter of two sweep pods that each send 0 and then 1
- **THEN** the sum of `increase()` over the `anchored` window is 2

### Requirement: The devops-cli dashboard charts the series of the Service
The dashboard `k8s/devops/dashboards/devops-cli.json` SHALL have the row "Roadmap Service". The panels of the row SHALL read each `devops_cli_service_*` series that `src/devops_cli/config/constants.py` names.

#### Scenario: Each series has a panel
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** each `CONST_SERVICE_METRIC_*` series is in a query of the row

#### Scenario: The budget panel shows the spend beside the limit
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` validates panel "Service GitHub Budget"
- **THEN** it has one query for `devops_cli_service_budget_spent_requests` and one for `devops_cli_service_budget_limit_requests`

### Requirement: A status read fails its own row
The `NO_MODEL_ROWS` due-table group SHALL read the GitHub status page in the row `github_status` and the Cloudflare status page in the row `cloudflare_status`. The row `metrics` SHALL read the project metrics only. A row SHALL catch no error of its read, and each row SHALL have its own entry in `schedule.json`, in the record of failed rounds and in the label `row`. A failed read SHALL NOT change the result, the stamp or the suspension of another row.

#### Scenario: One status read fails
- **WHEN** the GitHub status page does not answer and the Cloudflare status page answers in the same round
- **THEN** the job counter of the row `github_status` with `result` `error` grows by 1, the rows `metrics` and `cloudflare_status` count `success` and write their stamp to `schedule.json`, and `github_status` writes none

#### Scenario: A status page answers with text that is no status
- **WHEN** the Cloudflare status page answers with a body that is no JSON
- **THEN** the row `cloudflare_status` ends with a `ServiceStatusError` and no other row fails

#### Scenario: A status read fails the limit of rounds
- **WHEN** the Cloudflare status page does not answer in `service.max_failed_rounds` rounds in a row on the same input
- **THEN** the record of failed rounds holds one entry, for `cloudflare_status`, the gauge `devops_cli_service_job_suspended` is 1 for that row only, and a restart loads the entry

#### Scenario: The metrics row fails to collect
- **WHEN** the collection of the project metrics raises
- **THEN** the row `metrics` ends with that error and reads no status page

### Requirement: Count a closed roadmap item
The webhook router SHALL add 1 to `devops_cli_service_roadmap_items_closed_total` with the labels `repo` and `reason` for an `issues` `closed` delivery of an issue that holds a `priority/*` label.

#### Scenario: A roadmap item closes as completed
- **WHEN** a signed `issues` `closed` delivery carries an issue with the label `priority/p1-high` and `state_reason` `completed`
- **THEN** the counter has the value 1 with the `repo` of that repository and the `reason` `completed`

### Requirement: Skip a closed candidate
The router MUST NOT count a closed issue that holds no `priority/*` label.

#### Scenario: A candidate closes
- **WHEN** a signed `issues` `closed` delivery carries an issue whose labels hold no `priority/` prefix
- **THEN** no sample of `devops_cli_service_roadmap_items_closed_total` changes

### Requirement: Prime the counter at zero
The router SHALL create `devops_cli_service_roadmap_items_closed_total` at 0 for each managed repository and each reason when it builds its routes.

#### Scenario: The router starts for two repositories
- **WHEN** the webhook router is created for the managed repositories `o/a` and `o/b`
- **THEN** the counter has a 0 sample for each of `completed`, `not_planned`, `duplicate` and `unknown` on each repository

### Requirement: Count a delivery once
The router MUST count each delivery id at most once in its process.

#### Scenario: A delivery repeats
- **WHEN** the same `issues` `closed` delivery id reaches the router twice
- **THEN** the counter with that repository and reason is 1

### Requirement: Count a close with no reason
The router SHALL use the reason `unknown` when a closed roadmap item carries no `state_reason` or a value other than `completed`, `not_planned` or `duplicate`.

#### Scenario: A roadmap item closes with a null reason
- **WHEN** a signed `issues` `closed` delivery carries an issue with the label `priority/p1-high` and `state_reason` null
- **THEN** the counter has the value 1 with the `repo` of that repository and the `reason` `unknown`

### Requirement: Count a close by the App bot
The router SHALL count a closed roadmap item whose `sender.login` is the App bot.

#### Scenario: The jobs close a roadmap item
- **WHEN** a signed `issues` `closed` delivery carries a `priority/p1-high` issue and `sender.login` equal to the App bot
- **THEN** the counter has the value 1 with the `repo` of that repository and the reason of the issue

### Requirement: Panel for closed items
The dashboard `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL chart `devops_cli_service_roadmap_items_closed_total` by `repo` and `reason` in the row "Roadmap Service".

#### Scenario: The dashboard row queries the counter
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-service-telemetry.json` runs
- **THEN** the row "Roadmap Service" includes a `short` panel querying `devops_cli_service_roadmap_items_closed_total` with `job=~"$job"`, grouped by `repo` and `reason`, with zero lint errors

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

### Requirement: The Service waits one scrape interval after the drain
With a metrics port, the stop of the Service SHALL wait `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` after the drain and before the process exits, and SHALL NOT stop the metrics server. With no metrics port, the stop SHALL NOT wait.

#### Scenario: The stop waits one scrape interval
- **WHEN** a Service with a metrics port stops and its drain ends at once
- **THEN** its sleep records `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` after each worker thread ended, and the metrics server is not stopped before or after the wait

#### Scenario: No wait with no metrics port
- **WHEN** a Service with no metrics port stops
- **THEN** its sleep records no wait

#### Scenario: A rollout during a round
- **WHEN** a rollout of the Service starts while the webhook router takes deliveries, and an agent compares the delivery lines of the old pod in Loki with `sum by (pod) (devops_cli_service_webhook_deliveries_total)` of that pod
- **THEN** the counter of the old pod counts each delivery that it took

### Requirement: Prometheus scrapes the Service on its metrics port
The Service pod SHALL carry the annotation `prometheus.io/port` with the value of `CONST_SERVICE_METRICS_PORT` and a container port `metrics` on that port. The NetworkPolicy of the pod SHALL admit that port, and not port 8000, from namespace `monitoring`.

#### Scenario: The manifests of the scrape
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the check passes with the annotation `prometheus.io/port: "8001"`, the container port `metrics` and the ingress rule for TCP 8001 from `monitoring`

### Requirement: The job counter carries the failure class of an error
The counter `devops_cli_service_jobs_total` SHALL carry the label `class`. A job that ended in error SHALL count the value of its failure class, as `CLASS_BY_EXCEPTION` gives it for a `DevOpsCLIError`, and `ci_infra` for any other exception. A success, a stop and a hold SHALL count `none`. The zero sample of a label set SHALL carry the same class as its count.

#### Scenario: Network failure of a row
- **WHEN** The test `test_a_row_counts_its_severity_beside_its_result` in `tests/roadmap/test_roadmap_run_job_counts.py` runs a row that raises `GitNetworkError`
- **THEN** the row counts one job with result `error`, severity `handled_error` and class `network`

#### Scenario: Seeded label sets
- **WHEN** The test `test_a_row_sends_a_zero_sample_of_its_label_set` in `tests/telemetry/test_row_pod_series.py` reads the points of a row that ends with `success`
- **THEN** the point of 0 and the point of 1 hold `class`, and its value is `none`

### Requirement: The self-deliveries alert reads a counter that starts at zero with increase
The alert `RoadmapServiceSelfDeliveriesHigh` SHALL read its counter with `increase()` and no `offset` term, because the Service starts each label set at zero.

#### Scenario: A self-delivery burst on a new pod
- **WHEN** `promtool test rules` evaluates the self-delivery series of a pod that starts at 0 with 5 self deliveries for each write for 120 minutes
- **THEN** `RoadmapServiceSelfDeliveriesHigh` fires after 30 minutes

### Requirement: The Service starts only its own counters at zero
The Service SHALL start no counter at zero that a row pod counts. `prime_service_counters` SHALL take the repositories only, and SHALL create only the series of the trigger counter and the budget hold counter. The webhook router SHALL create each provider, declared event or `other`, and outcome of `devops_cli_service_webhook_deliveries_total` at zero.

#### Scenario: The start of the Service
- **WHEN** `prime_service_counters` runs for the repositories `example/app` and `example/tools` on an empty registry
- **THEN** the registry holds the 4 trigger series and the budget hold series at 0, and no other `devops_cli_service_` series

#### Scenario: The label repo of the trigger counter
- **WHEN** the Service starts with the repositories `example/app` and `example/tools`
- **THEN** every value of the label `repo` of the trigger counter is `example/app` or `example/tools`

#### Scenario: The webhook counter of each declared event
- **WHEN** the webhook router starts with a provider that declares the events `issues` and `push`
- **THEN** the webhook counter exists at 0 for each of the outcomes with the events `issues`, `push` and `other`

### Requirement: The SLO queries of the rows read the row pods
Each query of `roadmap/project_review/catalog.yaml` and `roadmap/project_review/sre_signals.py` that reads `devops_cli_service_jobs_total` or `devops_cli_service_stage_jobs_total` SHALL select `job=~"roadmap-sweep|roadmap-metrics"` and SHALL NOT select a container. The two queries of `k8s/devops/monitoring/slos/roadmap-service-rounds.yaml` SHALL select the same jobs.

#### Scenario: The queries of the review
- **WHEN** `uv run pytest tests/roadmap/project_review/test_review_catalog.py tests/roadmap/project_review/test_review_sre.py` reads each filled query of the two counters
- **THEN** each query selects the two jobs and holds no `container` matcher

#### Scenario: A failed row of a sweep pod
- **WHEN** `promtool test rules` evaluates the `sloth-slo-*-roadmap-service-rounds` groups with half of the runs of `job="roadmap-sweep"` in error
- **THEN** `RoadmapServiceRounds` fires for the repository and the row

#### Scenario: A failed row of a workstation
- **WHEN** `promtool test rules` evaluates the same groups with each run of `job="devops-cli"` in error
- **THEN** `RoadmapServiceRounds` stays quiet

### Requirement: A query reads a missing row pod series as zero
A row pod sends no series for a result that it did not count. The error query of the rounds SLO and the facts `prometheus.service_slo1` and `prometheus.service_rows_below_objective` SHALL count such a result as 0. `prometheus.implement_failures` SHALL be 0 when an implement Job ended in the window and none failed. `prometheus.implement_runner_jobs` SHALL be 0, and `prometheus.stage_jobs` SHALL have no rows, when the row that counts the Jobs ended in the window and counted none.

#### Scenario: A row with no failed run
- **WHEN** `promtool test rules` evaluates the `sloth-slo-*-roadmap-service-rounds` groups with successes of a row of `job="roadmap-sweep"` and no series with `result="error"`
- **THEN** `slo:sli_error:ratio_rate1h` of the row is 0

#### Scenario: A row with only failed runs
- **WHEN** `uv run pytest tests/roadmap/project_review/test_review_catalog.py` runs the two ratio facts over a row with errors and no series with `result="success"`
- **THEN** `prometheus.service_rows_below_objective` gives the row at 0, and `prometheus.service_slo1` is 0

#### Scenario: Implement Jobs and no failure
- **WHEN** `uv run pytest tests/roadmap/project_review/test_review_dispatch.py` reads `prometheus.implement_failures` from a Prometheus that holds the Job counter of the repository and no failure counter
- **THEN** the fact is `ok` with the value 0

#### Scenario: Rounds and no Job
- **WHEN** the same command reads the facts from a Prometheus that holds only the rounds of the rows `implement` and `stage`
- **THEN** `prometheus.implement_runner_jobs` is `ok` with the value 0, `prometheus.stage_jobs` is `ok` with no rows, and `prometheus.implement_failures` is `skipped`
