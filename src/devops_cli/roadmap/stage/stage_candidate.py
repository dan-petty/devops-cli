"""The title and the body of a plan pull request from the issue title (#6705).

The stage agent writes the change folder only, so `publish` builds the plan title and body from
the issue title:

- The title is `plan_title` of the summary of the issue title, cut by `fit_summary` to the room
  of `title_room(number)` at a word boundary (#8489). The round leaves out an item whose summary
  is over `SUMMARY_MAX_CHARS` characters (`long_title_reason`), and the lead `plan #<issue> `
  leaves less room than that, so the cut keeps the title inside the limit.
- The body is `pull_request_body` of the whole summary of the issue title, when it fits the plan
  form and the room of the body, so no size refusal fails a Job. `pull_request_body` and
  `plan_title` call `safe_text` and `safe_title` once, and this module only masks a text
  before it.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass

from devops_cli.exceptions import RoadmapStageError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.pull_form import summary_length
from devops_cli.roadmap.stage.stage_change import (
    body_room,
    plan_title,
    pull_request_body,
    safe_text,
    safe_title,
    title_room,
)
from devops_cli.security.sanitizer import mask_secrets


@dataclass(frozen=True)
class PlanTexts:
    """The title and the body of the plan pull request."""

    title: str
    body: str


def issue_summary(title: str) -> str:
    """The summary of the issue title `title`: the text after the first colon, or the whole title
    when it has no colon."""
    head, colon, summary = title.partition(":")
    return (summary if colon else head).strip()


def _characters_that_fit(summary: str, room: int) -> int:
    """The most characters at the start of `summary` whose UTF-16 code units fit `room`."""
    units = 0
    for count, char in enumerate(summary, start=1):
        units += 2 if ord(char) > 0xFFFF else 1
        if units > room:
            return count - 1
    return len(summary)


def fit_summary(summary: str, room: int) -> str:
    """`summary` cut at a word boundary to at most `room` UTF-16 code units, with no mark of a cut
    (#8489). A summary that fits comes back unchanged, and a word longer than the room is cut to
    the room, so the title keeps a summary."""
    if summary_length(summary) <= room:
        return summary
    width = _characters_that_fit(summary, room)
    return textwrap.shorten(summary, width=width, placeholder="")


def _body(number: int, change: str, text: str) -> str:
    """`pull_request_body` of `text` when it fits the plan form, masked."""
    room = body_room(number, change)
    masked = mask_secrets(text)
    error: ValidationError | None = None
    if masked.strip() and len(safe_text(masked)) <= room:
        try:
            return pull_request_body(number, change, masked)
        except ValidationError as exc:
            error = exc
    raise RoadmapStageError(
        MESSAGES.roadmap.stage_candidate_no_body.format(number=number, error=error or ""),
        failed_items=[number],
    )


def plan_texts(
    number: int, change: str, issue_title: str, *, has_spec_scope: bool = True
) -> PlanTexts:
    """The title and the body of the plan pull request of item `number`, whose change folder is
    `change`, from the summary of `issue_title`. The title holds the first words of the summary
    that fit `title_room(number)`, and the body holds the whole summary (#8489)."""
    summary = issue_summary(issue_title)
    title = plan_title(
        number,
        fit_summary(safe_title(summary), title_room(number)),
        has_spec_scope=has_spec_scope,
    )
    return PlanTexts(title, _body(number, change, summary))


__all__ = ["PlanTexts", "fit_summary", "issue_summary", "plan_texts"]
