# roadmap-outcome-monitoring Specification

## Purpose

Expose roadmap plan/implement token efficiency, decision-point distributions, and decision fallback alerting in the Telemetry dashboard and Prometheus rules (#4868, #8466).

## Requirements

### Requirement: Roadmap outcome panels
The `Roadmap Job Success` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL hold these six panels and no other outcome or decision panel: `Outcomes: plan PRs per day by repository`, `Outcomes: tokens per plan PR`, `Outcomes: tokens per ready implement PR`, `Decisions: decisions per hour by point, resolver and band`, `Decisions: fallback share by point`, and `Decisions: rule and model agreement (7 d)`.

#### Scenario: Dashboard lint accepts the new panels
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** The lint exits 0 and reports no error for `roadmap-service-telemetry.json`.

#### Scenario: List the outcome and decision panels of the dashboard
- **WHEN** `git grep -o -E '"title": "(Outcomes|Decisions):[^"]*"' -- k8s/devops/dashboards/roadmap-service-telemetry.json` runs
- **THEN** it prints `Outcomes: plan PRs per day by repository`, `Outcomes: tokens per plan PR`, `Outcomes: tokens per ready implement PR`, `Decisions: decisions per hour by point, resolver and band`, `Decisions: fallback share by point`, and `Decisions: rule and model agreement (7 d)`, and no other line.

### Requirement: Prometheus fallback alert
The fallback-share alert SHALL be a Prometheus rule in group `roadmap-service-outcomes` of `serverFiles.devops_cli_alerting_rules.yml` in `k8s/devops/monitoring/prometheus-rules-values.yaml` that fires when the share of `devops_cli_decision_point_total` with resolver `fallback` is over 20% for 1 hour.

#### Scenario: The fallback rule fires at its threshold
- **WHEN** `promtool test rules tests/fixtures/prometheus_rules/roadmap_service_outcomes_tests.yaml` runs
- **THEN** promtool reports `RoadmapServiceDecisionFallbackHigh` firing for a 21% share and quiet for a 19% share.

### Requirement: Promtool case registration
Group `roadmap-service-outcomes` SHALL be listed with `tests/fixtures/prometheus_rules/roadmap_service_outcomes_tests.yaml` in `RULE_GROUP_TESTS` of `tests/prometheus/test_k8s_monitoring_alerting.py`.

#### Scenario: The alerting tests accept the new group
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** The test command exits 0 and reports no failed test.

### Requirement: Runbook entry
`RoadmapServiceDecisionFallbackHigh` SHALL have a row in the Alerting table of `k8s/README.md` and in the Roadmap service alert table of `docs/CLUSTER.md` naming its threshold, severity, and runbook action.

#### Scenario: The docs check accepts the alert rows
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs
- **THEN** The docs check exits 0 and reports no error.
