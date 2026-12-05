# Design

## Decisions
- Query `closedByPullRequestsReferences(first: 100) { nodes { number } }` directly on `... on Issue` inside `_SEARCH_QUERY` so each 100-issue page carries closing PR numbers with zero per-issue requests.
- Keep `parse_issue_timeline` pure by accepting `closing_pulls: Collection[int] | None = None`; when provided (`closing_pulls is not None`), retain only delivery PRs whose `number` is in `closing_pulls` before calling `_pick_delivery_pull`. Always pass a tuple from `read_repo_funnel_items`, so an item with no closing link gets `delivery_pr=None`.
- Retain `_pick_delivery_pull` ordering on the filtered closing set and retain `pull_kind` unchanged for `plan_pr`.

## Rejected alternatives
- Per-issue GraphQL query: rejected because it breaks the request bound of at most 10 requests per 250 issues.
- Title-based exclusion of release PRs: rejected because unrelated non-release PRs (such as CI rollups naming multiple items) still falsely win.
