# Proposal: #11170

## Why
After #11128 made the sweep and metrics job stop on `GitHubUnauthenticatedError` (`STOP_THE_RUN`), two lower GitHub reads still hid refused logins:
1. `GhCliClient.api` (`src/devops_cli/github/client.py`) raised a plain `GitHubOperationError` on every non-zero `gh api` exit.
2. `_check_run_pages` (`src/devops_cli/github/check_verdict.py`) caught `GitHubOperationError` (which includes `GitHubUnauthenticatedError`) and returned `unread_reason`.

## What Changes
- In `GhCliClient.api`, classify non-zero `gh api` exits with `classify_gh_failure` and raise its error when non-None while preserving `details["stderr"]` and `details["endpoint"]`.
- In `_check_run_pages`, re-raise `GitHubUnauthenticatedError` before catching `GitHubOperationError`.
- Add `tests/github/test_refused_login.py` covering HTTP 401 classification, `details["stderr"]`, HTTP 403 integration refusal fallback, check-run and code-scanning propagation, `read_pr_checks` failing closed, and metrics item-age/inbox propagation.

## Capabilities
- `github-rate-limiter`: classify non-zero `gh api` exits while keeping `details["stderr"]` for integration-refusal handling.

## Impact
Refused GitHub logins stop the metrics traffic, inbox, and item-age reads immediately instead of logging warnings and continuing. Integration 403 refusals on traffic endpoints keep falling back as before, and merge gates still fail closed on refused logins.

## Feasibility
Confirmed against `src/devops_cli/github/client.py`, `src/devops_cli/github/check_verdict.py`, `src/devops_cli/github/metrics.py` (`STOP_THE_RUN` already merged in #11146), and `tests/github/test_refused_login.py`.

## Existing Tool Considered
Reuses the repository's existing `classify_gh_failure` helper in `src/devops_cli/github/error_classifier.py`.
