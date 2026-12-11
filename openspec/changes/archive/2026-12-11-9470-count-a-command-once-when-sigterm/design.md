# Design

## Decisions

### 1. `main.py` claims the count, and the handler reads the claim

`src/devops_cli/telemetry/sigterm_export.py` gets a third module flag and one function:

```python
@dataclass(frozen=True)
class CommandInFlight:
    name: str
    start_time: float
    span: Any
    counted: bool = False                                      # main.py counted the exit first


_COMMAND_IN_FLIGHT: CommandInFlight | None = None
_COMMAND_EXIT_RECORDED = False
_COMMAND_EXIT_COUNTED = False


def claim_command_exit() -> bool: ...                          # main.py claims the count of its exit
```

`claim_command_exit` reads `_COMMAND_EXIT_RECORDED` and writes `_COMMAND_EXIT_COUNTED` with no call and no loop between them. CPython runs a Python signal handler only at such a point, so the handler cannot take the record between the read and the write. The code comment at the claim names this rule.

`take_command_in_flight` returns the record with `counted` set when `_COMMAND_EXIT_COUNTED` is set. `record_command_in_flight` and `clear_command_in_flight` reset the new flag, as they reset `_COMMAND_EXIT_RECORDED`.

`_record_command_exit` in `src/devops_cli/main.py` counts only after a claim:

```python
def _record_command_exit(command_name: str, status: str, duration: float) -> None:
    from devops_cli.telemetry.instruments import COMMAND_DURATION, COMMAND_TOTAL, emit
    from devops_cli.telemetry.sigterm_export import claim_command_exit, command_labels

    labels = command_labels(command_name, status)
    if not claim_command_exit():
        return
    emit(COMMAND_TOTAL, 1.0, labels)
    emit(COMMAND_DURATION, duration, {"command": command_name})
```

The labels come before the claim, so the window after the claim starts at the first `emit` (see Risks).

### 2. The handler ends the span and then counts only an unclaimed exit

`_record_terminated_exit` works in this order:

1. Set `cli.status` and end the span.
2. Stop when `record.counted` is set: `main.py` counted the exit.
3. Emit `COMMAND_TOTAL` with `command_labels(record.name, "terminated")`.
4. Emit `COMMAND_DURATION` with `{"command": record.name}`.

So a SIGTERM after the count of `main.py` and before the `finally` gives one count, with the status of the exit. The span still ends with `cli.status` set to `terminated`, because the process stops in the handler and `main.py` does not end it.

### 3. A fault of the record work does not stop the export

`_export_sigterm_telemetry(record)` records the terminated exit in a `try` and calls `_export_buffered_telemetry()` in its `finally`. So a fault of the span or of an `emit` does not stop the export of #5916. The code catches no error: the fault goes on to the exception hook of the export thread.

### 4. One record slot for each process

`command_exit_recorded()` is a process-wide flag, and the process has one record slot. The MCP dispatcher starts each tool as a child process (`src/devops_cli/ai/mcp/dispatcher.py:152`, `src/devops_cli/ai/mcp/generator.py:823`). So each process runs one `_delegate`, and one record slot is correct. The design of #9219 said that a nested `_delegate` can overwrite the record. That case does not occur.

## Rejected alternatives

- Clear the record in `_record_command_exit` before the two `emit` calls (the proposal of the review of #9372). The handler then finds no record and does not end the open span with `cli.status` set to `terminated`. The requirement "The command span ends with the status terminated" of `command-telemetry` needs that status.
- A `threading.Lock` around the count. The handler runs on the main thread, between two bytecodes of the code that holds the lock, so the handler would wait on a lock that the stopped code holds.
- Block SIGTERM with `signal.pthread_sigmask` from the count to the clear of the record. The handler then runs after the clear, finds no record and does not end the span with `cli.status` set to `terminated`.

## Risks

- The claim depends on when CPython runs a Python signal handler: at a check of the evaluation loop, such as a call or a backward jump, and not between two simple bytecodes. A change of that rule can open the window again. `test_a_sigterm_after_the_command_counted_its_exit_adds_no_second_count` sends the signal in the window, and fails if the claim does not stop the second count.
- A SIGTERM after `claim_command_exit()` returns and before the two `emit` calls of `_record_command_exit` end gives no `devops_cli_command_total` point, or no duration point, for the command. The handler sees the claim and counts nothing, and the process stops in the handler before `main.py` emits. The span still ends with `cli.status` set to `terminated`. This window is two `emit` calls long, and it is shorter than the window of the double count that it replaces. No order of the claim and the two `emit` calls closes both windows, because the handler can stop the process in an `emit`. This change adds no second fix for the window (AGENTS.md rule 2). #9487 holds the gap and the deferral that the review proposed.
