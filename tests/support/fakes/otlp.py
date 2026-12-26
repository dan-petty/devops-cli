"""The OpenTelemetry collector's fake: an `OtlpExporter` that records each export (#1319).

`OTelTelemetryClient` hands each export request to an `OtlpExporter`
(`devops_cli.telemetry.exporter`). `FakeCollector` is that exporter for tests: it records each
request as the collector receives it, and reads back the exported spans, metric data points and
log records as plain values. `answer(status)` and `refuse()` make its exports and its probe fail
with the texts of the real exporter, and `accept()` makes them succeed again.

The fake decodes an OTLP/JSON request of any signal, and an OTLP/HTTP protobuf trace request,
which the library span exporter sends (`devops_cli.telemetry.library_spans`), with the
`opentelemetry.proto` request class. `protobuf_traces_payload` gives a protobuf request the shape
of the OTLP/JSON request it encodes, so one plain-value view reads both.

The `otlp` fixture installs the fake as the process's exporter with export on, so code under test
exports to it. Each read first waits for the exports the tracer queued, through the tracer's
public `flush()`, so no test sleeps. That flush has `THREAD_HANDOFF_BOUND_SECONDS`, not the short
deadline of the product, and a read whose flush did not end by then fails (#11545). `received`
reads with no flush, for an export that the process makes by itself while it runs.
`tests/telemetry/test_otlp_exporter_contract.py` holds the fake to `HttpOtlpExporter` over a
loopback OTLP/HTTP receiver.

Every support module is a plugin of each run, and the fail-to-pass replay runs new tests on the
base tree, so the names of `devops_cli.telemetry.exporter` are imported in the functions that use
them.
"""

from __future__ import annotations

import base64
import json
import threading
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

if TYPE_CHECKING:
    from devops_cli.telemetry.exporter import OtlpSignal, ProbeResult
    from devops_cli.telemetry.tracer import OTelTelemetryClient

FAKE_COLLECTOR_ENDPOINT = "http://otlp.example.com:4318"


@dataclass(frozen=True)
class Export:
    """One export request as the collector receives it."""

    signal: OtlpSignal
    payload: dict[str, Any]


@dataclass(frozen=True)
class ExportedSpan:
    """One exported span, as plain values."""

    name: str
    attributes: dict[str, Any]
    trace_id: str
    span_id: str
    parent_span_id: str | None
    kind: str
    status_code: str
    status_message: str
    links: tuple[tuple[str, str], ...]
    events: tuple[str, ...]


def plain_attributes(attributes: list[dict[str, Any]]) -> dict[str, Any]:
    """OTLP key-value attributes as a dict of their plain values."""
    return {attr["key"]: next(iter(attr["value"].values())) for attr in attributes}


def _exported_span(span: dict[str, Any]) -> ExportedSpan:
    status = span.get("status", {})
    return ExportedSpan(
        name=span["name"],
        attributes=plain_attributes(span.get("attributes", [])),
        trace_id=span["traceId"],
        span_id=span["spanId"],
        parent_span_id=span.get("parentSpanId"),
        kind=span.get("kind", ""),
        status_code=status.get("code", ""),
        status_message=status.get("message", ""),
        links=tuple((link["traceId"], link["spanId"]) for link in span.get("links", [])),
        events=tuple(event["name"] for event in span.get("events", [])),
    )


def _hex_ids(record: dict[str, Any]) -> None:
    for key in ("traceId", "spanId", "parentSpanId"):
        if key in record:
            record[key] = base64.b64decode(record[key]).hex()


def protobuf_traces_payload(body: bytes) -> dict[str, Any]:
    """An OTLP/HTTP protobuf trace request as the OTLP/JSON request it encodes, ids in hex."""
    from google.protobuf.json_format import MessageToDict
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
        ExportTraceServiceRequest,
    )

    payload = MessageToDict(ExportTraceServiceRequest.FromString(body))
    for resource in payload.get("resourceSpans", []):
        for scope in resource.get("scopeSpans", []):
            for span in scope.get("spans", []):
                _hex_ids(span)
                for link in span.get("links", []):
                    _hex_ids(link)
    return payload


def protobuf_metrics_payload(body: bytes) -> dict[str, Any]:
    """An OTLP/HTTP protobuf metrics request decoded to OTLP/JSON shape."""
    from google.protobuf.json_format import MessageToDict
    from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
        ExportMetricsServiceRequest,
    )

    return MessageToDict(
        ExportMetricsServiceRequest.FromString(body),
        use_integers_for_enums=True,
    )


def protobuf_logs_payload(body: bytes) -> dict[str, Any]:
    """An OTLP/HTTP protobuf logs request decoded to OTLP/JSON shape with hex ids."""
    from google.protobuf.json_format import MessageToDict
    from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import (
        ExportLogsServiceRequest,
    )

    payload = MessageToDict(
        ExportLogsServiceRequest.FromString(body),
        use_integers_for_enums=True,
    )
    for resource in payload.get("resourceLogs", []):
        for scope in resource.get("scopeLogs", []):
            for record in scope.get("logRecords", []):
                _hex_ids(record)
    return payload


