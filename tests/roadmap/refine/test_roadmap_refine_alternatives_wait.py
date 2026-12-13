"""A refine round starts with a wait for the alternatives check (#9646): an item with no recorded
check, in a repository where the check is on, gets the step `alternatives` and no model call.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from devops_cli.roadmap.refine.refine import (
    NextStep,
    RefinementProposal,
    alternatives_wait,
    plan_refine,
)
from devops_cli.roadmap.stores.store import AlternativesRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    QUESTION,
    READY,
    REPO,
    comment_bodies,
    record_alternatives_check,
    refine_round,
    require_item,
    seed_item,
)

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")

_WAIT = "Next step: the alternatives check records a verdict."


def test_no_recorded_check_waits_when_the_check_is_on(store: InMemoryRoadmapStore) -> None:
    """The pure rule: the check is on and the item holds none, so the result is the wait."""
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)

    result = alternatives_wait(item, item.body, on=True)

    assert result is not None
    assert (result.next_step, result.is_ready, result.new_body) == (
        NextStep.ALTERNATIVES,
        False,
        item.body,
    )


def test_a_recorded_check_does_not_wait(store: InMemoryRoadmapStore) -> None:
    """A check that the job recorded in the body and in the job record ends the wait."""
    number = seed_item(store, "New", "P1-High")
    record_alternatives_check(store, number, "none")
    item = require_item(store, number)

    assert alternatives_wait(item, item.body, on=True) is None


def test_a_repository_with_the_check_off_does_not_wait(store: InMemoryRoadmapStore) -> None:
    """The check is off for a private repository, so no check ever comes and the item must not
    wait for one."""
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)

    assert alternatives_wait(item, item.body, on=False) is None


@pytest.mark.parametrize("proposal", [READY, QUESTION], ids=["ready", "open-question"])
def test_the_first_round_makes_no_model_call(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, proposal: RefinementProposal
) -> None:
    """No proposal is asked for: the round writes the wait comment and the record, and the next
    round selects no item. The model has an answer ready, and no call reaches it."""
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(proposal)

    plan = refine_round(store, git_repo)
    again = plan_refine(store, repo=REPO, source=git_repo)

    assert model_fake.call_count == 0
    assert [(r.item.number, r.next_step) for r in plan.refined_items] == [
        (number, NextStep.ALTERNATIVES)
    ]
    assert _WAIT in " ".join(comment_bodies(store, number))
    assert (again.refined_items, [(w.item.number, w.step) for w in again.waiting_items]) == (
        [],
        [(number, NextStep.ALTERNATIVES)],
    )


def test_a_second_run_on_the_same_wait_adds_no_comment(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A run that reads the item while the record holds the wait posts no second comment."""
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(READY)
    item = require_item(store, number)
    first = alternatives_wait(item, item.body, on=True)
    refine_round(store, git_repo)
    item = require_item(store, number)

    second = alternatives_wait(item, item.body, on=True)

    assert first is not None
    assert first.reason_comment is not None
    assert second is not None
    assert (second.reason_comment, second.repeated) == (None, True)


def test_a_failed_check_wait_ends_when_the_check_records_a_verdict(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A check that failed leaves no verdict, only `alternatives.failed_at`, and the job takes the
    item again after `retry_days`. The wait holds until a verdict exists and then ends: the next
    round proposes with the model and sets the item Ready."""
    number = seed_item(store, "New", "P1-High")
    store.set_marks(
        require_item(store, number),
        {AlternativesRecordKey.FAILED_AT: datetime.now(UTC).isoformat()},
    )
    model_fake.answer(READY)

    refine_round(store, git_repo)
    waiting = plan_refine(store, repo=REPO, source=git_repo)
    record_alternatives_check(store, number, "none")
    refine_round(store, git_repo)

    assert [(w.item.number, w.step) for w in waiting.waiting_items] == [
        (number, NextStep.ALTERNATIVES)
    ]
    assert (model_fake.call_count > 0, require_item(store, number).status) == (True, "Ready")


def test_a_repository_with_the_check_off_still_refines_at_once(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The check is off for a private repository, so the first round asks the model."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(READY)

    refine_round(store, git_repo)

    assert (model_fake.call_count > 0, require_item(store, number).status) == (True, "Ready")
