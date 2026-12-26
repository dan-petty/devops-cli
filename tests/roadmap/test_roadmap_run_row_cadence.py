"""The cadence of the rows intake, stage, refine and alternatives: each row is due by the
interval of its settings, and by its backlog interval while the queue that its last round recorded
holds the threshold or more items; each runner gives its queue, and the round keeps it in
`queues.json` (#5470)."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.settings import RoadmapConfig
from devops_cli.exceptions import RoadmapRunError
from devops_cli.roadmap.alternatives import AlternativesPlan, Coverage
from devops_cli.roadmap.run import (
    DEFAULT_DUE_TABLE,
    JobOutcome,
    JobRow,
    build_stub_table,
    run_due_jobs,
)
from devops_cli.roadmap.stores.store import AlternativesRecordKey, ItemField
from tests.support.roadmap_run import (
    NOW,
    POLL_KEY,
    REPO,
    REPO_DIR,
    StoreSpy,
    recorded,
    stamp_successes,
)

if TYPE_CHECKING:
    from datetime import datetime
    from pathlib import Path

    from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

QUEUES = "queues.json"


@pytest.fixture
def backlog_stage(monkeypatch: pytest.MonkeyPatch) -> None:
    """The backlog rule that the issue proposes for stage: 13 minutes at 50 or more Ready items."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_BACKLOG_INTERVAL_MINUTES", "13")
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_BACKLOG_THRESHOLD", "50")


def _write_queues(tmp_path: Path, text: str) -> None:
    path = tmp_path / REPO_DIR / QUEUES
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _read_queues(tmp_path: Path) -> Any:
    return json.loads((tmp_path / REPO_DIR / QUEUES).read_text(encoding="utf-8"))


def _stage_due(store: InMemoryRoadmapStore, tmp_path: Path, minutes: int) -> bool:
    """Whether a dry round lists stage when its last success was `minutes` ago, and intake ran a
    minute ago."""
    stamp_successes(
        tmp_path, intake=NOW - timedelta(minutes=1), stage=NOW - timedelta(minutes=minutes)
    )
    table = build_stub_table(include_stage=True)
    due = run_due_jobs(REPO, store, table=table, data_dir=tmp_path, dry_run=True, now=NOW)
    return "stage" in due


def _round(
    store: InMemoryRoadmapStore,
    tmp_path: Path,
    table: tuple[JobRow, ...],
    *,
    now: datetime = NOW,
) -> tuple[str, ...]:
    return run_due_jobs(REPO, store, {POLL_KEY: 1}, table=table, data_dir=tmp_path, now=now)


# ── The interval from the settings ────────────────────────────────────────────


def test_each_row_with_a_cadence_reads_the_section_of_its_name() -> None:
    """The rows metrics, implement, incident, intake, stage, open, refine and alternatives have a
    cadence, and no other row has one. Each row reads the section of `roadmap` that has its name.
    A change that builds a row again, such as the stage row of #4559, must keep its cadence."""
    roadmap = RoadmapConfig()

    found = {
        row.name: row.cadence(roadmap) is getattr(roadmap, row.name)
        for row in DEFAULT_DUE_TABLE
        if row.cadence is not None
    }

    assert found == dict.fromkeys(
        (
            "metrics",
            "implement",
            "incident",
            "intake",
            "stage",
            "open",
            "refine",
            "alternatives",
        ),
        True,
    )


