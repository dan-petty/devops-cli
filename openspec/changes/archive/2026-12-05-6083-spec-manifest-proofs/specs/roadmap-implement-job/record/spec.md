## MODIFIED Requirements

### Requirement: The metric labels are classes of the taxonomy
Each panel and alert rule of `k8s/` that reads `devops_cli_service_implement_failures_total` SHALL match the label `class` only with values of the taxonomy.

#### Scenario: A matcher with an unknown value
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` and `promtool check rules k8s/devops/monitoring/prometheus-rules-values.yaml` run
- **THEN** every `class` matcher on `devops_cli_service_implement_failures_total` uses only values of the failure taxonomy
