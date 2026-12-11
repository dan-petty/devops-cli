## 1. Dashboard linter rules

- [x] 1.1 Write failing tests in `tests/grafana/test_grafana_dashboards.py` for Title Case panels/rows, allowed capitals, missing descriptions, row/upstream exemptions, and product dashboards
- [x] 1.2 Add `_check_panel_title` and `_check_panel_description` to `src/devops_cli/grafana/linter.py`

## 2. Product dashboards migration

- [x] 2.1 Rewrite Title Case panel and row titles across all seven dashboards under `k8s/devops/dashboards/` and update matching references in `src/devops_cli/grafana/pipeline_dashboard.py`, `tests/fixtures/dashboard_queries/*.yaml`, and `tests/grafana/test_grafana_dashboards.py`
