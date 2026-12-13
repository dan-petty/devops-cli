"""Run the `commitizen-branch` pre-push hook of `.pre-commit-config.yaml` (#9774).

The test support reads the entry and runs it as pre-commit runs a `language: unsupported` hook with
no file names. The read of the repository's config lives here, not in a test module (#6060).
"""

from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path
from typing import Any

import yaml

from tests.support.paths import REPO_ROOT


def commitizen_branch_hook() -> dict[str, Any]:
    """The `commitizen-branch` entry of `.pre-commit-config.yaml`."""
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    return next(
        hook
        for each in config["repos"]
        for hook in each["hooks"]
        if hook["id"] == "commitizen-branch"
    )


def run_commitizen_branch_hook(
    repo: Path,
    *,
    to_ref: str | None = None,
    local_branch: str | None = None,
    path: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run the hook in `repo`, with `PRE_COMMIT_TO_REF` set to `to_ref` and `PRE_COMMIT_LOCAL_BRANCH`
    set to `local_branch`, or unset for `None`. A `path` directory goes first on `PATH`, so that it
    can hold a stub program.

    pre-commit sets both variables for a push that sends new commits to a remote ref. For the first
    push of a whole history to a remote that holds no ref, it sets only `PRE_COMMIT_LOCAL_BRANCH`,
    the pushed ref (`pre_commit/commands/hook_impl.py`, `pre_commit/commands/run.py`). `UV_PROJECT`
    lets `uv run` find the environment of this repository from the throwaway `repo`, which has no
    `pyproject.toml`: `cz` reads its default form there, as `[tool.commitizen]` names the default.
    """
    hook = commitizen_branch_hook()
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PRE_COMMIT_TO_REF", "PRE_COMMIT_LOCAL_BRANCH"}
    }
    env["UV_PROJECT"] = str(REPO_ROOT)
    if to_ref is not None:
        env["PRE_COMMIT_TO_REF"] = to_ref
    if local_branch is not None:
        env["PRE_COMMIT_LOCAL_BRANCH"] = local_branch
    if path is not None:
        env["PATH"] = f"{path}{os.pathsep}{env['PATH']}"
    argv = [*shlex.split(str(hook["entry"])), *map(str, hook.get("args", []))]
    return subprocess.run(
        argv,
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def stub_timeout(directory: Path) -> Path:
    """A `timeout` that exits 124 at once, as coreutils `timeout` does when its limit ends."""
    directory.mkdir()
    stub = directory / "timeout"
    stub.write_text("#!/bin/sh\nexit 124\n", encoding="utf-8")
    stub.chmod(0o755)
    return directory
