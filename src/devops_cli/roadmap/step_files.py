"""What an implement step reads of the checkout, and what the stage job counts for it.

A `tasks.md` holds numbered groups (`## <n>. <title>`), and a step runs one group. The step reads
the files that the tasks of the group name in code spans, each packed to at most
`CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS` tokens, and opens the rest with its tools. The stage job
measures a task group with the same parser, the same files and the same text, so a group costs in
the plan what its step reads.
"""

from __future__ import annotations

import io
import os
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from markdown_it.token import Token

from devops_cli.ai.context_budget import truncate_to_token_limit
from devops_cli.ai.context_packer import ContextPacker, PackingConfig
from devops_cli.config.constants import CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import block_marker_of
from devops_cli.roadmap.markdown import commonmark_parser

MARKDOWN = commonmark_parser()
CHECKBOXES = ("[ ]", "[x]", "[X]")
_VERIFICATION = "Verification:"
# A code span of a `Verification:` line is a command only when it starts with this mark, as a
# shell prompt marks a command in a document (#3596). Every other code span is prose.
COMMAND_MARK = "$ "
# The suffix of the `Verification:` line of a test that must fail on the base commit (the stage
# template), and the `Kind:` line that a plan may write for a group (#3042).
FAILS_ON_BASE = MESSAGES.roadmap.stage_task_test.rsplit("`", 1)[1].strip()
KIND_LINE: re.Pattern[str] = re.compile(r"^Kind: (?P<kind>\w+)\.", re.M)
# The `Adds:` line of a group names each identifier that the group adds, each in a code span (#3453).
ADDS_LINE: re.Pattern[str] = re.compile(r"^Adds: (?P<adds>.+?)[ \t]*$", re.M)
# The text between the code spans of the line that names nothing: the commas, the spaces and a
# full stop.
_ADDS_SEPARATORS: re.Pattern[str] = re.compile(r"[,\s.]+")


@dataclass(frozen=True)
class GroupTask:
    """One task of a group: its text with the checkbox, and whether it is ticked. `line` is the
    zero-based line of the task in its file, or -1 for a task that no file holds. It is no part of
    the comparison: a blank line that moves a task changes no task."""

    text: str
    ticked: bool
    verification: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    fails_on_base: bool = False
    line: int = field(default=-1, compare=False)


@dataclass(frozen=True)
class TaskGroup:
    """A numbered `##` section of a `tasks.md`: its tasks, and its text from its heading to the
    next `##` heading. `line` is the zero-based line of the heading in its file, or -1 for a group
    that no file holds. It is no part of the comparison, as for a task."""

    number: int
    title: str
    tasks: tuple[GroupTask, ...]
    text: str
    line: int = field(default=-1, compare=False)

    @property
    def is_behavior(self) -> bool:
        """Whether the group adds or changes what the code does, as the plan reader judges it: the
        group says `Kind: behavior.`, or its first task's `Verification:` line ends with
        `fails on the base`."""
        found = KIND_LINE.search(self.text)
        if found is not None and found["kind"] == "behavior":
            return True
        return bool(self.tasks) and self.tasks[0].fails_on_base

    @property
    def verification_commands(self) -> tuple[str, ...]:
        """The code spans of the `Verification:` lines of the tasks, each once, in file order."""
        return tuple(dict.fromkeys(c for task in self.tasks for c in task.verification))

    @property
    def named_paths(self) -> tuple[str, ...]:
        """The code spans of the text of the tasks, each once: the files the group may name."""
        return tuple(dict.fromkeys(p for task in self.tasks for p in task.paths))

    @property
    def added_names(self) -> tuple[str, ...]:
        """The code spans of the `Adds:` line of the group, each once, in file order, and none for
        a group with no such line."""
        return tuple(
            dict.fromkeys(
                span
                for found in ADDS_LINE.finditer(self.text)
                for span in code_spans(found["adds"])
            )
        )


def _code_spans(inline: Token) -> tuple[str, ...]:
    """The code spans of an inline token."""
    return tuple(child.content for child in inline.children or () if child.type == "code_inline")


def code_spans(text: str) -> tuple[str, ...]:
    """The code spans of `text`, a line of inline markdown, in order."""
    return tuple(span for token in MARKDOWN.parseInline(text) for span in _code_spans(token))


def document_code_spans(text: str) -> tuple[str, ...]:
    """The code spans of the markdown document `text`, in order. A code block holds none."""
    return tuple(
        span
        for token in MARKDOWN.parse(text)
        if token.type == "inline"
        for span in _code_spans(token)
    )


def task_boxes(text: str) -> tuple[bool, ...]:
    """Whether each checkbox of the markdown document `text` is ticked, in order. A list item at
    any level whose text starts with a checkbox has one."""
    tokens = MARKDOWN.parse(text)
    boxes = (
        token.content[:3]
        for index, token in enumerate(tokens)
        if token.type == "inline" and index >= 2 and tokens[index - 2].type == "list_item_open"
    )
    return tuple(box != CHECKBOXES[0] for box in boxes if box in CHECKBOXES)


def _outside_spans(line: str) -> str:
    """The words of `line` that no code span holds, joined with a comma, or an empty text when
    each name is in a code span."""
    rest = line
    for span in code_spans(line):
        rest = rest.replace(f"`{span}`", "")
    return ", ".join(word for word in _ADDS_SEPARATORS.split(rest) if word)


def adds_problem(text: str) -> str | None:
    """Why the `Adds:` line of `text` is malformed, or None when the group has no such line or
    names each identifier that it adds in a code span. A line that holds no code span, or that
    names an identifier outside one, is malformed (#3453)."""
    found = ADDS_LINE.search(text)
    if found is None:
        return None
    line = found["adds"]
    outside = _outside_spans(line)
    if code_spans(line) and not outside:
        return None
    return MESSAGES.roadmap.plan_read_adds_outside_span.format(text=outside or line)


