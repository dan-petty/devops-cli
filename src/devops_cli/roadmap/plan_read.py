"""The files of a plan that the jobs read (#3201).

`tree_files`, `files_at`, `change_root` and `tasks_at` read the change folder of an issue at a
revision. `created_paths` reads the paths that the groups of a `tasks.md` mark `(new)`, and
`group_files` reads the `Reads: ... Changes: ...` line of one group. A file that has no such line
raises `PlanReadError`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from devops_cli.config.constants import (
    CONST_OPENSPEC_CHANGES_DIR,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.step_files import (
    MARKDOWN,
    parse_task_groups,
)

_TASKS: Final[str] = "tasks.md"
_READS: Final[re.Pattern[str]] = re.compile(
    r"Reads: (?P<reads>.*?)\. Changes: (?P<changes>.*)\.$", re.M
)
_CODE_SPAN: Final[re.Pattern[str]] = re.compile(r"`(?P<text>[^`]+)`")
_NEW_MARK: Final[str] = MESSAGES.roadmap.stage_group_new


class PlanReadError(ValueError):
    """A file of a change folder that the plan reader cannot parse."""

    def __init__(self, path: str, reason: str) -> None:
        super().__init__(reason)
        self.path = path
        self.reason = reason


@dataclass(frozen=True)
class GroupFiles:
    """The paths of the `Reads: ... Changes: ...` line of a group: `creates` are the changed paths
    that the line marks `(new)`."""

    reads: list[str]
    changes: list[str]
    creates: list[str]


def _spans(text: str) -> list[tuple[str, str]]:
    return [
        (match["text"], text[match.end() : match.end() + len(_NEW_MARK)])
        for match in _CODE_SPAN.finditer(text)
    ]


def created_paths(tasks_md: str) -> list[str]:
    """The paths that the groups of `tasks_md` mark `(new)`, each once, in file order. It reads the
    marks in the text of each group (#3492)."""
    found = (
        path
        for group in parse_task_groups(tasks_md)
        for path, mark in _spans(group.text)
        if mark.startswith(_NEW_MARK)
    )
    return list(dict.fromkeys(found))


def group_files(text: str) -> GroupFiles:
    """The paths of the `Reads: ... Changes: ...` line in the text of a group. A code block holds
    no such line. Raises `PlanReadError` when the group has no such line."""
    prose = "\n".join(token.content for token in MARKDOWN.parse(text) if token.type == "inline")
    match = _READS.search(prose)
    if match is None:
        raise PlanReadError(_TASKS, MESSAGES.roadmap.plan_read_bad_tasks)
    reads = (
        []
        if match["reads"].strip() == MESSAGES.roadmap.stage_group_no_reads
        else [text for text, mark in _spans(match["reads"]) if not mark.startswith(_NEW_MARK)]
    )
    changes: list[str] = []
    creates: list[str] = []
    for path, mark in _spans(match["changes"]):
        changes.append(path)
        if mark.startswith(_NEW_MARK):
            creates.append(path)
    return GroupFiles(reads=reads, changes=changes, creates=creates)


# ── The files of a revision ───────────────────────────────────────────────────────────────


def tree_files(source: Path, rev: str, *, operation: str) -> list[str]:
    """The paths of the files that commit `rev` tracks."""
    listing = git(source, "ls-tree", "-r", "--name-only", "-z", rev, operation=operation)
    return [path for path in listing.split("\0") if path]


def files_at(source: Path, rev: str, paths: Sequence[str], *, operation: str) -> dict[str, str]:
    """The text of each of `paths` at commit `rev`."""
    return {path: git(source, "show", f"{rev}:{path}", operation=operation) for path in paths}


def change_root(files: Sequence[str], issue: int) -> tuple[str | None, list[str]]:
    """The change folder of `issue` among `files`, or the reasons that no one folder is found."""
    prefix = f"{CONST_OPENSPEC_CHANGES_DIR}/{issue}-"
    names = sorted(
        {
            path.split("/")[2]
            for path in files
            if path.startswith(prefix) and len(path.split("/")) > 3
        }
    )
    if len(names) == 1:
        return f"{CONST_OPENSPEC_CHANGES_DIR}/{names[0]}", []
    texts = MESSAGES.roadmap
    if not names:
        return None, [texts.plan_folder_none.format(issue=issue)]
    return None, [
        texts.plan_folder_many.format(
            count=len(names), issue=issue, folders=", ".join(f"`{name}`" for name in names)
        )
    ]


def tasks_at(source: Path, rev: str, issue: int, *, operation: str) -> str:
    """The text of `tasks.md` of the active change of `issue` at commit `rev`. A commit with no
    active change of `issue`, such as one that holds the change archived, gives an empty text."""
    files = tree_files(source, rev, operation=operation)
    root, _ = change_root(files, issue)
    path = f"{root}/{_TASKS}"
    if root is None or path not in files:
        return ""
    return files_at(source, rev, [path], operation=operation)[path]
