# Design

## Decisions
- The row is an interval row of the watch interval in the model rows. The adapter reads the mode first, so the mode `off` makes no Workflow and no read of the items.
- The due check is a pure function over the open items, in `roadmap/task_due.py`. It takes the lowest number, so one item runs for each round.
- A claim of any `owner/*` label holds the item, `owner/service` included, because the next step claims with it and the check must not take the item twice.
- The Workflow name is the unit name of the repository, the row and the item, so a second create gets HTTP 409.

## Rejected alternatives
- A due rule that reads the settings: it makes the lane of the row read the issue events at each poll, even with the mode `off`.
