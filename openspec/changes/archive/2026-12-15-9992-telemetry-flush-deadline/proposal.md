## Why

`OTelTelemetryClient.flush(timeout)` waited unbounded on `_flush_lock` and then gave the full `timeout` to each sequential flush step: library spans, tracer `force_flush`, logger `force_flush`, and pending export futures. In addition, `opentelemetry-sdk` `BatchProcessor.force_flush` ignores its `timeout_millis` argument (`open-telemetry/opentelemetry-python#4568`). When another thread holds `_flush_lock` or a collector stalls, `flush(timeout)` runs past the caller's budget, cutting off SIGTERM exports and blocking main-thread flush callers (#9992).

## What Changes

- Compute one monotonic `deadline = time.monotonic() + max(0.0, timeout)` at the start of `OTelTelemetryClient.flush(timeout)` and acquire `_flush_lock` with the remaining time.
- Subtract elapsed monotonic time before each sequential wait in `_flush_with_deadline`: library spans, `_tracer_provider.force_flush`, `_logger_provider.force_flush`, and `wait_futures`.
- Run each SDK/library flush step on a daemon worker thread joined for the remaining deadline (`_run_within_deadline`) so a provider that ignores `timeout_millis` cannot extend past `deadline`.
- Add unit tests in `tests/telemetry/test_flush_deadline.py` covering lock contention, an SDK provider that ignores `timeout_millis`, and shared deadline subtraction across providers and pending futures.

## Capabilities

### Modified Capabilities
- `command-telemetry`: Enforce a single monotonic deadline across all waits inside `OTelTelemetryClient.flush(timeout)`.

## Impact

- `src/devops_cli/telemetry/tracer.py`
- `tests/telemetry/test_flush_deadline.py`
