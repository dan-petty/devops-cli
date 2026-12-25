# Design

## Decisions

### `flush` returns whether it ended by its deadline

`flush` returned at its deadline without a word. It now returns `False` when it did not get the flush lock, when a step passed the deadline, or when an export was still in flight, and `True` when every export ended. A refused export ended too: `export_failures` and `last_export_error` hold it, as before. A closed client exports nothing, so its flush returns `False`. The other callers of `flush` do not read the value.

### The command counts only its own failures

`export_failures` counts from the start of the process, and the MCP server is a process that runs on. The command compares the count with the count before its span.

### The deadline is 5 seconds

One export attempt takes at most 1 second for each of the pool, the connection, the write and the read (`_collector_client` in `src/devops_cli/telemetry/exporter.py`). With 5 seconds the export error comes before the deadline, so the reader gets the cause. The usual flush deadline of 1 second passes at the same moment as the connect timeout.

### A command that sent no span exits 1

The issue asks for the message and gives no exit code for telemetry that is off. `devops telemetry profile` stops with a `ConfigurationError` in the same state, and a script that reads the exit code must not take "sent no span" as a pass. The sampler of OpenTelemetry can also drop the span, for example with `OTEL_TRACES_SAMPLER=always_off` or an unsampled `TRACEPARENT`. The metric of the command then still reaches the collector, so the flush alone would look like a success.

## Rejected alternatives

- **Probe the collector with `test_connection` and print its answer.** The probe posts an empty request (`HttpOtlpExporter.probe`), so it shows nothing about the span. `devops telemetry status` does that already.
- **Read `export_successes` to find a flush that timed out.** The metric and the span go in two requests, and the count holds no signal, so one accepted metric hides a span in flight.
- **Let `flush` raise at its deadline.** The end of each command calls `flush` (`src/devops_cli/main.py`), and a slow collector must not fail a command.