def _list_items(tokens: Sequence[Token]) -> Iterator[Sequence[Token]]:
    """The tokens of each top-level list item of `tokens`."""
    start = 0
    for index, token in enumerate(tokens):
        if token.type == "list_item_open" and token.level == 1:
            start = index
        elif token.type == "list_item_close" and token.level == 1:
            yield tokens[start : index + 1]


def _task_of(item: Sequence[Token]) -> GroupTask | None:
    """The task a list item is, or None when its text starts with no checkbox. A code span of a
    `Verification:` line is a command only when it starts with `$ `, and the task keeps the command
    without the mark. Every other code span of the line is prose and gives no command (#3596)."""
    lines = [token for token in item if token.type == "inline"]
    if not lines or lines[0].content[:3] not in CHECKBOXES:
        return None
    checks = [line for line in lines[1:] if line.content.startswith(_VERIFICATION)]
    verification = tuple(
        span.removeprefix(COMMAND_MARK)
        for line in checks
        for span in _code_spans(line)
        if span.startswith(COMMAND_MARK)
    )
    return GroupTask(
        text=lines[0].content,
        ticked=lines[0].content[:3] != CHECKBOXES[0],
        verification=verification,
        paths=_code_spans(lines[0]),
        fails_on_base=any(line.content.endswith(FAILS_ON_BASE) for line in checks),
        line=lines[0].map[0] if lines[0].map else -1,
    )


def _headings(tokens: Sequence[Token], tag: str) -> list[tuple[int, int, str]]:
    """The index, the first line and the text of each heading of `tag` at the top level. A heading in a
    list item or a quote is text of that item, not a heading of the file."""
    return [
        (index, token.map[0], tokens[index + 1].content)
        for index, token in enumerate(tokens)
        if token.type == "heading_open"
        and token.tag == tag
        and token.level == 0
        and token.map is not None
    ]


def section_text(body: str, titles: frozenset[str]) -> str:
    """The text of each section of `body` whose heading is one of `titles`, heading included.
    A section ends at the next heading of its level or a higher one, or at a top-level job block
    marker (`block_marker_of`, #6626)."""
    tokens = MARKDOWN.parse(body)
    lines = body.splitlines()
    marks: list[tuple[int, int, str | None]] = []
    for index, token in enumerate(tokens):
        if token.level != 0 or token.map is None:
            continue
        if token.type == "heading_open":
            marks.append((token.map[0], int(token.tag[1:]), tokens[index + 1].content))
        elif block_marker_of(token) is not None:
            marks.append((token.map[0], 0, None))
    found: list[str] = []
    for position, (first, level, title) in enumerate(marks):
        if title is None or title.strip().casefold() not in titles:
            continue
        end = next(
            (start for start, deeper, _ in marks[position + 1 :] if deeper <= level), len(lines)
        )
        found.append("\n".join(lines[first:end]).rstrip())
    return "\n\n".join(found)


def file_lines(text: str) -> list[str]:
    """The lines of `text` with their line ends, split as markdown-it splits: at `\\n`, `\\r` and
    `\\r\\n`, and nowhere else. `"".join` of the lines is `text`. The line numbers of the tokens
    index this list."""
    return io.StringIO(text, newline="").readlines()


def parse_task_groups(tasks_md: str) -> list[TaskGroup]:
    """The numbered groups of a `tasks.md`, in file order. A `##` section whose heading is not
    `<n>. <title>`, such as `## Workflow follow-up`, is no group, and ends the one before it."""
    tokens = MARKDOWN.parse(tasks_md)
    lines = [line.rstrip("\r\n") for line in file_lines(tasks_md)]
    headings = _headings(tokens, "h2")
    groups: list[TaskGroup] = []
    for position, (index, first_line, heading) in enumerate(headings):
        number, dot, title = heading.partition(". ")
        if not dot or not number.isdigit():
            continue
        last = headings[position + 1] if position + 1 < len(headings) else None
        end_index = last[0] if last else len(tokens)
        end_line = last[1] if last else len(lines)
        tasks = (_task_of(item) for item in _list_items(tokens[index:end_index]))
        groups.append(
            TaskGroup(
                number=int(number),
                title=title,
                tasks=tuple(task for task in tasks if task is not None),
                text="\n".join(lines[first_line:end_line]).rstrip(),
                line=first_line,
            )
        )
    return groups


def named_files(source: Path, group: TaskGroup) -> list[Path]:
    """The files of the checkout that the group names: each code span of its tasks that is an
    existing file inside the checkout. A span that names a file that does not exist yet is
    left out."""
    root = source.resolve()
    resolved = (Path(os.path.normpath(root / span)) for span in group.named_paths)
    return [path for path in resolved if path.is_relative_to(root) and os.path.isfile(path)]


def packed_file(path: Path) -> str:
    """A file for the inputs: a Python file as its signatures, any other as its start."""
    if path.suffix == ".py":
        config = PackingConfig(
            max_tokens=CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS, strip_private=False
        )
        return ContextPacker().pack_file(path, config=config).content
    text = path.read_text(encoding="utf-8", errors="replace")
    return truncate_to_token_limit(text, CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS)


__all__ = [
    "ADDS_LINE",
    "CHECKBOXES",
    "MARKDOWN",
    "GroupTask",
    "TaskGroup",
    "adds_problem",
    "code_spans",
    "file_lines",
    "named_files",
    "packed_file",
    "parse_task_groups",
    "section_text",
]
