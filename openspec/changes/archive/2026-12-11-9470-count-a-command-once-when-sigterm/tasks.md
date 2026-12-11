# Tasks

## 1. Behavior: a command that counted its exit counts once when SIGTERM follows

- [x] 1.1 Write `test_a_sigterm_after_the_command_counted_its_exit_adds_no_second_count` and `test_a_fault_while_the_handler_ends_the_span_still_exports_the_telemetry` in `tests/telemetry/test_sigterm_export.py`.
  - The first case runs the `stub crash` command and sends the signal from `_log_failed_command`, after the count of `main.py` and before the `finally` of `_delegate`. It asserts one `devops_cli_command_total` point with `status="error"`, one `devops_cli_command_duration_seconds` observation, and the span `cli.stub` with `cli.status` set to `terminated`.
  - The second case makes the end of the span fail and asserts that the export still sends the buffered telemetry.
  - Both cases fail on `origin/main`.
  - Verification: `$ uv run pytest tests/telemetry/test_sigterm_export.py -k "counted_its_exit_adds_no_second_count or fault_while_the_handler"`
- [x] 1.2 In `src/devops_cli/telemetry/sigterm_export.py`, add `claim_command_exit()`, the field `counted` of `CommandInFlight` and the flag `_COMMAND_EXIT_COUNTED`. `take_command_in_flight` sets `counted` after a claim, and `_record_terminated_exit` then counts nothing. Put the record work of `_export_sigterm_telemetry` in `try`, and `_export_buffered_telemetry()` in `finally`. In `src/devops_cli/main.py`, `_record_command_exit` makes the labels first, and counts only when `claim_command_exit()` returns true.
  - Verification: `$ uv run pytest tests/telemetry/test_sigterm_export.py tests/commands/test_failed_command_record.py`
- [x] 1.3 In the three child cases, assert one `devops_cli_command_duration_seconds` point with the `command` label. Make the stdio case wait for `MESSAGES.mcp.starting_stdio`, not for any text on stderr.
  - Verification: `$ uv run pytest tests/telemetry/test_sigterm_export.py -k "streamable_http_mcp_server or service_serve_path or stdio_mcp_server"`
- [x] 1.4 Run the whole file 5 times in a row.
  - Verification: `$ for i in 1 2 3 4 5; do uv run pytest tests/telemetry/test_sigterm_export.py || break; done`

## 2. Documents

- [x] 2.1 Say that a command that counted its own exit adds no second count, and add the scenario "The command counted its exit before the handler runs", in the requirement "A SIGTERM that ends the process counts the command in flight once" of `command-telemetry`.
  - Verification: `$ uv run devops openspec validate command-telemetry --type spec --strict`
- [x] 2.2 In the SIGTERM sentences of `src/devops_cli/docs/generator.py`, say that a command that counted its own exit before the signal keeps that one count, and that its span still ends with `cli.status` set to `terminated`. Regenerate the page with `uv run devops docs generate` and commit `docs/TELEMETRY.md`.
  - Verification: `$ uv run devops docs generate` then `$ git diff --exit-code docs/TELEMETRY.md`
- [x] 2.3 Check the documents against the tree.
  - Verification: `$ uv run devops docs check`
- [x] 2.4 Name the window between the claim and the end of the two `emit` calls of `main.py` in the Risks of `design.md`, in the docstring of `src/devops_cli/telemetry/sigterm_export.py` and in the requirement of `command-telemetry`.
  - Verification: `$ uv run devops openspec validate --archived`

## Workflow follow-up

- This change does not close the window between the claim and the end of the two `emit` calls of `main.py`: #9487.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
