# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit tests in `tests/grafana/test_grafana_dashboards.py` covering all 5 query rules, collapsed rows, burn-rate recording rules, `k8s/README.md` documentation rule, and lint runtime.
  - Verification: `$ uv run devops ci test tests/grafana/test_grafana_dashboards.py tests/grafana/test_service_dashboard.py`
- [x] 1.2 Implement `CONST_GRAFANA_UNBOUNDED_LABELS`, collapsed-row flattening and rules 1–5 in `schema.py` and `linter.py`, and burn-rate recording rules in `service_dashboard.py`.
  - Verification: `$ uv run devops ci test tests/grafana/test_grafana_dashboards.py tests/grafana/test_service_dashboard.py tests/prometheus/test_dashboard_queries.py`

## 2. Dashboards and Documents

- [x] 2.1 Fix query windows, label matchers, and `byFrameRefID` override in `k8s/devops/dashboards/{ai-spend,devops-cli,project-metrics,roadmap-pipeline,roadmap-service-telemetry}.json`, update `tests/fixtures/dashboard_queries/`, and document the 5 rules and 10 labels in `k8s/README.md`.
  - Verification: `$ uv run devops ci --check --only format,lint,typecheck,docs,openspec,k8s,test-tree`
