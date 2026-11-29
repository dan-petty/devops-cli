# Proposal: #5210

## Why
Runner Job counters exported over OTLP with delta temporality collapse a zero sample (`0.0`) with a subsequent increment (`1.0`) when both happen inside the same collection interval, and start a series at its first non-zero value if no separate zero sample is exported first. PromQL `increase()` then loses the count up to the first sample (#5210). Closes #5210.

## What Changes
- Add `prime_counter(instrument, label_sets)` in `src/devops_cli/telemetry/instruments.py` to emit a `0.0` sample for each known label set and flush the active tracer so the zero sample is exported before any subsequent increment.
- Skip emitting and flushing when `label_sets` is empty so unused label sets never create idle series, and reject non-counter instruments with `ValueError`.
- Add fake-exporter tests in `tests/telemetry/test_telemetry_instruments.py` covering two known label sets, attribute parity, empty label sets, and non-counter rejection.

## Capabilities
- `command-telemetry` (modified): add requirements for runner Job counter zero-sample priming (`Zero sample before first increment`, `Zero sample carries the first increment attributes`, `No zero sample for an unused label set`).

## Impact
- Runner Jobs can prime counters at Job start for known label sets without creating series for unused label sets.
- Live 7-day PromQL verification after deploy remains tracked by `#6425`.
- Rollback: `git revert`.

## Feasibility
- Verified against `opentelemetry-sdk` delta `InMemoryMetricReader` in `OTelTelemetryClient`: emitting `0.0` then `1.0` without `flush()` collapses into `[1.0]`, whereas calling `flush()` after emitting `0.0` exports `0.0` before `1.0` with identical attributes.

## Existing Tool Considered
- Uses existing `opentelemetry-python` (`Counter.add(0, attributes)` and `force_flush`) via `OTelTelemetryClient`.
