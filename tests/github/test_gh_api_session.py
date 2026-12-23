"""Unit tests for `GhApiSession` (#11148)."""

from __future__ import annotations

import json

import pytest

from devops_cli.exceptions.git import (
    GitHubNotFoundError,
    GitHubOperationError,
    GitHubUnauthenticatedError,
)
from devops_cli.github.gh_api_session import GhApiSession
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake


def _http_page(body: object, *, next_url: str | None = None) -> str:
    """Format a `gh api --include` response with an optional `Link: rel=\"next\"` header."""
    headers = ["HTTP/2.0 200 OK", "Content-Type: application/json"]
    if next_url is not None:
        headers.append(f'Link: <{next_url}>; rel="next"')
    return "\r\n".join(headers) + "\r\n\r\n" + json.dumps(body)


def _answer_api(process_fake: ProcessFake, handler: object) -> None:
    """Answer `gh api rate_limit` for pacing and dispatch all other `gh api` calls to `handler`."""
    import time

    rate_limit = json.dumps(
        {
            "resources": {
                "core": {"remaining": 5000, "reset": int(time.time()) + 3600, "limit": 5000}
            }
        }
    )

    def dispatch(call: ProcessCall) -> ProcessAnswer:
        if call.argv[:3] == ("gh", "api", "rate_limit"):
            return ProcessAnswer(stdout=rate_limit)
        if callable(handler):
            return handler(call)  # type: ignore[return-value]
        assert isinstance(handler, ProcessAnswer)
        return handler

    process_fake.answer(("gh", "api"), dispatch)


def _api_calls(process_fake: ProcessFake) -> list[ProcessCall]:
    return [call for call in process_fake.calls if call.argv[:3] != ("gh", "api", "rate_limit")]


def test_rest_get_and_post_use_gh_api(process_fake: ProcessFake, clock: object) -> None:
    """`rest` strips leading slashes, passes JSON on stdin for POST, and decodes JSON output."""
    _ = clock
    _answer_api(process_fake, ProcessAnswer(stdout='{"ok": true}'))
    session = GhApiSession()

    assert session.rest("GET", "/repos/owner/repo") == {"ok": True}
    assert session.rest("POST", "/repos/owner/repo/issues/1/comments", body={"body": "hi"}) == {
        "ok": True
    }
    first, second = _api_calls(process_fake)
    assert first.argv == ("gh", "api", "--method", "GET", "repos/owner/repo")
    assert second.argv == (
        "gh",
        "api",
        "--method",
        "POST",
        "--input",
        "-",
        "repos/owner/repo/issues/1/comments",
    )
    assert json.loads(str(second.stdin or "")) == {"body": "hi"}


def test_paginate_follows_next_link_lazily_with_iterable_key(
    process_fake: ProcessFake, clock: object
) -> None:
    """`paginate` reads one page at a time via `--include` and follows `rel=\"next\"`."""
    _ = clock

    def answer(call: ProcessCall) -> ProcessAnswer:
        endpoint = call.argv[-1]
        if endpoint == "repos/owner/repo/runs?per_page=2":
            return ProcessAnswer(
                stdout=_http_page(
                    {"workflow_runs": [{"id": 1}, {"id": 2}]},
                    next_url="https://api.github.com/repos/owner/repo/runs?per_page=2&page=2",
                )
            )
        if endpoint == "repos/owner/repo/runs?per_page=2&page=2":
            return ProcessAnswer(stdout=_http_page({"workflow_runs": [{"id": 3}]}))
        raise AssertionError(f"Unexpected endpoint: {endpoint}")

    _answer_api(process_fake, answer)
    items = GhApiSession().paginate(
        "/repos/owner/repo/runs?per_page=2", iterable_key="workflow_runs"
    )
    assert next(items) == {"id": 1}
    assert len(_api_calls(process_fake)) == 1
    assert list(items) == [{"id": 2}, {"id": 3}]
    assert len(_api_calls(process_fake)) == 2


def test_rest_maps_404_auth_and_generic_errors(process_fake: ProcessFake, clock: object) -> None:
    """Non-zero `gh api` exits raise typed GitHub errors with the stderr cause."""
    _ = clock
    session = GhApiSession()

    _answer_api(
        process_fake,
        ProcessAnswer(returncode=1, stderr="gh: Not Found (HTTP 404)\n"),
    )
    with pytest.raises(GitHubNotFoundError, match="HTTP 404"):
        session.rest("GET", "/repos/owner/repo/missing")

    _answer_api(
        process_fake,
        ProcessAnswer(returncode=1, stderr="gh: Bad credentials (HTTP 401)\n"),
    )
    with pytest.raises(GitHubUnauthenticatedError) as auth_err:
        session.rest("GET", "/repos/owner/repo/private")
    assert auth_err.value.exit_code == 1

    _answer_api(
        process_fake,
        ProcessAnswer(returncode=1, stderr="gh: Unprocessable Entity (HTTP 422)\n"),
    )
    with pytest.raises(GitHubOperationError, match="HTTP 422"):
        session.rest("GET", "/repos/owner/repo/boom")
