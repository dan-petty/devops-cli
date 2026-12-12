"""CLI tests for `devops roadmap step pages-health` (#5154)."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.roadmap_job_result import stderr_result_fields

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]


def test_roadmap_step_help_lists_pages_health(cli: Cli) -> None:
    """Verify `devops roadmap step --help` lists `pages-health` (#5154)."""
    result = cli("roadmap", "step", "--help")

    assert result.exit_code == 0
    assert "pages-health" in result.output


def test_pages_health_cli_dry_run_sends_no_requests(cli: Cli, github_api: GitHubApiFake) -> None:
    """Verify `--dry-run` prints planned requests and sends 0 network requests (#5154)."""
    result = cli("roadmap", "step", "pages-health", "--repo", "octo/repo", "--dry-run")

    assert result.exit_code == 0
    assert github_api.requested == []
    assert "repos/octo/repo/pages" in result.output


def test_pages_health_cli_exits_1_naming_lychee_when_missing(
    cli: Cli,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify missing `lychee` binary exits 1 naming `lychee` (#5154)."""
    monkeypatch.setenv("PATH", str(tmp_path))
    github_api.route(
        "GET",
        "/repos/octo/repo/pages",
        github_json(
            {
                "status": "built",
                "html_url": "https://octo.github.io/repo/",
                "build_type": "workflow",
            }
        ),
    )
    github_api.route(
        "GET", "/repos/octo/repo/contents/.github/workflows", github_json([], status=404)
    )
    github_api.route(
        "GET",
        "https://octo.github.io/repo/",
        httpx2.Response(200, text="<html><head></head><body></body></html>"),
    )

    result = cli("roadmap", "step", "pages-health", "--repo", "octo/repo")

    assert result.exit_code == 1
    assert "lychee" in result.output.lower()
    assert [(line["job"], line["result"]) for line in stderr_result_fields(result.stderr)] == [
        ("pages_health", "failed")
    ]


def test_pages_health_cli_refuses_dry_run_and_confirm(cli: Cli) -> None:
    """Verify `--dry-run` with `--confirm` exits 1 without sending requests (#5154)."""
    result = cli("roadmap", "step", "pages-health", "--repo", "octo/repo", "--dry-run", "--confirm")

    assert result.exit_code == 1


def test_pages_health_cli_refuses_invalid_repo(cli: Cli) -> None:
    """Verify an invalid `--repo` without owner/name exits 1 (#5154)."""
    result = cli("roadmap", "step", "pages-health", "--repo", "invalid-repo")

    assert result.exit_code == 1
    assert "owner/name" in result.output


def test_pages_health_cli_writes_json_when_pages_absent(
    cli: Cli,
    github_api: GitHubApiFake,
) -> None:
    """Verify live invocation writes structured JSON when Pages returns 404 (#5154)."""
    import json

    github_api.route(
        "GET", "/repos/octo/repo/pages", github_json({"message": "Not Found"}, status=404)
    )

    result = cli("roadmap", "step", "pages-health", "--repo", "octo/repo")

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["repo"] == "octo/repo"
    assert payload["groups"] == []
    assert [
        {
            name: line[name]
            for name in ("job", "repo", "result", "groups", "filed", "edited", "closed")
        }
        for line in stderr_result_fields(result.stderr)
    ] == [
        {
            "job": "pages_health",
            "repo": "octo/repo",
            "result": "planned",
            "groups": "0",
            "filed": "0",
            "edited": "0",
            "closed": "0",
        }
    ]


def test_a_refused_pages_request_names_the_repository_and_status_and_writes_failed(
    cli: Cli,
    github_api: GitHubApiFake,
) -> None:
    """GitHub refuses the Pages read of a repository with HTTP 403: the command exits 1, its error
    names the repository and the status, and the result line is `failed` (#8889)."""
    github_api.route(
        "GET",
        "/repos/octo/repo/pages",
        github_json({"message": "Resource not accessible by integration"}, status=403),
    )

    result = cli("roadmap", "step", "pages-health", "--repo", "octo/repo")

    assert (
        result.exit_code,
        "/repos/octo/repo/pages" in result.output,
        "403" in result.output,
        [(line["job"], line["result"]) for line in stderr_result_fields(result.stderr)],
    ) == (1, True, True, [("pages_health", "failed")])


def _route_one_page_site(github_api: GitHubApiFake) -> None:
    """A workflow-built site with no deploy workflow and a sitemap of one page."""
    site = "https://octo.github.io/repo/"
    github_api.route(
        "GET",
        "/repos/octo/repo/pages",
        github_json({"status": "built", "html_url": site, "build_type": "workflow"}),
    )
    github_api.route(
        "GET", "/repos/octo/repo/contents/.github/workflows", github_json([], status=404)
    )
    github_api.route("GET", site, httpx2.Response(200, text="<html><body></body></html>"))
    github_api.route(
        "GET",
        f"{site}sitemap.xml",
        httpx2.Response(200, text=f"<urlset><url><loc>{site}</loc></url></urlset>"),
    )


def test_a_lychee_timeout_exits_1_with_the_named_error_and_writes_failed(
    cli: Cli,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """A lychee run past its time limit ends the command with exit 1, an error that names lychee
    and no unexpected error, and the result line is `failed` (#8889)."""
    _route_one_page_site(github_api)
    process_fake.answer(
        "/usr/local/bin/lychee",
        ProcessAnswer(side_effect=subprocess.TimeoutExpired(cmd=["lychee"], timeout=900.0)),
    )

    result = cli("roadmap", "step", "pages-health", "--repo", "octo/repo")

    assert (
        result.exit_code,
        "Could not audit Pages health: lychee did not finish" in result.output,
        "UNEXPECTED_ERROR" in result.output,
        [(line["job"], line["result"]) for line in stderr_result_fields(result.stderr)],
    ) == (1, True, False, [("pages_health", "failed")])


def test_a_lychee_run_error_exits_1_with_the_named_error_and_writes_failed(
    cli: Cli,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """lychee exit code 1 with no report, as when a sitemap page answers 404, ends the command with
    exit 1, an error that names lychee and its exit code, and the result line is `failed`. The
    run does not end as a clean run with zero findings (#8889)."""
    _route_one_page_site(github_api)
    process_fake.answer(
        "/usr/local/bin/lychee",
        ProcessAnswer(
            returncode=1,
            stdout="",
            stderr="Error: Cannot read input content from URL: status code 404 Not Found",
        ),
    )

    result = cli("roadmap", "step", "pages-health", "--repo", "octo/repo")

    assert (
        result.exit_code,
        "Could not audit Pages health: lychee failed (exit code 1)" in result.output,
        "UNEXPECTED_ERROR" in result.output,
        [(line["job"], line["result"]) for line in stderr_result_fields(result.stderr)],
    ) == (1, True, False, [("pages_health", "failed")])
