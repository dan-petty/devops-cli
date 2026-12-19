"""A state record that the roadmap Service could not write shows on its /metrics (#4048).

The Service keeps its state records on its volume: the ledger of failed rounds. A write error
stays one error log line, and the Service goes on with memory only (#2474). The gauge
`devops_cli_service_state_unkept` also shows it, by `record`: the Service sets it to 0 for each
record when it starts, 1 after a write error, and 0 after the next write that works. The fault is
a record whose parent directory is a regular file, which the operating system refuses.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from devops_cli.config.constants import CONST_SERVICE_FAILURES_FILENAME
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig
from devops_cli.exceptions import RoadmapRunError
from devops_cli.roadmap.run import FailureLedger
from devops_cli.server.service import ServiceManager, StateRecord
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.telemetry.tracer import reset_tracer

REPO = "example-org/repo1"
NOW = datetime(2026, 11, 8, 12, tzinfo=UTC)
RECORDS = ("ledger",)
STATE_UNKEPT = "devops_cli_service_state_unkept"
"""The name of the gauge on the Service's /metrics, pinned as the alert and the dashboards read it."""


@pytest.fixture(autouse=True)
def _reset_metrics() -> None:
    GLOBAL_METRICS.reset()
    reset_tracer()


def _clock() -> datetime:
    return NOW


def _refused(_: Exception) -> bool:
    return True


def _manager(read_row_state: Callable[[], None] | None = None) -> ServiceManager:
    """A Service manager of one repository that starts no thread, as the counter series tests
    build it."""
    config = ServiceConfig(repos=[REPO], github_app=GitHubAppConfig(slug="test-bot"), lanes={})
    return ServiceManager(
        config=config,
        webhook_secret="",
        jobs={},
        clock=_clock,
        sleep_func=lambda _seconds: _noop(),
        read_row_state=read_row_state,
    )


async def _noop() -> None:
    """A sleep that returns at once: the manager's tick loop never runs in these tests."""


def _series() -> dict[str, float]:
    """The series of the gauge that exist, by `record`."""
    found = {
        record: GLOBAL_METRICS.registry.get_sample_value(STATE_UNKEPT, {"record": record})
        for record in RECORDS
    }
    return {record: value for record, value in found.items() if value is not None}


def _blocked(tmp_path: Path, name: str) -> Path:
    """A record that cannot be written: its parent directory is a regular file."""
    (tmp_path / "volume").write_text("not a directory", encoding="utf-8")
    return tmp_path / "volume" / name


def _repair(tmp_path: Path) -> None:
    """Make the parent of the blocked record a directory, so the next write works."""
    (tmp_path / "volume").unlink()
    (tmp_path / "volume").mkdir()


def _write_ledger(record: Path) -> None:
    FailureLedger(record=record).failed(
        REPO, "stage", "input", "provider", datetime(2026, 11, 8, tzinfo=UTC)
    )


WRITERS = {
    "ledger": (CONST_SERVICE_FAILURES_FILENAME, _write_ledger),
}


@pytest.mark.parametrize("record", RECORDS)
def test_a_write_error_logs_one_error_record_with_its_traceback(
    record: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The record keeps the OSError of the refused write, so the log shows which call failed
    (#8410)."""
    name, write = WRITERS[record]

    with caplog.at_level(logging.ERROR, logger="devops_cli.server.service"):
        write(_blocked(tmp_path, name))

    errors = [r for r in caplog.records if "Could not write" in r.getMessage()]
    assert [e.exc_info is not None and isinstance(e.exc_info[1], OSError) for e in errors] == [True]


def test_a_ledger_write_error_sets_the_gauge_for_the_ledger_record(tmp_path: Path) -> None:
    """A failed round is counted in memory when the ledger file cannot be written, and the next
    write that works, a round that succeeds, clears the gauge."""
    record = _blocked(tmp_path, CONST_SERVICE_FAILURES_FILENAME)
    ledger = FailureLedger(record=record)

    rounds = ledger.failed(REPO, "stage", "input", "provider", datetime(2026, 11, 8, tzinfo=UTC))
    failed = _series()
    _repair(tmp_path)
    ledger.succeeded(REPO, "stage")

    assert (rounds, failed, _series()) == (
        1,
        {"ledger": 1.0},
        {"ledger": 0.0},
    )


@pytest.mark.parametrize("record", RECORDS)
def test_each_record_has_its_own_series_that_a_good_write_sets_to_0(
    record: str, tmp_path: Path
) -> None:
    """The gauge has one series for each record. A write that works creates only its own series, at
    0, so the three series exist once the three records have been written."""
    name, write = WRITERS[record]

    write(tmp_path / name)

    assert (_series(), (tmp_path / name).exists()) == ({record: 0.0}, True)


@pytest.mark.parametrize("record", RECORDS)
def test_a_good_write_after_a_write_error_sets_only_its_own_series_to_0(
    record: str, tmp_path: Path
) -> None:
    """The write error of one record sets only its own series, and the next good write of that
    record clears it."""
    name, write = WRITERS[record]
    blocked = _blocked(tmp_path, name)

    write(blocked)
    failed = _series()
    _repair(tmp_path)
    write(blocked)

    assert (failed, _series()) == ({record: 1.0}, {record: 0.0})


def test_a_service_that_starts_with_no_write_exports_each_state_record_at_0() -> None:
    """The Service sets the gauge to 0 for each state record when it starts, so the alert
    `RoadmapServiceStateUnkept` reads a series before the first write of a record (#10698)."""
    _manager()

    assert _series() == {kind.value: 0.0 for kind in StateRecord}


def test_a_service_that_starts_on_an_unreadable_ledger_exports_the_ledger_at_0(
    tmp_path: Path,
) -> None:
    """The prime runs before the state read: a ledger record that is not JSON stops the start and
    leaves the series of the ledger at 0 (#10698)."""
    record = tmp_path / CONST_SERVICE_FAILURES_FILENAME
    record.write_text("{not json", encoding="utf-8")

    with pytest.raises(RoadmapRunError) as raised:
        _manager(read_row_state=lambda: FailureLedger(record=record))

    assert (str(record) in str(raised.value), _series()["ledger"]) == (True, 0.0)


def test_a_record_that_cannot_be_read_still_raises_and_sets_no_gauge(tmp_path: Path) -> None:
    """The gauge shows a write that failed. A record that cannot be read at the start is an error
    that stops the start (#2474), and it leaves the gauge alone."""
    record = tmp_path / CONST_SERVICE_FAILURES_FILENAME
    record.write_text("{not json", encoding="utf-8")

    with pytest.raises(RoadmapRunError) as raised:
        FailureLedger(record=record)

    assert (raised.value.details, _series()) == ({"path": str(record)}, {})
