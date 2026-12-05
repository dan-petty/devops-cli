# Design: #8236

## Context
`listing_snapshot.merged(held, changed)` overlays updated `IssueRecord` entries onto the previous snapshot. When a sub-issue changes parent or toggles between `GitHubState.OPEN` and `GitHubState.CLOSED`, GitHub updates the sub-issue's `updated_at` without touching the parent's `updated_at`. If the parent does not appear in `changed`, its held summary counts go stale.

## Decisions
- Compute delta pairs `(total_delta, completed_delta)` per affected parent in a single pass over `fresh.items()`:
  - If `old` is present in `listed`, subtract `(1, 1 if old.state == GitHubState.CLOSED else 0)` from `old.parent`.
  - Add `(1, 1 if issue.state == GitHubState.CLOSED else 0)` to `issue.parent`.
  - Apply non-zero `(d_total, d_completed)` deltas only to parents in `listed` and not in `fresh` (parents present in `fresh` already carry authoritative counts from GitHub).
  - Clamp `total = max(kept.sub_issues + d_total, 0)` and `completed = max(min(kept.sub_issues_completed + d_completed, total), 0)`.

## Risks / Trade-offs
- Minimal local change confined to `merged()`; no extra API calls, schema changes, or snapshot invalidation required.
