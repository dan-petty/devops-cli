"""A SIGTERM during a sweep releases the sweep lock and ends the command with status 143 (#11404)."""

from __future__ import annotations

import contextlib
import logging
import signal
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey
from pydantic import BaseModel, field_serializer

from devops_cli.roadmap import sweep
from devops_cli.roadmap.attempt_kill import AttemptKilled
from devops_cli.roadmap.run import JobOutcome, JobRow
from devops_cli.roadmap.shared_state import SENTINEL_KEY
from devops_cli.roadmap.sweep import sweep_lock_key
from devops_cli.telemetry.instruments import SERVICE_JOBS_TOTAL
from tests.support.fakes.otlp import FakeCollector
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


class _StoppedModel(BaseModel):
    """A model that gets SIGTERM while pydantic-core runs its serializer."""

    path: str = "a"

    @field_serializer("path")
    def _write(self, value: str) -> str:
        assert signal.getsignal(signal.SIGTERM) not in (signal.SIG_DFL, None)
        signal.raise_signal(signal.SIGTERM)
        return value


def _change_the_stop() -> None:
    """pydantic-core changes the stop into `PydanticSerializationError`, an `Exception`."""
    _StoppedModel().model_dump(mode="json")


def _catch_the_stop() -> None:
    """The row catches the stop and ends as if its work was done."""
    with contextlib.suppress(AttemptKilled):
        _StoppedModel.model_construct()._write("a")


@pytest.mark.parametrize("stopped", [_change_the_stop, _catch_the_stop], ids=["changed", "caught"])
def test_a_row_that_swallows_the_stop_ends_the_sweep_and_has_no_result(
    stopped: Callable[[], None],
    cli: Callable[..., Any],
    config: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    valkey_server: FakeServer,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """No later row and no later repository starts, the lock is free, and the stopped row is in no
    failure ledger, due mark or job count, so the next sweep runs it again (#11456)."""
    config(service={"repos": [REPO, "example/second"]})
    state = FakeValkey(server=valkey_server, decode_responses=True)
    state.set(SENTINEL_KEY, "1")
    started: list[tuple[str, str]] = []

    def row(name: str, work: Callable[[], None]) -> JobRow:
        def run(*, repo: str, **_: Any) -> JobOutcome:
            started.append((repo, name))
            work()
            return JobOutcome()

        return JobRow(name=name, interval=timedelta(0), first_run_due=True, runner=run)

    rows = (row("retitle", stopped), row("repair", lambda: None))
    monkeypatch.setattr(sweep, "SWEEP_ROWS", rows)

    result = cli("roadmap", "sweep")

    assert (result.exit_code, started) == (143, [(REPO, "retitle")])
    assert state.keys() == [SENTINEL_KEY]
    assert otlp.points(SERVICE_JOBS_TOTAL.name) == []
    assert [
        record.getMessage()
        for record in caplog.records
        if record.name == "devops_cli.roadmap.sweep" and record.levelno >= logging.WARNING
    ] == []
