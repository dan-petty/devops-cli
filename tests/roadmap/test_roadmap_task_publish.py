"""Tests for the publish step of the task job: the writes that a reply makes (#10747)."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterator, Sequence
from typing import Any, cast

import pytest

from devops_cli.ai.client.models import AIClientError, AIKeySpendLimitError
from devops_cli.config.constants import (
    CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS,
    CONST_GITHUB_COMMENT_MAX_CHARS,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_TASK_COMMENT_MARKER,
    CONST_ROADMAP_TASK_UPDATE_END_MARKER,
    CONST_ROADMAP_TASK_UPDATE_START_MARKER,
)
from devops_cli.exceptions import ValidationError
from devops_cli.exceptions.git import GitHubRateLimitError, GitHubScopeError
from devops_cli.roadmap import task_publish
from devops_cli.roadmap.failure import is_refused_request, is_transient_fault
from devops_cli.roadmap.steps.task import RESULT_NOT_DUE, TaskResult, run_task
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore, ListingSession
from devops_cli.roadmap.stores.store import CloseReason, Item, ItemField
from devops_cli.roadmap.task_agent import (
    RESULT_STOPPED,
    TaskAction,
    TaskReply,
    TaskRun,
    TaskVerdict,
)
from devops_cli.roadmap.task_due import TaskWait, task_candidate, task_wait
from devops_cli.roadmap.task_publish import publish_task, record_stop
from tests.support.fakes.clock import ClockFake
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


def _item(store: InMemoryRoadmapStore, number: int) -> Item:
    item = store.item(number)
    assert item is not None
    return item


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
    result = publish_task(store, REPO, _item(store, number), _reply(), max_actions=5)
    assert len(_marked(store, number)) == 1
    assert "tomllib" in _marked(store, number)[0]
    assert store.issue(number).state.value == "closed"
    assert result.closed
    assert not result.returned


def test_partly_returns_to_new_and_stays_open() -> None:
    store, number = _store()
    result = publish_task(
        store, REPO, _item(store, number), _reply(verdict=TaskVerdict.PARTLY), max_actions=5
    )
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
            TaskAction(kind="file_issue", title="fix(kb): follow up", body=f"token: {SECRET}"),
        ],
    )
    publish_task(store, REPO, _item(store, number), reply, max_actions=5)
    texts = [c.body for c in store.comments_on(number)]
    texts += [i.body for i in store.issues()]
    assert texts
    assert all(SECRET not in text for text in texts)


def _fault_once(store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """The first call of the write `name` of `store` ends with a rate limit."""
    write = getattr(store, name)
    calls: list[int] = []

    def faulty(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            raise GitHubRateLimitError("The limit is reached.")
        return write(*args, **kwargs)

    monkeypatch.setattr(store, name, faulty)


@pytest.mark.parametrize("write", ["job_comment", "create_issue", "close"])
def test_a_fault_of_one_write_is_tried_again_and_repeats_no_other_write(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake, write: str
) -> None:
    """The reply is in memory, so the publish itself is tried again: a new attempt of the pod would
    write a different reply (#11368)."""
    store, number = _store()
    reply = _reply(
        actions=[
            TaskAction(kind="comment", body="Note one."),
            TaskAction(kind="file_issue", title="fix(kb): follow up", body="Do the work."),
        ]
    )
    _fault_once(store, monkeypatch, write)

    result = publish_task(store, REPO, _item(store, number), reply, max_actions=5)

    assert (result.made, result.skipped, result.closed) == (2, 0, True)
    assert len(store.comments_on(number)) == 2
    assert [issue.title for issue in store.issues() if issue.number != number] == [
        "fix(kb): follow up"
    ]
    assert clock.waits == [10.0]


def test_a_fault_that_a_new_try_cannot_correct_ends_the_publish_at_once(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake
) -> None:
    store, number = _store()

    def refused(*_: Any, **__: Any) -> Any:
        raise GitHubScopeError("The token lacks a permission.")

    monkeypatch.setattr(store, "create_issue", refused)
    action = TaskAction(kind="file_issue", title="fix(kb): follow up", body="Do the work.")

    with pytest.raises(GitHubScopeError, match="lacks a permission"):
        publish_task(store, REPO, _item(store, number), _reply(actions=[action]), max_actions=5)

    assert clock.waits == []


def test_a_new_run_after_a_partial_write_mixes_no_two_replies(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake
) -> None:
    """A run that a fault ended between two writes left its finding on the item. The next run has
    another reply, and closed the item with the finding of the first one (#11368)."""
    store, number = _store()
    create = store.create_issue

    def limited(*_: Any, **__: Any) -> Any:
        raise GitHubRateLimitError("The limit is reached.")

    monkeypatch.setattr(store, "create_issue", limited)
    action = TaskAction(kind="file_issue", title="fix(kb): follow up", body="Do the work.")
    first = _reply(
        finding="First finding, of a half of the files.",
        verdict=TaskVerdict.PARTLY,
        actions=[action],
    )
    with pytest.raises(GitHubRateLimitError, match="limit is reached"):
        publish_task(store, REPO, _item(store, number), first, max_actions=5)
    assert clock.waits == [10.0, 20.0, 40.0]
    monkeypatch.setattr(store, "create_issue", create)
    assert task_candidate(store.open_items()) is not None

    second = _reply(finding="Second finding, of all of the files.")
    result = publish_task(store, REPO, _item(store, number), second, max_actions=5)

    assert result.closed
    assert [("First" in c, "Second" in c) for c in _marked(store, number)] == [
        (True, False),
        (False, True),
    ]


def test_a_run_of_a_reopened_task_writes_its_own_comment_and_issue() -> None:
    """A person who reopens a task asks for one more run, and its reply is a new one (#11368)."""
    store, number = _store()
    for text in ("First finding of the audit.", "Second finding of the audit."):
        action = TaskAction(kind="file_issue", title=f"fix: {text}", body=text)
        reply = _reply(finding=f"{text} It has sources.", actions=[action])
        result = _run(store, number, TaskRun("answered", reply))
        assert result.published is not None
        assert result.published["made"] == 1
        store.reopen_issue(number)

    assert [("First" in c, "Second" in c) for c in _marked(store, number)] == [
        (True, False),
        (False, True),
    ]
    assert len([issue for issue in store.issues() if issue.number != number]) == 2
    assert task_candidate(store.open_items()) is not None


def test_large_report_goes_to_an_artifact_and_the_comment_holds_the_link() -> None:
    store, number = _store()
    long = "x " * CONST_GITHUB_COMMENT_MAX_CHARS
    seen: dict[str, Any] = {}

    def artifact(text: str, **kwargs: Any) -> str:
        seen.update(kwargs, text=text)
        return "artifacts/example/repo/task/issue-1/task-report.md"

    publish_task(
        store, REPO, _item(store, number), _reply(finding=long), max_actions=5, artifact=artifact
    )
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

    publish_task(
        store, REPO, _item(store, number), _reply(finding=long), max_actions=5, artifact=off
    )
    body = _marked(store, number)[0]
    assert len(body) <= CONST_GITHUB_COMMENT_MAX_CHARS
    assert "cut" in body


def test_actions_over_the_cap_are_skipped() -> None:
    store, number = _store()
    actions = [
        TaskAction(kind="file_issue", title=f"fix(kb): job {n}", body=f"Do part {n}.")
        for n in range(4)
    ]
    result = publish_task(store, REPO, _item(store, number), _reply(actions=actions), max_actions=2)
    assert len(store.issues()) == 1 + 2
    assert result.skipped == 2


def test_an_answer_with_an_action_that_was_not_made_stays_open_and_keeps_the_text() -> None:
    """The work of a skipped action is on the item, and the item waits for a person (#11368)."""
    store, number = _store()
    closed = store.seed_issue("Closed", body="Old.")
    store.close(closed, CloseReason.COMPLETED)
    actions = [
        TaskAction(kind="update_issue", number=closed, body="Add the first part."),
        TaskAction(kind="update_issue", number=9999, title="A name", body="Add the second part."),
        TaskAction(kind="file_issue", title="fix(kb): third", body="Do the third part."),
        TaskAction(kind="file_issue", title="fix(kb): fourth", body="Do the fourth part."),
    ]

    result = publish_task(store, REPO, _item(store, number), _reply(actions=actions), max_actions=1)

    (comment,) = _marked(store, number)
    for text in (f"#{closed}", "#9999", "first part", "fix(kb): fourth", "Do the fourth part."):
        assert text in comment
    assert "Do the third part." not in comment
    assert (result.made, result.skipped, result.closed, result.returned) == (1, 3, False, True)
    assert store.read_issue_body(closed) == "Old."
    assert task_wait(_item(store, number)) is TaskWait.LEFT_OPEN


def test_the_updates_of_two_tasks_to_one_issue_stay_side_by_side() -> None:
    """Each task item has an entry of its own in the section, and two updates of one reply are one
    entry (#11368)."""
    store, first = _store()
    second = store.seed_issue(
        "task(audit): the other half",
        labels=["type/task", "status/ready"],
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    target = store.seed_issue("Tracking", body="Old.")

    def update(number: int, *texts: str) -> None:
        actions = [TaskAction(kind="update_issue", number=target, body=text) for text in texts]
        publish_task(store, REPO, _item(store, number), _reply(actions=actions), max_actions=5)

    update(first, "One.", "Two.")
    update(second, "Three.")
    store.reopen_issue(first)
    update(first, "Four.")

    body = store.read_issue_body(target)
    assert body.startswith("Old.")
    assert body.count(CONST_ROADMAP_TASK_UPDATE_START_MARKER) == 1
    assert "Three." in _between_markers(body)
    assert "Four." in _between_markers(body)
    assert "One." not in body
    assert "Two." not in body


def test_an_edit_of_a_person_in_the_web_editor_loses_no_update() -> None:
    """The web editor of GitHub writes CRLF line ends. The entry of another task stays, and so does
    a note that a person wrote at the top of the section (#11368)."""
    store, first = _store()
    second = store.seed_issue(
        "task(audit): the other half",
        labels=["type/task", "status/ready"],
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    target = store.seed_issue("Tracking", body="Old.")

    def update(number: int, text: str) -> None:
        action = TaskAction(kind="update_issue", number=target, body=text)
        publish_task(store, REPO, _item(store, number), _reply(actions=[action]), max_actions=5)

    update(first, "One.")
    start = CONST_ROADMAP_TASK_UPDATE_START_MARKER
    edited = store.read_issue_body(target).replace(start, f"{start}\nA note.")
    store.write_issue_body(target, edited.replace("\n", "\r\n"))
    update(second, "Two.")
    update(second, "Three.")

    section = _between_markers(store.read_issue_body(target))
    assert [section.count(text) for text in ("A note.", "One.", "Two.", "Three.")] == [1, 1, 0, 1]


def test_an_update_section_that_a_job_did_not_write_ends_no_run() -> None:
    """Any account can put a marker in the body of its issue. A number that no issue has is text,
    and the entry of the task goes below it (#11368)."""
    store, number = _store()
    start, end = CONST_ROADMAP_TASK_UPDATE_START_MARKER, CONST_ROADMAP_TASK_UPDATE_END_MARKER
    forged = f"<!-- task-update item={'9' * 5000} -->"
    target = store.seed_issue("Report", body=f"Old.\n\n{start}\n{forged}\nText.\n{end}")
    action = TaskAction(kind="update_issue", number=target, body="One.")

    result = publish_task(
        store, REPO, _item(store, number), _reply(actions=[action]), max_actions=5
    )

    assert (result.made, result.closed) == (1, True)
    section = _between_markers(store.read_issue_body(target))
    assert [section.count(text) for text in ("Text.", "One.")] == [1, 1]


def test_model_text_holds_no_html_comment() -> None:
    """A job marker is an HTML comment, so a text of the model forges none (#11368)."""
    store, number = _store()
    target = store.seed_issue("Tracking", body="Old.")
    forged = f"Text {CONST_ROADMAP_TASK_UPDATE_END_MARKER} <!-- devops-roadmap-record {{}} -->"
    actions = [
        TaskAction(kind="update_issue", number=target, body=forged),
        TaskAction(kind="file_issue", title="fix(kb): it", body=forged),
        TaskAction(kind="comment", body=forged),
    ]

    publish_task(
        store,
        REPO,
        _item(store, number),
        _reply(finding=f"A long enough finding. {forged}", actions=actions),
        max_actions=5,
    )

    assert store.read_issue_body(target).count(CONST_ROADMAP_TASK_UPDATE_END_MARKER) == 1
    texts = [*_marked(store, number), *(issue.body for issue in store.issues())]
    assert all("<!-- devops-roadmap-record {} -->" not in text for text in texts)


def _between_markers(body: str) -> str:
    start = body.index(CONST_ROADMAP_TASK_UPDATE_START_MARKER)
    end = body.index(CONST_ROADMAP_TASK_UPDATE_END_MARKER)
    return body[start + len(CONST_ROADMAP_TASK_UPDATE_START_MARKER) : end].strip()


def test_update_issue_keeps_the_old_body_before_the_marked_section() -> None:
    store, number = _store()
    other = store.seed_issue("Other", body="Old.")
    action = TaskAction(kind="update_issue", number=other, body="New.")
    publish_task(store, REPO, _item(store, number), _reply(actions=[action]), max_actions=5)
    body = store.read_issue_body(other)
    assert "Old." in body
    assert body.index("Old.") < body.index(CONST_ROADMAP_TASK_UPDATE_START_MARKER)
    assert _between_markers(body) == f"<!-- task-update item={number} -->\nNew."


def test_rerun_of_update_issue_adds_no_second_section() -> None:
    store, number = _store()
    other = store.seed_issue("Other", body="Old.")
    action = TaskAction(kind="update_issue", number=other, body="New.")
    publish_task(store, REPO, _item(store, number), _reply(actions=[action]), max_actions=5)
    first = store.read_issue_body(other)
    publish_task(store, REPO, _item(store, number), _reply(actions=[action]), max_actions=5)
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
        _item(store, number),
        _reply(actions=[TaskAction(kind="update_issue", number=other, body="New.")]),
        max_actions=5,
    )
    publish_task(
        store,
        REPO,
        _item(store, number),
        _reply(actions=[TaskAction(kind="update_issue", number=other, body="Newer.")]),
        max_actions=5,
    )
    body = store.read_issue_body(other)
    assert body.startswith("Old.\n\nTail.\n\n")
    assert _between_markers(body) == f"<!-- task-update item={number} -->\nNewer."
    assert "New." not in body.split(CONST_ROADMAP_TASK_UPDATE_START_MARKER)[0]


def test_update_issue_of_an_issue_with_no_body_holds_only_the_marked_section() -> None:
    store, number = _store()
    other = store.seed_issue("Other")
    action = TaskAction(kind="update_issue", number=other, body="New.")
    publish_task(store, REPO, _item(store, number), _reply(actions=[action]), max_actions=5)
    assert store.read_issue_body(other) == (
        f"{CONST_ROADMAP_TASK_UPDATE_START_MARKER}\n<!-- task-update item={number} -->\nNew.\n"
        f"{CONST_ROADMAP_TASK_UPDATE_END_MARKER}"
    )


def test_update_of_a_missing_issue_is_skipped() -> None:
    store, number = _store()
    action = TaskAction(kind="update_issue", number=9999, body="New.")
    result = publish_task(
        store, REPO, _item(store, number), _reply(actions=[action]), max_actions=5
    )
    assert result.skipped == 1


def test_task_token_holds_the_three_permissions_only() -> None:
    assert CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS == {
        "contents": "read",
        "issues": "write",
        "pull_requests": "write",
    }


def _run(store: InMemoryRoadmapStore, number: int, outcome: TaskRun) -> TaskResult:
    """One run of the step in the mode `on` with the writes of the command."""
    return run_task(
        store,
        REPO,
        mode="on",
        item=number,
        agent=lambda _i: outcome,
        publish=lambda item, reply: publish_task(store, REPO, item, reply, max_actions=5),
        stop=lambda item, reason: record_stop(store, item, reason),
    )


def test_run_task_publishes_a_reply() -> None:
    store, number = _store()

    result = _run(store, number, TaskRun("answered", _reply()))

    assert result.published is not None
    assert result.published["closed"] is True


def test_a_stop_writes_its_reason_and_holds_the_item() -> None:
    """A stop with no record left the item due, so the row ran it again at each round. The stop
    writes one comment with the reason, no finding and no action, and the same text is not due
    again (#11368)."""
    store, number = _store()

    result = _run(store, number, TaskRun(RESULT_STOPPED, reason="The token budget is spent."))

    assert (result.result, result.published) == (RESULT_STOPPED, None)
    comments = _marked(store, number)
    assert len(comments) == 1
    assert "The token budget is spent." in comments[0]
    assert "## Finding" not in comments[0]
    item = store.item(number)
    assert item is not None
    assert item.status == CONST_ROADMAP_STATUS_NEW
    assert task_candidate(store.open_items()) is None


@pytest.mark.parametrize(("status", "comments"), [(400, 1), (503, 0), (None, 0)])
def test_a_request_that_the_provider_refuses_goes_on_record(
    status: int | None, comments: int
) -> None:
    """The same item gets the same refusal on each try, so the item waits for a person. A fault of
    the provider writes nothing, and the item stays due (#11368)."""
    store, number = _store()

    def agent(_: Item) -> TaskRun:
        raise AIClientError("The model call failed.", status=status)

    with pytest.raises(AIClientError, match="model call failed"):
        run_task(
            store,
            REPO,
            mode="on",
            item=number,
            agent=agent,
            stop=lambda chosen, reason: record_stop(store, chosen, reason),
        )

    assert len(_marked(store, number)) == comments
    assert (task_candidate(store.open_items()) is None) == bool(comments)


@pytest.mark.parametrize("status", [400, 422, 429, 403])
def test_a_spent_model_budget_leaves_each_task_due(status: int) -> None:
    """The gateway answers a spent budget with 422 or 400, the statuses of a refused request. The
    budget is no fault of the item, so the item runs after the reset with no act of a person
    (`docs/roadmap/model-budget.md`, #11368)."""
    spent = AIKeySpendLimitError("The gateway budget is spent.", status=status)

    assert not is_refused_request(spent)
    assert not is_transient_fault(spent)


@pytest.mark.parametrize("verdict", [TaskVerdict.PARTLY, TaskVerdict.CANNOT_ANSWER])
def test_a_returned_task_is_not_due_on_the_same_text(verdict: TaskVerdict) -> None:
    store, number = _store()

    _run(store, number, TaskRun(verdict.value, _reply(verdict=verdict)))

    assert task_candidate(store.open_items()) is None


@pytest.mark.parametrize("verdict", [TaskVerdict.ANSWERED, TaskVerdict.PARTLY])
def test_an_edit_during_the_run_makes_the_task_due_again(verdict: TaskVerdict) -> None:
    """The record holds the hash of the text that the agent read, not of the text at the end of
    the run (#11368)."""
    store, number = _store()
    read = _item(store, number)
    store.write_issue_body(number, "A person gives more facts.")

    publish_task(store, REPO, read, _reply(verdict=verdict), max_actions=5)

    assert task_candidate(store.open_items()) is not None


def test_an_answer_closes_no_item_that_became_a_tracker_during_the_run() -> None:
    """The open sub-issue that a person added delivers the item now (#11368)."""
    store, number = _store()
    read = _item(store, number)
    store.add_sub_issue(number, store.seed_issue("fix(kb): the other half"))

    result = publish_task(store, REPO, read, _reply(), max_actions=5)

    assert (result.closed, _item(store, number).state.value) == (False, "open")


def test_a_run_after_a_person_replaced_the_whole_body_writes_its_own_comment() -> None:
    """The body holds the job record, and an edit can drop it. A count of runs in the record then
    began again, and the item closed with the finding of the first run (#11368)."""
    store, number = _store()
    first = _reply(finding="First finding, of a half of the files.", verdict=TaskVerdict.PARTLY)
    _run(store, number, TaskRun("partly", first))
    store.edit_body_by_hand(number, "A person replaced the whole text.")

    result = _run(
        store, number, TaskRun("answered", _reply(finding="Second finding, of all of the files."))
    )

    assert result.published is not None
    assert result.published["closed"] is True
    assert [("First" in c, "Second" in c) for c in _marked(store, number)] == [
        (True, False),
        (False, True),
    ]


@pytest.mark.parametrize("verdict", [TaskVerdict.ANSWERED, TaskVerdict.PARTLY])
@pytest.mark.parametrize(
    ("field", "value"), [(ItemField.OWNER, "Human"), (ItemField.STATUS, "In Progress")]
)
def test_a_change_of_a_person_during_the_run_stays(
    verdict: TaskVerdict, field: ItemField, value: str
) -> None:
    """A run writes its finding, and never overwrites the state that a person set (ADR 0042)."""
    store, number = _store()

    def agent(item: Item) -> TaskRun:
        store.set_field(_item(store, item.number), field, value)
        return TaskRun(verdict.value, _reply(verdict=verdict))

    result = run_task(
        store,
        REPO,
        mode="on",
        item=number,
        agent=agent,
        publish=lambda item, reply: publish_task(store, REPO, item, reply, max_actions=5),
    )

    assert result.published is not None
    assert (result.published["closed"], result.published["returned"]) == (False, False)
    after = _item(store, number)
    assert (after.state.value, after.status) == (
        "open",
        value if field is ItemField.STATUS else "Ready",
    )
    assert len(_marked(store, number)) == 1


def test_a_publish_that_github_refuses_holds_the_item_with_the_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The item stayed due, so each day gave one more run, comment and issue (#11368)."""
    store, number = _store()

    def refused(*_: Any, **__: Any) -> Any:
        raise GitHubScopeError("The token lacks a permission.")

    monkeypatch.setattr(store, "create_issue", refused)
    action = TaskAction(kind="file_issue", title="fix(kb): follow up", body="Do the work.")

    with pytest.raises(GitHubScopeError, match="lacks a permission"):
        _run(store, number, TaskRun("answered", _reply(actions=[action])))

    assert store.issue(number).state.value == "open"
    assert "lacks a permission" in _marked(store, number)[-1]
    assert task_candidate(store.open_items()) is None


class _LossyGitHub:
    """A GitHub that opens each issue and answers the first create with `stderr`."""

    def __init__(self, stderr: str) -> None:
        self.stderr = stderr
        self.creates = 0
        self.issues: list[dict[str, Any]] = []

    def __call__(self, args: Sequence[str], **_: Any) -> subprocess.CompletedProcess[str]:
        fields = dict(part.split("=", 1) for part in args if part.startswith(("title=", "body=")))
        self.creates += 1
        number = self.creates + 1
        self.issues.append(
            {
                "id": number,
                "number": number,
                "title": fields["title"],
                "body": fields["body"],
                "state": "open",
                "labels": [],
                "created_at": "2026-12-24T00:00:00Z",
                "updated_at": "2026-12-24T00:00:00Z",
                "user": {"login": "octocat"},
                "author_association": "NONE",
                "comments": 0,
                "html_url": f"https://github.com/{REPO}/issues/{number}",
                "url": f"https://api.github.com/repos/{REPO}/issues/{number}",
                "repository_url": f"https://api.github.com/repos/{REPO}",
            }
        )
        if self.creates == 1:
            return subprocess.CompletedProcess(args, 1, "", self.stderr)
        return subprocess.CompletedProcess(args, 0, json.dumps(self.issues[-1]), "")

    def paginate(self, _path: str, **_: Any) -> Iterator[dict[str, Any]]:
        yield from self.issues


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize("stderr", ["gh: Bad Gateway (HTTP 502)", "read: connection reset by peer"])
def test_an_issue_whose_answer_was_lost_is_not_filed_again(clock: ClockFake, stderr: str) -> None:
    """The store kept the listing that it read before the create, so the next try found no marker
    and opened the issue again (#11368)."""
    github = _LossyGitHub(stderr)
    store = GitHubRoadmapStore(REPO, runner=github, session=cast("ListingSession", github))
    action = TaskAction(kind="file_issue", title="fix(kb): follow up", body="Do the work.")

    made = task_publish._tried(
        lambda: task_publish._run_action(store, 1, 0, action, "0123456789ab")
    )

    assert (made, github.creates, clock.waits) == (False, 1, [10.0])


def test_a_second_run_writes_its_own_comment_and_issue() -> None:
    """A run after a return is new work: its finding and its issue are not the ones of the first
    run (#11368)."""
    store, number = _store()
    for text in (
        "First finding of the audit of the item.",
        "Second finding of the audit of the item.",
    ):
        action = TaskAction(kind="file_issue", title=f"fix: {text}", body=text)
        reply = _reply(finding=text, verdict=TaskVerdict.PARTLY, actions=[action])
        _run(store, number, TaskRun("partly", reply))
        item = store.item(number)
        assert item is not None
        store.set_field(item, ItemField.STATUS, "Ready")

    assert [("First" in c, "Second" in c) for c in _marked(store, number)] == [
        (True, False),
        (False, True),
    ]
    filed = [i.title for i in store.issues() if i.number != number]
    assert [title.split()[1] for title in sorted(filed)] == ["First", "Second"]


def test_an_item_that_is_not_due_at_the_start_gets_no_run() -> None:
    """A Workflow can wait for its lane while a person takes the item, so the step reads the due
    check again (#11368)."""
    store, number = _store()
    item = store.item(number)
    assert item is not None
    store.set_field(item, ItemField.OWNER, "Human")

    result = _run(store, number, TaskRun("answered", _reply()))

    assert result.result == RESULT_NOT_DUE
    assert store.comments_on(number) == []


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
    publish_task(store, REPO, _item(store, number), _reply(actions=[action]), max_actions=5)

    body = store.read_issue_body(other)
    assert seen_fresh == [True, True]
    assert "Recent edit on GitHub." in body
    assert "Stale cached body." not in body
    assert "Task update." in body
