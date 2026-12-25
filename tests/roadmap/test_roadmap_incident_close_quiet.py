"""Tests for the close of quiet alert issues by the incident job (#10577, #11327)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from devops_cli.roadmap import incident
from devops_cli.roadmap.incident import close_quiet_alert_issues
from devops_cli.security.sanitizer import mask_private_hosts

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
REPO = "example-org/app"
URL = "https://example.com"
WATCHDOG: dict[str, str] = {"alertname": "Watchdog"}
WATCHDOG_QUERY = 'max_over_time(ALERTS{alertname="Watchdog"}[24h])'
_MATCHER = re.compile(r'([a-z_]+)="([^"]*)"')


def _body(class_key: str, labels: dict[str, str]) -> str:
    """The body that the incident job writes for the alert issue of `class_key`."""
    return (
        "### Incident Trigger (warning_alert)\n\n"
        f"Labels: {labels}\n"
        f"<!-- devops-incident-class: {class_key} -->\n"
    )


BODY = _body("warning:KubePodNotReady", {"alertname": "KubePodNotReady"})
_OBJECT_STORE = _body(
    "warning:ContainerMemoryNearLimit:ns=object-store",
    {"alertname": "ContainerMemoryNearLimit"},
)


def _query(*matchers: str) -> str:
    """The quiet query of a read of `ALERTS` with `matchers`, over 24 hours."""
    return f"max_over_time(ALERTS{{{','.join(matchers)}}}[24h])"


@dataclass
class _Hit:
    number: int
    body: str
    state: str = "open"


@dataclass
class _Item:
    number: int
    is_pull_request: bool = True


@dataclass
class _Status:
    body: str


@dataclass
class _Client:
    hits: list[_Hit] = field(default_factory=list)
    reopened: datetime | None = None
    markers: list[Any] = field(default_factory=list)
    pulls: dict[int, str] = field(default_factory=dict)
    comments: list[tuple[int, str]] = field(default_factory=list)
    closed: list[int] = field(default_factory=list)

    def search_issue_bodies(self, repo: str, phrase: str) -> list[_Hit]:
        return self.hits

    def last_reopened_at(self, repo: str, number: int) -> datetime | None:
        return self.reopened

    def search_open_items(self, repo: str, terms: str, *, limit: int) -> list[_Item]:
        return [_Item(number) for number in self.pulls]

    def get_pull_status(self, repo: str, number: int) -> _Status:
        return _Status(self.pulls[number])

    def list_issue_comments(self, repo: str, number: int) -> list[Any]:
        return self.markers

    def create_issue_comment(self, repo: str, number: int, body: str) -> None:
        self.comments.append((number, body))

    def close_issue(self, repo: str, number: int, *, reason: str = "completed") -> None:
        self.closed.append(number)


def _series(monkeypatch: pytest.MonkeyPatch, *series: dict[str, str]) -> list[str]:
    """Fake the read of Prometheus. `series` are the label sets that `ALERTS` had in 24 hours, so
    a query gets a series when one label set holds the value of each of its matchers."""
    queries: list[str] = []

    def has_series(url: str, query: str) -> bool:
        queries.append(query)
        matchers = _MATCHER.findall(query)
        return any(all(labels.get(key) == value for key, value in matchers) for labels in series)

    monkeypatch.setattr(incident, "_has_series", has_series)
    return queries


def _run(client: Any) -> list[int]:
    return close_quiet_alert_issues(client, REPO, prometheus_url=URL, now=NOW)


@pytest.mark.parametrize(
    ("class_key", "labels", "expected"),
    [
        pytest.param(
            "warning:KubePodNotReady",
            {"alertname": "KubePodNotReady"},
            _query('alertname="KubePodNotReady"', 'alertstate="firing"'),
            id="alert name only",
        ),
        pytest.param(
            "warning:TargetDown:ns=web",
            {"alertname": "TargetDown"},
            _query('alertname="TargetDown"', 'alertstate="firing"', 'namespace="web"'),
            id="namespace",
        ),
        pytest.param(
            "warning:TargetDown:node=node-1",
            {"alertname": "TargetDown"},
            _query('alertname="TargetDown"', 'alertstate="firing"', 'node="node-1"'),
            id="node",
        ),
        pytest.param(
            "warning:TargetDown:ns=web:node=node-1",
            {"alertname": "TargetDown"},
            _query(
                'alertname="TargetDown"',
                'alertstate="firing"',
                'namespace="web"',
                'node="node-1"',
            ),
            id="namespace and node",
        ),
        pytest.param(
            "warning:TargetDown:node=metrics.example.com:8080",
            {"alertname": "TargetDown"},
            _query(
                'alertname="TargetDown"', 'alertstate="firing"', 'node="metrics.example.com:8080"'
            ),
            id="node with a port",
        ),
        pytest.param(
            "warning:TargetDown:ns=monitoring:node=https://grafana.example.com/",
            {"alertname": "TargetDown"},
            _query(
                'alertname="TargetDown"',
                'alertstate="firing"',
                'namespace="monitoring"',
                'node="https://grafana.example.com/"',
            ),
            id="node with a URL",
        ),
        pytest.param(
            f"warning:TargetDown:ns=web:node={mask_private_hosts('localhost:8443')}",
            {"alertname": "TargetDown"},
            _query('alertname="TargetDown"', 'alertstate="firing"', 'namespace="web"'),
            id="masked node",
        ),
        pytest.param(
            f"warning:TargetDown:ns={mask_private_hosts('localhost')}:node=node-1",
            {"alertname": "TargetDown"},
            _query('alertname="TargetDown"', 'alertstate="firing"', 'node="node-1"'),
            id="masked namespace",
        ),
        pytest.param(
            "alert:NodeNotReady:node-1",
            {"alertname": "NodeNotReady"},
            _query('alertname="NodeNotReady"', 'alertstate="firing"'),
            id="critical alert class",
        ),
        pytest.param(
            "ci-job-time:CI Quality Gate:gate:main",
            {"alertname": "CIJobTimeOverBudget"},
            _query('alertname="CIJobTimeOverBudget"', 'alertstate="firing"'),
            id="class key with a space",
        ),
    ],
)
def test_the_quiet_query_reads_the_class_of_the_issue(
    monkeypatch: pytest.MonkeyPatch,
    class_key: str,
    labels: dict[str, str],
    expected: str,
) -> None:
    client = _Client(hits=[_Hit(10, _body(class_key, labels))])
    queries = _series(monkeypatch, WATCHDOG)

    assert _run(client) == [10]
    assert queries == [WATCHDOG_QUERY, expected]
    assert expected in client.comments[0][1]


def test_an_issue_with_only_pending_series_closes(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _Client(hits=[_Hit(10, BODY)])
    _series(monkeypatch, WATCHDOG, {"alertname": "KubePodNotReady", "alertstate": "pending"})

    assert _run(client) == [10]
    assert client.closed == [10]


@pytest.mark.parametrize(
    ("namespace", "closes"),
    [("other", True), ("object-store", False)],
    ids=["another namespace", "the namespace of the issue"],
)
def test_the_quiet_query_reads_the_namespace_of_the_class(
    monkeypatch: pytest.MonkeyPatch, namespace: str, closes: bool
) -> None:
    client = _Client(hits=[_Hit(10, _OBJECT_STORE)])
    _series(
        monkeypatch,
        WATCHDOG,
        {
            "alertname": "ContainerMemoryNearLimit",
            "alertstate": "firing",
            "namespace": namespace,
        },
    )

    assert _run(client) == ([10] if closes else [])


def test_an_issue_with_a_masked_node_stays_open_while_its_alert_fires(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = _body(
        f"warning:TargetDown:ns=web:node={mask_private_hosts('localhost:8443')}",
        {"alertname": "TargetDown"},
    )
    client = _Client(hits=[_Hit(10, body)])
    _series(
        monkeypatch,
        WATCHDOG,
        {"alertname": "TargetDown", "alertstate": "firing", "namespace": "web"},
    )

    assert _run(client) == []


@pytest.mark.parametrize(
    ("class_key", "labels"),
    [
        pytest.param("warning:KubePodNotReady", {"alertname": 'Kube"Pod'}, id="quote in name"),
        pytest.param("warning:KubePodNotReady", {"alertname": "Kube\\Pod"}, id="backslash in name"),
        pytest.param("warning:KubePodNotReady", {"alertname": "Kube Pod"}, id="space in name"),
        pytest.param("warning:KubePodNotReady", {"alertname": "KubePöd"}, id="letter of name"),
        pytest.param(
            'warning:TargetDown:ns=dev"ops', {"alertname": "TargetDown"}, id="quote in namespace"
        ),
        pytest.param(
            "warning:TargetDown:ns=dev\\ops",
            {"alertname": "TargetDown"},
            id="backslash in namespace",
        ),
        pytest.param(
            "warning:TargetDown:ns=dev ops", {"alertname": "TargetDown"}, id="space in namespace"
        ),
        pytest.param(
            'warning:TargetDown:node=no"de', {"alertname": "TargetDown"}, id="quote in node"
        ),
        pytest.param(
            "warning:TargetDown:node=no\\de", {"alertname": "TargetDown"}, id="backslash in node"
        ),
        pytest.param(
            "warning:TargetDown:node=no de", {"alertname": "TargetDown"}, id="space in node"
        ),
        pytest.param("warning:Alert", {}, id="no alert name"),
    ],
)
def test_an_unsafe_class_value_closes_nothing(
    monkeypatch: pytest.MonkeyPatch, class_key: str, labels: dict[str, str]
) -> None:
    client = _Client(hits=[_Hit(10, _body(class_key, labels))])
    queries = _series(monkeypatch, WATCHDOG)

    assert _run(client) == []
    assert queries == [WATCHDOG_QUERY]
    assert client.closed == []
    assert client.comments == []


@pytest.mark.parametrize(
    "case",
    ["firing", "no watchdog", "no marker", "closed issue", "closing pull", "reopened"],
)
def test_an_issue_stays_open_when_a_condition_fails(
    monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    client = _Client(hits=[_Hit(10, BODY)])
    series = [WATCHDOG] if case != "no watchdog" else []
    if case == "firing":
        series.append({"alertname": "KubePodNotReady", "alertstate": "firing"})
    _series(monkeypatch, *series)
    if case == "no marker":
        client.hits = [_Hit(10, "Alert: `KubePodNotReady` in a plain issue")]
    if case == "closed issue":
        client.hits = [_Hit(10, BODY, state="closed")]
    if case == "closing pull":
        client.pulls = {50: "Fixes #10"}
    if case == "reopened":
        client.reopened = NOW - timedelta(hours=3)

    assert _run(client) == []
    assert client.closed == []
    assert client.comments == []


def test_an_issue_reopened_more_than_24_hours_ago_closes(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _Client(hits=[_Hit(10, BODY)], reopened=NOW - timedelta(hours=30))
    _series(monkeypatch, WATCHDOG)

    assert _run(client) == [10]


def test_a_pull_request_that_only_mentions_the_issue_does_not_keep_it_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _Client(hits=[_Hit(10, BODY)], pulls={50: "Related to #10"})
    _series(monkeypatch, WATCHDOG)

    assert _run(client) == [10]


@dataclass
class _Marker:
    body: str
    author_association: str | None = "OWNER"


@pytest.mark.parametrize(
    ("stamp", "closes"),
    [("2026-12-19T13:00Z", False), ("2026-12-19T11:00Z", True)],
    ids=["future marker", "past marker"],
)
def test_a_close_after_marker_sets_a_not_before_time(
    monkeypatch: pytest.MonkeyPatch, stamp: str, closes: bool
) -> None:
    client = _Client(
        hits=[_Hit(10, BODY)], markers=[_Marker(f"<!-- devops-close-after {stamp} -->")]
    )
    _series(monkeypatch, WATCHDOG)

    assert _run(client) == ([10] if closes else [])


def test_a_future_marker_of_a_user_without_write_access_does_not_delay_the_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _Client(
        hits=[_Hit(10, BODY)],
        markers=[_Marker("<!-- devops-close-after 2026-12-19T13:00Z -->", "NONE")],
    )
    _series(monkeypatch, WATCHDOG)

    assert _run(client) == [10]
