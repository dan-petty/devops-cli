"""Tests for pure `due_jobs(subject)`, `explain` integration, and workflow pipeline table (#5504)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.github.check_verdict import CheckBucket, PRCheckItem
from devops_cli.github.client import PullStatus
from devops_cli.roadmap.body_hash import hash_text, text_of_a_person
from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.phase import Phase, phase
from devops_cli.roadmap.steps.watch import WatchState
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    GitHubState,
    ImplementRecordKey,
    Item,
    OwnerQuestionRecordKey,
    RefineRecordKey,
    ResolveRecordKey,
    RetitleRecordKey,
    StageRecordKey,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
_BASE_BODY = "Fix the timeout handling in the worker pool.\n"


def _item(
    number: int = 10,
    *,
    title: str = "fix(core): bound worker timeout",
    body: str = _BASE_BODY,
    labels: tuple[str, ...] = (),
    status: str | None = None,
    owner: str | None = None,
    state: GitHubState = GitHubState.OPEN,
    job_record: dict[str, str] | None = None,
) -> Item:
    lbls = list(labels)
    if status and not any(lbl.startswith("status/") for lbl in lbls):
        lbls.append(f"status/{status.lower().replace(' ', '-')}")
    if owner and not any(lbl.startswith("owner/") for lbl in lbls):
        lbls.append(f"owner/{owner.lower()}")
    return Item(
        number=number,
        title=title,
        url=f"https://github.com/example/repo/issues/{number}",
        body=body,
        state=state,
        labels=tuple(lbls),
        status=status,
        owner=owner,
        job_record=job_record or {},
        updated_at=datetime(2026, 12, 1, 0, 0, tzinfo=UTC),
    )


def _watch_state(
    *,
    pull: int = 200,
    checks: tuple[PRCheckItem, ...] = (),
    mergeable: bool | None = True,
    mergeable_state: str = "clean",
    is_plan: bool = False,
    delivery: bool = False,
    draft: bool = True,
) -> WatchState:
    return WatchState(
        pull=pull,
        head_sha="deadbeef",
        author="devops-cli-service[bot]",
        is_bot=True,
        draft=draft,
        mergeable=mergeable,
        mergeable_state=mergeable_state,
        state="open",
        base_ref="main",
        is_plan=is_plan,
        delivery=delivery,
        checks=checks,
    )


_TRANSITION_STATES: list[tuple[str, DueSubject, Job]] = [
    (
        "intake",
        DueSubject(item=_item(1, title="New bug report without labels")),
        Job.INTAKE,
    ),
    (
        "retitle",
        DueSubject(
            item=_item(
                2,
                title="feat(core): a long summary title exceeding the conventional commit limit "
                + "x" * 40,
                status="New",
            )
        ),
        Job.RETITLE,
    ),
    (
        "alternatives",
        DueSubject(item=_item(3, status="New")),
        Job.ALTERNATIVES,
    ),
    (
        "refine",
        DueSubject(
            item=_item(
                4,
                status="New",
                job_record={
                    AlternativesRecordKey.VERDICT: "none",
                    AlternativesRecordKey.BODY_HASH: hash_text(_BASE_BODY),
                },
            )
        ),
        Job.REFINE,
    ),
    (
        "stage",
        DueSubject(
            item=_item(
                5,
                status="Ready",
                job_record={
                    AlternativesRecordKey.VERDICT: "none",
                    AlternativesRecordKey.BODY_HASH: hash_text(_BASE_BODY),
                    RefineRecordKey.BODY_HASH: hash_text(_BASE_BODY),
                    RefineRecordKey.NEXT_STEP: "ready",
                },
            )
        ),
        Job.STAGE,
    ),
    (
        "implement",
        DueSubject(
            item=_item(
                6,
                status="Planned",
                job_record={
                    AlternativesRecordKey.BODY_HASH: hash_text(_BASE_BODY),
                    RefineRecordKey.BODY_HASH: hash_text(_BASE_BODY),
                    RefineRecordKey.NEXT_STEP: "ready",
                    StageRecordKey.READY: "101",
                },
            )
        ),
        Job.IMPLEMENT,
    ),
    (
        "fix-checks",
        DueSubject(
            item=_item(
                7,
                status="In Progress",
                job_record={ImplementRecordKey.PR: "201"},
            ),
            pulls={201: PullStatus(state="open", draft=True)},
            watch_states=(
                _watch_state(
                    pull=201,
                    is_plan=True,
                    checks=(
                        PRCheckItem(
                            name="Tests & Coverage",
                            state="failure",
                            bucket=CheckBucket.FAIL,
                        ),
                    ),
                ),
            ),
        ),
        Job.FIX_CHECKS,
    ),
    (
        "fix-conflict",
        DueSubject(
            item=_item(8, status="In Review", job_record={ImplementRecordKey.PR: "202"}),
            pulls={202: PullStatus(state="open", draft=True)},
            watch_states=(
                _watch_state(pull=202, mergeable=False, mergeable_state="dirty", is_plan=True),
            ),
        ),
        Job.FIX_CONFLICT,
    ),
]


@given(idx=st.integers(min_value=0, max_value=len(_TRANSITION_STATES) - 1))
def test_due_jobs_after_producer_write_gives_expected_job_and_is_idempotent(idx: int) -> None:
    """Property test: each producer write makes the expected job due and repeats equally (#5504)."""
    name, subject, expected = _TRANSITION_STATES[idx]
    first = due_jobs(subject)
    second = due_jobs(subject)
    assert first == second, f"{name}: second call changed"
    assert expected in first, f"{name}: expected {expected} in {first}"


@pytest.mark.parametrize(
    "subject",
    [
        DueSubject(item=_item(status="Ready", owner="agent")),
        DueSubject(item=_item(status="Ready", owner="human")),
        DueSubject(item=_item(status="Ready", labels=("needs-split",))),
        DueSubject(item=_item(status="New", job_record={RefineRecordKey.NEXT_STEP: "person"})),
        DueSubject(item=_item(status="New", job_record={OwnerQuestionRecordKey.HASH: "abc123"})),
        DueSubject(
            item=_item(status="In Progress", job_record={ImplementRecordKey.STOPPED: "job"})
        ),
        DueSubject(item=_item(status="Ready", job_record={StageRecordKey.NEEDS_SPLIT: "group1"})),
        DueSubject(item=_item(42, status="Ready"), running_units={42}),
    ],
)
def test_skip_conditions_yield_empty_due_jobs(subject: DueSubject) -> None:
    """Items held by owner, needs-split, person cause, or running unit yield no due job (#5504)."""
    assert due_jobs(subject) == frozenset()


def test_refine_write_leaves_alternatives_and_refine_non_due() -> None:
    """Editing only the refine marker block keeps outside hash unchanged (#5504)."""
    body_before = (
        f"{_BASE_BODY}\n"
        f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nverdict: none\n"
        f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}\n\n"
        f"{CONST_ROADMAP_REFINE_START_MARKER}\nv1\n{CONST_ROADMAP_REFINE_END_MARKER}\n"
    )
    body_after_refine = (
        f"{_BASE_BODY}\n"
        f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nverdict: none\n"
        f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}\n\n"
        f"{CONST_ROADMAP_REFINE_START_MARKER}\nv2 updated refine section\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}\n"
    )
    outside_hash = hash_text(text_of_a_person(body_before))
    subject = DueSubject(
        item=_item(
            status="Ready",
            body=body_after_refine,
            job_record={
                AlternativesRecordKey.CHECKED_AT: datetime.now(UTC).isoformat(),
                AlternativesRecordKey.BODY_HASH: outside_hash,
                AlternativesRecordKey.VERDICT: "none",
                RefineRecordKey.BODY_HASH: outside_hash,
                RefineRecordKey.NEXT_STEP: "ready",
            },
        )
    )
    jobs = due_jobs(subject)
    assert Job.ALTERNATIVES not in jobs
    assert Job.REFINE not in jobs
    assert Job.STAGE in jobs


