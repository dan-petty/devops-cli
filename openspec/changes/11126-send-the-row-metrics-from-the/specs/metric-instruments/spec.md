## ADDED Requirements

### Requirement: The row pod counters are declared instruments

`INSTRUMENTS` SHALL declare the counters `devops_cli_service_jobs_total`, `devops_cli_service_stage_jobs_total`, `devops_cli_service_fix_checks_jobs_total` and `devops_cli_service_implement_jobs_total`, `_failures_total`, `_repair_rounds_total` and `_tokens_total` with unit `1`. The writer of each SHALL send it over OTLP and SHALL NOT write it to `GLOBAL_METRICS`.

#### Scenario: The stage counter

- **WHEN** the row `stage` counts the result `created` of a stage Job of `example/app`
- **THEN** the OTLP export holds `devops_cli_service_stage_jobs_total` at 1 with `repo="example/app"`, `result="created"` and `class="none"`, and `GLOBAL_METRICS` holds no series of that name

#### Scenario: The fix-checks counter

- **WHEN** the row `watch` counts an ended fix-checks Job of `example/app` with the result `planned`
- **THEN** the OTLP export holds `devops_cli_service_fix_checks_jobs_total` at 1 with `repo="example/app"` and `result="planned"`

#### Scenario: The four implement counters

- **WHEN** the row `implement` records an implement Job that failed with the class `plan_defect` after 1 repair round and 1,200 tokens
- **THEN** the OTLP export holds the Jobs counter at 1 with `repo`, `item_class`, `size_bucket` and `result="failed"`, the failures counter at 1 with `repo` and `class="plan_defect"`, and the repair rounds counter at 1 and the tokens counter at 1,200 with `repo` and `item_class`

### Requirement: The row pod gauges are declared instruments

`INSTRUMENTS` SHALL declare the gauges `devops_cli_service_job_suspended`, `devops_cli_service_job_retry_after_seconds`, `devops_cli_service_implement_consecutive_failures` and `devops_cli_service_webhook_delivery_failures` with unit `1`. The writer of each SHALL send it with `emit` and SHALL NOT write it to `GLOBAL_METRICS`.

#### Scenario: The two gauges of the ledger

- **WHEN** the ledger records that the row `implement` of `example/app` failed its limit of rounds with the class `provider` and waits 900 seconds
- **THEN** the OTLP export holds `devops_cli_service_job_suspended` at 1 and `devops_cli_service_job_retry_after_seconds` at 900, each with `repo`, `row` and `class`

#### Scenario: The count of consecutive failures

- **WHEN** the row `implement` records the third stop in a row of `example/app` with the class `plan_defect`
- **THEN** the OTLP export holds `devops_cli_service_implement_consecutive_failures` at 3 with that `repo` and `class`

#### Scenario: The failed deliveries of the metrics pod

- **WHEN** the metrics row of `example/app` finds 2 unresolved failed deliveries with the code 403
- **THEN** the OTLP export holds `devops_cli_service_webhook_delivery_failures` at 2 with `repo="example/app"` and `code="403"`

### Requirement: A pod sends a zero sample of the label set that it counts

In a cluster pod, the writer of a row pod counter SHALL send a zero sample of the label set that it is about to count with `prime_counter`, right before the count, so that `increase()` sees the first count. It SHALL send no zero sample of another label set. A process that runs on a workstation SHALL send the count only.

#### Scenario: The zero sample comes before the count

- **WHEN** a cluster pod runs the row `stage` of `example/app` and the row ends with `success`
- **THEN** the OTLP export gives a point of 0 and then a point of 1 of `devops_cli_service_jobs_total`, both with the same labels

#### Scenario: A label set that the pod does not count

- **WHEN** a cluster pod runs only the row `stage` of `example/app`, and the row ends with `success`
- **THEN** the OTLP export holds one series of `devops_cli_service_jobs_total`

#### Scenario: A workstation

- **WHEN** a process with no `KUBERNETES_SERVICE_HOST` counts the same row
- **THEN** the OTLP export gives no point of 0

#### Scenario: The first count of a new pod

- **WHEN** `promtool test rules` evaluates the counter of a sweep pod whose series starts with 0 and then has 1
- **THEN** `increase()` over 1 hour is above 0

### Requirement: A new row pod sends the reset of a gauge

A row pod SHALL send the reset of a gauge that an earlier pod set, with no memory of that pod. The failure ledger SHALL read the class of the old entry from `valkey-roadmap` before the entry changes or goes, and SHALL send 0 for that class.

#### Scenario: A suspended row succeeds in a later pod

- **WHEN** one `FailureLedger` suspends the row `refine` of `example/app` with the class `spend_limit`, and a second `FailureLedger` with empty memory records a success of that row in the same store
- **THEN** the second ledger sends 0 for `devops_cli_service_job_suspended` and `devops_cli_service_job_retry_after_seconds` with the class `spend_limit`

#### Scenario: A suspended row fails with another class in a later pod

- **WHEN** a second `FailureLedger` with empty memory records a failure of that row with the class `provider`
- **THEN** it sends 0 with the class `spend_limit`, and it sends the gauges of the class `provider`

### Requirement: A row pod module writes only a declared series

A test SHALL fail when a module below `src/devops_cli/roadmap/` or `src/devops_cli/github/` writes a series to `GLOBAL_METRICS` that `SERVICE_SERIES_NAMES` does not hold. `SERVICE_SERIES_NAMES` SHALL hold 8 names, and the code of the Service process SHALL have a write of each one.

#### Scenario: A row pod module writes an undeclared series

- **WHEN** the guard of `tests/telemetry/test_row_pod_series.py` reads a sample module that writes a gauge which `SERVICE_SERIES_NAMES` does not hold
- **THEN** the guard gives a message with the file, the line and the name of the series

#### Scenario: The series that a row pod and the Service write

- **WHEN** the guard reads the writes of `shared_state.py` and `job_launcher.py`
- **THEN** it finds `devops_cli_service_budget_holds_total`, `devops_cli_service_budget_limit_requests`, `devops_cli_service_budget_spent_requests` and `devops_cli_service_job_create_refused`, and it gives no message for them

#### Scenario: The names of the Service

- **WHEN** a test reads `SERVICE_SERIES_NAMES`
- **THEN** it holds none of the 11 row pod series, and the guard finds a write of each of its 8 names in the code of the Service process
