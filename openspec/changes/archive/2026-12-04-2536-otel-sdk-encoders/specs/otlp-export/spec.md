## MODIFIED Requirements

### Requirement: The probe sends an empty export request
The collector probe SHALL post an empty `ExportTraceServiceRequest` protobuf payload with `application/x-protobuf` content type to `/v1/traces`. A 2xx answer SHALL report the collector as reachable with `HTTP <status> OK`. Another answer SHALL report it as unreachable with `HTTP <status> probe failed`, and a failed connection with "Connection probe failed".

#### Scenario: A reachable and an unreachable collector
- **WHEN** the probe reaches a collector that answers 200, and then a port that refuses each connection
- **THEN** it reports `HTTP 200 OK` as reachable, and then "Connection probe failed" as unreachable

## ADDED Requirements

### Requirement: Spans, metrics, and logs encode as protobuf through the SDK
The tracer SHALL batch ended spans in one SDK `TracerProvider` and encode spans, metrics, and logs as `application/x-protobuf` payloads via `encode_spans`, `encode_metrics`, and `encode_logs` over `OtlpExporter`.

#### Scenario: Several spans export in one request
- **WHEN** a command ends several spans through `trace_span` and flushes
- **THEN** the collector receives one `/v1/traces` `application/x-protobuf` request containing every span

#### Scenario: Environment resource attributes reach span export
- **WHEN** `OTEL_SERVICE_NAME` and `OTEL_RESOURCE_ATTRIBUTES` are set in the environment
- **THEN** the SDK resource includes those attributes on exported spans

### Requirement: Propagator uses TraceContextTextMapPropagator
Trace context propagation over HTTP headers and `TRACEPARENT` / `TRACESTATE` process environment variables SHALL delegate parsing and formatting to `TraceContextTextMapPropagator`.

#### Scenario: No hand-written traceparent parsing or formatting
- **WHEN** source scans check `telemetry/propagation.py`, `server/app.py`, and `server/service.py`
- **THEN** none define `to_traceparent`, `parse_traceparent`, or a `00-` traceparent f-string
