# Proposal: #9470

## Why

A command can count two times when SIGTERM arrives near its end. #9219 added the record of the command in flight. The SIGTERM handler takes that record and counts the command with `status="terminated"`.

`_record_command_exit` in `src/devops_cli/main.py` counts the exit with `ok` or `error`. The record stays set until `clear_command_in_flight()` in the `finally` of `_delegate`. Between the two, `main.py` can call `_log_failed_command` or `print_error`. A SIGTERM in that window lets the handler take the record, and the handler counts the same command again as `terminated`. A probe gave 2 `devops_cli_command_total` points and 2 `devops_cli_command_duration_seconds` observations for one command. The dashboard totals and the failure ratio of the command are then wrong.

The review of #9372 proposed to clear the record before the count. That fix is not safe: the handler then finds no record and does not end the open span with `cli.status` set to `terminated`, which the requirement "The command span ends with the status terminated" of `command-telemetry` needs.

## What Changes

- `src/devops_cli/telemetry/sigterm_export.py`: a new `claim_command_exit()` claims the count of the command in flight for its own exit. A new field `counted` of `CommandInFlight` tells the handler that `main.py` counted the exit first. `_record_terminated_exit` then ends the span and counts nothing.
- `src/devops_cli/telemetry/sigterm_export.py`: `_export_sigterm_telemetry` records the exit in a `try` and calls `_export_buffered_telemetry()` in its `finally`. A fault of the span or of an `emit` then does not stop the export of #5916. The code catches no error.
- `src/devops_cli/main.py`: `_record_command_exit` counts only when `claim_command_exit()` returns true.
- `src/devops_cli/docs/generator.py`: the SIGTERM sentences of the telemetry page say that a command that counted its own exit keeps that one count. `docs/TELEMETRY.md` is generated from it, so `uv run devops docs generate` rewrites it.
- `tests/telemetry/test_sigterm_export.py`: two new in-process cases for the window and for the fault. The three child cases also check one `devops_cli_command_duration_seconds` point for the command. The stdio case waits for the start line of the server, and not for any text on stderr.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `command-telemetry`: the requirement "A SIGTERM that ends the process counts the command in flight once" says that a command that counted its own exit adds no second count, gets the scenario "The command counted its exit before the handler runs", and names the window between the claim and the end of the two `emit` calls of `main.py` (#9487).

## Impact

- `src/devops_cli/telemetry/sigterm_export.py`, `src/devops_cli/main.py`, `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md` (generated), `tests/telemetry/test_sigterm_export.py`, `openspec/specs/command-telemetry/spec.md`.
- A command that SIGTERM ends after its own count now gives one `devops_cli_command_total` point with the status of its exit, and one duration observation. Its span still ends with `cli.status` set to `terminated`.
- A SIGTERM after the claim and before the end of the two `emit` calls of `main.py` gives no count for the command (#9487). Before this change, the handler counted the command once in that window.
- No dependency, no configuration key, no metric name and no command line changes.

This change fits one pull request.

## Feasibility

The premise holds against `origin/main` after #9372:

- `_record_command_exit` (`src/devops_cli/main.py:203`) returns early only when `command_exit_recorded()` is true. The `finally` of `_delegate` calls `clear_command_in_flight()` at `src/devops_cli/main.py:369`, after `_log_failed_command` at lines 332, 353 and 366.
- `take_command_in_flight` sets `_COMMAND_EXIT_RECORDED` only when it takes a record, and the record stays set after the count of `main.py`. So the handler takes the record in the window and counts it again.
- The new case `test_a_sigterm_after_the_command_counted_its_exit_adds_no_second_count` sends the signal from `_log_failed_command`. On `origin/main` it finds the points `status="error"` and `status="terminated"` for one command.
- The MCP dispatcher starts each tool as a child process (`src/devops_cli/ai/mcp/dispatcher.py:152`, `src/devops_cli/ai/mcp/generator.py:823`). So each process runs one `_delegate`, and one record slot is correct.

## Existing Tool Considered

The OpenTelemetry SDK and the Python `signal` module give no way to count one exit once across a signal handler and the main thread. The fix uses the standard library only and adds no dependency. Cost to build: about 60,000 tokens and 2 hours.
