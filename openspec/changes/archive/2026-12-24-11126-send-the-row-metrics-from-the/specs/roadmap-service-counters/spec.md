## MODIFIED Requirements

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

### Requirement: The job counter carries the failure class of an error
The counter `devops_cli_service_jobs_total` SHALL carry the label `class`. A job that ended in error SHALL count the value of its failure class, as `CLASS_BY_EXCEPTION` gives it for a `DevOpsCLIError`, and `ci_infra` for any other exception. A success, a stop and a hold SHALL count `none`. The zero sample of a label set SHALL carry the same class as its count.

#### Scenario: Network failure of a row
- **WHEN** The test `test_a_row_counts_its_severity_beside_its_result` in `tests/roadmap/test_roadmap_run_job_counts.py` runs a row that raises `GitNetworkError`
- **THEN** the row counts one job with result `error`, severity `handled_error` and class `network`

#### Scenario: Seeded label sets
- **WHEN** The test `test_a_row_sends_a_zero_sample_of_its_label_set` in `tests/telemetry/test_row_pod_series.py` reads the points of a row that ends with `success`
- **THEN** the point of 0 and the point of 1 hold `class`, and its value is `none`

### Requirement: A query gives the true total over a pod change
A query of `sum(increase(devops_cli_service_implement_failures_total[1h] anchored))` SHALL give the counts of all pods in the window, including the counts of a pod that started during the window, and no extrapolated value.

#### Scenario: A new pod adds its counts
- **WHEN** `promtool test rules` evaluates the failure counter of a pod that counted 3 and of a new pod that counted 2 after a zero sample at its start
- **THEN** the sum of `increase()` over the `anchored` window is 5

#### Scenario: Two short pods
- **WHEN** `promtool test rules` evaluates the failure counter of two sweep pods that each send 0 and then 1
- **THEN** the sum of `increase()` over the `anchored` window is 2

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

## ADDED Requirements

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

## REMOVED Requirements

### Requirement: The Service starts each label set of its counters at zero
**Reason**: A row pod counts the implement failures and the jobs, and no process counts the job seconds (#11126). The scenarios of the failure counter are false for the Service.
**Migration**: None. The requirement "The Service starts only its own counters at zero" holds the counters that the Service counts, and `metric-instruments` holds the zero sample of a row pod.

### Requirement: The Service starts the implement Job counters at zero
**Reason**: A row pod counts the implement Jobs, repair rounds and tokens (#11126).
**Migration**: None. The row pod sends a zero sample of the label set that it counts (`metric-instruments`).

### Requirement: The job failure alert reads each row
**Reason**: The job counter has no label `lane` (#11126), so the alert cannot group on it.
**Migration**: None. The requirement "Failed jobs and a stalled sweep warn" of `roadmap-service-alerts` holds the join on `repo` and `row`.

### Requirement: The round failure counter counts a round that fails before its rows
**Reason**: The Service runs no round of a lane since #10978, and no process counts `devops_cli_service_round_failures_total` (#11126).
**Migration**: None. A sweep that fails before its rows stamps no success time, and `RoadmapSweepStalled` reads that time.

### Requirement: The rounds failing alert fires when a lane fails before any row runs
**Reason**: `RoadmapServiceRoundsFailing` reads the round failure counter, which goes (#11126).
**Migration**: None. `RoadmapSweepStalled` fires when a repository has no complete sweep.

### Requirement: The Service starts the identity refusal counter at zero
**Reason**: Only `RoundPause` writes `devops_cli_service_identity_refused_total`, and no module of `src/` calls its methods (#11126). The counter goes.
**Migration**: None.
