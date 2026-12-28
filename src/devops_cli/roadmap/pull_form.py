"""The body of a pull request that the jobs write, and the form of a plan body (#3198, #3314).

commitizen checks each pull request title (#8045), so this module holds no rule of one. It builds
the body of a delivery (`build_body`) and builds and checks the body of a plan
(`build_plan_body`, `plan_body_problems`). It refuses a `Refs #` footer line of the final paragraph
of a body (`refs_footer_problems`), because release-please writes it as a closing reference in the
release pull request (#9517). It also holds the rules of the summary of an issue title
(`summary_problems`, `summary_length`) and the placeholder rule of a model reply
(`is_placeholder`, `ends_cut`, `ReplyText`).

The squash commit takes the body of a pull request as its message (CONTRIBUTING.md, section 4).
The module never cuts a text. A text that breaks a rule is refused, and the caller writes a
shorter one. A cut text ends with `...` and reads as a mistake. The functions read no file and make
no request.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Annotated, Final, Literal

from pydantic import AfterValidator
from pydantic_core import PydanticCustomError

from devops_cli.config.constants import (
    CONST_OPENSPEC_ARCHIVED_DIR_RE,
    CONST_OPENSPEC_CHANGE_DIR_RE,
    CONST_ROADMAP_IMPLEMENT_BODY_MAX_CHARS,
)
from devops_cli.exceptions import ValidationError
from devops_cli.lang import MESSAGES

# The most characters of the summary of an issue title (CONTRIBUTING.md, Naming): the part after
# `<type>(<scope>): `.
SUMMARY_MAX_CHARS: Final[int] = 60
# The marks that a text cut short ends with: three periods, or the ellipsis character.
_CUT_MARKS: Final[tuple[str, ...]] = ("...", "\u2026")


def summary_length(text: str) -> int:
    """The length of `text` in UTF-16 code units, as GitHub and a browser count it: a character
    outside the Basic Multilingual Plane, such as an emoji, counts as two (#3249). A lone
    surrogate, which a byte that is no UTF-8 gives in argv, counts as one."""
    return len(text) + sum(ord(char) > 0xFFFF for char in text)


# The most characters of the text above the `Plans` line of a plan body, with the whitespace at its
# two ends removed: what the change does and why, as the squash message takes it. The `Plans`,
# `Change:` and attribution lines do not count, and `measured_body_text` gives the text that each
# check measures. The implement job also takes at most this much text for the why of its body.
BODY_MAX_CHARS: Final[int] = CONST_ROADMAP_IMPLEMENT_BODY_MAX_CHARS
# The fewest characters of the text above `Plans`: what the change does, and why. A shorter text
# is a placeholder in all but name.
_BODY_TEXT_MIN_CHARS: Final[int] = 20
# The most characters after the `Change:` line: the attribution lines of the agent.
_TRAILER_MAX_CHARS: Final[int] = 400
# The first word and issue number of a summary, such as `plan #2950 Add coverage`: the word before
# the number, the number (ASCII digits), and the text after them. Words before the word, spaces
# before the number, a colon after it and a dash before the text do not hide the repeat (#3255).
_LEAD: Final[re.Pattern[str]] = re.compile(
    r"(?:\S+\s+)*?(?P<word>[^\W\d_][\w-]*)\s+#(?P<number>[0-9]+)(?![0-9])[\s:\u2013\u2014-]*"
    r"(?P<rest>.*)"
)
# The marker line of each body: `Closes #<issue>` in a delivery and `Plans #<issue>` in a plan,
# when the whitespace at the ends of the line is removed. It ends the text that the body limit
# measures. The issue has ASCII digits only, because GitHub links no other digit (#6735).
type MarkerLine = Literal["Closes", "Plans"]
_MARKER_LINES: Final[dict[MarkerLine, re.Pattern[str]]] = {
    "Closes": re.compile(r"Closes #(?P<issue>[0-9]+)"),
    "Plans": re.compile(r"Plans #(?P<issue>[0-9]+)"),
}
# GitHub closes the issue that follows one of these words, with an optional colon.
_CLOSING_REFERENCE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+(?:[\w.-]+/[\w.-]+)?#\d+", re.IGNORECASE
)
# The footer line of the final paragraph that names an issue with no closing keyword, such as
# `Refs #8889`: release-please writes it as a closing reference in the body of the release pull
# request, and GitHub closes that issue when it merges (#9517). The issue has ASCII digits only,
# as the marker lines do.
_REFS_FOOTER: Final[re.Pattern[str]] = re.compile(r"refs\s+#[0-9]", re.IGNORECASE)
# The blank line, with the whitespace of its two lines, that ends a paragraph of a body.
_PARAGRAPH_BREAK: Final[re.Pattern[str]] = re.compile(r"\n[ \t]*\n")
_CHANGE_LINES: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(rf"Change: `{CONST_OPENSPEC_CHANGE_DIR_RE}/`"),
    re.compile(rf"Change: `{CONST_OPENSPEC_ARCHIVED_DIR_RE}/`"),
)
_ATTRIBUTION: Final[re.Pattern[str]] = re.compile(
    r"^(?:Co-Authored-By:|Claude-Session:|\W*Generated (?:with|by)\b)|claude\.ai/code/session",
    re.IGNORECASE | re.MULTILINE,
)
# What the pull request template leaves in a body that nobody edited: its comment. A name in angle
# brackets in the `Closes` line or the `Change:` line is no match of those two lines.
_TEMPLATE_COMMENT: Final[str] = "<!--"
# The texts that a model writes when it has nothing to write. A text is a placeholder when it is
# one of these, with no case and no punctuation around it.
_PLACEHOLDERS: Final[frozenset[str]] = frozenset(
    {
        "x",
        "y",
        "xx",
        "xxx",
        "foo",
        "bar",
        "test",
        "n/a",
        "na",
        "none",
        "nothing",
        "summary",
        "description",
        "title",
        "body",
        "why",
        "text",
        "probe",
        # The stub texts that the census of 2026-11-11 found in refine sections (#4799).
        "ignore",
        "pending",
        "draft",
        "temporary",
    }
)
# The first words that say that the text is a stub, whatever follows them (#12038). A text that
# starts with one of these words stands in for the real text, such as `Placeholder reason.` or
# `TODO: run the script`. A word that can open a real text, such as `Draft`, `Test` or `x`, stays
# in `_PLACEHOLDERS` alone.
_PLACEHOLDER_LEAD_WORDS: Final[frozenset[str]] = frozenset(
    {"placeholder", "lorem", "tbd", "todo", "wip", "fixme"}
)
_PLACEHOLDER_EDGES: Final[str] = " \t\r\n.,:;!?-_*<>[]()`'\""
# The start of the text that a model writes when it declines the task: "Not yet: I need to inspect
# the repository first." (#3104). It stands in for the real text, whatever follows it.
_PLACEHOLDER_LEAD: Final[str] = "not yet:"
# The pydantic error type of a `ReplyText` that holds a placeholder: a caller tells it from another
# violation of the schema (#3478).
PLACEHOLDER_ERROR_TYPE: Final[str] = "placeholder_text"


# The end of a text that a model cut by choice: `(truncated)`, or `[truncated` and any text up to
# `]`, with an optional ellipsis before it, in any case. Only the end counts, so a text that names
# the marker in a sentence stays valid (#8953).
_CUT_END: Final[re.Pattern[str]] = re.compile(
    r"(?:\.{3}|\u2026)?\s*(?:\(truncated\)|\[truncated[^\]]*\])\s*$", re.IGNORECASE
)


def ends_cut(text: str) -> bool:
    """Whether `text` ends in the marker of a cut, such as ``... (truncated)`` or
    `[truncated at 4000 chars]`: the model wrote part of the text and marked the rest as cut."""
    return _CUT_END.search(text) is not None


def _first_word(text: str) -> str:
    """The first word of `text` after the leading whitespace and punctuation, without case."""
    kept = text.lstrip(_PLACEHOLDER_EDGES)
    word = kept.split(maxsplit=1)[0] if kept else ""
    return word.strip(_PLACEHOLDER_EDGES).casefold()


def is_placeholder(text: str) -> bool:
    """Whether `text` is a text that stands in for the real text, such as `x`, `placeholder`,
    "Not yet: I need to inspect the repository first." or "Placeholder reason." (#12038)."""
    kept = text.strip(_PLACEHOLDER_EDGES).casefold()
    return (
        kept in _PLACEHOLDERS
        or _first_word(text) in _PLACEHOLDER_LEAD_WORDS
        or text.strip().casefold().startswith(_PLACEHOLDER_LEAD)
    )


def _reply_text(text: str) -> str:
    """The text of a free-text field of a model reply, refused when it is a placeholder or ends in
    the marker of a cut (#8953). A blank text stays: a field that must hold text says so in its own
    constraint."""
    if is_placeholder(text):
        raise PydanticCustomError(PLACEHOLDER_ERROR_TYPE, MESSAGES.roadmap.reply_placeholder)
    if ends_cut(text):
        raise PydanticCustomError(PLACEHOLDER_ERROR_TYPE, MESSAGES.roadmap.reply_cut)
    return text


# A free-text field of a model reply that refine reads: one rule for a placeholder, the rule of the
# pull request form (#3478).
ReplyText = Annotated[str, AfterValidator(_reply_text)]


def _repeat_problems(summary: str) -> list[str]:
    """What a summary that starts with `<word> #<number>` repeats: the word as the first word of
    the text after the number (`plan #2950 plan coverage`), or the number in that text. A later
    use of the word is not judged, because `plan #3200 Refuse a plan that ...` is a right title."""
    texts = MESSAGES.pr
    found = _LEAD.match(summary)
    if found is None:
        return []
    word, number, rest = found["word"], found["number"], found["rest"]
    problems = []
    first = rest.split(maxsplit=1)[0].strip(_PLACEHOLDER_EDGES) if rest else ""
    if first.casefold() == word.casefold():
        problems.append(texts.form_title_repeat_word.format(word=word, number=number))
    if re.search(rf"#{number}(?![0-9])", rest):
        problems.append(texts.form_title_repeat_number.format(number=number))
    return problems


def summary_problems(summary: str) -> list[str]:
    """What breaks the summary of an issue title that a job writes, one text for each problem: the
    summary has at most `SUMMARY_MAX_CHARS` characters (`summary_length`), ends with no `...`, is
    no placeholder and repeats no word and no issue number."""
    texts = MESSAGES.pr
    if is_placeholder(summary):
        return [texts.form_placeholder.format(part="summary", text=summary.strip())]
    problems = []
    length = summary_length(summary)
    if length > SUMMARY_MAX_CHARS:
        problems.append(texts.form_summary_long.format(length=length, limit=SUMMARY_MAX_CHARS))
    if summary.rstrip().endswith(_CUT_MARKS):
        problems.append(texts.form_summary_cut)
    return [*problems, *_repeat_problems(summary)]


def _change_problems(lines: Sequence[str]) -> tuple[list[str], int | None, int | None]:
    """The problems of the `Change:` line, the issue its folder names and the index of its line."""
    texts = MESSAGES.pr
    found = [
        (i, m)
        for i, line in enumerate(lines)
        for pattern in _CHANGE_LINES
        if (m := pattern.fullmatch(line))
    ]
    if len(found) != 1:
        return [texts.form_change_missing], None, None
    index, match = found[0]
    return [], int(match["issue"]), index


def plan_body_problems(body: str, issue: int) -> list[str]:
    """What breaks the form of the body of a plan pull request for `issue` (#3314), one text for
    each problem, and none when the body is right.

    A plan delivers nothing, so its body has the text, then the line `Plans #<issue>`, then the
    line `Change:` with the active folder of the same issue in a code span, then, when given, the
    attribution lines. It closes no issue. The limit of `BODY_MAX_CHARS` characters measures the
    text above the line `Plans`, with the whitespace at its start and at its end removed, that
    `measured_body_text` gives. The text is no placeholder and keeps nothing of the pull request
    template.
    """
    texts = MESSAGES.pr
    lines = body.strip().splitlines()
    plans = _marker_lines(lines, "Plans")
    problems: list[str] = []
    if len(plans) != 1 or plans[0][1] != issue:
        problems.append(texts.form_plans_missing.format(issue=issue))
    if _CLOSING_REFERENCE.search(body):
        problems.append(texts.form_plan_closes)
    change_problems, change_issue, change_at = _change_problems(lines)
    problems += change_problems
    if change_issue is not None and change_issue != issue:
        problems.append(texts.form_plan_change_differs.format(issue=issue, change=change_issue))
    if len(plans) == 1 and change_at is not None:
        plans_at = plans[0][0]
        if plans_at > change_at:
            problems.append(texts.form_plan_order)
        else:
            problems += _text_problems(measured_body_text(body, "Plans"))
            problems += _trailer_problems("\n".join(lines[change_at + 1 :]))
    if _TEMPLATE_COMMENT in body:
        problems.append(texts.form_template_text)
    return problems


def _final_paragraph(body: str) -> str:
    """The last paragraph of `body`, the one that ends it: the block that `_PARAGRAPH_BREAK` gives
    last, and the whole body when it holds no blank line (#9517)."""
    return _PARAGRAPH_BREAK.split(body.strip())[-1]


def refs_footer_problems(body: str) -> list[str]:
    """What a `Refs #` footer line of the final paragraph of `body` closes (#9517), one text for
    each such line, and none when that paragraph holds no such line.

    release-please writes such a line as `closes [#<issue>]` in the body of the release pull
    request, and GitHub closes that issue when the release pull request merges. A `Refs #` line
    above the final paragraph gives no reference, and neither does a closing keyword there."""
    texts = MESSAGES.pr
    return [
        texts.form_refs_footer.format(line=line.strip())
        for line in _final_paragraph(body).splitlines()
        if _REFS_FOOTER.match(line.strip())
    ]


def marker_issue(text: str, line: MarkerLine) -> int | None:
    """The issue of `text` when it is the marker line `<line> #<issue>` once the whitespace at its
    two ends is removed, and None for any other text.

    Each reader of the `Closes` line and of the `Plans` line takes the line by this one rule: the
    form checks, the measure of the body limit, the plan check and the grounding of a plan. Thus
    no two readers of one body take a different line as the marker line (#6735)."""
    match = _MARKER_LINES[line].fullmatch(text.strip())
    return int(match["issue"]) if match else None


def _marker_lines(lines: Sequence[str], line: MarkerLine) -> list[tuple[int, int]]:
    """The index and the issue of each of `lines` that `marker_issue` takes as the line `line`."""
    return [(i, n) for i, text in enumerate(lines) if (n := marker_issue(text, line)) is not None]


def measured_body_text(body: str, line: MarkerLine) -> str:
    """The text of `body` above its first marker line `<line> #<issue>` that `marker_issue` takes,
    with the whitespace at the two ends of the text removed, and the whole body when it has no
    such line: the part that the limit of `BODY_MAX_CHARS` characters measures (#6633).

    The plan form check and the plan check both measure this text, so they agree on one body. The
    lines are those of `body.strip()`, which the form check reads, so a blank line at the start
    counts at no check. The form check counts each marker line that
    `marker_issue` takes, so a second marker line below the first one is a problem, and no text
    below the first one passes unmeasured (#6735)."""
    lines = body.strip().splitlines()
    markers = _marker_lines(lines, line)
    end = markers[0][0] if markers else len(lines)
    return "\n".join(lines[:end]).rstrip()


def _text_problems(text: str) -> list[str]:
    """The problems of `text`, the text of a plan body above the line `Plans` that
    `measured_body_text` gives, and of its length: the limit of `BODY_MAX_CHARS` characters
    measures that text. A text that ends with `...` is cut, and the caller writes the whole text."""
    texts = MESSAGES.pr
    problems = []
    if _ATTRIBUTION.search(text):
        problems.append(texts.form_attribution_first)
    elif is_placeholder(text):
        problems.append(texts.form_placeholder.format(part="body", text=text))
    elif len(text) < _BODY_TEXT_MIN_CHARS:
        problems.append(
            texts.form_plan_body_short.format(length=len(text), minimum=_BODY_TEXT_MIN_CHARS)
        )
    if len(text) > BODY_MAX_CHARS:
        problems.append(
            texts.form_body_long.format(line="Plans", length=len(text), limit=BODY_MAX_CHARS)
        )
    if text.endswith(_CUT_MARKS):
        problems.append(texts.form_body_cut)
    return problems


def _trailer_problems(trailer: str) -> list[str]:
    if len(trailer.strip()) > _TRAILER_MAX_CHARS:
        return [
            MESSAGES.pr.form_trailer_long.format(
                length=len(trailer.strip()), limit=_TRAILER_MAX_CHARS
            )
        ]
    return []


def _refuse(problems: Sequence[str], field: str) -> None:
    """Raise `ValidationError` with every problem when there is one."""
    if problems:
        raise ValidationError("\n".join(f"- {problem}" for problem in problems), field=field)


def build_body(*, why: str, issue: int, change: str | None, attribution: Sequence[str] = ()) -> str:
    """The body of the pull request: `why`, the line `Closes #<issue>`, the line `Change:` with
    the folder `change` (a path under `openspec/changes/`, with no slash at its end) when there is
    one, and each of `attribution` as a paragraph. Nothing is cut.

    A closing keyword before an issue reference in `why` or in `attribution` raises
    `ValidationError`: a model can write these texts, and the merge would close that issue too."""
    parts = [why.strip(), f"Closes #{issue}"]
    if change is not None:
        parts.append(f"Change: `{change}/`")
    body = "\n\n".join(parts)
    trailer = "\n\n".join(line.strip() for line in attribution if line.strip())
    full = f"{body}\n\n{trailer}" if trailer else body
    if (closing := len(_CLOSING_REFERENCE.findall(full))) > 1:
        _refuse([MESSAGES.pr.form_closes_many.format(count=closing)], "body")
    return full


def build_plan_body(*, why: str, issue: int, change: str) -> str:
    """The body of the pull request that plans `issue`: `why`, the line `Plans #<issue>`, and the
    line `Change:` with the folder `change` (a path under `openspec/changes/`, with no slash at its
    end). A plan closes no issue and has no attribution lines.

    Nothing is cut. A body that breaks a rule of `plan_body_problems` raises `ValidationError` that
    names every problem, and the caller writes a better `why`."""
    body = f"{why.strip()}{_plan_lines(issue, change)}"
    _refuse(plan_body_problems(body, issue), "body")
    return body


def plan_body_room(issue: int, change: str) -> int:
    """The most characters of a one-line `why` that `build_plan_body` takes for `issue` and the
    folder `change` (#6319): the whole limit of `BODY_MAX_CHARS` characters, which measures the text
    above the line `Plans` and leaves the `Plans` and `Change:` lines out. A caller measures a text
    against it and asks for a shorter text, so nothing is cut."""
    return BODY_MAX_CHARS


def _plan_lines(issue: int, change: str) -> str:
    """The lines of a plan body after its text: `Plans #<issue>` and the `Change:` line."""
    return f"\n\nPlans #{issue}\n\nChange: `{change}/`"
