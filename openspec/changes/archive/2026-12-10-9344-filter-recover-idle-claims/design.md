## Context

`recover_idle_claims` defaults to `store.open_items()` (which applies `select_items`) when `items` is omitted, and calls `apply_claim` which looks up the issue via `store.item(number)` (`select_items([found])`). Passing unfiltered `[item_of(issue) for issue in issues]` from `recover_checkouts` broke that invariant for non-roadmap issues such as `<!-- devops roadmap onboard -->`.

## Decisions

- **Filter with `select_items(issues)` in `recover_checkouts`**: Aligns `recover_checkouts` with `store.open_items()` and `apply_claim`'s `store.item()` precondition in one line.

## Alternatives Rejected

- **Swallowing `RoadmapClaimError` inside `_release_one_idle_claim`**: Rejected because swallowing an error hides real claim failures; filtering at the `recover_checkouts` boundary fixes the cause at its source.
