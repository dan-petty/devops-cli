# Tasks

## 1. Behavior

- [x] 1.1 Add `url` and `root_selector` to `Target` and add `_check_infinity_target` to the Grafana linter
  - Verification: `$ uv run pytest tests/grafana/test_grafana_infinity_targets.py`
- [x] 1.2 Add Infinity panels `917` and `918` to `roadmap-service-telemetry.json`
  - Verification: `$ uv run devops grafana dashboards lint`

## 2. Documents

- [x] 2.1 Verify dashboard lint and existing dashboard tests
  - Verification: `$ uv run pytest tests/grafana/test_grafana_dashboards.py tests/grafana/test_dashboard_queries.py`
