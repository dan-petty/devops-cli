"""The two gauges of the cadence of a row: the queue that its round gave, and the interval that the
next round uses (#5470).

The rounds run over `run_due_jobs` with a stage row whose runner gives a set queue. The collector is
the fake of the OTLP fixture, and a gauge point is read as (attributes, value).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from devops_cli.roadmap.run import JobOutcome, build_stub_table, run_due_jobs
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_run import NOW, POLL_KEY, REPO

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.fakes.otlp import FakeCollector
    from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

QUEUE_ITEMS = "devops_cli_roadmap_row_queue_items"
INTERVAL_SECONDS = "devops_cli_roadmap_row_interval_seconds"


def _stage_round(store: InMemoryRoadmapStore, tmp_path: Path, queue: int) -> None:
    """A first round in which the stage row gives `queue`."""
    table = build_stub_table({"stage": lambda **_: JobOutcome(queue=queue)})
    run_due_jobs(REPO, store, {POLL_KEY: 1}, table=table, data_dir=tmp_path, now=NOW)


def test_a_backlog_round_sends_the_queue_and_the_backlog_interval(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stage queue of 177 at a threshold of 50 sends 177 items and 780 seconds under `repo` and
    `row`."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_BACKLOG_INTERVAL_MINUTES", "13")
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_BACKLOG_THRESHOLD", "50")

    _stage_round(seeded_store, tmp_path, 177)

    assert (otlp.points(QUEUE_ITEMS), otlp.points(INTERVAL_SECONDS)) == (
        [({"repo": REPO, "row": "stage"}, 177)],
        [({"repo": REPO, "row": "stage"}, 780)],
    )


def test_a_round_below_the_threshold_sends_the_interval(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    otlp: FakeCollector,
) -> None:
    """With no backlog rule, a stage queue of 4 keeps 37 minutes."""
    _stage_round(seeded_store, tmp_path, 4)

    assert (otlp.points(QUEUE_ITEMS), otlp.points(INTERVAL_SECONDS)) == (
        [({"repo": REPO, "row": "stage"}, 4)],
        [({"repo": REPO, "row": "stage"}, 2220)],
    )


def test_the_gauges_are_declared_and_documented() -> None:
    """Both instruments are gauges, the queue in items and the interval in seconds, and
    docs/TELEMETRY.md lists both."""
    from devops_cli.telemetry.instruments import INSTRUMENTS, InstrumentKind

    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    documented = (REPO_ROOT / "docs" / "TELEMETRY.md").read_text(encoding="utf-8")

    assert [
        (
            name in declared and declared[name].kind == InstrumentKind.GAUGE,
            declared[name].unit if name in declared else None,
            name in documented,
        )
        for name in (QUEUE_ITEMS, INTERVAL_SECONDS)
    ] == [(True, "1", True), (True, "s", True)]