def decode_export(signal: OtlpSignal, body: bytes, content_type: str) -> dict[str, Any]:
    """An export request as its OTLP/JSON payload; `ValueError` for a body the fake cannot read."""
    from devops_cli.telemetry.exporter import JSON_CONTENT_TYPE, PROTOBUF_CONTENT_TYPE, OtlpSignal

    if content_type == JSON_CONTENT_TYPE:
        payload: dict[str, Any] = json.loads(body)
        return payload
    if content_type == PROTOBUF_CONTENT_TYPE:
        if signal == OtlpSignal.TRACES:
            return protobuf_traces_payload(body)
        if signal == OtlpSignal.METRICS:
            return protobuf_metrics_payload(body)
        if signal == OtlpSignal.LOGS:
            return protobuf_logs_payload(body)
    raise ValueError(f"The OTLP fake cannot decode {content_type} on {signal}")


def _point_value(point: dict[str, Any]) -> Any:
    if "asDouble" in point:
        return point["asDouble"]
    if "asInt" in point:
        return float(point["asInt"])
    return point.get("sum")


def _metric_points(metric: dict[str, Any]) -> list[tuple[dict[str, Any], float]]:
    data = (
        metric.get("sum")
        or metric.get("exponentialHistogram")
        or metric.get("histogram")
        or metric["gauge"]
    )
    return [
        (plain_attributes(point.get("attributes", [])), _point_value(point))
        for point in data["dataPoints"]
    ]


