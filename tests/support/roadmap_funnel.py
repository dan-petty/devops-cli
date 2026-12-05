"""The GraphQL search of the funnel items of a window, faked for the tests of
`devops roadmap eval funnel` (#8203).

`issue_node` gives one issue of the search with its labeled, unlabeled and cross-referenced
timeline events, and `source_pull` gives the pull request that a cross-reference names, with its
ready-for-review and convert-to-draft events. `serve_search` answers each GraphQL search of
`read_repo_funnel_items` over a list of those nodes, one page of 100 at a time and in the order of
their `updatedAt`, as the search of GitHub does. A test then asserts the number of requests that
the reader sends, which does not grow by one for each issue.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Final

import httpx2

from tests.support.fakes.github import github_json

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake

# GitHub gives 100 nodes of a connection at most, and 1,000 results of each search.
PAGE: Final = 100
SEARCH_LIMIT: Final = 1000

# The `updated:` range of a search of the window, as `_window_search` writes it. GitHub applies one
# `updated:` qualifier only, so the fake takes the range form and nothing else.
_UPDATED: Final = re.compile(r"(?:^| )updated:(\S+)\.\.(\S+)(?: |$)")


def stamp(at: datetime) -> str:
    """`at` in the form that a GitHub search and the GraphQL API take:
    `YYYY-MM-DDTHH:MM:SS+00:00`."""
    return at.astimezone(UTC).isoformat()


def timeline(nodes: list[dict[str, Any]], *, cursor: str | None = None) -> dict[str, Any]:
    """One page of a timeline, which has a next page when `cursor` names it."""
    return {"pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor}, "nodes": nodes}


def label_event(at: datetime, name: str, *, unlabeled: bool = False) -> dict[str, Any]:
    """One labeled or unlabeled timeline event of an issue, with the label `name`."""
    kind = "UnlabeledEvent" if unlabeled else "LabeledEvent"
    return {"__typename": kind, "createdAt": stamp(at), "label": {"name": name}}


def cross_reference(
    at: datetime, source: dict[str, Any] | None, *, is_cross_repository: bool = False
) -> dict[str, Any]:
    """One cross-referenced timeline event of an issue, whose source is `source`."""
    return {
        "__typename": "CrossReferencedEvent",
        "createdAt": stamp(at),
        "isCrossRepository": is_cross_repository,
        "source": source,
    }


def source_pull(
    number: int,
    title: str,
    *,
    created_at: datetime,
    head_ref: str,
    state: str = "CLOSED",
    draft: bool = False,
    merged_at: datetime | None = None,
    events: list[dict[str, Any]] | None = None,
    cursor: str | None = None,
) -> dict[str, Any]:
    """One pull request that a cross-reference names, with its ready and draft events."""
    return {
        "__typename": "PullRequest",
        "id": f"PR_{number}",
        "number": number,
        "title": title,
        "isDraft": draft,
        "state": state,
        "createdAt": stamp(created_at),
        "mergedAt": None if merged_at is None else stamp(merged_at),
        "headRefName": head_ref,
        "timelineItems": timeline(events or [], cursor=cursor),
    }


def ready_event(at: datetime) -> dict[str, Any]:
    """One ready-for-review event of a pull request."""
    return {"__typename": "ReadyForReviewEvent", "createdAt": stamp(at)}


def issue_node(
    number: int,
    *,
    created_at: datetime,
    updated_at: datetime,
    state: str = "OPEN",
    events: list[dict[str, Any]] | None = None,
    closing_pulls: Sequence[int] = (),
    cursor: str | None = None,
) -> dict[str, Any]:
    """One issue of the GraphQL search, with its timeline events."""
    return {
        "__typename": "Issue",
        "id": f"I_{number}",
        "number": number,
        "state": state,
        "createdAt": stamp(created_at),
        "updatedAt": stamp(updated_at),
        "closedByPullRequestsReferences": {
            "nodes": [{"number": n} for n in closing_pulls],
        },
        "timelineItems": timeline(events or [], cursor=cursor),
    }


def _window_of(search: str) -> tuple[datetime, datetime]:
    """The `updated:` range that a search of the window holds, whose two ends GitHub includes."""
    ranges = _UPDATED.findall(search)
    if len(ranges) != 1 or len(re.findall(r"updated:", search)) != 1:
        raise AssertionError(
            f"GitHub applies one updated: range only, and the search is {search!r}"
        )
    start, end = ranges[0]
    return datetime.fromisoformat(start), datetime.fromisoformat(end)


def _page_of(found: list[dict[str, Any]], cursor: int) -> dict[str, Any]:
    """One page of a search over `found`, which starts at `cursor`."""
    following = cursor + PAGE
    return {
        "issueCount": len(found),
        "pageInfo": {
            "hasNextPage": following < len(found),
            "endCursor": str(following) if following < len(found) else None,
        },
        "nodes": found[cursor:following],
    }


def serve_search(api: GitHubApiFake, issues: list[dict[str, Any]]) -> None:
    """Answer each GraphQL search of `read_repo_funnel_items` over `issues`, one page at a time."""

    def answer(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path != "/graphql":
            return None
        variables = json.loads(request.content).get("variables") or {}
        search = variables.get("search")
        if search is None:
            return None
        start, end = _window_of(search)
        found = sorted(
            (node for node in issues if start <= datetime.fromisoformat(node["updatedAt"]) <= end),
            key=lambda node: node["updatedAt"],
        )
        return github_json({"data": {"search": _page_of(found, int(variables.get("cursor") or 0))}})

    api.serve(answer)


def searches(api: GitHubApiFake) -> list[str]:
    """The text of each GraphQL search that the reader sent."""
    return [
        variables["search"]
        for request in api.sent
        if request.url.path == "/graphql"
        and "search" in (variables := json.loads(request.content).get("variables") or {})
    ]
