"""The useful share of the `resolve` row and the `split` row (#8307).

Both rows count each measured item once in `devops_cli_roadmap_row_useful_total`, 7 days after the
row acted, through one helper and one 7-day window.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from devops_cli.config.constants import CONST_ROADMAP_USEFUL_DAYS
from devops_cli.roadmap.resolve_measure import UsefulRow, measure_useful
from devops_cli.roadmap.split.split import run_split
from devops_cli.roadmap.stores.store import (
    CloseReason,
    ResolveRecordKey,
    SplitRecordKey,
)
from devops_cli.telemetry.instruments import INSTRUMENTS, ROADMAP_ROW_USEFUL_TOTAL
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.fakes.otlp import FakeCollector

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/roadmap"
NOW = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
COUNTER = "devops_cli_roadmap_row_useful_total"


class _Clock:
    """A store clock that a test moves, so a change gets the time of its step."""

    def __init__(self, at: datetime) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at


def _store() -> tuple[InMemoryRoadmapStore, _Clock]:
    clock = _Clock(NOW)
    return InMemoryRoadmapStore(repo=REPO, clock=clock), clock


def _part(store: InMemoryRoadmapStore) -> int:
    return store.seed_issue("feat(cli): one part", labels=("priority/p2-medium",))


def _split_item(store: InMemoryRoadmapStore, *, filed_days_ago: int, parts: list[int]) -> int:
    """A stalled item that the split row filed `filed_days_ago` days before `NOW`."""
    number = store.seed_issue("feat(cli): split me", labels=("status/new", "priority/p2-medium"))
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            SplitRecordKey.PARTS: json.dumps(
                [{"index": idx, "number": part} for idx, part in enumerate(parts)]
            ),
            SplitRecordKey.FILED_AT: (NOW - timedelta(days=filed_days_ago)).isoformat(),
        },
    )
    return number


def _mark(
    store: InMemoryRoadmapStore, number: int, key: SplitRecordKey | ResolveRecordKey
) -> str | None:
    item = store.item(number)
    assert item is not None
    return item.job_record.get(key)


def _row_points(otlp: FakeCollector, row: str) -> list[tuple[dict[str, str], float]]:
    """The points of `row` that count an item: each point but the zero that starts a series."""
    return [
        (attributes, value)
        for attributes, value in otlp.points(COUNTER)
        if attributes.get("row") == row and value != 0
    ]


def _started(otlp: FakeCollector) -> set[tuple[str, str]]:
    """The `row` and `useful` of each series that a zero point started."""
    return {
        (attributes["row"], attributes["useful"])
        for attributes, value in otlp.points(COUNTER)
        if value == 0
    }


def _counted(otlp: FakeCollector) -> list[tuple[dict[str, str], float]]:
    return [point for point in otlp.points(COUNTER) if point[1] != 0]


def _zero_series(row: str) -> set[tuple[str, str]]:
    return {(row, "true"), (row, "false")}


def test_the_registry_declares_the_row_useful_counter_and_not_the_resolve_one() -> None:
    by_name = {instrument.name: instrument for instrument in INSTRUMENTS}

    assert by_name[COUNTER] is ROADMAP_ROW_USEFUL_TOTAL
    assert ROADMAP_ROW_USEFUL_TOTAL.kind.value == "counter"
    assert ROADMAP_ROW_USEFUL_TOTAL.unit == "1"
    assert "devops_cli_roadmap_resolve_useful_total" not in by_name


@pytest.mark.parametrize("write", [True, False], ids=["live", "plan"])
@pytest.mark.parametrize("row", list(UsefulRow))
def test_a_row_run_with_no_due_item_starts_both_series_at_zero(
    otlp: FakeCollector, row: UsefulRow, write: bool
) -> None:
    """The alert rules and pint read the series before a row counts its first item, and the rows
    run in plan mode until a person sets `on` (#10049)."""
    store, _ = _store()

    assert measure_useful(store, now=NOW, write=write, row=row) is None

    assert _started(otlp) == _zero_series(row.value)
    assert _counted(otlp) == []


def test_a_plan_measure_of_a_due_item_counts_nothing(otlp: FakeCollector) -> None:
    store, _ = _store()
    number = store.seed_issue("feat(cli): answered", labels=("status/new", "priority/p2-medium"))
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {ResolveRecordKey.ANSWERED_AT: (NOW - timedelta(days=7)).isoformat()})

    assert measure_useful(store, now=NOW, write=False) == 0.0

    assert _mark(store, number, ResolveRecordKey.USEFUL) is None
    assert _started(otlp) == _zero_series("resolve")
    assert _counted(otlp) == []


