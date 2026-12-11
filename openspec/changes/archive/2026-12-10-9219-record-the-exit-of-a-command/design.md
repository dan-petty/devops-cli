# Design

## Context

- `src/devops_cli/main.py:247-261` opens `cli.<command>` with `trace_span`. `main.py:265` is the only `command.main` call that opens such a span.
- Four sites count the command: `main.py:279-287`, `307-308`, `320-325` and `347-348`. They run after `command.main` returns. `main.py:364-368` flushes in the `finally`.
- `SigtermExport.__call__` (`src/devops_cli/telemetry/sigterm_export.py:84-112`) starts the export thread. It waits `DEFAULT_CHILD_STOP_GRACE_SECONDS` (`src/devops_cli/config/defaults.py:1379`, 6.0 s) for that thread.
- Then, when the handler before it is the default action, it sets `SIG_DFL` and raises the signal at line 112. `_export_buffered_telemetry` (`sigterm_export.py:54-59`) flushes the tracer for `_EXPORT_SECONDS` (5.0 s).
- uvicorn 0.56.0 `Server.capture_signals` (`uvicorn/server.py:329-346`) restores the handler it found. It then raises the captured signal again.
- So `devops serve` (`src/devops_cli/server/start.py:73`) and `devops mcp serve --transport streamable-http` (`src/devops_cli/ai/mcp/remote.py:161`) reach `SigtermExport` a second time with `SIG_DFL` before it. A stdio MCP server reaches it directly.
- The tree already has these test aids:
  - a fake collector in process (`otlp` fixture, `tests/support/fakes/otlp.py`);
  - a loopback OTLP/HTTP receiver (`tests/telemetry/test_otlp_exporter_contract.py:41-80`);
  - a real child interpreter (`tests/telemetry/test_sigterm_export.py:42-74`, `152-182`);
  - a patch of `signal.raise_signal` (`tests/telemetry/test_sigterm_export.py:185-209`);
  - a stub command module on the root app (`tests/commands/test_failed_command_record.py:26-40`, `tests/support/failing_commands.py`).
- Two other active changes edit `_delegate`. One moves `start_time` before the import of the command module. One adds the status values `verdict` and `usage` and the labels `caller` and `version` to `devops_cli_command_total`.
- Whichever merges second resolves the conflict and keeps both behaviors: one `start_time`, and a terminated point with the same labels as the other exits.
- A SIGTERM that ends the process runs the handler between bytecodes of the main thread. The main thread may hold a lock of the tracer, the meter or an import. The handler must not wait on any of them.

## Goals / Non-Goals

**Goals:**

- Record one `devops_cli_command_total` point with `status="terminated"` and one `devops_cli_command_duration_seconds` point for a command that SIGTERM ends with the default action, exactly once.
- End the open `cli.<command>` span with `cli.status="terminated"` on that signal.
- Keep the exit record of every other path as it is. These paths are a command that returns, raises or stops on a usage error. Another path is a SIGTERM whose handler before is a Python callable or `SIG_IGN`.
- Prove the behavior end to end for the three server paths of the issue. Prove it in process for the branches that a real signal cannot reach in a test.

**Non-Goals:**

