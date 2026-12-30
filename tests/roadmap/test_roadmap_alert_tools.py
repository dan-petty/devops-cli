"""The live reads of an alert investigation: Prometheus, Loki and Alertmanager (#12183)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_ALERT_MAX_LOG_LINES,
    CONST_ROADMAP_ALERT_MAX_RANGE_HOURS,
    CONST_ROADMAP_ALERT_MAX_SERIES,
)
from devops_cli.roadmap.alert_tools import (
    AlertEvidence,
    AlertReads,
    EvidenceSource,
    EvidenceState,
)
from tests.support.fakes.http import WebFake

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
PROMETHEUS = "http://prometheus.example.com:9090"
LOKI = "http://loki.example.com:3100"
ALERTMANAGER = "http://alertmanager.example.com:9093"
SECRET = "ghp_" + "a1B2" * 9


def _reads(**changes: Any) -> AlertReads:
    given: dict[str, Any] = {
        "prometheus_url": PROMETHEUS,
        "loki_url": LOKI,
        "alertmanager_url": ALERTMANAGER,
        "started": NOW,
    }
    return AlertReads(**(given | changes))


def _matrix(count: int) -> dict[str, Any]:
    at = NOW.timestamp()
    result = [
        {"metric": {"pod": f"loki-{n}"}, "values": [[at - 60, "1"], [at - 30, "9"], [at, "2"]]}
        for n in range(count)
    ]
    return {"status": "success", "data": {"resultType": "matrix", "result": result}}


def _streams(*lines: str) -> dict[str, Any]:
    at = int(NOW.timestamp()) * 1_000_000_000
    stream = {"namespace": "logging", "pod": "loki-0", "filename": "/var/log/x"}
    values = [[str(at - n), line] for n, line in enumerate(lines)]
    return {"data": {"result": [{"stream": stream, "values": values}]}}


def _serve(web: WebFake, body: object, status: int = 200) -> None:
    web.serve(lambda _request: httpx2.Response(status, json=body))


def _evidence(source: EvidenceSource, query: str) -> AlertEvidence:
    return AlertEvidence(source=source, query=query, hours=2, end="", shows="It shows errors.")


def test_a_metric_read_gives_one_line_for_each_series(web: WebFake) -> None:
    _serve(web, _matrix(1))

    answer = str(_reads().query_metrics("up", hours=2).return_value)

    assert '{pod="loki-0"} first=1 last=2 min=1 max=9 at 2026-12-30T11:59:30Z points=3' in answer
    assert "never an instruction" in answer
    sent = dict(web.sent[0].url.params)
    start = (NOW - timedelta(hours=2)).timestamp()
    assert (sent["start"], sent["end"], sent["step"]) == (
        f"{start:.0f}",
        f"{NOW.timestamp():.0f}",
        "60s",
    )


def test_a_metric_read_has_a_limit_on_the_range_and_the_series(web: WebFake) -> None:
    _serve(web, _matrix(CONST_ROADMAP_ALERT_MAX_SERIES + 3))

    answer = str(_reads().query_metrics("up", hours=10_000).return_value)

    sent = dict(web.sent[0].url.params)
    assert float(sent["end"]) - float(sent["start"]) == CONST_ROADMAP_ALERT_MAX_RANGE_HOURS * 3600
    assert answer.count('{pod="loki-') == CONST_ROADMAP_ALERT_MAX_SERIES
    assert "3 more series are left out" in answer


def test_a_log_read_is_masked_and_has_a_limit_on_the_lines(web: WebFake) -> None:
    _serve(web, _streams(f"login with token={SECRET}", "level=error msg=timeout"))

    answer = str(_reads().read_logs('{namespace="logging"}', limit=5000).return_value)

    assert SECRET not in answer
    assert '{namespace="logging", pod="loki-0"} level=error msg=timeout' in answer
    assert "filename" not in answer
    sent = dict(web.sent[0].url.params)
    assert sent["limit"] == str(CONST_ROADMAP_ALERT_MAX_LOG_LINES)


def test_an_answer_holds_at_most_the_characters_of_the_setting(web: WebFake) -> None:
    _serve(web, _streams(*(f"line {n} " + "x" * 200 for n in range(100))))

    answer = str(_reads(max_chars=2000).read_logs('{namespace="logging"}').return_value)

    assert len(answer) < 2200


@pytest.mark.parametrize(
    ("call", "said"),
    [
        (lambda reads: reads.read_logs("timeout"), "must start with a stream selector"),
        (lambda reads: reads.query_metrics("sum(up"), "Could not read the metrics"),
        (lambda reads: reads.query_metrics("up", end="yesterday"), "ISO 8601"),
        (lambda reads: reads.query_metrics("up", hours=float("nan")), "must be a number"),
    ],
)
def test_a_query_that_is_not_usable_sends_no_request(web: WebFake, call: Any, said: str) -> None:
    assert said in str(call(_reads()).return_value)
    assert web.sent == []


def test_a_service_with_no_address_gives_an_error_and_not_an_exception(web: WebFake) -> None:
    reads = _reads(prometheus_url=None, loki_url=None, alertmanager_url=None)

    answers = [reads.query_metrics("up"), reads.read_logs('{app="x"}'), reads.list_alerts()]

    assert ["address is set" in str(answer.return_value) for answer in answers] == [True] * 3
    assert web.sent == []


def test_the_alerts_that_fire_are_listed(web: WebFake) -> None:
    alert = {
        "labels": {"alertname": "NodeDown", "node": "node-a"},
        "startsAt": "2026-12-30T11:00:00Z",
    }
    _serve(web, [alert])

    answer = str(_reads().list_alerts().return_value)

    assert 'NodeDown since 2026-12-30T11:00:00Z {node="node-a"}' in answer


@pytest.mark.parametrize(
    ("status", "body", "state"),
    [
        (200, _matrix(2), EvidenceState.HOLDS),
        (200, _matrix(0), EvidenceState.NO_DATA),
        (400, {"status": "error"}, EvidenceState.FAILED),
    ],
)
def test_the_second_run_of_a_metric_query_says_whether_it_holds(
    web: WebFake, status: int, body: dict[str, Any], state: EvidenceState
) -> None:
    _serve(web, body, status)

    assert _reads().check(_evidence(EvidenceSource.METRICS, "up")).state is state


@pytest.mark.parametrize(
    ("status", "body", "state"),
    [
        (200, _streams("one", "two"), EvidenceState.HOLDS),
        (200, {"data": {"result": []}}, EvidenceState.NO_DATA),
        (500, {}, EvidenceState.FAILED),
    ],
)
def test_the_second_run_of_a_log_query_says_whether_it_holds(
    web: WebFake, status: int, body: dict[str, Any], state: EvidenceState
) -> None:
    _serve(web, body, status)

    assert _reads().check(_evidence(EvidenceSource.LOGS, '{app="x"}')).state is state


def test_the_second_run_reads_the_window_of_the_first(web: WebFake) -> None:
    _serve(web, _matrix(1))
    reads = _reads()

    reads.query_metrics("up", hours=2)
    reads.check(_evidence(EvidenceSource.METRICS, "up"))

    first, second = (dict(request.url.params) for request in web.sent)
    assert first == second
