# Proposal: #12025

## Why

`shutdown` of `OTelTelemetryClient` can end with `RuntimeError: cannot join thread before it is started` (#12025). `_start_periodic_export` stores the new thread in `self._periodic_export` at `src/devops_cli/telemetry/tracer.py:1207` and calls `start()` one statement later at `:1210`. `_stop_periodic_export` reads that attribute with no lock at `:1220` and calls `join` at `:1222`. When one thread records the first metric of a client while another thread closes it, `join` can run between the two statements, on a thread that has not started.

The fault is rare and lands in a test shard or a command that has no relation to the change of the pull request. It fails the run and hides the result of the pull request.

A second hole is in the same pair of methods. `shutdown` stops the periodic export at `:1665` and sets `_closed` at `:1667`, and `_shutdown_meter_provider` clears `_meter` at `:1578`. A metric that a closed client is asked for afterwards therefore builds a new `MeterProvider` in `_ensure_meter` and starts a new export thread. A probe on this checkout shows it: after `shutdown()`, `increment_counter` leaves `<Thread(devops-otel-metrics, stopped daemon ...)>` in `_periodic_export`.

## What Changes

- Add one lock, `_periodic_export_lock`, and one flag, `_periodic_export_closed`, to `OTelTelemetryClient`. `_start_periodic_export` holds the lock from the closed check to the store of the started thread, and returns without a thread when the client is closed or its periodic export has stopped. `_stop_periodic_export` holds the same lock to set the stop event, set the flag and take the thread, and then joins it outside the lock. `shutdown` never calls `join` on a thread that has not started, and no export thread runs after `shutdown` returns.
- The observable behavior of `OTelTelemetryClient` changes: `shutdown` no longer raises this `RuntimeError`, and a metric, a span or a log that a closed client is asked for starts no export thread. So the change has a spec delta, in the existing capability `otlp-export`.
- Add tests in `tests/telemetry/test_periodic_metric_export.py` for the three scenarios.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `otlp-export`: `shutdown` during the start of the periodic export thread starts and joins the thread under one lock, leaves no export thread running, and a closed client starts no export thread.

## Impact

- Changed source: `src/devops_cli/telemetry/tracer.py` (`OTelTelemetryClient.__init__`, `_start_periodic_export`, `_stop_periodic_export`).
- Tests: `tests/telemetry/test_periodic_metric_export.py`.
- No new dependency, setting, manifest, option or document. No change to the exporters, the OTLP paths, `_ensure_meter`, `flush` or the shutdown order of spans, metrics and logs, and no change to the OpenTelemetry SDK's own `PeriodicExportingMetricReader`, which this client does not use (`src/devops_cli/telemetry/tracer.py:1147` builds an `InMemoryMetricReader` with `shutdown_on_exit=False`).

## Feasibility

- The premise holds in this checkout (branch of `origin/main`). `_start_periodic_export` stores the thread at `src/devops_cli/telemetry/tracer.py:1207` and starts it at `:1210`; `_stop_periodic_export` reads and clears the attribute with no lock at `:1220` and joins at `:1222`; `shutdown` calls `_stop_periodic_export` at `:1665`.
- The steps to reproduce of the issue were run against this checkout with `uv run python` on a heredoc: a client with `FakeCollector`, `threading.Thread.start` replaced for the thread `devops-otel-metrics` with a function that sets an event and waits on one, the first metric recorded in a second thread, `shutdown` called in a third thread, then the event set. Output: `errors: ["RuntimeError('cannot join thread before it is started')"]`. So the fault is present and is fixed by this change.
- The same probe with `python3 -c` on a bare thread prints `RuntimeError: cannot join thread before it is started` for `join` before `start`, which is the exception the issue reports.
- A second probe shows the closed-client hole: on a client after `shutdown()`, `client._closed` is `True` and `client._periodic_export` is `None`, and `client.increment_counter("x", 1.0)` then leaves `<Thread(devops-otel-metrics, stopped daemon ...)>` in `client._periodic_export`.
- One pull request; no dependency. The intake comment links #2273 as a related item that asks for a different change; this plan does not touch it.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check in the issue body records the verdict none with "Tool: none found". The OpenTelemetry SDK already owns the periodic export thread in `PeriodicExportingMetricReader`, and this client does not use that reader: it builds an `InMemoryMetricReader` and runs its own export thread (`src/devops_cli/telemetry/tracer.py:1147-1153`, `:1198-1222`), because its export has to pass the flush lock that `delta_to_cumulative` and the Service flush share (`:1198-1206`). No open tool covers the ordering of that thread's start and stop; Python's `threading` module has no "join a thread that may not have started" operation, and its `Thread.start` and `Thread.join` raise the error the issue reports. Cost of the internal change: about 8,000 tokens to build, 2,000 tokens to keep and fix, and 1 hour elapsed. Internal code deleted: none; two methods gain a lock and a check.
