"""Tests for single monotonic deadline enforcement in `OTelTelemetryClient.flush` (#9992)."""

from __future__ import annotations

import threading
from concurrent.futures import Future
from typing import Any

import pytest

from devops_cli.config.defaults import DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS
from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.tracer import OTelTelemetryClient
from tests.support.fakes.otlp import FakeCollector
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS


def test_flush_bounds_lock_wait_to_timeout() -> None:
    """When another thread holds `_flush_lock` past `timeout`, `flush(timeout)` returns at its
    deadline without blocking unbounded on lock acquisition (#9992), and says so."""
    client = OTelTelemetryClient(enabled=False)
    done = threading.Event()
    results: list[bool] = []
    client._flush_lock.acquire()
    worker = threading.Thread(
        target=lambda: (results.append(client.flush(timeout=0.05)), done.set()),
        daemon=True,
    )
    try:
        worker.start()
        returned_while_locked = done.wait(THREAD_HANDOFF_BOUND_SECONDS)
    finally:
        client._flush_lock.release()
        worker.join(THREAD_HANDOFF_BOUND_SECONDS)

    assert returned_while_locked
    assert results == [False]


def test_flush_bounds_sdk_force_flush_that_ignores_timeout_millis() -> None:
    """Even when a provider's `force_flush(timeout_millis)` ignores its timeout argument
    (opentelemetry-python#4568), `flush(timeout)` returns within the shared deadline and
    skips subsequent waits after the deadline expires (#9992)."""
    release = threading.Event()
    done = threading.Event()
    received_ms: list[int] = []
    results: list[bool] = []

    class _HangingProvider:
        def force_flush(self, timeout_millis: int = 30000) -> bool:
            received_ms.append(timeout_millis)
            release.wait(THREAD_HANDOFF_BOUND_SECONDS * 2)
            return False

    client = OTelTelemetryClient(enabled=False)
    client._tracer_provider = _HangingProvider()
    client._logger_provider = _HangingProvider()

    worker = threading.Thread(
        target=lambda: (results.append(client.flush(timeout=0.05)), done.set()),
        daemon=True,
    )
    try:
        worker.start()
        returned_before_release = done.wait(THREAD_HANDOFF_BOUND_SECONDS)
    finally:
        release.set()
        worker.join(THREAD_HANDOFF_BOUND_SECONDS)

    assert returned_before_release
    assert results == [False]
    assert len(received_ms) == 1
    assert received_ms[0] <= 50


def test_flush_shares_single_deadline_across_providers_and_futures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`flush(timeout)` subtracts elapsed time before each sequential wait (`force_flush` and
    `wait_futures`) rather than giving the full `timeout` to each step (#9992)."""
    recorded: dict[str, Any] = {}
    release = threading.Event()

    class _SlowProvider:
        def force_flush(self, timeout_millis: int = 30000) -> bool:
            recorded["tracer_ms"] = timeout_millis
            release.wait(0.06)
            return True

    def _fake_wait(futures: Any, *, timeout: float | None = None) -> tuple[set[Any], set[Any]]:
        recorded["futures_timeout"] = timeout
        return set(), set(futures)

    monkeypatch.setattr("devops_cli.telemetry.tracer.wait_futures", _fake_wait)
    client = OTelTelemetryClient(enabled=False)
    client._tracer_provider = _SlowProvider()
    pending: Future[None] = Future()
    client._pending.add(pending)

    assert client.flush(timeout=0.20) is False

    assert "tracer_ms" in recorded
    assert "futures_timeout" in recorded
    assert recorded["futures_timeout"] < 0.16


def test_flush_propagates_provider_error_before_deadline() -> None:
    """An exception raised by `force_flush` before the deadline propagates rather than being
    swallowed inside the daemon worker thread (#9992)."""

    class _FailingProvider:
        def force_flush(self, timeout_millis: int = 30000) -> bool:
            raise RuntimeError("boom-provider")

    client = OTelTelemetryClient(enabled=False)
    client._tracer_provider = _FailingProvider()

    with pytest.raises(RuntimeError, match="boom-provider"):
        client.flush(timeout=1.0)


def test_flush_says_that_it_ended_before_its_deadline() -> None:
    """A flush that exports all it holds returns True, also when the collector refuses the export:
    `export_failures` holds that (#11388)."""
    collector = FakeCollector()
    client = collector.client()
    with client.span("taken"):
        pass
    taken = client.flush(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    collector.refuse()
    with client.span("refused"):
        pass
    refused = client.flush(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    client.shutdown()

    assert (taken, refused, client.export_successes, client.export_failures) == (True, True, 1, 1)


def test_the_flush_of_a_closed_client_exports_nothing_and_says_so() -> None:
    """A closed client sends nothing, so its flush is no proof of an export (#11388)."""
    client = FakeCollector().client()
    client.shutdown()

    assert client.flush() is False


def test_a_read_of_the_fake_gives_the_flush_more_time_than_the_product(
    otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A slow runner can need more than the product's deadline to export, and a read that went on
    at that deadline saw no span of a test that recorded one (#11545)."""
    deadlines: list[float] = []

    def _flush(
        self: OTelTelemetryClient, timeout: float = DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS
    ) -> bool:
        deadlines.append(timeout)
        return True

    with_own_client = FakeCollector()
    client = with_own_client.client()
    monkeypatch.setattr(OTelTelemetryClient, "flush", _flush)

    reads = (otlp.spans, with_own_client.spans)
    otlp.clear()
    client.shutdown()

    assert reads == ([], [])
    assert deadlines[:3] == [THREAD_HANDOFF_BOUND_SECONDS] * 3
    assert THREAD_HANDOFF_BOUND_SECONDS > DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS


class _HeldCollector(FakeCollector):
    """A collector that answers no export until the test releases it."""

    def __init__(self) -> None:
        super().__init__()
        self.release = threading.Event()

    def export(self, signal: OtlpSignal, body: bytes, content_type: str) -> None:
        self.release.wait(THREAD_HANDOFF_BOUND_SECONDS * 2)
        super().export(signal, body, content_type)


def test_a_read_of_the_fake_fails_when_its_flush_does_not_end() -> None:
    """A read that goes on with exports still queued shows a part of them as all of them, so the
    test fails far from the cause (#11545). The next read, after the export, sees the span."""
    collector = _HeldCollector()
    client = collector.client()
    collector.flush_before_reads(lambda: client.flush(timeout=0.05))
    with client.span("held"):
        pass
    try:
        with pytest.raises(TimeoutError, match="flush before this read did not end"):
            _ = collector.spans
        with pytest.raises(TimeoutError, match="flush before this read did not end"):
            collector.clear()
    finally:
        collector.release.set()
    collector.flush_before_reads(lambda: client.flush(THREAD_HANDOFF_BOUND_SECONDS))
    spans = [span.name for span in collector.spans]
    client.shutdown()

    assert spans == ["held"]
