"""Tests that open dependencies exclude items from stalled checks and counts (#10259)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from devops_cli.github.metrics import get_item_age_metrics, stalled_items
from devops_cli.roadmap.dependencies import items_with_open_dependency
from devops_cli.roadmap.phase import is_stalled
from devops_cli.roadmap.stores.store import CloseReason, GitHubState, ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/app"
START = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


class _Clock:
    def __init__(self, moment: datetime) -> None:
        self._now = moment

    def __call__(self) -> datetime:
        return self._now

    def advance(self, hours: int) -> None:
        self._now += timedelta(hours=hours)


def _ready_item(store: InMemoryRoadmapStore, title: str, body: str = "") -> int:
    return store.seed_issue(
        title,
        body=body,
        labels=("type/bug", "priority/p2-medium", "effort/low"),
        fields={
            ItemField.STATUS: "Ready",
            ItemField.PRIORITY: "P2-Medium",
            ItemField.EFFORT: "Low",
        },
    )


def test_is_stalled_returns_false_with_open_dependency() -> None:
    clock = _Clock(START)
    store = InMemoryRoadmapStore(clock=clock)
    number = _ready_item(store, "Waiting item")
    clock.advance(48)
    item = store.item(number)
    assert item is not None

    assert is_stalled(item, running_units=set(), now=clock(), has_open_dependency=False) is True
    assert is_stalled(item, running_units=set(), now=clock(), has_open_dependency=True) is False


def test_open_dependency_excludes_item_from_stalled_items_and_metrics() -> None:
    clock = _Clock(START)
    store = InMemoryRoadmapStore(clock=clock)
    open_blocker = _ready_item(store, "fix(roadmap): open blocker")
    closed_blocker = _ready_item(store, "Closed blocker")
    store.close(closed_blocker, CloseReason.COMPLETED)

    real_stall = _ready_item(store, "Real stall")
    waits_number = _ready_item(
        store,
        "Waits on open number",
        body=f"### Dependencies\n- #{open_blocker}\n",
    )
    waits_title = _ready_item(
        store,
        "Waits on quoted title",
        body='### Dependencies\n- "fix(roadmap): open blocker"\n',
    )
    waits_closed = _ready_item(
        store,
        "Waits on closed blocker",
        body=f"### Dependencies\n- #{closed_blocker}\n",
    )
    clock.advance(48)

    items = list(store.items())
    blocked = items_with_open_dependency(store, items)
    assert blocked == {waits_number, waits_title}

    found = [entry.item.number for entry in stalled_items(store, REPO, clock, running_units=set())]
    assert found == [open_blocker, real_stall, waits_closed]

    _, _, phases, _ = get_item_age_metrics(store, REPO, clock, running_units=set())
    ready_phase = next(p for p in phases if p.phase == "ready")
    assert ready_phase.count == 5
    assert ready_phase.stalled_count == 3


def test_a_copy_of_an_outside_account_hides_no_stalled_item() -> None:
    """An item whose blocker closed is stalled, also when an outside account opened an issue with
    the title of the blocker (#11483)."""
    clock = _Clock(START)
    store = InMemoryRoadmapStore(clock=clock)
    title = "fix(roadmap): the blocker"
    placed = {ItemField.PRIORITY: "P2-Medium"}
    store.seed_issue(title, state=GitHubState.CLOSED, fields=placed)
    stalled = _ready_item(store, "Real stall", body=f'### Dependencies\n- "{title}"\n')
    copy = store.seed_issue(title, fields=placed, author_association="NONE", author_login="someone")
    clock.advance(48)

    assert items_with_open_dependency(store, store.items()) == set()
    found = {entry.item.number for entry in stalled_items(store, REPO, clock, running_units=set())}
    assert found - {copy} == {stalled}
