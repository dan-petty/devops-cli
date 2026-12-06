"""Unit tests for OpenTelemetry client shutdown synchronization and thread joining, and for the
export that a shut-down client refuses."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path

import httpx2
import pytest
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider

import devops_cli.telemetry.tracer as tr
from devops_cli.telemetry.exporter import PROTOBUF_CONTENT_TYPE, OtlpSignal
from devops_cli.telemetry.library_spans import SeamSpanExporter
from devops_cli.telemetry.logging_bridge import (
    attach_otel_logging_handler,
    detach_otel_logging_handler,
)
from devops_cli.telemetry.tracer import (
    OTelTelemetryClient,
    get_tracer,
    reset_tracer,
)
from tests.support.fakes.github import GitHubApiFake
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS


def _answer_the_collector(request: httpx2.Request) -> httpx2.Response | None:
    """Answer the metric path of the collector, as a collector that took the batch does."""
    if request.url.path == "/v1/metrics":
        return httpx2.Response(HTTPStatus.OK)
    return None


def test_a_trace_batch_of_a_closed_client_reaches_no_collector(
    config: Callable[..., Path], github_api: GitHubApiFake
) -> None:
    """Verify a trace batch that a dropped client exports sends no request."""
    config(telemetry={"enabled": True})
    client = get_tracer()
    reset_tracer()

    sent = client.export_encoded(OtlpSignal.TRACES, b"\x0a\x8f\x01\x00", PROTOBUF_CONTENT_TYPE)

    assert sent is False
    assert github_api.requested == []


def test_a_batch_of_a_dropped_provider_reaches_no_collector(
    config: Callable[..., Path], github_api: GitHubApiFake
) -> None:
    """Verify a batch of a provider that a dropped tracer owned sends no request."""
    config(telemetry={"enabled": True})
    exporter = SeamSpanExporter(get_tracer())
    provider = TracerProvider()
    span = provider.get_tracer("test").start_span("library_span")
    span.end()
    assert isinstance(span, ReadableSpan)
    reset_tracer()

    exporter.export([span])

    assert github_api.requested == []


def test_a_metric_batch_goes_out_before_the_client_closes(
    config: Callable[..., Path], github_api: GitHubApiFake
) -> None:
    """Verify the metric batch that the client holds reaches the collector before the close."""
    config(telemetry={"enabled": True})
    github_api.serve(_answer_the_collector)
    client = get_tracer()
    client.record_gauge("test_metric", 1.0)

    client.shutdown()

    assert [(request.method, request.url.path) for request in github_api.sent] == [
        ("POST", "/v1/metrics")
    ]


def test_shutdown_joins_all_worker_threads(
    monkeypatch: pytest.MonkeyPatch, refusing_port: int
) -> None:
    """Verify shutdown waits for in-flight executor threads before returning."""
    initial_threads = {
        t for t in threading.enumerate() if t.name.startswith("devops-otel") and t.is_alive()
    }
    started = threading.Event()
    completed = threading.Event()
    finish = threading.Event()

    def slow_send(
        self: OTelTelemetryClient, signal: object, body: bytes, content_type: str
    ) -> None:
        started.set()
        finish.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
        completed.set()

    monkeypatch.setattr(OTelTelemetryClient, "_send_encoded_sync", slow_send)
    client = OTelTelemetryClient(endpoint=f"http://127.0.0.1:{refusing_port}", enabled=True)

    client._queue_export(OtlpSignal.METRICS, b"", PROTOBUF_CONTENT_TYPE)
    assert started.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    shutdown_thread = threading.Thread(target=client.shutdown, name="test-otel-shutdown")
    shutdown_thread.start()

    try:
        assert not completed.is_set()
        assert shutdown_thread.is_alive()
    finally:
        finish.set()
        shutdown_thread.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    assert not shutdown_thread.is_alive()
    assert completed.is_set()
    assert client._executor is None
    otel_threads = [
        t
        for t in threading.enumerate()
        if t.name.startswith("devops-otel") and t.is_alive() and t not in initial_threads
    ]
    assert otel_threads == []


def test_logging_handler_does_not_resurrect_tracer_when_none_is_active() -> None:
    """A log record emitted after reset_tracer must not instantiate a new global tracer."""
    reset_tracer()
    attach_otel_logging_handler()
    try:
        assert tr._GLOBAL_TRACER is None
        logging.getLogger("test.component").warning("Transient warning during teardown")
        assert tr._GLOBAL_TRACER is None
    finally:
        detach_otel_logging_handler()
