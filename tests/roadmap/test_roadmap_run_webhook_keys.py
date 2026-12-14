"""The rows that each webhook key makes due, and the wake of the model lane after a scoped
update (#4412, #4414)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_URGENT_CHECKED_KEY,
    CONST_ROADMAP_URGENT_PLACED_KEY,
)
from devops_cli.roadmap.run import (
    DEFAULT_DUE_TABLE,
    JobOutcome,
    build_stub_table,
    run_due_jobs,
    scoped_update_wakes_lanes,
)
from devops_cli.server.service import TriggerBatch
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_run import (
    NOW,
    poll_round,
    recorded,
    stamp_successes,
    webhook_delivery,
)

pytestmark = pytest.mark.usefixtures("keyring_store")

_ROWS = tuple(row.name for row in DEFAULT_DUE_TABLE)


@pytest.mark.parametrize(
    ("action", "due"),
    [
        ("edited", {"refine", "retitle"}),
        ("labeled", {"refine", "stage", "implement", "inherit"}),
        ("unlabeled", {"refine", "stage", "implement", "inherit"}),
        ("closed", {"stage", "implement", "cleanup"}),
        ("assigned", set()),
    ],
)
def test_an_issues_key_makes_due_only_the_rows_that_declare_it(
    action: str, due: set[str], roadmap_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """With every row fresh by its interval, a delivery of `issues` with `action` makes due the
    rows that declare its key, and no other row (#4412)."""
    stamp_successes(tmp_path, **{name: NOW for name in _ROWS})
    ran: list[str] = []
    stubs = {name: recorded(ran, name) for name in _ROWS}
    result = poll_round(
        roadmap_store,
        tmp_path,
        table=build_stub_table(stubs),
        batch={("webhook", "issues", action): 1},
    )
    assert (set(result), set(ran)) == (due, due)


def test_a_closed_plan_pull_request_makes_the_stage_implement_and_cleanup_rows_due(
    roadmap_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """With every row fresh by its interval, a closed plan pull request makes the `stage`,
    `implement` and `cleanup` rows due, and no other row (#4414, #5026)."""
    stamp_successes(tmp_path, **{name: NOW for name in _ROWS})
    ran: list[str] = []
    stubs = {name: recorded(ran, name) for name in _ROWS}
    result = poll_round(
        roadmap_store,
        tmp_path,
        table=build_stub_table(stubs),
        batch={("webhook", "pull_request", "closed"): 1},
    )
    assert (set(result), set(ran)) == (
        {"stage", "implement", "cleanup"},
        {"stage", "implement", "cleanup"},
    )


@pytest.mark.parametrize(
    ("action", "wakes"),
    [("edited", True), ("opened", False), ("reopened", False), ("labeled", False)],
)
def test_a_scoped_update_wakes_the_other_lanes_for_an_edit_only(action: str, wakes: bool) -> None:
    """An edit of an Item wakes the other lanes with its key. A placement of a P0 or a P1 item
    wakes the alternatives lane with an internal key and after a delay, not with this key
    (#4412, #5553, #9817)."""
    assert scoped_update_wakes_lanes(webhook_delivery(action, 7)) is wakes


def test_a_closed_plan_pull_request_wakes_the_lanes_of_its_rows() -> None:
    """A closed plan pull request wakes the lanes of the rows that it makes due, with no edit; a
    closed issue wakes no other lane (#4414)."""
    assert scoped_update_wakes_lanes(webhook_delivery("closed", 42, event="pull_request")) is True
    assert scoped_update_wakes_lanes(webhook_delivery("closed", 42)) is False


def test_stale_refine_due_stamp_in_schedule_does_not_make_refine_due(
    roadmap_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """A leftover `refine_due` entry in `schedule.json` does not trigger `refine` ahead of its
    interval once due marks are removed (#4565, ADR 0049)."""
    stamp_successes(
        tmp_path,
        **{
            **{name: NOW for name in _ROWS},
            "refine": NOW - timedelta(minutes=5),
            "refine_due": NOW,
        },
    )
    ran: list[str] = []
    result = poll_round(
        roadmap_store,
        tmp_path,
        table=build_stub_table({name: recorded(ran, name) for name in _ROWS}),
        batch={("webhook", "issues", "assigned"): 1},
    )
    assert (set(result), set(ran)) == (set(), set())


def test_run_due_jobs_processes_trigger_batch_subjects_before_poll_rows(
    roadmap_store: InMemoryRoadmapStore, tmp_path: Path, clock: ClockFake
) -> None:
    """When a `TriggerBatch` carries subjects, `run_due_jobs` runs the triggered row with those
    subjects before normal poll-interval rows ahead of the next poll interval (#5555)."""
    stamp_successes(tmp_path, stage=NOW)
    seen: list[tuple[str, tuple[int, ...]]] = []

    def record_stage(**kwargs: Any) -> JobOutcome:
        seen.append(("stage", tuple(kwargs.get("subjects", ()))))
        return JobOutcome()

    def record_metrics(**kwargs: Any) -> JobOutcome:
        seen.append(("metrics", tuple(kwargs.get("subjects", ()))))
        return JobOutcome()

    start = clock.monotonic()
    clock.shift(timedelta(seconds=5))
    batch = TriggerBatch(
        repo="example/roadmap",
        counts={("webhook", "issues", "labeled"): 1},
        first_at=NOW,
        last_at=NOW,
        subjects=frozenset({42}),
    )
    table = build_stub_table({"metrics": record_metrics, "stage": record_stage})
    run_due_jobs(
        "example/roadmap",
        roadmap_store,
        batch=batch,
        table=tuple(row for row in table if row.name in {"metrics", "stage"}),
        data_dir=tmp_path,
        now=NOW,
    )

    assert (seen, clock.monotonic() - start < 300.0) == (
        [("stage", (42,)), ("metrics", (42,))],
        True,
    )


def test_an_urgent_placement_makes_due_the_alternatives_row_only(
    roadmap_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """The internal key of a placement of a P0 or a P1 item makes the alternatives row due with
    every row fresh by its interval, and no other row (#9817)."""
    stamp_successes(tmp_path, **{name: NOW for name in _ROWS})
    ran: list[str] = []
    result = poll_round(
        roadmap_store,
        tmp_path,
        table=build_stub_table({name: recorded(ran, name) for name in _ROWS}),
        batch={CONST_ROADMAP_URGENT_PLACED_KEY: 1},
    )
    assert (set(result), set(ran)) == ({"alternatives"}, {"alternatives"})


def test_an_urgent_check_makes_due_the_refine_row_only(
    roadmap_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """The internal key of the check of a P0 or a P1 item makes the refine row due with every
    row fresh by its interval, and no other row (#9817)."""
    stamp_successes(tmp_path, **{name: NOW for name in _ROWS})
    ran: list[str] = []
    result = poll_round(
        roadmap_store,
        tmp_path,
        table=build_stub_table({name: recorded(ran, name) for name in _ROWS}),
        batch={CONST_ROADMAP_URGENT_CHECKED_KEY: 1},
    )
    assert (set(result), set(ran)) == ({"refine"}, {"refine"})


@pytest.mark.parametrize("action", ["opened", "reopened"])
def test_a_plain_opened_delivery_makes_no_model_row_due(
    action: str, roadmap_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """No GitHub action makes the alternatives row due, and `opened` does not make refine due: a
    new item waits for its placement (#9817)."""
    stamp_successes(tmp_path, **{name: NOW for name in _ROWS})
    ran: list[str] = []
    result = poll_round(
        roadmap_store,
        tmp_path,
        table=build_stub_table({name: recorded(ran, name) for name in _ROWS}),
        batch={("webhook", "issues", action): 1},
    )
    assert (set(result) & {"refine", "alternatives"}, set(ran) & {"refine", "alternatives"}) == (
        set(),
        set(),
    )