- No change to the SIGTERM of a child process (`stop_children`, #8514), to the grace period, or to the export thread's deadline.
- No `verdict`/`usage` status values and no `caller`/`version` labels; the other active change of `_delegate` adds them.
- No change to a dashboard panel, an alert rule or a manifest: the new value adds a series and moves no existing one.
- No record for a help query: a help query opens no command span and no command span ends there.

## Decisions

### 1. The command in flight is one module-level record in `sigterm_export.py`

`src/devops_cli/telemetry/sigterm_export.py` holds:

```python
@dataclass(frozen=True)
class CommandInFlight:
    """The command that runs now: its name, the time it started and its open span."""

    name: str
    start_time: float
    span: Any


_COMMAND_IN_FLIGHT: CommandInFlight | None = None
_COMMAND_EXIT_RECORDED = False


def record_command_in_flight(name: str, start_time: float, span: Any) -> None: ...
def take_command_in_flight() -> CommandInFlight | None: ...   # returns it and clears it
def command_exit_recorded() -> bool: ...                       # the handler took this command's record
def clear_command_in_flight() -> None: ...                     # the finally of `_delegate`
def command_labels(name: str, status: str) -> dict[str, str]:  # {"command": name, "status": status}
```

The handler and `main.py` both import this module, so neither needs a new import at signal time. A record in `main.py` would make the handler import `main`. That import can wait on the import lock that the interrupted main thread holds.

`take_command_in_flight` sets `_COMMAND_EXIT_RECORDED`. `record_command_in_flight` and `clear_command_in_flight` reset it. So `command_exit_recorded()` names this command only.

### 2. The handler takes the record on the main thread and records it in the export thread

`SigtermExport.__call__` takes the record before it starts the threads, so a second signal finds none:

```python
record = take_command_in_flight() if stop else None
export = threading.Thread(target=_export_sigterm_telemetry, args=(record,), name="devops-otel-sigterm", daemon=True)
```

`_export_sigterm_telemetry(record)` records the terminated exit and then calls `_export_buffered_telemetry()`. `_record_terminated_exit` works in this order:

1. Set `cli.status` and end the span.
2. Emit `COMMAND_TOTAL` with `command_labels(record.name, "terminated")`.
3. Emit `COMMAND_DURATION` with `{"command": record.name}`.

The span work comes first. An `emit` can wait on a lock that the stopped main thread holds, and that wait must not cost the span.

The emits reach the instruments through `sys.modules.get("devops_cli.telemetry.instruments")`, as `_export_buffered_telemetry` reaches the tracer. So an import in the export thread cannot wait on the import lock.

This needs the module in `sys.modules` before the command runs. `_delegate` loads it at `main.py:232` today, and Decision 4 keeps that load. Without it, a command that emitted no metric before the signal would lose its terminated count.

### 3. `SpanHandle.end()` ends the wrapped span once

`SpanHandle` (`src/devops_cli/telemetry/tracer.py:340-465`) has no `end`. The `finally` of `span` (`tracer.py:1454-1461`) ends the SDK span itself.

The SDK `Span.end()` on an ended span logs `Calling end() on an ended span.` (`opentelemetry/sdk/trace/__init__.py`). So both callers must share one guard, the field `_ended`:

```python
def end(self) -> None:
    """End the wrapped span once, so a second caller adds nothing."""
    if self._ended:
        return
    self._ended = True
    if self._sdk_span is not None and self._sdk_span.is_recording():
        self._sdk_span.end()
```

`_ended` is a new field of `SpanHandle`. Add `_ended: bool` to the field list at `tracer.py:343-347`, next to `_status_set`. Set `obj._ended = False` in `SpanHandle.__new__`, next to `obj._status_set = False`.

The `sdk_span.end()` call at `tracer.py:1461` becomes `handle.end()`. `SpanHandle.set_attribute`, `set_status` and `add_event` already skip an ended span through `is_recording()`. So the code after `command.main` writes nothing into the ended span and logs nothing.

### 4. `_delegate` records before the command and counts through one helper

```python
record_command_in_flight(command_name, start_time, span_h)
result = command.main(args=effective_args, prog_name=prog, standalone_mode=False)
```

The first call goes inside the `try` of `main.py:264`. `clear_command_in_flight()` goes first in the `finally` at `main.py:364`. The four count sites call:

```python
def _record_command_exit(command_name: str, status: str, duration: float) -> None:
    """Count and time one finished command, unless the SIGTERM handler recorded that exit (#9219)."""
    from devops_cli.telemetry.instruments import COMMAND_DURATION, COMMAND_TOTAL, emit
    from devops_cli.telemetry.sigterm_export import command_exit_recorded, command_labels

    if command_exit_recorded():
        return
    emit(COMMAND_TOTAL, 1.0, command_labels(command_name, status))
    emit(COMMAND_DURATION, duration, {"command": command_name})
```

`command_labels` is the one place that builds the labels of a command count. So the terminated point and the other exits carry the same labels when the change that adds `caller` and `version` merges. That change edits one function.

The helper imports `emit` itself, so `_delegate` needs no `emit` name. The four sites keep their span attributes and their log records.

`_delegate` still loads `devops_cli.telemetry.instruments` before the command runs, as Decision 2 needs. Keep the import at `main.py:232` as a bare module load that lint accepts, such as `importlib.import_module("devops_cli.telemetry.instruments")`, and remove only the names `COMMAND_DURATION`, `COMMAND_TOTAL` and `emit`.

### 5. The status value is `terminated`, and the page states it

`terminated` names the signal exit and leaves `error` for a command that fails. So no alert or error panel moves: the 3 of the 10 selectors of `devops_cli_command_total` that filter on status name only `status="error"`.

The description of `devops_cli_command_total` (`src/devops_cli/telemetry/instruments.py:75`) lists the status values. The generated table of `docs/TELEMETRY.md:125` copies it. The SIGTERM sentence of `src/devops_cli/docs/generator.py:1326` says what the handler records. `uv run devops docs generate` rewrites the page.

### 6. The tests double the process edges only

- In process, with the `otlp` fake and `signal_recorder` (`tests/telemetry/test_sigterm_export.py:185-209`), the cases are:
  - no command in flight;
  - a Python handler before;
  - `SIG_IGN` before;
  - the span end;
  - the record taken once through a stub command module.
- `tests/support/sigterm_commands.py` (new) is a Typer app that `tests/telemetry/test_sigterm_export.py` registers on the root app as `stub`, as `tests/commands/test_failed_command_record.py:26-40` registers `tests/support/failing_commands.py`. Its app needs a callback that does nothing: Typer gives an app of one command and no callback as that command alone, and `_delegate` then finds no command to dispatch. Its `terminate` command appends `command_exit_recorded()` to a module list. It calls `SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)` with `signal.raise_signal` patched. It appends `command_exit_recorded()` again and returns. The test reads `[False, True]`, one `terminated` point and no `ok` point, then `False` after the call.
- `command_exit_recorded` does not exist on `origin/main` until task 1.3. So the helper module imports it inside the body of `terminate` and not at module level. The module then imports on `origin/main`, and the case fails when the command runs, not at collection.
- The three child cases start `python -c "from devops_cli.entry import main; main([...])"`. They set `PYTHONPATH=src`, so a replay on the base runs the base source. They set `DEVOPS_CLI_TELEMETRY_ENDPOINT` to a loopback receiver in the test process, and `DEVOPS_CLI_TELEMETRY_ENABLED=true`.
- The receiver decodes each POST with `decode_export` (`tests/support/fakes/otlp.py`), as `tests/telemetry/test_otlp_exporter_contract.py:41-80` does.
- The test waits on a condition and never on a fixed sleep. For the two uvicorn paths the condition is the `/healthz` answer. For the stdio server it is the starting line, read from a file that holds its stderr.
- The network floor of `tests/conftest.py` lets this process reach only a loopback port that a socket of this process holds. So the test binds a socket with `SO_REUSEADDR` and does not listen on it, and the child binds and listens on that port. The floor then allows the `/healthz` request.
- Each case carries `@pytest.mark.live("python")` and `@pytest.mark.real_sleep`, as `tests/telemetry/test_sigterm_export.py:152-153` does.
- Each new case imports the handler module in its body, as the module docstring of `tests/telemetry/test_sigterm_export.py:8` requires. So a replay of `devops test fail-to-pass --base origin/main` collects every case and fails it.

## Risks / Trade-offs

- The export thread may wait on a lock that the stopped main thread holds. The lock can be the span lock of the SDK span, `_client_lock` of the tracer (`tracer.py:1208`, `1474`) or `_flush_lock` of `flush` (`tracer.py:1568`).
- The handler waits at most 6 s and then ends the process. So a count is lost and not delayed, which is the same exposure the existing flush has. The span end and the emits come before the flush, so a slow flush costs no count.
- The first metric of a process builds the meter provider in the export thread. No probe measured that build inside the export thread.
- The plain child command built it and exported a count in the same harness, well inside the 6 s deadline (`src/devops_cli/config/defaults.py:1379`). A slower build loses the count, and the process still stops on time.
- The child cases start a real server and add seconds to the suite. They are the only proof of the issue's acceptance criteria, and they skip where a Python interpreter is not available through the `live` mark.
- `command_exit_recorded()` is a process-wide flag. The MCP dispatcher runs commands through the root app, so a command can start a nested `_delegate`. The nested call overwrites the record. The handler counts the inner command, and the outer command then counts itself as it does now.
- A SIGTERM can arrive before `command.main` opens the span, during the import of the command module. It records no terminated exit. The command had not started, and its series comes from the next run.

## Rejected alternatives

- **Emit on the main thread inside the handler.** The handler runs between bytecodes of the interrupted thread. That thread may hold `_client_lock` or `_flush_lock` (`src/devops_cli/telemetry/tracer.py`). Nothing releases the lock, because the process ends inside the handler. The export thread has the 6 s deadline (`src/devops_cli/config/defaults.py:1379`) and is abandoned on it.
- **Replace `uvicorn.Server.capture_signals` with a subclass.** It changes only the two `uvicorn.run` paths (`src/devops_cli/ai/mcp/remote.py:161`, `src/devops_cli/server/start.py:73`). The stdio MCP server and each other command that SIGTERM ends still lose the record. Also, uvicorn 0.56.0 `capture_signals` (`uvicorn/server.py:329-346`) is the version the tree pins.
- **Keep the record in `main.py`.** The handler would import `main` at signal time. That import can wait on the import lock of the interrupted main thread. For this reason `_export_buffered_telemetry` (`sigterm_export.py:54-59`) reaches the tracer through `sys.modules`.
- **Use `atexit`, or a flush hook of the SDK.** `atexit` does not run when `SIG_DFL` ends the process. The OpenTelemetry SDK has no hook after it. The probe of the three child cases sent the receiver no metric at all on the base.
- **Count with the status `error`.** The 3 selectors that filter on status (`k8s/devops/monitoring/prometheus-rules-values.yaml:715`, `k8s/devops/dashboards/devops-cli.json`) would then count a signal stop as a command failure. An existing series would move.
- **Leave the span unended.** An unended span never reaches the span processor, so the trace of a terminated command would still be lost.
