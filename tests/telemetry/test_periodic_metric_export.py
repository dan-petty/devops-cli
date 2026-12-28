"""A process that runs on exports its metrics at a fixed interval (#5916).

The pod of a Job runs one long command. Its metrics left the pod only when the process ended, so a
Job showed no tokens, requests or spend while it ran. The interval is OpenTelemetry's
`OTEL_METRIC_EXPORT_INTERVAL`, in milliseconds, 60000 when it is not set. The Service keeps its
flush after each round, and the reader gives only what changed since the collection before it, so
a periodic export and a flush send each count once.
"""

from __future__ import annotations

import threading
from itertools import pairwise
from typing import Any

import pytest

from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.instruments import AI_TOKENS_TOTAL, emit
from devops_cli.telemetry.tracer import OTelTelemetryClient, get_tracer, reset_tracer, trace_span
from tests.support.fakes.otlp import FakeCollector, exported_metrics, metric_points
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

_TOKENS = {"operation": "chat", "type": "prompt"}
_INTERVAL_VARIABLE = "OTEL_METRIC_EXPORT_INTERVAL"
_EXPORT_THREAD_NAME = "devops-otel-metrics"


def _live_export_threads(threads: list[threading.Thread]) -> list[str]:
    """The names of the periodic export threads of `threads` that are alive now."""
    return [thread.name for thread in threads if thread.is_alive()]


def _received_tokens(otlp: FakeCollector) -> list[tuple[dict[str, Any], float]]:
    return metric_points(otlp.received(OtlpSignal.METRICS), AI_TOKENS_TOTAL.name)


def _token_point_times(otlp: FakeCollector) -> list[tuple[int, int]]:
    """The start and end time of each exported token point, in the order the collector got them."""
    return [
        (int(point["startTimeUnixNano"]), int(point["timeUnixNano"]))
        for metric in exported_metrics(otlp.received(OtlpSignal.METRICS))
        if metric["name"] == AI_TOKENS_TOTAL.name
        for point in metric["sum"]["dataPoints"]
    ]


