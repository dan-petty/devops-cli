# Design: #3707

## Context
`classify_gh_failure` in `src/devops_cli/github/error_classifier.py` intentionally omits `is_gh_refused_by_token` because `gh`'s `Resource not accessible by integration (HTTP 403)` does not name which GitHub App permission is missing. Each endpoint knows the permission it needs.

## Decisions
1. Add optional keyword argument `permission: str | None = None` to `GitHubRoadmapStore._write` and `GitHubRoadmapStore._failure` (`src/devops_cli/roadmap/stores/github_store.py`).
2. Pass `permission="issues: write"` from `GitHubRoadmapStore.comment` and `GitHubRoadmapStore.edit_comment`.
3. In `_failure`, check `classify_gh_failure(...)` first (preserving HTTP 401 `GitHubUnauthenticatedError` with `gh auth login` and `GH_TOKEN`, rate limits, and OAuth scope refusals). If `classified is None` and `permission is not None and is_gh_refused_by_token(proc.stderr or "")`, raise `GitHubScopeError` naming `permission` (`issues: write`) and the stderr reason (`HTTP 403`).
4. `apply_return` already writes the comment before updating Status labels, so a `GitHubScopeError` (or `GitHubUnauthenticatedError`) from `store.comment` aborts before any Status write and exits 1 in `devops roadmap return`.
