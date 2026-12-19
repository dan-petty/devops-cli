"""Refine, implement and the runner Job leave out an item with the label `type/task` (#10722)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from devops_cli.config.constants import CONST_ROADMAP_TASK_LABEL
from devops_cli.exceptions.roadmap import RoadmapImplementError
from devops_cli.lang.en.messages import MESSAGES
from devops_cli.roadmap.implement.implement import _task_or_claimed
from devops_cli.roadmap.implement.implement_outside import require_startable
from devops_cli.roadmap.refine.refine import NextStep, apply_refine, plan_refine
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import READY, REPO, comment_bodies, require_item, seed_item

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_a_round_and_a_named_round_leave_out_a_task(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    task = seed_item(store, "New", "P1-High", labels=(CONST_ROADMAP_TASK_LABEL,), body="Task body")
    model_fake.answer(READY)
    expected = (NextStep.NONE, (MESSAGES.roadmap.refine_left_task,))
    for named in (None, task):
        plan = plan_refine(store, repo=REPO, source=git_repo, item_number=named)
        apply_refine(store, plan)
        assert {w.item.number: (w.step, w.details) for w in plan.waiting_items}[task] == expected
    assert model_fake.call_count == 0
    assert comment_bodies(store, task) == []
    assert require_item(store, task).body == "Task body"


def test_implement_leaves_out_a_task_and_the_runner_job_refuses_it(
    store: InMemoryRoadmapStore,
) -> None:
    number = seed_item(store, "Ready", "P1-High", labels=(CONST_ROADMAP_TASK_LABEL,))
    task = require_item(store, number)
    assert _task_or_claimed(task) == MESSAGES.roadmap.implement_left_task
    with pytest.raises(RoadmapImplementError, match="is a task"):
        require_startable(store, number)
