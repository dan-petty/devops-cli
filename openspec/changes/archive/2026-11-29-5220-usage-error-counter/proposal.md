# Proposal: #5220

## Why

The CLI usage error counter `devops_cli_usage_error_total` (`src/devops_cli/telemetry/instruments.py`) fails to export buffered metric batches on root usage errors before Typer exits with code 2. Root-level errors such as an unknown root command (`devops prr list`) are caught inside `UsageRecordingGroup.make_context` (`src/devops_cli/core/cli.py`), which records the error via `record_usage_error` (`src/devops_cli/telemetry/usage_errors.py`) before `_delegate` (`src/devops_cli/main.py`) opens a command span or runs its `finally: get_tracer().flush()`. Consequently, the OTLP log bridge exports `cli_usage_error` immediately, while `devops_cli_usage_error_total` remains buffered and unexported (`received(OtlpSignal.METRICS) == []`). Existing tests called `otlp.points()`, which flushed inside test teardown/reads (`tests/support/fakes/otlp.py:230`), masking the missing flush on the usage-error path.

## What Changes

- Flush the active tracer metrics (`flush_tracer()` / `get_tracer().flush()`) inside `record_usage_error` (`src/devops_cli/telemetry/usage_errors.py`) after emitting `USAGE_ERROR_TOTAL`, without shutting down the `MeterProvider`.
- Update the `record_usage_error` docstring and `src/devops_cli/docs/generator.py` (regenerating `docs/TELEMETRY.md` via `uv run devops docs generate`) to document that usage-error metric deltas flush before the CLI exits with code 2.
- Add failing-then-passing tests in `tests/telemetry/test_usage_errors.py` asserting that `devops_cli_usage_error_total` is exported BEFORE any test-triggered flush (`otlp.received(OtlpSignal.METRICS)`) when invoking an unknown root command (`prr list`) or bad root option, with `kind`, `command_path`, and `caller` labels intact and subsequent recordings preserved.
- The change carries a spec delta under `command-telemetry`: callers and operators observe `devops_cli_usage_error_total` exported reliably before exit code 2.
- The change fits in one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `command-telemetry`: Usage error counter flushes buffered metrics before exit code 2.

## Impact

- Code: `src/devops_cli/telemetry/usage_errors.py`, `src/devops_cli/docs/generator.py`
- Documents: `docs/TELEMETRY.md`
- Tests: `tests/telemetry/test_usage_errors.py`

## Feasibility

- Reproduced locally against `df5e19e0d`: invoking `CliRunner().invoke(app, ["prr", "list"])` exited with code 2 and produced `len(collector.received(OtlpSignal.LOGS)) == 1`, while `len(collector.received(OtlpSignal.METRICS)) == 0`; calling `flush()` afterward yielded `[({'kind': 'unknown_command', 'command_path': '', 'caller': 'agent'}, 1.0)]`.
- Inspected `src/devops_cli/telemetry/tracer.py:1517-1525` and `1725-1730`: `flush_tracer()` flushes buffered SDK metrics (`_flush_sdk_metrics()`) and awaits queued OTLP/HTTP exports without shutting down `self._meter_provider`, preserving subsequent metrics in long-lived MCP or Service processes.

## Existing Tool Considered

OpenTelemetry Python SDK (`MeterProvider` + `InMemoryMetricReader`, in use) and `OTelTelemetryClient.flush()` (`src/devops_cli/telemetry/tracer.py:1517`). No new library, sink, or counter is added; only calling the existing `flush_tracer()` on the `record_usage_error` path is needed.
