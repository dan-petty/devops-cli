"""The conflicted files of a stopped rebase as numbered blocks (#12292).

`git merge-file` merges the three index stages of a file and marks each conflict. The model conflict
step gets this text and gives back one entry for each block, so its reply follows the size of the
conflict and not the size of the file. A conflict that is not in the text, such as a file that one
side renamed and the other side deleted, is one block with the full file.

The sides are `ours`, the commit that the rebase goes onto, and `theirs`, the commit of the branch.
A byte that is no UTF-8 text stays as it is: the text holds it as a surrogate escape.
"""

from __future__ import annotations

import itertools
import os
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal, cast

from pydantic import BaseModel, ConfigDict

from devops_cli.ai.client.structured import StructuredReply
from devops_cli.config.constants import CONST_GIT_CLI
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import GitOperationError
from devops_cli.exceptions.ai import ModelRetry
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.clone_git import git
from devops_cli.security.sanitizer import mask_secrets

# The length of a marker line. The markers of git have 7 characters, and a heading or a banner has a
# line of 7, 32 or 40 equal signs more often than one of 41.
_MARKER_SIZE: Final[int] = 41
_BLOCK_RE: Final[re.Pattern[str]] = re.compile(
    rf"^<{{{_MARKER_SIZE}}} ours\r?\n(?P<ours>.*?)"
    rf"^\|{{{_MARKER_SIZE}}} base\r?\n(?P<base>.*?)"
    rf"^={{{_MARKER_SIZE}}}\r?\n(?P<theirs>.*?)"
    rf"^>{{{_MARKER_SIZE}}} theirs(?:\r?\n|\Z)",
    re.M | re.S,
)
_MARKER_LINE_RE: Final[re.Pattern[str]] = re.compile(
    rf"^(?:<{{7,}} |\|{{7,}} |>{{7,}} |={{{_MARKER_SIZE}}}\r?$)", re.M
)
# The rebase merges with the histogram algorithm, and `git merge-file` has a different default.
_MERGE: Final[tuple[str, ...]] = (
    *("merge-file", "-p", "--object-id", "--zdiff3", "--diff-algorithm=histogram"),
    f"--marker-size={_MARKER_SIZE}",
    *("-L", "ours", "-L", "base", "-L", "theirs"),
)
_STAGES: Final[Mapping[str, str]] = {"1": "base", "2": "ours", "3": "theirs"}


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


@dataclass(frozen=True)
class ConflictBlock:
    """One conflict: the text of each side. A side that has no such file has an empty text."""

    ours: str = ""
    base: str = ""
    theirs: str = ""

    def marked(self, number: int) -> str:
        """The block with its marker lines, as the model reads it."""
        ours, base, theirs = (_lines(side) for side in (self.ours, self.base, self.theirs))
        return (
            f"{'<' * _MARKER_SIZE} block {number} ours\n{ours}{'|' * _MARKER_SIZE} base\n{base}"
            f"{'=' * _MARKER_SIZE}\n{theirs}{'>' * _MARKER_SIZE} theirs\n"
        )


@dataclass(frozen=True)
class ConflictedFile:
    """One conflicted file: the `parts` of its text, which are merged text or a conflict block, the
    sides that hold the file, and the sides whose text has no newline at its end."""

    path: str
    parts: tuple[str | ConflictBlock, ...] = ()
    held_by: tuple[str, ...] = ("base", "ours", "theirs")
    unterminated: frozenset[str] = frozenset()

    def blocks(self) -> Iterator[tuple[int, ConflictBlock]]:
        """Each conflict block with its number."""
        return enumerate((part for part in self.parts if not isinstance(part, str)), start=1)

    def request(self) -> dict[str, Any]:
        """The file as the model reads it: its path, the sides that hold it and the marked text."""
        number = itertools.count(1)
        text = "".join(
            part if isinstance(part, str) else part.marked(next(number)) for part in self.parts
        )
        readable = text.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
        return {"path": self.path, "held_by": list(self.held_by), "text": readable}


class ResolvedBlock(_StrictModel, StructuredReply):
    """What replaces one numbered conflict block of the file `path`, markers included: the text of
    one side, or the `text` of this entry."""

    path: str
    block: int
    take: Literal["ours", "theirs", "text"] = "text"
    text: str = ""


class ConflictResolution(_StrictModel, StructuredReply):
    """Structured answer from the shared model conflict resolver (#6640)."""

    resolved: bool = False
    blocks: tuple[ResolvedBlock, ...] = ()
    reason: str = ""


def conflicted_files(
    path: Path, names: Sequence[str], *, operation: str
) -> tuple[ConflictedFile, ...]:
    """The files `names` of a stopped rebase in the checkout `path`, as git merges their index
    stages. Raises `GitOperationError` for a file that git cannot merge as text."""
    stages: dict[str, dict[str, str]] = {name: {} for name in names}
    for entry in git(path, "ls-files", "-u", "-z", operation=operation).split("\0"):
        facts, _, name = entry.partition("\t")
        if name in stages:
            _mode, blob, stage = facts.split()
            stages[name][_STAGES[stage]] = blob
    empty = git(path, "hash-object", "-w", os.devnull, operation=operation)
    return tuple(
        _conflicted_file(path, name, blobs, empty, operation=operation)
        for name, blobs in stages.items()
    )


