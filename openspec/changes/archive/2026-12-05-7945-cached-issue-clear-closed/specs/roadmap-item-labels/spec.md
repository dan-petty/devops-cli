## ADDED Requirements

### Requirement: Closed-issue clear reads the issue fresh
`clear_closed_labels` SHALL read the issue with `store.issue(number, fresh=True)` before removing its `status/*` and `owner/*` labels, removing those labels when the fresh read reports closed and keeping all labels when the fresh read reports open.

#### Scenario: Cache reports open while GitHub is closed
- **WHEN** `store.issue(number)` returns a cached open issue, `store.issue(number, fresh=True)` returns a closed issue with `status/in-review`, `owner/agent`, and `priority/p2-medium`, and `clear_closed_issues` runs
- **THEN** `clear_closed_issues` reads with `fresh=True`, removes `status/in-review` and `owner/agent`, and keeps `priority/p2-medium`

#### Scenario: Cache reports closed while GitHub is open
- **WHEN** `store.issue(number)` returns a cached closed issue, `store.issue(number, fresh=True)` returns an open issue, and `clear_closed_issues` runs
- **THEN** `clear_closed_issues` reads with `fresh=True` and sends no label removal
