"""The findings of the stage gates: each problem of a refused reply with its gate and code (#4846).

A gate writes each problem from a template of `MESSAGES.roadmap` whose key starts with `stage_`.
The code of a problem is the key of the template that the whole text matches: the standard parser
of format strings (`string.Formatter.parse`) gives the literal text and the fields of each
template, and each field matches any text. When two templates match, the template with more
literal text is the code. A template with less than `_LEAST_LITERAL` characters of literal text,
such as `{reference}`, matches almost any text, so it gives no code. A text that no template
matches has the code `uncoded`. A refusal that no gate of `check_gates` makes has the code of its
check, which is also its gate: `body`, `validate` or `plan-check` (#4725).
`finding_subject` gives the subject that the message of a finding names: the value of its field
`path`, `tool` or `command` (#5433).

`return_counts` compares the findings of a refused reply with the findings of the next reply. A
finding stays (it is stuck) when the next reply has a finding with the same gate and the same
normalised text: the digits masked and the spaces joined, so a finding that moves to another
group number is the same finding.

`stage_finding_classes.json` holds, for each code of the saved refused replies, its gate, its fix
class and its seed fix rate: the findings that the next reply did not have, the findings that had
a next reply, and the Wilson lower bound of the rate. `finding_classes` makes that file from the
replies.

`gate_extension` is the rule of the extra return of a reply that the checks refuse at the last
gate return (#4851). It reads the findings of the last two refused replies and the fix classes, and
it makes no model call.
"""

from __future__ import annotations

import dataclasses
import re
import string
from functools import cache
from typing import TYPE_CHECKING, Final, NamedTuple

from pydantic import BaseModel, ConfigDict

from devops_cli.lang import MESSAGES

if TYPE_CHECKING:
    pass

READ_GATE: Final[str] = "read"
# A template needs this many characters of literal text to give a code.
_LEAST_LITERAL: Final[int] = 12
_TEMPLATE_PREFIX: Final[str] = "stage_"
_PATH_FIELD: Final[str] = "path"
# The fields of a template that name the subject of a problem, in the order of their choice: the
# log of a refused reply names the subject of each finding and no other text of it (#5433).
_SUBJECT_FIELDS: Final[tuple[str, ...]] = (_PATH_FIELD, "tool", "command")
_SPACES: Final[re.Pattern[str]] = re.compile(r"(\s+)")
_DIGITS: Final[re.Pattern[str]] = re.compile(r"\d+")


class StageFinding(BaseModel):
    """One problem of a refused reply: the gate that found it, the code of its message, the path
    that it names (the `{path}` field of the template), and its text."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    gate: str
    code: str
    path: str | None = None
    text: str

    @property
    def key(self) -> tuple[str, str]:
        """The gate and the normalised text: two findings with the same key are the same."""
        return self.gate, " ".join(_DIGITS.sub("#", self.text).split())


class ReturnCounts(NamedTuple):
    """The findings of a refused reply (`before`), those that the next reply does not have
    (`gone`), those that it has again (`stuck`), and its other findings (`new`)."""

    before: int
    gone: int
    stuck: int
    new: int


class _Template(NamedTuple):
    key: str
    pattern: re.Pattern[str]
    literal: int
    anchor: str
    path_group: int | None
    subject_group: int | None


def _literal_pattern(text: str) -> str:
    """`text` as a pattern in which each run of white space matches any white space, or none."""
    return "".join(r"\s*" if part.isspace() else re.escape(part) for part in _SPACES.split(text))


def _template(key: str, text: str) -> _Template | None:
    """The pattern of the template `text`, or None when it has too little literal text."""
    try:
        parsed = list(string.Formatter().parse(text))
    except ValueError:
        return None
    literals = [literal for literal, _, _, _ in parsed]
    literal = sum(len(piece.strip()) for piece in literals)
    if literal < _LEAST_LITERAL:
        return None
    fields = [field for _, field, _, _ in parsed if field is not None]
    pattern = "".join(
        _literal_pattern(piece) + ("(.*?)" if field is not None else "")
        for piece, field, _, _ in parsed
    )
    anchor = max((word for piece in literals for word in piece.split()), key=len)
    path_group = fields.index(_PATH_FIELD) + 1 if _PATH_FIELD in fields else None
    subject = next((name for name in _SUBJECT_FIELDS if name in fields), None)
    subject_group = fields.index(subject) + 1 if subject is not None else None
    return _Template(
        key, re.compile(pattern, re.DOTALL), literal, anchor, path_group, subject_group
    )


@cache
def _templates() -> tuple[_Template, ...]:
    """The templates of `MESSAGES.roadmap` whose key starts with `stage_`, in the catalog order."""
    texts = (
        (item.name, getattr(MESSAGES.roadmap, item.name))
        for item in dataclasses.fields(MESSAGES.roadmap)
        if item.name.startswith(_TEMPLATE_PREFIX)
    )
    found = (_template(key, text) for key, text in texts if isinstance(text, str))
    return tuple(template for template in found if template is not None)


def finding_subject(finding: StageFinding) -> str | None:
    """The subject that the message of `finding` names: the value of the first field of
    `_SUBJECT_FIELDS` that the template of its code has (#5433). A finding of a check outside
    `check_gates`, an `uncoded` finding and a template with none of these fields give None."""
    if finding.path is not None:
        return finding.path
    template = next((t for t in _templates() if t.key == finding.code), None)
    if template is None or template.subject_group is None:
        return None
    match = template.pattern.fullmatch(finding.text.strip())
    return match.group(template.subject_group) if match else None


__all__ = [
    "READ_GATE",
    "ReturnCounts",
    "StageFinding",
    "finding_subject",
]
