"""Date-based refine waits (`wait_until`, #8936)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import time_machine
from pydantic import ValidationError

from devops_cli.config.constants import CONST_ROADMAP_REFINE_RULES_SINCE
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.explain import explain_item, render_explanation
from devops_cli.roadmap.implement.implement import parse_implement_filters
from devops_cli.roadmap.inbox import InboxKind, read_inbox, refine_wait_on_person
from devops_cli.roadmap.refine.refine import (
    NextStep,
    RefinementProposal,
    _Questions,
    _still_waiting,
    check_ready,
    next_step_of,
    owner_question_of,
)
from devops_cli.roadmap.release_comments import live_body, released_body
from devops_cli.roadmap.release_feed import ReleaseInfo
from devops_cli.roadmap.stage.stage import parse_filters
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    CloseReason,
    OwnerQuestionRecordKey,
    RefineRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    READY,
    REPO,
    refine_round,
    require_item,
    seed_item,
)

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
ONE_DAY_LATER = NOW + timedelta(days=1)


def _date_proposal(until: datetime = ONE_DAY_LATER, block: str | None = None) -> RefinementProposal:
    return READY.model_copy(
        update={
            "suspected_block": block or f"Wait until telemetry window ends at {until.isoformat()}.",
            "wait_until": until,
        }
    )


def test_wait_until_check_ready_and_next_step_of(store: InMemoryRoadmapStore) -> None:
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)
    with time_machine.travel(NOW, tick=False):
        proposal = _date_proposal(ONE_DAY_LATER)
        ready = check_ready(proposal, [], (), cycle=None)
        step, details, blockers = next_step_of(proposal, [], (), is_ready=ready, cycle=None)
        question = owner_question_of(item, step, details)

    assert ready is False
    assert step.value == "date"
    assert ONE_DAY_LATER.isoformat() in " ".join(details)
    assert blockers == ()
    assert question is None


def test_wait_until_refine_round_records_date_without_owner_question(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    with time_machine.travel(NOW, tick=False):
        store.seed_file(".github/labels.yml", "labels: []\n")
        number = seed_item(store, "New", "P1-High")
        model_fake.answer(_date_proposal(ONE_DAY_LATER))
        refine_round(store, git_repo)

    updated = require_item(store, number)
    assert updated.job_record.get(OwnerQuestionRecordKey.HASH) is None
    assert updated.job_record.get(RefineRecordKey.NEXT_STEP) == "date"
    assert updated.job_record.get("refine.wait_until") == ONE_DAY_LATER.isoformat()
    assert updated.status == "New"
    comments = store.comments_on(number)
    assert len(comments) == 1
    assert ONE_DAY_LATER.isoformat() in comments[0].body


def test_wait_until_still_waiting_fixed_clock_reads_no_comment_or_model(
    store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)
    body_hash, section_hash = body_hashes(item.body)
    store.set_marks(
        item,
        {
            RefineRecordKey.BODY_HASH: body_hash,
            RefineRecordKey.SECTION_HASH: section_hash,
            RefineRecordKey.NEXT_STEP: "date",
            RefineRecordKey.READ_AT: NOW.isoformat(),
            RefineRecordKey.RULES: CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
            RefineRecordKey.COMMENTS_SEEN: "0",
            RefineRecordKey.COMMENTED_AT: NOW.isoformat(),
            RefineRecordKey.WAIT_UNTIL: ONE_DAY_LATER.isoformat(),
        },
    )
    waiting_item = require_item(store, number)

    def _forbid_comments(_number: int) -> list[Any]:
        raise AssertionError("comment reader must not be called")

    with time_machine.travel(ONE_DAY_LATER - timedelta(seconds=1), tick=False) as clock:
        before = _still_waiting(store, waiting_item, _forbid_comments, _Questions(store))
        clock.move_to(ONE_DAY_LATER)
        at_deadline = _still_waiting(store, waiting_item, _forbid_comments, _Questions(store))

    assert before is not None
    assert before.step == NextStep.DATE
    assert at_deadline is None
    assert model_fake.call_count == 0


def test_wait_until_live_release_block_keeps_item_out_of_ready(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    with time_machine.travel(NOW, tick=False):
        named = seed_item(store, "In Progress", "P1-High")
        store.as_actor("alice").close_by_hand(named, CloseReason.COMPLETED)
        rel = ReleaseInfo(
            tag="v0.250.0",
            url=f"https://github.com/{REPO}/releases/tag/v0.250.0",
            published_at=NOW - timedelta(hours=2),
            draft=False,
            prerelease=False,
            body="",
        )
        store.comment(named, released_body(rel))
        store.comment(named, live_body(rel, NOW - timedelta(hours=1)))

        number = seed_item(store, "New", "P1-High")
        proposal = _date_proposal(
            ONE_DAY_LATER,
            block=f"The release of #{named} and 24 hours of telemetry after it.",
        )
        model_fake.answer(proposal)
        refine_round(store, git_repo)

    updated = require_item(store, number)
    assert updated.status == "New"
    assert updated.job_record.get(RefineRecordKey.NEXT_STEP) == "date"
    assert updated.job_record.get("refine.wait_until") == ONE_DAY_LATER.isoformat()


def test_wait_until_refuses_naive_datetime() -> None:
    with pytest.raises(ValidationError, match="wait_until"):
        RefinementProposal.model_validate(
            {
                **READY.model_dump(),
                "wait_until": datetime(2026, 12, 8, 12, 0),
            }
        )
    with pytest.raises(ValidationError, match="wait_until"):
        RefinementProposal.model_validate(
            {
                **READY.model_dump(),
                "wait_until": "2026-12-08T12:00:00",
            }
        )


def test_wait_until_due_jobs_names_refine_at_deadline(store: InMemoryRoadmapStore) -> None:
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)
    b_hash, s_hash = body_hashes(item.body)
    store.set_marks(
        item,
        {
            RefineRecordKey.BODY_HASH: b_hash,
            RefineRecordKey.SECTION_HASH: s_hash,
            RefineRecordKey.NEXT_STEP: "date",
            RefineRecordKey.COMMENTED_AT: NOW.isoformat(),
            RefineRecordKey.WAIT_UNTIL: ONE_DAY_LATER.isoformat(),
        },
    )
    waiting = require_item(store, number)

    with time_machine.travel(ONE_DAY_LATER - timedelta(seconds=1), tick=False) as clock:
        due_before = due_jobs(DueSubject(item=waiting))
        clock.move_to(ONE_DAY_LATER)
        due_at = due_jobs(DueSubject(item=waiting))

    assert Job.REFINE not in due_before
    assert Job.REFINE in due_at


def test_a_verdict_does_not_end_the_date_wait_in_the_due_jobs(store: InMemoryRoadmapStore) -> None:
    """The round of refine keeps the date wait of an item with a verdict of the alternatives check,
    so `devops roadmap explain` must not name refine as due before the date (#11710)."""
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)
    b_hash, s_hash = body_hashes(item.body)
    store.set_marks(
        item,
        {
            RefineRecordKey.BODY_HASH: b_hash,
            RefineRecordKey.SECTION_HASH: s_hash,
            RefineRecordKey.NEXT_STEP: "date",
            RefineRecordKey.READ_AT: NOW.isoformat(),
            RefineRecordKey.RULES: CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
            RefineRecordKey.COMMENTS_SEEN: "0",
            RefineRecordKey.COMMENTED_AT: NOW.isoformat(),
            RefineRecordKey.WAIT_UNTIL: ONE_DAY_LATER.isoformat(),
            AlternativesRecordKey.VERDICT: "none",
        },
    )
    waiting = require_item(store, number)

    with time_machine.travel(NOW, tick=False) as clock:
        due_before = due_jobs(DueSubject(item=waiting))
        still_waiting = _still_waiting(store, waiting, store.comments_on, _Questions(store))
        clock.move_to(ONE_DAY_LATER)
        due_at = due_jobs(DueSubject(item=waiting))

    assert still_waiting is not None
    assert Job.REFINE not in due_before
    assert Job.REFINE in due_at


