# roadmap-pipeline-dashboard Specification

## Purpose

Provides the Roadmap Pipeline Grafana dashboard (`k8s/devops/dashboards/roadmap-pipeline.json`) with panels for plans per day, time in a phase, implement success by class, repair rounds, and tokens per delivered item, plus validation and promtool fixture checks.

## Requirements

### Requirement: Dashboard is provisioned
The devops-cli dashboard kustomization SHALL render `roadmap-pipeline.json` into ConfigMap `grafana-devops-cli-dashboards` with label `grafana_dashboard: "1"`.

#### Scenario: The monitoring render holds the dashboard
- **WHEN** `uv run devops ci --check --only k8s` runs
- **THEN** ConfigMap `grafana-devops-cli-dashboards` holds `roadmap-pipeline.json` and label `grafana_dashboard: "1"`

### Requirement: A panel names only a declared metric
A check SHALL fail and name the query when a panel reads a `devops_cli_*` metric absent from both `INSTRUMENTS` and `CONST_SERVICE_METRIC_*` constants.

#### Scenario: A panel names a metric with no declaration
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py` validates a panel query with an undeclared `devops_cli_*` metric
- **THEN** validation fails and includes the text of that query

### Requirement: The dashboard holds the pipeline panels
`k8s/devops/dashboards/roadmap-pipeline.json` SHALL hold panels for plans per day (`devops_cli_roadmap_stage_total` with `result="staged"`), time in a phase (`devops_cli_roadmap_item_age_seconds`), implement success by class, repair rounds, and tokens per delivered item.

#### Scenario: A named panel is absent
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py` validates a pipeline dashboard missing a required panel query
- **THEN** validation fails and names the missing panel

### Requirement: Every panel filters by the job and repo variables
Every panel query on the pipeline dashboard SHALL filter the `job` variable and `repo` variable when grouping by repo or reading repository series.

#### Scenario: A panel misses a variable
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py` validates a panel query missing `$job` or `$repo`
- **THEN** validation fails and names the panel and missing variable

### Requirement: A snapshot gauge uses last_over_time
A panel reading a snapshot gauge on the pipeline dashboard SHALL wrap the gauge in `last_over_time` over at least `1h`.

#### Scenario: A gauge panel reads a bare selector
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py` validates a gauge query without a `>= 1h` `last_over_time` window
- **THEN** validation fails and names the panel and query

### Requirement: Panel values match the job record
`tests/prometheus/test_dashboard_queries.py` SHALL evaluate each pipeline panel query against fixture series matching a sample item job record.

#### Scenario: Fixture promtool evaluation passes
- **WHEN** `uv run devops ci test tests/prometheus/test_dashboard_queries.py` runs with `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`
- **THEN** all promtool expressions match expected job-record values
