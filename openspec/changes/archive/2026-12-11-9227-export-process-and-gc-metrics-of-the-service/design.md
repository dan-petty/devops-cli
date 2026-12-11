# Design

## Decisions
- Register the collectors in `start_metrics_server`, not in `InMemoryMetricsRegistry`. That registry also serves CLI processes, which send OTLP with an `instance` for each process. The collectors would add series to each of them.
- The test gives `ProcessCollector` its own `proc` root in the run's temporary directory. The host path guard of the test floor fails a read of the host `/proc`, and `proc` is the argument of prometheus-client for this use. The product code takes no extra argument.
- A second call of `start_metrics_server` with the same registry fails with a duplicate series error. The Service calls it one time for each process, so the code adds no guard.

## Rejected alternatives
- `opentelemetry-instrumentation-system-metrics`: it needs no new path, but the Service already serves a Prometheus registry that Prometheus scrapes.
- Register the collectors on `GLOBAL_METRICS`: it adds the series to each CLI process.
