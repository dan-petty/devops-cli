"""CLI tests for `devops roadmap step grade-check` (#5173)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from tests.support.fakes.github import GitHubApiFake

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
