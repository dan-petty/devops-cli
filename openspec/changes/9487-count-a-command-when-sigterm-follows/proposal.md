# Proposal: #9487

## Why

Pull request #9477 moved the count decision of a command exit into `claim_command_exit()` in
`src/devops_cli/telemetry/sigterm_export.py`. After the claim, `_record_command_exit` in
`src/devops_cli/main.py` calls `emit` two times. CPython can run the SIGTERM handler at each call.
The handler sees the claim, ends the span with `cli.status` set to `terminated`, counts nothing,
and stops the process. The two `emit` calls then never run. The collector gets no
`devops_cli_command_total` point and no `devops_cli_command_duration_seconds` point for the
command, or one total point and no duration point when the signal comes between the two calls.

This breaks the requirement "A SIGTERM that ends the process counts the command in flight once"
of `command-telemetry` in a window that is two `emit` calls long. No order of the claim and the
two `emit` calls closes both this window and the double-count window that #9477 removes, because
the handler can stop the process in an `emit`. AGENTS.md rule 2 stopped #9477 from adding a second
fix. This change carries that fix.

## What Changes

- `src/devops_cli/telemetry/sigterm_export.py`: a module flag records that `main.py` counts the
  exit, and a pending slot holds the handler that arrived while the count runs.
  `claim_command_exit()` turns the deferral on before it marks the claim. `SigtermExport.__call__`
  stores the pending handler and returns, without ending the span, counting or stopping the
  process, when the handler is the default action and the deferral is on. A new
  `run_deferred_sigterm()` clears the deferral first, then runs the pending handler.
  `record_command_in_flight`, `clear_command_in_flight` and `uninstall_sigterm_export` reset the
  deferral and the pending slot. The module docstring describes the deferral and no longer names
  the missing-count window.
- `src/devops_cli/main.py`: `_record_command_exit` runs `run_deferred_sigterm()` in a `finally`
  block after the two `emit` calls, also when the claim returns false, so the deferral always
  ends.
- `tests/telemetry/test_sigterm_export.py`: four cases. One sends the signal after the claim, one
  between the two emits, one before the claim, and one after the deferred handler. The first two
  fail on `origin/main`; the third documents the unchanged before-claim count; the fourth checks
  that a later signal takes the normal stop path and adds no second count.
- `openspec/changes/9487-count-a-command-when-sigterm-follows/specs/command-telemetry/spec.md`:
  the existing requirement "A SIGTERM that ends the process counts the command in flight once"
  drops the sentence that names the missing-count window, and four requirements state the
  deferral, the between-emits wait, the before-claim count and the end of the deferral.

The command metric points are observable, so the change carries a spec delta. No command line,
option, setting, metric name or dependency changes. The telemetry page `docs/TELEMETRY.md` stays
correct: its statements that a command counts once and that its span ends with `terminated` hold
after this change, so it needs no edit.

This change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `command-telemetry`: the requirement "A SIGTERM that ends the process counts the command in
  flight once" is modified, and four requirements are added for the deferral after the claim, the
  wait between the two emits, the count before the claim, and the end of the deferral before a
  later signal.

## Impact

- `src/devops_cli/telemetry/sigterm_export.py`, `src/devops_cli/main.py`,
  `tests/telemetry/test_sigterm_export.py`.
- `openspec/changes/9487-count-a-command-when-sigterm-follows/specs/command-telemetry/spec.md`.
- A command that SIGTERM ends after `main.py` claimed its exit now exports one
  `devops_cli_command_total` point with the status of its own exit and one
  `devops_cli_command_duration_seconds` observation. Its span still ends with `cli.status` set to
  `terminated`. The command counts once, also when the signal arrives between the two points.
- A signal before the claim still counts the command once with the status `terminated`, and the
  later exit adds no point.
- No dependency, no configuration key, no manifest and no generated document change.

## Feasibility

Confirmed against this checkout at commit `5cb8ae204` with Python 3.15.3.

- `_record_command_exit` (`src/devops_cli/main.py:203`) claims the exit, then calls `emit` at
  lines 211 and 212. `claim_command_exit` (`src/devops_cli/telemetry/sigterm_export.py:108`) sets
  `_COMMAND_EXIT_COUNTED` before it returns, and `take_command_in_flight`
  (`src/devops_cli/telemetry/sigterm_export.py:95`) gives the handler a record with `counted`
  set. `_record_terminated_exit` (`src/devops_cli/telemetry/sigterm_export.py:165`) then ends the
  span and returns before both `emit` calls.
- A probe ran `stub succeed` through `_delegate` with a wrapper around `claim_command_exit` that
  calls the real function and then `SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)`.
  It replaced `signal.raise_signal` with a function that copied the collector payloads at the
  stop. The copy held only `devops_cli_subcommand_duration_seconds`; it held no
  `devops_cli_command_total` and no `devops_cli_command_duration_seconds`. After the wrapper
  returned, the collector held one point of each. The span `cli.stub` held
  `cli.status="terminated"`.
- A second probe wrapped `instruments.emit` and sent the signal after the first
  `devops_cli_command_total` point. The copy at the stop held one `devops_cli_command_total` point
  and no `devops_cli_command_duration_seconds` point. After the wrapper returned, the collector
  held one duration point.
- The spec names the window at `openspec/specs/command-telemetry/spec.md:517`: "A SIGTERM while
  `main.py` counts the exit can drop that count (#9487)."

The premise holds. The fix is in one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-12 gives the verdict `none` and names no tool. The
OpenTelemetry Python SDK and the Python `signal` module do not defer a process SIGTERM handler
while the main thread emits the two command metric points; the alternatives block in the issue
body holds that result. The change builds a small in-project deferral. Cost: about 12,000 tokens
to build and test, about 2,000 tokens per year to keep and fix, and about 2 hours of agent time.

The change deletes no internal code. It removes the missing-count note from the module docstring
and the spec sentence that names the window.
