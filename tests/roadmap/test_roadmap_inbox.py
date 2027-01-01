"""`read_inbox` (#2915): what waits for a person, in the order of the gates, each line with its
number, its age and the one step that clears it. A fake repository holds the issues, the pull
requests and the labels; no request leaves the process."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_ROADMAP_LABELS_PATH,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.exceptions.git import GitHubFileNotFoundError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import hash_text
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.inbox import (
    Inbox,
    InboxKind,
    InboxLine,
    _due_plan_agent_entries,
    read_inbox,
    render_inbox,
)
from devops_cli.roadmap.intake.intake_flag import DuplicateFlag
from devops_cli.roadmap.stores.store import (
    GitHubState,
    ImplementRecordKey,
    IntakeRecordKey,
    ItemField,
    OwnerQuestionRecordKey,
    RefineRecordKey,
    StageRecordKey,
    TaskRecordKey,
    encode_job_record,
    with_record,
)
from devops_cli.roadmap.task_due import task_action_marker, task_text_hash
from devops_cli.roadmap.workflow_labels import WORKFLOW_LABELS
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/roadmap"
NOW = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
LABELS = "- name: scope/cli\n  color: DCDCD6\n  description: The CLI\n"


def _ago(**span: float) -> datetime:
    return NOW - timedelta(**span)


def _with_labels(made: InMemoryRoadmapStore) -> InMemoryRoadmapStore:
    """`made` with the labels file and the labels that the inbox reads, so it lists no missing
    label."""
    made.seed_file(CONST_ROADMAP_LABELS_PATH, LABELS)
    made.seed_label("scope/cli", "DCDCD6", "The CLI")
    for spec in WORKFLOW_LABELS:
        made.seed_label(spec.name, spec.color, spec.description)
    return made


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return _with_labels(InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW))


def _item(
    store: InMemoryRoadmapStore,
    title: str = "work",
    *,
    marks: Mapping[Any, str | None] | None = None,
    fields: Mapping[ItemField, str] | None = None,
    updated_at: datetime | None = None,
    state: GitHubState = GitHubState.OPEN,
    body: str = "",
) -> int:
    """An item of the roadmap whose job record holds `marks`."""
    block = encode_job_record({}, marks or {}) if marks else None
    return store.seed_issue(
        title,
        body=with_record(body, block),
        fields={ItemField.PRIORITY: "P2-Medium", **(fields or {})},
        updated_at=updated_at,
        state=state,
    )


def _lines(inbox: Inbox, kind: InboxKind) -> list[InboxLine]:
    return [line for line in (*inbox.jobs, *inbox.people) if line.kind is kind]


def _read(store: InMemoryRoadmapStore, *, planned_limit: int = 20, draft_days: int = 7) -> Inbox:
    return read_inbox(
        store, repo=REPO, now=NOW, planned_limit=planned_limit, draft_days=draft_days, wait_days=7
    )


def test_every_category_is_listed_once_in_the_order_of_the_gates(
    store: InMemoryRoadmapStore,
) -> None:
    plan = store.seed_pull("plan", head_ref="feat/1-plan", updated_at=_ago(days=2))
    _item(store, marks={StageRecordKey.PR: str(plan)})
    work = store.seed_pull("work", head_ref="feat/2-work", updated_at=_ago(days=1))
    _item(store, marks={ImplementRecordKey.PR: str(work)})
    release = store.seed_pull(
        "release",
        head_ref="release-please--branches--main--components--x",
        updated_at=_ago(hours=3),
    )
    blocked = _item(
        store, fields={ItemField.STATUS: "Blocked"}, marks={ImplementRecordKey.STOPPED: "group 2"}
    )
    split = _item(
        store,
        "big",
        fields={ItemField.STATUS: "New"},
        marks={RefineRecordKey.NEXT_STEP: "split"},
    )
    asked = _item(
        store,
        "asked",
        fields={ItemField.STATUS: "New"},
        marks={RefineRecordKey.ALTERNATIVES_ASKED: "https://example.com/tool"},
    )
    draft = store.seed_pull(
        "draft", head_ref="feat/99-draft", draft=True, head_sha="a9", updated_at=_ago(days=8)
    )
    _item(store, marks={StageRecordKey.PR: str(draft)})
    claimed = _item(store, fields={ItemField.OWNER: "Agent"}, updated_at=_ago(days=9))
    store.seed_file(CONST_ROADMAP_LABELS_PATH, LABELS + "- name: scope/ci\n  color: 0E8A16\n")

    inbox = _read(store)

    assert [(line.kind, line.number) for line in inbox.jobs] == [
        (InboxKind.PLAN, plan),
        (InboxKind.IMPLEMENT, work),
        (InboxKind.RELEASE, release),
        (InboxKind.BLOCKED, blocked),
        (InboxKind.SPLIT, split),
        (InboxKind.ALTERNATIVES, asked),
        (InboxKind.DRAFT, draft),
        (InboxKind.CLAIM, claimed),
        (InboxKind.LABELS, None),
    ]
    assert inbox.people == ()


def test_a_task_that_the_job_left_open_has_one_line_and_a_due_task_has_none(
    store: InMemoryRoadmapStore,
) -> None:
    """The task job takes the item no more, so the inbox says what a person can do (#11368)."""
    fields = {ItemField.STATUS: "New", ItemField.PRIORITY: "P2-Medium"}
    due, left = (
        store.seed_issue(title, body="Find out.", labels=["type/task"], fields=fields)
        for title in ("due", "left")
    )
    item = store.item(left)
    assert item is not None
    store.set_marks(item, {TaskRecordKey.BODY_HASH: task_text_hash(item.body)})

    lines = _lines(_read(store), InboxKind.TASK)

    assert [(line.number, line.subject) for line in lines] == [
        (left, "left: the task job left it open")
    ]
    assert f"devops gh issue edit {left} --repo {REPO} --add-label status/ready" in lines[0].clear
    assert due not in [line.number for line in _read(store).jobs]


def test_a_task_that_waits_for_itself_or_that_the_job_filed_says_what_to_do(
    store: InMemoryRoadmapStore,
) -> None:
    """An edit starts no run of a filed task, and no run of a task whose dependencies lead back to
    it, so each has a step of its own (#11368)."""
    fields = {ItemField.STATUS: "New", ItemField.PRIORITY: "P2-Medium"}

    def seed(title: str, body: str) -> int:
        return store.seed_issue(title, body=body, labels=["type/task"], fields=fields)

    filed = seed("filed", f"{task_action_marker(9, 0, '0123456789ab')}\nLook at it.")
    first = seed("first", "Judge it.")
    second = seed("second", f"Judge it.\n\n## Dependencies\n\n- #{first}\n")
    store.write_issue_body(first, f"Judge it.\n\n## Dependencies\n\n- #{second}\n")

    lines = {line.number: line for line in _lines(_read(store), InboxKind.TASK)}

    assert set(lines) == {filed, first, second}
    assert "edit its body" not in lines[filed].clear
    assert "--add-label status/ready" in lines[filed].clear
    assert lines[first].subject == f"first: it waits for itself, #{first} → #{second} → #{first}"
    assert f"the body of #{first}" in lines[first].clear


def test_a_job_draft_that_waits_for_checks_and_is_newer_has_no_line(
    store: InMemoryRoadmapStore,
) -> None:
    draft = store.seed_pull("plan", head_ref="feat/1-plan", draft=True, head_sha="a1")
    _item(store, marks={StageRecordKey.PR: str(draft)})
    inbox = _read(store, draft_days=7)
    assert (inbox.jobs, inbox.people) == ((), ())


def test_a_job_draft_older_than_the_setting_has_one_line(store: InMemoryRoadmapStore) -> None:
    draft = store.seed_pull(
        "plan", head_ref="feat/1-plan", draft=True, head_sha="a1", updated_at=_ago(days=8)
    )
    _item(store, marks={StageRecordKey.PR: str(draft)})

    lines = _lines(_read(store, draft_days=7), InboxKind.DRAFT)

    assert [(line.number, line.subject) for line in lines] == [
        (draft, "plan (draft, no update for more than 7 days)")
    ]
    assert lines[0].clear == (
        f"Finish the draft, then run `devops pr monitor {draft} --repo {REPO} "
        "--allow-draft --no-require-reviews`."
    )


def test_a_job_draft_with_a_failed_check_has_one_line(store: InMemoryRoadmapStore) -> None:
    draft = store.seed_pull(
        "plan",
        head_ref="feat/1-plan",
        draft=True,
        head_sha="a1",
        updated_at=_ago(days=1),
        checks_failed=True,
    )
    _item(store, marks={StageRecordKey.PR: str(draft)})

    lines = _lines(_read(store, draft_days=7), InboxKind.DRAFT)

    assert [(line.number, line.subject) for line in lines] == [
        (draft, "plan (draft, a check failed)")
    ]
    assert lines[0].clear == (
        f"Fix the failed check, then run `devops pr monitor {draft} --repo {REPO} "
        "--allow-draft --no-require-reviews`."
    )


def test_one_pull_request_of_the_stage_and_the_implement_job_is_an_implementation(
    store: InMemoryRoadmapStore,
) -> None:
    shared = store.seed_pull("one pull request", head_ref="feat/1-work")
    _item(store, marks={StageRecordKey.PR: str(shared), ImplementRecordKey.PR: str(shared)})
    inbox = _read(store)
    assert [(line.kind, line.number) for line in inbox.jobs] == [(InboxKind.IMPLEMENT, shared)]


def test_a_pull_request_that_a_runner_job_holds_is_not_listed(
    store: InMemoryRoadmapStore,
) -> None:
    held = store.seed_pull("pushed to", head_ref="feat/1-work")
    _item(store, marks={StageRecordKey.PR: str(held), ImplementRecordKey.JOB: "runner-abc"})
    inbox = _read(store)
    assert (inbox.jobs, inbox.people) == ((), ())


def test_a_job_pull_request_of_a_closed_item_is_a_persons(store: InMemoryRoadmapStore) -> None:
    """The record of a closed item names a pull request that is open again or never merged; it
    is no job's work in progress, so it is listed as any other pull request."""
    stray = store.seed_pull("stray", head_ref="feat/1-work")
    _item(store, marks={ImplementRecordKey.PR: str(stray)}, state=GitHubState.CLOSED)
    inbox = _read(store)
    assert ([line.number for line in inbox.people], inbox.jobs) == ([stray], ())


def test_each_line_has_its_number_its_age_and_the_step_that_clears_it(
    store: InMemoryRoadmapStore,
) -> None:
    plan = store.seed_pull("plan", head_ref="feat/1-plan", updated_at=_ago(days=2, hours=3))
    _item(store, marks={StageRecordKey.PR: str(plan)})
    work = store.seed_pull("work", head_ref="feat/2-work")
    _item(store, marks={ImplementRecordKey.PR: str(work)})
    release = store.seed_pull("release", head_ref="release-please--branches--main")
    claimed = _item(store, fields={ItemField.OWNER: "Human"}, updated_at=_ago(days=8))
    store.seed_file(CONST_ROADMAP_LABELS_PATH, LABELS + "- name: scope/ci\n  color: 0E8A16\n")

    inbox = _read(store)
    clears = {line.kind: line.clear for line in inbox.jobs}

    assert inbox.jobs[0].age == timedelta(days=2, hours=3)
    assert clears[InboxKind.PLAN] == f"Review it, then merge it (G1): {_url(plan)}"
    assert clears[InboxKind.IMPLEMENT] == f"Review it, then merge it (G2): {_url(work)}"
    assert clears[InboxKind.RELEASE] == f"Review it, then merge it (G3): {_url(release)}"
    assert clears[InboxKind.CLAIM] == f"devops roadmap release {claimed} --repo {REPO} --confirm"
    assert clears[InboxKind.LABELS] == f"devops gh label sync --repo {REPO}"


def _url(number: int) -> str:
    return f"https://github.com/{REPO}/pull/{number}"


def test_a_stopped_item_shows_its_class_and_the_action_left(
    store: InMemoryRoadmapStore,
) -> None:
    number = _item(
        store,
        fields={ItemField.STATUS: "Blocked"},
        marks={
            ImplementRecordKey.STOPPED: "group 2",
            ImplementRecordKey.FAILURE: "check_failed",
            ImplementRecordKey.LEFT_ACTION: "wait",
        },
    )
    (line,) = _lines(_read(store), InboxKind.BLOCKED)
    assert (line.number, line.subject, line.clear) == (
        number,
        "work: stopped at group 2, with the class check_failed",
        f"Fix the cause, then comment `implement: retry` on #{number}. The action left is `wait`.",
    )


def test_a_stopped_item_shows_its_step_and_is_cleared_by_the_retry_comment(
    store: InMemoryRoadmapStore,
) -> None:
    number = _item(
        store, fields={ItemField.STATUS: "Blocked"}, marks={ImplementRecordKey.STOPPED: "group 2"}
    )
    (line,) = _lines(_read(store), InboxKind.BLOCKED)
    assert (line.number, line.subject, line.clear) == (
        number,
        "work: stopped at group 2; the record holds no class",
        f"Fix the cause, then comment `implement: retry` on #{number}. "
        "The record holds no action left.",
    )


def test_a_block_a_person_set_says_that_no_cause_is_recorded(
    store: InMemoryRoadmapStore,
) -> None:
    number = _item(store, fields={ItemField.STATUS: "Blocked"})
    (line,) = _lines(_read(store), InboxKind.BLOCKED)
    assert ("no cause is recorded" in line.subject, number in {line.number}) == (True, True)


def test_the_blockers_that_refine_recorded_are_the_cause_of_a_block(
    store: InMemoryRoadmapStore,
) -> None:
    _item(
        store, fields={ItemField.STATUS: "Blocked"}, marks={RefineRecordKey.BLOCKED_BY: "#12, #13"}
    )
    (line,) = _lines(_read(store), InboxKind.BLOCKED)
    assert "#12, #13" in line.subject


def test_a_pull_request_on_the_branch_of_the_issue_keeps_a_claim_young(
    store: InMemoryRoadmapStore,
) -> None:
    claimed = _item(store, fields={ItemField.OWNER: "Agent"}, updated_at=_ago(days=10))
    store.seed_pull("work", head_ref=f"feat/{claimed}-work", draft=True, updated_at=_ago(days=1))
    assert _lines(_read(store), InboxKind.CLAIM) == []


def test_a_claim_with_no_activity_for_eight_days_is_old_and_shows_its_age(
    store: InMemoryRoadmapStore,
) -> None:
    claimed = _item(store, fields={ItemField.OWNER: "Human"}, updated_at=_ago(days=8))
    _item(store, fields={ItemField.OWNER: "Service"}, updated_at=_ago(days=6, hours=23))
    (line,) = _lines(_read(store), InboxKind.CLAIM)
    assert (line.number, line.age, "human" in line.subject) == (claimed, timedelta(days=8), True)


def test_a_pull_request_of_another_issue_does_not_keep_a_claim_young(
    store: InMemoryRoadmapStore,
) -> None:
    claimed = _item(store, fields={ItemField.OWNER: "Agent"}, updated_at=_ago(days=10))
    store.seed_pull("other", head_ref=f"feat/{claimed + 1}-other", updated_at=_ago(days=1))
    assert [line.number for line in _lines(_read(store), InboxKind.CLAIM)] == [claimed]


def test_the_pull_requests_of_people_are_listed_apart_and_a_draft_is_marked(
    store: InMemoryRoadmapStore,
) -> None:
    plan = store.seed_pull("plan", head_ref="feat/1-plan")
    _item(store, marks={StageRecordKey.PR: str(plan)})
    ready = store.seed_pull("mine, ready", head_ref="feat/3-mine", updated_at=_ago(days=1))
    draft = store.seed_pull("mine, draft", head_ref="fix/4-mine", draft=True)

    inbox = _read(store)

    assert [(line.number, line.kind) for line in inbox.jobs] == [(plan, InboxKind.PLAN)]
    assert [line.number for line in inbox.people] == [ready, draft]
    assert inbox.people[0].clear == f"Review it, then merge it (G2): {_url(ready)}"
    assert "draft" in inbox.people[1].subject
    assert inbox.people[1].clear == (
        f"Wait for the checks with `devops pr monitor {draft} --repo {REPO} "
        "--allow-draft --no-require-reviews`, "
        f"then run `devops pr ready {draft} --repo {REPO}`."
    )


def test_the_lines_of_one_kind_are_oldest_first(store: InMemoryRoadmapStore) -> None:
    newer = store.seed_pull("newer", head_ref="feat/1-a", updated_at=_ago(hours=1))
    older = store.seed_pull("older", head_ref="feat/2-b", updated_at=_ago(days=3))
    _item(store, marks={StageRecordKey.PR: str(newer)})
    _item(store, marks={StageRecordKey.PR: str(older)})
    assert [line.number for line in _read(store).jobs] == [older, newer]


def test_labels_that_differ_are_one_line_with_the_age_of_the_labels_file(
    store: InMemoryRoadmapStore,
) -> None:
    store.seed_file(
        CONST_ROADMAP_LABELS_PATH,
        "- name: scope/cli\n  color: '000000'\n  description: The CLI\n"
        "- name: scope/ci\n  color: 0E8A16\n",
    )
    store.seed_commit(CONST_ROADMAP_LABELS_PATH, at=_ago(days=4))
    (line,) = _lines(_read(store), InboxKind.LABELS)
    assert (line.number, line.age, "scope/ci" in line.subject, "scope/cli" in line.subject) == (
        None,
        timedelta(days=4),
        True,
        True,
    )


def test_labels_in_step_with_the_file_give_no_line_and_no_commit_read(
    store: InMemoryRoadmapStore,
) -> None:
    assert _read(store) == Inbox(jobs=(), people=())


def test_a_repository_without_the_labels_file_fails_the_read_and_does_not_hide_it(
    store: InMemoryRoadmapStore,
) -> None:
    empty = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW)
    with pytest.raises(GitHubFileNotFoundError, match=r"no \.github/labels\.yml"):
        _read(empty)


