# Design

## Decisions
`Severity` and the label name `SEVERITY_LABEL` live in `src/devops_cli/telemetry/severity.py`, a module with no import of the project, so the SIGTERM handler imports it at no cost.

A command: status `ok` or `verdict` is `ok`, or `warning` when the run logged a record at WARNING. A usage error, an exit that the command printed itself, a terminated command, a `DevOpsCLIError` and a declined prompt are `handled_error`. Any other uncaught exception is `unhandled_error`.

A tool call: `ok` and `empty` are `ok`. The error classes `model_error` and `output_cap` are `unhandled_error`. Every other error class, and a refusal, is `handled_error`. A later error class is handled until it is listed as unhandled.

A service job: `success` is `ok` or `warning`. `stopped` is `handled_error`. `error` is `handled_error` for a `DevOpsCLIError`, which includes `SharedStateUnavailableError`, and `unhandled_error` for any other exception.

`WarningCountHandler` on the root logger counts the records from WARNING up to below ERROR into a `ContextVar` that a run starts and ends. `_log_failed_command` writes the failure of a command at ERROR, so a failure is not also a warning.

## Rejected alternatives
A count at each call site that logs a warning: it misses new sites. A change of the `status` values: it breaks the alerts and the dashboards that read them.
