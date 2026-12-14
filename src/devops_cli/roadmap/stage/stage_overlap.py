"""The open pull requests that the stage job reads (#3252).

This module reads the open pull requests with their changed files in one GraphQL request for each
100 through the session, and marks a plan pull request by its title.

The reads are data: a title is masked with the secret masker, and a failed read adds no entry and
never stops the item.

The repository is public, so a pull request gives its title only when an author that the jobs
trust opened it (`trust.is_trusted`). A pull request of another account, and a pull request whose
author GitHub does not give, keeps its number, its state, its plan mark and its files, and the
fixed text `trust.TITLE_LEFT_OUT` stands for its title. The same GraphQL request reads the author.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final, Protocol

from devops_cli.github.client import PullRequest
from devops_cli.github.rate_limiter import GRAPHQL_RATE_LIMIT_SELECTION
from devops_cli.roadmap.commit_title import commit_scope, commit_type
from devops_cli.roadmap.trust import TITLE_LEFT_OUT, is_trusted
from devops_cli.security.sanitizer import mask_secrets

# The most pull requests that one GraphQL page holds.
PULL_PAGE_SIZE: Final[int] = 100
# The type and scope of a pull request that only plans an item.
_PLAN_TYPE: Final[str] = "docs"
_PLAN_SCOPES: Final[frozenset[str]] = frozenset({"spec", "openspec"})
# The GraphQL type of the author of a pull request that a bot opened, and how the REST API ends
# the login of that bot. GraphQL gives the login with no such end.
_BOT_TYPE: Final[str] = "Bot"
_BOT_SUFFIX: Final[str] = "[bot]"

_OPEN_PULLS_QUERY: Final[str] = f"""
query OpenPullRequests($owner: String!, $name: String!, $cursor: String) {{
  {GRAPHQL_RATE_LIMIT_SELECTION}
  repository(owner: $owner, name: $name) {{
    pullRequests(states: OPEN, first: {PULL_PAGE_SIZE}, after: $cursor) {{
      nodes {{
        number
        title
        state
        authorAssociation
        author {{ __typename login }}
        files(first: {PULL_PAGE_SIZE}) {{
          nodes {{ path }}
        }}
      }}
      pageInfo {{ hasNextPage endCursor }}
    }}
  }}
}}
"""


class PullReads(Protocol):
    """The reads of the process's GitHub session that the stage job makes: the one GraphQL read of
    the open pull requests, and the REST read of one pull request that a named pull request needs
    (#3447)."""

    def graphql(self, query: str, variables: Mapping[str, Any] | None = None) -> Any:
        """The answer to one GraphQL request."""
        ...

    def get_pull(self, repo: str, number: int) -> PullRequest:
        """The pull request `number` of `repo` (`owner/name`)."""
        ...


@dataclass(frozen=True)
class OpenPull:
    """One open pull request, with the files it changes and whether it is a plan. `title` is the
    title of a pull request of a trusted author, and `trust.TITLE_LEFT_OUT` for each other."""

    number: int
    title: str
    state: str
    files: tuple[str, ...]
    plan: bool = False


@dataclass(frozen=True)
class OpenPulls:
    """The open pull requests and the number of GraphQL requests that read them."""

    pulls: tuple[OpenPull, ...]
    requests: int


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _pull_connection(answer: Any) -> Mapping[str, Any]:
    """The `pullRequests` connection of a GraphQL answer, or an empty mapping."""
    repository = _mapping(_mapping(answer).get("data"))
    repository = _mapping(repository.get("repository"))
    return _mapping(repository.get("pullRequests"))


def _file_paths(files: Any) -> tuple[str, ...]:
    """The paths of the `files` connection of one pull request."""
    nodes = _mapping(files).get("nodes")
    if not isinstance(nodes, list):
        return ()
    return tuple(
        path for node in nodes if isinstance(path := _mapping(node).get("path"), str) and path
    )


@dataclass(frozen=True)
class _PullAuthor:
    """Who opened a pull request, in the form that `trust.is_trusted` reads."""

    author_association: str | None
    author_login: str | None


def _author(fields: Mapping[str, Any]) -> _PullAuthor:
    """The author of one pull request node. The settings and the REST API write the login of a
    bot with the end `[bot]`, and GraphQL gives it with no such end and with the type `Bot`. So
    the login of a `Bot` gets that end here. Only an author of the type `Bot` has a login with
    that end: a user whose login is equal to the name of a trusted bot is no bot."""
    association = fields.get("authorAssociation")
    author = _mapping(fields.get("author"))
    login = author.get("login")
    is_bot = author.get("__typename") == _BOT_TYPE
    if not isinstance(login, str) or not login or (login.endswith(_BOT_SUFFIX) and not is_bot):
        login = None
    elif is_bot and not login.endswith(_BOT_SUFFIX):
        login = f"{login}{_BOT_SUFFIX}"
    return _PullAuthor(association if isinstance(association, str) else None, login)


def _open_pull(node: Any) -> OpenPull | None:
    """One pull request of a GraphQL page, or None when the node has no number. The plan mark
    comes from the title of each pull request. The title itself stays only for a pull request of
    a trusted author."""
    fields = _mapping(node)
    number = fields.get("number")
    if not isinstance(number, int):
        return None
    title = mask_secrets(str(fields.get("title") or ""))
    plan = commit_type(title) == _PLAN_TYPE and commit_scope(title) in _PLAN_SCOPES
    if not is_trusted(_author(fields)):
        title = TITLE_LEFT_OUT
    return OpenPull(
        number=number,
        title=title,
        state=str(fields.get("state") or "").lower(),
        files=_file_paths(fields.get("files")),
        plan=plan,
    )


def open_pulls(reads: PullReads, repo: str) -> OpenPulls:
    """The open pull requests of `repo` (`owner/name`), with the files each changes, in one
    GraphQL request for each `PULL_PAGE_SIZE` pull requests."""
    owner, _, name = repo.partition("/")
    if not owner or not name:
        return OpenPulls((), 0)
    pulls: list[OpenPull] = []
    cursor: str | None = None
    requests = 0
    while True:
        answer = reads.graphql(_OPEN_PULLS_QUERY, {"owner": owner, "name": name, "cursor": cursor})
        requests += 1
        connection = _pull_connection(answer)
        nodes = connection.get("nodes")
        if isinstance(nodes, list):
            pulls.extend(pull for node in nodes if (pull := _open_pull(node)) is not None)
        page = _mapping(connection.get("pageInfo"))
        cursor = page.get("endCursor") if page.get("hasNextPage") else None
        if not isinstance(cursor, str) or not cursor:
            break
    return OpenPulls(tuple(pulls), requests)


__all__ = [
    "PULL_PAGE_SIZE",
    "OpenPull",
    "OpenPulls",
    "PullReads",
    "open_pulls",
]
