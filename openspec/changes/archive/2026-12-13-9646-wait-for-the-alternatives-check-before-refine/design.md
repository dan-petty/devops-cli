# Design

## Decisions
- `alternatives_wait(item, body, *, on)` is a pure function. It returns a `RefinedItem` with `next_step=alternatives` when `alternatives_gate(recorded_check(item, body), on=on)` is false, else None. A test calls it with no store and no model.
- `refine_one_item` calls it from `_early_result`, after the ADR conflict check and before the read of the context. `_early_result` holds both early results so the complexity of `refine_one_item` stays at the limit.
- The result keeps `new_body` equal to the body that the round read, and an empty proposal, as the ADR conflict result does. The item keeps its section. The comment is the event line of the step. `_result_changed` decides if the comment repeats, so a second run on the recorded wait posts no comment.
- The check is on when `web_search_of(store).on` holds. This is the test of `plan_alternatives` and of the gate that refine already used.
- No wait for ever: the wait ends with the same rule as before (`_early_step_wait`: a recorded check). A failed check keeps no verdict and the alternatives job takes the item again after `retry_days`, so the wait is bounded by that retry. A private repository or a repository with no search provider has the check off and never waits.
- `due_jobs`, `DueSubject` and the order of the jobs do not change.

## Rejected alternatives
- Order the jobs in `due.py`, so refine is due only after the check: it changes the due order and adds a field to `DueSubject`, which the issue forbids.
- Keep the proposal and drop only its result: the model call is the whole cost.
- Skip the wait for a named item (`--item`): the Service also runs one item at a time, so no run could tell a person's run from the Service run without a new flag.
