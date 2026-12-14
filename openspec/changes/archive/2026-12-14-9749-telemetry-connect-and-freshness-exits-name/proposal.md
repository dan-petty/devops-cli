# Proposal

## Why

Issue #9749. `devops telemetry connect` and `devops telemetry freshness` report a failure with `print_error` and then raise `typer.Exit(1)` with no cause on 2 paths. `error_type()` (`src/devops_cli/core/cli.py:57`) gives `_OTHER` for an exit that wraps no error, so the spans `cli.telemetry-connect-cmd` and `cli.telemetry-freshness-cmd` hold no `error.message`, and an agent that reads the trace cannot find why the run failed. #9474 fixed the same gap for `devops telemetry profile` and `devops k8s push-secrets`; this issue covers the 2 paths that #9474 left.

## What Changes

- `devops telemetry connect` raises a `TelemetryError` when the collector does not answer (`src/devops_cli/commands/telemetry.py:195-196`). The message keeps the text `The collector at <endpoint> does not answer: <health>`. The `print_error` call and the bare `typer.Exit(1)` go.
- `devops telemetry freshness` raises a `ValidationError` with the field `--report` when `--report` is not given (`src/devops_cli/commands/telemetry.py:659-660`). The message keeps the text `--report is required.` The `print_error` call and the bare `typer.Exit(1)` go.
- The `new_typer()` exit seam (`src/devops_cli/core/cli.py:545-557`) prints the message in one error line and raises `typer.Exit(exc.exit_code) from exc`. The exit status of both paths stays 1. The printed line gains the error prefix of the seam, because both sites printed with `prefix=False`.
- A test proves each path. The connect test in `tests/commands/test_telemetry_cmd.py` fakes the collector endpoint and the health probe. The freshness test in `tests/telemetry/test_renovate_freshness.py` runs the command with no `--report`. Each test asserts the exit status, the printed line, the `error.type` of the command span and of the group span, and the command span's masked `error.message`.
- The span attributes and the printed lines are observable, so the change carries a spec delta for `command-error-exit`.
- This change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `command-error-exit`: two ADDED requirements, one for each command, that name the error class, the message, the exit status and the `error.type` that each span holds. No existing requirement changes: the span behavior that #9281 added to `command-telemetry` already covers an exit that wraps an error.

## Impact

- Code: `src/devops_cli/commands/telemetry.py`.
- Tests: `tests/commands/test_telemetry_cmd.py` and `tests/telemetry/test_renovate_freshness.py`.
- Telemetry: the spans `cli.telemetry-connect-cmd` and `cli.telemetry`, `cli.telemetry-freshness-cmd` and `cli.telemetry` name the class of the error and its masked message.
- A caller sees the same message text and the same exit status for both failures. Each line gains the error prefix of the seam.
- No dependency, no manifest and no document: the help text and the command reference do not change.

## Feasibility

- The premise is confirmed on the tree of the plan. `grep -n "raise typer.Exit" src/devops_cli/commands/telemetry.py` gives 4 lines: `:190` and `:671` chain their cause, and `:196` and `:660` wrap none. The 2 bare exits are the 2 paths that the issue names.
- A probe of the installed code gives the gap and the fix. `error_type(typer.Exit(1))` gives `_OTHER`, and `wrapped_error(typer.Exit(1))` gives `None`. An exit raised from `TelemetryError` gives `TelemetryError` and its message, and an exit raised from `ValidationError` gives `ValidationError` and its message. Both classes give exit status 1 (`src/devops_cli/exceptions/base.py:47-48`).
- `_record_cli_failure` writes the class to `error.type` and the masked message of the wrapped error to `error.message` (`src/devops_cli/core/cli.py:122-131`). `_delegate` writes the class of the command run to the group span (`src/devops_cli/main.py:375`).
- A probe of the registered commands gives the span names. The `cmd_name` of the inner traced callback is `telemetry-connect-cmd` and `telemetry-freshness-cmd`, so `_execute_traced_cli_command` names the spans `cli.telemetry-connect-cmd` and `cli.telemetry-freshness-cmd` (`src/devops_cli/core/cli.py:152`). The group span is `cli.telemetry` (`src/devops_cli/main.py:277-278`).
- The 2 failing tests of this change fail on this tree with `error.type` `_OTHER` and no `error.message`.

## Existing Tool Considered

The alternatives check of 2026-12-13 gives the verdict `none` and names no tool. Its searches found only OpenTelemetry documentation on recording exceptions on spans, and no library or tool that sets the cause of a `typer.Exit` or edits the 2 command paths. The fix is local code, as #9474 did for the same gap. Cost to build: 2 raises of about 5 lines each and 2 tests of about 40 lines each, about 20k tokens and about 2 hours. Cost to keep and fix: about 2k tokens for each later change of `src/devops_cli/commands/telemetry.py`, because the raises follow the seam `_report_devops_error` of `src/devops_cli/core/cli.py`.

Internal code deleted: the 2 `print_error` calls and the 2 bare `raise typer.Exit(1)` calls of the 2 paths. No module, class, message or helper is deleted.

## Dependencies

None.
