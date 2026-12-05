"""Build the title and the body of the pull request that delivers an issue (#3198).

`devops pr describe` reads two things: the issue, for the type and the scope of the title; and the
change folder of the issue, for the "why" of the body and the `Change:` line. `build_body` of
`pull_form` builds the body. It cuts no text, so a summary that gives a title over the limit of
commitizen is refused and the caller writes a shorter one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

from devops_cli.config.constants import (
    CONST_COMMIT_SUBJECT_MAX_CHARS,
    CONST_OPENSPEC_ARCHIVE_DIR,
    CONST_OPENSPEC_CHANGES_DIR,
)
from devops_cli.exceptions import ValidationError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.commit_title import commit_scope, commit_type, fitted_title
from devops_cli.roadmap.pull_form import build_body
from devops_cli.roadmap.step_files import section_text
from devops_cli.roadmap.stores.store import RoadmapStore

_WHY_HEADINGS: Final[frozenset[str]] = frozenset({"why"})
_PROPOSAL: Final[str] = "proposal.md"


@dataclass(frozen=True)
class ChangeFolder:
    """The change folder of an issue: the path that the `Change:` line names (the archive folder,
    with the date of `today` when the change is not archived yet), the folder that holds the files
    now, and whether the change is archived."""

    path: str
    folder: Path
    archived: bool


@dataclass(frozen=True)
class Described:
    """The title and the body of a pull request, and whether the date of the archive in its
    `Change:` line is the date of today and not yet the date of an archive."""

    title: str
    body: str
    dated_today: bool = False


def find_change(root: Path, issue: int, *, today: date) -> ChangeFolder:
    """The change folder of `issue` under the checkout `root`: the archived one, else the active
    one. No folder, or more than one of the same kind, raises `ValidationError`."""
    texts = MESSAGES.pr
    archive = root / CONST_OPENSPEC_ARCHIVE_DIR
    pattern = f"[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]-{issue}-*"
    archived = sorted(p for p in archive.glob(pattern) if p.is_dir())
    active = sorted(p for p in (root / CONST_OPENSPEC_CHANGES_DIR).glob(f"{issue}-*") if p.is_dir())
    found = archived or active
    if not found:
        raise ValidationError(
            texts.describe_no_change.format(
                issue=issue, pattern=f"{CONST_OPENSPEC_CHANGES_DIR}/{issue}-*"
            ),
            field="issue",
        )
    if len(found) > 1:
        raise ValidationError(
            texts.describe_many_changes.format(issue=issue, names=", ".join(p.name for p in found)),
            field="issue",
        )
    folder = found[0]
    if archived:
        return ChangeFolder(f"{CONST_OPENSPEC_ARCHIVE_DIR}/{folder.name}", folder, True)
    return ChangeFolder(
        f"{CONST_OPENSPEC_ARCHIVE_DIR}/{today.isoformat()}-{folder.name}", folder, False
    )


def proposal_why(change: ChangeFolder, *, issue: int | None = None) -> str:
    """The "why" of the proposal of `change` on one line, with a handle or a link in a code span
    so it pings no one. A proposal with no section `Why` raises `ValidationError`."""
    from devops_cli.roadmap.stage.stage_change import (
        closing_keyword_in,
        safe_text,
        strip_closing_keyword,
    )

    proposal = change.folder / _PROPOSAL
    section = (
        section_text(proposal.read_text(encoding="utf-8"), _WHY_HEADINGS)
        if proposal.is_file()
        else ""
    )
    text = safe_text(section.partition("\n")[2])
    if issue is not None:
        text = strip_closing_keyword(text, issue)
    if not text:
        raise ValidationError(
            MESSAGES.pr.describe_no_why.format(path=f"{change.path}/{_PROPOSAL}"), field="why"
        )
    if closing_keyword_in(text) is not None:
        raise ValidationError(MESSAGES.pr.describe_why_closes, field="why")
    return text


def describe_title(issue_title: str, summary: str) -> str:
    """The title of the pull request that delivers the issue titled `issue_title`: its type and its
    scope, then `summary` (`fitted_title`). An issue title with no Conventional Commit type, and a
    summary that gives no title of one line of at most `CONST_COMMIT_SUBJECT_MAX_CHARS`
    characters, raise `ValidationError`. Nothing is cut."""
    kind = commit_type(issue_title)
    if kind is None:
        raise ValidationError(
            MESSAGES.pr.form_issue_title_type.format(title=issue_title.strip()), field="title"
        )
    scope = commit_scope(issue_title)
    head = f"{kind}({scope})" if scope else kind
    text = summary.strip()
    title = fitted_title(f"{head}: {text}")
    if len(text.splitlines()) != 1 or len(title) > CONST_COMMIT_SUBJECT_MAX_CHARS:
        raise ValidationError(
            MESSAGES.pr.describe_title_unfit.format(
                title=title, length=len(title), limit=CONST_COMMIT_SUBJECT_MAX_CHARS
            ),
            field="summary",
        )
    return title


def describe_pull(
    store: RoadmapStore,
    *,
    repo: str,
    root: Path,
    issue: int,
    summary: str,
    why: str | None = None,
    attribution: Sequence[str] = (),
    today: date,
) -> Described:
    """The title and the body of the pull request that delivers `issue` of `repo`, which `store`
    reads.

    The type and the scope of the title come from the title of the issue, and its summary is
    `summary` (`describe_title`). The body is `why` (the section `Why` of the proposal when None),
    `Closes #<issue>`, the `Change:` line of the checkout `root`, and the paragraphs
    `attribution`. Every refusal is a `ValidationError`."""
    item = store.item(issue)
    if item is None:
        if store.pull_title(issue) is not None:
            raise ValidationError(
                MESSAGES.pr.describe_is_pull_request.format(issue=issue), field="issue"
            )
        raise ValidationError(
            MESSAGES.pr.describe_no_item.format(issue=issue, repo=repo), field="issue"
        )
    change = find_change(root, issue, today=today)
    title = describe_title(item.title, summary)
    body = build_body(
        why=why if why is not None else proposal_why(change, issue=issue),
        issue=issue,
        change=change.path,
        attribution=attribution,
    )
    return Described(title, body, dated_today=not change.archived)
