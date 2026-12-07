## MODIFIED Requirements

### Requirement: Dashboard is provisioned
The devops-cli dashboard kustomization SHALL render `roadmap-pipeline.json` into ConfigMap `grafana-devops-cli-roadmap-pipeline` with label `grafana_dashboard: "1"`.

#### Scenario: The monitoring render holds the dashboard
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** ConfigMap `grafana-devops-cli-roadmap-pipeline` holds `roadmap-pipeline.json` and label `grafana_dashboard: "1"`
