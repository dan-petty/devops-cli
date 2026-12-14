# Change: Print masked traceback to stderr for unexpected errors in cluster jobs (#9842)

## Why
A cluster Job that fails with an unexpected exception currently logs only the single line `✗ UNEXPECTED_ERROR: <message>`. The traceback leaves the process only in the OTel `exception.stacktrace` attribute, which is absent from Job container logs and truncated in Tempo, forcing offline reproduction to locate the failing frame.

## What Changes
- Add `_print_unexpected_traceback` in `src/devops_cli/main.py` using `runs_in_cluster()` (`KUBERNETES_SERVICE_HOST`), `traceback.format_exception`, and `write_stderr` (which masks secrets).
- Call `_print_unexpected_traceback(failure.unhandled)` in `_delegate` right after `print_error(failure.message, safe=True)`.
- Skip tracebacks on workstations, for `DevOpsCLIError` subclasses, and for declined prompts (`None` from `typer.Abort`).
- Add unit and entry-point tests in `tests/commands/test_command_error_exit.py`.

## Impact
- Affected specs: `command-error-exit`
- Affected code: `src/devops_cli/main.py`
- Affected tests: `tests/commands/test_command_error_exit.py`
