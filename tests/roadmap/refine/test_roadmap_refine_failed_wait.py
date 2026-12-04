"""The step `failed`: a round that records a job failure writes the version of its rules, and a
`failed` step that older rules set gets one new round (#8185).

A round at the limit of tries records `failed`, and a body edit used to be the only end of that
wait. A release that ends the cause of the failure then left the item failed. The rule of #4795
gives one new round to a wait that older rules set, and this step joins it: the new round counts
its tries from 1, so the item gets the limit of tries again under the present rules.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake
import pytest

from devops_cli.config import constants
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.refine.refine import (
    NextStep,
    RefinementProposal,
    RefinePlan,
    apply_refine,
    plan_refine,
)
from devops_cli.roadmap.stores.store import RefineRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_refine import (
    CRITERION,
    READY,
    REPO,
    require_item,
    seed_item,
    seed_with_body,
)

pytestmark = pytest.mark.usefixtures("keyring_store")

_FAILURE = "The reply of the model failed the form check: acceptance_criteria[0].then."


def _failed_form_check() -> RefinementProposal:
    """A proposal whose one acceptance criterion holds an empty `then`: the form check
    `acceptance_criteria` fails, which is a job failure (#3632)."""
    return READY.model_copy(
        update={"acceptance_criteria": [CRITERION.model_copy(update={"then": ""})]}
    )


def _seed_failed(store: InMemoryRoadmapStore, *, rules: str | None = None) -> int:
    """A New item whose last round failed the form check 3 times on its unchanged body, as the
    rules of the round before `CONST_ROADMAP_REFINE_RULES_SINCE` left it. Its record holds `rules`
    as the version of the rules, or no version, as a round before the version was recorded."""
    number = seed_item(store, "New", "P1-High")
    item = require_item(store, number)
    body_hash, section_hash = body_hashes(item.body)
    marks = {
        RefineRecordKey.BODY_HASH: body_hash,
        RefineRecordKey.SECTION_HASH: section_hash,
        RefineRecordKey.NEXT_STEP: NextStep.FAILED.value,
        RefineRecordKey.TRIES: str(constants.CONST_ROADMAP_REFINE_MAX_TRIES),
        RefineRecordKey.FAILED_CHECK: "acceptance_criteria",
        RefineRecordKey.FAILURE: _FAILURE,
    }
    if rules is not None:
        marks[RefineRecordKey.RULES] = rules
    store.set_marks(item, marks)
    return number


def _round(store: InMemoryRoadmapStore, source: Path) -> RefinePlan:
    """One round of `devops roadmap refine --confirm`, planned and then applied."""
    plan = plan_refine(store, repo=REPO, source=source)
    apply_refine(store, plan)
    return plan


def test_a_failed_round_records_the_rules_version(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A round that writes no proposal records the version of its rules too, so a later release
    that ends the cause of the failure can end the wait of the item (#8185)."""
    store.seed_visibility(is_private=True)
    number = seed_with_body(store, "Body")
    model_fake.answer(_failed_form_check())

    _round(store, git_repo)

    record = require_item(store, number).job_record
    assert (record.get(RefineRecordKey.FAILED_CHECK), record.get(RefineRecordKey.RULES)) == (
        "acceptance_criteria",
        constants.CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
    )


def test_a_failed_wait_of_older_rules_gets_one_new_round(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A `failed` record with no version comes from a round of older rules, so the item gets one
    new round with no body edit, and the round records the present version (#8185)."""
    store.seed_visibility(is_private=True)
    number = _seed_failed(store)
    model_fake.answer(READY)

    plan = _round(store, git_repo)

    record = require_item(store, number).job_record
    assert (
        [r.item.number for r in plan.refined_items],
        record.get(RefineRecordKey.NEXT_STEP),
        record.get(RefineRecordKey.RULES),
    ) == (
        [number],
        NextStep.READY.value,
        constants.CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
    )


def test_a_failed_wait_of_the_present_rules_keeps_waiting_for_a_body_edit(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A `failed` record that holds the present version comes from the present rules, so the item
    waits for a body edit and the round sends no model request (#8185)."""
    store.seed_visibility(is_private=True)
    number = _seed_failed(store, rules=constants.CONST_ROADMAP_REFINE_RULES_SINCE.isoformat())
    calls = model_fake.call_count

    plan = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        [(w.item.number, w.step) for w in plan.waiting_items],
        plan.refined_items,
        model_fake.call_count - calls,
    ) == ([(number, NextStep.FAILED)], [], 0)


def test_the_new_round_counts_its_tries_from_one_and_fails_again_at_the_limit(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The new round of a failed item counts its tries from 1, so 3 new failures set `failed`
    with the present version and the item gets no fourth round (#8185)."""
    store.seed_visibility(is_private=True)
    number = _seed_failed(store)
    model_fake.answer(_failed_form_check())

    rounds = []
    for _ in range(constants.CONST_ROADMAP_REFINE_MAX_TRIES):
        _round(store, git_repo)
        record = require_item(store, number).job_record
        rounds.append((record.get(RefineRecordKey.NEXT_STEP), record.get(RefineRecordKey.TRIES)))
    calls = model_fake.call_count
    after_limit = plan_refine(store, repo=REPO, source=git_repo)
    record = require_item(store, number).job_record

    assert (
        rounds,
        record.get(RefineRecordKey.RULES),
        after_limit.refined_items,
        [(w.item.number, w.step) for w in after_limit.waiting_items],
        model_fake.call_count - calls,
    ) == (
        [
            (NextStep.RETRY.value, "1"),
            (NextStep.RETRY.value, "2"),
            (NextStep.FAILED.value, "3"),
        ],
        constants.CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
        [],
        [(number, NextStep.FAILED)],
        0,
    )


def test_the_rules_time_is_later_than_the_last_rule_change() -> None:
    """The rule of the step `failed` holds from a time after the release that ended the cause of the
    failure of the form check `acceptance_criteria` (2026-11-29 18:43Z, #7810) and after the rule of
    #8248, so each item that older rules left failed gets one round (#8185)."""
    assert constants.CONST_ROADMAP_REFINE_RULES_SINCE > datetime(2026, 11, 29, 18, 43, tzinfo=UTC)
    assert constants.CONST_ROADMAP_REFINE_RULES_SINCE > datetime(2026, 12, 3, 16, 0, tzinfo=UTC)


def test_the_guide_states_that_a_failed_step_of_older_rules_gets_one_new_round() -> None:
    """The section on a job failure of `docs/roadmap/refine.md` names the end of the wait of the
    step `failed` that older rules set (#8185)."""
    text = (REPO_ROOT / "docs" / "roadmap" / "refine.md").read_text(encoding="utf-8")
    section = text.split("## Job failures", 1)[1].split("\n## ", 1)[0]

    assert "a `failed` step that older rules set gets one new round" in section
