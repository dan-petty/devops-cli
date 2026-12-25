# roadmap-pipeline-dashboard Specification

## Purpose

Provides the Roadmap Pipeline Grafana dashboard (`k8s/devops/dashboards/roadmap-pipeline.json`) with panels for plans per day, time in a phase, implement success by class, repair rounds, and tokens per delivered item, plus validation and promtool fixture checks.

## Requirements

### Requirement: Dashboard is provisioned
The devops-cli dashboard kustomization SHALL render `roadmap-pipeline.json` into ConfigMap `grafana-devops-cli-roadmap-pipeline` with label `grafana_dashboard: "1"`.

#### Scenario: The monitoring render holds the dashboard
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** ConfigMap `grafana-devops-cli-roadmap-pipeline` holds `roadmap-pipeline.json` and label `grafana_dashboard: "1"`

### Requirement: A panel names only a declared metric
A check SHALL fail and name the query when a panel reads a `devops_cli_*` metric absent from both `INSTRUMENTS` and `CONST_SERVICE_METRIC_*` constants.

#### Scenario: A panel names a metric with no declaration
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py` validates a panel query with an undeclared `devops_cli_*` metric
- **THEN** validation fails and includes the text of that query

### Requirement: The dashboard holds the pipeline panels
`k8s/devops/dashboards/roadmap-pipeline.json` SHALL hold panels for plans per day (`devops_cli_roadmap_stage_total` with `result="staged"`), time in a phase (`devops_cli_roadmap_item_age_seconds`), implement success by class, repair rounds, tokens per delivered item, and gateway spend by repository (`litellm_spend_metric_total` in USD).

#### Scenario: A named panel is absent
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py` validates a pipeline dashboard missing a required panel query
- **THEN** validation fails and names the missing panel

### Requirement: Every panel filters by the job and repo variables
Every panel query reading a `devops_cli_*` metric on the pipeline dashboard SHALL filter the `$job` variable, and every panel query grouping by `repo` or reading repository-scoped series SHALL filter the `$repo` variable.

#### Scenario: A panel misses a variable
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py` validates a `devops_cli_*` panel query missing `$job` or a repo-grouped query missing `$repo`
- **THEN** validation fails and names the panel and missing variable

### Requirement: A snapshot gauge uses last_over_time
A panel reading a snapshot gauge on the pipeline dashboard SHALL wrap the gauge in `last_over_time` over at least `1h`.

#### Scenario: A gauge panel reads a bare selector
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py` validates a gauge query without a `>= 1h` `last_over_time` window
- **THEN** validation fails and names the panel and query

### Requirement: Panel values match the job record
`tests/prometheus/test_dashboard_queries.py` SHALL evaluate each pipeline panel query against fixture series matching a sample item job record.

#### Scenario: Fixture promtool evaluation passes
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` runs with `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`
- **THEN** all promtool expressions match expected job-record values

### Requirement: Spend by repository panel shows unscoped calls and states series limit
The `"Gateway Spend by Repository"` panel SHALL use `currencyUSD`, filter `repo=~"$repo"`, render `repo="None"` as `no repository`, and document the gateway series limit (`count(litellm_spend_metric_total) < 2000`).

#### Scenario: Promtool evaluates Gateway Spend by Repository
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs `promtool` against `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`
- **THEN** the panel outputs separate USD totals for each repository and `no repository` for `repo="None"`

### Requirement: Steward row in the roadmap pipeline dashboard
`k8s/devops/dashboards/roadmap-pipeline.json` SHALL hold row `Steward Rows` with panels `Steward Inbox by Kind`, `Steward Row Runs by Result`, `Steward Row Spend`, and `Steward Useful Share`. Panel id 10 SHALL read `argo_workflows_workflowtemplate_triggered_total{name=~"roadmap-resolve|roadmap-split"}` by `name` and `phase` without `$job` or `$repo`; the other three SHALL read declared `devops_cli_*` metrics filtered by `$job`.

#### Scenario: The dashboard lint accepts the steward row
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` runs
- **THEN** the command exits 0 and reports no error for the four steward panels

### Requirement: Steward spend and resolve no-success alert rules
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define the group `roadmap-stewards` with `RoadmapStewardSpendDailyHigh`, `RoadmapResolveNoSuccess` (8h on `argo_workflows_workflowtemplate_triggered_total`), `RoadmapSplitNoSuccess` (12h on `argo_workflows_workflowtemplate_triggered_total`), `RoadmapResolveUsefulShareLow`, and `RoadmapSplitUsefulShareLow` (< 0.5 over 14d with >= 20 items), each with `severity: warning` and `for: 0m`.

#### Scenario: Promtool alert tests pass
- **WHEN** `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` runs
- **THEN** spend above 1 USD fires, resolve/split no-success alerts fire on failed runs without Succeeded and stay quiet after a success, and useful-share alerts fire at 8/20 while staying quiet at 12/20 and 8/19

### Requirement: Runbook entry for each steward alert
`k8s/README.md` SHALL list `RoadmapStewardSpendDailyHigh`, `RoadmapResolveNoSuccess`, `RoadmapSplitNoSuccess`, `RoadmapResolveUsefulShareLow`, and `RoadmapSplitUsefulShareLow` in the Alerting table with `argo_workflows_workflowtemplate_triggered_total`, their fire condition, `for`, severity, and `Do this` step.

