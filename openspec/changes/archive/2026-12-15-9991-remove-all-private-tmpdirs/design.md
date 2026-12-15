# Design

## Decisions
- Catch `OSError` per folder inside `_remove_private_tmpdirs`, preserve the first raised error, continue cleaning all remaining folders, and re-raise the first error after the loop finishes so faults are never swallowed.

## Rejected alternatives
- Suppressing `OSError` silently: rejected per AGENTS.md rule 2 and the issue's expected behavior ("the stop still reports the fault").
