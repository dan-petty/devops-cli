# Design

## Context

See `proposal.md` - Why. The count decision of a command exit lives in `claim_command_exit()`
(`src/devops_cli/telemetry/sigterm_export.py:108`). After it returns true,
`_record_command_exit` (`src/devops_cli/main.py:203`) makes two `emit` calls. The SIGTERM handler
`SigtermExport.__call__` (`src/devops_cli/telemetry/sigterm_export.py:197`) runs on the main
thread between two bytecodes. When it takes a record with `counted` set,
`_record_terminated_exit` (`src/devops_cli/telemetry/sigterm_export.py:165`) ends the span and
counts nothing. The handler then stops the process, so the two `emit` calls do not run.

The process must stop on the main thread: only the main thread can set a signal handler
(`install_sigterm_export`, `src/devops_cli/telemetry/sigterm_export.py:237`), and a new thread
would add a race with the export. A process-directed SIGTERM can go to any thread that does not
block it, so `signal.pthread_sigmask` on the main thread does not close the window. The test floor
resets this module after each test through `uninstall_sigterm_export`
(`tests/conftest.py:165`), so the new state must reset there.

## Goals / Non-Goals

**Goals:**

- One `devops_cli_command_total` point and one `devops_cli_command_duration_seconds` observation
  for a command when SIGTERM follows the claim, also between the two points.
- The command span ends with `cli.status` set to `terminated` in that window.
- No second count when the deferred handler runs or when a later SIGTERM follows.
- No new dependency, thread, lock or signal mask.

**Non-Goals:**

- Change when the export runs, how the handler stops child processes, or the claim semantics of
  #9477.
- Count a command in a window before `main.py` records it or after `clear_command_in_flight()`.

## Decisions

### 1. A deferral flag and a pending handler in `sigterm_export.py`

Beside `_COMMAND_IN_FLIGHT`, `_COMMAND_EXIT_RECORDED` and `_COMMAND_EXIT_COUNTED`, add:

```python
_DEFER_SIGTERM = False
_PENDING_SIGTERM: tuple[Callable[[int, FrameType | None], None], int, FrameType | None] | None = None
```

`claim_command_exit()` sets `_DEFER_SIGTERM = True` before it reads `_COMMAND_EXIT_RECORDED` and
writes `_COMMAND_EXIT_COUNTED`. Keep the existing rule: no call and no loop between the flag
set, the read and the write, so CPython cannot run the handler between them. A signal that runs
just before the flag set is the before-claim case and counts the command `terminated`, which is
correct.

`SigtermExport.__call__` computes `stop` as it does now. When `stop and _DEFER_SIGTERM`, it stores
`(self, signum, frame)` in `_PENDING_SIGTERM` and returns before `_refuse_new_children`, the
record take, the export thread and the stop. A second signal in the deferral window overwrites
the pending tuple; only one handler runs later. A handler that is a callable or `SIG_IGN` does not
defer: it leaves the process running, the command continues, and `main.py` counts its own exit.

`run_deferred_sigterm()` sets `_DEFER_SIGTERM = False` first, takes and clears
`_PENDING_SIGTERM`, and then calls the stored handler with its signum and frame. The clear comes
first, so a SIGTERM inside the deferred handler, or after it, takes the normal stop path. Add the
function to `__all__`.

`record_command_in_flight()` and `clear_command_in_flight()` reset `_DEFER_SIGTERM` to false and
`_PENDING_SIGTERM` to none. `uninstall_sigterm_export()` resets both before its main-thread check,
so the test floor clears the state after each test and no pending handler outlives its test.

### 2. `main.py` runs the deferred handler after both points

`_record_command_exit` keeps the labels before the claim, as #9477 does, and runs the deferred
handler in a `finally` block:

```python
labels = command_labels(command_name, status)
try:
    if not claim_command_exit():
        return
    emit(COMMAND_TOTAL, 1.0, labels)
    emit(COMMAND_DURATION, duration, {"command": command_name})
finally:
    run_deferred_sigterm()
```

