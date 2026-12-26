## RENAMED Requirements

- FROM: `### Requirement: The devops-cli dashboard shows the alternatives check`
- TO: `### Requirement: The telemetry dashboard shows the alternatives check`

## MODIFIED Requirements

### Requirement: The telemetry dashboard shows the alternatives check
The row "Alternatives check" of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL show the unchecked items, the oldest check age, the mean searches per check and the count of checks. A gauge SHALL give, for each `repo`, the value of the pod that sent the last sample in the time range, because each sweep pod that ended leaves its own series in the range. The histogram SHALL be read through `increase`.

#### Scenario: The queries of the three panels
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` checks the row
- **THEN** the lint reports no error, the gauge panels are "Unchecked: unchecked items by repository" and "Age: oldest check age by repository", and the histogram panels read `histogram_avg` and `histogram_count` of `sum by (verdict) (increase(devops_cli_roadmap_alternatives_searches{job=~"$job"}[$__range]))`

#### Scenario: Three sweep pods send the gauges in the range
- **WHEN** promtool evaluates the two gauge panels over 6 h, after three pods in turn sent 9, 6 and 4 unchecked items of one repository, and the first and the third sent the ages 9000 s and 300 s
- **THEN** the panels give 4 items and 300 s for that repository