def _conflicted_file(
    path: Path, name: str, blobs: Mapping[str, str], empty: str, *, operation: str
) -> ConflictedFile:
    sides = {
        side: _git_text(path, "cat-file", "blob", blob, name=name, operation=operation)
        for side, blob in blobs.items()
    }
    ordered = (blobs.get(side, empty) for side in ("ours", "base", "theirs"))
    merged = _git_text(path, *_MERGE, *ordered, name=name, operation=operation)
    parts: list[str | ConflictBlock] = []
    at = 0
    for found in _BLOCK_RE.finditer(merged):
        parts += [merged[at : found.start()], ConflictBlock(**found.groupdict())]
        at = found.end()
    # No conflict in the text: the sides do not agree on the name, the mode or the file itself.
    kept = [*parts, merged[at:]] if parts else [ConflictBlock(**sides)]
    return ConflictedFile(
        path=name,
        parts=tuple(part for part in kept if part != ""),
        held_by=tuple(side for side in ("base", "ours", "theirs") if side in blobs),
        unterminated=frozenset(
            side for side, text in sides.items() if text and not text.endswith("\n")
        ),
    )


def _git_text(path: Path, *args: str, name: str, operation: str) -> str:
    """The exact output of `git <args>` for the file `name`. The exit status of `merge-file` is the
    number of conflicts, 127 at most, so only a larger one, or any of a different command, is an
    error."""
    done = run_subprocess(
        [CONST_GIT_CLI, "-C", str(path), *args], check=False, quiet=True, text=False
    )
    # `run_subprocess` gives bytes here, as the type of its result does not say.
    out, err = (cast("bytes", stream or b"") for stream in (done.stdout, done.stderr))
    if not 0 <= done.returncode <= (127 if args[0] == _MERGE[0] else 0):
        reason = mask_secrets(err.decode("utf-8", "replace").strip())
        raise GitOperationError(
            MESSAGES.roadmap.git_failed.format(command=f"{args[0]} {name}", reason=reason),
            operation=operation,
        )
    return out.decode("utf-8", "surrogateescape")


def fill_blocks(
    conflicts: Sequence[ConflictedFile], resolution: ConflictResolution
) -> dict[str, str | None]:
    """The text of each conflicted file with the entries of the reply in place of its blocks, or
    None for a file to delete. The text outside the blocks stays as git merged it. Raises
    `ModelRetry` when the reply misses a block, gives one two times, names one that does not exist,
    or keeps a conflict marker."""
    texts = MESSAGES.roadmap
    wanted = [(file.path, number) for file in conflicts for number, _block in file.blocks()]
    given: dict[tuple[str, int], ResolvedBlock] = {}
    for entry in resolution.blocks:
        key = (entry.path, entry.block)
        names = {"block": entry.block, "path": entry.path}
        if key not in wanted:
            raise ModelRetry(texts.conflict_block_unknown.format(**names))
        if key in given:
            raise ModelRetry(texts.conflict_block_twice.format(**names))
        if entry.take == "text" and _MARKER_LINE_RE.search(entry.text):
            raise ModelRetry(texts.conflict_block_marker.format(**names))
        given[key] = entry
    for name, number in wanted:
        if (name, number) not in given:
            raise ModelRetry(texts.conflict_block_missing.format(block=number, path=name))
    return {
        file.path: _filled(file, [given[file.path, number] for number, _block in file.blocks()])
        for file in conflicts
    }


def _filled(file: ConflictedFile, entries: Sequence[ResolvedBlock]) -> str | None:
    """The text of `file` with `entries` in place of its blocks. An empty text deletes a file that
    `ours` or `theirs` does not hold, unless the reply takes the side that holds it."""
    left = iter(entries)
    text = "".join(
        part
        if isinstance(part, str)
        else _replacement(file, part, next(left), last=at == len(file.parts))
        for at, part in enumerate(file.parts, start=1)
    )
    held = {"ours", "theirs"} <= set(file.held_by)
    keeps = held or any(entry.take in file.held_by for entry in entries)
    return text if text or keeps else None


def _replacement(
    file: ConflictedFile, block: ConflictBlock, entry: ResolvedBlock, *, last: bool
) -> str:
    """The text for `block`, with the line ends of its sides. The `last` part of a file ends with no
    newline when the sides that it comes from have none there."""
    if entry.take == "text":
        text = _lines(entry.text.replace("\r\n", "\n"))
        if "\r\n" in block.ours + block.theirs:
            text = text.replace("\n", "\r\n")
        sources = {"ours", "theirs"} & set(file.held_by)
    else:
        text, sources = (block.ours if entry.take == "ours" else block.theirs), {entry.take}
    if last and sources and sources <= file.unterminated:
        return text.removesuffix("\n").removesuffix("\r")
    return text


def _lines(text: str) -> str:
    """`text` with a newline at its end, unless it is empty."""
    return text if not text or text.endswith("\n") else f"{text}\n"


__all__ = [
    "ConflictBlock",
    "ConflictResolution",
    "ConflictedFile",
    "ResolvedBlock",
    "conflicted_files",
    "fill_blocks",
]
