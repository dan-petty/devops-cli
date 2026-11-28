# Proposal: #3707

## Why
`devops roadmap return` posts an evidence comment and updates the issue's `status/*` label through `GitHubRoadmapStore`. While `classify_gh_failure` already maps HTTP 401 stderr from `gh` to `GitHubUnauthenticatedError` (`401`, `gh auth login`, `GH_TOKEN`), an App or fine-grained token HTTP 403 refusal (`gh: Resource not accessible by integration (HTTP 403)`) goes unclassified in `_write`, so the store fails to report `issues: write`.

## What Changes
- Pass `permission="issues: write"` from `GitHubRoadmapStore.comment` and `GitHubRoadmapStore.edit_comment` to `_write` / `_failure` in `src/devops_cli/roadmap/stores/github_store.py`.
- In `GitHubRoadmapStore._failure`, when `permission` is given and `is_gh_refused_by_token(proc.stderr or "")` is true, raise `GitHubScopeError` naming the required permission (`issues: write`) and `HTTP 403` (including failed action and bounded stderr details).
- Keep HTTP 401 `GitHubUnauthenticatedError` (`401`, `gh auth login`, `GH_TOKEN`) and `apply_return`'s ordering (comment before `write_status`, so refused comment leaves Status unchanged and exits `1`) verified by tests in `tests/roadmap/stores/test_roadmap_github_store_issue_writes.py` and `tests/roadmap/test_roadmap_return.py`.

## Capabilities
- `roadmap-return`: Classify token-refused comment writes (HTTP 403) as `GitHubScopeError` naming `issues: write`, preserve HTTP 401 refused-login reporting, and leave item Status unchanged on comment failure.

## Impact
- `src/devops_cli/roadmap/stores/github_store.py`
- `tests/roadmap/stores/test_roadmap_github_store_issue_writes.py`
- `tests/roadmap/test_roadmap_return.py`

## Feasibility
Confirmed against `src/devops_cli/github/error_classifier.py` (`is_gh_refused_by_token` at `:360`, `_gh_unauthenticated_error` at `:420`), `src/devops_cli/roadmap/stores/github_store.py` (`comment` at `:1435`, `_write` at `:1850`, `_failure` at `:2058`), and `src/devops_cli/roadmap/return_item.py` (`apply_return` at `:92`).

## Existing Tool Considered
`gh` (`https://github.com/cli/cli`, in use) performs the REST comment and label writes, and `is_gh_refused_by_token` (`src/devops_cli/github/error_classifier.py`) already detects HTTP 403 `Resource not accessible by integration`. Extending `_failure` in `GitHubRoadmapStore` reuses the existing detector without duplicating classifier logic.