def test_a_due_answered_item_gets_one_resolve_count(otlp: FakeCollector) -> None:
    store, _ = _store()
    number = store.seed_issue("feat(cli): answered", labels=("status/new", "priority/p2-medium"))
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {ResolveRecordKey.ANSWERED_AT: (NOW - timedelta(days=7)).isoformat()})

    share = measure_useful(store, now=NOW, write=True)

    assert share == 0.0
    assert _mark(store, number, ResolveRecordKey.USEFUL) == "false"
    assert _row_points(otlp, "resolve") == [({"row": "resolve", "useful": "false"}, 1.0)]
    assert _started(otlp) == _zero_series("resolve")


def test_a_part_that_gets_status_ready_after_two_days_makes_the_split_item_useful(
    otlp: FakeCollector,
) -> None:
    store, clock = _store()
    part = _part(store)
    number = _split_item(store, filed_days_ago=7, parts=[part])
    clock.at = NOW - timedelta(days=5)
    store.label_issue(part, "status/ready")

    share = measure_useful(store, now=NOW, write=True, row=UsefulRow.SPLIT)

    assert share == 1.0
    assert _mark(store, number, SplitRecordKey.USEFUL) == "true"
    assert _row_points(otlp, "split") == [({"row": "split", "useful": "true"}, 1.0)]


def test_a_part_that_closes_after_three_days_makes_the_split_item_useful(
    otlp: FakeCollector,
) -> None:
    store, clock = _store()
    part = _part(store)
    number = _split_item(store, filed_days_ago=7, parts=[part])
    clock.at = NOW - timedelta(days=4)
    store.close(part, CloseReason.NOT_PLANNED)

    measure_useful(store, now=NOW, write=True, row=UsefulRow.SPLIT)

    assert _mark(store, number, SplitRecordKey.USEFUL) == "true"
    assert _row_points(otlp, "split") == [({"row": "split", "useful": "true"}, 1.0)]


def test_parts_with_only_their_first_new_label_make_the_split_item_not_useful(
    otlp: FakeCollector,
) -> None:
    store, clock = _store()
    parts = [_part(store), _part(store)]
    number = _split_item(store, filed_days_ago=7, parts=parts)
    clock.at = NOW - timedelta(days=7) + timedelta(minutes=1)
    for part in parts:
        store.label_issue(part, "status/new")

    share = measure_useful(store, now=NOW, write=True, row=UsefulRow.SPLIT)

    assert share == 0.0
    assert _mark(store, number, SplitRecordKey.USEFUL) == "false"
    assert _row_points(otlp, "split") == [({"row": "split", "useful": "false"}, 1.0)]


def test_a_move_of_the_stalled_item_itself_does_not_make_it_useful() -> None:
    store, clock = _store()
    part = _part(store)
    number = _split_item(store, filed_days_ago=7, parts=[part])
    clock.at = NOW - timedelta(days=5)
    store.label_issue(number, "status/ready")

    measure_useful(store, now=NOW, write=True, row=UsefulRow.SPLIT)

    assert _mark(store, number, SplitRecordKey.USEFUL) == "false"


