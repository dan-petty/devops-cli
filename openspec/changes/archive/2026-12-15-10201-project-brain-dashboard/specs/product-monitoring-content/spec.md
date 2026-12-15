## ADDED Requirements

### Requirement: Project brain task-age stat uses range lookback
Panel `Task time since last start or success` (`id=2`) in `k8s/devops/dashboards/project-brain.json` SHALL wrap `devops_cli_brain_task_last_success_timestamp_seconds` in `last_over_time(...[$__range])` so scheduled `roadmap-brain` task ages stay populated between runs.

#### Scenario: Dashboard lint and live Prometheus lookup succeed
- **WHEN** `uv run devops grafana dashboards lint --live k8s/devops/dashboards/project-brain.json` and `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py tests/telemetry/test_telemetry_instruments.py` run
- **THEN** both commands exit 0 with zero errors and zero warnings for `project-brain.json`

### Requirement: Project brain audit logs pre-filter before JSON parsing
Panel `Brain audit logs` (`id=27`) in `k8s/devops/dashboards/project-brain.json` SHALL apply the Loki line filter `|= "devops_cli.roadmap.brain"` before `| json | logger="devops_cli.roadmap.brain"`.

#### Scenario: Dashboard lint and kustomize render pass with the pre-filtered Loki query
- **WHEN** `kubectl kustomize k8s/devops/dashboards` and `uv run devops grafana dashboards lint k8s/devops/dashboards/project-brain.json` run
- **THEN** both commands exit 0 with zero errors and render `project-brain.json` into ConfigMap `grafana-project-brain-dashboard`
