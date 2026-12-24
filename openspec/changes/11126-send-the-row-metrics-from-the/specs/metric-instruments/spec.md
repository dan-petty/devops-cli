## ADDED Requirements

### Requirement: The row pod Service counters are declared instruments

The counters that a roadmap row pod counts SHALL be counters of `INSTRUMENTS` with unit `1`, and
each writer SHALL send its counter with `emit` instead of writing `GLOBAL_METRICS`.

#### Scenario: The stage counter

- **WHEN** the stage row of `example/app` counts the result `submitted` of the class `none`
- **THEN** `INSTRUMENTS` declares the counter `devops_cli_service_stage_jobs_total` with the labels
  `repo`, `result` and `class`, and the row sends it with `emit`, while no series of
  `GLOBAL_METRICS` grows for it

#### Scenario: The fix-checks counter

- **WHEN** the row `fix_checks` of `example/app` counts an ended Job with the result `planned`
- **THEN** `emit` sends `devops_cli_service_fix_checks_jobs_total` with the labels `repo` and
  `result`, and the prime of the sweep pod holds each `repo` and `result` at zero before it

#### Scenario: The four implement counters

- **WHEN** the row `implement` of `example/app` ends an implement Job of the class `plan_defect`
  with the size bucket `m` and the result `error`, and the round reports one failure, one repair
  round and 1200 tokens
- **THEN** `emit` sends `devops_cli_service_implement_jobs_total` with `repo`, `item_class`,
  `size_bucket` and `result`, `devops_cli_service_implement_failures_total` with `repo` and
  `class`, and `devops_cli_service_implement_repair_rounds_total` and
  `devops_cli_service_implement_tokens_total` with `repo` and `item_class`

#### Scenario: The job counter

- **WHEN** a sweep pod runs the row `metrics` for `example/app` and the row ends with `success`
- **THEN** `emit` sends `devops_cli_service_jobs_total` with the labels `repo`, `row`, `result`,
  `severity` and `class`, and the prime of the sweep pod holds each of the label sets of
  `_SERVICE_JOB_SERIES` at zero before the first count

#### Scenario: The names leave the Service list

- **WHEN** a test reads `SERVICE_SERIES_NAMES`
- **THEN** the names `devops_cli_service_jobs_total`, `devops_cli_service_stage_jobs_total`,
  `devops_cli_service_fix_checks_jobs_total`, `devops_cli_service_implement_jobs_total`,
  `devops_cli_service_implement_failures_total`,
  `devops_cli_service_implement_repair_rounds_total` and
  `devops_cli_service_implement_tokens_total` are absent from it

### Requirement: The row pod gauges are declared instruments

The gauges that a roadmap row pod sets SHALL be gauges of `INSTRUMENTS` with unit `1`, and each
writer SHALL send its gauge with `emit` instead of writing `GLOBAL_METRICS`.

#### Scenario: The two gauges of the ledger

- **WHEN** a row pod records that the row `implement` of `example/app` is suspended with the class
  `provider` and a retry wait of 900 seconds
- **THEN** `INSTRUMENTS` declares `devops_cli_service_job_suspended` with the labels `repo`, `row`
  and `class` and `devops_cli_service_job_retry_after_seconds` with `repo` and `row`, and `emit`
  sends them with 1 and 900

#### Scenario: The count of consecutive failures

- **WHEN** the row `implement` of `example/app` reads 3 consecutive failures of the class
  `plan_defect`
- **THEN** `emit` sends `devops_cli_service_implement_consecutive_failures` with 3 for that
  repository and class

#### Scenario: The failed deliveries of the metrics pod

- **WHEN** the metrics row of `example/app` finds 2 unresolved failed App deliveries of the code
  `403`
- **THEN** `emit` sends `devops_cli_service_webhook_delivery_failures` with 2 for that repository
  and code, and the same read that finds none sends 0 for the code that the last read set

#### Scenario: The names leave the Service list

- **WHEN** a test reads `SERVICE_SERIES_NAMES`
- **THEN** the names `devops_cli_service_job_suspended`,
  `devops_cli_service_job_retry_after_seconds`,
  `devops_cli_service_implement_consecutive_failures` and
  `devops_cli_service_webhook_delivery_failures` are absent from it

### Requirement: A row pod primes the bounded label sets of its counters

A row pod SHALL prime each bounded label set of the counter that its row counts with
`prime_counter` before the first `emit` of that counter, for the repositories that the pod runs
rows for. A count that follows the zero sample of its label set SHALL count in `increase()`.

#### Scenario: The first count of a stage row is kept

- **WHEN** `promtool test rules` evaluates `devops_cli_service_stage_jobs_total` of a sweep pod
  that primes `repo="example/app"`, `result="submitted"`, `class="none"` at 0 and then sends 1
- **THEN** `sum(increase(devops_cli_service_stage_jobs_total{job="roadmap-sweep"}[1h]))` is above 0

#### Scenario: A pod that primes each repository it runs

- **WHEN** `devops roadmap sweep` runs the rows of the repositories `example/app` and
  `example/tools` without `--repo`
- **THEN** the primes of the job counter name both repositories, and `repo` holds no other value

#### Scenario: The label sets of each counter

- **WHEN** a sweep pod runs the rows `stage`, `fix_checks` and `implement` for `example/app`
- **THEN** the primes hold each `result` and `class` of `_STAGE_JOB_SERIES` for the stage counter,
  each `result` of `_FIX_CHECKS_JOB_ACTIONS` and `FixChecksResult` for the fix-checks counter,
  each `item_class` of `CONST_BRANCH_TYPES`, `size_bucket` of `SIZE_BUCKETS` and `result` for the
  implement Jobs counter, each `class` of `FailureClass` for the failure counter, and each
  `item_class` for the repair rounds and tokens counters

### Requirement: A row pod writes only declared instruments or Service series

A test SHALL fail when a module that runs in a row pod writes a series to `GLOBAL_METRICS` whose
name is not in `SERVICE_SERIES_NAMES`, and each name of `SERVICE_SERIES_NAMES` SHALL have a writer
in the Service process. `SERVICE_SERIES_NAMES` SHALL hold 8 names.

#### Scenario: A row pod writes a series that no instrument declares

- **WHEN** the guard test `tests/telemetry/test_row_pod_series.py` reads a module of the row pods
  that calls `GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_IMPLEMENT_TOKENS, ...)`
- **THEN** the test fails and names the file, the line and the series

#### Scenario: The 4 series that the Service also writes

- **WHEN** the guard test reads `job_launcher.refusal_noted` and `shared_state.RequestWindows`, and
  the writes of the Service process
- **THEN** the test passes for `devops_cli_service_job_create_refused`,
  `devops_cli_service_budget_holds_total`, `devops_cli_service_budget_limit_requests` and
  `devops_cli_service_budget_spent_requests`, because each is in `SERVICE_SERIES_NAMES` and the
  Service writes it

#### Scenario: Each name of the Service list has a Service writer

- **WHEN** the guard test walks the 8 names that `SERVICE_SERIES_NAMES` holds
- **THEN** each name is written by a module of the Service process
