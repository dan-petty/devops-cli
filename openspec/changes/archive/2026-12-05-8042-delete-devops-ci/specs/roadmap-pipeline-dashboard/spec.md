## MODIFIED Requirements

### Requirement: Dashboard is provisioned
The devops-cli dashboard kustomization SHALL render `roadmap-pipeline.json` into ConfigMap `grafana-devops-cli-dashboards` with label `grafana_dashboard: "1"`.

#### Scenario: The monitoring render holds the dashboard
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** ConfigMap `grafana-devops-cli-dashboards` holds `roadmap-pipeline.json` and label `grafana_dashboard: "1"`

### Requirement: Panel values match the job record
`tests/prometheus/test_dashboard_queries.py` SHALL evaluate each pipeline panel query against fixture series matching a sample item job record.

#### Scenario: Fixture promtool evaluation passes
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` runs with `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`
- **THEN** all promtool expressions match expected job-record values
