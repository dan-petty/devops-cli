"""The agent skills OpenSpec generates, written under the isolated `custom` profile (ADR 0053).

The skills are committed, because a cloud agent or a fresh clone never runs an install but reads
the checkout. `openspec update` has no project-level profile pin, so a developer's wider global
profile once rewrote six of the eight files and added the archive and sync skills, which write
`openspec/specs/`, and which only the pull request that closes a change may. A regeneration under
the isolated configuration (`isolated_openspec`) is the only one that writes the skills that the
project commits. No check compares the committed skills with a regeneration, so an update of
OpenSpec needs no new skills (#8053).
"""

from __future__ import annotations

from pathlib import Path

from devops_cli.config.constants import CONST_NPM_LOCKFILE, CONST_OPENSPEC_NPM_PACKAGE
from devops_cli.core.binaries import version_line
from devops_cli.lang import MESSAGES
from devops_cli.openspec.tool import OpenSpecTool, locked_version

# The arguments of the run that prints the version of the binary.
VERSION_ARGS: tuple[str, ...] = ("--version",)
# The arguments of the run that rewrites the skills, and removes the skills of a workflow the
# profile does not hold.
UPDATE_ARGS: tuple[str, ...] = ("update", "--force")


def version_problem(tool: OpenSpecTool, root: Path) -> str | None:
    """Why the binary must write no skill under `root`: it is not at the version that the
    `package-lock.json` of the checkout pins, it printed no version, or the lockfile pins no
    OpenSpec. None when it prints the locked version (#5375)."""
    locked = locked_version(root)
    if locked is None:
        return MESSAGES.openspec.version_unpinned.format(
            lockfile=CONST_NPM_LOCKFILE, package=CONST_OPENSPEC_NPM_PACKAGE
        )
    version_run = tool.run(VERSION_ARGS, root)
    # A failing `--version` run can still leave partial or stale text on stdout (#5373).
    printed = version_line(version_run.stdout) if version_run.returncode == 0 else None
    if printed is None:
        return MESSAGES.openspec.version_unreadable.format(
            path=tool.path, locked=locked, hint=MESSAGES.openspec.missing_hint
        )
    if printed != locked:
        return MESSAGES.openspec.version_differs.format(
            path=tool.path, version=printed, locked=locked, hint=MESSAGES.openspec.missing_hint
        )
    return None


def regenerate_skills(tool: OpenSpecTool, directory: Path) -> None:
    """Rewrite the skills under `directory` with `openspec update --force`, which also removes the
    skills of a workflow the profile does not hold. Under any profile but the isolated one this
    would write the archive and sync skills, so it takes the tool `isolated_openspec` gives."""
    tool.run_checked(UPDATE_ARGS, directory)
