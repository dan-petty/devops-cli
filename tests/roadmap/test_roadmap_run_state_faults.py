"""Offline fault-injection suite for the local state files of the roadmap (#3075).

The two cases run offline on paths under tmp_path:
1. An unreadable schedule.json: the file holds invalid JSON, the round raises RoadmapRunError
   naming the file and the remedy, the file stays unchanged, and no row runs.
2. An unreadable intake record: read_intake_record(path) raises RoadmapRunError naming the
   file and the remedy.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.exceptions import RoadmapRunError
from devops_cli.roadmap.run import build_stub_table
from devops_cli.roadmap.state_stores import read_intake_record
from tests.support.roadmap_run import (
    REPO_DIR,
    make_candidates,
    poll_round,
    recorded,
)

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_an_unreadable_schedule_raises_error_and_runs_no_row(tmp_path: Path) -> None:
    """An unreadable schedule.json raises RoadmapRunError naming the file and remedy (#4042)."""
    schedule_path = tmp_path / REPO_DIR / "schedule.json"
    schedule_path.parent.mkdir(parents=True, exist_ok=True)
    bad_content = "{not valid json\n"
    schedule_path.write_text(bad_content, encoding="utf-8")

    # In a poll_round, reading schedule.json raises RoadmapRunError, runs no row, and the file is kept
    store, _, _ = make_candidates(0)
    ran: list[str] = []
    table = build_stub_table({"metrics": recorded(ran, "metrics")})

    with pytest.raises(RoadmapRunError) as raised_poll:
        poll_round(store, tmp_path, table=table)

    err = str(raised_poll.value)
    assert str(schedule_path) in err
    assert "Repair" in err or "remove" in err
    assert raised_poll.value.details.get("path") == str(schedule_path)[:256]
    assert ran == []
    assert schedule_path.read_text(encoding="utf-8") == bad_content


def test_an_unreadable_intake_record_raises_error(tmp_path: Path) -> None:
    """An unreadable intake record raises RoadmapRunError naming the file and remedy."""
    intake_path = tmp_path / "intake.json"
    bad_content = "{corrupt intake json"
    intake_path.write_text(bad_content, encoding="utf-8")

    with pytest.raises(RoadmapRunError) as raised:
        read_intake_record(intake_path)

    err = str(raised.value)
    assert str(intake_path) in err
    assert "Repair" in err or "remove" in err
    assert raised.value.details.get("path") == str(intake_path)[:256]
    assert intake_path.read_text(encoding="utf-8") == bad_content