@pytest.mark.parametrize("effort_passes", [True, False])
def test_staged_rule_gives_one_path_never_both(effort_passes: bool) -> None:
    """A Staged item takes one path only (`implement` on pass vs `ready`/wait on G1) (#5504)."""
    outside_hash = hash_text(_BASE_BODY)
    staged_item = _item(
        status="Ready",
        job_record={
            AlternativesRecordKey.BODY_HASH: outside_hash,
            RefineRecordKey.BODY_HASH: outside_hash,
            RefineRecordKey.NEXT_STEP: "ready",
            StageRecordKey.PR: "301",
            RetitleRecordKey.SKIPPED: "",
        },
    )
    watch = _watch_state(pull=301, is_plan=True, draft=True)
    jobs = due_jobs(
        DueSubject(
            item=staged_item,
            pulls={301: PullStatus(state="open", draft=True)},
            watch_states=(watch,),
            effort_passes=effort_passes,
        )
    )
    assert not ({Job.IMPLEMENT, Job.READY} <= jobs)
    assert not ({Job.IMPLEMENT, Job.STAGE} <= jobs)


@pytest.mark.parametrize(
    ("names_workflow", "expected"),
    [(True, Job.READY), (False, Job.IMPLEMENT)],
    ids=["names-a-workflow", "names-none"],
)
def test_a_staged_plan_that_names_a_workflow_file_takes_the_g1_path(
    names_workflow: bool, expected: Job
) -> None:
    """Implement writes a workflow file only after a person merges the plan, so inside the effort
    pass too, such a plan goes to G1 and not to implement (#9265)."""
    outside_hash = hash_text(_BASE_BODY)
    staged_item = _item(
        status="Ready",
        job_record={
            AlternativesRecordKey.BODY_HASH: outside_hash,
            RefineRecordKey.BODY_HASH: outside_hash,
            RefineRecordKey.NEXT_STEP: "ready",
            StageRecordKey.PR: "301",
            RetitleRecordKey.SKIPPED: "",
        },
    )
    green = PRCheckItem(name="Tests & Coverage", state="success", bucket=CheckBucket.PASS)
    watch = _watch_state(pull=301, is_plan=True, draft=True, checks=(green,))
    jobs = due_jobs(
        DueSubject(
            item=staged_item,
            pulls={301: PullStatus(state="open", draft=True)},
            watch_states=(watch,),
            effort_passes=True,
            plan_names_workflow=names_workflow,
        )
    )
    assert jobs & {Job.IMPLEMENT, Job.READY} == {expected}


