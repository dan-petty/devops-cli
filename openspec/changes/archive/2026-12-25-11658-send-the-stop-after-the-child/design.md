# Design

## Decisions

- **The input of the child is the signal that the runner recorded it.** `_run_child` calls `_record_child` before `communicate`, and `communicate` writes the input. A child that got its line is thus a child that `stop_children` finds. The test reads no private name of the module.

## Rejected alternatives

- **Wait for a pid in `_LIVE_CHILDREN`.** The test then reads a private registry, and a new name of the registry breaks it.
- **A longer limit.** The signal is lost and comes only one time, so the child runs until each limit.
- **A new try of the test.** It hides the race and a real fault of the same form.

## Risks

- A SIGTERM of the process can come in the same short time in production, between the start of a child and its record. This change does not touch that case.
