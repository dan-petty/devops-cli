## ADDED Requirements

### Requirement: telemetry test reports the export result
`devops telemetry test` SHALL flush its test span and metric within `DEFAULT_TELEMETRY_TEST_FLUSH_SECONDS`, and SHALL print that the collector took the span only when each export of the command ended with no failure. It SHALL exit 1 and print the export error when an export fails, SHALL exit 1 when the flush reaches its deadline, and SHALL exit 1 and say that it sent no span when telemetry is off or the trace sampler drops the span. An export that failed before the command SHALL NOT count.

#### Scenario: A collector that takes the span
- **WHEN** the `cli` fixture runs `telemetry test` with a collector that takes each export
- **THEN** the output holds `The collector took the test span`, the exit code is 0, and the collector holds the span

#### Scenario: A collector that refuses the export
- **WHEN** the `cli` fixture runs `telemetry test` with a collector that refuses each connection, or that answers 503
- **THEN** the output holds `Cannot connect to the collector` or `HTTP 503` and no success line, and the exit code is 1

#### Scenario: A flush that reaches its deadline
- **WHEN** the export of the collector does not end before the flush deadline
- **THEN** the output says that the export did not end within the deadline and holds no success line, and the exit code is 1

#### Scenario: No span is sent
- **WHEN** the `cli` fixture runs `telemetry test` with telemetry off, or with `OTEL_TRACES_SAMPLER=always_off`
- **THEN** the output says that the command sent no span and names the setting, and the exit code is 1

### Requirement: A flush returns whether it ended by its deadline
`OTelTelemetryClient.flush` SHALL return `True` when every export that it started or waited for ended by its deadline, also when the collector refused one. It SHALL return `False` when its deadline passed first, and for a closed client.

#### Scenario: A flush that ends and one that does not
- **WHEN** a client flushes a span to a collector that takes it, then one to a collector that refuses it, and another client flushes while its flush lock is held, while a provider hangs or while an export is pending
- **THEN** the first two flushes return `True`, and `flush` returns `False` in each other case

#### Scenario: A closed client
- **WHEN** a client flushes after its shutdown
- **THEN** `flush` returns `False`
