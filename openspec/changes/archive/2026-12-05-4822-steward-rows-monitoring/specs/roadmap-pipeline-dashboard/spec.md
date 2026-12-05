## ADDED Requirements

### Requirement: Steward row in the roadmap pipeline dashboard
The roadmap pipeline dashboard `k8s/devops/dashboards/roadmap-pipeline.json` SHALL hold a row `Steward Rows` with the panels `Steward Inbox by Kind`, `Steward Row Runs by Result`, `Steward Row Spend`, and `Steward Useful Share`, each reading a declared metric filtered by `$job`.

#### Scenario: The dashboard lint accepts the steward row
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` runs
- **THEN** the command exits 0 and reports no error for the four steward panels

### Requirement: Steward spend and resolve no-success alert rules
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define the group `roadmap-stewards` with `RoadmapStewardSpendDailyHigh` (24-hour resolve and split spend above 1 USD) and `RoadmapResolveNoSuccess` (resolve ran in 8 hours with no `result="success"`), each with `severity: warning` and `for: 0m`.

#### Scenario: Promtool alert tests pass
- **WHEN** `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` runs
- **THEN** spend above 1 USD fires while spend at or below 1 USD stays quiet, and resolve without success fires at 8h01m while remaining quiet when a success exists within 8h

### Requirement: Runbook entry for each steward alert
`k8s/README.md` SHALL list `RoadmapStewardSpendDailyHigh` and `RoadmapResolveNoSuccess` in the Alerting table with their fire condition, `for`, severity, and `Do this` step.

#### Scenario: Alerting table validation passes
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** both alerts are present and well-formed in `k8s/README.md`
