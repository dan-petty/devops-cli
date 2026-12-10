# Design

## Decisions

- **Options 1 and 2 of the issue together.** They follow the decisions of #1996, #2024 and #8408 and need no new design decision.
- **One function gives the wrapped error.** `wrapped_error` in `src/devops_cli/core/cli.py` follows `__cause__`, else an unsuppressed `__context__`, while the error is an exit. `error_type` and the tracer use it, so the span and the record of #8408 name the same class. The tracer imports it in the function, as it imports Typer, so the import of the tracer stays small.
- **The group span takes the class from the command run.** Click returns the exit code of the command and drops the error, so `_delegate` sets `error.type` from `COMMAND_RUN` before it raises. The tracer keeps an `error.type` that the caller set when the exit wraps no error. The `finally` block of `_delegate` resets `COMMAND_RUN`, so the read comes before the raise.
- **The message of the error is on the span of the command only.** The group span gets the class and no message, because `COMMAND_RUN` holds no message (#8408).
- **`cli.error` stays beside `error.message`.** The first criterion of #9281 asks for a masked `error.message` and `cli.error` on the span.
- **The sample of an unchecked child comes from stderr only.** A caller with `check=False` can expect a non-zero exit, so the span keeps its status and gets no `error` attribute.

## Rejected alternatives

- **Option 3 of #9281, a span event in `print_error`.** The design of #8408 (`openspec/changes/archive/2026-12-04-8408-log-failed-command-records/design.md:14`) rejected a record at each `print_error` site. A message can quote an argument that `mask_secrets` does not find, which is against #1996.
- **Fall back to stdout for the sample of an unchecked child.** `kubectl diff` and `tofu plan -detailed-exitcode` exit non-zero with their full output on stdout. The sample would put a diff or a plan in Tempo.
- **Set the status of an unchecked failed child to error.** `run_gh` (`src/devops_cli/github/rate_limiter.py`) runs each `gh` call with `check=False` and raises later itself. A child that the caller expects to exit non-zero would then count as an error span.
