# Change: Measure GitHub pace waits, lock/budget/session durations, and session GraphQL cost (#9216)

## Why
Light roadmap Service rows take roughly a minute without any histogram separating `RateLimiter.acquire` pace sleeps, quota ledger file-lock waits, `RequestWindows.admit` budget waits, and `SessionGitHubAPI._request` HTTP attempt durations. In addition, `GitHubClient.graphql` did not charge `data.rateLimit.cost`, Service row GraphQL queries did not select `rateLimit`, and `devops_cli_github_graphql_points_total` lacked the `row` label.

## What Changes
- Declare four new histogram instruments in `src/devops_cli/telemetry/instruments.py`:
  - `devops_cli_github_pace_wait_seconds` (`resource`, `row`)
  - `devops_cli_github_ledger_lock_wait_seconds` (`operation`, `row`)
  - `devops_cli_service_budget_wait_seconds` (`row`)
  - `devops_cli_github_session_request_seconds` (`resource`, `method`, `row`)
- Emit each histogram from `GitHubRateLimiter.acquire`, `GitHubRateLimiter._hold_ledger_lock`, `RequestWindows.admit`, and `SessionGitHubAPI._request`.
- Move the GraphQL `rateLimit` selection into one shared constant `GRAPHQL_RATE_LIMIT_SELECTION` in `src/devops_cli/github/rate_limiter.py` and include it in all Service row GraphQL queries (`project_read.py`, `pr_threads.py`, `github_store.py`, `watch_row.py`, `stage_overlap.py`, `pr_verdict.py`, `judge_verdict.py`, `review_facts.py`).
- Allow `_extract_graphql_ratelimit_json` to accept parsed mappings, invoke it from `GitHubClient.graphql`, and label `devops_cli_github_graphql_points_total` with `row`.
- Regenerate `docs/TELEMETRY.md` and add unit tests covering all new histograms, the shared selection, and row-labeled session GraphQL point charging.

## Impact
- Affected specs: `github-api-metrics`
- Affected code: `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/github/session_transport.py`, `src/devops_cli/github/client.py`, `src/devops_cli/github/project_read.py`, `src/devops_cli/github/pr_threads.py`, `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/stage/stage_overlap.py`, `src/devops_cli/roadmap/pr_verdict.py`, `src/devops_cli/roadmap/judge_verdict.py`, `src/devops_cli/roadmap/steps/review_facts.py`
- Affected docs: `docs/TELEMETRY.md`
- Affected tests: `tests/github/test_github_api_metrics.py`, `tests/github/test_github_rate_limiter.py`, `tests/github/test_service_limits.py`
