"""Tests for offline git closing-commit extraction and `packaging.version` release order (#5219)."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from devops_cli.roadmap.project_review.closing_commit import (
    commits_matching_globs,
    first_release_tag,
    read_closing_commits,
    resolve_item_release,
)

pytestmark = pytest.mark.live("git")


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def test_closing_commit_and_first_release_tag_order(tmp_path: Path) -> None:
    """Squash closing keyword finds item commit and sorts `v*` tags via `packaging.version`."""
    _git(tmp_path, "init", "-b", "main")
    _git(tmp_path, "config", "user.name", "Test User")
    _git(tmp_path, "config", "user.email", "test@example.com")

    target = tmp_path / "src.txt"
    target.write_text("v1\n", encoding="utf-8")
    _git(tmp_path, "add", "src.txt")
    _git(tmp_path, "commit", "-m", "fix(cli): clarify hints\n\nCloses dan-petty/devops-cli#4848")
    _git(tmp_path, "tag", "v0.122.0")
    _git(tmp_path, "tag", "v0.99.0")

    assert first_release_tag(["v0.122.0", "v0.99.0"]) == "v0.99.0"

    records = read_closing_commits(tmp_path, repo="dan-petty/devops-cli")
    releases = resolve_item_release(
        tmp_path,
        records,
        [4848],
        tag_times={"v0.99.0": datetime(2026, 11, 20, 0, 0, tzinfo=UTC)},
    )
    assert 4848 in releases
    assert releases[4848].release_tag == "v0.99.0"
    assert releases[4848].release_version == "0.99.0"

    globs_matched = commits_matching_globs(
        records,
        ["*.txt"],
        start=datetime(2000, 1, 1, tzinfo=UTC),
        end=datetime(2099, 1, 1, tzinfo=UTC),
    )
    assert len(globs_matched) == 1
    assert globs_matched[0]["closing_items"] == [4848]
