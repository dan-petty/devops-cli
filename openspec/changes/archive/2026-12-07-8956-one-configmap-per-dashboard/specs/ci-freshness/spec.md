## MODIFIED Requirements

### Requirement: Grafana panel
The Grafana dashboard `k8s/devops/dashboards/devops-cli.json` MUST hold a panel that reads `devops_cli_dependencies_outdated` through `last_over_time` and groups it by `repository` and `manager`.

#### Scenario: Dashboard validator
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` and `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` run after the dashboard change.
- **THEN** Both commands pass, and the rendered `grafana-devops-cli-devops-cli` ConfigMap holds a panel whose PromQL query uses `last_over_time(devops_cli_dependencies_outdated` with `{job=~"$job"}` and `by (repository, manager)`.
