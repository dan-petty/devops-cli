# otlp-export Specification

## Purpose
How devops-cli sends OpenTelemetry data to the collector: over OTLP/HTTP through the egress-checked client, how an export that fails is reported, how the collector is probed, and how a gRPC setting is refused.

## Requirements

### Requirement: Each signal is posted to its OTLP/HTTP path
The real exporter SHALL post each export request to the path of its signal on the configured endpoint, `/v1/traces`, `/v1/metrics` or `/v1/logs`, through the egress-checked HTTP client at the private level.

#### Scenario: A request of each signal
- **WHEN** the exporter sends a trace, a metric and a log export request to a collector on a loopback port
- **THEN** the collector receives each request on the path of its signal, with the body that was sent

### Requirement: An export that the collector does not take counts a failure with a fixed text
A 2xx answer SHALL count one success. Any other answer SHALL count one failure and record `HTTP <status>` in `last_export_error`. A failed connection SHALL count one failure and record "Cannot connect to the collector".

#### Scenario: A collector that answers 503
- **WHEN** a telemetry client exports a span to a collector that answers 503
- **THEN** the client counts no success and one failure, and its `last_export_error` is `HTTP 503`

#### Scenario: A collector that does not run
- **WHEN** a telemetry client exports a span to a loopback port that refuses each connection
- **THEN** the client counts one failure, and its `last_export_error` is "Cannot connect to the collector"

### Requirement: The probe sends an empty export request
The collector probe SHALL post an empty `ExportTraceServiceRequest` protobuf payload with `application/x-protobuf` content type to `/v1/traces`. A 2xx answer SHALL report the collector as reachable with `HTTP <status> OK`. Another answer SHALL report it as unreachable with `HTTP <status> probe failed`, and a failed connection with "Connection probe failed".

#### Scenario: A reachable and an unreachable collector
- **WHEN** the probe reaches a collector that answers 200, and then a port that refuses each connection
- **THEN** it reports `HTTP 200 OK` as reachable, and then "Connection probe failed" as unreachable

### Requirement: A gRPC setting is refused with its name
Building the exporter SHALL fail with an error that names `OTEL_EXPORTER_OTLP_PROTOCOL` when that variable holds a value other than `http/json` or `http/protobuf`. With no protocol, it SHALL fail with an error that names `telemetry.endpoint` when the endpoint has the `grpc` scheme or port 4317.

#### Scenario: The protocol variable asks for gRPC
- **WHEN** `OTEL_EXPORTER_OTLP_PROTOCOL` is `grpc`
- **THEN** building the exporter fails with an error that names `OTEL_EXPORTER_OTLP_PROTOCOL`

#### Scenario: The endpoint names the gRPC port
- **WHEN** no protocol is set and the endpoint is `http://collector.example.com:4317`
- **THEN** building the exporter fails with an error that names `telemetry.endpoint`

### Requirement: A refused setting keeps the command running with export off
When the configured protocol or endpoint is refused, the process tracer SHALL have export off, SHALL log one warning that starts with "Telemetry export is off:", and its probe SHALL report the refusal.

#### Scenario: A command with a gRPC protocol
- **WHEN** telemetry is on and `OTEL_EXPORTER_OTLP_PROTOCOL` is `grpc`
- **THEN** the process tracer has export off, one warning is logged, and its probe reports the message that names `OTEL_EXPORTER_OTLP_PROTOCOL`

### Requirement: The devops perimeter opens only OTLP/HTTP to the collector
The NetworkPolicy of the `devops` namespace SHALL allow egress to the `otel` namespace on TCP 4318 only, and not on the OTLP gRPC port, 4317.

#### Scenario: The devops egress rule to otel
- **WHEN** a person runs `kubectl -n devops get networkpolicy -o yaml` on the cluster
- **THEN** the egress rule whose peer is the `otel` namespace names the one port TCP 4318

### Requirement: The export queue is bounded
The tracer SHALL keep at most `DEFAULT_OTEL_EXPORT_QUEUE_MAX_PAYLOADS` payloads that wait for export or are in export, and SHALL count each payload that it drops in `export_dropped`.

#### Scenario: A collector that does not answer
- **WHEN** the exporter blocks and the tracer sends 1000 payloads, with the cap at 16
- **THEN** the collector takes 16 payloads once it answers, and `export_dropped` is 984.

### Requirement: A process that runs on exports its metrics at a fixed interval
The tracer SHALL export the metrics that it holds every `OTEL_METRIC_EXPORT_INTERVAL` milliseconds from the first metric of the process on, through the same flush as the end of a command. The interval SHALL be 60000 milliseconds when the variable is not set, or when its value is not a finite number of milliseconds above zero. Each export SHALL hold only the deltas since the export before it.