def test_wait_until_explain_prints_end_time_and_inbox_skips_person_wait(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    with time_machine.travel(NOW, tick=False):
        store.seed_file(".github/labels.yml", "labels: []\n")
        number = seed_item(store, "New", "P1-High")
        item = require_item(store, number)
        b_hash, s_hash = body_hashes(item.body)
        store.set_marks(
            item,
            {
                RefineRecordKey.BODY_HASH: b_hash,
                RefineRecordKey.SECTION_HASH: s_hash,
                RefineRecordKey.NEXT_STEP: "date",
                RefineRecordKey.READ_AT: NOW.isoformat(),
                RefineRecordKey.RULES: CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
                RefineRecordKey.COMMENTS_SEEN: "0",
                RefineRecordKey.COMMENTED_AT: NOW.isoformat(),
                RefineRecordKey.WAIT_UNTIL: ONE_DAY_LATER.isoformat(),
            },
        )
        waiting = require_item(store, number)
        explained = explain_item(
            store,
            repo=REPO,
            source=git_repo,
            number=number,
            stage_filters=parse_filters(()),
            implement_filters=parse_implement_filters(()),
        )
        rendered = render_explanation(explained)
        person_wait = refine_wait_on_person(waiting)
        inbox = read_inbox(store, repo=REPO, now=NOW, planned_limit=3, draft_days=7, wait_days=7)

    assert explained.refine.takes is False
    assert ONE_DAY_LATER.isoformat() in explained.refine.reason
    assert ONE_DAY_LATER.isoformat() in rendered
    assert person_wait is None
    assert [
        line
        for line in (*inbox.jobs, *inbox.people)
        if line.kind is InboxKind.REFINE and line.number == number
    ] == []


def test_wait_until_due_jobs_wakes_on_body_edit_or_bad_timestamp(
    store: InMemoryRoadmapStore,
) -> None:
    def _marks_for(b_hash: str, s_hash: str) -> dict[Any, Any]:
        return {
            RefineRecordKey.BODY_HASH: b_hash,
            RefineRecordKey.SECTION_HASH: s_hash,
            RefineRecordKey.NEXT_STEP: "date",
            RefineRecordKey.COMMENTED_AT: NOW.isoformat(),
            RefineRecordKey.WAIT_UNTIL: ONE_DAY_LATER.isoformat(),
        }

    overrides_list: list[dict[Any, Any]] = [
        {RefineRecordKey.BODY_HASH: "stale-hash"},
        {RefineRecordKey.WAIT_UNTIL: ""},
        {RefineRecordKey.WAIT_UNTIL: "not-a-date"},
    ]
    with time_machine.travel(NOW, tick=False):
        for overrides in overrides_list:
            number = seed_item(store, "New", "P1-High")
            item = require_item(store, number)
            b_hash, s_hash = body_hashes(item.body)
            store.set_marks(item, {**_marks_for(b_hash, s_hash), **overrides})
            assert Job.REFINE in due_jobs(DueSubject(item=require_item(store, number)))


def test_wait_until_still_waiting_wakes_on_invalid_date_rules_cited_file_or_reply(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)

    def _base(b_hash: str, s_hash: str) -> dict[Any, Any]:
        return {
            RefineRecordKey.BODY_HASH: b_hash,
            RefineRecordKey.SECTION_HASH: s_hash,
            RefineRecordKey.NEXT_STEP: "date",
            RefineRecordKey.READ_AT: NOW.isoformat(),
            RefineRecordKey.RULES: CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
            RefineRecordKey.COMMENTS_SEEN: "0",
            RefineRecordKey.COMMENTED_AT: NOW.isoformat(),
            RefineRecordKey.WAIT_UNTIL: ONE_DAY_LATER.isoformat(),
        }

    older_rules = (CONST_ROADMAP_REFINE_RULES_SINCE - timedelta(minutes=1)).isoformat()
    with time_machine.travel(NOW, tick=False) as clock:
        for overrides in (
            {RefineRecordKey.WAIT_UNTIL: ""},
            {RefineRecordKey.WAIT_UNTIL: "not-a-date"},
            {RefineRecordKey.RULES: older_rules},
        ):
            n = seed_item(store, "New", "P1-High")
            it = require_item(store, n)
            b_hash, s_hash = body_hashes(it.body)
            store.set_marks(it, {**_base(b_hash, s_hash), **overrides})
            assert (
                _still_waiting(store, require_item(store, n), store.comments_on, _Questions(store))
                is None
            )

        store.seed_commit("src/cited.py", at=NOW + timedelta(minutes=1))
        n_cited = seed_item(store, "New", "P1-High")
        it_cited = require_item(store, n_cited)
        b_hash, s_hash = body_hashes(it_cited.body)
        store.set_marks(
            it_cited, {**_base(b_hash, s_hash), RefineRecordKey.BLOCK_PATHS: "src/cited.py"}
        )
        assert (
            _still_waiting(
                store, require_item(store, n_cited), store.comments_on, _Questions(store)
            )
            is None
        )

        store.seed_file(".github/labels.yml", "labels: []\n")
        n_reply = seed_item(store, "New", "P1-High")
        model_fake.answer(_date_proposal(ONE_DAY_LATER))
        refine_round(store, git_repo)
        cached = _still_waiting(
            store, require_item(store, n_reply), store.comments_on, _Questions(store)
        )
        assert cached is not None
        assert cached.marks == {RefineRecordKey.COMMENTS_SEEN: "1"}
        clock.move_to(NOW + timedelta(minutes=5))
        store.as_actor("alice").person_comment(n_reply, "Please proceed before the date.")
        assert (
            _still_waiting(
                store, require_item(store, n_reply), store.comments_on, _Questions(store)
            )
            is None
        )
