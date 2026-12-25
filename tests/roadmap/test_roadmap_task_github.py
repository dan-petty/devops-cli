"""Tests for the GitHub read tools of the task agent, with a stub client (#10768)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.messages import ToolReturn

from devops_cli.exceptions.git import GitHubNotFoundError
from devops_cli.github.client import CommentView, IssueView, PullRequestFilePatch, PullStatus
from devops_cli.roadmap.task_agent import task_tools
from devops_cli.roadmap.task_github import TaskGitHubTools
from devops_cli.roadmap.trust import TITLE_LEFT_OUT

REPO = "acme/app"
OTHER = "acme/other"
OUTSIDE = "evil/secret"
WRITE_WORDS = ("write", "edit", "create", "post", "comment", "close", "delete", "update", "shell")


class StubClient:
    """The read calls of the GitHub client that the tools use, with a log of each call."""

    def __init__(self, body: str = "The body.", association: str = "OWNER") -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.body = body
        self.association = association

    def get_issue(self, repo: str, number: int) -> IssueView:
        self.calls.append(("get_issue", repo, number))
        if number == 404:
            raise GitHubNotFoundError(f"no issue {number}")
        return IssueView.model_validate(
            {
                "number": number,
                "title": "Parse TOML",
                "state": "open",
                "body": self.body,
                "comments": 1,
                "author_association": self.association,
                "labels": [{"name": "type/task"}],
                "pull_request": {"url": "x"} if number == 9 else None,
            }
        )

    def get_issue_comments(
        self, repo: str, number: int, *, total: int | None = None
    ) -> list[CommentView]:
        self.calls.append(("get_issue_comments", repo, number))
        return [
            CommentView.model_validate(
                {
                    "body": "A comment. token: sk-not-a-real-key",
                    "user": {"login": "ann"},
                    "author_association": self.association,
                }
            )
        ]

    def get_pull_status(self, repo: str, number: int) -> PullStatus:
        self.calls.append(("get_pull_status", repo, number))
        return PullStatus.model_validate(
            {
                "state": "open",
                "title": "Add parser",
                "body": self.body,
                "author_association": self.association,
                "head": {"sha": "abc123", "ref": "feat/x"},
                "labels": [{"name": "feat"}],
            }
        )

    def get_pull_files(self, repo: str, number: int) -> list[PullRequestFilePatch]:
        self.calls.append(("get_pull_files", repo, number))
        return [PullRequestFilePatch(filename="src/a.py", status="modified", patch="SECRET PATCH")]

    def search_open_items(self, repo: str, terms: str, *, limit: int) -> list[Any]:
        self.calls.append(("search_open_items", repo, terms, limit))
        from devops_cli.github.client import OpenItem

        return [
            OpenItem(number=n, title=f"Item {n}", state="open", author_association=self.association)
            for n in range(1, limit + 5)
        ]


class StubSession:
    """A session with the client and the paginated reads of checks and review comments."""

    def __init__(self, client: StubClient) -> None:
        self.client = client
        self.paths: list[str] = []

    def paginate(self, path: str, *, iterable_key: str | None = None) -> Iterator[Any]:
        self.paths.append(path)
        if "check-runs" in path:
            yield {
                "name": "lint",
                "status": "completed",
                "conclusion": "success",
                "id": 1,
                "started_at": "2026-12-19T10:00:00Z",
                "html_url": "https://example.com/run/1",
            }
        elif "/pulls/" in path and path.split("?")[0].endswith("/comments"):
            yield {
                "user": {"login": "bob"},
                "path": "src/a.py",
                "body": "Rename this.",
                "author_association": self.client.association,
            }


def _tools(
    client: StubClient | None = None, max_chars: int = 8000
) -> tuple[TaskGitHubTools, StubClient]:
    stub = client or StubClient()
    return TaskGitHubTools(StubSession(stub), repo=REPO, allowed=[OTHER], max_chars=max_chars), stub  # type: ignore[arg-type]


def _text(answer: ToolReturn) -> str:
    return str(answer.return_value)


def _error(answer: ToolReturn) -> bool:
    meta = answer.metadata
    return meta == "error" or (isinstance(meta, dict) and meta.get("outcome") == "error")


def test_read_issue_returns_the_fields_and_the_comments_masked() -> None:
    tools, stub = _tools()

    text = _text(tools.read_issue(12))

    for part in ("#12", "Parse TOML", "open", "type/task", "The body.", "ann", "A comment."):
        assert part in text
    assert "sk-not-a-real-key" not in text
    assert ("get_issue", REPO, 12) in stub.calls


def test_the_text_of_an_account_with_no_write_access_is_left_out() -> None:
    """The reply of the agent becomes writes, so no other account may give it text (#11368)."""
    tools, _ = _tools(StubClient(association="NONE"))

    issue = _text(tools.read_issue(12))
    pull = _text(tools.read_pull_request(7))
    found = _text(tools.search_issues("toml", limit=2))

    for text in (issue, pull, found):
        assert TITLE_LEFT_OUT in text
        for part in (
            "Parse TOML",
            "Add parser",
            "The body.",
            "A comment.",
            "Rename this.",
            "Item ",
            "src/a.py",
            "lint",
        ):
            assert part not in text
    assert "1 comment(s) of accounts with no write access are left out." in issue
    assert "body left out" in pull
    assert "Changed files (1): names left out" in pull
    assert "Checks (1): names left out" in pull
    assert "success" in pull or "pass" in pull


def test_a_trusted_review_comment_gives_no_file_name_of_an_outside_pull_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The branch sets the name of the file that the comment is on (#11368)."""
    client = StubClient()
    pull = client.get_pull_status(REPO, 7).model_copy(update={"author_association": "NONE"})
    monkeypatch.setattr(client, "get_pull_status", lambda *_: pull)
    tools, _ = _tools(client)

    text = _text(tools.read_pull_request(7))

    assert "Rename this." in text
    assert "src/a.py" not in text


def test_read_issue_in_a_listed_repository_is_allowed() -> None:
    tools, stub = _tools()

    tools.read_issue(3, repo=OTHER)

    assert ("get_issue", OTHER, 3) in stub.calls


def test_read_issue_in_a_repository_outside_the_list_is_refused_with_no_request() -> None:
    tools, stub = _tools()

    answer = tools.read_issue(3, repo=OUTSIDE)

    assert _error(answer)
    assert OUTSIDE in _text(answer)
    assert "service.repos" in _text(answer)
    assert stub.calls == []


@pytest.mark.parametrize("repo", ["not a repo", "../x/y", "a/b/c"])
def test_a_malformed_repository_is_refused(repo: str) -> None:
    tools, stub = _tools()

    assert _error(tools.read_pull_request(1, repo=repo))
    assert stub.calls == []


def test_read_issue_that_is_missing_answers_as_text() -> None:
    tools, _ = _tools()

    answer = tools.read_issue(404)

    assert _error(answer)


def test_read_issue_of_a_pull_request_points_to_the_pull_request_tool() -> None:
    tools, _ = _tools()

    answer = tools.read_issue(9)

    assert _error(answer)
    assert "read_pull_request" in _text(answer)


def test_read_pull_request_returns_state_checks_review_comments_and_file_names() -> None:
    tools, stub = _tools()

    text = _text(tools.read_pull_request(7))

    for part in ("Add parser", "open", "The body.", "lint", "bob", "Rename this.", "src/a.py"):
        assert part in text
    assert "SECRET PATCH" not in text
    assert ("get_pull_status", REPO, 7) in stub.calls


def test_a_body_over_the_limit_is_cut_and_says_so() -> None:
    tools, _ = _tools(StubClient(body="word " * 2000), max_chars=300)

    answer = tools.read_issue(1)

    assert len(_text(answer)) < 600
    assert "left out" in _text(answer)
    assert isinstance(answer.metadata, dict)
    assert answer.metadata.get("cut")


def test_search_issues_returns_at_most_the_limit_and_searches_the_repository() -> None:
    tools, stub = _tools()

    text = _text(tools.search_issues("toml parser", limit=3))

    assert text.count("Item ") == 3
    assert ("search_open_items", REPO, "toml parser", 3) in stub.calls


def test_search_issues_caps_a_large_limit() -> None:
    tools, stub = _tools()

    tools.search_issues("x", limit=10_000)

    assert stub.calls[0][3] <= 30


def test_search_issues_outside_the_list_is_refused() -> None:
    tools, stub = _tools()

    assert _error(tools.search_issues("x", repo=OUTSIDE))
    assert stub.calls == []


def test_the_tools_call_read_methods_only() -> None:
    tools, stub = _tools()

    tools.read_issue(1)
    tools.read_pull_request(2)
    tools.search_issues("x")

    assert {call[0] for call in stub.calls} <= {
        "get_issue",
        "get_issue_comments",
        "get_pull_status",
        "get_pull_files",
        "search_open_items",
    }


def test_the_task_tool_set_offers_the_read_tools_and_no_write_tool(tmp_path: Path) -> None:
    github = TaskGitHubTools(StubSession(StubClient()), repo=REPO, allowed=[], max_chars=100)  # type: ignore[arg-type]

    names = {tool.name for tool in task_tools(tmp_path, "0" * 40, github=github).tools()}

    assert {"read_issue", "read_pull_request", "search_issues", "read_file"} <= names
    assert not [n for n in names if any(word in n for word in WRITE_WORDS)]


def test_without_github_the_set_has_no_github_tool(tmp_path: Path) -> None:
    names = {tool.name for tool in task_tools(tmp_path, "0" * 40).tools()}

    assert not names & {"read_issue", "read_pull_request", "search_issues"}
