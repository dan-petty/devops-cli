# Proposal

## Why

A `devops` process that SIGTERM ends under `tini` exports no command metric and leaves its `cli.<command>` span open (#9219). The SIGTERM handler exports, then restores `SIG_DFL` and raises the signal again. So `main.py` never reaches the code that counts the command.

Since #8414 put `tini` in front of `devops`, the `devops-mcp-server` and `roadmap-service` pods lost their exit series.

0 of the 29 `mcp-server` pods that exited after 2026-12-04 15:09 UTC exported a command metric, against 9 of 9 that exited before 15:12 UTC. The `serve` command of the Service holds one `status="error"` series for 28 pods.

## What Changes

- `src/devops_cli/telemetry/sigterm_export.py`: a module-level record of the command in flight (its name, its start time and its open span). The signal handler reads and takes it. One `command_labels` function builds the labels of a command count for both exit paths.
- `src/devops_cli/telemetry/sigterm_export.py`: `SigtermExport.__call__` takes the record when the handler before it is the default action. The export thread then emits `devops_cli_command_total` with `status="terminated"` and `devops_cli_command_duration_seconds`. It sets `cli.status` on the open span and ends it. Then it flushes the buffered telemetry.
- `src/devops_cli/main.py`: `_delegate` records the command in flight before it calls `command.main`. It clears the record in its `finally` block. Its four count sites fold into one `_record_command_exit` helper. The helper emits nothing when the SIGTERM handler already recorded the exit.
- `src/devops_cli/telemetry/tracer.py`: `SpanHandle.end()` ends the wrapped span once, with a new `_ended` field. So the export thread and the `span` context manager can both end it. The `finally` of `span` calls it instead of the SDK `end()`.
- `src/devops_cli/telemetry/instruments.py` and `src/devops_cli/docs/generator.py`: the description of `devops_cli_command_total` lists `terminated` among its status values. The SIGTERM sentence of the telemetry page names the new status. `docs/TELEMETRY.md` is generated from both, so `uv run devops docs generate` rewrites it.
- `tests/telemetry/test_sigterm_export.py` and a new `tests/support/sigterm_commands.py`: four in-process cases for the handler, and three child cases. The child cases start `devops mcp serve --transport streamable-http`, the `UvicornStarter` path of `devops serve` and `devops mcp serve --transport stdio`. They send SIGTERM and read a loopback OTLP receiver.

The change carries a spec delta because it adds an observable value. A consumer of `devops_cli_command_total` reads the new `status="terminated"` series. A consumer of the spans reads `cli.status="terminated"` on a `cli.<command>` span. The telemetry page states the new value for a person who reads the docs.

A command that returns keeps its one series and its span. No message of a command changes. So nothing else that a consumer observes changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `command-telemetry`: the command in flight is recorded. A SIGTERM that ends the process counts the command once with `status="terminated"` and ends its span. A handler that is not the default action records no terminated exit. The telemetry page names the new status.

## Impact

- `src/devops_cli/telemetry/sigterm_export.py`, `src/devops_cli/main.py`, `src/devops_cli/telemetry/tracer.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md` (generated), `tests/telemetry/test_sigterm_export.py`, `tests/support/sigterm_commands.py` (new).
- The series `devops_cli_command_total{status="terminated"}` and the span attribute `cli.status="terminated"` are new. The 10 selectors of `devops_cli_command_total` in `k8s/devops/dashboards/*.json` and `k8s/devops/monitoring/prometheus-rules-values.yaml` keep their result. The exception is that a terminated command now counts in the 7 selectors that do not filter on status. The 3 selectors that filter on status name only `status="error"`, so no alert and no error panel changes.
- Each pod whose command SIGTERM ends gains the series at its next rollout, because every command runs through the one `_delegate` call (see Feasibility). No dependency, no configuration key and no command line changes.

This change fits one pull request.

## Feasibility

The premise holds against the real system of the plan run:

- `Dockerfile:163`, `Dockerfile:235` and `Dockerfile:266` start each image with `ENTRYPOINT ["tini", "--", "devops"]`. So `devops` is not PID 1 in the MCP server image, the Service image or the Job image.
- uvicorn 0.56.0, pinned at `pyproject.toml:40`, restores the handler that it found and raises the captured signal again in `Server.capture_signals` (`uvicorn/server.py:329-346`). `src/devops_cli/ai/mcp/remote.py:161` and `src/devops_cli/server/start.py:73` are the two `uvicorn.run` calls that reach it.
- `SigtermExport.__call__` (`src/devops_cli/telemetry/sigterm_export.py:84-112`) exports in a thread, sets `SIG_DFL` and calls `signal.raise_signal(signum)` at line 112.
- A probe of 2026-12-10 started each of the three server paths in a child process of this tree. It used `python -c "from devops_cli.entry import main; main([...])"`, `PYTHONPATH=src`, `DEVOPS_CLI_TELEMETRY_ENDPOINT` naming a loopback OTLP/HTTP receiver, and `DEVOPS_CLI_TELEMETRY_ENABLED=true`.
  - `devops telemetry logfire` in the same harness exported `devops_cli_command_total{command="telemetry",status="ok"}`.
  - Three server runs each ended with return code `-15` and sent the receiver no metric and no span. These were `devops mcp serve --transport streamable-http` after `/healthz` answered, the `devops serve` path after `/healthz` answered, and `devops mcp serve --transport stdio` after its starting line.
- `uv run devops docs generate` leaves `git status --short` empty on `origin/main`, so the docs task of this change has a check that can fail.
- The set of commands that SIGTERM ends: `_delegate` holds the only `command.main` call that opens a `cli.<command>` span (`src/devops_cli/main.py:265`). The help path at line 223 opens none. So one record covers each command.
- The readers of the metric are 10 selectors. 3 of them filter on status, and each names only `error` (`grep -rno 'devops_cli_command_total{[^}]*}' k8s/devops/dashboards/*.json k8s/devops/monitoring/*.yaml`).

## Existing Tool Considered

The alternatives check of the issue (2026-12-09) gives verdict `none` and names no tool. Its five searches found no open, maintained library that records a command exit metric and ends the command span when SIGTERM ends the process.

The check of the same day re-ran the five searches. It listed the two libraries that it read, `opentelemetry-sdk` and `Kludex/uvicorn`. The issue rules out each:

- uvicorn has no option that stops the second raise.
- A `uvicorn.Server` subclass changes only the two uvicorn paths and no stdio server.
- The OpenTelemetry SDK has no hook that runs after `SIG_DFL` ends the process, and `atexit` does not run either.

So the change builds the record and reuses the SIGTERM export thread that the tree already has. Written cost to build, keep and fix this code until it matches a tool: about 40,000 tokens and 4 hours. The code is one module-level record, five small functions, two thread helpers and one `end()` method. The tests are the three child cases and four in-process cases.

Internal code the change deletes or replaces:

- The four `emit(COMMAND_TOTAL, ...)` / `emit(COMMAND_DURATION, ...)` pairs of `src/devops_cli/main.py` fold into one `_record_command_exit` helper. They are 8 calls at lines 279-287, 307-308, 320-325 and 347-348.
- The `emit` names of the local import of `_delegate` (`src/devops_cli/main.py:232`) go away, because the helper imports them. The module load stays, so the SIGTERM handler finds `devops_cli.telemetry.instruments` in `sys.modules`.
- The `sdk_span.end()` call of the `finally` of `span` (`src/devops_cli/telemetry/tracer.py:1461`) becomes `handle.end()`.
