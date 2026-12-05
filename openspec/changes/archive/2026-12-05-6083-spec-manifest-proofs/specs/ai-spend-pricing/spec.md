## MODIFIED Requirements

### Requirement: The hourly savings panels draw bars that follow the step
Local savings: USD per hour and Local savings by backend server: USD per hour SHALL draw bars of `increase(...[$__interval])` with a Min interval of `1h`, the bars by backend SHALL stack, and both panels SHALL follow the chart rules of the dashboards. Neither panel SHALL draw a rolling line.

#### Scenario: The hourly bars add up to the savings of the range
- **WHEN** promtool adds the 24 hourly bars of Local savings: USD per hour over fixture series worth $2 an hour
- **THEN** the bars add up to $48

#### Scenario: The panel settings
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/ai-spend.json` runs
- **THEN** Local savings: USD per hour and Local savings by backend server: USD per hour each have Min interval `1h`, draw style `bars`, and unit `currencyUSD`, the backend bars stack, and dashboard lint reports zero errors
