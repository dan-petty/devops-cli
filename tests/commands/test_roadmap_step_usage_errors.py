"""CLI tests for `devops roadmap step usage-errors` and `by_design` hints (#8887)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest

from devops_cli import __version__
from devops_cli.github import rate_limiter
from devops_cli.telemetry.usage_errors import LOG_BODY
from tests.support.fakes.github import github_json, quota_headers
from tests.support.fakes.http import WebFake

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]


def test_roadmap_step_help_lists_usage_errors(cli: Cli) -> None:
    """Verify `devops roadmap step --help` lists `usage-errors` (#8887)."""
    result = cli("roadmap", "step", "--help")

    assert result.exit_code == 0
    assert "usage-errors" in result.output


def test_usage_errors_cli_dry_run_sends_zero_requests(
    cli: Cli,
    web: WebFake,
    config: Callable[..., Any],
) -> None:
    """Verify `--dry-run` prints planned requests and sends zero network requests (#8887)."""
    config(loki={"url": "http://127.0.0.1:3100"})
    result = cli("roadmap", "step", "usage-errors", "--repo", "example/project", "--dry-run")

    assert result.exit_code == 0
    assert web.sent == []
    assert "example/project" in result.output


def test_usage_errors_cli_refuses_dry_run_and_confirm(cli: Cli) -> None:
    """Verify `--dry-run` with `--confirm` exits 1 without sending requests (#8887)."""
    result = cli(
        "roadmap",
        "step",
        "usage-errors",
        "--repo",
        "example/project",
        "--dry-run",
        "--confirm",
    )

    assert result.exit_code == 1


def test_usage_errors_cli_refuses_invalid_repo(cli: Cli) -> None:
    """Verify invalid `--repo` without owner/name exits 1 (#8887)."""
    result = cli("roadmap", "step", "usage-errors", "--repo", "invalid-repo")

    assert result.exit_code == 1
    assert "owner/name" in result.output


def test_usage_errors_cli_runs_and_writes_json_line(
    cli: Cli,
    web: WebFake,
    clock: Any,
) -> None:
    """Verify live CLI invocation reads Loki via WebFake and emits one JSON line (#8887)."""
    _ = clock
    rate_limiter.get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 600.0
    )
    line = json.dumps(
        {
            "body": LOG_BODY,
            "attributes": {
                "usage.kind": "unknown_option",
                "usage.command_path": "pr view",
                "usage.name": "--bad-opt",
                "usage.suggestion": "--json",
                "usage.hinted": False,
                "usage.caller": "agent",
                "usage.agent_tool": "codex",
                "usage.version": __version__,
            },
        }
    )
    ts = str(int(datetime.now(tz=UTC).timestamp() * 1e9))

    def _route(req: httpx2.Request) -> httpx2.Response:
        if req.url.path == "/loki/api/v1/query_range":
            return httpx2.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "resultType": "streams",
                        "result": [
                            {"stream": {"service_name": "devops-cli"}, "values": [[ts, line]]}
                        ],
                    },
                },
            )
        return github_json(
            {"total_count": 0, "incomplete_results": False, "items": []},
            headers=quota_headers(30, resource="search"),
        )

    web.serve(_route)

    result = cli(
        "roadmap",
        "step",
        "usage-errors",
        "--repo",
        "example/project",
        "--loki-url",
        "http://127.0.0.1:3100",
    )

    assert result.exit_code == 0
    payload = json.loads(result.output.strip())
    assert payload["repo"] == "example/project"
    assert payload["mode"] == "plan"


def test_a_loki_url_with_no_host_is_refused_naming_the_option(cli: Cli, web: WebFake) -> None:
    """`--loki-url https:/example.org` stops before a request, naming `--loki-url`."""
    result = cli(
        "roadmap",
        "step",
        "usage-errors",
        "--repo",
        "example/project",
        "--loki-url",
        "https:/example.org",
    )

    assert (result.exit_code, web.sent) == (1, [])
    assert "Invalid --loki-url" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output


@pytest.mark.parametrize(
    ("argv", "expected_snippet"),
    [
        (("ci",), "make lint"),
        (("pr", "wait"), "devops pr monitor"),
        (("gh", "pr", "wait"), "devops pr monitor"),
    ],
)
def test_removed_ci_and_wait_print_by_design_hints(
    cli: Cli,
    argv: tuple[str, ...],
    expected_snippet: str,
) -> None:
    """`devops ci`, `devops pr wait`, and `devops gh pr wait` exit 2 and show `by_design` hints."""
    result = cli(*argv)

    assert result.exit_code == 2
    assert expected_snippet in result.output
