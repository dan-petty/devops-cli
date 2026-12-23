"""Tests for the release pull request file guard command (`devops_cli.release.release_files`, #7220, #8548, #11144)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from devops_cli.release.release_files import RELEASE_FILES, check_release_files
from tests.support.fakes.github import pull_request_file_payload

REPO_ROOT = Path(__file__).resolve().parents[2]


def _check(tmp_path: Path, *files: dict[str, Any]) -> int:
    """The exit code of the command for a `--files` list of `files`. The test suite refuses each
    connection to another host, so the command gives this result with only the JSON file."""
    listed = tmp_path / "files.json"
    listed.write_text(json.dumps(files), encoding="utf-8")
    return check_release_files(["--pull", "41", "--files", str(listed)])


@pytest.mark.parametrize("paths", [sorted(RELEASE_FILES), ["CHANGELOG.md", "pyproject.toml"]])
def test_a_clean_release_pull_request_is_allowed(
    paths: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A release pull request that modifies only release files exits 0."""
    assert _check(tmp_path, *(pull_request_file_payload(path) for path in paths)) == 0

    captured = capsys.readouterr()
    assert "41" in captured.out
    assert captured.err == ""


@pytest.mark.parametrize(
    ("changed", "refused"),
    [
        (pull_request_file_payload("src/devops_cli/main.py"), ["src/devops_cli/main.py"]),
        (pull_request_file_payload("pyproject.toml", "removed"), ["pyproject.toml"]),
        (pull_request_file_payload("uv.lock", "added"), ["uv.lock"]),
        (
            pull_request_file_payload("uv.lock", "renamed", previous_filename="old.lock"),
            ["uv.lock", "old.lock"],
        ),
        (
            pull_request_file_payload("pyproject.toml", "renamed", previous_filename="uv.lock"),
            ["pyproject.toml", "uv.lock"],
        ),
    ],
)
def test_a_file_that_release_please_does_not_write_is_refused(
    changed: dict[str, Any],
    refused: list[str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A path outside the release files, or a status other than `modified`, exits 1. Each refused
    path has one line, and a renamed file has one for the old path and one for the new path."""
    assert _check(tmp_path, pull_request_file_payload("CHANGELOG.md"), changed) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    lines = captured.err.splitlines()
    assert len(lines) == len(refused)
    for path, line in zip(refused, lines, strict=True):
        assert f"`{path}`, which release-please does not write" in line


@pytest.mark.parametrize(
    "content",
    [None, "", "null", "gh: Not Found (HTTP 404)", '{"message": "Not Found"}', '["uv.lock"]'],
)
def test_a_list_that_cannot_be_read_exits_1(
    content: str | None, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A file that is missing, is not JSON or does not hold a list of changed files exits 1."""
    listed = tmp_path / "files.json"
    if content is not None:
        listed.write_text(content, encoding="utf-8")

    assert check_release_files(["--pull", "41", "--files", str(listed)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "could not be read" in captured.err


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
