# Delta Specification: product-monitoring-content

## ADDED Requirements

### Requirement: Project brain dashboard and Valkey series allowlist
`k8s/devops/dashboards/project-brain.json` SHALL define uid `devops-project-brain` (`Roadmap / Project Brain`) in ConfigMap `grafana-project-brain-dashboard`, pass Grafana lint and `tests/telemetry/test_telemetry_instruments.py` via `_PURE_DEVOPS_CLI_DASHBOARDS` and `_VALKEY_SERIES_DASHBOARDS`, and be linked from `k8s/devops/dashboards/roadmap-pipeline.json`.

#### Scenario: Dashboard lint, kustomize render, and instrument checks pass
- **WHEN** `kubectl kustomize k8s/devops/dashboards`, `devops grafana dashboards lint`, and `pytest tests/grafana/test_grafana_dashboards.py tests/telemetry/test_telemetry_instruments.py` run
- **THEN** All checks exit 0 with zero errors and render ConfigMap `grafana-project-brain-dashboard` containing `project-brain.json`

### Requirement: Project brain Prometheus alert group and runbook rows
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL include group `project-brain` with `BrainTaskLate`, `BrainTaskFailing`, `BrainValkeyFallback`, `BrainSyncLagHigh`, and `BrainUndurable`, verified by `tests/fixtures/prometheus_rules/project_brain_tests.yaml` and documented in `k8s/README.md`.

#### Scenario: Alert rules and runbook table validate cleanly
- **WHEN** `pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** All alerting table, case-budget, and promtool rule checks pass for all five project brain alerts
