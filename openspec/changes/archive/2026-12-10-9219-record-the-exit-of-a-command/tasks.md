# Tasks

## 1. Behavior: a command that SIGTERM ends counts once and ends its span

- [x] 1.1 Add `tests/support/sigterm_commands.py`: a Typer app with one `terminate` command. The command appends `command_exit_recorded()` to a module list. It calls `SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)`, appends `command_exit_recorded()` again and returns 0. `command_exit_recorded` does not exist before task 1.3. So the helper imports it inside the body of `terminate` and not at module level. The helper module then imports on `origin/main`, and the record-once case fails when the command runs.
  - Write the four in-process cases in `tests/telemetry/test_sigterm_export.py`. Each case imports the handler module in its body. The cases are:
    - `test_sigterm_with_no_command_in_flight_records_no_command_total`.
    - `test_a_python_handler_or_sig_ign_records_no_terminated_command_total`. It uses a callable and `SIG_IGN`, through the existing `signal_recorder`.
    - `test_sigterm_of_a_command_in_flight_ends_its_span_terminated`. It uses an open `trace_span` that `otlp.spans` holds with `cli.status`.
    - `test_the_handler_takes_the_command_in_flight_once_so_the_exit_counts_one_terminated_command_total`. It uses the stub registered as `stub` on the root app, as `tests/commands/test_failed_command_record.py:26-40` does.
  - The span case and the record-once case fail on `origin/main`. The two guard cases fail there too, on the import of the new names, because the base handler has no command record. They hold the new behavior to its bounds.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "with_no_command_in_flight or records_no_terminated_command_total or ends_its_span_terminated or takes_the_command_in_flight_once"`
- [x] 1.2 Write the three child cases in `tests/telemetry/test_sigterm_export.py`.
  - The test process holds a loopback OTLP/HTTP receiver. It decodes each POST with `decode_export`, as `tests/telemetry/test_otlp_exporter_contract.py:41-80` does.
  - The child starts as `[sys.executable, "-c", "from devops_cli.entry import main; main([...])"]` with `cwd=tmp_path`. `PYTHONPATH` names `src`. `DEVOPS_CLI_TELEMETRY_ENDPOINT` names the receiver. `DEVOPS_CLI_TELEMETRY_ENABLED=true`.
  - Each case carries `@pytest.mark.live("python")` and `@pytest.mark.real_sleep`. Each waits on a condition and never on a fixed sleep.
  - `test_sigterm_of_the_streamable_http_mcp_server_records_a_terminated_command_total` holds a free port and waits for `/healthz` to answer. It sends SIGTERM and expects `command="mcp"` with `status="terminated"`.
  - `test_sigterm_of_the_service_serve_path_records_a_terminated_command_total` does the same for `devops serve` and expects `command="serve"`.
  - `test_sigterm_of_the_stdio_mcp_server_records_one_terminated_command_total` keeps `stdin` a pipe and closes it at teardown. It waits for the starting line of the stdio server in a file that holds its stderr, then sends SIGTERM. It expects exactly one `command="mcp"` point with `status="terminated"`.
  - The port fixture binds a socket with `SO_REUSEADDR` and does not listen on it. The network floor of `tests/conftest.py` then lets the test reach the server that the child binds on that port.
  - Each case fails on `origin/main`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "streamable_http_mcp_server or service_serve_path or stdio_mcp_server"`
- [x] 1.3 In `src/devops_cli/telemetry/sigterm_export.py`, add these names:
  - `CommandInFlight` (the name, the start time and the span).
  - The module-level record.
  - `record_command_in_flight`, `take_command_in_flight`, `command_exit_recorded`, `clear_command_in_flight` and `command_labels`.
  - In `SigtermExport.__call__`, take the record when `stop` is true and pass it to the export thread.
  - Add `_export_sigterm_telemetry(record)` and `_record_terminated_exit(record)`. `_record_terminated_exit` sets `cli.status` to `terminated` and ends the span. Then it emits `COMMAND_TOTAL` with `command_labels(record.name, "terminated")` and `COMMAND_DURATION` with `{"command": record.name}`. `_export_sigterm_telemetry` then calls `_export_buffered_telemetry()`.
  - Reach the instruments through `sys.modules.get("devops_cli.telemetry.instruments")`, as `_export_buffered_telemetry` reaches the tracer.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "with_no_command_in_flight or records_no_terminated_command_total or takes_the_command_in_flight_once"`
- [x] 1.4 In `src/devops_cli/telemetry/tracer.py`, add the idempotent `SpanHandle.end()` of the design. Add the field `_ended: bool` to the field list of `SpanHandle` (lines 343-347) and set `obj._ended = False` in `SpanHandle.__new__`. Make the `finally` of `span` call `handle.end()` at line 1461 instead of `sdk_span.end()`. Then the export thread and the context manager end one span once.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "ends_its_span_terminated"` and `$ uv run pytest -n 4 tests/telemetry/test_otlp_export.py tests/telemetry/test_telemetry.py`
- [x] 1.5 In `src/devops_cli/main.py`, record the command in flight before `command.main` at line 265. Use the `start_time` of line 243 and the span handle of the `with` block. Clear the record first in the `finally` at line 364.
  - Add `_record_command_exit(command_name, status, duration)`. Call it from the four count sites (lines 279-287, 307-308, 320-325, 347-348). Then a command whose exit the SIGTERM handler recorded adds no second count.
  - Drop the names `COMMAND_DURATION`, `COMMAND_TOTAL` and `emit` from the local import of line 232. Keep the load of `devops_cli.telemetry.instruments` there, for example with `importlib.import_module`. The handler reaches that module through `sys.modules` (design Decision 2), so the module must be loaded before the command runs.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py -k "takes_the_command_in_flight_once"` and `$ uv run pytest -n 4 tests/commands/test_failed_command_record.py`
- [x] 1.6 Run the whole file, so the in-process and the three child cases pass together.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py`

## 2. Documents: the telemetry page names the terminated status

- [x] 2.1 List the status values in the description of `devops_cli_command_total` at `src/devops_cli/telemetry/instruments.py:75`. In the SIGTERM sentence of `src/devops_cli/docs/generator.py:1326`, say that the command in flight is counted with the status `terminated` and that its span ends. Regenerate the page with `uv run devops docs generate` and commit `docs/TELEMETRY.md`.
  - Verification: `$ uv run devops docs generate` then `$ git diff --exit-code docs/TELEMETRY.md` and `$ grep -q terminated docs/TELEMETRY.md`
- [x] 2.2 Check the generated documentation against the tree.
  - Verification: `$ uv run devops docs check`

## 3. The change passes the checks of the repository

- [x] 3.1 Run the lint target of the repository on the whole tree.
  - Verification: `$ make lint`. Every hook passed except `ast-grep scan`, which hit its `timeout 10` in this pod with the whole tree and passed on the changed files.
- [x] 3.2 Run the suites of the code and the document that this change touches.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/ tests/docs/`

## Workflow follow-up

- Pending an agent: after the release and the second rollout of `devops-mcp-server`, run `uv run devops prometheus query 'count(last_over_time(devops_cli_command_total{job="devops-mcp-server",command="mcp",status="terminated"}[1d]))'`. Run it between that rollout and 7 days after it. Post the value in one comment on #9219. The check passes when the value is at least 1.
- Pending an agent: after the release and the second rollout of `roadmap-service`, run `uv run devops prometheus query 'count(last_over_time(devops_cli_command_total{job="roadmap-service",command="serve",status="terminated"}[1d]))'`. Run it between that rollout and 7 days after it. Post the value in one comment on #9219. The check passes when the value is at least 1.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
