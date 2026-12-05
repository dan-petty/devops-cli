## MODIFIED Requirements

### Requirement: The dashboard shows the age of the oldest item in each state
The project dashboard SHALL hold the timeseries panel "Oldest Item Age by State" in the row of the items panels, with the unit `s`. Its queries SHALL be `max by (state) (last_over_time(devops_cli_roadmap_item_age_seconds[$__range]))` and `max(last_over_time(devops_cli_roadmap_claim_age_seconds[$__range]))`. The panel "Inbox Items by Kind" SHALL fill the right half of the same row.

#### Scenario: The queries of the panel
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/project-metrics.json` runs
- **THEN** panel "Oldest Item Age by State" uses those two declared queries with zero overlaps and zero lint errors

### Requirement: The dashboard shows the count of each inbox kind
The project dashboard SHALL hold the bar gauge panel "Inbox Items by Kind" in the right half of the row of the panel "Oldest Item Age by State", with unit `short` and query `sum by (kind) (last_over_time(devops_cli_roadmap_inbox_items[$__range]))`. The panel SHALL pass the dashboard lint of the repository.

#### Scenario: The panel query
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/project-metrics.json` runs
- **THEN** panel "Inbox Items by Kind" is a `bargauge` querying with legend `{{kind}}` and unit `short`, with no overlap and zero lint errors
