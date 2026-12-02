"""The repair scope of a fix turn after a push (#4028).

A fix turn may change only a path that the plan names and the files of the change folder
(`unplanned_paths`, #3824). The turn still costs model requests before that check stops it, and a
failed check whose cause lies outside the plan gives the turn nothing to fix. The step `fix-checks`
asks the scope first (`fix_checks_cause.judge_scope`): a failed check whose log names no path of the
scope gets no model fix.

The scope holds the file paths that the plan names in the code spans of its groups (a slash, a
known suffix, or an existing file under the checkout root, excluding commands and bare identifiers
such as function names), and the folder of the change (#4028, #6122). The log of the failed run is
the evidence: it names the files that a linter, a type check or a test reports, with the same paths
as the annotations of the check run.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from devops_cli.roadmap.implement.implement_size import is_plan_path
from devops_cli.roadmap.implement.implement_strays import plan_paths
from devops_cli.roadmap.step_files import TaskGroup


@dataclass(frozen=True)
class RepairScope:
    """The paths a fix turn may change: `paths` of the plan, in order, and every file under the
    change folder `folder`."""

    paths: tuple[str, ...]
    folder: str

    def names(self, log: str) -> bool:
        """Whether `log` names a path of the scope or a file of the change folder. A path is a whole
        word of the log: `src/app.py` is in `/runner/src/app.py:3` and not in `src/app.pyc`."""
        words = (rf"{re.escape(path)}(?![\w-])" for path in self.paths)
        return any(
            re.search(rf"(?<![\w.-]){tail}", log) for tail in (*words, re.escape(self.folder) + "/")
        )


def repair_scope(groups: Iterable[TaskGroup], folder: str, root: Path) -> RepairScope:
    """The scope of the plan `groups` and the change folder `folder`, relative to the checkout
    `root`. Keeps spans without spaces that match a plan path or exist as files under `root`."""
    paths = sorted(
        path
        for path in plan_paths(groups)
        if " " not in path and (is_plan_path(path) or (root / path).is_file())
    )
    return RepairScope(paths=tuple(paths), folder=folder)
