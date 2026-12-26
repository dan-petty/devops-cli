"""The own clones of a workspace, and their git hooks (#11371).

The hooks of a repository run its code on each commit, and `uv sync` can run its build. So the
devcontainer gives both only to the repositories that the settings name as own. A clone of another
owner stays as it is.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple

import yaml

from devops_cli.config.constants import CONST_PRE_COMMIT_CONFIG_FILENAME
from devops_cli.config.settings import Settings, load_settings
from devops_cli.core.cli import repo_label
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import get_repo_origin_name
from devops_cli.git.operations import iter_workspace_repos
from devops_cli.lang import MESSAGES

logger = logging.getLogger(__name__)

_INSTALL_HOOKS = ("pre-commit", "install")
# What the reads of a clone raise: git and uv that fail, and a configuration that does not parse.
HOOK_ERRORS = (OSError, subprocess.SubprocessError, yaml.YAMLError)


class WorkspaceClones(NamedTuple):
    """The clones under `repos.base_dir` of a workspace, split by the owner of their origin."""

    own: list[Path]
    foreign: list[Path]


def is_own_repository(repo_dir: Path, settings: Settings) -> bool:
    """Whether the origin of `repo_dir` is in `github.default_org` or `pr.merge.agent_repositories`.

    The origin decides and not the folder, because a clone can be in any folder.
    """
    origin = (get_repo_origin_name(repo_dir) or "").casefold()
    owner = (settings.github.default_org or "").casefold()
    return bool(origin) and (
        origin.partition("/")[0] == owner
        or origin in {name.casefold() for name in settings.pr.merge.agent_repositories}
    )


def workspace_clones(workspace_dir: Path, settings: Settings) -> WorkspaceClones:
    """The clones of the workspace. A relative `repos.base_dir` is a folder of the workspace."""
    clones = WorkspaceClones([], [])
    for repo_dir in iter_workspace_repos(workspace_dir / settings.repos.base_dir):
        (clones.own if is_own_repository(repo_dir, settings) else clones.foreign).append(repo_dir)
    return clones


def missing_hook_types(repo_dir: Path) -> list[str]:
    """The types of `default_install_hook_types` for which the clone has no hook.

    A repository with no pre-commit configuration needs none. Raises `yaml.YAMLError` for a
    configuration that does not parse.
    """
    config = repo_dir / CONST_PRE_COMMIT_CONFIG_FILENAME
    if not config.is_file():
        return []
    # git names the folder, which `core.hooksPath` and a linked worktree move.
    answer = run_subprocess(
        ["git", "rev-parse", "--git-path", "hooks"], cwd=repo_dir, quiet=True, check=True
    )
    hooks = repo_dir / answer.stdout.strip()
    content = yaml.safe_load(config.read_text(encoding="utf-8"))
    types = content.get("default_install_hook_types") if isinstance(content, dict) else None
    # `pre-commit install` installs this one type for a configuration that names none.
    return [name for name in types or ["pre-commit"] if not (hooks / name).is_file()]


def install_git_hooks(repo_dir: Path) -> bool:
    """Install the hooks of `repo_dir` with the pre-commit of its project, else with the one on PATH."""
    result = run_subprocess(["uv", "run", *_INSTALL_HOOKS], cwd=repo_dir, check=False, quiet=True)
    if result.returncode != 0 and shutil.which("pre-commit"):
        result = run_subprocess([*_INSTALL_HOOKS], cwd=repo_dir, check=False, quiet=True)
    return result.returncode == 0


def install_clone_hooks(workspace_dir: Path, *, dry_run: bool) -> list[str]:
    """Install the missing git hooks of each own clone, and return a line for each result.

    A clone that fails gives a warning, and the next clone goes on.
    """
    text = MESSAGES.devcontainer
    clones = workspace_clones(workspace_dir, load_settings())
    actions = []
    for clone in clones.own:
        try:
            missing = missing_hook_types(clone)
            installed = dry_run or not missing or install_git_hooks(clone)
        except HOOK_ERRORS as exc:
            logger.debug("Could not install the git hooks of %s: %s", clone, exc)
            missing, installed = [], False
        if not installed:
            actions.append(text.clone_hooks_failed.format(repo=repo_label(clone)))
        elif missing:
            types = ", ".join(missing)
            actions.append(text.clone_hooks_installed.format(repo=repo_label(clone), types=types))
    skipped = [
        repo_label(clone)
        for clone in clones.foreign
        if (clone / CONST_PRE_COMMIT_CONFIG_FILENAME).is_file()
    ]
    if skipped:
        actions.append(text.clone_hooks_skipped.format(repos=", ".join(skipped)))
    return actions
