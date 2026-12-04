"""The text and the title helpers of a plan that the jobs share (#2654).

`write_change_files` writes the files of a change folder, and `spec_file_path` and `staging_title`
build the path of a spec delta and the title of a plan pull request. `delivery_title`,
`plan_summary` and `closing_keyword_in` read the titles and the texts of a plan and a delivery.
`issue_dependencies` reads the issues that the proposal of a plan names as a dependency.
`requirement_length_problem` gives the length error of a requirement text (#4524). The shape of a
plan is judged by `openspec validate --strict` (`stage_validate`) and by the security controls of
the publish phase, and by no other rule here.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Final

from devops_cli.config.constants import (
    CONST_COMMIT_SUBJECT_MAX_CHARS,
)
from devops_cli.core.paths import safe_resolve_subpath
from devops_cli.exceptions.roadmap import RoadmapStageError
from devops_cli.git.branch_form import is_valid_slug
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.commit_title import commit_scope, fitted_title
from devops_cli.roadmap.pr_verdict import plan_title_prefix
from devops_cli.roadmap.pull_form import (
    SUMMARY_MAX_CHARS as SUMMARY_MAX_CHARS,
)
from devops_cli.roadmap.pull_form import (
    build_plan_body,
    plan_body_room,
    summary_length,
)
from devops_cli.roadmap.refine.refine import sanitize_text

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# A plan is documentation, not a fix or a feature: only the types feat, fix, perf, refactor and
# revert add a line to the changelog, so a pull request that only plans an item has this type.
STAGING_TYPE: Final[str] = "docs(spec)"
LEGACY_STAGING_TYPE: Final[str] = "docs(openspec)"
_STAGING_TYPES: Final[tuple[str, ...]] = (STAGING_TYPE, LEGACY_STAGING_TYPE, "docs")
# The end that GitHub adds to the subject of a squash commit: ` (#<pull>)` (CONTRIBUTING.md).
_SQUASH_SUFFIX: Final[re.Pattern[str]] = re.compile(r" \(#[0-9]+\)$")
# The most characters of the text of a requirement: `MAX_REQUIREMENT_TEXT_LENGTH` of OpenSpec
# (`core/validation/constants.js`). `openspec validate --strict` refuses a longer text in a spec,
# and `openspec archive` merges each ADDED and MODIFIED requirement into the spec (#4524).
REQUIREMENT_MAX_CHARS: Final[int] = 500
_WORD_PUNCTUATION: Final[str] = ".,;:()"
# An issue reference that GitHub links: `#12`, `owner/repo#12`, or the URL of the issue.
_ISSUE_REFERENCE: Final[re.Pattern[str]] = re.compile(
    r"^\(?(?:[\w.-]+/[\w.-]+)?#\d+\b|/issues/\d+\b"
)
# GitHub closes the issue that follows one of these words in the body of a pull request.
_CLOSING_KEYWORDS: Final[frozenset[str]] = frozenset(
    {
        "close",
        "closes",
        "closed",
        "fix",
        "fixes",
        "fixed",
        "resolve",
        "resolves",
        "resolved",
    }
)
# An entry of `dependencies` that names an issue which must be delivered first: `#<number>: <reason>`
# (#3224). An overlap or a metric sender keeps its own form, so the reader skips it.
_ISSUE_DEPENDENCY: Final[re.Pattern[str]] = re.compile(r"^#(?P<number>[0-9]+):")
# ── The reply ─────────────────────────────────────────────────────────────────


def capability_name(name: str) -> str:
    """`name` when it names a capability: a slug, or slugs that a slash joins for a nested
    capability `<area>/<name>` (#4622)."""
    if not all(is_valid_slug(part) for part in name.split("/")):
        raise ValueError(MESSAGES.roadmap.stage_bad_capability.format(capability=name))
    return name


def _js_length(text: str) -> int:
    """The length of `text` as OpenSpec measures it: a JavaScript string counts UTF-16 code units,
    so a character outside the Basic Multilingual Plane counts two."""
    return len(text.encode("utf-16-le")) // 2


def requirement_length_problem(name: str, text: str) -> str | None:
    """Return the length error when `text` exceeds `REQUIREMENT_MAX_CHARS` UTF-16 code units, else
    None. Both stage proposal checks and `devops openspec check` use this (#4524, #5378)."""
    length = _js_length(text.strip())
    if length <= REQUIREMENT_MAX_CHARS:
        return None
    return MESSAGES.roadmap.stage_problem_requirement_long.format(
        requirement=name.strip(), length=length, limit=REQUIREMENT_MAX_CHARS
    )


def issue_dependencies(dependencies: Sequence[str]) -> list[int]:
    """The number of each `dependencies` entry that names an issue, in the order of the entries
    (#3224). An entry of another form, such as an overlap or a metric sender, gives no number."""
    return [
        int(found.group("number"))
        for entry in dependencies
        if (found := _ISSUE_DEPENDENCY.match(entry.strip())) is not None
    ]


def closing_keyword_in(text: str) -> str | None:
    """The closing keyword that `text` puts before an issue reference, or None.

    GitHub closes the issue when the body of a pull request holds one of its closing keywords,
    with an optional colon, and then a reference to an issue (`#12`, `owner/repo#12` or the URL
    of the issue). A pull request that only plans an item closes none (#2654).
    """
    words = text.split()
    for word, following in pairwise(words):
        keyword = word.strip(_WORD_PUNCTUATION).lower()
        if keyword in _CLOSING_KEYWORDS and _ISSUE_REFERENCE.search(following):
            return keyword
    return None


def strip_closing_keyword(text: str, issue: int) -> str:
    """Drop closing-keyword clauses naming `issue` (`#<issue>`), keeping prose intact (#5398)."""
    keywords = "|".join(sorted(_CLOSING_KEYWORDS, key=len, reverse=True))
    ref = rf"(?:#{issue}\b|/issues/{issue}\b)"
    clause = re.compile(
        rf"(?:\(\s*(?:{keywords})\s*:?\s*{ref}\s*\)"
        rf"|\b(?:and\s+)?(?:{keywords})\s*:?\s*{ref})",
        re.IGNORECASE,
    )
    cleaned = clause.sub("", text)
    cleaned = re.sub(r"^\s*[.,;:]+\s*", "", cleaned)
    cleaned = re.sub(r"\s+([.,;:])", r"\1", cleaned)
    cleaned = re.sub(r"\.\s*\.+", ".", cleaned)
    return " ".join(cleaned.split()).strip()


# ── The files ─────────────────────────────────────────────────────────────────


def stage_plan_title(issue: int, summary: str, *, has_spec_scope: bool = True) -> str:
    """Build the plan PR title for `issue` and `summary` using `plan_title_prefix(has_spec_scope)`."""
    lead = MESSAGES.roadmap.stage_title_lead.format(number=issue)
    shown = safe_title(summary)
    length = summary_length(lead + shown)
    if length > SUMMARY_MAX_CHARS:
        raise RoadmapStageError(
            MESSAGES.roadmap.stage_title_long.format(
                number=issue, length=length, limit=SUMMARY_MAX_CHARS
            ),
            failed_items=[issue],
        )
    prefix = plan_title_prefix(has_spec_scope)
    return f"{prefix.split(':', 1)[0]}: {lead}{shown}"


def staging_title(number: int, summary: str, *, has_spec_scope: bool = True) -> str:
    """The title of the draft pull request of item `number`: `docs(spec): plan #<number>
    <summary>` (or `docs: plan` when `has_spec_scope` is False). It is on one line, with a handle or a link in a code span, so it pings no one. The
    part after the colon has at most `SUMMARY_MAX_CHARS` characters (#2714). A summary that the
    schema accepts (`STAGE_SUMMARY_MAX_CHARS`) always fits, for a number of `ISSUE_NUMBER_DIGITS`
    digits or fewer. The title is never cut, because a cut text ends with `...` and the form check
    refuses it (#3249): a summary that does not fit stops the item with `RoadmapStageError`."""
    return stage_plan_title(number, summary, has_spec_scope=has_spec_scope)


def plan_summary(subject: str, number: int) -> str | None:
    """The summary of the plan of item `number` in `subject`, the subject of the commit that adds
    its change folder (#5341). The stage job writes that subject as `staging_title` does, and the
    squash merge of the plan pull request writes its title and adds ` (#<pull>)`. None when
    `subject` is no plan title of the item, or holds no summary."""
    title = _SQUASH_SUFFIX.sub("", subject.strip())
    lead_text = MESSAGES.roadmap.stage_title_lead.format(number=number)
    for staging_type in _STAGING_TYPES:
        lead = f"{staging_type}: {lead_text}"
        if title.startswith(lead):
            return title.removeprefix(lead).strip() or None
    return None


def delivery_title(
    issue_title: str, summary: str | None = None, commit_type: str | None = None
) -> str:
    """The title of the pull request that delivers the code of an item (#2714): the type and the
    scope of the issue's title, and `summary`, the summary of the plan (#5341). With `commit_type`,
    the given Conventional Commit type replaces the type of the issue (#4127). The issue states a
    goal, and the plan states the change that the branch makes. With no `summary`, or with one that
    does not fit the title, the title keeps the whole summary of the issue's title. A title over
    `CONST_COMMIT_SUBJECT_MAX_CHARS` characters loses its scope (`fitted_title`). No summary is
    cut, because a cut text ends with `...` and hides the summary (#3200): commitizen refuses the
    title of an issue summary that is too long. The staging pull request has the type `docs(spec)`
    (or legacy `docs(openspec)`), which the delivery must not keep. A job writes no mark of a
    breaking change."""
    head, _, issue_summary = issue_title.partition(":")
    head = head.strip().removesuffix("!")
    if commit_type is not None:
        scope = commit_scope(issue_title)
        head = f"{commit_type}({scope})" if scope else commit_type
    if summary is not None:
        title = f"{head}: {safe_title(summary)}"
        if len(title) <= CONST_COMMIT_SUBJECT_MAX_CHARS:
            return title
    return fitted_title(f"{head}: {safe_title(issue_summary)}")


def pull_request_body(number: int, change: str, text: str) -> str:
    """The body of the draft: `Plans #<issue>`, the what and why `text` of the model as `safe_text`
    writes it, and the change folder. It is built and checked by `build_plan_body`, which raises
    `ValidationError` for a body that breaks the plan form."""
    return build_plan_body(why=safe_text(text), issue=number, change=_change_path(change))


def body_room(number: int, change: str) -> int:
    """The most characters of the what and why of the draft body for item `number` and the change
    `change`, as `safe_text` writes the text (#6319)."""
    return plan_body_room(number, _change_path(change))


def _change_path(change: str) -> str:
    return f"openspec/changes/{change}"


def safe_text(text: str) -> str:
    """The model's `text` on one line, with a handle, a link or a reference to another repository
    in a code span, so it pings no one and links nothing in a pull request or a comment, and with
    the `<` of each tag outside code as an entity, so it shows as text and acts as no tag."""
    return sanitize_text(" ".join(text.split()), set())


def safe_title(text: str) -> str:
    """The model's `text` as `safe_text` writes it, but with each tag as it is. A title is plain
    text: GitHub shows `<section>` as text and counts its characters, and the squash commit takes
    the title as it is, so an entity would show as the text `&lt;` (#3504). The `<` of a comment
    opener is still an entity, since the job puts a title in a comment too."""
    return sanitize_text(" ".join(text.split()), set(), escape_tags=False)


# ── The change files ─────────────────────────────────────────────────────────


def write_change_files(root: Path, files: Mapping[str, str]) -> None:
    """Write `files`, by path from the repository root, under `root`. A path that leaves `root`
    raises `SecurityError`."""
    for path, text in files.items():
        target = safe_resolve_subpath(root, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
