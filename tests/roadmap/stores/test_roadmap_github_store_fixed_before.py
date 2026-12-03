"""The two reads of the fixed-before search of intake: the fixes of a window, and the paths of one
pull request (#5509).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from devops_cli.roadmap.stores.store import CloseReason, GitHubState, IssueRecord, is_fixed_since
from tests.support.fakes.github import API
from tests.support.roadmap_github_store import REPO, recorded_store

SINCE = datetime(2026, 9, 1, tzinfo=UTC)


def _record(**fields: Any) -> IssueRecord:
    return IssueRecord(number=7, title="A fix", url="https://example.com/7", **fields)


@pytest.mark.parametrize(
    ("record", "fixed"),
    [
        pytest.param(
            _record(pull_request=True, merged_at=SINCE, state=GitHubState.CLOSED),
            True,
            id="pull-merged-at-the-limit",
        ),
        pytest.param(
            _record(
                pull_request=True,
                merged_at=SINCE - timedelta(seconds=1),
                state=GitHubState.CLOSED,
            ),
            False,
            id="pull-merged-before",
        ),
        pytest.param(
            _record(pull_request=True, state=GitHubState.CLOSED), False, id="pull-closed-unmerged"
        ),
        pytest.param(
            _record(
                state=GitHubState.CLOSED,
                state_reason=CloseReason.COMPLETED,
                closed_at=SINCE,
            ),
            True,
            id="issue-completed",
        ),
        pytest.param(
            _record(
                state=GitHubState.CLOSED,
                state_reason=CloseReason.NOT_PLANNED,
                closed_at=SINCE,
            ),
            False,
            id="issue-not-planned",
        ),
        pytest.param(_record(), False, id="issue-open"),
    ],
)
def test_a_fix_is_a_merged_pull_request_or_a_completed_issue_in_the_window(
    record: IssueRecord, fixed: bool
) -> None:
    assert is_fixed_since(record, SINCE) is fixed


def test_pull_paths_reads_the_files_listing_of_the_pull_request() -> None:
    store, runner = recorded_store(
        {"pulls/12/files": [{"filename": "src/app/cache.py"}, {"filename": "docs/cache.md"}]}
    )

    assert (store.pull_paths(12), runner.calls[0][0]) == (
        ("src/app/cache.py", "docs/cache.md"),
        [f"{API}/repos/{REPO}/pulls/12/files?per_page=100"],
    )
