"""The requirement lines and acceptance criteria of an issue against the lists of a plan (#3019,
#3253).

About 10 of 37 plans of 2026-11-01 dropped an acceptance criterion of the issue. The reply now
holds a `criteria` list: one entry for each criterion, with the group that delivers it or
`pending-person` and a reason. `criterion_problems` refuses a reply that leaves one out.

A plan could also drop a requirement line that is no acceptance criterion: a named caller, a path,
a command or a design decision. `requirement_lines` gives each such line an ID in source order, and
the plan maps each ID to a group or to a stated reason.

An acceptance criterion is a top-level item of a list under a heading named `Acceptance criteria`
in the part of the issue body that a person wrote. The block of the refine job
(`devops-roadmap-refine`) has its own `Acceptance criteria` heading in another form, so the check
cuts that block off first. A body with no such heading has no criterion, and nothing is missing.
A criterion is the source text of its item (code spans and links as written) with a task-list mark
and the whitespace around and inside it removed. An entry matches when its text is the same.

A requirement line is a top-level bullet under a heading of the part that a person wrote, a
backticked repository path or `devops` command of its text, or a line that starts with `Decision:`.
The items of the acceptance-criteria list are left out, because `criteria` maps them. A bullet that
names a path or a command is one line of that kind, not two, and its text is the literal.
"""

from __future__ import annotations

import re
from typing import Final

from devops_cli.roadmap.body_hash import block_marker_of, extract_section_and_outside
from devops_cli.roadmap.markdown import commonmark_parser

_HEADING_TITLE: Final[re.Pattern[str]] = re.compile(r"acceptance criteria:?", re.IGNORECASE)
_TASK_MARK: Final[re.Pattern[str]] = re.compile(r"^\[[ xX]\]\s+")
# A top-level list sits at nesting level 0, so its items are at level 1.
_ITEM_LEVEL: Final[int] = 1
# U+FEFF is white space for the JavaScript `\\s` that `openspec` reads, and it is none for
# Python. Every other character of that class is white space for Python too.
JS_SPACE: Final[dict[int, str]] = {0xFEFF: " "}


def one_line(text: str) -> str:
    """The text on one line, so that a text of the reply adds no line, no task, no group, no
    section and no `Verification:` line to a file of the change. Each run of white space, a line
    break of markdown (`\\n`, `\\r`) and one of `str.splitlines` among them, becomes one space.
    The writer of the change folder and `StageCriterion` use this one fold (#5952)."""
    return " ".join(text.translate(JS_SPACE).split())


def _without_refine_block(body: str) -> str:
    """`body` without the block of the refine job, which has its own `Acceptance criteria`
    heading. A marker bounds the block only as an HTML block, so a quoted marker pair stays in
    the text that a person wrote (#6627)."""
    outside, _ = extract_section_and_outside(body)
    return outside


def acceptance_criteria(body: str) -> list[str]:
    """The acceptance criteria of the issue body: the top-level list items under each heading
    `Acceptance criteria` of the part that a person wrote, ending an open heading at a job block
    marker (`block_marker_of`, #6626), each on one line, in order."""
    tokens = commonmark_parser().parse(_without_refine_block(body))
    found: list[str] = []
    level = 0  # the level of the open `Acceptance criteria` heading, 0 when none is open
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            title = tokens[index + 1].content.strip()
            level = int(token.tag[1:]) if _HEADING_TITLE.fullmatch(title) else 0
        elif block_marker_of(token) is not None:
            level = 0
        elif level and token.type == "list_item_open" and token.level == _ITEM_LEVEL:
            inline = next(t for t in tokens[index + 1 :] if t.type == "inline")
            text = one_line(_TASK_MARK.sub("", inline.content.strip()))
            # A strikethrough that wraps the item cancels it (#4024). An inline span in an active
            # item does not start or end the text, so it stays.
            if text.startswith("~~") and text.endswith("~~") and len(text) > 4:
                continue
            if text and text not in found:
                found.append(text)
    return found
