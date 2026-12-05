# Tasks

## 1. Behavior

- [x] 1.1 Update dashboard query and recording rule promtool fixtures and dashboard series test
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_dashboard_queries.py tests/prometheus/test_k8s_monitoring_alerting.py tests/grafana/test_grafana_dashboards.py`
- [x] 1.2 Point the timing panel in `k8s/devops/dashboards/roadmap-service-telemetry.json` at `devops_cli_roadmap_row_seconds`
  - Verification: `$ uv run devops ci --check --only k8s`

## 2. Documents

- [x] 2.1 Verify dashboard and documentation checks pass with no broken links
  - Verification: `$ uv run devops docs check`