#### Scenario: Alerting table validation passes
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** all five alerts are present and well-formed in `k8s/README.md`

### Requirement: SLO blocks of the pipeline SLOs
The roadmap pipeline dashboard `k8s/devops/dashboards/roadmap-pipeline.json` SHALL hold, before the row `Roadmap Pipeline`, one block for each of the SLOs `sloth_service="roadmap-service", sloth_slo="rounds"` and `sloth_service="runner-jobs", sloth_slo="duration"`. Each block SHALL have a row, the four SLO tiles, the burn-rate chart and the budget chart.

#### Scenario: The dashboard lint accepts the SLO blocks
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` runs
- **THEN** the command exits 0 and reports no error and no warning

### Requirement: SLO panels read recorded series and the worst row
Each query of an SLO block SHALL read only the `slo:*` series that the Sloth groups record, with the labels `sloth_service` and `sloth_slo`. The `rounds` queries SHALL filter by `$repo` and show the worst row.

#### Scenario: Promtool gives the expected values
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs `promtool` against `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`
- **THEN** the SLI, the budget left and the burn rates of both SLOs equal the expected values, the `rounds` values come from the worst row of the selected repository, and an hour that holds NaN adds no sample

#### Scenario: Each SLO series is a recorded name
- **WHEN** `uv run pytest tests/telemetry/test_telemetry_instruments.py` runs
- **THEN** each `slo:*` series that this dashboard reads is a name of `SLO_RECORD_NAMES`

### Requirement: The burn-rate chart has one page line for each window
The burn-rate chart SHALL draw the 1 h series against 13.44x and the 6 h series against 5.6x, with a y axis from 0 and the unit x.

#### Scenario: The chart holds its page lines
- **WHEN** a reader opens the panel `Rounds burn rate: 1 h and 6 h windows` or `Runner Jobs burn rate: 1 h and 6 h windows`
- **THEN** the targets with the constants 13.44 and 5.6 are the page lines, the target with the constant 1 is the budget pace, and the y axis starts at 0 with the unit x

### Requirement: Runner Jobs SLI and budget panels read the period record

The panels `Runner Jobs SLI: Jobs that end in time`, `Runner Jobs error budget: left over 28 days` and `Runner Jobs error budget: left over the rolling 28 days` SHALL read the error ratio of the period from `slo:sli_error:ratio_rate4w{sloth_service="runner-jobs", sloth_slo="duration"}`, so an hour with no ended runner Job does not add a good sample to the SLI.

#### Scenario: The period record differs from the 1-hour record

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` runs the runner Jobs case with `ratio_rate1h` 0.0625, `ratio_rate4w` 0.125 and an error budget of 0.25
- **THEN** the command exits 0, the SLI is 0.875, and the budget left of the tile and of the chart is 0.5

### Requirement: Resolve no-success alert counts a first run and first success
`RoadmapResolveNoSuccess` SHALL count a `roadmap-resolve` run series and a `roadmap-resolve` `Succeeded` series whose first sample in the last 8 hours is 1, in addition to each counter's 8-hour increase.

#### Scenario: First success in the window
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` with a `Succeeded` series whose first sample is 1 in the last 8 hours and no earlier sample, while failed runs occurred in the window
- **THEN** the `RoadmapResolveNoSuccess` alert is inactive

#### Scenario: First failed run in the window
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` with a `Failed` series whose first sample is 1 in the last 8 hours and no earlier sample, and no `Succeeded` series
- **THEN** the `RoadmapResolveNoSuccess` alert is active

### Requirement: Resolve no-success alert requires a run in the window
`RoadmapResolveNoSuccess` SHALL fire with severity `warning` when at least one `roadmap-resolve` run started in the last 8 hours and no run succeeded, and MUST NOT fire when no `roadmap-resolve` run started in the window.

#### Scenario: No run in the window
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` with no `roadmap-resolve` series in the last 8 hours
- **THEN** the `RoadmapResolveNoSuccess` alert is inactive

#### Scenario: Failed runs in the window
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` with one or more `roadmap-resolve` failed runs in the last 8 hours and no `Succeeded` series
- **THEN** the `RoadmapResolveNoSuccess` alert is active

### Requirement: Resolve no-success rule file passes kubeconform
The changed `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL pass the kubeconform check.

#### Scenario: Kubeconform check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** the kubeconform check passes for `k8s/devops/monitoring/prometheus-rules-values.yaml`

### Requirement: The repository variables list each managed repository
The variables `repo` and `insight_repo` of `k8s/devops/dashboards/roadmap-pipeline.json` SHALL read `devops_cli_roadmap_row_seconds` beside the stage and implement Job counters. The sweep pods send that series for each managed repository, and a repository with no Job in the range has no series of the two counters.

#### Scenario: A variable that reads only the Job counters
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py` reads a repository variable of a product dashboard that names a row pod counter and not `devops_cli_roadmap_row_seconds`
- **THEN** the test fails and names the dashboard and the variable
