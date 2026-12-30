# Spec Delta

## ADDED Requirements

### Requirement: Each carrier keeps the trace context
Trace context propagation over HTTP headers and `TRACEPARENT` / `TRACESTATE` process environment variables SHALL delegate parsing and formatting to `TraceContextTextMapPropagator`.

#### Scenario: A context goes through each carrier
- **WHEN** a test puts a trace context with a `tracestate` in HTTP headers, and a new trace context in a process environment that holds an old `traceparent`
- **THEN** the context that it reads from the headers equals the first one, and the environment holds the new trace in `TRACEPARENT` and no old value

## REMOVED Requirements

### Requirement: Propagator uses TraceContextTextMapPropagator
**Reason**: The scenario searched three source files for two names and one text. A parser with another name passes that check.
**Migration**: Replaced by "Each carrier keeps the trace context".