def test_a_variable_changes_the_interval_of_the_next_round(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The round reads the settings at its start, so the next round uses a new interval with no
    restart of the Service."""
    before = _stage_due(seeded_store, tmp_path, 20)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_INTERVAL_MINUTES", "20")

    assert (
        before,
        _stage_due(seeded_store, tmp_path, 20),
        _stage_due(seeded_store, tmp_path, 19),
    ) == (
        False,
        True,
        False,
    )


def _metrics_due(store: InMemoryRoadmapStore, tmp_path: Path, minutes: int) -> bool:
    """Whether a dry round lists metrics when its last success was `minutes` ago, and intake ran a
    minute ago."""
    stamp_successes(
        tmp_path, intake=NOW - timedelta(minutes=1), metrics=NOW - timedelta(minutes=minutes)
    )
    table = build_stub_table(include_metrics=True)
    due = run_due_jobs(REPO, store, table=table, data_dir=tmp_path, dry_run=True, now=NOW)
    return "metrics" in due


def test_a_variable_slows_the_metrics_row_with_no_release(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The metrics row keeps its old interval of 13 minutes, and a variable sets a longer one that
    the next round uses, so the cluster can slow the row with no release (#6012)."""
    before = (_metrics_due(seeded_store, tmp_path, 13), _metrics_due(seeded_store, tmp_path, 12))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_METRICS_INTERVAL_MINUTES", "26")

    assert (
        before,
        _metrics_due(seeded_store, tmp_path, 26),
        _metrics_due(seeded_store, tmp_path, 25),
    ) == ((True, False), True, False)


# ── The backlog rule ──────────────────────────────────────────────────────────


@pytest.mark.usefixtures("backlog_stage")
def test_a_recorded_queue_at_the_threshold_makes_stage_due_at_the_backlog_interval(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    _write_queues(tmp_path, json.dumps({"stage": 50}))

    assert (_stage_due(seeded_store, tmp_path, 13), _stage_due(seeded_store, tmp_path, 12)) == (
        True,
        False,
    )


@pytest.mark.usefixtures("backlog_stage")
def test_a_queue_below_the_threshold_or_no_record_keeps_the_interval(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """A queue of 49 keeps 37 minutes, and so does a repository whose record holds no stage
    queue."""
    _write_queues(tmp_path, json.dumps({"stage": 49}))
    below = (_stage_due(seeded_store, tmp_path, 36), _stage_due(seeded_store, tmp_path, 37))
    _write_queues(tmp_path, json.dumps({"refine": 500}))
    unknown = (_stage_due(seeded_store, tmp_path, 13), _stage_due(seeded_store, tmp_path, 37))

    assert (below, unknown) == ((False, True), (False, True))


# ── The live count of the alternatives row ────────────────────────────────────


@pytest.fixture
def backlog_alternatives(monkeypatch: pytest.MonkeyPatch) -> None:
    """The backlog rule of the cluster for alternatives: 20 minutes from 1 unchecked item."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_ALTERNATIVES_BACKLOG_INTERVAL_MINUTES", "20")
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_ALTERNATIVES_BACKLOG_THRESHOLD", "1")


def _new_bug(store: InMemoryRoadmapStore, status: str = "New", **marks: str) -> None:
    """Add an open P2 item, which wakes no fast lane, with the job record `marks`."""
    number = store.seed_issue(
        "fix: a new bug", fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: status}
    )
    item = store.item(number)
    assert item is not None
    store.set_marks(item, marks)


def _alternatives_due(store: InMemoryRoadmapStore, tmp_path: Path, minutes: int) -> bool:
    """Whether a dry round of the row alternatives lists it when its last success was `minutes`
    ago."""
    stamp_successes(tmp_path, alternatives=NOW - timedelta(minutes=minutes))
    table = tuple(row for row in DEFAULT_DUE_TABLE if row.name == "alternatives")
    due = run_due_jobs(REPO, store, table=table, data_dir=tmp_path, dry_run=True, now=NOW)
    return "alternatives" in due


@pytest.mark.usefixtures("backlog_alternatives")
def test_an_item_filed_after_an_empty_round_makes_alternatives_due_at_the_backlog_interval(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """The last round counted no unchecked item, and a P2 item came after it. The row is due 20
    minutes after that round, not 239 (#11697)."""
    _write_queues(tmp_path, json.dumps({"alternatives": 0}))
    _new_bug(seeded_store)

    assert (
        _alternatives_due(seeded_store, tmp_path, 19),
        _alternatives_due(seeded_store, tmp_path, 20),
    ) == (False, True)


@pytest.mark.usefixtures("backlog_alternatives")
def test_the_count_of_now_is_compared_with_the_threshold(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a threshold of 2, one new item keeps the interval and the second one ends it."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_ALTERNATIVES_BACKLOG_THRESHOLD", "2")
    _write_queues(tmp_path, json.dumps({"alternatives": 0}))
    _new_bug(seeded_store)
    with_one = _alternatives_due(seeded_store, tmp_path, 20)
    _new_bug(seeded_store)

    assert (with_one, _alternatives_due(seeded_store, tmp_path, 20)) == (False, True)


@pytest.mark.usefixtures("backlog_alternatives")
@pytest.mark.parametrize(
    ("queues", "status", "marks"),
    [
        pytest.param(
            {"alternatives": 0},
            "New",
            {AlternativesRecordKey.CHECKED_AT: (NOW - timedelta(days=1)).isoformat()},
            id="each item has a check",
        ),
        pytest.param(
            {"alternatives": 0},
            "New",
            {AlternativesRecordKey.FAILED_AT: (NOW - timedelta(days=1)).isoformat()},
            id="the item is in the retry delay",
        ),
        pytest.param(
            {"alternatives": 0}, "In Progress", {}, id="the check takes no item in progress"
        ),
        pytest.param({}, "New", {}, id="the check is off, so no round recorded a queue"),
    ],
)
def test_with_no_item_to_take_alternatives_keeps_its_interval(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    queues: dict[str, int],
    status: str,
    marks: dict[str, str],
) -> None:
    _write_queues(tmp_path, json.dumps(queues))
    _new_bug(seeded_store, status, **marks)

    assert (
        _alternatives_due(seeded_store, tmp_path, 238),
        _alternatives_due(seeded_store, tmp_path, 239),
    ) == (False, True)


@pytest.mark.usefixtures("backlog_alternatives")
def test_a_recorded_backlog_holds_when_each_item_has_a_check_now(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """The count of now never makes the interval longer: after a round that counted 1 unchecked
    item, the next round comes 20 minutes later and can recheck old items."""
    _write_queues(tmp_path, json.dumps({"alternatives": 1}))
    _new_bug(
        seeded_store,
        **{AlternativesRecordKey.CHECKED_AT: (NOW - timedelta(minutes=5)).isoformat()},
    )

    assert _alternatives_due(seeded_store, tmp_path, 20)


@pytest.mark.usefixtures("backlog_alternatives")
def test_the_count_of_the_unchecked_items_sends_no_request_of_its_own(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """A round that is not due reads the open items one time for the urgent wake and the count.
    It does not read the visibility of the repository, and it leaves the recorded queue as it
    is."""
    _write_queues(tmp_path, json.dumps({"alternatives": 0}))
    _new_bug(seeded_store)
    stamp_successes(tmp_path, alternatives=NOW - timedelta(minutes=19))
    table = tuple(row for row in DEFAULT_DUE_TABLE if row.name == "alternatives")
    spy = StoreSpy(seeded_store)

    ran = run_due_jobs(REPO, spy, table=table, data_dir=tmp_path, now=NOW)

    assert (ran, spy.calls, _read_queues(tmp_path)) == ((), ["open_items"], {"alternatives": 0})


@pytest.mark.usefixtures("backlog_alternatives")
def test_a_lane_without_the_alternatives_row_counts_no_unchecked_items(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """The lanes share `queues.json`, so the lane of stage also reads the queue of alternatives.
    It reads no open items for it."""
    _write_queues(tmp_path, json.dumps({"alternatives": 0}))
    stamp_successes(tmp_path, stage=NOW - timedelta(minutes=1))
    table = tuple(row for row in DEFAULT_DUE_TABLE if row.name == "stage")
    spy = StoreSpy(seeded_store)

    ran = run_due_jobs(REPO, spy, table=table, data_dir=tmp_path, now=NOW)

    assert (ran, spy.calls) == ((), [])


# ── The record of the queue ───────────────────────────────────────────────────


@pytest.mark.usefixtures("backlog_stage")
def test_a_success_records_its_queue_and_the_next_round_uses_it(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """A first round runs stage, which gives a queue of 177: the record holds it, and stage is due
    again 13 minutes later, not 12. The intake stub gives no queue, so the record holds none for
    it. Stage is a row of the status lane, which runs before the triage lane (#4559)."""
    ran: list[str] = []
    table = build_stub_table({"stage": recorded(ran, "stage", lambda **_: JobOutcome(queue=177))})

    first = _round(seeded_store, tmp_path, table)
    recorded_queues = _read_queues(tmp_path)
    at_12 = _round(seeded_store, tmp_path, table, now=NOW + timedelta(minutes=12))
    at_13 = _round(seeded_store, tmp_path, table, now=NOW + timedelta(minutes=13))

    assert (first, recorded_queues, at_12, at_13) == (
        ("stage", "intake"),
        {"stage": 177},
        (),
        ("stage",),
    )


def test_a_failed_row_and_an_outcome_with_no_queue_keep_the_record(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """A stage round that gives no queue and a refine round that fails leave both queues as the
    last rounds recorded them."""
    _write_queues(tmp_path, json.dumps({"stage": 177, "refine": 583}))

    def fails(**_: Any) -> JobOutcome:
        raise RuntimeError("the model is down")

    table = build_stub_table({"stage": lambda **_: JobOutcome(), "refine": fails})

    with pytest.raises(RoadmapRunError, match="refine"):
        _round(seeded_store, tmp_path, table)

    assert _read_queues(tmp_path) == {"stage": 177, "refine": 583}


def test_an_unreadable_record_stops_the_round_and_names_the_file(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    ran: list[str] = []
    _write_queues(tmp_path, "{not json")
    table = build_stub_table({"stage": recorded(ran, "stage")})

    with pytest.raises(RoadmapRunError, match=QUEUES):
        _round(seeded_store, tmp_path, table)

    assert ran == []


def test_a_lane_with_no_cadence_row_reads_no_record(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """The status lane has no row with a cadence, so an unreadable record does not stop it."""
    ran: list[str] = []
    _write_queues(tmp_path, "{not json")
    table = (JobRow(name="metrics", batch_keys=(POLL_KEY,), runner=recorded(ran, "metrics")),)

    assert (_round(seeded_store, tmp_path, table), ran) == (("metrics",), ["metrics"])


# ── The queue of each runner ──────────────────────────────────────────────────


def test_the_alternatives_queue_is_the_count_of_takeable_unchecked_items_or_none() -> None:
    """A plan with coverage gives its unchecked items that a round can take, an item in the retry
    delay not counted (#9817); a plan of a check that is off has no coverage and gives no queue."""
    covered = AlternativesPlan(
        repo=REPO, coverage=Coverage(unchecked=57, oldest_age=None, takeable=55)
    )
    off = AlternativesPlan(repo=REPO, off_reason="no search provider")

    assert (covered.queue, off.queue) == (55, None)
