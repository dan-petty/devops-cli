"""The hook `gitleaks-domain` refuses a push whose texts git does not give in full (#11594)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.support.gitleaks_domain_hook import run_gitleaks_domain_hook

Git = Callable[..., None]

# The hook is a script of `sh -c`, and it starts the real git.
pytestmark = [pytest.mark.live("sh"), pytest.mark.live("git")]


def add_file(git: Git, repo: Path, name: str, message: str) -> None:
    """Make one commit on the current branch of `repo` that adds the file `name`."""
    (repo / name).write_text(f"{name}\n", encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-m", message)


@pytest.mark.parametrize(
    "killed_log", ["message of commit", "file name of commit", "resolution of commit"]
)
def test_a_git_log_that_ends_early_refuses_the_push(repo: Path, git: Git, killed_log: str) -> None:
    add_file(git, repo, "added.txt", "add a file")

    result, _ = run_gitleaks_domain_hook(repo, "HEAD", killed_log=killed_log)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "refused the push, because its scan failed" in result.stdout


def test_a_push_of_a_tag_and_a_merge_passes_and_the_scan_reads_each_text(
    repo: Path, git: Git
) -> None:
    for branch in ("one", "two"):
        git(repo, "switch", "-c", branch, "main")
        add_file(git, repo, f"{branch}\tfile.txt", f"add {branch}")
    git(repo, "switch", "main")
    add_file(git, repo, "added.txt", "add a file")
    git(repo, "merge", "-m", "join three", "one", "two")
    git(repo, "tag", "-a", "-m", "text of the tag", "v1")

    result, lines = run_gitleaks_domain_hook(repo, "v1")

    assert result.returncode == 0, result.stdout + result.stderr
    names = {"added.txt", "one\tfile.txt", "two\tfile.txt"}
    messages = {"text of the tag", "add a file", "add one", "add two", "join three"}
    assert names | messages <= set(lines)


def test_a_push_of_a_branch_with_no_annotated_tag_passes(repo: Path, git: Git) -> None:
    add_file(git, repo, "added.txt", "add a file")

    result, lines = run_gitleaks_domain_hook(repo, "HEAD")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "add a file" in lines
