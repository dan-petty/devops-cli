"""Clones under `repos/` of a synthetic workspace, for the git fake (#11371, #11374).

The folder of a clone names its origin, so a test gives the owner of a clone with its path.
"""

from __future__ import annotations

from pathlib import Path

from tests.support.fakes.git import GitFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall

HOOK_CONFIG = "default_install_hook_types: [pre-commit, commit-msg, pre-push]\nrepos: []\n"


def answer_clone_reads(git_fake: GitFake) -> None:
    """Answer the reads that a clone gets: its origin and the folder of its hooks."""
    git_fake.answer(["git", "remote", "get-url", "origin"], _origin_by_folder)
    git_fake.answer(
        ["git", "rev-parse", "--git-path", "hooks"], ProcessAnswer(stdout=".git/hooks\n")
    )


def _origin_by_folder(call: ProcessCall) -> ProcessAnswer:
    clone = Path(str(call.cwd))
    return ProcessAnswer(stdout=f"git@github.com:{clone.parent.name}/{clone.name}.git\n")


def make_clone(workspace: Path, name: str, hook_config: str | None = HOOK_CONFIG) -> Path:
    """A clone at `repos/<owner>/<repo>` with no hook, and with `hook_config` when it is given."""
    clone = workspace / "repos" / name
    (clone / ".git" / "hooks").mkdir(parents=True)
    if hook_config is not None:
        (clone / ".pre-commit-config.yaml").write_text(hook_config, encoding="utf-8")
    return clone


def add_hooks(clone: Path, *types: str) -> None:
    """Write the hook file of each type, as `pre-commit install` does."""
    for name in types:
        (clone / ".git" / "hooks" / name).write_text("#!/bin/sh\n", encoding="utf-8")


def hooks_of(clone: Path) -> list[str]:
    """The hook types that `clone` has."""
    return sorted(path.name for path in (clone / ".git" / "hooks").iterdir())
