# Design

## Decisions
- Expose `prime_counter(instrument: Instrument, label_sets: Iterable[Mapping[str, Any]]) -> None` in `src/devops_cli/telemetry/instruments.py` (matching `InMemoryMetricsRegistry.prime_counter` naming).
- When `label_sets` yields at least one attribute mapping, validate `instrument.kind is InstrumentKind.COUNTER`, emit `0.0` for each mapping, and call `get_tracer().flush()` so the OTel SDK delta exporter sends the zero data points strictly before subsequent increments.
- When `label_sets` is empty, return before emitting or flushing so unused counters/label sets produce zero overhead and no spurious series.

## Rejected alternatives
- Emitting `0.0` without flushing collapses `0.0 + 1.0 = 1.0` inside `InMemoryMetricReader` before export, so the fake exporter never observes the zero sample prior to the first increment.
- Pre-priming all possible enum label values was rejected because unused label combinations create dead series that never grow.
