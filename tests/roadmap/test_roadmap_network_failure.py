"""A GitHub network failure ends a row as a handled `network` failure that suspends no row and
that the Service logs as a warning with no traceback (#10637)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest

from devops_cli.exceptions import RoadmapRunError
from devops_cli.exceptions.git import GitNetworkError
from devops_cli.roadmap.run import FailureLedger, _count_failure
from devops_cli.server.service import RepoWorker, TriggerBatch

NOW = datetime(2026, 12, 19, tzinfo=UTC)
HANDOFF_BOUND_SECONDS = 10.0


def test_failed_network_rounds_in_a_row_suspend_no_row() -> None:
    ledger = FailureLedger(limit=2)
    error = GitNetworkError("Connection timed out", operation="fetch")

    for _ in range(4):
        _count_failure(ledger, "example-org/repo", "stage", "input", error, NOW)

    assert (
        ledger.suspended("example-org/repo", "stage", "input", NOW),
        ledger.holds_failure("example-org/repo", "stage"),
    ) == (False, False)


def test_the_service_logs_a_network_failure_of_a_round_as_a_warning_with_its_class(
    caplog: pytest.LogCaptureFixture,
) -> None:
    first = GitNetworkError("Connection timed out", operation="fetch")
    group = RoadmapRunError("Roadmap jobs failed: stage", failed_jobs=("stage",))
    group.__cause__ = ExceptionGroup("jobs", [first])

    def job(batch: TriggerBatch) -> None:
        raise group

    worker = RepoWorker(
        repo="example-org/network-test",
        lane="status",
        job_func=job,
        clock=lambda: datetime.now(UTC),
    )
    worker.start()
    with caplog.at_level(logging.WARNING, logger="devops_cli.server.service"):
        worker.enqueue("poll", "", "")
        assert worker.wait_active(HANDOFF_BOUND_SECONDS)
    worker.stop()
    assert worker.join(HANDOFF_BOUND_SECONDS)

    records = [r for r in caplog.records if r.name == "devops_cli.server.service"]
    assert [
        (r.levelno, r.exc_info, getattr(r, "error_class", None), getattr(r, "severity", None))
        for r in records
    ] == [(logging.WARNING, None, "network", "handled")]
