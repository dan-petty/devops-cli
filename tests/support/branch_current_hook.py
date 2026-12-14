"""Run the `branch-current` pre-push hook of `.pre-commit-config.yaml` (#4670, #4969).

The test support reads the entry and runs it as pre-commit runs a `language: system` hook with no
file names. The read of the repository's config lives here, not in a test module (#6060).
"""

from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path
from typing import Any

import yaml

from tests.support.paths import REPO_ROOT


def branch_current_hook() -> dict[str, Any]:
    """The `branch-current` entry of `.pre-commit-config.yaml`."""
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    return next(
        hook for each in config["repos"] for hook in each["hooks"] if hook["id"] == "branch-current"
    )


def run_branch_current_hook(
    repo: Path,
    branch: str,
    *,
    to_ref: str | None = "HEAD",
    local_branch: str | None = None,
    path: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run the hook for a push to the remote ref `branch`, with the variables of pre-commit.

    `to_ref` is the commit that the push sends: pre-commit sets `PRE_COMMIT_TO_REF` to its hash for
    a push that sends new commits to a remote ref, so the helper resolves the name to a hash. `None`
    leaves the variable unset. `local_branch` is the pushed ref, which pre-commit sets as
    `PRE_COMMIT_LOCAL_BRANCH`, or `None` to leave it unset. For the first push of a whole history to
    a remote that holds no ref, pre-commit sets no `PRE_COMMIT_TO_REF`, only the pushed ref
    (`pre_commit/commands/hook_impl.py`, `pre_commit/commands/run.py`). A `path` directory goes
    first on `PATH`, so that it can hold a stub program.
    """
    hook = branch_current_hook()
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PRE_COMMIT_TO_REF", "PRE_COMMIT_LOCAL_BRANCH"}
    }
    env["PRE_COMMIT_REMOTE_NAME"] = "origin"
    env["PRE_COMMIT_REMOTE_BRANCH"] = branch
    if to_ref is not None:
        env["PRE_COMMIT_TO_REF"] = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", to_ref],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    if local_branch is not None:
        env["PRE_COMMIT_LOCAL_BRANCH"] = local_branch
    if path is not None:
        env["PATH"] = f"{path}{os.pathsep}{env['PATH']}"
    return subprocess.run(
        [*shlex.split(str(hook["entry"])), *map(str, hook.get("args", []))],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def stub_git(directory: Path, fetch_status: int) -> Path:
    """A `git` that exits `fetch_status` for `git fetch` and 0 for every other call."""
    directory.mkdir()
    stub = directory / "git"
    stub.write_text(
        f'#!/bin/sh\nif [ "$1" = fetch ]; then exit {fetch_status}; fi\nexit 0\n',
        encoding="utf-8",
    )
    stub.chmod(0o755)
    return directory
