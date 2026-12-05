# Tasks

## 1. Tests First

- [x] 1.1 Add failing promtool alert cases in `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml`, register `roadmap-stewards` in `tests/prometheus/test_k8s_monitoring_alerting.py`, and add dashboard panel cases in `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py tests/grafana/test_grafana_dashboards.py`

## 2. Dashboard, Alerts, Runbook, and Gate

- [x] 2.1 Add `Steward Rows` panels and `$job` query update in `k8s/devops/dashboards/roadmap-pipeline.json`
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json`
- [x] 2.2 Add `roadmap-stewards` rules in `k8s/devops/monitoring/prometheus-rules-values.yaml` and runbook rows in `k8s/README.md`
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py tests/grafana/test_grafana_dashboards.py`
- [x] 2.3 Archive `4822-steward-rows-monitoring`, check docs, and run `make lint`
  - Verification: `$ uv run devops openspec archive 4822-steward-rows-monitoring && uv run devops ci --check --only docs && make lint`
