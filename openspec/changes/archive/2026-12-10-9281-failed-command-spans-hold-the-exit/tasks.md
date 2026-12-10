# Tasks

## 1. The cause of a failed command

Kind: behavior. Changes: `tests/support/failing_commands.py`, `tests/commands/test_failed_command_record.py`, `src/devops_cli/core/cli.py`, `src/devops_cli/telemetry/tracer.py`, `src/devops_cli/main.py`.

- [x] 1.1 Tests fail first: an exit from a `ValueError` with a token gives the spans of the command and its group the class and the masked message, and an exit with no error gives `_OTHER` and no message.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_failed_command_record.py`
- [x] 1.2 `wrapped_error` gives the error that an exit wraps. The tracer, `_record_cli_failure` and `_delegate` use it and the command run.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_failed_command_record.py tests/ai/agents/test_security_sandbox_and_protection.py tests/telemetry/test_telemetry.py`

## 2. The sample of an unchecked child that fails

Kind: behavior. Changes: `tests/core/test_process.py`, `tests/support/fakes/otlp.py`, `src/devops_cli/core/process.py`.

- [x] 2.1 A test fails first: a `check=False` child that exits 1 with a token on stderr gives a masked `subprocess.error_sample` and the status OK.
  - Verification: `$ uv run pytest -n 4 tests/core/test_process.py`
- [x] 2.2 `_record_outcome` writes the masked stderr sample, and the event `subprocess_failed` with the exit code only, for each non-zero exit.
  - Verification: `$ uv run pytest -n 4 tests/core/test_process.py tests/core/test_process_contract.py`

## 3. Documents

Kind: documents. Changes: `docs/TELEMETRY.md` (through `src/devops_cli/docs/generator.py` and `devops docs generate`).

- [x] 3.1 `docs/TELEMETRY.md` names the error of a reported failure on the command spans and the sample of a child that exits non-zero.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: the TraceQL search `{ resource.service.name = "devops-cli" && resource.service.version = "<release>" && (span.error.type = "Exit" || span.cli.error = "1") }` returns 0 spans, and `{ resource.service.name = "devops-cli" && resource.service.version = "<release>" && name =~ "cli\\..*" && status = error }` returns at least 1 trace. Search the 24 h after the first release with the fix is in the runner image. The review agent posts both counts in one comment on #9281.
- Pending an agent: the TraceQL search `{ resource.service.name = "devops-cli" && resource.service.version = "<release>" && name = "subprocess.gh" && span.subprocess.status = "non_zero" && span.subprocess.stderr_bytes > 0 && span.subprocess.error_sample = nil }` returns 0 spans. Search the same 24 h as the check above. The review agent posts the count of the failed runs of that 24 h that still have no cause in the same comment, as the input for option 3 of #9281 in a new issue.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
