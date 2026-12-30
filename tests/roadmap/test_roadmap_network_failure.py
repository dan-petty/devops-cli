"""A GitHub network failure ends a row as a handled `network` failure that suspends no row
(#10637). An outage of GitHub that stays after the retries of a request does the same (#12219)."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx2
import pytest

from devops_cli.exceptions.git import GitHubOperationError, GitHubUnreadError, GitNetworkError
from devops_cli.github.error_classifier import listing_past_page_cap
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.failure import FailureClass, failure_class_of
from devops_cli.roadmap.job_result import INFRA_CLASSES
from devops_cli.roadmap.run import FailureLedger, _count_failure
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.roadmap_github_store import recorded_store

NOW = datetime(2026, 12, 19, tzinfo=UTC)
REPO = "example-org/repo"


def _suspended(error: GitHubOperationError | GitNetworkError) -> bool:
    """Whether 4 failed rounds in a row with `error` suspend a row whose limit is 2."""
    ledger = FailureLedger(limit=2)
    for _ in range(4):
        _count_failure(ledger, REPO, "stage", "input", error, NOW)
    held = ledger.holds_failure(REPO, "stage")
    assert ledger.suspended(REPO, "stage", "input", NOW) is held
    return held


def test_failed_network_rounds_in_a_row_suspend_no_row() -> None:
    assert not _suspended(GitNetworkError("Connection timed out", operation="fetch"))


@pytest.mark.parametrize(
    "answer",
    [github_json({"message": "No server"}, status=503), httpx2.ConnectTimeout],
    ids=["503", "no-connection"],
)
def test_an_outage_of_a_session_request_is_a_network_failure(
    github_api: GitHubApiFake, answer: httpx2.Response | type[Exception]
) -> None:
    github_api.route("GET", "/user", answer)

    with pytest.raises(GitHubUnreadError, match="no readable answer") as raised:
        get_github_session().rest("GET", "/user")

    assert failure_class_of(raised.value) is FailureClass.NETWORK
    assert not _suspended(raised.value)


def test_an_outage_of_a_gh_read_is_a_network_failure() -> None:
    """The text is the one that `gh` wrote on 2026-12-30 (#12219)."""
    said = "gh: No server is currently available to service your request. (HTTP 503)"
    store, _ = recorded_store({"contents/notes.md": (1, said)})

    with pytest.raises(GitHubUnreadError, match=r"Could not read notes\.md") as raised:
        store.repository_file("notes.md")

    assert failure_class_of(raised.value) is FailureClass.NETWORK
    assert not _suspended(raised.value)


def test_a_listing_past_its_page_cap_is_no_outage_and_suspends_the_row() -> None:
    """The listing has too many pages on each try, so a row with no suspension fails with no end."""
    error = listing_past_page_cap(path="/repos/example-org/repo/issues", max_pages=3)

    assert failure_class_of(error) is FailureClass.CI_INFRA
    assert _suspended(error)


def test_a_network_failure_is_a_cut_of_the_infrastructure() -> None:
    """A job that reads this set does not blame the item for the outage."""
    assert FailureClass.NETWORK in INFRA_CLASSES