def test_a_part_move_after_the_window_does_not_count() -> None:
    store, clock = _store()
    part = _part(store)
    number = _split_item(store, filed_days_ago=9, parts=[part])
    clock.at = NOW - timedelta(days=1)
    store.label_issue(part, "status/ready")

    measure_useful(store, now=NOW, write=True, row=UsefulRow.SPLIT)

    assert _mark(store, number, SplitRecordKey.USEFUL) == "false"


def test_a_split_item_six_days_old_gets_no_mark_and_no_count(otlp: FakeCollector) -> None:
    store, clock = _store()
    part = _part(store)
    number = _split_item(store, filed_days_ago=6, parts=[part])
    clock.at = NOW - timedelta(days=5)
    store.label_issue(part, "status/ready")

    share = measure_useful(store, now=NOW, write=True, row=UsefulRow.SPLIT)

    assert share is None
    assert _mark(store, number, SplitRecordKey.USEFUL) is None
    assert _row_points(otlp, "split") == []


def test_a_marked_split_item_is_not_counted_again(otlp: FakeCollector) -> None:
    store, clock = _store()
    part = _part(store)
    _split_item(store, filed_days_ago=7, parts=[part])
    clock.at = NOW - timedelta(days=5)
    store.label_issue(part, "status/ready")

    measure_useful(store, now=NOW, write=True, row=UsefulRow.SPLIT)
    measure_useful(store, now=NOW, write=True, row=UsefulRow.SPLIT)

    assert _row_points(otlp, "split") == [({"row": "split", "useful": "true"}, 1.0)]


def test_the_split_measure_leaves_an_answered_item_to_the_resolve_measure(
    otlp: FakeCollector,
) -> None:
    store, _ = _store()
    number = store.seed_issue("feat(cli): answered", labels=("status/new", "priority/p2-medium"))
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {ResolveRecordKey.ANSWERED_AT: (NOW - timedelta(days=9)).isoformat()})

    assert measure_useful(store, now=NOW, write=True, row=UsefulRow.SPLIT) is None
    assert _mark(store, number, ResolveRecordKey.USEFUL) is None
    assert _counted(otlp) == []


def test_the_split_row_with_plan_writes_no_mark_and_counts_nothing(
    otlp: FakeCollector, tmp_path: Path
) -> None:
    store, clock = _store()
    part = _part(store)
    number = _split_item(store, filed_days_ago=7, parts=[part])
    clock.at = NOW - timedelta(days=5)
    store.label_issue(part, "status/ready")

    run_split(store, repo=REPO, source=tmp_path, plan_only=True, now=NOW)

    assert _mark(store, number, SplitRecordKey.USEFUL) is None
    assert _counted(otlp) == []
    assert _started(otlp) == _zero_series("split")


def test_the_split_row_with_writes_marks_a_due_split_item(
    otlp: FakeCollector, tmp_path: Path
) -> None:
    store, clock = _store()
    part = _part(store)
    number = _split_item(store, filed_days_ago=7, parts=[part])
    clock.at = NOW - timedelta(days=5)
    store.label_issue(part, "status/ready")

    run_split(store, repo=REPO, source=tmp_path, plan_only=False, now=NOW)

    assert _mark(store, number, SplitRecordKey.USEFUL) == "true"
    assert _row_points(otlp, "split") == [({"row": "split", "useful": "true"}, 1.0)]


def test_the_split_row_calls_the_shared_measure_with_its_row(tmp_path: Path) -> None:
    store, _ = _store()

    with patch("devops_cli.roadmap.split.split.measure_useful") as shared:
        run_split(store, repo=REPO, source=tmp_path, plan_only=False, now=NOW)

    shared.assert_called_once_with(store, row=UsefulRow.SPLIT, now=NOW, write=True)


def test_the_two_rows_share_the_seven_day_window() -> None:
    assert timedelta(days=CONST_ROADMAP_USEFUL_DAYS) == timedelta(days=7)
