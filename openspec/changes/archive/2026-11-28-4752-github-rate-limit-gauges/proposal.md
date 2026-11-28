# Proposal: #4752

## Why
No metric series records the GitHub rate-limit counts that GitHub returns on each response. The existing `devops_cli_github_requests_total` counter counts client attempts, so a `gh` command with many pages counts as 1 and counter streams can miss counts. The rate limiter already reads the `x-ratelimit-*` headers into `update_quota`, but it sends no gauge of those values.

## What Changes
- Declare four gauges in `src/devops_cli/telemetry/instruments.py` with the label `resource`: `devops_cli_github_rate_limit_limit`, `devops_cli_github_rate_limit_remaining`, `devops_cli_github_rate_limit_used`, and `devops_cli_github_rate_limit_reset_seconds`.
- Extend `src/devops_cli/github/session_transport.py` (`charge_response`) and `src/devops_cli/github/rate_limiter.py` (`_process_header_metrics`, `_extract_header_ratelimit`, `update_quota`) so session answers, `gh` command outputs, partial header answers, and `GET /rate_limit` refreshes emit the gauges for each present header value and keep existing values for absent headers.
- Add panel `GitHub rate limit: used and limit by resource` to the `GitHub API` row of `k8s/devops/dashboards/devops-cli.json` and add query test cases in `tests/fixtures/dashboard_queries/devops-cli.yaml`.
- Regenerate `docs/TELEMETRY.md`.

## Capabilities
- `github-api-metrics`: Record per-resource rate-limit gauges from response headers and refreshes, and chart used and limit on the dashboard.

## Impact
- Operators see GitHub's own remaining, limit, used, and reset values by resource in `devops-cli.json` and in `docs/TELEMETRY.md`, including the GraphQL threshold query for ADR 0026.

## Feasibility
- Confirmed in `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/github/session_transport.py`, `src/devops_cli/telemetry/instruments.py`, and `k8s/devops/dashboards/devops-cli.json`. Issue `#4707` is closed on `main`, and the `GitHub API` row holds its panels.

## Existing Tool Considered
- `githubexporter/github-exporter` and `theodore86/github-rate-limits-exporter` (MIT, maintained) expose GitHub rate-limit gauges by polling `GET /rate_limit` from a separate pod and App key. Neither reads in-process response headers in `update_quota` or sees workstation tokens, and the owner rejected a separate exporter on 2026-11-11. Custom cost: ~60k tokens / 1h build, ~2k/mo keep.
