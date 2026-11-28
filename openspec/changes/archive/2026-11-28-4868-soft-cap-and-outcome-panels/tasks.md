# Tasks

## 1. Tests and Fixtures
- [x] 1.1 Add `tests/fixtures/prometheus_rules/roadmap_service_outcomes_tests.yaml`, register `roadmap-service-outcomes` in `RULE_GROUP_TESTS`, and add PromQL panel test cases in `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py`

## 2. Implementation and Docs
- [x] 2.1 Add outcome, token-per-PR, decision, extension, and rule/model agreement panels to `k8s/devops/dashboards/roadmap-service-telemetry.json`
- [x] 2.2 Add `roadmap-service-outcomes` rule group (`RoadmapServiceDecisionFallbackHigh`) to `k8s/devops/monitoring/prometheus-rules-values.yaml` and runbook rows in `k8s/README.md` and `docs/CLUSTER.md`
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards && uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py tests/telemetry/test_telemetry_instruments.py tests/grafana/test_grafana_dashboards.py && uv run devops ci --check --no-cache --only lint,format,typecheck,docs,k8s,test-tree`
