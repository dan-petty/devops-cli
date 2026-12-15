## Context

`OTelTelemetryClient.flush(timeout)` is called by the SIGTERM export handler (#9816) with a tight budget before process exit, as well as by main-thread usage-error and ledger flush callers. Previously:

1. `with self._flush_lock:` waited unbounded before starting the flush.
2. Each of `_flush_library_spans`, `_tracer_provider.force_flush`, `_logger_provider.force_flush`, and `wait_futures` received the full `timeout` instead of the remaining time.
3. Upstream `opentelemetry-sdk` (`BatchProcessor.force_flush`, `open-telemetry/opentelemetry-python#4568`) ignores `timeout_millis` while waiting on the exporter.

## Goals / Non-Goals

- **Goals:**
  - Bound total wall-clock time of `OTelTelemetryClient.flush(timeout)` to one shared monotonic deadline from entry.
  - Bound lock acquisition and every subsequent flush wait to the remaining time until that deadline.
  - Prevent a stalled SDK `force_flush` from blocking the caller past the deadline.
- **Non-Goals:**
  - Replacing `opentelemetry-sdk` or changing exporter retry/timeout configuration.

## Decisions

- **Single monotonic deadline:** Compute `deadline = time.monotonic() + max(0.0, timeout)` before calling `self._flush_lock.acquire(timeout=remaining)` and pass `deadline` into `_flush_with_deadline`.
- **Daemon thread join for SDK waits:** Run `_flush_library_spans` and each provider `force_flush` in `_run_within_deadline` on a daemon thread joined for `deadline - time.monotonic()`. If the worker finishes before the deadline and raised an exception, re-raise it synchronously so errors are never swallowed; if the deadline expires first, mark the worker abandoned and return immediately.

## Risks / Trade-offs

- **Abandoned daemon thread on timeout:** If an SDK `force_flush` hangs past the deadline, the daemon thread continues until the exporter timeout fires or the process exits. This is safe because the thread is a daemon and matches the bounded shutdown contract in `ARCHITECTURE.md`.