def test_explain_renders_phase_and_due_jobs() -> None:
    """`render_explanation` includes the due jobs alongside the phase (#5504)."""
    from devops_cli.roadmap.explain import Explanation, JobVerdict, render_explanation

    explained = Explanation(
        repo="example/repo",
        number=10,
        title="fix(core): test",
        refine=JobVerdict(False, "ready"),
        stage=JobVerdict(True),
        implement=JobVerdict(False, "no plan"),
        phase="ready",
        phase_age=120.0,
        due_jobs=("stage",),
    )
    text = render_explanation(explained)
    assert "Phase: ready" in text
    assert "Due jobs: stage" in text


def test_workflow_pipeline_table_covers_every_jobs_doc_row() -> None:
    """`docs/ROADMAP_WORKFLOW.md` pipeline table lists every job row of `docs/roadmap/jobs.md` (#5504)."""
    workflow_doc = (REPO_ROOT / "docs" / "ROADMAP_WORKFLOW.md").read_text(encoding="utf-8")
    assert "## Pipeline table" in workflow_doc
    for required_row in (
        "stage",
        "refine",
        "alternatives",
        "intake",
        "scoped intake",
        "brain-daily",
        "brain-weekly",
        "resolve",
        "split",
        "sweep",
        "watch",
        "implement",
        "fix-checks",
        "fix-conflict",
    ):
        assert required_row in workflow_doc


