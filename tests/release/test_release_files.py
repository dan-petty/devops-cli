"""Tests for the release pull request file guard command (`devops_cli.release.release_files`, #7220)."""

from __future__ import annotations

from typing import Any

import pytest

from devops_cli.release.merge_candidate import RELEASE_FILES
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    pull_request_file_payload,
    route_compare_files,
)

REPO = "example/project"
BASE_REF = "main"
HEAD_SHA = "a" * 40


def _pull_detail(number: int = 41) -> dict[str, Any]:
    return {
        "number": number,
        "title": "chore(main): release 1.4.0",
        "state": "open",
        "draft": False,
        "user": {"login": "example-release[bot]"},
        "head": {
            "ref": "release-please--branches--main",
            "sha": HEAD_SHA,
            "repo": {"full_name": REPO},
        },
        "base": {"ref": BASE_REF, "sha": "b" * 40},
        "labels": [],
        "mergeable": True,
        "mergeable_state": "clean",
    }


def test_the_check_refuses_a_source_file(
    github_api: GitHubApiFake, capsys: pytest.CaptureFixture[str]
) -> None:
    """A release pull request changing a `src/` file fails with exit 1 naming that path."""
    from devops_cli.release.release_files import check_release_files

    github_api.route("GET", f"/repos/{REPO}/pulls/41", github_json(_pull_detail(41)))
    route_compare_files(
        github_api,
        REPO,
        BASE_REF,
        HEAD_SHA,
        pull_request_file_payload("src/devops_cli/main.py", status="modified"),
        merge_base="b" * 40,
    )

    exit_code = check_release_files(["--repo", REPO, "--pull", "41"])

    assert exit_code == 1
    captured = capsys.readouterr()
    assert "src/devops_cli/main.py" in captured.err


def test_a_clean_release_pull_request_is_allowed(
    github_api: GitHubApiFake, capsys: pytest.CaptureFixture[str]
) -> None:
    """A release pull request modifying only the four release files exits 0."""
    from devops_cli.release.release_files import check_release_files

    github_api.route("GET", f"/repos/{REPO}/pulls/41", github_json(_pull_detail(41)))
    route_compare_files(
        github_api,
        REPO,
        BASE_REF,
        HEAD_SHA,
        *(pull_request_file_payload(path, status="modified") for path in sorted(RELEASE_FILES)),
        merge_base="b" * 40,
    )

    exit_code = check_release_files(["--repo", REPO, "--pull", "41"])

    assert exit_code == 0
    captured = capsys.readouterr()
    assert "41" in captured.out or "41" in captured.err


def test_a_failed_read_exits_1(
    github_api: GitHubApiFake, capsys: pytest.CaptureFixture[str]
) -> None:
    """A GitHub API failure during the guard exits 1 and prints the error."""
    from devops_cli.release.release_files import check_release_files

    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/41",
        github_json({"message": "Server Error"}, status=503),
    )

    exit_code = check_release_files(["--repo", REPO, "--pull", "41"])

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.err.strip()
