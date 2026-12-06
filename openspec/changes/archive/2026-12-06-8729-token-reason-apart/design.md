# Design

## Decisions
- Raise `GitHubUnauthenticatedError` carrying the failure reason from `_lookup_github_token`, `_lookup_session_token`, and `mint_installation_token` instead of returning `""` paired with a reason string.
- Keep `_fetch_and_store_session_token` catching `GitHubUnauthenticatedError` when a kept token still serves, passing `err.message` to `_log_failed_renewal`.
- Update `_git_github_token`, `write_app_token`, and `_tf_reader_env` (`tf/access.py`) to catch `GitHubUnauthenticatedError` from the token lookup or App mint.

## Rejected alternatives
- Returning a result dataclass with optional token and reason (still mixes token and reason in one object).
- Dismissing CodeQL alerts manually after each edit (violates fixing the root cause).
