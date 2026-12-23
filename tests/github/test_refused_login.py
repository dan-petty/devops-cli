"""Tests that refused GitHub logins propagate from `GhCliClient.api` and `_check_run_pages` (#11170)."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from typing import Any

import pytest

from devops_cli.exceptions.git import GitHubUnauthenticatedError
from devops_cli.github.check_verdict import (
    read_check_runs,
    read_code_scanning_result_tools,
    read_pr_checks,
)
from devops_cli.github.client import GhCliClient
from devops_cli.github.metrics import (
    _read_item_ages,
    _read_json,
    reset_refused_paths,
)
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake


def _answer_gh_api(process_fake: ProcessFake, stderr: str) -> list[ProcessCall]:
    """Answer `gh api rate_limit` and fail every other `gh api` call with `stderr`."""
    rate_limit = json.dumps(
        {
            "resources": {
                "core": {"remaining": 5000, "reset": int(time.time()) + 3600, "limit": 5000}
            }
        }
    )
    calls: list[ProcessCall] = []

    def dispatch(call: ProcessCall) -> ProcessAnswer:
        if call.argv[:3] == ("gh", "api", "rate_limit"):
            return ProcessAnswer(stdout=rate_limit)
        calls.append(call)
        return ProcessAnswer(returncode=1, stderr=stderr)

    process_fake.answer(("gh", "api"), dispatch)
    return calls


def test_gh_cli_api_raises_unauthenticated_and_keeps_stderr(
    process_fake: ProcessFake, clock: object
) -> None:
    """`GhCliClient.api` classifies HTTP 401 as `GitHubUnauthenticatedError` with `details['stderr']`."""
    _ = clock
    stderr = "gh: Bad credentials (HTTP 401)\n"
    _answer_gh_api(process_fake, stderr)

    with pytest.raises(GitHubUnauthenticatedError) as raised:
        GhCliClient().api("repos/example/one/traffic/views")

    assert raised.value.details.get("stderr") == stderr


def test_metrics_traffic_read_stops_on_401_and_still_skips_integration_403(
    process_fake: ProcessFake, clock: object
) -> None:
    """HTTP 401 stops `_read_json` immediately; HTTP 403 integration refusal still returns None."""
    _ = clock
    reset_refused_paths()
    _answer_gh_api(process_fake, "gh: Bad credentials (HTTP 401)\n")
    with pytest.raises(GitHubUnauthenticatedError) as raised:
        _read_json(GhCliClient(), "repos/example/one/traffic/views", "traffic views")
    assert "401" in raised.value.message or raised.value.exit_code == 1

    reset_refused_paths()
    _answer_gh_api(
        process_fake,
        "gh: Resource not accessible by integration (HTTP 403)\n",
    )
    assert _read_json(GhCliClient(), "repos/example/one/traffic/views", "traffic views") is None
    reset_refused_paths()


class _RefusedSession:
    """Paginating session fake that raises `GitHubUnauthenticatedError`."""

    def paginate(self, path: str, *, iterable_key: str | None = None) -> Iterator[Any]:
        raise GitHubUnauthenticatedError(f"Bad credentials reading {path} ({iterable_key})")


def test_check_run_reads_propagate_refused_login() -> None:
    """`_check_run_pages` lets `GitHubUnauthenticatedError` propagate for all callers (#11170)."""
    session = _RefusedSession()

    with pytest.raises(GitHubUnauthenticatedError) as check_err:
        read_check_runs("owner", "repo", "deadbeef", session=session)
    assert "Bad credentials" in check_err.value.message

    with pytest.raises(GitHubUnauthenticatedError) as scan_err:
        read_code_scanning_result_tools("owner", "repo", "deadbeef", session=session)
    assert "Bad credentials" in scan_err.value.message


def test_read_pr_checks_fails_closed_on_refused_login() -> None:
    """`read_pr_checks` returns an unread reason and never passes after a refused login."""

    def refused_runner(_args: list[str], **_kwargs: Any) -> Any:
        from subprocess import CompletedProcess

        return CompletedProcess(
            args=["gh", "pr", "checks"],
            returncode=1,
            stdout="",
            stderr="gh: Bad credentials (HTTP 401)\n",
        )

    verdict = read_pr_checks(1, "owner/repo", runner=refused_runner)
    assert not verdict.is_passing
    assert verdict.exit_code == 1
    assert "401" in verdict.unread_reason


def test_metrics_item_ages_and_inbox_propagate_refused_login() -> None:
    """`_read_item_ages` and `failed_checks` let `GitHubUnauthenticatedError` propagate (#11170)."""
    from datetime import UTC, datetime

    class _RefusedStore:
        def items(self) -> list[Any]:
            raise GitHubUnauthenticatedError("Bad credentials")

    with pytest.raises(GitHubUnauthenticatedError) as age_err:
        _read_item_ages(
            _RefusedStore(),  # type: ignore[arg-type]
            "owner/repo",
            lambda: datetime.now(UTC),
        )
    assert "Bad credentials" in age_err.value.message

    store = GitHubRoadmapStore.__new__(GitHubRoadmapStore)
    store._repo = "owner/repo"
    store._listing_session = lambda: _RefusedSession()  # type: ignore[method-assign,assignment]
    with pytest.raises(GitHubUnauthenticatedError) as inbox_err:
        store.failed_checks("deadbeef")
    assert "Bad credentials" in inbox_err.value.message
