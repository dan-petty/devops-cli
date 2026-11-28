# Design: #4868 Soft-cap and outcome panels with fallback alert

## Dashboard Panels
Panels are added below panel `id: 59` (`y: 83..91`) under the `Roadmap Job Success` row in `k8s/devops/dashboards/roadmap-service-telemetry.json`:
- Prometheus panels (`Plan PRs per day`, `Tokens per plan PR`, `Tokens per ready implement PR`, `Decisions by point, resolver and band`, `Decision fallback share`, `Extension decisions`) read OTLP/Service Prometheus counters and are verified by `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.
- Loki panels (`Outcomes of extended runs (7 d)`, `Agreement of rule and model (7 d)`) parse `roadmap job result:` and `decision ` JSON log lines where `rule_band` and `model_band` are both emitted.

## Alerting Rule and Runbook
Group `roadmap-service-outcomes` is added to `serverFiles.devops_cli_alerting_rules.yml` in `k8s/devops/monitoring/prometheus-rules-values.yaml` with `RoadmapServiceDecisionFallbackHigh` firing when fallback share of `devops_cli_decision_point_total{job=~"roadmap-service|roadmap-.+"}` exceeds `0.20` for `1h`.
