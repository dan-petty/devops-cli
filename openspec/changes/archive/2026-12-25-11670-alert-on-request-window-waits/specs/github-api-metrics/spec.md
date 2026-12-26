## MODIFIED Requirements

### Requirement: GitHub wait and session duration histograms
The telemetry registry SHALL declare `devops_cli_github_pace_wait_seconds` (`resource`, `row`), `devops_cli_github_ledger_lock_wait_seconds` (`operation`, `row`), `devops_cli_service_budget_wait_seconds` (`repo`, `row`), and `devops_cli_github_session_request_seconds` (`resource`, `method`, `row`), and `GitHubRateLimiter`, `RequestWindows.admit`, and `SessionGitHubAPI._request` SHALL emit them with the labels of `request_labels()`.

#### Scenario: Pace sleep, lock wait, budget wait, and session request durations are observed
- **WHEN** `GitHubRateLimiter.acquire` sleeps 0s and 2s, `_hold_ledger_lock` waits on the lock, `RequestWindows.admit` admits a request, and `SessionGitHubAPI._request` completes a GET inside `request_scope(row="watch")`
- **THEN** each of the four histograms records its observation with the expected labels including `row="watch"`
