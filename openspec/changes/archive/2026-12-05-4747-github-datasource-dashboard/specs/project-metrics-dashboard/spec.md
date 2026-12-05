## MODIFIED Requirements

### Requirement: Only a counter name ends in `_total`
Each counter that devops-cli sends SHALL have a name that ends in `_total`, and no gauge or histogram SHALL.

#### Scenario: The project gauges
- **WHEN** devops-cli sends the project snapshot
- **THEN** the gauges are `devops_cli_project_commits`, `devops_cli_project_prs`, `devops_cli_project_items`, `devops_cli_project_traffic_views`, `devops_cli_project_traffic_views_uniques`, `devops_cli_project_traffic_clones`, `devops_cli_project_traffic_clones_uniques`, `devops_cli_project_traffic_referrers`, `devops_cli_project_traffic_paths` and `devops_cli_project_stars`

### Requirement: A report without traffic sends no traffic gauge
`emit_project_metrics_telemetry` SHALL send none of the six `devops_cli_project_traffic_*` gauges for a report whose `traffic_collected` is false, and SHALL still send `devops_cli_project_stars`.

#### Scenario: A round of the metrics row under the App
- **WHEN** the metrics row runs in a process that acts as the GitHub App, and GitHub, faked at the `gh` edge, refuses the traffic paths with 403 "Resource not accessible by integration"
- **THEN** the row sends no `devops_cli_project_traffic_*` point and sends `devops_cli_project_stars`

## ADDED Requirements

### Requirement: GitHub data source panels read releases, CI runs, and forks directly
Panels 2, 3, 4, and 5 SHALL query `Releases`, panels 10 and 11 SHALL query `Workflow_Runs` with `options.workflow` set to `$workflow` and `timeFrom` of 7 days or less, the `workflow` variable SHALL query `Workflows`, panel 18 SHALL query `Repositories` for forks alongside `devops_cli_project_stars`, and hidden `owner` and `repository` query variables SHALL derive from `$repo`.

#### Scenario: Dashboard lint and removed gauge grep
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs and `git grep` searches `src`, `k8s`, `docs`, `openspec/specs`, and `tests/fixtures/dashboard_queries` for the four removed metrics
- **THEN** dashboard lint exits 0 with 0 errors and `git grep` finds no match

### Requirement: Metrics collection flags skip workflow runs and milestones for the Service row
`collect_project_metrics_report` MUST accept `workflow_runs` and `milestones` flags defaulting to `True`, and `_run_metrics_adapter` MUST pass both as `False`.

#### Scenario: Service row skips unused GitHub reads while CLI keeps them
- **WHEN** `_run_metrics_adapter` runs and when `collect_project_metrics_report` is called with default flags
- **THEN** `_run_metrics_adapter` sends no request to `actions/runs` or `milestones`, and default `collect_project_metrics_report` calls request both
