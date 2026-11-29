"""CLI tests for `devops roadmap step pages-health` (#5154)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tests.support.fakes.github import GitHubApiFake, github_json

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
