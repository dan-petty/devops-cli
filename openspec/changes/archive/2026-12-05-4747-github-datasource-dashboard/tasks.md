# Tasks

## 1. Behavior

- [x] 1.1 Add failing linter tests for `grafana-github-datasource` `queryType` validation and `Workflow_Runs` `timeFrom` cost bound in `tests/grafana/test_grafana_dashboards.py`.
  - Verification: `unset VIRTUAL_ENV && uv run pytest tests/grafana/test_grafana_dashboards.py -n 0 -k github_datasource`
- [x] 1.2 Add failing metrics collection tests for `workflow_runs=False` / `milestones=False` and `_run_metrics_adapter` skipping `/actions/runs` and `/milestones` in `tests/github/test_github_metrics.py` and `tests/roadmap/test_roadmap_run_metrics.py`.
  - Verification: `unset VIRTUAL_ENV && uv run pytest tests/github/test_github_metrics.py tests/roadmap/test_roadmap_run_metrics.py -n 0 -k "skip or removed or metrics"`
- [x] 1.3 Extend `Target` (`query_type`, `options`) and `Panel` (`time_from`) in `src/devops_cli/grafana/schema.py`, add `CONST_GRAFANA_GITHUB_DATASOURCE_TYPE`, and implement `grafana-github-datasource` validation in `src/devops_cli/grafana/linter.py`.
  - Verification: `unset VIRTUAL_ENV && uv run pytest tests/grafana/test_grafana_dashboards.py -n 0`
- [x] 1.4 Migrate panels 2, 3, 4, 5, 10, 11, 18 forks, `workflow`, `owner`, and `repository` variables in `k8s/devops/dashboards/project-metrics.json` and remove the four obsolete Prometheus gauges from code and promtool fixtures.
  - Verification: `unset VIRTUAL_ENV && uv run devops grafana dashboards lint k8s/devops/dashboards && uv run pytest tests/prometheus/test_dashboard_queries.py tests/telemetry/test_telemetry_instruments.py tests/github/test_github_metrics.py tests/roadmap/test_roadmap_run_metrics.py`

## 2. Documents

- [x] 2.1 Remove the four replaced gauges from `docs/TELEMETRY.md` and run `uv run devops docs check` and `make lint`.
  - Verification: `unset VIRTUAL_ENV && uv run devops docs check && make lint`
