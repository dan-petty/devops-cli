# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit, CLI-scope, and dashboard/promtool tests for `x-litellm-spend-logs-metadata`, `repo_scope` across the four job commands, and the Gateway Spend by Repository panel (`tests/ai/client/test_gateway_caller_headers.py`, `tests/grafana/test_grafana_dashboards.py`, `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`).
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/ai/client/test_gateway_caller_headers.py tests/grafana/test_grafana_dashboards.py tests/prometheus/test_dashboard_queries.py`
- [x] 1.2 Implement `x-litellm-spend-logs-metadata` in `gateway_caller_headers` / `apply_gateway_caller_headers`, wrap the four job commands in `repo_scope`, update `pipeline_dashboard.py` validator, and add `"Gateway Spend by Repository"` to `k8s/devops/dashboards/roadmap-pipeline.json`.
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/ai/client/test_gateway_caller_headers.py tests/grafana/test_grafana_dashboards.py tests/prometheus/test_dashboard_queries.py tests/commands/`

## 2. Documents

- [x] 2.1 Document `x-litellm-spend-logs-metadata` and series ceiling in `k8s/README.md` and run `uv run devops docs check` and `make lint`.
  - Kind: documents.
  - Verification: `$ unset VIRTUAL_ENV && uv run devops docs check && make lint`

## Workflow follow-up

Pending a person: one day after the cluster runs a release holding this change, an agent verifies `count(litellm_spend_metric_total) < 2000` and `sum by (repo) (increase(litellm_spend_metric_total[1d]))` against the gateway `/metrics` (`SECURITY.md#agent-steps`). Review the diff in tuicr (`tuicr -r origin/main..HEAD`).
