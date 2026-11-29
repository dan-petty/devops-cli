# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/grafana/test_service_dashboard.py` covering `good_events`/`valid_events` queries, unchanged Traefik defaults, `sloth_spec` loading, and rejection of `sloth_spec` combined with `slo_target` or `slo_window_days`
  - Verification: `$ .venv/bin/pytest -q tests/grafana/test_service_dashboard.py`
- [x] 1.2 Implement `good_events`, `valid_events`, and `sloth_spec` in `src/devops_cli/grafana/service_specs.py`, `src/devops_cli/grafana/service_dashboard.py`, and `src/devops_cli/prometheus/slo_rules.py`
  - Verification: `$ .venv/bin/pytest -q tests/grafana/test_service_dashboard.py tests/grafana/test_service_specs.py tests/grafana/test_grafana_dashboards.py tests/prometheus/test_dashboard_queries.py`

## 2. Documents

- [x] 2.1 Update documentation or comments affected by `ServiceSpec` changes and verify CI gates pass
  - Verification: `$ DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,test-tree`
