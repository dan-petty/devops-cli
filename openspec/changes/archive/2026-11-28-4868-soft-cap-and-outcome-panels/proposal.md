# Proposal: #4868

## Why
Stage tokens reached 70.3M in 7 days (about 2.6M per plan pull request), and the dashboard lacks panels showing plan PRs per day, tokens per plan and ready implement PR, decision points by resolver and band, extension outcomes, rule/model agreement, and decision fallback share, as well as an alert when the decision fallback share exceeds 20% for 1 hour.

## What Changes
- Add panels to the `Roadmap Job Success` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` for plan PRs per day, tokens per plan PR, tokens per ready implement PR, decisions by point/resolver/band, fallback share, extension decisions/outcomes, and rule/model agreement.
- Add PromQL cases to `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.
- Add alert group `roadmap-service-outcomes` (`RoadmapServiceDecisionFallbackHigh`) to `k8s/devops/monitoring/prometheus-rules-values.yaml`, unit tests in `tests/fixtures/prometheus_rules/roadmap_service_outcomes_tests.yaml` registered in `RULE_GROUP_TESTS` of `tests/prometheus/test_k8s_monitoring_alerting.py`, and `DECISION_POINT_TOTAL.name` to `SERVED_SERIES`.
- Document `RoadmapServiceDecisionFallbackHigh` in `k8s/README.md` and `docs/CLUSTER.md`.

## Capabilities
- `roadmap-outcome-monitoring`: Outcome, token-efficiency, and decision-point panels plus fallback-share alert and runbook rows.

## Impact
- `k8s/devops/dashboards/roadmap-service-telemetry.json`, `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`
- `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_outcomes_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`
- `k8s/README.md`, `docs/CLUSTER.md`

## Feasibility
Confirmed against `origin/main`: `Roadmap Job Success` row exists at `id: 55` in `k8s/devops/dashboards/roadmap-service-telemetry.json`; `devops_cli_roadmap_stage_total`, `devops_cli_ai_tokens_total`, `devops_cli_service_implement_tokens_total`, `devops_cli_decision_point_total`, and `devops_cli_roadmap_implement_extension_total` are emitted and documented; and `DecisionRecord.line()` emits `rule_band` and `model_band`.

## Existing Tool Considered
Uses Grafana dashboards as code and Prometheus/promtool rules already in use in the repository; no new dependency is introduced (~15k tokens).
