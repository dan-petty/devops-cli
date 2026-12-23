"""Shared git answers for a test that reads no working tree, with no real git process (ADR 0056):
a repository with a recorded commit, the commit of the checkout, and a folder outside git."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support.fakes.git import GitFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

GIT_REPO_COMMIT = "0123456789abcdef0123456789abcdef01234567"


def _answer_git_repo(repo: Path, call: ProcessCall) -> ProcessAnswer:
    argv = list(call.argv)
    if "rev-parse" in argv and "HEAD" in argv:
        return ProcessAnswer(stdout=f"{GIT_REPO_COMMIT}\n")
    if "status" in argv:
        return ProcessAnswer(stdout="")
    return ProcessAnswer()


@pytest.fixture
def git_repo(tmp_path: Path, git_fake: GitFake) -> Path:
    """A git repository fixture that creates .git and answers rev-parse HEAD with a recorded commit."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".git").mkdir()
    git_fake.answer(
        lambda call: bool(
            call.argv and (call.argv[0] == "git" or Path(call.argv[0]).name == "git")
        ),
        lambda call: _answer_git_repo(repo, call),
    )
    return repo


def answer_head(fake: ProcessFake, commit: str = GIT_REPO_COMMIT) -> None:
    """Answer the commit of HEAD of each checkout with `commit`."""
    fake.answer(["git", "rev-parse", "HEAD"], ProcessAnswer(stdout=f"{commit}\n"))


@pytest.fixture
def outside_git(git_fake: GitFake) -> None:
    """Answer each git command as git does in a folder that is in no repository.

    The answer is scripted, because a transcript cannot hold it: the text of git names the mount
    point of the host, and a review makes its folder with a name that differs in each run.
    """
    git_fake.answer(
        "git",
        ProcessAnswer(
            returncode=128,
            stderr="fatal: not a git repository (or any of the parent directories): .git\n",
        ),
    )