The `finally` runs after the second `emit` and also when the claim returns false, when an `emit`
raises, or when a branch returns early. The flag then always ends. The deferred handler runs on
the main thread, takes the record with `counted` set, ends the span with `terminated`, exports,
and stops the process. `main.py`'s two points are already recorded, so the export carries both.

### 3. The module docstring and the spec describe the final behavior

The docstring of `src/devops_cli/telemetry/sigterm_export.py` says that a signal between the claim
and the two `emit` calls defers the handler, and that `main.py` runs it after both calls. Remove
the sentence that says the command is left with no count. The delta spec replaces the
corresponding sentence in the requirement.

### 4. The tests drive the window without a real signal

The four cases in `tests/telemetry/test_sigterm_export.py` run the stub command in process and
send the handler directly, as the existing cases do:

- After the claim: wrap `sigterm_export.claim_command_exit` to call the real function and then
  `SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)`. Use the `signal_recorder`
  fixture, and replace `signal.raise_signal` with a function that copies the collector payloads at
  the stop and then calls `signal_recorder.raise_signal`. Assert one total point with
  `status="ok"`, one duration observation, the span `cli.stub` with `terminated`, and both points
  in the stop copy.
- Between the emits: wrap `devops_cli.telemetry.instruments.emit` to send the handler after the
  real `COMMAND_TOTAL` emit returns, and copy the payloads at the stop in the same way. Assert one
  total point, one duration observation, and both points in the stop copy.
- Before the claim: run the `terminate` stub, which sends the handler before `main.py` claims.
  Assert one total point with `status="terminated"`, one duration observation, and
  `command_exit_recorded()` false.
- After the deferred handler: wrap `sigterm_export.clear_command_in_flight` to call
  `run_deferred_sigterm()` and then send the handler before the real clear. Assert one total
  point, one duration observation, no second point, and the normal stop path
  (`signal.signal` then `signal.raise_signal`).

The `signal_recorder` fixture keeps the process alive: it replaces `signal.signal` and
`signal.raise_signal`, so the default-action branch records the calls instead of ending the pytest
worker.

## Rejected alternatives

- Block SIGTERM on the main thread with `signal.pthread_sigmask` from the claim to the clear of the
  record. A process-directed SIGTERM goes to any thread that does not block it, and the main
  thread still runs the Python handler. The export thread at
  `src/devops_cli/telemetry/sigterm_export.py:203` is such a thread.
- Reorder the claim and the two `emit` calls. The handler can stop the process inside an `emit`
  (`src/devops_cli/main.py:211`), so no order closes both the missing-count window and the
  double-count window that #9477 removed.
- Run the deferred handler in an `atexit` hook. A process that stops in the signal handler runs no
  `atexit` hook; the module docstring says so at
  `src/devops_cli/telemetry/sigterm_export.py:6`.
- Run the deferred handler in a new background thread. Only the main thread can set a signal
  handler and send the signal again (`install_sigterm_export`,
  `src/devops_cli/telemetry/sigterm_export.py:237`), and the process must stop on the main thread.

## Risks / Trade-offs

- A deferred `emit` can wait on a lock that another thread holds, so the stop waits for the emit
  to return. The window is two in-memory `emit` calls; the export thread still bounds the export
  at `_EXPORT_SECONDS` (`src/devops_cli/telemetry/sigterm_export.py:58`), and the pod grace
  period bounds the stop. The alternative is a missing count.
- A signal that arrives after `run_deferred_sigterm()` clears the flag and before the deferred
  handler runs takes the normal stop path and stops the process. In a real process the pending
  handler never runs. In a test with a mocked `raise_signal` the pending handler can run after
  that signal; it finds no record and adds no count.
- The deferral depends on CPython running the handler only at a call or a backward jump. A change
  of that rule can reopen a window. The after-claim and between-emits cases send the handler in
  the window and fail if the deferral does not hold.
- The new module state is process-wide. `uninstall_sigterm_export()` resets it for the floor, and
  `record_command_in_flight()` and `clear_command_in_flight()` reset it for a later command.

## Migration Plan

None. The change adds no setting, no manifest and no stored data.
