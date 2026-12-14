"""GitHub write guard tests for roadmap Service preview mode (#9558)."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from devops_cli.core.process import GitHubIdentity
from devops_cli.exceptions.git import GitHubApiAccessRefusedError
from devops_cli.github import rate_limiter
from devops_cli.github.api_guard import require_gh_api_access, require_preview_write_allowed
from devops_cli.github.client import GitHubClient
from devops_cli.github.session import GitHubSession
from tests.support.fakes.github import GitHubApiFake, github_json


def test_preview_mode_refuses_github_post_before_transport_and_logs_warning(
    github_api: GitHubApiFake,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """In preview mode, a POST request through `GitHubClient` raises `GitHubApiAccessRefusedError`
    before the transport records any request, and logs one WARNING with method and path."""
    config(service={"repos": ["example-org/project"], "preview": True})
    session = GitHubSession(GitHubIdentity("preview-test"))
    client = GitHubClient(session)

    with (
        caplog.at_level(logging.WARNING, logger="devops_cli.github.api_guard"),
        pytest.raises(GitHubApiAccessRefusedError) as exc_info,
    ):
        client.create_issue("example-org/project", title="test", body="body", labels=[])

    assert exc_info.value.details["route_class"] == "preview_mode"
    assert exc_info.value.details["method"] == "POST"
    assert exc_info.value.details["endpoint"] == "repos/example-org/project/issues"
    assert github_api.requested == []
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "POST" in warnings[0]
    assert "issues" in warnings[0]
    session.close()


def test_preview_mode_allows_read_requests_and_blocks_graphql_mutations(
    github_api: GitHubApiFake,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Preview mode allows GET reads and GraphQL queries, while refusing GraphQL mutations."""
    config(service={"repos": ["example-org/project"], "preview": True})
    github_api.route(
        "GET",
        "/repos/example-org/project/issues/1",
        github_json({"number": 1, "title": "ok", "state": "open", "body": ""}),
    )
    rate_limiter.identity_rate_limiter("preview-read").update_quota(
        "core", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    session = GitHubSession(GitHubIdentity("preview-read"))
    try:
        data = session.rest("GET", "/repos/example-org/project/issues/1")
        assert data["number"] == 1

        # GraphQL read query is permitted by the preview write guard.
        require_preview_write_allowed(
            "POST", "/graphql", body={"query": "query { viewer { login } }"}
        )

        with (
            caplog.at_level(logging.WARNING, logger="devops_cli.github.api_guard"),
            pytest.raises(GitHubApiAccessRefusedError) as exc_info,
        ):
            session.rest(
                "POST",
                "/graphql",
                body={"query": "mutation { addComment(input: {}) { clientMutationId } }"},
            )
    finally:
        session.close()

    assert exc_info.value.details["route_class"] == "preview_mode"
    assert exc_info.value.details["endpoint"] == "graphql"
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "POST" in warnings[0]
    assert "graphql" in warnings[0]


def test_preview_mode_guard_blocks_gh_api_writes_and_allows_when_preview_false(
    config: Callable[..., Path],
) -> None:
    """`require_gh_api_access` refuses writes in preview mode and allows them when preview is false."""
    config(service={"repos": ["example-org/project"], "preview": True})
    with pytest.raises(GitHubApiAccessRefusedError) as exc_info:
        require_gh_api_access("POST", "repos/example-org/project/issues")
    assert exc_info.value.details["route_class"] == "preview_mode"

    with pytest.raises(GitHubApiAccessRefusedError) as fallback_exc:
        require_gh_api_access("DELETE", "repos/example-org/project/deployments/1")
    assert fallback_exc.value.details["route_class"] == "preview_mode"

    config(service={"repos": ["example-org/project"], "preview": False})
    require_preview_write_allowed("POST", "repos/example-org/project/issues")
