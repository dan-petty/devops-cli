# Design

## Context

See `proposal.md` - Why. `OTelTelemetryClient` keeps the periodic export thread in `_periodic_export` (`src/devops_cli/telemetry/tracer.py:959`) and its stop event in `_periodic_export_stop` (`:960`). `_start_periodic_export` (`:1198`) builds the thread, stores it (`:1207`) and calls `start()` (`:1210`). `_stop_periodic_export` (`:1216`) sets the stop event, reads and clears the attribute (`:1220`) and joins the thread with `DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS` (`:1222`). Neither method holds a lock.

`_ensure_meter` holds `_client_lock` (`:1134`) and calls `_start_periodic_export` inside that lock (`:1195`). `_client_lock` is a `threading.Lock`, not a reentrant lock (`:937`), as is `_flush_lock` (`:940`). `shutdown` (`:1659`) calls `_stop_periodic_export` (`:1665`), then `flush` (`:1666`), then sets `_closed` (`:1667`), and then `_shutdown_meter_provider` clears `_meter` (`:1578`). A metric on the closed client therefore re-enters `_ensure_meter` and `_start_periodic_export`.

## Goals / Non-Goals

**Goals:**

- One lock guards the closed check, the start and the store of the periodic export thread, and the read and clear of it at stop.
- `shutdown` never joins a thread that has not started, and no periodic export thread of the client runs after `shutdown` returns.
- A closed client starts no periodic export thread.

**Non-Goals:**

- Change `flush`, `_flush_lock`, the shutdown order of `_stop_periodic_export`, `flush` and `_closed`, or `_shutdown_meter_provider`.
- Change `_ensure_meter` or the metrics, spans and logs that a closed client refuses (`:1248`, `:1508`, `:1532`, `:1648`).
- Replace the client's own export thread with the OpenTelemetry SDK's `PeriodicExportingMetricReader`.

## Decisions

### D1: One dedicated lock and one stopped flag on the client

Add `self._periodic_export_lock = threading.Lock()` and `self._periodic_export_closed = False` beside `_periodic_export` in `OTelTelemetryClient.__init__` (`src/devops_cli/telemetry/tracer.py:959-960`).

`_start_periodic_export` takes `_periodic_export_lock` and, inside it, returns when `self._closed` or `self._periodic_export_closed` is true. Else it builds the thread, calls `start()`, stores the thread in `self._periodic_export`, and releases the lock. The lock is held across `start()`, so a concurrent `_stop_periodic_export` waits until the thread has started before it can read the attribute. `Thread.start` returns only after the new thread has started, so the stored thread is always joinable.

`_stop_periodic_export` takes the same lock, sets `self._periodic_export_closed = True`, sets `_periodic_export_stop`, and takes the thread out of `_periodic_export`, leaving it `None`. It releases the lock and then joins the thread as it does today, unless the thread is `None` or is `threading.current_thread()`. The join stays outside the lock, so a start that waits for the lock is not held for up to `DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS`, and a start that comes after the stop is refused by the flag instead of by the lock.

The lock cannot deadlock with the export thread: the thread runs `_export_periodically` (`:1212`), which waits on the stop event and calls `flush` (`:1640`), and `flush` takes only `_flush_lock` (`:1652`). Neither the thread nor `flush` reads `_periodic_export_lock`. Holding `_periodic_export_lock` across `start()` therefore blocks at most for the start itself.

The `_closed` check covers the metric on a closed client: `shutdown` sets `_closed` at `:1667` after it stopped the periodic export, so both flags say no by the time `_closed` is true. The probe in the proposal shows the thread that starts today on a closed client.

### D2: Leave `shutdown` order and `flush` unchanged

`shutdown` keeps its order: `_stop_periodic_export` (`:1665`), `flush` (`:1666`), `_closed` (`:1667`), the executor and provider shutdown, `_exporter.close()`. `flush` returns `False` on a closed client (`:1648`) and the existing test `test_a_metric_batch_goes_out_before_the_client_closes` (`tests/telemetry/test_telemetry_shutdown_sync.py:70`) needs the flush before the close, so `_closed` is not set earlier. The new stopped flag of D1 closes the window between `_stop_periodic_export` and `_closed` without moving either step.

### D3: Assert the race with the issue's steps in the existing telemetry test file

Add the tests to `tests/telemetry/test_periodic_metric_export.py`, which already owns the periodic export thread (`test_a_short_command_exports_its_metrics_once_when_it_ends`, `:80`, asserts on `threading.enumerate()`). The first test follows the steps to reproduce of the issue: replace `threading.Thread.start` through `monkeypatch` for the thread named `devops-otel-metrics` only, with a function that sets an event and waits on a release event; record the first metric in a second thread; call `shutdown` in a third thread and collect any exception; then set the release event. The waits use `THREAD_HANDOFF_BOUND_SECONDS` from `tests/support/waits.py`, and the hold on the start asserts that its release event came, so the hold does not end inside the window of the waits that observe it (`tests/support/waits.py` docstring).

## Rejected alternatives

- **Start the thread first and store it in `_periodic_export` after `start()` returns, the proposed change in the issue.** `_stop_periodic_export` reads `_periodic_export` at `src/devops_cli/telemetry/tracer.py:1220` and clears it. With no lock, a `shutdown` that runs between `start()` and the store finds `None`, joins nothing and returns, and the other thread then stores a thread that `shutdown` neither joined nor cleared: `_periodic_export` points at an export thread after `shutdown` returned, and only the next `_stop_periodic_export` clears it. That thread ends in that window only because the stop event set at `:1219` stays set, so the guarantee would rest on that timing, and the client would keep a stale thread reference. The lock of D1 makes the store and the stop one step at the same cost.
- **Reuse `_client_lock` as the lock of the export thread.** `_ensure_meter` holds `_client_lock` (`src/devops_cli/telemetry/tracer.py:1134`) while it calls `_start_periodic_export` (`:1195`), and `_client_lock` is a `threading.Lock` (`:937`). A second acquire on the same thread blocks forever, so every first metric would hang.
- **Hold the lock across `thread.join` in `_stop_periodic_export`.** The join can wait `DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS` for an export in flight (`src/devops_cli/telemetry/tracer.py:1222`). A start that waits on the lock would then hold `_ensure_meter`'s `_client_lock` (`:1134`) for that time, and every other use of `_client_lock` would wait with it. Clearing the attribute under the lock and joining after the release is enough.
- **Guard only the `join` in `_stop_periodic_export`, with no lock on the start path.** `_start_periodic_export` stores the thread before it starts it (`:1207-1210`), so a `join` that skips a thread it cannot join still drops the export thread: the attribute is cleared, the thread starts, and the client runs with an export thread that `shutdown` did not join.

## Risks / Trade-offs

- A start that arrives while `shutdown` runs is refused, so a metric on a client that is closing starts no export thread. The metric itself is already dropped by the closed client, so nothing that would reach the collector is lost.
- A test that replaces `threading.Thread.start` affects every thread of the process. The first test matches on the thread name `devops-otel-metrics` and calls the replaced `start` for every other thread, and the `monkeypatch` fixture restores `threading.Thread.start` after the test.
- The race is rare, so the test forces the window with the event of the issue's steps instead of relying on timing.

## Open Questions

None.
