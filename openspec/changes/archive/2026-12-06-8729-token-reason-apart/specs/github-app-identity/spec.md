## ADDED Requirements

### Requirement: Token lookups keep tokens and reasons apart
Each GitHub token lookup (`_lookup_github_token`, `_lookup_session_token`, `_fetch_and_store_session_token`, `mint_installation_token`, `mint_row_installation_token`) SHALL keep at most one `str` in its return type and SHALL raise `GitHubUnauthenticatedError` holding the reason on failure so renewal warnings log reasons without token-tainted tuples (#8729).

#### Scenario: Failed renewal logs unauthenticated reason cleanly
- **WHEN** `_lookup_session_token` raises `GitHubUnauthenticatedError` during renewal while a kept token serves
- **THEN** `_fetch_and_store_session_token` logs one warning containing the error reason and returns the kept token with no `py/clear-text-logging-sensitive-data` CodeQL alert
