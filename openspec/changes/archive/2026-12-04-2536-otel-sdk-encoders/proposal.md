# Proposal: #2536

## Why

`telemetry/tracer.py` still builds OTLP/JSON payloads by hand (`_to_otlp_any_value`, `_build_traces_payload`, `_build_logs_payload`, `_encode_sdk_metrics_data`), sends one HTTP request per span, and builds a custom resource list. `telemetry/logfire.py` still converts SDK spans back into dicts with `LogfireOTelBridgeProcessor`. `telemetry/propagation.py`, `server/app.py`, and `server/service.py` still parse and format `traceparent` strings by hand.

## What Changes

- Replace the hand-built span pipeline in `telemetry/tracer.py` with one shared SDK `TracerProvider` and `BatchSpanProcessor` using `Resource.create` / `OTELResourceDetector` (`OTEL_SERVICE_NAME`, `OTEL_RESOURCE_ATTRIBUTES`), shared with `telemetry/library_spans.py` and `telemetry/logfire.py`.
- Export spans, metrics, and logs as `application/x-protobuf` via `encode_spans`, `encode_metrics`, and `encode_logs` from `opentelemetry.exporter.otlp.proto.common` over the `OtlpExporter` seam (`telemetry/exporter.py`).
- Send the collector probe in `HttpOtlpExporter.probe` as an empty protobuf `ExportTraceServiceRequest`.
- Replace `OTelLoggingHandler`'s hand-built OTLP/JSON records with native OTel SDK `LogRecord` objects exported through an SDK `LoggerProvider` and `BatchLogRecordProcessor`.
- Replace hand-written `to_traceparent`, `parse_traceparent`, and `00-` f-strings in `telemetry/propagation.py`, `telemetry/context.py`, `server/app.py`, and `server/service.py` with `TraceContextTextMapPropagator` using header and environment getters and setters.
- Delete `LogfireOTelBridgeProcessor`, `_to_otlp_any_value`, `_build_traces_payload`, `_build_logs_payload`, and `_encode_sdk_metrics_data`.
- Teach `FakeCollector` (`tests/support/fakes/otlp.py`) to decode protobuf metrics and logs with `opentelemetry.proto`, and keep its plain-value views.

## Capabilities

### Modified Capabilities

- `otlp-export`: Own spans, metrics, logs, and collector probes encode as protobuf via the OpenTelemetry SDK encoders over the `OtlpExporter` seam, and `FakeCollector` decodes protobuf for all three signals.

## Impact

- `src/devops_cli/telemetry/` (`tracer.py`, `exporter.py`, `library_spans.py`, `logfire.py`, `logging_bridge.py`, `propagation.py`, `context.py`, `__init__.py`), `src/devops_cli/server/app.py`, `src/devops_cli/server/service.py`.
- `tests/support/fakes/otlp.py` and telemetry/server/AI client tests.
- `ARCHITECTURE.md`, `docs/TELEMETRY.md`, and `src/devops_cli/docs/generator.py` if docs reference removed symbols or JSON probes.

## Feasibility

- `opentelemetry-sdk` and `opentelemetry-exporter-otlp-proto-common` (`encode_spans`, `encode_metrics`, `encode_logs`) are already direct dependencies installed in the environment.
- `TracerProvider` (with no explicit sampler) and `OTELResourceDetector` already read `OTEL_SERVICE_NAME`, `OTEL_RESOURCE_ATTRIBUTES`, `OTEL_TRACES_SAMPLER`, and `OTEL_SDK_DISABLED`.

## Existing Tool Considered

The OpenTelemetry Python SDK (`opentelemetry-sdk`) and `opentelemetry-exporter-otlp-proto-common` encoders replace the hand-built JSON encoders and `traceparent` code. Three thin SDK exporter adapters pass `application/x-protobuf` bytes through `OtlpExporter.export` so egress checks (`SECURITY.md`), dry-run gating (`#412`), and the contract fake (`#1319`) remain intact.
