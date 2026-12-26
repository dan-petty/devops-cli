"""An item that waits for a date that refine recorded is stalled only after that date (#11685)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from devops_cli.github.metrics import get_item_age_metrics, stalled_items
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.inbox import stalled_lines
from devops_cli.roadmap.phase import is_stalled
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    Item,
    ItemField,
    RefineRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/app"
START = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
WAIT_END = START + timedelta(days=30)
STALL = timedelta(hours=24)
SECOND = timedelta(seconds=1)


class _Clock:
    def __init__(self, moment: datetime) -> None:
        self.now = moment

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> _Clock:
    return _Clock(START)


@pytest.fixture
def store(clock: _Clock) -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(clock=clock)


def _item(store: InMemoryRoadmapStore, number: int) -> Item:
    item = store.item(number)
    assert item is not None
    return item


def _seed(store: InMemoryRoadmapStore, title: str, status: str = "New") -> int:
    return store.seed_issue(
        title,
        body="The text of a person.",
        labels=("type/bug", "priority/p2-medium", "effort/low"),
        fields={
            ItemField.STATUS: status,
            ItemField.PRIORITY: "P2-Medium",
            ItemField.EFFORT: "Low",
        },
    )


def _wait(
    store: InMemoryRoadmapStore,
    number: int,
    *,
    until: str = WAIT_END.isoformat(),
    step: str = "date",
    verdict: str | None = None,
    body_hash: str | None = None,
) -> Item:
    """Record the wait that a refine round writes on item `number`."""
    item = _item(store, number)
    marks: dict[RefineRecordKey | AlternativesRecordKey, str | None] = {
        RefineRecordKey.NEXT_STEP: step,
        RefineRecordKey.WAIT_UNTIL: until,
        RefineRecordKey.BODY_HASH: body_hash or body_hashes(item.body)[0],
        RefineRecordKey.COMMENTED_AT: START.isoformat(),
    }
    if verdict is not None:
        marks[AlternativesRecordKey.VERDICT] = verdict
        marks[AlternativesRecordKey.CHECKED_AT] = START.isoformat()
    store.set_marks(item, marks)
    return _item(store, number)


def _stalled(item: Item, now: datetime) -> bool:
    return is_stalled(item, running_units=set(), now=now)


@pytest.mark.parametrize("verdict", [None, "none"])
def test_a_date_wait_is_stalled_one_stall_time_after_its_end(
    store: InMemoryRoadmapStore, verdict: str | None
) -> None:
    """The check of the alternatives job comes before refine, so most date waits have a verdict."""
    item = _wait(store, _seed(store, "Waits for a date"), verdict=verdict)

    assert not _stalled(item, START + timedelta(days=2))
    assert not _stalled(item, WAIT_END)
    assert not _stalled(item, WAIT_END + STALL)
    assert _stalled(item, WAIT_END + STALL + SECOND)


def _edited(store: InMemoryRoadmapStore) -> Item:
    return _wait(store, _seed(store, "Edited after the wait"), body_hash="0" * 64)


def _bad_time(store: InMemoryRoadmapStore) -> Item:
    return _wait(store, _seed(store, "No time"), until="next year")


def _other_step(store: InMemoryRoadmapStore) -> Item:
    return _wait(store, _seed(store, "Old date of an earlier round"), step="alternatives")


def _agent_step(store: InMemoryRoadmapStore) -> Item:
    """No date ends the wait for a command of an agent, so the item keeps its stall check."""
    item = _wait(store, _seed(store, "Waits for an agent"), step="agent")
    store.set_marks(
        item,
        {
            RefineRecordKey.AGENT_COMMAND: "devops roadmap inbox",
            RefineRecordKey.AGENT_LATEST_START: WAIT_END.date().isoformat(),
        },
    )
    return _item(store, item.number)


def _ready(store: InMemoryRoadmapStore) -> Item:
    """A person set the item Ready: the stage job takes it, and the wait of refine is over."""
    return _wait(store, _seed(store, "Ready", status="Ready"))


@pytest.mark.parametrize("make", [_edited, _bad_time, _other_step, _agent_step, _ready])
def test_an_item_with_no_date_wait_in_force_keeps_its_stall_check(
    store: InMemoryRoadmapStore, make: Callable[[InMemoryRoadmapStore], Item]
) -> None:
    item = make(store)

    assert not _stalled(item, START + STALL)
    assert _stalled(item, START + STALL + SECOND)


def test_the_metric_the_list_and_the_inbox_leave_out_a_date_wait(
    store: InMemoryRoadmapStore, clock: _Clock
) -> None:
    waiting = _seed(store, "Waits for a date")
    _wait(store, waiting)
    left_alone = _seed(store, "No job takes it")

    def counts() -> tuple[int, int]:
        _, _, phases, _ = get_item_age_metrics(store, REPO, clock, running_units=set())
        return sum(p.stalled_count for p in phases), sum(p.parked_count for p in phases)

    def listed() -> list[int]:
        found = stalled_items(store, REPO, clock, running_units=set())
        return [line.number for line in stalled_lines(found, REPO) if line.number is not None]

    clock.now = START + timedelta(days=2)
    assert (counts(), listed()) == ((1, 0), [left_alone])

    clock.now = WAIT_END + STALL + SECOND
    assert (counts(), sorted(listed())) == ((2, 0), [waiting, left_alone])
