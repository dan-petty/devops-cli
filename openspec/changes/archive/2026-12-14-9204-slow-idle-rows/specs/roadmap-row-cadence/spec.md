## MODIFIED Requirements

### Requirement: Each row has a defined queue
The queue SHALL be: for `intake`, the candidates of the round (decided, left and held); for `stage`, the open items that the stage filter names; for `implement`, the Jobs created by the round plus 1 while a Job of the repository runs; for `open`, the candidate branches it may open; for `refine`, the items that the selection orders less the items in `selection.waiting` (keeping items after the round limit); for `alternatives`, the items that the check can take and has not checked.

#### Scenario: The stage selection counts the items that the filter names
- **WHEN** The store holds 4 open Ready items and the stage limit is 1.
- **THEN** The selection takes 1 item and its queue is 4.

#### Scenario: The refine selection counts the items that it orders
- **WHEN** The store holds 3 New items that refine can take and the limit is 1, or 3 ordered items where 1 enters `selection.waiting`.
- **THEN** The queue of the plan is 3 with 0 waiting (keeping items after the limit) and 2 when 1 waits.

#### Scenario: Implement cadence uses interval_minutes when idle and backlog_interval_minutes while a Job runs
- **WHEN** `_run_implement_adapter` runs with `SubmitResult(created=(), waiting=False)` or `SubmitResult(created=(), waiting=True)`.
- **THEN** It returns `queue=0` (using `interval_minutes`) when idle and `queue=1` (using `backlog_interval_minutes`) while a Job runs.
