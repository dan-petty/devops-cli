# Proposal: #9281

## Why

Issue #9281. A failed `devops` command leaves no cause in its trace. Most commands print the cause with `print_error` and then raise `typer.Exit(n)`. `str(typer.Exit(1))` is `"1"`, so `_record_cli_failure` wrote `cli.error="1"`, and the tracer wrote `error.type="Exit"` and `error.message="1"`. The group span of `_delegate` got the same values, because Click returns the exit code and `_delegate` raises a new exit with no cause. A child process that exits non-zero with `check=False`, such as each `gh` call of `run_gh`, got no `subprocess.error_sample`. In the 24 h to 2026-12-09T21Z, 202 failed runs had no cause in Tempo or Loki.

## What Changes

- `wrapped_error` in `src/devops_cli/core/cli.py` gives the error that an exit (`typer.Exit` or `SystemExit`) wraps, also through an exit that wraps an exit. `error_type` uses it.
- The tracer sets `error.type` to `error_type(exc)`, and `error.message` and the status description to the masked message of the wrapped error. An exit that wraps no error writes no `error.message`, and it keeps an `error.type` that the caller set.
- `_record_cli_failure` writes `cli.error` only from the masked message of the wrapped error. The event `subcommand_failed` holds `error.type`.
- `_delegate` sets `error.type` on the group span from the command run (`COMMAND_RUN`) before it raises the exit, as the record of #8408 does.
- `run_subprocess` writes the masked `subprocess.error_sample` (stderr only, 400 characters), and the event `subprocess_failed` with the exit code only, for each non-zero exit with `check=False`. The span keeps its status and gets no `error` attribute.
- The span attributes are observable, so the change carries deltas for `command-telemetry` and `subprocess-spans`. Option 3 of the issue (a hook in `print_error`) is not in this change: it reverses the design of #8408.
- This change fits one pull request. The same pull request delivers #9266 and #9282, because the three items change the same files.

## Acceptance criteria

- A test proves that a command that raises `typer.Exit(1) from ValueError("<text with a token>")` gives a span with `error.type=ValueError` and a masked `error.message` and `cli.error`.
- A test proves that a command that raises `typer.Exit(1)` with no cause gives a span with `error.type=_OTHER`, and no `cli.error` or `error.message` that holds only the exit code.
- A test proves that a `check=False` child process that exits 1 and writes a token to stderr gives a span with a masked `subprocess.error_sample` and an unchanged status.
- After the release is in the runner image, this TraceQL search over 24 h returns 0 spans. `<release>` is the first version with the fix. In the same 24 h, `{ resource.service.name = "devops-cli" && resource.service.version = "<release>" && name =~ "cli\\..*" && status = error }` returns at least one trace, so the result 0 is not empty data.

```text
{ resource.service.name = "devops-cli" && resource.service.version = "<release>" && (span.error.type = "Exit" || span.cli.error = "1") }
```

- After the same release, this TraceQL search over 24 h returns 0 spans. For version 0.323.0, from 2026-12-09T16Z to 22Z, it returned 4 traces:

```text
{ resource.service.name = "devops-cli" && resource.service.version = "<release>" && name = "subprocess.gh" && span.subprocess.status = "non_zero" && span.subprocess.stderr_bytes > 0 && span.subprocess.error_sample = nil }
```

## Capabilities

- Modified: `command-telemetry` (a new requirement for the error of a command span).
- Modified: `subprocess-spans` (a new requirement for the sample of an unchecked failed child).

## Impact

- A person or an agent that reads the trace of a failed command sees the class and the masked message of the error that the command handled.
- The status description of a span of an exit that wraps no error stays `Exit(exit_code=<n>)`.
- A `subprocess.<bin>` span of an unchecked child that fails holds at most 400 masked characters of its stderr. It holds no stdout, so the full output of `kubectl diff` or `tofu plan -detailed-exitcode` does not go to Tempo.

## Feasibility

At `origin/main` 8c312e6b2: `_record_cli_failure` wrote `mask_secrets(str(exc))`, `_populate_exception_span_attributes` wrote `exc.__class__.__name__` and `str(exc)`, `_delegate` raised `typer.Exit(exit_code)` with no cause, and `_record_outcome` wrote the sample only when `ret_code != 0 and check`. `str(typer.Exit(1))` gives `"1"` with the installed Typer. The tests of tasks 1.1 and 2.1 failed on this code with `error.type` `Exit` and no `subprocess.error_sample`.

## Existing Tool Considered

The alternatives check of #9281 found `opentelemetry-instrumentation-click` only. It does not read the cause of a `typer.Exit`, mask it, write `cli.error` or sample stderr, so the fix is in the project code. The change uses the OpenTelemetry semantic conventions (`error.type` and its fallback `_OTHER`) that the project already uses, and the existing `mask_secrets`. It deletes the branch of `_populate_exception_span_attributes` that compared `str(exc)` with the exit code.
