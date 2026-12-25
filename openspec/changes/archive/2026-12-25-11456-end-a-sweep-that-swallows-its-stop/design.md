# Design

## Decisions

- **The block remembers the stop.** `sigterm_raises` is the one place that knows of the signal, so it also ends the block with `AttemptKilled`. Each user of the block gets the correct end, also for code outside a row, such as the read of the request window before the first row.
- **A plain attribute and no `threading.Event`.** The handler can interrupt each line of the main thread. `Event.set` and `Event.clear` take the lock of the event, so a handler that interrupts `clear` would wait for a lock that its own thread holds. The module already takes no lock in the handler for this reason (#9818).
- **The check is at the end of each part.** `run_due_jobs` writes the results of a row directly after its runner, so it asks before it writes one. `keep_going` asks for the other parts of a sweep, such as the orphan check.
- **The class of a stage kill comes outside the block.** `run_stage_agent` gives the class in an `except AttemptKilled` clause. The clause moves from the inside of the block to the outside, because a changed stop becomes `AttemptKilled` at the end of the block only.

## Rejected alternatives

- **Look for `AttemptKilled` in the causes of the exception of a row.** `PydanticSerializationError` has the stop as its `__cause__`, so this finds a changed stop. A row that catches the stop leaves no exception: the case `caught` of `test_a_row_that_swallows_the_stop_ends_the_sweep_and_has_no_result` ends with status 0 on the base.
- **A check in the loop of `run_sweep_for_repo` only.** `run_due_jobs` counts the failed row and writes the failure ledger before that loop sees the error (`_count_failure` in `src/devops_cli/roadmap/run.py`).
- **A handler that raises again at the next line.** The handler sets the default action back, so that a second SIGTERM ends the process at once (`test_a_second_sigterm_meets_the_default_action`).
