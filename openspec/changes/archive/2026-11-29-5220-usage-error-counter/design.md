# Design

## Decisions

- **Call `flush_tracer()` inside `record_usage_error()` (`src/devops_cli/telemetry/usage_errors.py`) rather than shutting down `MeterProvider`.**: Calling `flush_tracer()` (`src/devops_cli/telemetry/tracer.py:1725`) calls `tracer.flush()` (`_flush_sdk_metrics()` + waiting for pending exports) without stopping `self._meter_provider` or its executor, so long-lived MCP processes (`InProcessDispatcher`) continue recording metrics while short-lived CLI invocations export `devops_cli_usage_error_total` before `UsageRecordingGroup.main()` raises `SystemExit(2)` (`src/devops_cli/core/cli.py:210`).
- **Flush in `record_usage_error()` rather than only in `UsageRecordingGroup.make_context()`.**: Every usage-error caller (root `make_context`, subcommand `invoke`, MCP dispatcher, direct callers) shares `record_usage_error()`, keeping flush behavior next to `emit(USAGE_ERROR_TOTAL, ...)` (`src/devops_cli/telemetry/usage_errors.py:166`).
- **Test pre-flush export via `otlp.received(OtlpSignal.METRICS)` (`tests/support/fakes/otlp.py:233`).**: `otlp.points()` calls `get_tracer().flush()` internally (`tests/support/fakes/otlp.py:230`), which hid the bug; asserting `metric_points(otlp.received(OtlpSignal.METRICS), ...)` fails on `origin/main` before the fix and proves real pre-exit export.
- **Document the usage-error flush in `record_usage_error()` and `src/devops_cli/docs/generator.py` (`docs/TELEMETRY.md`).**: Keeps `docs/TELEMETRY.md` accurate (`uv run devops docs generate` + `uv run devops ci --check --only docs`).

## Rejected alternatives

- **Shut down `MeterProvider` inside `record_usage_error()`.**: Rejected because `OTelTelemetryClient.shutdown()` (`tracer.py:1527`) tears down `self._meter_provider` and executor permanently, dropping metrics emitted later in the same MCP server or test process.
- **Add a new counter or rely on `atexit` only.**: Rejected by `#5220` requirements (no new counter/sink; CLI `UsageError` paths must flush deterministically before exit code 2 rather than depending on interpreter teardown timing).
- **Keep testing only with `otlp.points()`.**: Rejected because `otlp.points()` invokes `get_tracer().flush()` before reading (`tests/support/fakes/otlp.py:230`), passing even when the CLI never flushed on its own.
