# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for 28-day default window, `burn_rate_alerts`, `runbook_url`, and `devops grafana dashboards generate [--check]`.
  - Verification: `$ uv run pytest tests/grafana/test_service_dashboard.py -q`
- [x] 1.2 Promote `grafana-foundation-sdk`, update `ServiceSpec` and `service_dashboard.py`, and add `devops grafana dashboards generate`.
  - Verification: `$ uv run pytest tests/grafana/ tests/prometheus/test_dashboard_queries.py tests/invariants/ -q`
- [x] 1.3 Verify generated rules pass `promtool check rules` and changed lines meet `diff-cover >= 90%`.
  - Verification: `$ promtool check rules <generated-rules.yaml>` and `$ uv run diff-cover`

## 2. Documents

- [x] 2.1 Regenerate CLI documentation and update `docs/DESIGN.md`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
