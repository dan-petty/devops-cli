"""Tests for the publish step of the task job: the writes that a reply makes (#10747)."""

from __future__ import annotations

from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS,
    CONST_GITHUB_COMMENT_MAX_CHARS,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_TASK_COMMENT_MARKER,
    CONST_ROADMAP_TASK_UPDATE_END_MARKER,
    CONST_ROADMAP_TASK_UPDATE_START_MARKER,
)
from devops_cli.exceptions import ValidationError
from devops_cli.roadmap.stores.store import ItemField
from devops_cli.roadmap.task_agent import TaskAction, TaskReply, TaskVerdict
from devops_cli.roadmap.task_publish import publish_task
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/repo"
SECRET = "sk-not-a-real-key-0123456789abcdef"


def _store() -> tuple[InMemoryRoadmapStore, int]:
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue(
        "task(research): which library parses TOML?",
        labels=["type/task", "status/ready"],
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    return store, number


def _reply(**changes: Any) -> TaskReply:
    base: dict[str, Any] = {
        "finding": "The standard library has `tomllib`.",
        "verdict": TaskVerdict.ANSWERED,
        "sources": ["src/app.py:1"],
        "actions": [],
    }
    return TaskReply(**(base | changes))


def _marked(store: InMemoryRoadmapStore, number: int) -> list[str]:
    return [
        c.body for c in store.comments_on(number) if CONST_ROADMAP_TASK_COMMENT_MARKER in c.body
    ]


def test_answered_writes_one_comment_and_closes() -> None:
    store, number = _store()
    result = publish_task(store, REPO, number, _reply(), max_actions=5)
    assert len(_marked(store, number)) == 1
    assert "tomllib" in _marked(store, number)[0]
    assert store.issue(number).state.value == "closed"
    assert result.closed
    assert not result.returned


def test_partly_returns_to_new_and_stays_open() -> None:
    store, number = _store()
    result = publish_task(store, REPO, number, _reply(verdict=TaskVerdict.PARTLY), max_actions=5)
    assert len(_marked(store, number)) == 1
    item = store.item(number)
    assert item is not None
    assert item.status == CONST_ROADMAP_STATUS_NEW
    assert store.issue(number).state.value == "open"
    assert result.returned
    assert not result.closed


def test_secret_is_masked_in_every_write() -> None:
    store, number = _store()
    reply = _reply(
        finding=f"The key is token: {SECRET}",
        actions=[
            TaskAction(kind="comment", body=f"token: {SECRET}"),
            TaskAction(kind="file_issue", title="Follow up", body=f"token: {SECRET}"),
        ],
    )
    publish_task(store, REPO, number, reply, max_actions=5)
    texts = [c.body for c in store.comments_on(number)]
    texts += [i.body for i in store.issues()]
    assert texts
    assert all(SECRET not in text for text in texts)


def test_rerun_after_partial_write_adds_no_second_comment() -> None:
    store, number = _store()
    reply = _reply(
        actions=[
            TaskAction(kind="comment", body="Note one."),
            TaskAction(kind="file_issue", title="Follow up", body="Do the work."),
        ]
    )
    publish_task(store, REPO, number, reply, max_actions=5)
    filed = len(store.issues())
    written = len(store.comments_on(number))
    # The partial write: the item is open again, as if the close never ran.
    store.reopen_issue(number)
    publish_task(store, REPO, number, reply, max_actions=5)
    assert len(store.comments_on(number)) == written
    assert len(store.issues()) == filed


def test_large_report_goes_to_an_artifact_and_the_comment_holds_the_link() -> None:
    store, number = _store()
    long = "x " * CONST_GITHUB_COMMENT_MAX_CHARS
    seen: dict[str, Any] = {}

    def artifact(text: str, **kwargs: Any) -> str:
        seen.update(kwargs, text=text)
        return "artifacts/example/repo/task/issue-1/task-report.md"

    publish_task(store, REPO, number, _reply(finding=long), max_actions=5, artifact=artifact)
    body = _marked(store, number)[0]
    assert "artifacts/example/repo/task/issue-1/task-report.md" in body
    assert len(body) <= CONST_GITHUB_COMMENT_MAX_CHARS
    assert seen["job"] == "task"
    assert long.strip() in seen["text"]


def test_large_report_with_artifacts_off_is_cut_and_says_so() -> None:
    store, number = _store()
    long = "x " * CONST_GITHUB_COMMENT_MAX_CHARS

    def off(text: str, **kwargs: Any) -> str:
        raise ValidationError("Artifact publishing is off.", field="artifacts.enabled")

    publish_task(store, REPO, number, _reply(finding=long), max_actions=5, artifact=off)
    body = _marked(store, number)[0]
    assert len(body) <= CONST_GITHUB_COMMENT_MAX_CHARS
    assert "cut" in body


def test_actions_over_the_cap_are_skipped() -> None:
    store, number = _store()
    actions = [TaskAction(kind="file_issue", title=f"Job {n}", body="Do it.") for n in range(4)]
    result = publish_task(store, REPO, number, _reply(actions=actions), max_actions=2)
    assert len(store.issues()) == 1 + 2
    assert result.skipped == 2


def _between_markers(body: str) -> str:
    start = body.index(CONST_ROADMAP_TASK_UPDATE_START_MARKER)
    end = body.index(CONST_ROADMAP_TASK_UPDATE_END_MARKER)
    return body[start + len(CONST_ROADMAP_TASK_UPDATE_START_MARKER) : end].strip()


def test_update_issue_keeps_the_old_body_before_the_marked_section() -> None:
    store, number = _store()
    other = store.seed_issue("Other", body="Old.")
    action = TaskAction(kind="update_issue", number=other, body="New.")
    publish_task(store, REPO, number, _reply(actions=[action]), max_actions=5)
    body = store.read_issue_body(other)
    assert "Old." in body
    assert body.index("Old.") < body.index(CONST_ROADMAP_TASK_UPDATE_START_MARKER)
    assert _between_markers(body) == "New."


def test_rerun_of_update_issue_adds_no_second_section() -> None:
    store, number = _store()
    other = store.seed_issue("Other", body="Old.")
    action = TaskAction(kind="update_issue", number=other, body="New.")
    publish_task(store, REPO, number, _reply(actions=[action]), max_actions=5)
    first = store.read_issue_body(other)
    publish_task(store, REPO, number, _reply(actions=[action]), max_actions=5)
    second = store.read_issue_body(other)
    assert second == first
    assert second.count(CONST_ROADMAP_TASK_UPDATE_START_MARKER) == 1
    assert second.count(CONST_ROADMAP_TASK_UPDATE_END_MARKER) == 1


def test_changed_update_issue_text_replaces_only_the_marked_section() -> None:
    store, number = _store()
    other = store.seed_issue("Other", body="Old.\n\nTail.")
    publish_task(
        store,
        REPO,
        number,
        _reply(actions=[TaskAction(kind="update_issue", number=other, body="New.")]),
        max_actions=5,
    )
    publish_task(
        store,
        REPO,
        number,
        _reply(actions=[TaskAction(kind="update_issue", number=other, body="Newer.")]),
        max_actions=5,
    )
    body = store.read_issue_body(other)
    assert body.startswith("Old.\n\nTail.\n\n")
    assert _between_markers(body) == "Newer."
    assert "New." not in body.split(CONST_ROADMAP_TASK_UPDATE_START_MARKER)[0]


def test_update_issue_of_an_issue_with_no_body_holds_only_the_marked_section() -> None:
    store, number = _store()
    other = store.seed_issue("Other")
    action = TaskAction(kind="update_issue", number=other, body="New.")
    publish_task(store, REPO, number, _reply(actions=[action]), max_actions=5)
    assert store.read_issue_body(other) == (
        f"{CONST_ROADMAP_TASK_UPDATE_START_MARKER}\nNew.\n{CONST_ROADMAP_TASK_UPDATE_END_MARKER}"
    )


def test_update_of_a_missing_issue_is_skipped() -> None:
    store, number = _store()
    action = TaskAction(kind="update_issue", number=9999, body="New.")
    result = publish_task(store, REPO, number, _reply(actions=[action]), max_actions=5)
    assert result.skipped == 1


def test_task_token_holds_the_three_permissions_only() -> None:
    assert CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS == {
        "contents": "read",
        "issues": "write",
        "pull_requests": "write",
    }


def test_run_task_publishes_a_reply_and_a_stop_writes_nothing() -> None:
    from devops_cli.roadmap.steps.task import run_task
    from devops_cli.roadmap.task_agent import RESULT_STOPPED, TaskRun

    store, number = _store()
    calls: list[int] = []

    def publish(item: Any, reply: TaskReply) -> Any:
        calls.append(item.number)
        return publish_task(store, REPO, item.number, reply, max_actions=5)

    stopped = run_task(
        store,
        REPO,
        mode="on",
        item=number,
        agent=lambda _i: TaskRun(RESULT_STOPPED),
        publish=publish,
    )
    assert calls == []
    assert stopped.published is None
    result = run_task(
        store,
        REPO,
        mode="on",
        item=number,
        agent=lambda _i: TaskRun("answered", _reply()),
        publish=publish,
    )
    assert calls == [number]
    assert result.published is not None
    assert result.published["closed"] is True


def test_update_issue_reads_fresh_issue_instead_of_stale_brain_copy(
    shared_valkey: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When the brain holds a fresh cached copy of an issue whose body was edited on GitHub,
    `update_issue` reads with `fresh=True` and keeps the GitHub edit in the new body (#11201)."""
    from datetime import UTC, datetime

    from devops_cli.github.repo_ref import RepoRef
    from devops_cli.roadmap.stores.brain_issues import CachedIssue, remember_issue
    from devops_cli.roadmap.stores.store import IssueRecord

    del shared_valkey
    now = datetime.now(UTC)
    store, number = _store()
    other = store.seed_issue("Other", body="Recent edit on GitHub.")
    stale_record = IssueRecord(
        number=other,
        title="Other",
        url=f"https://github.com/{REPO}/issues/{other}",
        body="Stale cached body.",
        labels=(),
        updated_at=now,
    )
    remember_issue(RepoRef(REPO), CachedIssue(record=stale_record, etag='W/"1"', checked_at=now))

    orig_issue = store.issue
    seen_fresh: list[bool] = []

    def cached_or_live(issue_num: int, *, fresh: bool = False) -> IssueRecord | None:
        if issue_num == other:
            seen_fresh.append(fresh)
            if not fresh:
                return stale_record
        return orig_issue(issue_num, fresh=fresh)

    monkeypatch.setattr(store, "issue", cached_or_live)
    action = TaskAction(kind="update_issue", number=other, body="Task update.")
    publish_task(store, REPO, number, _reply(actions=[action]), max_actions=5)

    body = store.read_issue_body(other)
    assert seen_fresh == [True]
    assert "Recent edit on GitHub." in body
    assert "Stale cached body." not in body
    assert "Task update." in body
