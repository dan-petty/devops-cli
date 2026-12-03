## ADDED Requirements

### Requirement: A dashboard draws the syncs of Argo CD as annotations
`service_dashboard` SHALL write the Prometheus annotation query "Deploys" into `annotations.list`, with the expression `sum by (name) (increase(argocd_app_sync_total{phase="Succeeded", name=~"devops|llm"}[2m])) > 0`, the step `60s` and the title format `{{name}} sync`.

#### Scenario: The deploy query of a fixture spec
- **WHEN** the test builds the dashboard of a spec with no variables
- **THEN** `annotations.list` holds "Deploys" with this expression, step and title format, enabled on the data source `prometheus`.

#### Scenario: The deploy query of the dashboard of the devops CLI
- **WHEN** a person runs `jq '[.annotations.list[] | select(.builtIn != 1) | .expr]' k8s/devops/dashboards/devops-cli.json`
- **THEN** the output holds the deploy expression, and `uv run devops grafana dashboards lint k8s/devops/dashboards/` reports no new defect.

### Requirement: A dashboard draws the critical alerts as annotations
`service_dashboard` SHALL write the Prometheus annotation query "Incidents" into `annotations.list`, with the expression `ALERTS{alertstate="firing", severity="critical"}` and the title format `{{alertname}}`.

#### Scenario: The incident query of a fixture spec
- **WHEN** the test builds the dashboard of a spec with no variables
- **THEN** `annotations.list` holds "Incidents" with this expression and title format, enabled on the data source `prometheus`.

#### Scenario: A spec with variables
- **WHEN** the test builds the dashboard of a spec with variables
- **THEN** `annotations.list` holds the same two queries.
