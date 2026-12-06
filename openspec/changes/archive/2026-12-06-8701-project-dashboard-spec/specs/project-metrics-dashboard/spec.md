## MODIFIED Requirements

### Requirement: A gauge panel shows the latest value in the time range
Each gauge panel of the project dashboard, other than the upstream status panels, SHALL read `last_over_time(<metric>[1h])`, grouped by the labels of the panel, and SHALL add no `or vector(0)`, so a panel with no value in the time range shows no data instead of 0.

#### Scenario: The commits of each release
- **WHEN** the panel "Commits & Pull Requests per Release" reads the project gauges
- **THEN** its queries are `topk(10, sum by (release) (last_over_time(devops_cli_project_commits{job="$job",repo="$repo",release=~"$release"}[1h])))` and `topk(10, sum by (release) (last_over_time(devops_cli_project_prs{job="$job",repo="$repo",release=~"$release"}[1h])))`

### Requirement: The panels that read the items gauge group them by release
The panels "Items by Release" and "Items by state" SHALL group `devops_cli_project_items` only by labels that the gauge sends, with the `job`, `repo` and (for releases) `release` filters over `[1h]`. The description of each panel and of the instrument SHALL name the labels.

#### Scenario: A panel groups by a label that the gauge does not send
- **WHEN** a query of the project dashboard groups `devops_cli_project_items` by a label that is not `release`, `state`, `type` or `priority`
- **THEN** the dashboard invariant of `tests/test_telemetry_instruments.py` fails and names the query and the label

#### Scenario: The items of each release
- **WHEN** the panel "Items by Release" reads the items gauge
- **THEN** its query is `sum by (release, state) (last_over_time(devops_cli_project_items{job="$job",repo="$repo",release=~"$release"}[1h])) and on (release) topk(10, sum by (release) (last_over_time(devops_cli_project_commits{job="$job",repo="$repo",release=~"$release"}[1h])))`

#### Scenario: The items of each state
- **WHEN** the panel "Items by state" reads the items gauge
- **THEN** its queries read `sum by (state) (last_over_time(devops_cli_project_items{job="$job",repo="$repo"}[1h]))`

### Requirement: The dashboard shows the age of the oldest item in each state
The project dashboard SHALL hold the timeseries panel "Oldest Item Age by Phase" in the row of the items panels, with the unit `s`. Its queries SHALL read `max by (state, plan) (last_over_time(devops_cli_roadmap_item_age_seconds{job="$job",repo="$repo"}[1h]))`. The panel "Inbox Items by Kind" SHALL fill the right half of the same row.

#### Scenario: The queries of the panel
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/project-metrics.json` runs
- **THEN** panel "Oldest Item Age by Phase" uses `max by (state, plan) (last_over_time(devops_cli_roadmap_item_age_seconds{job="$job",repo="$repo"}[1h]))` with zero overlaps and zero lint errors

### Requirement: The dashboard shows the count of each inbox kind
The project dashboard SHALL hold the bar gauge panel "Inbox Items by Kind" in the right half of the row of the panel "Oldest Item Age by Phase", with unit `short` and query `sum by (kind) (last_over_time(devops_cli_roadmap_inbox_items{job="$job",repo="$repo"}[1h]))`. The panel SHALL pass the dashboard lint of the repository.

#### Scenario: The panel query
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/project-metrics.json` runs
- **THEN** panel "Inbox Items by Kind" is a `bargauge` querying `sum by (kind) (last_over_time(devops_cli_roadmap_inbox_items{job="$job",repo="$repo"}[1h]))` with legend `{{kind}}` and unit `short`, with no overlap and zero lint errors

## ADDED Requirements

### Requirement: The drift check fails on a mismatch
The docs consistency test SHALL fail when a panel title or concrete query in `openspec/specs/project-metrics-dashboard/spec.md` is absent from `k8s/devops/dashboards/project-metrics.json`.

#### Scenario: A missing panel query
- **WHEN** a test fixture removes a dashboard query or panel title that the spec names
- **THEN** `tests/docs/test_project_metrics_dashboard_spec.py` detects the mismatch and names the missing query or title
