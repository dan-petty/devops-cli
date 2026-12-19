"""The pre-push hook `commitizen-branch` of `.pre-commit-config.yaml` (#9774).

The test runs the entry of the hook as pre-commit runs a `language: unsupported` hook with no file
names, with the variables that pre-commit sets for a `git push`, in a real repository whose `origin`
is a bare repository in `tmp_path`. The commit `init` of that repository is no Conventional Commit,
and it is on `origin/main`: the hook reads only the commits past `origin/main`.

pre-commit sets `PRE_COMMIT_TO_REF` and `PRE_COMMIT_LOCAL_BRANCH` for a push that sends new commits
to a remote ref. For the first push of a whole history to a remote that holds no ref, it sets only
`PRE_COMMIT_LOCAL_BRANCH`, the pushed ref. It runs no hook for a push that deletes a ref.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.support.commitizen_branch_hook import run_commitizen_branch_hook, stub_timeout

Git = Callable[..., None]

# The entry of the hook is `bash -c`, and it starts `uv run`.
pytestmark = [pytest.mark.live("bash", "uv"), pytest.mark.live("git")]


def commit_on_branch(git: Git, repo: Path, branch: str, message: str) -> None:
    """Make one commit with `message` on a new branch `branch` of `repo`, then return to `main`."""
    git(repo, "switch", "-c", branch)
    (repo / f"{branch}.txt").write_text(f"{branch}\n", encoding="utf-8")
    git(repo, "add", f"{branch}.txt")
    git(repo, "commit", "-m", message)
    git(repo, "switch", "main")


def test_a_push_with_no_range_and_no_new_commit_passes(repo: Path) -> None:
    """The first push of a whole history: pre-commit sets no range, and `origin` holds the history."""
    result = run_commitizen_branch_hook(repo)

    assert result.returncode == 0, result.stderr


def test_a_branch_with_a_valid_commit_passes(repo: Path, git: Git) -> None:
    commit_on_branch(git, repo, "feature", "feat(cli): add a thing")

    result = run_commitizen_branch_hook(repo, to_ref="feature")

    assert result.returncode == 0, result.stderr


def test_a_branch_with_an_invalid_commit_fails_and_names_the_commit(repo: Path, git: Git) -> None:
    commit_on_branch(git, repo, "feature", "bad message")

    result = run_commitizen_branch_hook(repo, to_ref="feature")

    assert result.returncode != 0
    assert "bad message" in result.stdout + result.stderr


def test_an_unset_range_checks_head_and_does_not_skip_it(repo: Path, git: Git) -> None:
    """An unset `PRE_COMMIT_TO_REF` means `HEAD`: a bad commit on `HEAD` still fails the hook."""
    git(repo, "commit", "--allow-empty", "-m", "bad message")

    result = run_commitizen_branch_hook(repo)

    assert result.returncode != 0
    assert "bad message" in result.stdout + result.stderr


def test_a_first_push_checks_the_pushed_ref_and_not_head(repo: Path, git: Git) -> None:
    """For the first push of a whole history, the variable of the pushed commit is unset and the
    pushed ref is the only name of the push: a bad commit on that ref fails the hook while `HEAD`
    is clean."""
    commit_on_branch(git, repo, "feature", "bad message")

    result = run_commitizen_branch_hook(repo, local_branch="refs/heads/feature")

    assert result.returncode != 0
    assert "bad message" in result.stdout + result.stderr


def test_a_bad_head_does_not_fail_the_first_push_of_a_clean_ref(repo: Path, git: Git) -> None:
    """The false failure of the other side: `HEAD` holds a bad message past `origin/main`, and the
    pushed ref holds a valid one."""
    commit_on_branch(git, repo, "feature", "feat(cli): add a thing")
    git(repo, "commit", "--allow-empty", "-m", "bad message")

    result = run_commitizen_branch_hook(repo, local_branch="refs/heads/feature")

    assert result.returncode == 0, result.stderr


def test_the_pushed_commit_outranks_the_pushed_ref(repo: Path, git: Git) -> None:
    """When pre-commit sets both variables, the range ends at the pushed commit."""
    commit_on_branch(git, repo, "feature", "feat(cli): add a thing")
    commit_on_branch(git, repo, "other", "bad message")

    result = run_commitizen_branch_hook(repo, to_ref="feature", local_branch="refs/heads/other")

    assert result.returncode == 0, result.stderr


def test_a_failure_of_cz_other_than_no_commit_found_fails(repo: Path) -> None:
    """Only the exit code 3 of `cz check`, no commit in the range, passes: an unknown revision fails."""
    result = run_commitizen_branch_hook(repo, to_ref="does-not-exist")

    assert result.returncode != 0
    assert "does-not-exist" in result.stdout + result.stderr


def test_a_cz_that_runs_past_its_limit_fails_the_hook_with_a_line(
    repo: Path, tmp_path: Path
) -> None:
    """The entry runs `cz` under `timeout`, and the exit code 124 of `timeout` is no pass: only the
    exit code 3 of `cz` passes. The repository holds no new commit, so a hook with no limit passes.
    Coreutils `timeout` prints no text, so the entry prints one line that names the cause. The stub
    ends at once, so the test does not wait for a limit."""
    result = run_commitizen_branch_hook(repo, path=stub_timeout(tmp_path / "bin"))

    assert result.returncode == 124, result.stderr
    assert "The hook stopped its check of the commit messages" in result.stdout
