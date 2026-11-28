# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for Renovate report parsing, the four OTLP gauges, series budget, error handling, Grafana panel, and CI workflow removal
  - Verification: `$ uv run pytest tests/commands/test_ci_freshness.py`
- [x] 1.2 Implement `devops_cli.ci.renovate`, `devops ci freshness`, telemetry `INSTRUMENTS`, Grafana panel, PromQL query case, and remove `dependency-freshness` CI job
  - Verification: `$ uv run pytest tests/commands/test_ci_freshness.py tests/commands/test_ci_dry_run.py tests/telemetry/test_telemetry_instruments.py tests/grafana/test_grafana_dashboards.py tests/prometheus/test_dashboard_queries.py tests/invariants/test_workflow_contracts.py`

## 2. Documents

- [x] 2.1 Update ADR 0014 and regenerate telemetry and command docs
  - Verification: `$ uv run devops docs generate && uv run devops ci --check --no-cache --only lint,format,typecheck,docs,constructs,k8s,test-tree`
