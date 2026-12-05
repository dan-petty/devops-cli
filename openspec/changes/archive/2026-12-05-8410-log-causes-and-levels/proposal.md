# Proposal: #8410

## Why

Log records of devops-cli lack the cause of a failure and use the wrong level (#8410). No document gave a rule for the levels or for the content of a record. The records in Loki show it:

- The warning `The renewal of the GitHub token failed; the kept token serves until it expires` repeats on each call until the token expires, and it drops the error and the reason of the lookup. Loki holds 675 of them in 7 days.
- A retry that the next attempt can fix logs at WARNING in six places.
- Five blocks of `ai/rag/qdrant.py` log an ERROR and then raise an error that holds the same text. `ai/rag/ingest.py` logs the failure again with its traceback.
- 17 calls of `logger.error` in an `except` block drop the traceback (Ruff `TRY400`).
- Some records name the failed class and not the failed thing, and a timeout record of the MCP dispatcher does not name the command.
- The Job lines go to stderr as plain text: Loki gives 22,912 lines of `devops-cli-job` the level `unknown` in 7 days. This change fixes the lines of the commands that `job_lines_to_stderr` wraps. The plain Rich lines of the implement phases, of `fix-checks` and of `fix-conflict`, and the line of the last-resort handler in a Job pod, stay plain (follow-up #8573).
- `cli_usage_error` is an event, and it logs at WARNING to pass the threshold of the log bridge.
- `configmap_changed` is an event, and it logs at WARNING for the same reason.
- The bridge drops each record of `devops_cli.telemetry`, and the handler on the root logger stops `logging.lastResort`, so a warning of the telemetry code, such as a full export queue, reaches no reader.
- A declined prompt (`typer.Abort`) ends in the ERROR record of an unhandled exception with a traceback (comment on #8410).

## What Changes

- `CONTRIBUTING.md` holds the level guide and the rules of a record: name the failed thing and its cause, keep the traceback, one record for each failure at the layer that handles it, and no event at WARNING to pass the bridge.
- `configmap_changed` logs at INFO on `devops_cli.k8s.configmap`, and the log bridge exports the INFO records of that logger. `k8s/README.md` says so. No dashboard, alert rule or query filters this record by level.
- `core/process.py` warns once for a run of failed renewals of the GitHub token, with the cause and the traceback. A renewal that works, or `reset_github_token`, ends the run.
- The retry records of `github/session_transport.py`, `github/rate_limiter.py`, `ai/rag/embeddings.py` and `ai/rag/qdrant.py` log at INFO.
- `ai/rag/qdrant.py` logs no ERROR before the `QdrantClientError` that it raises. `k8s/service_probe.py` logs the pod that stays after a failed probe in one helper, outside the `except` block, because that fault is a second one that no handler of the probe error sees.
- Each `logger.error` in an `except` block passes `exc_info=True`, except three records of a configuration fault, which keep their `# noqa: TRY400` with the reason. Ruff selects `TRY400`, so the rule holds for new code.
- `roadmap/alternatives.py` and `ai/mcp/dispatcher.py` name the repository and the command in their records.
- `job_lines_to_stderr` writes the round lines and the result line as JSON with `JsonLogFormatter` of the Service: the lines of the commands that it wraps have a level and a time. It wraps the stage phases and the steps `open`, `cleanup`, `premise`, `inherit`, `retitle`, `grade-check`, `docs-audit` and `pages-health`.
- `cli_usage_error` logs at INFO on `devops_cli.usage`, and the log bridge exports the INFO records of that logger.
- A handler on `devops_cli.telemetry` prints a warning of the telemetry code on stderr, as `logging.lastResort` does, when no other handler of the logger chain writes it.
- `_delegate` handles `typer.Abort` as a reported failure: exit code 1, an INFO record with the `error.type` `Abort`, and no traceback.
- The records and the Job lines are observable, so the change has a spec delta: the new capability `log-records`, one modified requirement of `command-telemetry`, one of `roadmap-stage/job` and one of `roadmap-job-grades`. The change fits one pull request.

## Capabilities

### New Capabilities

- `log-records`: the level guide, the content of a record and the cases above.

### Modified Capabilities

- `command-telemetry`: the log export keeps the INFO records of `devops_cli.usage` and `devops_cli.k8s.configmap`.
- `devops-configmap-change-record`: the `configmap_changed` record is at INFO.
- `roadmap-stage/job`: the result line of a stage Job goes to stderr as JSON.
- `roadmap-job-grades`: the report reads the JSON line of a Job pod, and keeps an old plain line readable.

## Impact

- `src/devops_cli/core/process.py`, `github/session_transport.py`, `github/rate_limiter.py`, `github/branch_protection.py`, `github/item_label_times.py`, `ai/rag/{embeddings,qdrant,ingest}.py`, `ai/review/pipeline.py`, `ai/mcp/dispatcher.py`, `k8s/service_probe.py`, `roadmap/{alternatives,job_result}.py`, `roadmap/implement/consecutive_failures.py`, `roadmap/stage/stage_job.py`, `sandbox/registry.py`, `server/service.py`, `telemetry/{logging_bridge,usage_errors}.py`, `main.py` and `lang/en/messages.py`.
- `pyproject.toml` selects Ruff rule `TRY400`.
- `CONTRIBUTING.md`, `docs/TELEMETRY.md`, `docs/roadmap/stage.md` and `docs/roadmap/job-success.md`.
- A Loki query that reads the plain Job line needs the JSON form. The queries of the dashboards and of `docs/roadmap/job-success.md` already read `message` of a JSON line first (`| json message | line_format "{{ or .message __line__ }}"`).
- Retry records at INFO leave the export of the bridge, so a Loki query for those warnings finds none.

## Feasibility

- `src/devops_cli/core/process.py` on `origin/main` at release 0.287.0: `_session_github_token` logs the fixed text with no cause. #8401 (merged as #8535) did not change that line.
- `uv run ruff check --select TRY400 --no-fix src` on the base: 17 hits in 13 files, listed by the command.
- Dropped from the issue: `github/secrets.py:157` has no log call on the base. `k8s/service_probe.py:533` and `:615` do not log the error that they raise: the logged fault is a pod that stays after the delete fails, which is a second fault, so the change keeps the record and moves it into a helper.
- Not in this change, because the file that it needs belongs to another change in flight: the end of the log-then-raise in the `github/rate_limiter.py` retry loop that #8511 rewrites.
- A record with no `exc_info` has `LogRecord.exc_info` set to `None`, so the formatter writes no traceback. The tests of this change assert `exc_info` of the captured record.

## Existing Tool Considered

The standard `logging` API (`logger.exception`, `exc_info=True`, levels) and Ruff (`TRY400`, `LOG`) cover the records and the guard. The issue names structlog (Apache-2.0 OR MIT, https://github.com/hynek/structlog) for key-value context, exception rendering and a JSON renderer. The change does not adopt it: the Service already has `JsonLogFormatter` and `TraceCorrelationFilter`, and the Job lines reuse them, so a second renderer would add a second format and a migration of each `logger` call for no record that the first form lacks. The cost to build the same on structlog is about 150,000 tokens and two days for the migration of 555 log calls, and the standard API gives the same result at no cost. The change deletes the plain-text handler of `job_lines_to_stderr`.

A direct `logging.lastResort.handle` call in `OTelLoggingHandler.emit` is the stdlib route. The change rejects it, because the Service JSON handler on `devops_cli` would then write the record twice.
