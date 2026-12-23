# Design

## Decisions
- Call `classify_gh_failure(res.stderr, exit_code=res.returncode, operation="gh_api")` in `GhCliClient.api` and preserve `details["stderr"]` and `details["endpoint"]` with `setdefault`, because `_is_integration_refusal` inspects `err.details.get("stderr", "")`.
- Re-raise `GitHubUnauthenticatedError` in `_check_run_pages` before `except GitHubOperationError`. Callers in `roadmap/stores/github_store.py`, `roadmap/run.py`, `github/metrics.py`, and `github/merge_readiness.py` either propagate it or stop the run via `STOP_THE_RUN`, and merge gates still fail closed.
- Leave `visibility_of` unchanged (out of scope per #11170).

## Rejected alternatives
- **Catch `GitHubUnauthenticatedError` only in callers.** Rejected because the two reads hide the error type before callers see it.
- **Change `_is_integration_refusal`.** Rejected because keeping `details["stderr"]` preserves the existing HTTP 403 fallback unchanged.
