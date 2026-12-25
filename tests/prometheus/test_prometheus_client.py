"""The Prometheus client and the checks before a request, over the HTTP fake.

`PrometheusClient` builds its httpx2 client through the HTTP entry point, so the `web` fixture
answers each request below it. The fake vets each host at the client's egress level, as the real
connect does. A test reads the request that reached the fake, never a patched client.
"""

from __future__ import annotations

import httpx2
import pytest

from devops_cli.exceptions import ServiceRequestError, SSRFBlockedError
from devops_cli.http.egress import EgressLevel
from devops_cli.prometheus.client import (
    MAX_PROMQL_LENGTH,
    DurationTooLongError,
    PrometheusClient,
    PrometheusContentTypeError,
    expression_problem,
    parse_duration,
    parse_time_option,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake

BASE = "http://prometheus.example.com:9090"
VECTOR = {
    "status": "success",
    "data": {"resultType": "vector", "result": [{"metric": {}, "value": [1700000000, "3.5"]}]},
}


def _serve(web: WebFake, path: str, response: httpx2.Response) -> None:
    """Answer each request to `path` with `response`."""
    web.serve(lambda request: response if request.url.path == path else None)


def _client() -> PrometheusClient:
    return PrometheusClient(BASE, EgressLevel.LOOPBACK)


def test_an_instant_query_sends_the_expression_and_returns_the_answer(web: WebFake) -> None:
    """The instant query is one GET of the query endpoint, and the JSON answer comes back whole."""
    _serve(web, "/api/v1/query", httpx2.Response(200, json=VECTOR))

    with _client() as prometheus:
        answer = prometheus.query("up")

    assert (answer, [dict(request.url.params) for request in web.sent]) == (
        VECTOR,
        [{"query": "up"}],
    )


def test_an_instant_query_at_a_time_sends_that_time(web: WebFake) -> None:
    """A named time becomes the `time` parameter; without one the parameter is absent."""
    _serve(web, "/api/v1/query", httpx2.Response(200, json=VECTOR))

    with _client() as prometheus:
        prometheus.query("up", at="2026-11-01T00:00:00Z")
        prometheus.query("up")

    assert [dict(request.url.params) for request in web.sent] == [
        {"query": "up", "time": "2026-11-01T00:00:00Z"},
        {"query": "up"},
    ]


def test_a_range_query_sends_the_window_and_the_step(web: WebFake) -> None:
    """The range query is one GET of the range endpoint with the start, the end and the step."""
    matrix = {"status": "success", "data": {"resultType": "matrix", "result": []}}
    _serve(web, "/api/v1/query_range", httpx2.Response(200, json=matrix))

    with _client() as prometheus:
        answer = prometheus.query_range("up", start="100", end="200", step="30s")

    assert (answer, [dict(request.url.params) for request in web.sent]) == (
        matrix,
        [{"query": "up", "start": "100", "end": "200", "step": "30s"}],
    )


def test_a_server_that_answers_with_html_raises_the_content_type_it_sent(web: WebFake) -> None:
    """A page that is not JSON is no answer: the error names the content type."""
    _serve(web, "/api/v1/query", httpx2.Response(200, html="<html></html>"))

    with pytest.raises(PrometheusContentTypeError) as raised, _client() as prometheus:
        prometheus.query("up")

    assert "text/html" in str(raised.value)


def test_a_failed_status_raises_before_the_body_is_read(web: WebFake) -> None:
    """A 500 is a `ServiceRequestError` after one attempt, so the caller cannot take its body for
    an answer."""
    _serve(web, "/api/v1/query", httpx2.Response(500, json=VECTOR))

    with pytest.raises(ServiceRequestError) as raised, _client() as prometheus:
        prometheus.query("up")

    assert (raised.value.status_code, raised.value.attempts, len(web.sent)) == (500, 1, 1)


def test_a_query_answers_after_two_503_replies_in_three_attempts(
    web: WebFake, clock: ClockFake
) -> None:
    """Prometheus answers 503 for some seconds after its pod starts again (#5532)."""
    answers = iter([httpx2.Response(503), httpx2.Response(503)])
    web.serve(lambda request: next(answers, httpx2.Response(200, json=VECTOR)))

    with _client() as prometheus:
        answer = prometheus.query("up")

    assert (answer, len(web.sent), len(clock.waits)) == (VECTOR, 3, 2)


def test_a_prometheus_that_stays_down_raises_the_service_error(
    web: WebFake, clock: ClockFake
) -> None:
    """After 4 attempts the error names Prometheus, the status and the attempts."""
    _serve(web, "/api/v1/query", httpx2.Response(503))

    with pytest.raises(ServiceRequestError) as raised, _client() as prometheus:
        prometheus.query("up")

    assert (raised.value.status_code, raised.value.attempts, len(web.sent)) == (503, 4, 4)
    assert raised.value.message.startswith("Prometheus failed after 4 attempts in ")


def test_a_prometheus_that_refuses_the_connection_names_its_setting(
    web: WebFake, clock: ClockFake
) -> None:
    """A network error has no status, and the hint names `prometheus.url`."""
    web.refuse(f"{BASE}/api/v1/query?query=up")

    with pytest.raises(ServiceRequestError) as raised, _client() as prometheus:
        prometheus.query("up")

    assert (raised.value.status_code, "prometheus.url" in raised.value.message) == (None, True)


def test_an_address_the_level_refuses_is_refused_before_a_request(web: WebFake) -> None:
    """A private address at the loopback level raises the refusal, and no request is recorded."""
    prometheus = PrometheusClient("http://10.0.0.1:9090", EgressLevel.LOOPBACK)

    with pytest.raises(SSRFBlockedError, match="egress level refuses"), prometheus:
        prometheus.query("up")

    assert web.recorded == []


def test_the_rules_of_an_empty_answer_are_an_empty_document(web: WebFake) -> None:
    """A rules answer with no body is `{}`, so a caller finds no group."""
    _serve(web, "/api/v1/rules", httpx2.Response(200))

    with _client() as prometheus:
        assert prometheus.rules() == {}


def test_the_rules_and_the_targets_are_read_from_their_endpoints(web: WebFake) -> None:
    """The rules come from the rules endpoint and the scrape targets from the targets endpoint."""
    rules = {"data": {"groups": [{"name": "node", "rules": []}]}}
    targets = {"data": {"activeTargets": [{"health": "up"}]}}
    _serve(web, "/api/v1/rules", httpx2.Response(200, json=rules))
    _serve(web, "/api/v1/targets", httpx2.Response(200, json=targets))

    with _client() as prometheus:
        answers = (prometheus.rules(), prometheus.targets())

    assert answers == (rules, targets)


def test_label_names_sends_the_selector_and_the_start_time(web: WebFake) -> None:
    """The label names of one selector come from one read of the labels endpoint (#9228)."""
    _serve(
        web,
        "/api/v1/labels",
        httpx2.Response(200, json={"status": "success", "data": ["__name__", "job", "service"]}),
    )

    with _client() as prometheus:
        names = prometheus.label_names("devops_cli_upstream_service_status", start="1700000000")

    assert names == ["__name__", "job", "service"]
    assert [dict(request.url.params) for request in web.sent] == [
        {"match[]": "devops_cli_upstream_service_status", "start": "1700000000"}
    ]


def test_a_json_answer_that_is_not_an_object_is_an_empty_document(web: WebFake) -> None:
    """A list at the top level is not a Prometheus answer, so it reads as an empty document."""
    _serve(web, "/api/v1/targets", httpx2.Response(200, json=[1, 2]))

    with _client() as prometheus:
        assert prometheus.targets() == {}


def test_a_client_outside_its_with_block_cannot_send() -> None:
    """The client opens its connection pool in `with`; a call outside it fails at once."""
    with pytest.raises(RuntimeError, match="outside its `with` block"):
        _client().query("up")


def test_a_valid_expression_has_no_problem() -> None:
    """A well-formed PromQL expression may be sent."""
    assert expression_problem('sum by (job) (rate(http_requests_total{code=~"5.."}[5m]))') is None


def test_an_expression_over_the_limit_is_named_with_the_limit() -> None:
    """The problem of a long expression states the limit."""
    problem = expression_problem("a" * (MAX_PROMQL_LENGTH + 1))

    assert problem is not None
    assert str(MAX_PROMQL_LENGTH) in problem


def test_an_expression_of_exactly_the_limit_is_sent() -> None:
    """The limit is the longest expression that may be sent, not the first that is refused."""
    assert expression_problem("a" * MAX_PROMQL_LENGTH) is None


def test_a_malformed_expression_is_refused_with_the_error_found() -> None:
    """An unclosed range bracket is found before any request."""
    problem = expression_problem("rate(x[5m")

    assert problem is not None
    assert "Invalid PromQL" in problem


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("10s", 10.0),
        ("5m", 300.0),
        ("2h", 7200.0),
        ("1d", 86400.0),
        ("365d", 31_536_000.0),
        ("1h30m", 5400.0),
        ("500ms", 0.5),
        ("1w", 604_800.0),
        ("90", 90.0),
    ],
)
def test_a_relative_duration_is_read_as_seconds(text: str, seconds: float) -> None:
    """The Prometheus duration grammar is read; a plain number is seconds."""
    assert parse_duration(text) == seconds


@pytest.mark.parametrize("text", ["1M", "2H", "1.5h", "1m1h", "1h1h", "", "soon"])
def test_an_invalid_duration_raises_and_names_the_input(text: str) -> None:
    """A duration text that the grammar refuses raises and names the text."""
    from devops_cli.exceptions.validation import ValidationError

    with pytest.raises(ValidationError, match=f"'{text}'"):
        parse_duration(text)


def test_a_duration_over_a_year_is_refused() -> None:
    """The limit is 365 days."""
    with pytest.raises(DurationTooLongError, match="365 days"):
        parse_duration("400d")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("30m", "1796340600"),
        ("20261204", "20261204"),
        ("1764806400", "1764806400"),
        ("1764806400.5", "1764806400.5"),
        ("2026-12-04T00:00:00Z", "1796342400"),
    ],
)
def test_parse_time_option_accepts_relative_unix_and_rfc3339(raw: str, expected: str) -> None:
    """`parse_time_option` converts relative/RFC 3339 inputs and keeps plain Unix numbers (#8457)."""
    assert parse_time_option(raw, now=1796342400.0) == expected