def _answered(
    *,
    status: str = "Ready",
    answers_hash: str | None = "new",
    seen_hash: str = "old",
    next_step: str = "ready",
    state: GitHubState = GitHubState.OPEN,
    verdict: str | None = "none",
) -> Item:
    """An item that refine read in a round and whose answers comment came after (#8528): the body
    and the alternatives check are current, and the section is written, so no other cause makes
    refine due. With a verdict of the alternatives check or the step `ready` the phase and the old
    rule decide, so the judged cases give no verdict."""
    outside = hash_text(text_of_a_person(_BASE_BODY))
    record: dict[Any, str] = {
        AlternativesRecordKey.BODY_HASH: outside,
        RefineRecordKey.SECTION_HASH: "section",
        **({AlternativesRecordKey.VERDICT: verdict} if verdict else {}),
        **({RefineRecordKey.NEXT_STEP: next_step} if next_step else {}),
        RefineRecordKey.BODY_HASH: outside,
        RefineRecordKey.RESOLVE_ANSWERS_HASH: seen_hash,
        **({ResolveRecordKey.ANSWERS_HASH: answers_hash} if answers_hash else {}),
    }
    return _item(status=status, state=state, job_record=record)


@pytest.mark.parametrize(
    ("status", "next_step", "expected"),
    [
        ("Ready", "ready", Phase.READY),
        ("New", "", Phase.JUDGED),
        ("New", "retry", Phase.JUDGED),
    ],
    ids=["ready", "judged", "judged-after-a-retry"],
)
def test_a_changed_resolve_answer_makes_refine_due(
    status: str, next_step: str, expected: Phase
) -> None:
    """The selection of refine takes an item again when the answers differ from the hash of its
    last round, so `due_jobs` and `devops roadmap explain` name refine too (#8528). The phase of
    each item is part of the case, so the rule is proved in the phase that its name claims."""
    item = _answered(status=status, next_step=next_step, verdict=None)

    assert (phase(item), Job.REFINE in due_jobs(item)) == (expected, True)


@pytest.mark.parametrize(
    "item",
    [
        _answered(answers_hash="old"),
        _answered(answers_hash=None),
        _answered(state=GitHubState.CLOSED),
        _answered(status="New", next_step="", answers_hash="old", verdict=None),
        _answered(status="Blocked", next_step="blocked", verdict=None),
    ],
    ids=["equal-hashes", "no-answer", "closed", "judged-equal-hashes", "held-status"],
)
def test_no_new_resolve_answer_leaves_refine_not_due(item: Item) -> None:
    """An answers comment whose answers did not change, no answer, a closed item and an item of a
    status that the selection of refine holds give no refine."""
    assert Job.REFINE not in due_jobs(item)


def test_a_person_cause_still_holds_an_item_whose_resolve_answer_changed() -> None:
    """A skip condition outranks the new rule: an item that waits on a person gets no job."""
    assert due_jobs(_answered(status="New", next_step="person")) == frozenset()


def test_the_due_check_of_a_changed_answer_writes_no_due_mark() -> None:
    """`due_jobs` is pure: the job record is the same after the call (#8528)."""
    item = _answered()
    before = dict(item.job_record)

    due_jobs(item)

    assert dict(item.job_record) == before


def test_the_due_check_of_a_changed_answer_sends_no_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`due_jobs` decides from the job record alone, so a socket that raises is never opened."""

    def refuse(*_: object, **__: object) -> None:
        raise RuntimeError("a due check sent a request")

    monkeypatch.setattr("socket.socket", refuse)

    assert Job.REFINE in due_jobs(_answered())
