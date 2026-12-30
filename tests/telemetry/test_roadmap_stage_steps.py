"""The instrument of the steps of a stage round (#4066).

The histogram `devops_cli_roadmap_step_seconds` holds one sample for each call of a step, under
`repo`, `row`, `step` and `result`. These tests read the declaration of the instrument and the
record that an earlier release wrote.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, cast

import pytest

from devops_cli.roadmap.failure import FailureClass, StepName
from devops_cli.roadmap.stage.stage import parse_filters, select_stageable
from devops_cli.roadmap.stores.store import StageRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import STAGE_REPO, seed_stageable

if TYPE_CHECKING:
    from devops_cli.roadmap.planned import PlannedChanges

pytestmark = pytest.mark.usefixtures("keyring_store")

NOW = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    seed_stageable(store)
    return store


def test_an_old_failure_record_with_the_step_plan_loads_and_holds_the_item_as_before(
    store: InMemoryRoadmapStore,
) -> None:
    """The change adds no field to the record of the job: the step it writes is a string that the
    ledger on the volume already holds. A record of the earlier form is read, its step is a member
    of `StepName`, and the item waits for the time of its class."""
    item = store.item(1)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.FAILED_AT: NOW.isoformat(),
            StageRecordKey.FAILED_ERROR: "AIClientError",
            StageRecordKey.FAILED_STEP: "plan",
            StageRecordKey.FAILED_CLASS: FailureClass.PROVIDER.value,
        },
    )
    held = store.item(1)
    assert held is not None

    selection = select_stageable(
        store,
        filters=parse_filters(()),
        holder_of=lambda _issue, _branch: None,
        planned=cast("PlannedChanges", _no_plans()),
        item_number=None,
        limit=5,
        planned_limit=20,
        now=NOW + timedelta(minutes=1),
    )

    assert (
        StepName(held.job_record[StageRecordKey.FAILED_STEP]) is StepName.PLAN,
        [target.item.number for target in selection.selected],
    ) == (True, [])


def _no_plans() -> object:
    from devops_cli.roadmap.planned import PlannedChanges

    return PlannedChanges("main", {}, {})
