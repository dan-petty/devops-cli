"""The steps before the merge of a change, read from the `tasks.md` of its change folder (#8585).

A plan can name a step that runs before the merge of its pull request, in a section whose heading
says `before the merge` or `pre-merge`. The step can be a checkbox that a person ticks when it has
run, or a plain bullet that starts `Pending a person:` (or `Pending an agent:`), which
`openspec/config.yaml` writes for a check that only a person can run. A plain list item with no
checkbox is a step too: no tick records that it ran, and `dan-petty/homelab#498` wrote its step as
a numbered list. A merge that runs before such a step causes an outage: `dan-petty/homelab#957` merged with the live move of the model gateway
database still pending.

The module is pure over the text of a `tasks.md`, so the merge verdict and the row `watch` read one
rule. `change_tasks_paths` gives the `tasks.md` of each change folder that a pull request changes,
and `read_pre_merge` reads each one at the head of the pull request.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

from markdown_it.token import Token

from devops_cli.config.constants import (
    CONST_OPENSPEC_ARCHIVE_DIR,
    CONST_OPENSPEC_ARCHIVED_FOLDER_RE,
    CONST_OPENSPEC_CHANGE_FOLDER_RE,
    CONST_OPENSPEC_CHANGES_DIR,
)
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.roadmap.body_hash import block_marker_of
from devops_cli.roadmap.step_files import CHECKBOXES, MARKDOWN, file_lines

if TYPE_CHECKING:
    from devops_cli.github.client import GitHubClient, PullRequestFile

# A heading names a step before the merge when it holds one of these phrases, in either case, at
# any level. The match is narrow on purpose: the plan writes its own heading (#8585).
_STEP_HEADING: Final[re.Pattern[str]] = re.compile(r"before the merge|pre-merge", re.IGNORECASE)
# A plain bullet that names a step that no checkbox holds: `Pending a person:`, `Pending person:`
# and `Pending an agent:` all match (`openspec/config.yaml` writes the first).
_PENDING_ITEM: Final[re.Pattern[str]] = re.compile(r"^Pending\b[^:]{0,40}:")


@dataclass(frozen=True)
class PreMergeStep:
    """One unfinished step before the merge: its text as the list item writes it, and `line`, the
    zero-based line of the item in its file, or -1 for a step that no file holds. It is no part of
    the comparison, as for `GroupTask.line`."""

    text: str
    line: int = field(default=-1, compare=False)


@dataclass(frozen=True)
class PreMergeFolder:
    """The gate of one change folder: the `tasks.md` path, the unfinished steps before the merge
    that it holds, and the error of a read that could not judge it."""

    path: str
    steps: tuple[PreMergeStep, ...] = ()
    error: str = ""

    @property
    def holds(self) -> bool:
        """Whether the folder holds an unfinished step, or no read of it could prove it clean."""
        return bool(self.steps) or bool(self.error)


def _section_marks(tokens: Sequence[Token]) -> list[tuple[int, int]]:
    """The line and the level of each top-level heading, and the line of each top-level job block
    marker, which ends a section as a heading of level 0 does (`section_text`)."""
    marks: list[tuple[int, int]] = []
    for token in tokens:
        if token.level != 0 or token.map is None:
            continue
        if token.type == "heading_open":
            marks.append((token.map[0], int(token.tag[1:])))
        elif block_marker_of(token) is not None:
            marks.append((token.map[0], 0))
    return marks


def _step_sections(tokens: Sequence[Token], lines: int) -> tuple[tuple[int, int], ...]:
    """The first line and the end line of each section whose heading names a step before the
    merge. A section ends at the next heading of its level or a higher one, at a top-level job
    block marker, or at the end of the file."""
    marks = _section_marks(tokens)
    headings = {
        token.map[0]: tokens[index + 1].content
        for index, token in enumerate(tokens)
        if token.type == "heading_open" and token.level == 0 and token.map is not None
    }
    found: list[tuple[int, int]] = []
    for position, (first, level) in enumerate(marks):
        title = headings.get(first)
        if title is None or _STEP_HEADING.search(title) is None:
            continue
        end = next(
            (start for start, deeper in marks[position + 1 :] if deeper <= level),
            lines,
        )
        found.append((first, end))
    return tuple(found)


def _is_unfinished(text: str, *, top: bool) -> bool:
    """Whether a list item names a step that has not run: an unticked checkbox, a plain item that
    starts `Pending` and holds a colon, or a plain item of the list of the section that holds no
    checkbox (`top`), because nothing records that such a step ran. A plain item that nests under
    another item is a note, not a step."""
    if text[:3] in CHECKBOXES:
        return text[:3] == CHECKBOXES[0]
    return top or _PENDING_ITEM.match(text) is not None


def unfinished_pre_merge_steps(tasks_md: str) -> tuple[PreMergeStep, ...]:
    """Each unfinished step of each section of `tasks_md` whose heading names a step before the
    merge, in file order. A fence holds no step of the plan: the parser gives list items alone."""
    tokens = MARKDOWN.parse(tasks_md)
    sections = _step_sections(tokens, len(file_lines(tasks_md)))
    steps: list[PreMergeStep] = []
    depth = 0
    for index, token in enumerate(tokens):
        if token.type == "list_item_open":
            depth += 1
        elif token.type == "list_item_close":
            depth -= 1
        if token.type != "inline" or index < 2 or tokens[index - 2].type != "list_item_open":
            continue
        line = token.map[0] if token.map else -1
        if not any(first <= line < end for first, end in sections):
            continue
        if _is_unfinished(token.content, top=depth == 1):
            steps.append(PreMergeStep(text=token.content, line=line))
    return tuple(steps)


def change_tasks_paths(files: Sequence[PullRequestFile]) -> tuple[str, ...]:
    """The `tasks.md` of each change folder that `files` changes, in file order, each once.

    A pull request that archives a change folder moves it, so the file at its head is the archived
    path, and the active path of that change is not read.
    """
    found: dict[str, tuple[str, bool]] = {}
    for changed in files:
        archived = re.fullmatch(CONST_OPENSPEC_ARCHIVED_FOLDER_RE, changed.filename)
        active = (
            None if archived else re.fullmatch(CONST_OPENSPEC_CHANGE_FOLDER_RE, changed.filename)
        )
        if archived is not None:
            change = archived.group("change")
            path = f"{CONST_OPENSPEC_ARCHIVE_DIR}/{archived.group('date')}-{change}/tasks.md"
        elif active is not None:
            change = active.group("change")
            path = f"{CONST_OPENSPEC_CHANGES_DIR}/{change}/tasks.md"
        else:
            continue
        if change not in found or (archived is not None and not found[change][1]):
            found[change] = (path, archived is not None)
    return tuple(path for path, _ in found.values())


def read_pre_merge(
    client: GitHubClient, repo: str, files: Sequence[PullRequestFile], head: str
) -> tuple[PreMergeFolder, ...]:
    """The gate over each change folder of `files`, read at the commit `head`.

    Only a folder that holds an unfinished step comes back, and so does each folder whose
    `tasks.md` GitHub answers with an error: a read that cannot judge a plan is no proof that its
    steps before the merge have run. A folder whose `tasks.md` is absent, binary or oversized
    holds no plan to judge, so it does not come back.
    """
    folders: list[PreMergeFolder] = []
    for path in change_tasks_paths(files):
        try:
            text = client.get_file_at(repo, path, head)
        except GitHubOperationError as exc:
            folders.append(PreMergeFolder(path=path, error=str(exc)))
            continue
        if text is None:
            # GitHub answers no file for an absent path, so the folder holds no plan to judge.
            continue
        steps = unfinished_pre_merge_steps(text)
        if steps:
            folders.append(PreMergeFolder(path=path, steps=steps))
    return tuple(folders)


__all__ = [
    "PreMergeFolder",
    "PreMergeStep",
    "change_tasks_paths",
    "read_pre_merge",
    "unfinished_pre_merge_steps",
]
