"""The one rule that names the files of a plan (#12415).

A plan is the change folder `openspec/changes/<item>-<slug>/`: the files `.openspec.yaml`,
`proposal.md`, `design.md`, `tasks.md` and the spec deltas `specs/<capability>/spec.md`. The stage
`publish` and the `publish` of a fix round of a plan draft read this one rule, so the two refuse
the same paths.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

from devops_cli.config.constants import CONST_OPENSPEC_CHANGES_DIR
from devops_cli.lang import MESSAGES
from devops_cli.security.sanitizer import mask_secrets

# The files of a change folder that `publish` allows: the files of a plan.
PLAN_FILES: Final[frozenset[str]] = frozenset(
    {".openspec.yaml", "proposal.md", "design.md", "tasks.md"}
)
SPEC_FILE: Final[re.Pattern[str]] = re.compile(
    r"specs/[a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)?/spec\.md"
)


def is_plan_file(name: str) -> bool:
    """Whether `name`, relative to the change folder, is a file of a plan."""
    return name in PLAN_FILES or SPEC_FILE.fullmatch(name) is not None


def plan_path_refused(path: str, folder: str) -> str:
    """The reason that refuses `path` as a change of the plan of `folder`, or empty when `path` is
    a file of that plan. An empty `folder` refuses every path: a plan that the clone does not hold
    cannot be repaired."""
    name = path.removeprefix(f"{folder}/") if folder else path
    if name == path or not is_plan_file(name):
        return MESSAGES.roadmap.stage_publish_path_refused.format(
            path=mask_secrets(path), folder=folder
        )
    return ""


def plan_change_folder(root: Path, item: int) -> str:
    """The active change folder `openspec/changes/<item>-*` of the clone `root`, relative to `root`,
    or empty when the clone holds no such folder."""
    changes = root / CONST_OPENSPEC_CHANGES_DIR
    dirs = sorted(
        entry for entry in changes.glob(f"{item}-*") if entry.is_dir() and not entry.is_symlink()
    )
    return dirs[0].relative_to(root).as_posix() if dirs else ""
