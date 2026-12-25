# Wait for a slow span flush in the OTLP fake

## Why

Each read of the OTLP fake first flushes the tracer, with the deadline of the product, 1.0 second (#11545). When a slow runner needs more time, the read goes on with exports still queued. The test then sees no span and fails with an error that does not name the flush, as `test_a_long_run_starts_a_linked_trace_for_each_group_of_model_requests` did in CI.

## What Changes

- The flush before a read of the fixture `otlp` and of `FakeCollector.client()` has `THREAD_HANDOFF_BOUND_SECONDS`, 30 seconds. A flush that is ready returns at once.
- A read whose flush says that it did not end raises `TimeoutError` with a message that names the flush.

No product code changes, and `DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS` stays 1.0. The change alters no behavior that a consumer observes, so it sets `skip_specs: true` and has no spec delta. It fits one pull request.

## Capabilities

None.

## Impact

`tests/support/fakes/otlp.py`, `tests/telemetry/test_flush_deadline.py` and `docs/TESTING.md`.

## Feasibility

**The failure on demand:** with a wait of 1.1 seconds added to `_flush_library_spans`, the test fails on the base with the `ValueError` of the CI run, and passes with the change.

## Existing Tool Considered

`OTelTelemetryClient.flush` has the parameter `timeout` and returns whether every export ended (#11484). The change uses both. No tool applies.
