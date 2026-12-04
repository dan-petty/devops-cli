# Tasks

## 1. Behavior

- [x] 1.1 Write failing protobuf contract, multi-span batching, resource env, log export, and source scan tests
  - Verification: `$ uv run pytest tests/telemetry/test_otlp_exporter_contract.py tests/telemetry/test_telemetry.py`
- [x] 1.2 Extend `FakeCollector` to decode protobuf metrics and logs and switch `HttpOtlpExporter.probe` to protobuf
  - Verification: `$ uv run pytest tests/telemetry/test_otlp_exporter_contract.py`
- [x] 1.3 Move `OTelTelemetryClient` spans, metrics, and logs onto SDK providers and `encode_spans`, `encode_metrics`, and `encode_logs`, and delete `LogfireOTelBridgeProcessor`
  - Verification: `$ uv run pytest tests/telemetry tests/server`
- [x] 1.4 Replace hand-written `traceparent` code in `propagation.py`, `context.py`, `server/app.py`, and `server/service.py` with `TraceContextTextMapPropagator`
  - Verification: `$ uv run pytest tests/telemetry/test_trace_propagation.py tests/telemetry/test_library_spans.py`

## 2. Documents

- [x] 2.1 Update `ARCHITECTURE.md` and `docs/TELEMETRY.md` if affected and verify docs and OpenSpec checks
  - Verification: `$ uv run devops docs check && uv run devops openspec check`
