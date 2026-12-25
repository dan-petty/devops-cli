"""A SIGTERM during a sweep releases the sweep lock and ends the command with status 143 (#11404)."""

from __future__ import annotations

import logging
import signal
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.roadmap import sweep
from devops_cli.roadmap.run import JobOutcome, JobRow
from devops_cli.roadmap.shared_state import SENTINEL_KEY
from devops_cli.roadmap.sweep import sweep_lock_key
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store", "roadmap_state_valkey")

REPO = "example/repository"


def test_a_sigterm_releases_the_sweep_lock_and_exits_143(
    cli: Callable[..., Any],
    config: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A stopped sweep gives the lock back before it ends with a nonzero status, and names no
    failed part."""
    config(service={"repos": [REPO]})
    FakeValkey(server=valkey_server).set(SENTINEL_KEY, "1")

    def stop(**_: Any) -> JobOutcome:
        assert signal.getsignal(signal.SIGTERM) not in (signal.SIG_DFL, None)
        signal.raise_signal(signal.SIGTERM)
        return JobOutcome()

    row = JobRow(name="retitle", interval=timedelta(0), first_run_due=True, runner=stop)
    monkeypatch.setattr(sweep, "SWEEP_ROWS", (row,))

    result = cli("roadmap", "sweep", "--repo", REPO)

    assert result.exit_code == 143
    assert FakeValkey(server=valkey_server, decode_responses=True).exists(sweep_lock_key(REPO)) == 0
    sweep_records = [
        record
        for record in caplog.records
        if record.name == "devops_cli.roadmap.sweep" and record.levelno >= logging.WARNING
    ]
    assert sweep_records == []