def test_a_long_command_exports_its_metrics_before_it_ends(
    otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify the collector gets the tokens of a command while the command still runs."""
    monkeypatch.setenv(_INTERVAL_VARIABLE, "10")
    reset_tracer()

    with trace_span("cli.long-command"):
        emit(AI_TOKENS_TOTAL, 120.0, _TOKENS)
        exported_while_running = wait_until(lambda: bool(_received_tokens(otlp)))
        received = _received_tokens(otlp)

    assert (exported_while_running, received) == (True, [(_TOKENS, 120.0)])


def test_a_periodic_export_and_a_round_flush_send_each_count_once_in_time_order(
    otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify the deltas of the periodic export and of the flush of the Service add up to what
    the process counted, and each starts where the one before it ended, so the collector drops
    none as out of order."""
    monkeypatch.setenv(_INTERVAL_VARIABLE, "10")
    reset_tracer()

    emit(AI_TOKENS_TOTAL, 3.0, _TOKENS)
    assert wait_until(lambda: bool(_received_tokens(otlp)))
    emit(AI_TOKENS_TOTAL, 2.0, _TOKENS)
    get_tracer().flush()

    values = [value for _attributes, value in _received_tokens(otlp)]
    times = _token_point_times(otlp)
    assert (len(values) >= 2, sum(values)) == (True, 5.0)
    assert all(
        later_start >= earlier_end and later_end > earlier_end
        for (_start, earlier_end), (later_start, later_end) in pairwise(times)
    )


def test_a_short_command_exports_its_metrics_once_when_it_ends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify a command that ends before the first interval exports once, at its end, and leaves
    no export thread running."""
    monkeypatch.delenv(_INTERVAL_VARIABLE, raising=False)
    before = set(threading.enumerate())
    collector = FakeCollector()
    client = collector.client()

    client.increment_counter(AI_TOKENS_TOTAL.name, 7.0, attributes=_TOKENS)
    client.shutdown()

    started_and_alive = [
        thread for thread in threading.enumerate() if thread not in before and thread.is_alive()
    ]
    assert (
        len(collector.received(OtlpSignal.METRICS)),
        metric_points(collector.received(OtlpSignal.METRICS), AI_TOKENS_TOTAL.name),
        started_and_alive,
    ) == (1, [(_TOKENS, 7.0)], [])


def test_shutdown_while_the_export_thread_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify `shutdown` ends with no exception and leaves no export thread while the periodic
    export thread starts in another thread (#12025)."""
    monkeypatch.setenv(_INTERVAL_VARIABLE, "10")
    entered, release = threading.Event(), threading.Event()
    export_threads: list[threading.Thread] = []
    original_start = threading.Thread.start

    def held_start(thread: threading.Thread) -> None:
        if thread.name != _EXPORT_THREAD_NAME:
            original_start(thread)
            return
        export_threads.append(thread)
        entered.set()
        assert release.wait(THREAD_HANDOFF_BOUND_SECONDS)
        original_start(thread)

    monkeypatch.setattr(threading.Thread, "start", held_start)
    client = FakeCollector().client()
    metric_thread = threading.Thread(
        target=lambda: client.increment_counter(AI_TOKENS_TOTAL.name, 1.0, attributes=_TOKENS)
    )
    metric_thread.start()
    assert entered.wait(THREAD_HANDOFF_BOUND_SECONDS)

    failures: list[BaseException] = []
    shutdown_ready = threading.Event()

    def close_client() -> None:
        shutdown_ready.set()
        try:
            client.shutdown()
        except BaseException as exc:  # noqa: BLE001
            failures.append(exc)

    shutdown_thread = threading.Thread(target=close_client)
    shutdown_thread.start()
    assert shutdown_ready.wait(THREAD_HANDOFF_BOUND_SECONDS)
    # This short window checks that `shutdown` waits for the held start. It opens only once the
    # shutdown thread is at its call, so it times the lock, not a thread start-up.
    shutdown_ended_while_held = wait_until(lambda: not shutdown_thread.is_alive(), bound=0.2)
    release.set()
    metric_thread.join(THREAD_HANDOFF_BOUND_SECONDS)
    shutdown_thread.join(THREAD_HANDOFF_BOUND_SECONDS)

    assert (
        failures,
        client._periodic_export,
        shutdown_ended_while_held,
        len(export_threads),
        _live_export_threads(export_threads),
    ) == ([], None, False, 1, [])


def test_a_metric_of_a_closed_client_starts_no_export_thread() -> None:
    """Verify a metric that a closed client is asked for leaves no periodic export thread
    (#12025)."""
    client = FakeCollector().client()
    client.shutdown()
    before = set(threading.enumerate())

    client.increment_counter(AI_TOKENS_TOTAL.name, 1.0, attributes=_TOKENS)

    started_export_threads = [
        thread.name
        for thread in threading.enumerate()
        if thread not in before and thread.name == _EXPORT_THREAD_NAME
    ]
    assert (client._periodic_export, started_export_threads) == (None, [])


@pytest.mark.parametrize(
    ("value", "seconds"),
    [
        pytest.param(None, 60.0, id="unset"),
        pytest.param("500", 0.5, id="milliseconds"),
        pytest.param("not-a-number", 60.0, id="not-a-number"),
        pytest.param("0", 60.0, id="zero"),
        pytest.param("-5", 60.0, id="negative"),
        pytest.param("inf", 60.0, id="infinite"),
    ],
)
def test_the_interval_comes_from_otel_metric_export_interval(
    monkeypatch: pytest.MonkeyPatch, value: str | None, seconds: float
) -> None:
    """Verify the interval is the variable's milliseconds, and the default of OpenTelemetry for a
    value that is not a number of milliseconds above zero."""
    if value is None:
        monkeypatch.delenv(_INTERVAL_VARIABLE, raising=False)
    else:
        monkeypatch.setenv(_INTERVAL_VARIABLE, value)

    client = OTelTelemetryClient(enabled=True, exporter=FakeCollector())

    assert client.metric_export_interval == seconds
