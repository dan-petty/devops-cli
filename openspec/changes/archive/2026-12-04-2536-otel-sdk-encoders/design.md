# Design

## Decisions

- **Shared `TracerProvider` over `OtlpExporter` seam**: `OTelTelemetryClient.ensure_tracer_provider()` lazily initializes an SDK `TracerProvider` (only when `enabled=True` so `--help` loads no SDK) configured with a synchronous `_RecentSpansProcessor` for `get_recent_spans()` plus a `BatchSpanProcessor` wrapping `_ClientSpanExporter`. `library_spans.py` shares this provider so own spans, library spans, and Logfire spans export together in batched `ExportTraceServiceRequest` requests.
- **SDK resource detection without synthetic SDK names**: Resource construction combines base host/process/VCS/k8s attributes and SDK `telemetry.sdk.*` defaults with `OTELResourceDetector().detect()` last so `OTEL_SERVICE_NAME` and `OTEL_RESOURCE_ATTRIBUTES` take precedence, while metric resources keep the `#4697` key filter to avoid series splits.
- **Native OTel SDK log pipeline**: `OTelLoggingHandler` builds SDK `LogRecord` objects (masked via `mask_secrets`, excluding prompt/reply keys) and submits them to a lazy `LoggerProvider` + `BatchLogRecordProcessor` encoding via `encode_logs`.
- **Single W3C propagator**: `TraceContextTextMapPropagator` backs both HTTP headers (`_HeaderGetter`/`_HeaderSetter`, case-insensitive match with lowercase output) and child process environments (`_EnvGetter`/`_EnvSetter`, uppercase `TRACEPARENT` and `TRACESTATE`).

## Rejected alternatives

- **SDK OTLP/HTTP exporters directly (`OTLPSpanExporter`)**: Rejected because they bind their own `requests.Session`, bypassing the egress-checked client (`devops_cli.http.entry`), dry-run gating, and `FakeCollector` contract suite.
- **Removing `get_recent_spans()` OTLP dict compatibility**: Rejected because unrelated AI, sandbox, and profiling tests inspect `get_recent_spans()`. Encoding each ended `ReadableSpan` via `encode_spans([span])` and `MessageToDict` preserves compatibility without any hand-built encoder or OTLP/JSON literal in `src/devops_cli`.
