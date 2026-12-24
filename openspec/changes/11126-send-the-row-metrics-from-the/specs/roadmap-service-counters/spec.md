## MODIFIED Requirements

### Requirement: The Service starts each label set of its counters at zero

The Service SHALL create each bounded label set of the counters that it writes at zero when it
starts: each provider or `other`, declared event and outcome on
`devops_cli_service_webhook_deliveries_total`. It SHALL NOT start the counters that a row pod
counts; the row pod primes those (spec `metric-instruments`).

#### Scenario: The failure counter exists at zero after start

- **WHEN** the Service starts with the repositories `example/app` and `example/tools`
- **THEN** `GLOBAL_METRICS` holds no zero series of `devops_cli_service_implement_failures_total`,
  which the row pod primes, and holds the zero series of `devops_cli_service_webhook_deliveries_total`

#### Scenario: The label repo holds only configured repositories

- **WHEN** `uv run pytest tests/server/test_counter_series.py` runs `prime_service_counters` for the
  repositories `example/app` and `example/tools`
- **THEN** every value of the label `repo` of `devops_cli_service_webhook_deliveries_total` and of
  `devops_cli_service_triggers_total` is `example/app` or `example/tools`, and no series of the
  moved counters exists

#### Scenario: The webhook counter exists at zero for each declared event

- **WHEN** the Service starts with a provider that declares the events `issues` and `push`
- **THEN** the webhook counter exists at 0 for each of the outcomes with the events `issues`, `push` and `other`

#### Scenario: The prime of the Service takes no lanes

- **WHEN** `prime_service_counters` is called at the start of the Service
- **THEN** it takes no `lanes` argument, and it starts no series with a `lane` label

### Requirement: The job counter carries the row of the job

The row pod that ends a row SHALL add 1 to `devops_cli_service_jobs_total` with the labels `repo`,
`row`, `result`, `severity` and `class`, sent with `emit`. No caller SHALL pass a lane and no
series SHALL carry a `lane` label. It SHALL NOT count a batch as one job, and `result` SHALL be
`success`, `error`, `stopped` or `held`.

#### Scenario: A row that succeeds

- **WHEN** a sweep pod runs the row `metrics` for `example/app` and the row succeeds
- **THEN** `emit` sends `devops_cli_service_jobs_total` with `repo="example/app"`,
  `row="metrics"`, `result="success"`, `severity="none"` and `class="none"`, with no `lane` label

#### Scenario: Two rows of one batch

- **WHEN** one round of `NO_MODEL_ROWS` runs the rows `metrics` and `implement`, and both fail
- **THEN** the job counter for each row with `result` `error` grows by 1, and no series counts the batch

#### Scenario: A row that the stop of the Service ends

- **WHEN** a stop of the row pod ends the row `implement` of `NO_MODEL_ROWS`
- **THEN** the job counter of that row with `result` `stopped` grows by 1, and the counter with `result` `error` does not change

#### Scenario: A sweep that gives no lane

- **WHEN** `run_due_jobs` runs a row with no `lane` argument
- **THEN** the row counts its job, and `_count_job` takes no lane

### Requirement: The job failure alert reads each row

`RoadmapServiceJobsFailing` SHALL read
`repo_row:devops_cli_service_jobs_total:increase1h`, which SHALL sum
`devops_cli_service_jobs_total{job=~"roadmap-sweep|roadmap-metrics"}` by `repo`, `row` and
`result`, and SHALL group and join on `repo` and `row`.

#### Scenario: A row fails while another row of its lane succeeds

- **WHEN** `promtool test rules` evaluates the recorded series of `example/app`, row `implement`
  failing in each round and row `metrics` succeeding
- **THEN** `RoadmapServiceJobsFailing` fires with the labels `repo` `example/app` and `row`
  `implement`

#### Scenario: The series of the sweep pods

- **WHEN** `promtool test rules` evaluates `devops_cli_service_jobs_total{job="roadmap-sweep"}` of
  one repository and row with `result="error"` that grows and no success
- **THEN** `repo_row:devops_cli_service_jobs_total:increase1h` holds the count and
  `RoadmapServiceJobsFailing` fires after 30 minutes

