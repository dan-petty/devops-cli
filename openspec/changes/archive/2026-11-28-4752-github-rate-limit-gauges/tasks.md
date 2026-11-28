# Tasks

## 1. Rate-limit gauge behavior
- [x] 1.1 Add failing tests for session, gh, partial, headerless, refresh, and dashboard/doc checks
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/github/test_github_api_metrics.py tests/telemetry/test_telemetry_instruments.py`
- [x] 1.2 Declare the four gauges in `src/devops_cli/telemetry/instruments.py` and emit them in `rate_limiter.py` / `session_transport.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/github/test_github_api_metrics.py tests/github/test_github_rate_limiter.py`

## 2. Dashboard and documentation
- [x] 2.1 Add panel `GitHub rate limit: used and limit by resource` to `k8s/devops/dashboards/devops-cli.json`, add cases to `tests/fixtures/dashboard_queries/devops-cli.yaml`, and regenerate `docs/TELEMETRY.md`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci docs && UV_COMPILE_BYTECODE=0 uv run pytest tests/telemetry/test_telemetry_instruments.py tests/prometheus/test_dashboard_queries.py tests/grafana/test_grafana_dashboards.py`
