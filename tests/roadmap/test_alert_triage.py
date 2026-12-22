"""Tests for refreshing stale alert triage comments when live ALERTS labels change (#10583)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from devops_cli.roadmap.alert_triage import (
    ALERT_LABELS_COMMENT_MARKER,
    query_firing_alert_series,
    refresh_alert_triage,
)
from devops_cli.roadmap.item_comments import SUPERSEDED_COMMENT_MARKER, held_comments
from devops_cli.roadmap.stores.store import IssueComment


@dataclass
class _Comment:
    id: int
    body: str


class _FakeProm:
    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.queries: list[str] = []

    def query(self, expr: str) -> Any:
        self.queries.append(expr)
        if self.error is not None:
            raise self.error
        return self.response


class _FakeStore:
    def __init__(self, comments: list[_Comment] = ()) -> None:  # type: ignore[assignment]
        self._comments = list(comments)
        self.edited: list[tuple[int, str]] = []
        self.posted: list[str] = []

    def comments_on(self, _issue_number: int) -> list[_Comment]:
        return list(self._comments)

    def edit_comment(self, comment_id: int, body: str) -> None:
        self.edited.append((comment_id, body))
        for comment in self._comments:
            if comment.id == comment_id:
                comment.body = body

    def job_comment(self, _target: Any, comment: Any) -> None:
        self.posted.append(comment.body)
        self._comments.append(_Comment(id=100 + len(self._comments), body=comment.body))


def test_query_firing_alert_series_filters_allowlist_and_sorts() -> None:
    prom = _FakeProm(
        response={
            "data": {
                "result": [
                    {
                        "metric": {
                            "__name__": "ALERTS",
                            "alertstate": "firing",
                            "alertname": "PodCrashLoop",
                            "namespace": "monitoring",
                            "service": "kube-state-metrics",
                            "secret_token": "drop-me",
                        }
                    },
                    {
                        "metric": {
                            "__name__": "ALERTS",
                            "alertstate": "firing",
                            "alertname": "PodCrashLoop",
                            "namespace": "logging",
                            "service": "alloy",
                        }
                    },
                ]
            }
        }
    )

    series = query_firing_alert_series(prom, "PodCrashLoop")

    assert prom.queries == ['ALERTS{alertname="PodCrashLoop",alertstate="firing"}']
    assert series == [
        {"alertname": "PodCrashLoop", "namespace": "logging", "service": "alloy"},
        {"alertname": "PodCrashLoop", "namespace": "monitoring", "service": "kube-state-metrics"},
    ]


def test_refresh_alert_triage_posts_once_and_marks_old_comments_superseded() -> None:
    body = "Labels: {'alertname': 'PodCrashLoop', 'namespace': 'logging', 'service': 'alloy'}\n"
    store = _FakeStore(comments=[_Comment(id=1, body="Old triage about alloy")])
    prom = _FakeProm(
        response=[
            {
                "metric": {
                    "__name__": "ALERTS",
                    "alertstate": "firing",
                    "alertname": "PodCrashLoop",
                    "namespace": "monitoring",
                    "service": "kube-state-metrics",
                }
            }
        ]
    )

    first = refresh_alert_triage(store, issue_number=10050, body=body, prom_client=prom)
    second = refresh_alert_triage(store, issue_number=10050, body=body, prom_client=prom)

    assert first.changed is True
    assert second.changed is False
    assert len(store.posted) == 1
    assert ALERT_LABELS_COMMENT_MARKER in store.posted[0]
    assert "kube-state-metrics" in store.posted[0]
    assert store.edited == [(1, f"{SUPERSEDED_COMMENT_MARKER}\nOld triage about alloy")]


def test_refresh_alert_triage_no_change_when_labels_match() -> None:
    body = "Labels: {'alertname': 'PodCrashLoop', 'namespace': 'logging', 'service': 'alloy'}\n"
    store = _FakeStore(comments=[_Comment(id=1, body="Current triage")])
    prom = _FakeProm(
        response=[
            {
                "metric": {
                    "__name__": "ALERTS",
                    "alertstate": "firing",
                    "alertname": "PodCrashLoop",
                    "namespace": "logging",
                    "service": "alloy",
                }
            }
        ]
    )

    result = refresh_alert_triage(store, issue_number=10050, body=body, prom_client=prom)

    assert result.changed is False
    assert store.posted == []
    assert store.edited == []


def test_refresh_alert_triage_fails_closed_on_prometheus_error() -> None:
    body = "Labels: {'alertname': 'PodCrashLoop', 'namespace': 'logging', 'pod': 'alloy-1'}\n"
    store = _FakeStore(comments=[_Comment(id=1, body="Old triage")])
    prom = _FakeProm(error=RuntimeError("prometheus down"))

    result = refresh_alert_triage(store, issue_number=10050, body=body, prom_client=prom)

    assert (result.changed, result.error_class) == (False, "ci_infra")
    assert store.posted == []
    assert store.edited == []


def test_held_comments_skips_superseded_marker() -> None:
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    comments = [
        IssueComment(
            body=f"{SUPERSEDED_COMMENT_MARKER}\nOld triage about alloy",
            author_login="dan-petty",
            author_association="OWNER",
            created_at=now,
            url="https://example.com/c1",
        ),
        IssueComment(
            body=f"{ALERT_LABELS_COMMENT_MARKER}\nCurrent series: kube-state-metrics-1",
            author_login="dan-petty",
            author_association="OWNER",
            created_at=now,
            url="https://example.com/c2",
        ),
    ]

    kept = held_comments(comments)

    assert len(kept) == 1
    assert "kube-state-metrics-1" in kept[0].text


def test_alert_triage_edge_cases() -> None:
    """Cover invalid labels, response variants, missing JSON, and skipped comments (#10583)."""
    from types import SimpleNamespace

    from devops_cli.roadmap.alert_triage import (
        _extract_series_from_response,
        _latest_recorded_series,
        parse_body_alert_labels,
    )

    assert parse_body_alert_labels("No labels line") is None
    assert parse_body_alert_labels("Labels: {bad") is None
    assert parse_body_alert_labels("Labels: [1, 2]") is None
    assert _extract_series_from_response({"result": [{"metric": {"alertname": "A"}}]}) == [
        {"alertname": "A"}
    ]
    assert _extract_series_from_response({"other": 1}) == []
    assert _extract_series_from_response("bad") == []
    assert _latest_recorded_series([_Comment(id=1, body=ALERT_LABELS_COMMENT_MARKER)]) is None
    assert (
        _latest_recorded_series(
            [_Comment(id=2, body=f"{ALERT_LABELS_COMMENT_MARKER}\n```json\n[bad\n```")]
        )
        is None
    )

    store = _FakeStore(
        comments=[
            _Comment(id=1, body=f"{SUPERSEDED_COMMENT_MARKER}\nalready old"),
            SimpleNamespace(id=None, body="no id comment"),  # type: ignore[list-item]
        ]
    )
    assert (
        refresh_alert_triage(
            store, issue_number=1, body="Labels: {'namespace': 'prod'}", prom_client=_FakeProm([])
        ).changed
        is False
    )
    res = refresh_alert_triage(
        store,
        issue_number=1,
        body="Labels: {'alertname': 'A', 'namespace': 'old'}",
        prom_client=_FakeProm([{"metric": {"alertname": "A", "namespace": "new"}}]),
    )
    assert res.changed is True
    assert store.edited == []