#### Scenario: A long command exports before it ends
- **WHEN** a command records tokens and runs on past the interval
- **THEN** the collector holds the tokens while the command still runs

#### Scenario: A periodic export and a round flush count each delta once
- **WHEN** the process records 3 tokens, exports at the interval, records 2 tokens and flushes after a round
- **THEN** the exported deltas add up to 5, and each point starts at or after the end of the point before it

#### Scenario: A short command exports once
- **WHEN** a command records tokens and ends before the first interval
- **THEN** the collector gets one metric export request, and no export thread runs after the shutdown

#### Scenario: A value that is not a number of milliseconds above zero
- **WHEN** `OTEL_METRIC_EXPORT_INTERVAL` is zero, negative, infinite or not a number
- **THEN** the interval is 60 seconds

### Requirement: SIGTERM exports the telemetry before the process stops
The `devops` entry point SHALL set a SIGTERM handler that exports what the tracer holds and then does what the handler before it did. The handler SHALL call a Python handler before it, keep an ignored signal ignored, and else set the default action and send SIGTERM to the process again.

#### Scenario: A Python handler before
- **WHEN** a process with a Python SIGTERM handler runs the `devops` entry point, records tokens and gets SIGTERM
- **THEN** the collector holds the tokens, and the handler before runs once

#### Scenario: The default action before
- **WHEN** a process with the default action for SIGTERM installs the handler, records tokens and gets SIGTERM
- **THEN** the process exports one metric request, and SIGTERM ends it

#### Scenario: Two installs keep one handler
- **WHEN** the handler is installed two times and uninstalled one time
- **THEN** the handler before the first install is in place

### Requirement: Spans, metrics, and logs encode as protobuf through the SDK
The tracer SHALL batch ended spans in one SDK `TracerProvider` and encode spans, metrics, and logs as `application/x-protobuf` payloads via `encode_spans`, `encode_metrics`, and `encode_logs` over `OtlpExporter`.

#### Scenario: Several spans export in one request
- **WHEN** a command ends several spans through `trace_span` and flushes
- **THEN** the collector receives one `/v1/traces` `application/x-protobuf` request containing every span

#### Scenario: Environment resource attributes reach span export
- **WHEN** `OTEL_SERVICE_NAME` and `OTEL_RESOURCE_ATTRIBUTES` are set in the environment
- **THEN** the SDK resource includes those attributes on exported spans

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

### Requirement: Shutdown during the start of the export thread
The telemetry client SHALL start its periodic export thread and store it in `_periodic_export` under one lock, and SHALL hold that lock until `start` returns, so that `shutdown` SHALL NOT call `join` on a thread that has not started.

#### Scenario: Shutdown while the export thread starts
- **WHEN** a test holds `threading.Thread.start` for the thread `devops-otel-metrics` on an event, records the first metric of the client in a second thread, calls `shutdown` of the client in a third thread, and then sets the event
- **THEN** `shutdown` ends with no `RuntimeError`, and the `join` of the periodic export thread runs only after the held `start` returned

### Requirement: No export thread of the client outlives its shutdown
The telemetry client SHALL leave no live periodic export thread after `shutdown` returns. `_stop_periodic_export` SHALL set the stop event and read and clear `_periodic_export` under the lock that `_start_periodic_export` holds, so an export thread that starts while `shutdown` runs SHALL end before `shutdown` returns.

#### Scenario: The export thread ends after shutdown
- **WHEN** `shutdown` ends in the scenario above, while the export thread starts
- **THEN** `_periodic_export` is `None` and no thread named `devops-otel-metrics` is alive

### Requirement: A closed client starts no export thread
The telemetry client SHALL NOT start a periodic export thread when its periodic export has stopped, and SHALL NOT start one when it is closed. A metric, a span or a log that a closed client is asked for afterwards SHALL leave `_periodic_export` as `None`.

#### Scenario: A metric of a closed client
- **WHEN** a test shuts a client down and then records a metric on it
- **THEN** `_periodic_export` stays `None` and no thread named `devops-otel-metrics` is alive

### Requirement: Each carrier keeps the trace context
Trace context propagation over HTTP headers and `TRACEPARENT` / `TRACESTATE` process environment variables SHALL delegate parsing and formatting to `TraceContextTextMapPropagator`.

#### Scenario: A context goes through each carrier
- **WHEN** a test puts a trace context with a `tracestate` in HTTP headers, and a new trace context in a process environment that holds an old `traceparent`
- **THEN** the context that it reads from the headers equals the first one, and the environment holds the new trace in `TRACEPARENT` and no old value
