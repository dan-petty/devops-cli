"""The files that give the coding agents of a folder an MCP server, settings and skills (#11373).

A folder is a project, or a workspace that holds clones under `repos.base_dir` and has no
`pyproject.toml` (a repos workspace). The server of a project starts with `uv run` in the project.
A repos workspace has no project to run in, so its server is the `devops` on PATH, which the
published devcontainer image installs. The skill links depend on the clones only, so a project that
holds clones gets them also.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

from devops_cli.config.constants import (
    CONST_AGENTS_HOOKS_PATH,
    CONST_CANONICAL_OCI_SOURCE,
    CONST_CLAUDE_MCP_JSON_NAME,
    CONST_CLAUDE_SETTINGS_PATH,
    CONST_CLAUDE_SKILLS_PATH,
    CONST_GIT_DIR_NAME,
    CONST_KILO_CONFIG_NAME,
    CONST_MCP_JSON_NAME,
    CONST_PYPROJECT_FILENAME,
    CONST_SKILL_FILENAME,
    CONST_VSCODE_DIR_NAME,
    CONST_WORKSPACE_SKILLS,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.repo import get_repo_origin_name, is_ignored_by_git
from devops_cli.core.templating import render_json_template
from devops_cli.git.operations import iter_workspace_repos
from devops_cli.output import write_text_file


class AgentFile(NamedTuple):
    """One file that a coding agent reads in the root of a folder, and its template."""

    label: str
    path: str
    template: str


_VSCODE = AgentFile(
    "VS Code MCP servers", f"{CONST_VSCODE_DIR_NAME}/{CONST_MCP_JSON_NAME}", "mcp.json.j2"
)
# The Claude Code extension reads its own project-scoped file, and it is not a copy of the VS Code
# one: `${workspaceFolder}` is a VS Code substitution that Claude Code does not expand, so a shared
# file would put a literal `${workspaceFolder}` on the PATH of the server. Claude Code already runs
# a stdio server with the project root as its working directory, so its template needs neither that
# variable nor `cwd`.
_CLAUDE = AgentFile("Claude Code MCP servers", CONST_CLAUDE_MCP_JSON_NAME, "claude_mcp.json.j2")
_CLAUDE_SETTINGS = AgentFile(
    "Claude Code settings", CONST_CLAUDE_SETTINGS_PATH, "claude_settings.json.j2"
)
# Kilo Code reads `AGENTS.md` itself, but its MCP servers come from `kilo.jsonc`, which names the
# command as one array and the variables as `environment`.
_KILO = AgentFile("Kilo Code MCP servers", CONST_KILO_CONFIG_NAME, "kilo_mcp.json.j2")
_ANTIGRAVITY_HOOKS = AgentFile(
    "Antigravity session hooks", CONST_AGENTS_HOOKS_PATH, "agents_hooks.json.j2"
)

_PROJECT_FILES = (_VSCODE, _CLAUDE, _CLAUDE_SETTINGS, _KILO, _ANTIGRAVITY_HOOKS)
_REPOS_WORKSPACE_FILES = (
    _CLAUDE._replace(template="claude_workspace_mcp.json.j2"),
    _CLAUDE_SETTINGS,
)


def safe_project_name(name: str) -> str:
    """`name` with only the characters that a container name and a shell accept."""
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", name)


def clones_folder(workspace_dir: Path) -> Path | None:
    """The folder of the clones when it is in `workspace_dir`, else None."""
    workspace = workspace_dir.resolve()
    clones = (workspace / load_settings().repos.base_dir).resolve()
    return clones if clones.is_dir() and workspace in clones.parents else None


def _is_project(workspace_dir: Path) -> bool:
    return (workspace_dir / CONST_PYPROJECT_FILENAME).exists()


def takes_agent_files(workspace_dir: Path) -> bool:
    """Whether `workspace_dir` is a project or a repos workspace, so a start writes its files."""
    return _is_project(workspace_dir) or clones_folder(workspace_dir) is not None


def write_agent_files(
    workspace_dir: Path,
    project_name: str | None = None,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> list[tuple[str, Path]]:
    """Write each missing agent file of `workspace_dir`, and with `force` each one.

    Returns the label and the path of each file that the call wrote, or would write in a dry run.
    """
    name = project_name or safe_project_name(workspace_dir.resolve().name)
    is_repos_workspace = not _is_project(workspace_dir) and clones_folder(workspace_dir) is not None
    files = _REPOS_WORKSPACE_FILES if is_repos_workspace else _PROJECT_FILES
    written: list[tuple[str, Path]] = []
    for file in files:
        target = workspace_dir / file.path
        if target.exists() and not force:
            continue
        if not dry_run:
            write_text_file(target, render_json_template(file.template, project_name=name))
        written.append((file.label, target))
    return written


def takes_machine_paths(file: Path) -> bool:
    """Whether a start can write `file` with paths of this machine: it is there already, git ignores
    it, or it is in no git repository. In a commit, the paths would be wrong on each other machine."""
    if file.exists():
        return True
    checkout = next((up for up in file.parents if (up / CONST_GIT_DIR_NAME).exists()), None)
    return checkout is None or is_ignored_by_git(checkout, file)


def _devops_cli_clone(clones: Path) -> Path | None:
    """The clone of devops-cli, or of a fork of it in `github.default_org`, under `clones`.

    An agent follows the text of a skill, so the origin names the clone and not its folder: the
    folder of a clone of another owner can have any name.
    """
    canonical = urlsplit(CONST_CANONICAL_OCI_SOURCE).path.strip("/")
    accepted = {canonical}
    if own := load_settings().github.default_org:
        accepted.add(f"{own}/{canonical.split('/')[1]}")
    return next(
        (
            clone
            for clone in iter_workspace_repos(clones)
            if get_repo_origin_name(clone) in accepted
        ),
        None,
    )


def link_workspace_skills(workspace_dir: Path, *, dry_run: bool = False) -> list[Path]:
    """Link the skills of `CONST_WORKSPACE_SKILLS` from the devops-cli clone in `workspace_dir`.

    The folder can also be a project. A link whose clone moved resolves to nothing, so the call
    replaces it. It keeps each other file. The links are relative, so they hold when the workspace
    has another path. A git checkout gets no link: git does not track the clone, so the link would
    show as a new file, and be broken in each other checkout after a commit.
    """
    workspace = workspace_dir.resolve()
    if any((folder / CONST_GIT_DIR_NAME).exists() for folder in (workspace, *workspace.parents)):
        return []
    clones = clones_folder(workspace)
    clone = _devops_cli_clone(clones) if clones is not None else None
    if clone is None:
        return []
    linked: list[Path] = []
    for name in CONST_WORKSPACE_SKILLS:
        skill = clone / CONST_CLAUDE_SKILLS_PATH / name
        link = workspace / CONST_CLAUDE_SKILLS_PATH / name
        if link.exists() or not (skill / CONST_SKILL_FILENAME).is_file():
            continue
        if not dry_run:
            link.parent.mkdir(parents=True, exist_ok=True)
            link.unlink(missing_ok=True)
            link.symlink_to(os.path.relpath(skill, link.parent), target_is_directory=True)
        linked.append(link)
    return linked
