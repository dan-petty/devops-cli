# Tasks

## 1. Behavior: a command that SIGTERM ends counts once and ends its span

- [ ] 1.1 Add `tests/support/sigterm_commands.py`: a Typer app with one `terminate` command that appends `command_exit_recorded()` to a module list, calls `SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)`, appends `command_exit_recorded()` again and returns 0. Write the four in-process cases in `tests/telemetry/test_sigterm_export.py`, each importing the handler module in its body: `test_sigterm_with_no_command_in_flight_records_no_command_total`, `test_a_python_handler_or_sig_ign_records_no_terminated_command_total` (a callable and `SIG_IGN`, through the existing `signal_recorder`), `test_sigterm_of_a_command_in_flight_ends_its_span_terminated` (an open `trace_span` that `otlp.spans` holds with `cli.status`), and `test_the_handler_takes_the_command_in_flight_once_so_the_exit_counts_one_terminated_command_total` (the stub registered as `stub` on the root app, as `tests/commands/test_failed_command_record.py:26-40` does). The span case and the record-once case fail on `origin/main`; the two guard cases pass there, because the base handler records nothing, and they hold the new behavior to its bounds.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "with_no_command_in_flight or records_no_terminated_command_total or ends_its_span_terminated or takes_the_command_in_flight_once"`
- [ ] 1.2 Write the three child cases in `tests/telemetry/test_sigterm_export.py`: a loopback OTLP/HTTP receiver in the test process, decoding each POST with `decode_export` as `tests/telemetry/test_otlp_exporter_contract.py:41-80` does; the child started as `[sys.executable, "-c", "from devops_cli.entry import main; main([...])"]` with `cwd=tmp_path`, `PYTHONPATH` naming `src`, `DEVOPS_CLI_TELEMETRY_ENDPOINT` naming the receiver and `DEVOPS_CLI_TELEMETRY_ENABLED=true`; `@pytest.mark.live("python")` and `@pytest.mark.real_sleep`; each waits on a condition and never on a fixed sleep. `test_sigterm_of_the_streamable_http_mcp_server_records_a_terminated_command_total` binds a free port, waits for `/healthz` to answer, sends SIGTERM and expects `command="mcp"` with `status="terminated"`. `test_sigterm_of_the_service_serve_path_records_a_terminated_command_total` does the same for `devops serve` and expects `command="serve"`. `test_sigterm_of_the_stdio_mcp_server_records_one_terminated_command_total` keeps `stdin` a pipe, waits for the starting line of the stdio server in a file that holds its stderr, sends SIGTERM and expects exactly one `command="mcp"` point with `status="terminated"`. Each case fails on `origin/main`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "streamable_http_mcp_server or service_serve_path or stdio_mcp_server"`
- [ ] 1.3 In `src/devops_cli/telemetry/sigterm_export.py`, add `CommandInFlight` (the name, the start time and the span), the module-level record, `record_command_in_flight`, `take_command_in_flight`, `command_exit_recorded`, `clear_command_in_flight` and `command_labels`. In `SigtermExport.__call__`, take the record when `stop` is true and pass it to the export thread; add `_export_sigterm_telemetry(record)` and `_record_terminated_exit(record)`, which sets `cli.status` to `terminated` and ends the span, then emits `COMMAND_TOTAL` with `command_labels(record.name, "terminated")` and `COMMAND_DURATION` with `{"command": record.name}`, then calls `_export_buffered_telemetry()`. Reach the instruments through `sys.modules.get("devops_cli.telemetry.instruments")`, as `_export_buffered_telemetry` reaches the tracer.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "with_no_command_in_flight or records_no_terminated_command_total or takes_the_command_in_flight_once"`
- [ ] 1.4 In `src/devops_cli/telemetry/tracer.py`, add the idempotent `SpanHandle.end()` of the design and make the `finally` of `span` call `handle.end()` at line 1454 instead of `sdk_span.end()`, so the export thread and the context manager end one span once.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "ends_its_span_terminated"` and `$ uv run pytest -n 4 tests/telemetry/test_otlp_export.py tests/telemetry/test_telemetry.py`
- [ ] 1.5 In `src/devops_cli/main.py`, record the command in flight before `command.main` at line 259 with the `start_time` of line 237 and the span handle of the `with` block, and clear the record first in the `finally` at line 355. Add `_record_command_exit(command_name, status, duration)` and call it from the four count sites (lines 273-281, 301-302, 314-319, 341-342), so a command whose exit the SIGTERM handler recorded adds no second count; drop the local `emit` import of line 226.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "takes_the_command_in_flight_once"` and `$ uv run pytest -n 4 tests/commands/test_failed_command_record.py`
- [ ] 1.6 Run the whole file, so the in-process and the three child cases pass together.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py`

## 2. Documents: the telemetry page names the terminated status

- [ ] 2.1 List the status values in the description of `devops_cli_command_total` at `src/devops_cli/telemetry/instruments.py:75`, and say in the SIGTERM sentence of `src/devops_cli/docs/generator.py:1326` that the command in flight is counted with the status `terminated` and that its span ends. Regenerate the page with `uv run devops docs generate` and commit `docs/TELEMETRY.md`.
  - Verification: `$ uv run devops docs generate` then `$ git diff --exit-code docs/TELEMETRY.md` and `$ grep -q terminated docs/TELEMETRY.md`
- [ ] 2.2 Check the generated documentation against the tree.
  - Verification: `$ uv run devops docs check`

## 3. The change passes the checks of the repository

- [ ] 3.1 Run the lint target of the repository on the whole tree.
  - Verification: `$ make lint`
- [ ] 3.2 Run the suites of the code and the document that this change touches.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/ tests/docs/`

## Workflow follow-up

- Pending an agent: after the release and the second rollout of `devops-mcp-server`, run `uv run devops prometheus query 'count(last_over_time(devops_cli_command_total{job="devops-mcp-server",command="mcp",status="terminated"}[1d]))'` between that rollout and 7 days after it, and post the value it returns in one comment on #9219; the check passes when the value is at least 1.
- Pending an agent: after the release and the second rollout of `roadmap-service`, run `uv run devops prometheus query 'count(last_over_time(devops_cli_command_total{job="roadmap-service",command="serve",status="terminated"}[1d]))'` between that rollout and 7 days after it, and post the value it returns in one comment on #9219; the check passes when the value is at least 1.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
