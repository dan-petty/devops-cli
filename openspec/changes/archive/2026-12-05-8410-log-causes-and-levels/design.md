# Design

## Decisions

- **One warning for a run of failed renewals.** `_renewal_failure_logged` holds the permission keys whose failure is logged. `_log_failed_renewal` logs the first failure with the error as `exc_info` and its text, or the reason of the lookup when no error came. A renewal that works removes the key, and `reset_github_token` clears the set. The set lives in the module as the tokens do, under `_GITHUB_TOKEN_LOCK`.
- **Retries are INFO.** A retry is an event of the run. The error of the last attempt is raised and reaches its handler, which logs it once.
- **No log before a raise.** The `QdrantClientError` of each block holds the collection, the field or the alias and `_error_text(exc)`. `ingest.py` is the layer that handles the error of a repository and goes on with the next one, so it keeps its record.
- **A second fault keeps its record.** `_delete_pod_after_error` deletes the pod of a failed probe and logs the pod that stays. The caller raises the probe error, so no handler sees the delete failure. The helper sits outside the `except` block, which is where `TRY400` looks.
- **`exc_info=True`, and `noqa` for a configuration fault.** `TRY400` accepts only `exc_info=True`. The three records that drop the traceback of a configuration fault (`roadmap-service-logs`, "Configuration-only failure traceback suppression") keep a `# noqa: TRY400` with the reason in a comment.
- **Job lines reuse the Service formatter.** `job_lines_to_stderr` builds the handler with `JsonLogFormatter`, `TraceCorrelationFilter` and `RepoContextFilter`, as `service_log_config` does. The queries already read `message` of a JSON line.
- **The usage record is an INFO event.** `USAGE_ERROR_LOGGER` is in `_INFO_EVENT_LOGGERS`, as the job result and the command result are, and the logger sets its own level to INFO, because the level of the root logger would drop the record.
- **The telemetry handler asks the logger chain.** `_TelemetryLastResortHandler` walks the handlers from the logger of the record up the chain while `propagate` holds. It prints through `logging.lastResort` only when no handler other than itself, the bridge or a `NullHandler` gets the record. The Service has its JSON handler on the `devops_cli` logger, so it prints nothing twice.
- **`typer.Abort` is a reported failure.** `_failure_of` returns the exit code, the message and the exception to log. A declined prompt gives exit code 1, the message `Aborted!` and no exception, so `_log_failed_command` writes an INFO record.

## Rejected alternatives

- **Adopt structlog.** It gives key-value records, but `server/json_logs.py` already gives the JSON form and the trace ids to the Service, and the Job lines now use it. `git grep -nE "logger\.(info|warning|error|exception|debug)\(" -- src` finds 555 call sites that a migration touches, and no requirement of the issue needs a field that `extra=` does not give.
- **Export the telemetry records through the bridge.** The recursion guard is a thread-local flag, and an export that fails on a worker thread logs from that thread, so the records would loop through the exporter across threads. A stderr handler has no exporter.
- **Log the renewal failure on each call at DEBUG.** It hides the cause until someone raises the level. A warning for the start of the run shows the state change and costs one record.
- **Remove `# noqa: TRY400` with `exc_info=None`.** `uv run ruff check --select TRY400` still reports `logger.error(..., exc_info=x)` for a value of `x` other than `True`, so the guard would need a per-file ignore for the whole file.
