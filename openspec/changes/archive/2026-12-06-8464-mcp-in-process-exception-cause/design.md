# Design

## Decisions

- **Read `Result.exception` after `runner.invoke` and reuse `_dispatch_error_response`**: When `res` is returned by `CliRunner.invoke(..., env=env)` with default `catch_exceptions=True`, Click catches command exceptions into `res.exception`. Checking `isinstance(exc, Exception) and not isinstance(exc, SystemExit)` passes command exceptions to the shared `_dispatch_error_response(exc, sub_args, app)` helper alongside the existing `except Exception` branch, preserving any output captured before the raise.
- **Treat `SystemExit` as a normal exit**: Click stores `SystemExit` in `Result.exception` for normal `typer.Exit(code)` / `sys.exit(code)` exits; skipping `SystemExit` keeps the exit code and command output intact without emitting a false warning.

## Rejected alternatives

- **Pass `catch_exceptions=False` to `runner.invoke`**: `_invoke_on_thread` only catches a fixed tuple of exception classes, so any exception outside that list would escape or fail differently and any prior captured `CliRunner` output would be discarded.
- **Format every non-None `Result.exception` regardless of type**: Would turn normal `typer.Exit(code=2)` exits into exit code `1` execution errors and drop command usage/error output.
