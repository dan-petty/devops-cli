## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Spend by repository panel shows unscoped calls and states series limit
The `"Gateway Spend by Repository"` panel SHALL use `currencyUSD`, filter `repo=~"$repo"`, render `repo="None"` as `no repository`, and document the gateway series limit (`count(litellm_spend_metric_total) < 2000`).

#### Scenario: Promtool evaluates Gateway Spend by Repository
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs `promtool` against `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`
- **THEN** the panel outputs separate USD totals for each repository and `no repository` for `repo="None"`
