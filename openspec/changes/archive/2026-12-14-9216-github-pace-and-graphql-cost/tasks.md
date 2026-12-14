## 1. Instruments and Emissions
- [x] Declare `GITHUB_PACE_WAIT_SECONDS`, `GITHUB_LEDGER_LOCK_WAIT_SECONDS`, `SERVICE_BUDGET_WAIT_SECONDS`, and `GITHUB_SESSION_REQUEST_SECONDS` in `src/devops_cli/telemetry/instruments.py`
- [x] Emit pace wait, ledger lock wait, budget wait, and session HTTP request duration with `row` label
- [x] Add `row` label to `GITHUB_GRAPHQL_POINTS_TOTAL`

## 2. Shared GraphQL Rate-Limit Selection and Session Charging
- [x] Define `GRAPHQL_RATE_LIMIT_SELECTION` in `src/devops_cli/github/rate_limiter.py` and use it in all Service row GraphQL queries
- [x] Accept parsed mappings in `_extract_graphql_ratelimit_json` and invoke it from `GitHubClient.graphql`

## 3. Docs, Tests, and Verification
- [x] Regenerate `docs/TELEMETRY.md` with `uv run devops docs generate`
- [x] Add tests in `tests/github/test_github_rate_limiter.py`, `tests/github/test_service_limits.py`, and `tests/github/test_github_api_metrics.py`
- [x] Archive OpenSpec change and pass all quality gates
