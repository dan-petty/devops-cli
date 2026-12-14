# Design

## Decisions

- Hold SIGINT for the whole stop, not only for the grace. A Ctrl+C in any step, also at `signal.signal(SIG_DFL)`, would skip a later step.
- Reset `_STOP_RUNNING` before the release, so a `KeyboardInterrupt` from the release leaves no guard set.
- Move the hold to a module that imports only `signal` and `threading`. The handler reaches the process seam only through `sys.modules`, but a process with no seam can still get a Ctrl+C in the export wait.

## Rejected alternatives

- Catch `KeyboardInterrupt` in the stop and go on: the interrupt can come between any two bytecodes, so each step would need its own handler.
- Put `SIG_DFL` and the reset in a `finally` of their own: this fixes the guard, but a Ctrl+C in the grace still cuts off the SIGKILL and the removal.
