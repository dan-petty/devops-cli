# Proposal: #8729

## Why
`_lookup_github_token`, `_lookup_session_token`, and `mint_installation_token` returned both the token and the missing-token reason inside one tuple. CodeQL taints every element of that tuple, causing `py/clear-text-logging-sensitive-data` alerts whenever a renewal warning logs the non-secret reason.

## What Changes
- Make `_lookup_github_token` return `str` and raise `GitHubUnauthenticatedError` with the reason on failure.
- Make `mint_installation_token` and `mint_row_installation_token` return `tuple[str, datetime]` and raise `GitHubUnauthenticatedError` when GitHub refuses or the key is invalid.
- Make `_lookup_session_token` return `tuple[str, datetime | None]` and `_fetch_and_store_session_token` return `tuple[str, GitHubRateLimitError | None]`, catching `GitHubUnauthenticatedError` to log the reason via `_log_failed_renewal` when a cached token serves.
- Update `_session_github_token`, `_git_github_token`, `github_token`, `write_app_token`, `tf/access.py`, and test doubles/unit tests to consume the new signatures.

## Capabilities
- `github-app-identity`: Keep tokens and failure reasons in separate channels so renewal logs do not carry token-tainted tuples.

## Impact
`src/devops_cli/core/process.py`, `src/devops_cli/github/app_installation.py`, `src/devops_cli/github/app_token.py`, `src/devops_cli/tf/access.py`, `tests/core/`, `tests/github/`, `tests/support/github_identity.py`.

## Feasibility
Confirmed in `src/devops_cli/core/process.py` and `src/devops_cli/github/app_installation.py`.

## Existing Tool Considered
Alternatives check records `not-applicable` (`type/refactor`, no model call). CodeQL checks the repository; separating token returns from error reasons eliminates the false-positive taint path directly.
