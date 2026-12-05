"""The rows that each webhook key makes due, and the wake of the model lane after a scoped
update (#4412, #4414)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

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
    TWENTY_MINUTES_AGO,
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
    ("action", "outcome", "wakes"),
    [
        ("edited", None, True),
        ("edited", JobOutcome(), True),
        ("opened", JobOutcome(placed_critical_or_p0=True), True),
        ("reopened", JobOutcome(placed_critical_or_p0=True), True),
        ("opened", JobOutcome(), False),
        ("opened", None, False),
    ],
)
def test_a_scoped_update_wakes_the_other_lanes_for_an_edit_or_a_critical_placement(
    action: str, outcome: JobOutcome | None, wakes: bool
) -> None:
    """An edit of an Item, and a placement of a critical fix or a P0 item, wake the other lanes;
    another scoped update does not (#4412, #5553)."""
    assert scoped_update_wakes_lanes(webhook_delivery(action, 7), outcome) is wakes


def test_a_closed_plan_pull_request_wakes_the_lanes_of_its_rows() -> None:
    """A closed plan pull request wakes the lanes of the rows that it makes due, with no
    placement of a critical fix and with no edit; a closed issue wakes no other lane
    (#4414)."""
    assert (
        scoped_update_wakes_lanes(webhook_delivery("closed", 42, event="pull_request"), None)
        is True
    )
    assert (
        scoped_update_wakes_lanes(
            webhook_delivery("closed", 42, event="pull_request"), JobOutcome()
        )
        is True
    )
    assert scoped_update_wakes_lanes(webhook_delivery("closed", 42), None) is False


def test_a_critical_placement_stamps_refine_due_and_the_model_lane_round_runs_refine(
    roadmap_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """With `refine_due` stamped after refine's last success, a round that a webhook that no row declares
    starts runs `refine` before its interval (#4412)."""
    stamp_successes(
        tmp_path,
        **{**{name: NOW for name in _ROWS}, "refine": TWENTY_MINUTES_AGO, "refine_due": NOW},
    )
    ran: list[str] = []
    result = poll_round(
        roadmap_store,
        tmp_path,
        table=build_stub_table({name: recorded(ran, name) for name in _ROWS}),
        batch={("webhook", "issues", "assigned"): 1},
    )
    assert (set(result), set(ran)) == ({"refine"}, {"refine"})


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
