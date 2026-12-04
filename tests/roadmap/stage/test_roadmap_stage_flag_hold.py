"""The stage job holds an item that intake flagged as fixed before, for 7 days (#5509)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from devops_cli.roadmap.intake.intake_flag import DuplicateFlag
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.stage.stage import parse_filters, select_stageable
from devops_cli.roadmap.stage.stage_left_out import LeftOutKind
from devops_cli.roadmap.stores.store import IntakeRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import STAGE_REPO, seed_stageable

pytestmark = pytest.mark.usefixtures("keyring_store")

NOW = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)
NO_PLANS = PlannedChanges("main", {}, {})


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


def _flag(store: InMemoryRoadmapStore, number: int, *, ago: timedelta) -> None:
    """Record the flag of item `number` as intake does, `ago` before `NOW`."""
    item = store.item(number)
    assert item is not None
    flag = DuplicateFlag(number=99, time=NOW - ago)
    store.set_marks(item, {IntakeRecordKey.DUPLICATE_OF: flag.encoded()})


def _round(store: InMemoryRoadmapStore, *, item: int | None = None) -> tuple[list[int], dict]:
    selection = select_stageable(
        store,
        filters=parse_filters(()),
        holder_of=lambda _issue, _branch: None,
        planned=NO_PLANS,
        item_number=item,
        limit=5,
        planned_limit=20,
        now=NOW,
    )
    return (
        [target.item.number for target in selection.selected],
        {left.number: left.kind for left in selection.left_out},
    )


def test_an_item_flagged_less_than_7_days_ago_is_left_out(store: InMemoryRoadmapStore) -> None:
    number = seed_stageable(store)
    _flag(store, number, ago=timedelta(days=6, hours=23))

    assert _round(store) == ([], {number: LeftOutKind.FLAGGED})


def test_an_item_flagged_7_days_ago_is_staged(store: InMemoryRoadmapStore) -> None:
    number = seed_stageable(store)
    _flag(store, number, ago=timedelta(days=7))

    assert _round(store) == ([number], {})


def test_a_person_who_names_the_item_overrules_the_hold(store: InMemoryRoadmapStore) -> None:
    number = seed_stageable(store)
    _flag(store, number, ago=timedelta(days=1))

    assert _round(store, item=number) == ([number], {})
