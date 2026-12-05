# roadmap-pipeline-dashboard Specification

## Purpose

Provides the Roadmap Pipeline Grafana dashboard (`k8s/devops/dashboards/roadmap-pipeline.json`) with panels for plans per day, time in a phase, implement success by class, repair rounds, and tokens per delivered item, plus validation and promtool fixture checks.

## Requirements

### Requirement: Dashboard is provisioned
The devops-cli dashboard kustomization SHALL render `roadmap-pipeline.json` into ConfigMap `grafana-devops-cli-dashboards` with label `grafana_dashboard: "1"`.

#### Scenario: The monitoring render holds the dashboard
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** ConfigMap `grafana-devops-cli-dashboards` holds `roadmap-pipeline.json` and label `grafana_dashboard: "1"`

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
The roadmap pipeline dashboard `k8s/devops/dashboards/roadmap-pipeline.json` SHALL hold a row `Steward Rows` with the panels `Steward Inbox by Kind`, `Steward Row Runs by Result`, `Steward Row Spend`, and `Steward Useful Share`, each reading a declared metric filtered by `$job`.

#### Scenario: The dashboard lint accepts the steward row
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` runs
- **THEN** the command exits 0 and reports no error for the four steward panels

### Requirement: Steward spend and resolve no-success alert rules
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define the group `roadmap-stewards` with `RoadmapStewardSpendDailyHigh` (24-hour resolve and split spend above 1 USD) and `RoadmapResolveNoSuccess` (resolve ran in 8 hours with no `result="success"`), each with `severity: warning` and `for: 0m`.

#### Scenario: Promtool alert tests pass
- **WHEN** `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` runs
- **THEN** spend above 1 USD fires while spend at or below 1 USD stays quiet, and resolve without success fires at 8h01m while remaining quiet when a success exists within 8h

### Requirement: Runbook entry for each steward alert
`k8s/README.md` SHALL list `RoadmapStewardSpendDailyHigh` and `RoadmapResolveNoSuccess` in the Alerting table with their fire condition, `for`, severity, and `Do this` step.

#### Scenario: Alerting table validation passes
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** both alerts are present and well-formed in `k8s/README.md`
