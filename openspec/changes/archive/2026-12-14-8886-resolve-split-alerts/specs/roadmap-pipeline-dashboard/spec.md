## MODIFIED Requirements

### Requirement: Steward row in the roadmap pipeline dashboard
The roadmap pipeline dashboard `k8s/devops/dashboards/roadmap-pipeline.json` SHALL hold a row `Steward Rows` with the panels `Steward Inbox by Kind`, `Steward Row Runs by Result`, `Steward Row Spend`, and `Steward Useful Share`. Panel id 10 `Steward row runs by result` SHALL read `argo_workflows_workflowtemplate_triggered_total{name=~"roadmap-resolve|roadmap-split"}` by `name` and `phase` without `$job` or `$repo` filters; the other three panels SHALL read declared `devops_cli_*` metrics filtered by `$job`.

#### Scenario: The dashboard lint accepts the steward row
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` runs
- **THEN** the command exits 0 and reports no error for the four steward panels

### Requirement: Steward spend and resolve no-success alert rules
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define the group `roadmap-stewards` with `RoadmapStewardSpendDailyHigh`, `RoadmapResolveNoSuccess` (8h on `argo_workflows_workflowtemplate_triggered_total`), `RoadmapSplitNoSuccess` (12h on `argo_workflows_workflowtemplate_triggered_total`), `RoadmapResolveUsefulShareLow`, and `RoadmapSplitUsefulShareLow` (< 0.5 over 14d with >= 20 items), each with `severity: warning` and `for: 0m`.

#### Scenario: Promtool alert tests pass
- **WHEN** `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` runs
- **THEN** spend above 1 USD fires, resolve/split no-success alerts fire on failed runs without Succeeded and stay quiet after a success, and useful-share alerts fire at 8/20 while staying quiet at 12/20 and 8/19

### Requirement: Runbook entry for each steward alert
`k8s/README.md` SHALL list `RoadmapStewardSpendDailyHigh`, `RoadmapResolveNoSuccess`, `RoadmapSplitNoSuccess`, `RoadmapResolveUsefulShareLow`, and `RoadmapSplitUsefulShareLow` in the Alerting table with `argo_workflows_workflowtemplate_triggered_total`, their fire condition, `for`, severity, and `Do this` step.

#### Scenario: Alerting table validation passes
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** all five alerts are present and well-formed in `k8s/README.md`