#### Scenario: No recorded series carries a lane

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules`
- **THEN** each recorded series of the group `roadmap-service-recording` has no `lane` label

### Requirement: The job counter carries the failure class of an error

The counter `devops_cli_service_jobs_total` SHALL carry the label `class`. A row that ended in
error SHALL count the value of its failure class, as `CLASS_BY_EXCEPTION` gives it for a
`DevOpsCLIError`, and `ci_infra` for any other exception. A success, a stop and a hold SHALL count
`none`. The row pod SHALL prime each label set that these rules give at zero.

#### Scenario: Network failure of a row

- **WHEN** the test `test_a_row_counts_its_severity_beside_its_result` in `tests/telemetry/test_row_pod_series.py` runs a row that raises `GitNetworkError`
- **THEN** the row counts one job with result `error`, severity `handled_error` and class `network`

#### Scenario: Seeded label sets

- **WHEN** the test `test_jobs_total_primed_for_each_row` in `tests/telemetry/test_row_pod_series.py` reads the prime of the sweep pod for the row `metrics`
- **THEN** each label set holds `class`, and a success holds `none`

### Requirement: The devops-cli dashboard charts the series of the Service

The dashboard `k8s/devops/dashboards/devops-cli.json` SHALL have the row "Roadmap Service". Each
panel of the row SHALL read a `devops_cli_service_*` series that
`src/devops_cli/config/constants.py` names, with the job of the pods that send it, and SHALL group
by no `lane`.

#### Scenario: Each series has a panel

- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** each `CONST_SERVICE_METRIC_*` series is in a query of the row

#### Scenario: The budget panel shows the spend beside the limit

- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` validates panel "Service GitHub Budget"
- **THEN** it has one query for `devops_cli_service_budget_spent_requests` and one for `devops_cli_service_budget_limit_requests`

#### Scenario: The severity panel reads the row pods

- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` evaluates the panel
  "Severity: runs per hour by severity"
- **THEN** its query selects `job=~"roadmap-sweep|roadmap-metrics"` and carries no `lane`

## ADDED Requirements

### Requirement: The SLO queries of the rows read the row pods

Each query and each `base` of `src/devops_cli/roadmap/project_review/catalog.yaml` and each template
of `src/devops_cli/roadmap/project_review/sre_signals.py` that reads
`devops_cli_service_jobs_total`, `devops_cli_service_stage_jobs_total` or
`devops_cli_roadmap_row_seconds` SHALL select `job=~"roadmap-sweep|roadmap-metrics"` and SHALL NOT
select `container="service"`.

#### Scenario: The catalog queries name the row pods

- **WHEN** `uv run pytest tests/roadmap/project_review -q` runs over the filled query and the `base`
  of each fact that reads one of the three series
- **THEN** each query and each `base` selects `job=~"roadmap-sweep|roadmap-metrics"` and holds no
  `container` matcher

#### Scenario: The SRE templates name the row pods

- **WHEN** `uv run pytest tests/roadmap/project_review -q` runs over the latency, traffic, errors and
  saturation templates of `sre_signals.py`
- **THEN** each filled query selects `job=~"roadmap-sweep|roadmap-metrics"` and holds no `container`
  matcher

## REMOVED Requirements

### Requirement: The Service starts the implement Job counters at zero
**Reason**: The implement Job counters are declared instruments that the row pod sends (`#11126`), and the row pod primes their bounded label sets (spec `metric-instruments`). The Service counts none of them.
**Migration**: None. The label sets and their values stay the same, and the row pod creates the zero series.

### Requirement: The round failure counter counts a round that fails before its rows
**Reason**: The Service runs no round of a lane since `#10978` (closed as completed): no caller of `run_due_jobs` gives a lane and `run_scoped_update` has no caller in `src/`. `devops_cli_service_round_failures_total` is only started at zero, so no value reaches Prometheus (`#11126`).
**Migration**: None. The series and its zero sample go; a round that fails before its rows is visible in the log of the row pod.

### Requirement: The rounds failing alert fires when a lane fails before any row runs
**Reason**: The alert `RoadmapServiceRoundsFailing` reads `devops_cli_service_round_failures_total`, which has no writer that runs (`#11126`).
**Migration**: None. The rule is removed from the group `roadmap-service` and from the row of `k8s/README.md` and `docs/CLUSTER.md`.

### Requirement: The Service starts the identity refusal counter at zero
**Reason**: `devops_cli_service_identity_refused_total` has its only writer in `RoundPause`, whose methods no module of `src/` calls, so the counter holds no value (`#11126`).
**Migration**: None. The series and the alert `RoadmapServiceIdentityRefused` go (spec `roadmap-service-alerts`).
