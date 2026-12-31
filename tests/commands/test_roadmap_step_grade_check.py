"""CLI tests for `devops roadmap step grade-check` (#5173)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest

from tests.support.fakes.github import GitHubApiFake
from tests.support.fakes.http import WebFake

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]


def test_roadmap_step_help_lists_grade_check(cli: Cli) -> None:
    """Verify `devops roadmap step --help` lists `grade-check` (#5173)."""
    result = cli("roadmap", "step", "--help")

    assert result.exit_code == 0
    assert "grade-check" in result.output


def test_grade_check_cli_dry_run_sends_no_requests(cli: Cli, github_api: GitHubApiFake) -> None:
    """Verify `--dry-run` prints planned requests and sends 0 network requests (#5173)."""
    result = cli("roadmap", "step", "grade-check", "--repo", "octo/repo", "--dry-run")

    assert result.exit_code == 0
    assert github_api.requested == []
    assert "grade-check" in result.output


def test_grade_check_cli_refuses_dry_run_and_confirm(cli: Cli) -> None:
    """Verify `--dry-run` with `--confirm` exits 1 (#5173)."""
    result = cli("roadmap", "step", "grade-check", "--repo", "octo/repo", "--dry-run", "--confirm")

    assert result.exit_code == 1


def test_grade_check_cli_refuses_invalid_repo(cli: Cli) -> None:
    """Verify an invalid `--repo` without owner/name exits 1 (#5173)."""
    result = cli("roadmap", "step", "grade-check", "--repo", "invalid-repo")

    assert result.exit_code == 1
    assert "owner/name" in result.output


def test_grade_check_cli_writes_json_result_on_off_mode(
    cli: Cli, config: Callable[..., Any]
) -> None:
    """Verify `grade-check` emits one JSON result line when running (#5173)."""
    config({"roadmap": {"grade_check": {"mode": "off"}}})
    result = cli("roadmap", "step", "grade-check", "--repo", "octo/repo")

    assert result.exit_code == 0
    assert "job=grade_check" in result.output
    payload = json.loads(result.output.splitlines()[-1])
    assert payload["job"] == "grade_check"
    assert payload["repo"] == "octo/repo"


def test_grade_check_cli_all_flag_and_error_handling(
    cli: Cli, config: Callable[..., Any], github_api: GitHubApiFake
) -> None:
    """Verify `--all`, mutual exclusion with `--repo`, empty repos, and CLI errors (#5173)."""
    import httpx2

    both = cli("roadmap", "step", "grade-check", "--all", "--repo", "octo/repo")
    assert both.exit_code == 1

    config({"service": {"repos": []}})
    empty = cli("roadmap", "step", "grade-check", "--all")
    assert empty.exit_code == 1

    config(
        {
            "service": {"repos": ["octo/one", "octo/two"]},
            "roadmap": {"grade_check": {"mode": "off"}},
        }
    )
    multi = cli("roadmap", "step", "grade-check", "--all")
    assert multi.exit_code == 0
    assert "octo/one" in multi.output
    assert "octo/two" in multi.output

    config({"roadmap": {"grade_check": {"mode": "plan"}}})
    github_api.serve(lambda req: httpx2.Response(500, text="loki down"))
    failed = cli(
        "roadmap",
        "step",
        "grade-check",
        "--repo",
        "octo/repo",
        "--loki-url",
        "http://loki.example.invalid:3100",
    )
    assert failed.exit_code == 1
    assert "Could not run grade-check" in failed.output


def test_grade_check_cli_dry_run_prints_loki_url_directly(
    cli: Cli, github_api: GitHubApiFake
) -> None:
    """`--dry-run --loki-url` prints the direct Loki endpoint instead of `api.github.com` (#8865)."""
    result = cli(
        "roadmap",
        "step",
        "grade-check",
        "-R",
        "dan-petty/devops-cli",
        "--loki-url",
        "http://loki.example.invalid:3100",
        "--dry-run",
    )

    assert result.exit_code == 0
    assert github_api.requested == []
    assert "http://loki.example.invalid:3100/loki/api/v1/query" in result.output
    assert "api.github.com/loki" not in result.output


def test_a_loki_url_with_no_host_is_refused_naming_the_option(cli: Cli, web: WebFake) -> None:
    """`--loki-url https:/example.org` stops before a request, naming `--loki-url`."""
    result = cli(
        "roadmap",
        "step",
        "grade-check",
        "--repo",
        "example/project",
        "--loki-url",
        "https:/example.org",
    )

    assert (result.exit_code, web.sent) == (1, [])
    assert "Invalid --loki-url" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output


def test_a_prometheus_url_with_no_host_is_refused_naming_the_option(cli: Cli, web: WebFake) -> None:
    """`--prometheus-url https:/example.org` stops before a request, naming the option."""
    web.serve(
        lambda request: httpx2.Response(
            200,
            json={"status": "success", "data": {"resultType": "vector", "result": []}},
        )
    )

    result = cli(
        "roadmap",
        "step",
        "grade-check",
        "--repo",
        "example/project",
        "--loki-url",
        "http://loki.test:3100",
        "--prometheus-url",
        "https:/example.org",
    )

    assert (result.exit_code, web.sent) == (1, [])
    assert "Invalid --prometheus-url" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output
