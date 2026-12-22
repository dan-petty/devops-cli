"""Tests for linking alert issues that share one cause key (#10582)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from devops_cli.roadmap.alert_links import (
    ALERT_CAUSE_COMMENT_MARKER,
    AlertCauseKey,
    cause_key,
    find_alert_cause_match,
    link_alert_issue,
)
from devops_cli.roadmap.intake.intake import (
    IntakeDecision,
    Outcome,
    Subject,
    _write_placement_updates,
)
from devops_cli.roadmap.stores.store import Item


@dataclass
class _FakeIssue:
    number: int
    body: str
    created_at: datetime
    state: str = "open"


class _FakeStore:
    def __init__(self, issues: list[_FakeIssue] = ()) -> None:  # type: ignore[assignment]
        self.issues = list(issues)
        self.comments: list[tuple[int, str]] = []
        self.sub_issues: list[tuple[int, int]] = []

    def list_issues(self, *, state: str = "open") -> list[_FakeIssue]:
        return [i for i in self.issues if i.state == state]

    def label_issue(self, number: int, label: str) -> None:
        del number, label

    def set_fields(self, item: Item, fields: dict[str, Any]) -> None:
        del item, fields

    def job_comment(self, target: Any, comment: Any) -> None:
        self.comments.append((target.number, comment.body))

    def add_sub_issue(self, parent: int, child: int) -> None:
        self.sub_issues.append((parent, child))


def test_cause_key_from_job_name_label() -> None:
    body = "Alert firing\nLabels: namespace=prod, job_name=backup-job\n"
    assert cause_key(body) == AlertCauseKey(namespace="prod", kind="job", name="backup-job")


def test_cause_key_from_dict_style_labels_line() -> None:
    body = "Alert firing\nLabels: {'namespace': 'devops', 'job_name': 'rag-ingest'}\n"
    assert cause_key(body) == AlertCauseKey(namespace="devops", kind="job", name="rag-ingest")


def test_cause_key_from_pod_label_and_owner_job() -> None:
    body = "Alert firing\nLabels: namespace=prod, pod=backup-pod-1\n"

    def _pod_reader(namespace: str, pod: str) -> dict[str, Any]:
        assert (namespace, pod) == ("prod", "backup-pod-1")
        return {"metadata": {"ownerReferences": [{"kind": "Job", "name": "backup-job"}]}}

    assert cause_key(body, pod_reader=_pod_reader) == AlertCauseKey(
        namespace="prod", kind="job", name="backup-job"
    )


def test_cause_key_from_pod_label_without_owner_job() -> None:
    body = "Alert firing\nLabels: namespace=prod, pod=standalone-pod\n"

    def _pod_reader(_namespace: str, _pod: str) -> dict[str, Any]:
        return {"metadata": {"ownerReferences": []}}

    assert cause_key(body, pod_reader=_pod_reader) == AlertCauseKey(
        namespace="prod", kind="pod", name="standalone-pod"
    )


def test_cause_key_returns_none_for_non_alert_or_missing_labels() -> None:
    assert cause_key("Regular bug report without labels line") is None
    assert cause_key("Labels: namespace=prod, severity=warning") is None


def test_find_alert_cause_match_window_owners_and_oldest() -> None:
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    new_body = "Labels: namespace=prod, job_name=backup-job"
    older_1h = _FakeIssue(101, new_body, now - timedelta(hours=1))
    older_2h = _FakeIssue(102, new_body, now - timedelta(hours=2))
    other_job = _FakeIssue(
        103, "Labels: namespace=prod, job_name=other-job", now - timedelta(hours=1)
    )
    too_old = _FakeIssue(104, new_body, now - timedelta(hours=25))

    assert find_alert_cause_match(new_body, now, [older_1h], target_number=200) is older_1h
    assert find_alert_cause_match(new_body, now, [other_job], target_number=200) is None
    assert find_alert_cause_match(new_body, now, [too_old], target_number=200) is None
    assert (
        find_alert_cause_match(
            new_body, now, [older_1h, older_2h, other_job, too_old], target_number=200
        )
        is older_2h
    )


def test_link_alert_issue_posts_comment_and_sets_parent() -> None:
    store = _FakeStore()
    link_alert_issue(store, new_number=200, match_number=102)  # type: ignore[arg-type]

    assert len(store.comments) == 1
    assert store.comments[0][0] == 200
    assert ALERT_CAUSE_COMMENT_MARKER in store.comments[0][1]
    assert "#102" in store.comments[0][1]
    assert store.sub_issues == [(102, 200)]


def test_intake_skips_alert_cause_matching_when_existing_duplicate_found(monkeypatch: Any) -> None:
    called = False

    def _boom(*_args: Any, **_kwargs: Any) -> None:
        nonlocal called
        called = True

    monkeypatch.setattr("devops_cli.roadmap.alert_links.link_matching_alert_cause", _boom)
    store = _FakeStore()
    subject = Subject(
        number=200,
        title="Alert",
        body="Labels: namespace=prod, job_name=backup-job",
        labels=(),
    )
    decision = IntakeDecision(subject=subject, outcome=Outcome.PLACE, possible_duplicate=101)
    item = Item(
        number=200,
        title="Alert",
        body=subject.body,
        state="open",
        url="https://example.com/issues/200",
    )

    _write_placement_updates(store, decision, 200, item)  # type: ignore[arg-type]

    assert called is False


def test_alert_links_edge_cases_and_link_matching_alert_cause() -> None:
    """Cover invalid labels, k8s object pods, candidate filtering, and link helper (#10582)."""
    from types import SimpleNamespace

    from devops_cli.roadmap.alert_links import (
        link_matching_alert_cause,
        parse_alert_labels,
    )

    assert parse_alert_labels("Labels: {not valid") is None
    assert parse_alert_labels("Labels: [1, 2, 3]") is None
    assert cause_key(
        "Labels: namespace=prod, pod=p1",
        pod_reader=lambda _ns, _pod: None,
    ) == AlertCauseKey(namespace="prod", kind="pod", name="p1")
    obj_pod = SimpleNamespace(
        metadata=SimpleNamespace(owner_references=[SimpleNamespace(kind="Job", name="obj-job")])
    )
    assert cause_key("Labels: namespace=prod, pod=p1", pod_reader=lambda _ns, _pod: obj_pod) == (
        AlertCauseKey(namespace="prod", kind="job", name="obj-job")
    )

    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    body = "Labels: namespace=prod, job_name=backup-job"
    assert find_alert_cause_match("no labels", now, []) is None
    self_issue = _FakeIssue(200, body, now - timedelta(hours=1))
    closed_issue = _FakeIssue(105, body, now - timedelta(hours=1), state="closed")
    bad_date = SimpleNamespace(number=106, body=body, created_at=None, state="open")
    assert (
        find_alert_cause_match(body, now, [self_issue, closed_issue, bad_date], target_number=200)
        is None
    )

    match = _FakeIssue(101, body, now - timedelta(hours=1))
    store = _FakeStore(issues=[match])
    assert link_matching_alert_cause(store, number=200, body=body, created_at=None) is None  # type: ignore[arg-type]
    assert link_matching_alert_cause(store, number=200, body=body, created_at=now) == 101  # type: ignore[arg-type]
    assert store.sub_issues == [(101, 200)]