def test_the_inbox_reads_open_work_only_writes_nothing_and_never_lists_every_issue(
    store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    for name in ("issues", "items", "candidates", "backlog"):
        monkeypatch.setattr(store, name, lambda *a, _n=name, **k: calls.append(_n) or [])
    store.seed_pull("plan", head_ref="feat/1-plan")
    _read(store)
    assert (calls, store.job_writes()) == ([], [])


def test_the_rendered_inbox_names_each_section_with_its_lines(store: InMemoryRoadmapStore) -> None:
    plan = store.seed_pull("plan", head_ref="feat/1-plan", updated_at=_ago(days=1))
    _item(store, marks={StageRecordKey.PR: str(plan)})
    store.seed_pull("mine", head_ref="feat/3-mine")

    text = render_inbox(_read(store), repo=REPO)

    assert f"#{plan}" in text
    assert "Ready plan pull requests of the jobs (G1)" in text
    assert "Pull requests of people and agents" in text
    assert text.index("(G1)") < text.index("Pull requests of people and agents")


def test_an_empty_inbox_says_that_nothing_waits(store: InMemoryRoadmapStore) -> None:
    assert render_inbox(_read(store), repo=REPO).startswith(
        MESSAGES.roadmap.inbox_empty.format(repo=REPO)
    )


# ── Items that wait on a person in refine (#3483) ─────────────────────────────────────────


def test_each_new_item_that_refine_leaves_to_a_person_has_one_line_with_the_step_that_clears_it(
    store: InMemoryRoadmapStore,
) -> None:
    asked = _item(
        store,
        "asked",
        fields={ItemField.STATUS: "New"},
        marks={RefineRecordKey.NEXT_STEP: "person"},
        updated_at=_ago(days=3),
    )
    returned = _item(
        store,
        "returned",
        fields={ItemField.STATUS: "New"},
        marks={
            RefineRecordKey.NEXT_STEP: "ready",
            RefineRecordKey.BODY_HASH: "h1",
            RefineRecordKey.RETURNED_BODY_HASH: "h1",
        },
        updated_at=_ago(days=1),
    )

    lines = _lines(_read(store), InboxKind.REFINE)

    assert [(line.number, line.subject) for line in lines] == [
        (asked, "asked: refine waits on a person"),
        (returned, "returned: the stage job returned it twice on the same body"),
    ]
    assert lines[0].clear == (
        f"Reply in a comment on #{asked} or edit its body. "
        f"`devops roadmap explain {asked} --repo {REPO}` says what refine waits for."
    )


@pytest.mark.parametrize(
    ("fields", "marks", "state"),
    [
        ({ItemField.STATUS: "New"}, {RefineRecordKey.NEXT_STEP: "ready"}, GitHubState.OPEN),
        ({ItemField.STATUS: "New"}, {RefineRecordKey.NEXT_STEP: "blocked"}, GitHubState.OPEN),
        (
            {ItemField.STATUS: "New"},
            {
                RefineRecordKey.NEXT_STEP: "ready",
                RefineRecordKey.BODY_HASH: "h2",
                RefineRecordKey.RETURNED_BODY_HASH: "h1",
            },
            GitHubState.OPEN,
        ),
        ({ItemField.STATUS: "Ready"}, {RefineRecordKey.NEXT_STEP: "person"}, GitHubState.OPEN),
        ({ItemField.STATUS: "New"}, {RefineRecordKey.NEXT_STEP: "person"}, GitHubState.CLOSED),
    ],
    ids=["ready", "blocked", "returned-other-body", "status-ready", "closed"],
)
def test_an_item_that_waits_on_nothing_in_refine_has_no_refine_line(
    store: InMemoryRoadmapStore,
    fields: Mapping[ItemField, str],
    marks: Mapping[Any, str | None],
    state: GitHubState,
) -> None:
    _item(store, fields=fields, marks=marks, state=state)

    assert _lines(_read(store), InboxKind.REFINE) == []


def test_an_item_whose_section_refine_has_not_read_has_no_refine_line(
    store: InMemoryRoadmapStore,
) -> None:
    """An open New item whose refine section does not hash as `refine.section_hash` gets a round,
    so the inbox lists no line that a reply or a body edit cannot end; an item whose section hashes
    as the record keeps its line (#8478)."""
    section = "## Proposed design\nOld."
    body = (
        f"Body\n\n{CONST_ROADMAP_REFINE_START_MARKER}\n{section}\n{CONST_ROADMAP_REFINE_END_MARKER}"
    )
    marks = {RefineRecordKey.NEXT_STEP: "person"}
    _item(
        store,
        "changed",
        fields={ItemField.STATUS: "New"},
        marks={**marks, RefineRecordKey.SECTION_HASH: hash_text("## Proposed design\nNew.")},
        body=body,
    )
    kept = _item(
        store,
        "kept",
        fields={ItemField.STATUS: "New"},
        marks={**marks, RefineRecordKey.SECTION_HASH: hash_text(section)},
        body=body,
    )

    assert [line.number for line in _lines(_read(store), InboxKind.REFINE)] == [kept]


def test_the_report_names_the_refine_section() -> None:
    inbox = Inbox(
        jobs=(
            InboxLine(
                InboxKind.REFINE,
                7,
                timedelta(days=2),
                "work: refine waits on a person",
                "Reply.",
                item=7,
            ),
        ),
        people=(),
    )

    assert "New items that wait on a person in refine\n  #7  2d" in render_inbox(inbox, repo=REPO)


def test_only_a_line_that_names_an_item_holds_the_follow_command(
    store: InMemoryRoadmapStore,
) -> None:
    plan = store.seed_pull("plan", head_ref="feat/1-plan")
    number = _item(
        store, fields={ItemField.STATUS: "Blocked"}, marks={StageRecordKey.PR: str(plan)}
    )
    asked = _item(
        store,
        "asks",
        marks={OwnerQuestionRecordKey.HASH: "a" * 64, OwnerQuestionRecordKey.TEXT: "Which?"},
    )

    text = render_inbox(_read(store), repo=REPO)

    assert text.count("devops roadmap follow") == 2
    assert f"`devops roadmap follow {number}`" in text
    assert f"`devops roadmap follow {asked}`" in text
    assert f"`devops roadmap follow {plan}`" not in text


def test_the_inbox_states_the_planned_limit_when_it_holds(store: InMemoryRoadmapStore) -> None:
    _item(store, fields={ItemField.STATUS: "Planned"})
    _item(store, fields={ItemField.STATUS: "Planned"})
    _item(store, fields={ItemField.STATUS: "Planned"}, state=GitHubState.CLOSED)

    inbox = _read(store, planned_limit=2)
    text = render_inbox(inbox, repo=REPO)

    assert [(line.kind, line.number, line.age) for line in inbox.jobs] == [
        (InboxKind.QUEUE, None, None)
    ]
    assert "The count of Planned items is 2" in text
    assert "roadmap.stage.planned_limit is 2" in text
    assert "The stage job plans only items with the priority P0-Critical or P1-High." in text
    assert "A refine round still takes New items." in text
    assert "devops roadmap implement --repo example/roadmap" in text


def test_the_inbox_says_nothing_of_the_planned_limit_under_it(store: InMemoryRoadmapStore) -> None:
    _item(store, fields={ItemField.STATUS: "Planned"})
    _item(store, fields={ItemField.STATUS: "Ready"})

    assert _lines(_read(store, planned_limit=2), InboxKind.QUEUE) == []


def test_an_unapplied_split_has_one_line_with_its_step(store: InMemoryRoadmapStore) -> None:
    split = _item(
        store,
        "big",
        fields={ItemField.STATUS: "New"},
        marks={RefineRecordKey.NEXT_STEP: "split"},
        updated_at=_ago(days=2),
    )

    lines = _lines(_read(store), InboxKind.SPLIT)

    assert [(line.number, line.subject) for line in lines] == [
        (split, "big: refine proposed a split, not applied")
    ]
    assert lines[0].clear == (
        f"Run `devops roadmap refine --item {split} --confirm` first, file the parts of that "
        "round with `devops roadmap intake` (or file no part when `fits_one_pr` is `true`), or "
        "edit its body to fit one pull request."
    )


def test_a_covering_tool_that_refine_decided_on_has_one_line_naming_the_tool(
    store: InMemoryRoadmapStore,
) -> None:
    """Refine decides the covers question with a review of options (#8248): the line names the
    tool, and the step that clears it reads the decision and asks no answer of a person."""
    tool = "https://example.com/covering-tool"
    asked = _item(
        store,
        "asked tool",
        fields={ItemField.STATUS: "New"},
        marks={RefineRecordKey.ALTERNATIVES_ASKED: tool},
        updated_at=_ago(days=4),
    )

    lines = _lines(_read(store), InboxKind.ALTERNATIVES)

    texts = MESSAGES.roadmap
    assert [(line.number, line.subject) for line in lines] == [
        (asked, texts.inbox_subjects["alternatives"].format(title="asked tool", tool=tool))
    ]
    assert (
        lines[0].clear,
        "person" in lines[0].subject,
        "refine section" in lines[0].clear,
        lines[0].clear.startswith("Answer"),
    ) == (texts.inbox_clears["alternatives"].format(number=asked), False, True, False)


def test_a_refine_job_that_failed_at_the_limit_has_one_line_with_its_check_and_no_question(
    store: InMemoryRoadmapStore,
) -> None:
    failed = _item(
        store,
        "failed job",
        fields={ItemField.STATUS: "New"},
        marks={
            RefineRecordKey.NEXT_STEP: "failed",
            RefineRecordKey.FAILED_CHECK: "problem_statement",
            RefineRecordKey.TRIES: "3",
            RefineRecordKey.FAILURE: "The reply of the model failed the form check.",
        },
        updated_at=_ago(days=2),
    )

    inbox = _read(store)

    assert [(line.number, line.subject) for line in _lines(inbox, InboxKind.FAILED)] == [
        (
            failed,
            "failed job: the refine job failed on problem_statement in 3 tries. "
            "Last error: The reply of the model failed the form check.",
        )
    ]
    assert _lines(inbox, InboxKind.REFINE) == []
    assert "New items whose refine job failed" in render_inbox(inbox, repo=REPO)


def test_a_refine_job_that_tries_again_has_no_line(store: InMemoryRoadmapStore) -> None:
    _item(
        store,
        fields={ItemField.STATUS: "New"},
        marks={
            RefineRecordKey.NEXT_STEP: "retry",
            RefineRecordKey.FAILED_CHECK: "problem_statement",
            RefineRecordKey.TRIES: "1",
        },
    )

    assert _lines(_read(store), InboxKind.FAILED) == []


# ── The stage job that failed (#2968) ────────────────────────────────────────────────────


def test_a_stage_job_that_failed_has_one_line_naming_its_class(
    store: InMemoryRoadmapStore,
) -> None:
    failed = _item(
        store,
        "stage failed",
        fields={ItemField.STATUS: "Ready"},
        marks={StageRecordKey.FAILED_CLASS: FailureClass.LIMIT_REACHED.value},
        updated_at=_ago(days=2),
    )

    inbox = _read(store)
    lines = _lines(inbox, InboxKind.STAGE_RETRY)

    assert [(line.number, line.age) for line in lines] == [(failed, timedelta(days=2))]
    assert lines[0].subject == ("stage failed: the stage job failed with the class limit_reached")
    assert lines[0].clear == (
        "No action: the stage job takes the item again when the wait of the class ends. "
        f"`devops roadmap explain {failed} --repo {REPO}` says what it waits for."
    )
    assert "Ready items whose stage job failed" in render_inbox(inbox, repo=REPO)


def test_a_new_item_with_an_old_stage_failure_class_gives_no_line(
    store: InMemoryRoadmapStore,
) -> None:
    _item(
        store,
        "new again",
        fields={ItemField.STATUS: "New"},
        marks={StageRecordKey.FAILED_CLASS: FailureClass.LIMIT_REACHED.value},
    )

    assert _lines(_read(store), InboxKind.STAGE_RETRY) == []


def test_a_stage_job_that_has_no_class_has_no_line(store: InMemoryRoadmapStore) -> None:
    _item(
        store,
        "ready",
        fields={ItemField.STATUS: "Ready"},
        marks={
            StageRecordKey.FAILED_AT: _ago(hours=2).isoformat(),
            StageRecordKey.FAILED_STEP: "plan",
        },
    )

    assert _lines(_read(store), InboxKind.STAGE_RETRY) == []


def test_the_split_and_alternatives_classes_follow_the_refine_class() -> None:
    kinds = list(InboxKind)
    refine = kinds.index(InboxKind.REFINE)
    assert kinds[refine + 1 : refine + 3] == [InboxKind.SPLIT, InboxKind.ALTERNATIVES]


def test_a_wait_older_than_the_setting_is_marked(store: InMemoryRoadmapStore) -> None:
    old = _item(
        store,
        "old",
        fields={ItemField.STATUS: "New"},
        marks={RefineRecordKey.NEXT_STEP: "person"},
        updated_at=_ago(days=10),
    )
    young = _item(
        store,
        "young",
        fields={ItemField.STATUS: "New"},
        marks={RefineRecordKey.NEXT_STEP: "person"},
        updated_at=_ago(days=2),
    )

    inbox = read_inbox(store, repo=REPO, now=NOW, planned_limit=20, draft_days=7, wait_days=7)
    rendered = render_inbox(inbox, repo=REPO).splitlines()

    old_head = next(text for text in rendered if text.startswith(f"  #{old} "))
    young_head = next(text for text in rendered if text.startswith(f"  #{young} "))
    assert old_head.endswith("(over 7 days)")
    assert not young_head.endswith("(over 7 days)")


def test_counts_by_class_lead_the_inbox(store: InMemoryRoadmapStore) -> None:
    _item(store, "a", fields={ItemField.STATUS: "New"}, marks={RefineRecordKey.NEXT_STEP: "person"})
    _item(store, "b", fields={ItemField.STATUS: "New"}, marks={RefineRecordKey.NEXT_STEP: "person"})
    _item(store, "c", fields={ItemField.STATUS: "New"}, marks={RefineRecordKey.NEXT_STEP: "split"})

    blocks = render_inbox(_read(store), repo=REPO).split("\n\n")

    assert blocks[1] == "Counts by class: refine 2, split 1."


def test_the_class_filter_keeps_one_kind(store: InMemoryRoadmapStore) -> None:
    _item(store, "a", fields={ItemField.STATUS: "New"}, marks={RefineRecordKey.NEXT_STEP: "person"})
    split = _item(
        store, "c", fields={ItemField.STATUS: "New"}, marks={RefineRecordKey.NEXT_STEP: "split"}
    )

    rendered = render_inbox(_read(store), repo=REPO, kinds=frozenset({InboxKind.SPLIT}))

    assert f"  #{split} " in rendered
    assert "New items that wait on a person in refine" not in rendered
    assert "Counts by class: refine 1, split 1." in rendered


# ── The open owner question (#3077) ──────────────────────────────────────────────────────


def test_an_open_owner_question_has_one_line_with_the_question_and_the_command(
    store: InMemoryRoadmapStore,
) -> None:
    asked = _item(
        store,
        "asks",
        marks={
            OwnerQuestionRecordKey.HASH: "a" * 64,
            OwnerQuestionRecordKey.TEXT: "Split the group or raise the budget of the step?",
        },
        updated_at=_ago(days=3),
    )
    _item(
        store,
        "answered",
        marks={
            OwnerQuestionRecordKey.HASH: "b" * 64,
            OwnerQuestionRecordKey.TEXT: "Amend the plan or split the item?",
            OwnerQuestionRecordKey.ANSWER: "Split the item.",
        },
        updated_at=_ago(days=1),
    )

    inbox = _read(store)
    lines = _lines(inbox, InboxKind.OWNER)

    assert [(line.number, line.age) for line in lines] == [(asked, timedelta(days=3))]
    assert lines[0].subject == (
        "asks: the owner question waits: Split the group or raise the budget of the step?"
    )
    assert lines[0].clear == (
        f"Answer it in a comment on #{asked}: "
        f"`devops gh issue comment {asked} --repo {REPO} --body-file <file>`"
    )
    assert '--body "' not in lines[0].clear
    assert inbox.people == tuple(lines)
    assert "Open owner questions" in render_inbox(inbox, repo=REPO)


def test_each_owner_hint_names_the_repository_of_its_item() -> None:
    """An owner hint names the repository of its own inbox, so a person who copies it does not
    comment on the repository of the current directory (#8443)."""
    for repo in ("example/one", "example/two"):
        made = _with_labels(InMemoryRoadmapStore(repo=repo, clock=lambda: NOW))
        asked = _item(
            made,
            "asks",
            marks={
                OwnerQuestionRecordKey.HASH: "a" * 64,
                OwnerQuestionRecordKey.TEXT: "Split the group or raise the budget of the step?",
            },
        )
        inbox = read_inbox(made, repo=repo, now=NOW, planned_limit=20, draft_days=7, wait_days=7)

        assert _lines(inbox, InboxKind.OWNER)[0].clear == (
            f"Answer it in a comment on #{asked}: "
            f"`devops gh issue comment {asked} --repo {repo} --body-file <file>`"
        )


@pytest.mark.parametrize(
    "tracker_kwargs",
    [
        {"labels": ("type/epic",)},
        {"sub_issues": 2},
    ],
)
def test_trackers_with_refine_or_owner_waits_produce_no_inbox_lines(
    store: InMemoryRoadmapStore,
    tracker_kwargs: dict[str, Any],
) -> None:
    """Trackers with stale refine waits or open owner questions stay out of the inbox (#6446)."""
    from devops_cli.config.constants import (
        CONST_ROADMAP_EPIC_LABEL,
        CONST_ROADMAP_P3_PRIORITY,
        CONST_ROADMAP_STATUS_NEW,
    )
    from devops_cli.roadmap.inbox import refine_wait_on_person
    from devops_cli.roadmap.stores.store import (
        Item,
        OwnerQuestionRecordKey,
        RefineRecordKey,
        encode_job_record,
    )

    labels: tuple[str, ...] = tuple(tracker_kwargs.get("labels", ()))
    sub_issues: int = int(tracker_kwargs.get("sub_issues", 0))
    base_fields = {
        ItemField.STATUS: CONST_ROADMAP_STATUS_NEW,
        ItemField.PRIORITY: CONST_ROADMAP_P3_PRIORITY,
    }
    wait_records = [
        {RefineRecordKey.NEXT_STEP: "person"},
        {RefineRecordKey.BODY_HASH: "abc", RefineRecordKey.RETURNED_BODY_HASH: "abc"},
        {RefineRecordKey.NEXT_STEP: "split"},
        {RefineRecordKey.ALTERNATIVES_ASKED: "ruff"},
        {
            RefineRecordKey.NEXT_STEP: "failed",
            RefineRecordKey.FAILED_CHECK: "scope",
            RefineRecordKey.TRIES: "2",
            RefineRecordKey.FAILURE: "timed out",
        },
        {
            OwnerQuestionRecordKey.HASH: "h1",
            OwnerQuestionRecordKey.TEXT: "Approve epic direction?",
        },
    ]
    tracker_numbers = {
        store.seed_issue(
            f"Tracker {idx}",
            body=encode_job_record({}, record),
            fields=base_fields,
            labels=labels,
            sub_issues=sub_issues,
            updated_at=_ago(hours=2),
        )
        for idx, record in enumerate(wait_records)
    }
    work_number = store.seed_issue(
        "Real work item",
        body=encode_job_record({}, {RefineRecordKey.NEXT_STEP: "person"}),
        fields=base_fields,
        updated_at=_ago(hours=2),
    )

    inbox = _read(store)
    listed = {line.item for line in (*inbox.jobs, *inbox.people)}
    assert listed.isdisjoint(tracker_numbers)
    assert work_number in listed
    assert [line.item for line in _lines(inbox, InboxKind.REFINE)] == [work_number]
    for kind in (InboxKind.SPLIT, InboxKind.ALTERNATIVES, InboxKind.FAILED, InboxKind.OWNER):
        assert _lines(inbox, kind) == []

    epic_item = Item(
        number=999,
        title="Epic",
        url="https://example.com/issues/999",
        status=CONST_ROADMAP_STATUS_NEW,
        labels=(CONST_ROADMAP_EPIC_LABEL,),
        job_record={RefineRecordKey.NEXT_STEP: "person"},
    )
    sub_item = Item(
        number=1000,
        title="Parent",
        url="https://example.com/issues/1000",
        status=CONST_ROADMAP_STATUS_NEW,
        sub_issues=2,
        job_record={RefineRecordKey.BODY_HASH: "abc", RefineRecordKey.RETURNED_BODY_HASH: "abc"},
    )
    assert refine_wait_on_person(epic_item) is None
    assert refine_wait_on_person(sub_item) is None


# ── The item that intake flagged as fixed before (#5509) ─────────────────────────────────


def _flagged(store: InMemoryRoadmapStore, *, days: int, **marks: str) -> int:
    flag = DuplicateFlag(number=99, time=NOW - timedelta(days=days))
    return _item(
        store,
        "flagged item",
        fields={ItemField.STATUS: "Ready"},
        marks={IntakeRecordKey.DUPLICATE_OF: flag.encoded(), **marks},
    )


def test_an_item_whose_hold_of_7_days_ended_has_one_line_for_an_agent_review(
    store: InMemoryRoadmapStore,
) -> None:
    flagged = _flagged(store, days=7)

    inbox = _read(store)
    lines = _lines(inbox, InboxKind.DUPLICATE_FLAG)

    assert [(line.number, line.subject) for line in lines] == [
        (flagged, "flagged item: intake flagged the item as fixed before by #99")
    ]
    assert f"devops roadmap explain {flagged} --repo {REPO}" in lines[0].clear
    assert "Items that intake flagged as fixed before" in render_inbox(inbox, repo=REPO)


def test_an_item_that_the_hold_still_keeps_has_no_line(store: InMemoryRoadmapStore) -> None:
    _flagged(store, days=6)

    assert _lines(_read(store), InboxKind.DUPLICATE_FLAG) == []


def test_a_flagged_item_with_a_plan_has_no_line(store: InMemoryRoadmapStore) -> None:
    _flagged(store, days=9, **{StageRecordKey.PR: "12"})

    assert _lines(_read(store), InboxKind.DUPLICATE_FLAG) == []


# ── The active change folders whose issue is not an open item (#8471) ────────────────────


def _folder(store: InMemoryRoadmapStore, folder: str) -> None:
    """The active change `folder` on the default branch of `store`."""
    store.seed_file(f"{CONST_OPENSPEC_CHANGES_DIR}/{folder}/proposal.md", "Why\n")


def test_a_change_folder_of_an_issue_that_is_no_open_item_has_one_line(
    store: InMemoryRoadmapStore,
) -> None:
    open_item = _item(store, "open work")
    _folder(store, "3445-x")
    _folder(store, f"{open_item}-y")

    lines = _lines(_read(store), InboxKind.STALE_CHANGE)

    assert [(line.number, line.subject) for line in lines] == [
        (3445, "3445-x: the folder is active, and #3445 is not an open item")
    ]


def test_the_line_of_a_stale_change_names_the_read_of_the_issue_and_both_clearing_steps(
    store: InMemoryRoadmapStore,
) -> None:
    _folder(store, "3445-x")

    (line,) = _lines(_read(store), InboxKind.STALE_CHANGE)

    assert f"devops gh issue view 3445 --repo {REPO}" in line.clear
    assert "devops openspec archive 3445-x" in line.clear
    assert "delete the folder in a pull request" in line.clear
    assert "When it is open, keep the folder" in line.clear


def test_the_line_of_a_stale_change_has_no_age_and_has_the_follow_command(
    store: InMemoryRoadmapStore,
) -> None:
    _folder(store, "3445-x")

    inbox = _read(store)
    (line,) = _lines(inbox, InboxKind.STALE_CHANGE)

    assert (line.age, line.item) == (None, 3445)
    assert "  #3445  -  " in render_inbox(inbox, repo=REPO)
    assert "devops roadmap follow 3445" in render_inbox(inbox, repo=REPO)


def test_a_repository_without_change_folders_has_no_stale_change_line(
    store: InMemoryRoadmapStore,
) -> None:
    plan = store.seed_pull("plan", head_ref="feat/1-plan")
    _item(store, marks={StageRecordKey.PR: str(plan)})

    inbox = _read(store)

    assert _lines(inbox, InboxKind.STALE_CHANGE) == []
    assert [(line.kind, line.number) for line in inbox.jobs] == [(InboxKind.PLAN, plan)]


def test_the_stale_change_class_comes_after_the_queue_and_before_the_digest() -> None:
    kinds = list(InboxKind)
    queue = kinds.index(InboxKind.QUEUE)
    assert kinds[queue + 1 : queue + 3] == [InboxKind.STALE_CHANGE, InboxKind.DIGEST]


# ── The agent live-proof and one-command class (#8455) ────────────────────────


def test_agent_inbox_class_lists_open_agent_items_and_due_plan_bullets_with_limited_comment_reads(
    store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    open_agent = _item(
        store,
        "Run inbox command",
        marks={
            RefineRecordKey.NEXT_STEP: "agent",
            RefineRecordKey.AGENT_COMMAND: "uv run devops roadmap inbox --kind agent",
            RefineRecordKey.AGENT_LATEST_START: "2026-12-20",
        },
        updated_at=_ago(days=1),
    )
    due_item = _item(store, "Due archived check", state=GitHubState.CLOSED)
    done_item = _item(store, "Already reported check", state=GitHubState.CLOSED)
    old_item = _item(store, "Expired archived check", state=GitHubState.CLOSED)
    plain_item = _item(store, "Plain archived plan", state=GitHubState.CLOSED)
    store.seed_comment(done_item, "Done.\n<!-- devops-roadmap-agent-result -->\n")

    archive_dir = tmp_path / "archive"
    due_date = (NOW - timedelta(days=3)).date().isoformat()
    old_date = (NOW - timedelta(days=31)).date().isoformat()
    for name, text in (
        (f"{due_date}-{due_item}-due", "- Pending an agent: run `devops k8s browser-check`."),
        (f"{due_date}-{done_item}-done", "- Pending an agent: run `devops prometheus query`."),
        (f"{old_date}-{old_item}-old", "- Pending an agent: run `devops k8s logs`."),
        (f"{due_date}-{plain_item}-plain", "- [x] 1.1 Only normal tasks."),
    ):
        folder = archive_dir / name
        folder.mkdir(parents=True)
        (folder / "tasks.md").write_text(text, encoding="utf-8")

    comment_reads: list[int] = []
    orig_comments_on = store.comments_on

    def _counting_comments_on(number: int) -> Any:
        comment_reads.append(number)
        return orig_comments_on(number)

    store.comments_on = _counting_comments_on  # type: ignore[method-assign]

    inbox = read_inbox(
        store,
        repo=REPO,
        now=NOW,
        planned_limit=20,
        draft_days=7,
        wait_days=7,
        archive_dir=archive_dir,
    )
    lines = _lines(inbox, InboxKind.AGENT)
    expected_latest = ((NOW - timedelta(days=3)).date() + timedelta(days=30)).isoformat()

    assert set(comment_reads) == {done_item}
    assert [(line.number, line.item) for line in lines] == [
        (due_item, due_item),
        (open_agent, open_agent),
    ]
    assert "devops k8s browser-check" in lines[0].subject
    assert expected_latest in lines[0].subject
    assert "<!-- devops-roadmap-agent-result -->" in lines[0].clear
    assert "uv run devops roadmap inbox --kind agent" in lines[1].subject
    assert "2026-12-20" in lines[1].subject


def _agent_archive(tmp_path: Path, plans: Mapping[int, str]) -> Path:
    """An archive folder with a plan of each issue of `plans` that holds the text given, all of
    them archived 3 days before `NOW`."""
    archive_dir = tmp_path / "archive"
    due_date = (NOW - timedelta(days=3)).date().isoformat()
    for issue, text in plans.items():
        folder = archive_dir / f"{due_date}-{issue}-due"
        folder.mkdir(parents=True)
        (folder / "tasks.md").write_text(text, encoding="utf-8")
    return archive_dir


def _read_archive(store: InMemoryRoadmapStore, archive_dir: Path) -> Inbox:
    return read_inbox(
        store,
        repo=REPO,
        now=NOW,
        planned_limit=20,
        draft_days=7,
        wait_days=7,
        archive_dir=archive_dir,
    )


def test_three_due_plans_send_one_comment_search_and_read_one_issue(
    store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    """One search of the repository's comments replaces one comment listing for each due plan
    (#12369)."""
    first = _item(store, "First due check", state=GitHubState.CLOSED)
    second = _item(store, "Second due check", state=GitHubState.CLOSED)
    third = _item(store, "Third due check", state=GitHubState.CLOSED)
    store.seed_comment(second, "Done.\n<!-- devops-roadmap-agent-result -->\n")
    archive_dir = _agent_archive(
        tmp_path,
        {
            first: "- Pending an agent: run `devops k8s browser-check`.",
            second: "- Pending an agent: run `devops prometheus query`.",
            third: "- Pending an agent: run `devops k8s logs`.",
        },
    )
    searches: list[str] = []
    comment_reads: list[int] = []
    orig_search = store.issues_with_comment_phrase
    orig_comments_on = store.comments_on

    def _counting_search(phrase: str) -> frozenset[int]:
        searches.append(phrase)
        return orig_search(phrase)

    def _counting_comments_on(number: int) -> Any:
        comment_reads.append(number)
        return orig_comments_on(number)

    store.issues_with_comment_phrase = _counting_search  # type: ignore[method-assign]
    store.comments_on = _counting_comments_on  # type: ignore[method-assign]

    lines = _lines(_read_archive(store, archive_dir), InboxKind.AGENT)

    assert (searches, comment_reads) == (["devops-roadmap-agent-result"], [second])
    assert [line.number for line in lines] == [first, third]


def test_an_archive_with_no_due_plan_sends_no_comment_search(
    store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    plan = _item(store, "Plain archived plan", state=GitHubState.CLOSED)
    archive_dir = _agent_archive(tmp_path, {plan: "- [x] 1.1 Only normal tasks."})
    searches: list[str] = []
    orig_search = store.issues_with_comment_phrase

    def _counting_search(phrase: str) -> frozenset[int]:
        searches.append(phrase)
        return orig_search(phrase)

    store.issues_with_comment_phrase = _counting_search  # type: ignore[method-assign]

    lines = _lines(_read_archive(store, archive_dir), InboxKind.AGENT)

    assert (searches, lines) == ([], [])


def test_a_comment_that_only_names_the_marker_keeps_the_line_of_its_plan(
    store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    """The search is a text match, so it returns an issue whose comment names the marker in a
    sentence: only the whole marker clears the line (#12369)."""
    done = _item(store, "Reported check", state=GitHubState.CLOSED)
    named = _item(store, "Named check", state=GitHubState.CLOSED)
    store.seed_comment(done, "Done.\n<!-- devops-roadmap-agent-result -->\n")
    store.seed_comment(named, "The agent writes devops-roadmap-agent-result when it ends.\n")
    archive_dir = _agent_archive(
        tmp_path,
        {
            done: "- Pending an agent: run `devops prometheus query`.",
            named: "- Pending an agent: run `devops k8s logs`.",
        },
    )
    comment_reads: list[int] = []
    orig_comments_on = store.comments_on

    def _counting_comments_on(number: int) -> Any:
        comment_reads.append(number)
        return orig_comments_on(number)

    store.comments_on = _counting_comments_on  # type: ignore[method-assign]

    lines = _lines(_read_archive(store, archive_dir), InboxKind.AGENT)

    assert (sorted(comment_reads), [line.number for line in lines]) == ([done, named], [named])


@pytest.mark.parametrize(
    "line",
    [
        "Pending an agent: run `devops k8s logs`.",
        "- Pending an agent: run `devops k8s logs`.",
        "- [ ] Pending an agent: run `devops k8s logs`.",
        "  [x] Pending an agent: run `devops k8s logs`.",
    ],
)
def test_the_inbox_reads_a_pending_agent_line_with_or_without_a_list_mark(
    tmp_path: Path, line: str
) -> None:
    """The archived plans hold the bare `Pending an agent:` form too (#8455)."""
    folder = tmp_path / f"{NOW.date().isoformat()}-77-plan"
    folder.mkdir()
    (folder / "tasks.md").write_text(f"- [x] 1.1 Done.\n{line}\n", encoding="utf-8")

    entries = _due_plan_agent_entries(tmp_path, NOW.date())

    assert [(issue, text) for _, issue, text in entries] == [(77, "run `devops k8s logs`.")]


def test_agent_line_names_each_command_of_the_list(store: InMemoryRoadmapStore) -> None:
    """An open `agent` item with two commands produces one inbox line naming both in order (#8935)."""
    first_cmd = "uv run devops gh label sync --repo example/repo"
    second_cmd = "uv run devops roadmap inbox --kind agent"
    number = _item(
        store,
        "Run two agent commands",
        marks={
            RefineRecordKey.NEXT_STEP: "agent",
            RefineRecordKey.AGENT_COMMAND: f"{first_cmd}\n{second_cmd}",
            RefineRecordKey.AGENT_LATEST_START: "2026-12-20",
        },
        updated_at=_ago(days=1),
    )

    inbox = read_inbox(
        store,
        repo=REPO,
        now=NOW,
        planned_limit=20,
        draft_days=7,
        wait_days=7,
    )
    lines = _lines(inbox, InboxKind.AGENT)

    assert [(line.number, line.item) for line in lines] == [(number, number)]
    subject = lines[0].subject
    assert f"`{first_cmd}`" in subject
    assert f"`{second_cmd}`" in subject
    assert subject.index(first_cmd) < subject.index(second_cmd)
    assert "``" not in subject
