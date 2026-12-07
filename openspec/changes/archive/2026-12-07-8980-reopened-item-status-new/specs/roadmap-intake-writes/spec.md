## ADDED Requirements

### Requirement: Reopened items receive Status New from the intake row
In `_run_intake_adapter` and on `reopened` scoped `issues` deliveries, the intake row SHALL call `write_status` with `StatusFacts(needs_refine=True)` for each open Item holding a `priority/*` label, no `status/*` label, and no `owner/*` label, making zero model requests, even in rounds with no reopen event, while leaving Items with an `owner/*` claim untouched.

#### Scenario: An open Item with Priority, no Status and no Owner gets Status New without model calls
- **WHEN** an open Item has `priority/*`, no `status/*`, and no `owner/*` (with or without a reopen event), and another has an `owner/*` label
- **THEN** the intake row writes `status/new` and record Status `New` through `write_status` on the unclaimed Item, makes zero model calls, and writes nothing on the claimed Item
