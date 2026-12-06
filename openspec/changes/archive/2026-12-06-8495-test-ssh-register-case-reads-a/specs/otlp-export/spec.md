## ADDED Requirements

### Requirement: A shut-down tracer sends no export
Shutting a telemetry client down SHALL first flush what it holds, and SHALL then close it. A closed client SHALL send no export request and SHALL queue no export, so that a span, a metric or a log that it is asked for after the close reaches no collector.

#### Scenario: An export of a closed client
- **WHEN** a test turns telemetry on, takes the process tracer, resets it, and then exports a trace batch through the dropped client
- **THEN** the fake HTTP transport records no request

#### Scenario: The flush before the close still sends
- **WHEN** a client that holds one metric batch shuts down
- **THEN** the collector receives that batch before the client closes

### Requirement: A span batch is exported by the tracer that owns it
The span exporter of a provider SHALL send each batch through the tracer that owns that provider, and not through the tracer of the process at the time of the export.

#### Scenario: A batch of a provider that a dropped tracer owned
- **WHEN** the span exporter of a provider that a dropped tracer owned exports one ended span
- **THEN** the fake HTTP transport records no request
