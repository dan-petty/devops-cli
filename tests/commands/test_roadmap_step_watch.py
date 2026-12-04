"""`devops roadmap step watch`: command tests for roadmap step watch, which reads one pull request
once and prints its verdict (#5021, #8502)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessFake

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]

_PULL = "https://api.github.com/repos/owner/repo/pulls/42"


def test_watch_cmd_missing_pull_exits_one(cli: Cli) -> None:
    result = cli("roadmap", "step", "watch", "--repo", "owner/repo")
    assert result.exit_code == 1
    assert "Pass --pull" in result.output


def test_watch_cmd_outputs_json(
    cli: Cli, github_api_and_gh: tuple[GitHubApiFake, ProcessFake], clock: ClockFake
) -> None:
    api, _gh = github_api_and_gh
    api.route(
        "GET",
        "/repos/owner/repo/pulls/42",
        github_json(
            {
                "state": "open",
                "draft": False,
                "merged": False,
                "head": {"sha": "a1b2c3d4e5f6"},
                "base": {"ref": "main"},
            }
        ),
    )
    api.route(
        "GET",
        "/repos/owner/repo/commits/a1b2c3d4e5f6/check-runs?per_page=100",
        github_json(
            {
                "total_count": 1,
                "check_runs": [
                    {
                        "name": "test",
                        "status": "completed",
                        "conclusion": "success",
                        "html_url": "https://example.com/check/1",
                    }
                ],
            }
        ),
    )

    result = cli("roadmap", "step", "watch", "--repo", "owner/repo", "--pull", "42")

    assert result.exit_code == 0, result.output
    lines = [
        line for line in result.output.strip().splitlines() if "watch" in line or "verdict" in line
    ]
    assert lines, "Expected json output"
    payload = json.loads(lines[-1])
    assert payload["verdict"] == "ready"
    assert payload["pull"] == 42
    assert clock.waits == []


def test_watch_cmd_dry_run_exits_zero(cli: Cli) -> None:
    result = cli(
        "roadmap",
        "step",
        "watch",
        "--repo",
        "owner/repo",
        "--pull",
        "42",
        "--dry-run",
    )
    assert result.exit_code == 0


def test_watch_cmd_invalid_repo_exits_one(cli: Cli) -> None:
    result = cli("roadmap", "step", "watch", "--repo", "invalid", "--pull", "42")
    assert result.exit_code == 1
    assert "Cannot resolve the repository" in result.output


@pytest.mark.usefixtures("github_api_and_gh", "clock")
def test_watch_cmd_refuses_poll_options(cli: Cli) -> None:
    """The step reads once, so it has no poll interval: the option is a usage error (#8502)."""
    result = cli(
        "roadmap", "step", "watch", "--repo", "owner/repo", "--pull", "42", "--interval", "5"
    )
    assert result.exit_code == 2, result.output


def test_watch_cmd_failure_exits_one(
    cli: Cli, github_api_and_gh: tuple[GitHubApiFake, ProcessFake], clock: ClockFake
) -> None:
    """A failed read of the pull request stops the step at once: GitHub has no pull request 42,
    so the fake answers 404 (#8502)."""
    api, _gh = github_api_and_gh

    result = cli("roadmap", "step", "watch", "--repo", "owner/repo", "--pull", "42")

    assert result.exit_code == 1
    assert "Could not watch PR #42" in result.output
    assert [r for r in api.requested if r.endswith(_PULL)] == [f"GET {_PULL}"]
    assert clock.waits == []