def exported_metrics(payloads: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The metrics of OTLP/JSON export requests; a request of another signal holds none."""
    return [
        metric
        for payload in payloads
        for resource in payload.get("resourceMetrics", [])
        for scope in resource["scopeMetrics"]
        for metric in scope["metrics"]
    ]


def metric_points(
    payloads: Iterable[dict[str, Any]], name: str
) -> list[tuple[dict[str, Any], float]]:
    """Each data point of the metric `name` in OTLP/JSON export requests, as (attributes, value)."""
    return [
        point
        for metric in exported_metrics(payloads)
        if metric["name"] == name
        for point in _metric_points(metric)
    ]


def labels_match(attributes: Mapping[str, Any], labels: Mapping[str, str]) -> bool:
    """Whether `attributes` holds each label of `labels` with its value."""
    return all(str(attributes.get(key)) == value for key, value in labels.items())


def counter_value(collector: FakeCollector, name: str, labels: Mapping[str, str]) -> float:
    """The value of the counter `name` with `labels`: the sum of its exported deltas."""
    return sum(
        value for attributes, value in collector.points(name) if labels_match(attributes, labels)
    )


def gauge_value(collector: FakeCollector, name: str, labels: Mapping[str, str]) -> float | None:
    """The value of the newest exported point of the gauge `name` with `labels`, or None."""
    points = [
        value for attributes, value in collector.points(name) if labels_match(attributes, labels)
    ]
    return points[-1] if points else None


class FakeCollector:
    """An `OtlpExporter` that records each export request instead of sending it."""

    def __init__(self, endpoint: str = FAKE_COLLECTOR_ENDPOINT) -> None:
        self.endpoint = endpoint
        from devops_cli.telemetry.exporter import ProbeResult

        self.exports: list[Export] = []
        self._failure: str | None = None
        self._probe: ProbeResult = ProbeResult(True, "HTTP 200 OK")
        self._lock = threading.Lock()
        self._flush: Callable[[], bool] = lambda: True

    # The OtlpExporter protocol.

    def export(self, signal: OtlpSignal, body: bytes, content_type: str) -> None:
        from devops_cli.exceptions.telemetry import OtlpExportError
        from devops_cli.telemetry.exporter import OtlpSignal

        if self._failure is not None:
            raise OtlpExportError(self._failure)
        payload = decode_export(OtlpSignal(signal), body, content_type)
        with self._lock:
            self.exports.append(Export(OtlpSignal(signal), payload))

    def probe(self, timeout: float) -> ProbeResult:
        return self._probe

    def close(self) -> None:
        return None

    # How the collector answers.

    def answer(self, status_code: int) -> None:
        """Answer every export and probe with `status_code`, as a collector does."""
        from devops_cli.telemetry.exporter import ProbeResult, status_failure

        if 200 <= status_code < 300:
            self._failure = None
            self._probe = ProbeResult(True, f"HTTP {status_code} OK")
            return
        self._failure = status_failure(status_code)
        self._probe = ProbeResult(False, f"HTTP {status_code} probe failed")

    def refuse(self) -> None:
        """Refuse every connection, as a collector that does not run."""
        from devops_cli.telemetry.exporter import CONNECT_FAILED, PROBE_FAILED, ProbeResult

        self._failure = CONNECT_FAILED
        self._probe = ProbeResult(False, PROBE_FAILED)

    def accept(self) -> None:
        """Take every export again."""
        self.answer(200)

    # What the collector received.

    def client(self, **options: Any) -> OTelTelemetryClient:
        """An enabled telemetry client that exports to this fake; each read flushes it first."""
        from devops_cli.telemetry.tracer import OTelTelemetryClient

        client = OTelTelemetryClient(endpoint=self.endpoint, enabled=True, exporter=self, **options)
        self.flush_before_reads(lambda: client.flush(THREAD_HANDOFF_BOUND_SECONDS))
        return client

    def flush_before_reads(self, flush: Callable[[], bool]) -> None:
        """Call `flush` before each read, so a read sees every export queued before it. `flush`
        returns whether every export ended by its deadline."""
        self._flush = flush

    def _drain(self) -> None:
        """Wait for the exports queued so far. A read after a flush that did not end sees only a
        part of them, and the test then fails with no word of the flush (#11545)."""
        if not self._flush():
            raise TimeoutError(
                "The flush before this read did not end by its deadline, so exports can still be "
                "queued. The flush of a closed client gives the same answer."
            )

    def payloads(self, signal: OtlpSignal) -> list[dict[str, Any]]:
        """The export requests of one signal, once the exports queued so far are done."""
        self._drain()
        return self.received(signal)

    def received(self, signal: OtlpSignal) -> list[dict[str, Any]]:
        """The export requests of one signal that came in so far, with no flush: what the
        collector holds while the process still runs (#5916)."""
        with self._lock:
            return [export.payload for export in self.exports if export.signal == signal]

    @property
    def spans(self) -> list[ExportedSpan]:
        from devops_cli.telemetry.exporter import OtlpSignal

        return [
            _exported_span(span)
            for payload in self.payloads(OtlpSignal.TRACES)
            for resource in payload["resourceSpans"]
            for scope in resource["scopeSpans"]
            for span in scope["spans"]
        ]

    def event_attributes(self, name: str) -> list[dict[str, Any]]:
        """The plain attributes of each exported span event called `name`."""
        from devops_cli.telemetry.exporter import OtlpSignal

        return [
            plain_attributes(event.get("attributes", []))
            for payload in self.payloads(OtlpSignal.TRACES)
            for resource in payload["resourceSpans"]
            for scope in resource["scopeSpans"]
            for span in scope["spans"]
            for event in span.get("events", [])
            if event["name"] == name
        ]

    @property
    def metrics(self) -> list[dict[str, Any]]:
        from devops_cli.telemetry.exporter import OtlpSignal

        return exported_metrics(self.payloads(OtlpSignal.METRICS))

    def points(self, name: str) -> list[tuple[dict[str, Any], float]]:
        """Each data point of a metric, as (attributes, value)."""
        from devops_cli.telemetry.exporter import OtlpSignal

        return metric_points(self.payloads(OtlpSignal.METRICS), name)

    @property
    def log_records(self) -> list[dict[str, Any]]:
        from devops_cli.telemetry.exporter import OtlpSignal

        return [
            record
            for payload in self.payloads(OtlpSignal.LOGS)
            for resource in payload["resourceLogs"]
            for scope in resource["scopeLogs"]
            for record in scope["logRecords"]
        ]

    def clear(self) -> None:
        """Wait for the exports queued so far, and forget every export received."""
        self._drain()
        with self._lock:
            self.exports.clear()


@pytest.fixture
def otlp(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeCollector]:
    """The process's telemetry, exported with export on to a `FakeCollector` the test reads.

    `install_exporter` puts the fake in place of the configured exporter, so the tracer that
    `get_tracer()` builds, also after a `reset_tracer`, exports what `trace_span` and `emit`
    record to it. `remove_exporter` restores the configured exporter at teardown. The fixture
    removes `TRACEPARENT` and `TRACESTATE` from the environment, so a span of a test is a root
    span also in a pod of an Argo Workflow, which sets both in each pod (#9756).
    """
    from devops_cli.config.constants import CONST_TRACEPARENT_ENV_VAR, CONST_TRACESTATE_ENV_VAR
    from devops_cli.telemetry.tracer import get_tracer, install_exporter, remove_exporter

    monkeypatch.delenv(CONST_TRACEPARENT_ENV_VAR, raising=False)
    monkeypatch.delenv(CONST_TRACESTATE_ENV_VAR, raising=False)
    fake = FakeCollector()
    fake.flush_before_reads(lambda: get_tracer().flush(THREAD_HANDOFF_BOUND_SECONDS))
    install_exporter(fake)
    yield fake
    remove_exporter()
