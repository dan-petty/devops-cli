"""Tests for the release pull request file guard command (`devops_cli.release.release_files`, #7220, #8548)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from devops_cli.github.client import PullRequestFile
from devops_cli.release.release_files import RELEASE_FILES, _file_refusals
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    pull_request_file_payload,
    route_compare_files,
)

REPO = "example/project"
BASE_REF = "main"
HEAD_SHA = "a" * 40
REPO_ROOT = Path(__file__).resolve().parents[2]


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


def _modified(*paths: str) -> tuple[PullRequestFile, ...]:
    return tuple(PullRequestFile(filename=path, status="modified") for path in paths)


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


@pytest.mark.parametrize(
    "files",
    [
        _modified("CHANGELOG.md", "src/devops_cli/main.py"),
        _modified("README.md"),
        (PullRequestFile(filename="CHANGELOG.md", status="removed"),),
        (PullRequestFile(filename="uv.lock", status="added"),),
        (PullRequestFile(filename="uv.lock", status="renamed", previous_filename="old.lock"),),
        (PullRequestFile(filename="CHANGELOG.md", status="renamed", previous_filename="uv.lock"),),
    ],
)
def test_a_file_that_release_please_does_not_write_is_refused(
    files: tuple[PullRequestFile, ...],
) -> None:
    found = _file_refusals(41, files)

    assert found
    assert all("which release-please does not write" in reason for reason in found)


def test_a_subset_of_the_release_files_is_allowed() -> None:
    assert _file_refusals(41, _modified("CHANGELOG.md", "pyproject.toml")) == []


def test_release_files_match_release_please_config() -> None:
    """`RELEASE_FILES` equals the manifest, CHANGELOG, pyproject.toml, and configured extra-files."""
    config = json.loads((REPO_ROOT / "release-please-config.json").read_text(encoding="utf-8"))
    extra = {
        entry["path"] if isinstance(entry, dict) else entry
        for entry in config["packages"]["."].get("extra-files", [])
    }
    assert (
        RELEASE_FILES == {".release-please-manifest.json", "CHANGELOG.md", "pyproject.toml"} | extra
    )
