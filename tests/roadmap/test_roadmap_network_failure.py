"""A GitHub network failure ends a row as a handled `network` failure that suspends no row
(#10637)."""

from __future__ import annotations

from datetime import UTC, datetime

from devops_cli.exceptions.git import GitNetworkError
from devops_cli.roadmap.run import FailureLedger, _count_failure

NOW = datetime(2026, 12, 19, tzinfo=UTC)


def test_failed_network_rounds_in_a_row_suspend_no_row() -> None:
    ledger = FailureLedger(limit=2)
    error = GitNetworkError("Connection timed out", operation="fetch")

    for _ in range(4):
        _count_failure(ledger, "example-org/repo", "stage", "input", error, NOW)

    assert (
        ledger.suspended("example-org/repo", "stage", "input", NOW),
        ledger.holds_failure("example-org/repo", "stage"),
    ) == (False, False)
