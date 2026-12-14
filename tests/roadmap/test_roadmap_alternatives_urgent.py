"""The fast lane of the alternatives check: a new P0 or P1 item is checked after its Priority
label settled, and the check of such an item makes refine due (#9817)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_FAST_LIMIT,
    CONST_ROADMAP_URGENT_PLACED_KEY,
)
from devops_cli.roadmap import run
from devops_cli.roadmap.alternatives import select_items
from devops_cli.roadmap.stores.store import ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def _item(
    store: InMemoryRoadmapStore, priority: str, *, set_minutes_ago: int | None, title: str = "Item"
) -> int:
    """An item with `priority` whose Priority label an event set `set_minutes_ago` minutes before
    `NOW`, or with no event at all."""
    number = store.seed_issue(
        title,
        body="The job needs to read every file of a directory.",
        fields={ItemField.PRIORITY: priority, ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    if set_minutes_ago is not None:
        label = "priority/" + priority.lower()
        store.seed_label_change(number, label, NOW - timedelta(minutes=set_minutes_ago))
    return number


def _fast(store: InMemoryRoadmapStore) -> list[int]:
    selection = select_items(
        store,
        item_number=None,
        limit=5,
        first_pass_limit=3,
        recheck_days=30,
        retry_days=3,
        now=NOW,
        fast=True,
    )
    return [item.number for item in selection.selected]


def test_the_fast_lane_takes_the_urgent_items_whose_priority_settled(
    store: InMemoryRoadmapStore,
) -> None:
    settled = _item(store, "P1-High", set_minutes_ago=11)
    _item(store, "P0-Critical", set_minutes_ago=2)
    _item(store, "P2-Medium", set_minutes_ago=120)

    assert _fast(store) == [settled]


def test_the_fast_lane_counts_the_last_priority_event_only(store: InMemoryRoadmapStore) -> None:
    moved = _item(store, "P1-High", set_minutes_ago=30)
    store.seed_label_change(moved, "priority/p1-high", NOW - timedelta(minutes=3))
    other_family = _item(store, "P1-High", set_minutes_ago=30)
    store.seed_label_change(other_family, "type/bug", NOW - timedelta(minutes=1))

    assert _fast(store) == [other_family]


def test_the_fast_lane_takes_an_urgent_item_with_no_priority_event(
    store: InMemoryRoadmapStore,
) -> None:
    item = _item(store, "P0-Critical", set_minutes_ago=None)

    assert _fast(store) == [item]


def test_the_fast_lane_takes_the_highest_priority_first_and_at_most_the_fast_limit(
    store: InMemoryRoadmapStore,
) -> None:
    highs = [_item(store, "P1-High", set_minutes_ago=20) for _ in range(5)]
    critical = _item(store, "P0-Critical", set_minutes_ago=20)

    assert _fast(store) == [critical, *highs[: CONST_ROADMAP_ALTERNATIVES_FAST_LIMIT - 1]]


def test_the_fast_lane_takes_no_item_that_has_a_check(store: InMemoryRoadmapStore) -> None:
    _item(store, "P1-High", set_minutes_ago=20)
    other = _item(store, "P0-Critical", set_minutes_ago=20)
    checked = store.item(other)
    assert checked is not None
    from devops_cli.roadmap.alternatives import AlternativesRecordKey

    store.set_marks(checked, {AlternativesRecordKey.CHECKED_AT: NOW.isoformat()})

    assert other not in _fast(store)


class _Plan(SimpleNamespace):
    queue: int | None = 0
    off_reason: str | None = None


def _adapter_with(monkeypatch: pytest.MonkeyPatch) -> tuple[list[dict[str, Any]], Any]:
    from devops_cli.roadmap import alternatives_submit

    calls: list[dict[str, Any]] = []

    def submit(store: Any, **kwargs: Any) -> Any:
        calls.append(kwargs)
        return SimpleNamespace(plan=_Plan(checks=[], failures=[], coverage=None))

    monkeypatch.setattr(alternatives_submit, "run_alternatives_round", submit)
    return calls, run._run_alternatives_adapter


def test_a_round_with_the_urgent_key_runs_the_fast_lane(monkeypatch: pytest.MonkeyPatch) -> None:
    calls, adapter = _adapter_with(monkeypatch)

    adapter(store=None, repo="example/roadmap", batch={CONST_ROADMAP_URGENT_PLACED_KEY: 1})
    adapter(store=None, repo="example/roadmap", batch={("poll", "", ""): 1})

    assert [call["fast"] for call in calls] == [True, False]


def test_submit_row_returns_checked_urgent_false_without_writing_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _calls, adapter = _adapter_with(monkeypatch)

    outcome = adapter(store=None, repo="example/roadmap")

    assert outcome.checked_urgent is False
