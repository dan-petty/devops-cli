## ADDED Requirements

### Requirement: GitHub wait and session duration histograms
The telemetry registry SHALL declare `devops_cli_github_pace_wait_seconds` (`resource`, `row`), `devops_cli_github_ledger_lock_wait_seconds` (`operation`, `row`), `devops_cli_service_budget_wait_seconds` (`row`), and `devops_cli_github_session_request_seconds` (`resource`, `method`, `row`), and `GitHubRateLimiter`, `RequestWindows.admit`, and `SessionGitHubAPI._request` SHALL emit them using `request_labels()["row"]`.

#### Scenario: Pace sleep, lock wait, budget wait, and session request durations are observed
- **WHEN** `GitHubRateLimiter.acquire` sleeps 0s and 2s, `_hold_ledger_lock` waits on the lock, `RequestWindows.admit` admits a request, and `SessionGitHubAPI._request` completes a GET inside `request_scope(row="watch")`
- **THEN** each of the four histograms records its observation with the expected labels including `row="watch"`

### Requirement: Shared GraphQL rate-limit selection and row-labeled session cost
Service row GraphQL queries SHALL embed `GRAPHQL_RATE_LIMIT_SELECTION` from `src/devops_cli/github/rate_limiter.py` with no duplicate copy, and `GitHubClient.graphql` SHALL charge `data.rateLimit.cost` to `devops_cli_github_graphql_points_total` with the `row` label.

#### Scenario: Session GraphQL answer charges points with row label
- **WHEN** `GitHubClient.graphql` receives an answer with `data.rateLimit.cost == 3` inside `request_scope(row="watch")`
- **THEN** `devops_cli_github_graphql_points_total` records an increase of 3 with `row="watch"`
