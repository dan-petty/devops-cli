"""The GitHub reads of the stage planner (#3238): `read_issue` and `find_issues`.

The two reads go through the GitHub client of the process, which is the client of the Service with
its App token, and they use no other permission and no other host. Each read is a GET. A text that
GitHub sends is data: it is masked with the secret masker, cut, and marked as data in the answer.
Each failure is an answer as text, with the outcome `error`, so no failure of GitHub stops a plan
run (#3240).

The repository is public, so a read gives the model only the text of an author that the jobs
trust (`roadmap/trust.py`). The title, the body and the comments of an item are given when a
person with write access or a trusted bot opened the item (`is_trusted`). For an item of another
account the answer holds the number, the state, the labels and the closing pull request, and one
fixed line. A comment is given when a person with write access or the Service App wrote it
(`trusted_replies`).
"""

from __future__ import annotations

from typing import Final, Protocol

from devops_cli.github.client import CommentView, IssueView, OpenItem
from devops_cli.roadmap.trust import trusted_replies

# The line that stands for the text of an item that an account with no write access opened.
ITEM_TEXT_LEFT_OUT: Final[str] = (
    "An account with no write access opened this item. "
    "Its title, its body and its comments are left out."
)


class IssueReads(Protocol):
    """The read-only calls of `GitHubClient` that the planner makes."""

    def get_issue(self, repo: str, number: int) -> IssueView:
        """The issue or pull request `number`."""
        ...

    def get_issue_comments(
        self, repo: str, number: int, *, total: int | None = None
    ) -> list[CommentView]:
        """Every comment of the issue, oldest first, each with its author."""
        ...

    def get_closing_pull(self, repo: str, number: int) -> int | None:
        """The number of the merged pull request that closed the issue, or None."""
        ...

    def search_open_items(self, repo: str, terms: str, *, limit: int) -> list[OpenItem]:
        """At most `limit` open items of the repository that name `terms`."""
        ...


def trusted_issue_comments(reads: IssueReads, repo: str, issue: IssueView) -> list[CommentView]:
    """All comments of `issue` that a person with write access or the Service App wrote
    (`trust.trusted_replies`), oldest first (#6189)."""
    found = reads.get_issue_comments(repo, issue.number, total=issue.comments)
    return trusted_replies(found)


__all__ = [
    "ITEM_TEXT_LEFT_OUT",
    "IssueReads",
    "trusted_issue_comments",
]
