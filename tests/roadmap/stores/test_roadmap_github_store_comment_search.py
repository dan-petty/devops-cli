"""The issue search of the comments of the GitHub roadmap store (#12369): the numbers of the issues
whose comment holds a phrase, from one paged `in:comments` search through the session that the
search quota paces, and the refusal of an answer that is not complete.

The search runs over `GitHubApiFake`, the HTTP edge of the session, so the test sees the request
that the session sends.
"""

from __future__ import annotations

import time
from urllib.parse import urlencode

import pytest

from devops_cli.exceptions.git import GitHubUnreadError
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from tests.support.fakes.github import API, GitHubApiFake, github_json, quota_headers
from tests.support.roadmap_github_store import RecordedGh

REPO = "example/agent"
PHRASE = "devops-roadmap-agent-result"


def _search_path(page: int) -> str:
    """The request of page `page` of the phrase in the comments of the issues of the repository."""
    query = f'"{PHRASE}" in:comments is:issue repo:{REPO}'
    return f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': page})}"


def _search_answer(numbers: range, *, total: int, incomplete: bool = False) -> object:
    """A page of issue search results, one open issue for each number."""
    items = [{"number": n, "state": "open", "state_reason": None, "body": f"#{n}"} for n in numbers]
    payload = {"total_count": total, "incomplete_results": incomplete, "items": items}
    return github_json(payload, headers=quota_headers(29, resource="search", limit=30))


@pytest.fixture
def search_quota(github_api: GitHubApiFake) -> GitHubApiFake:
    """A known quota of the search resource, so the pacing asks GitHub nothing."""
    get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 60.0
    )
    return github_api


def _store() -> GitHubRoadmapStore:
    return GitHubRoadmapStore(REPO, runner=RecordedGh({}), session=get_github_session())


def test_one_page_of_a_comment_search_gives_the_numbers_of_its_issues(
    search_quota: GitHubApiFake,
) -> None:
    search_quota.route("GET", _search_path(1), _search_answer(range(1, 3), total=2))

    found = _store().issues_with_comment_phrase(PHRASE)

    assert (found, search_quota.requested) == (
        frozenset({1, 2}),
        [f"GET {API}{_search_path(1)}"],
    )


def test_a_comment_search_reads_each_page_of_its_results(search_quota: GitHubApiFake) -> None:
    """101 results come as a page of 100 and a page of 1, and both pages are read."""
    search_quota.route("GET", _search_path(1), _search_answer(range(1, 101), total=101))
    search_quota.route("GET", _search_path(2), _search_answer(range(101, 102), total=101))

    found = _store().issues_with_comment_phrase(PHRASE)

    assert (found, search_quota.requested) == (
        frozenset(range(1, 102)),
        [f"GET {API}{_search_path(1)}", f"GET {API}{_search_path(2)}"],
    )


@pytest.mark.parametrize(
    ("total", "incomplete"),
    [(1, True), (1001, False)],
    ids=["incomplete", "past_the_result_cap"],
)
def test_a_comment_search_that_is_not_complete_is_unread(
    search_quota: GitHubApiFake, total: int, incomplete: bool
) -> None:
    """A page GitHub marks incomplete, or more results than search returns, raises `GitHubUnreadError`
    and sends no later page."""
    search_quota.route(
        "GET", _search_path(1), _search_answer(range(1, 2), total=total, incomplete=incomplete)
    )

    with pytest.raises(GitHubUnreadError) as raised:
        _store().issues_with_comment_phrase(PHRASE)

    assert (raised.value.details["path"], len(search_quota.requested)) == (_search_path(1), 1)
