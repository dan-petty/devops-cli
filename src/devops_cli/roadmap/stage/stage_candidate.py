"""The title and the body of a plan pull request from the issue title (#6705).

The stage agent writes the change folder only, so `publish` builds the plan title and body from
the issue title:

- The title is `staging_title` of the summary of the issue title. The round leaves out an item
  whose title summary does not fit (`long_title_reason`), so that summary fits.
- The body is `pull_request_body` of the summary of the issue title, when it fits the plan form
  and the room of the body, so no size refusal fails a Job. `pull_request_body` and
  `staging_title` call `safe_text` and `safe_title` once, and this module only masks a text
  before it.
"""

from __future__ import annotations

from dataclasses import dataclass

from devops_cli.exceptions import RoadmapStageError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stage.stage_change import (
    body_room,
    pull_request_body,
    safe_text,
    staging_title,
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


def plan_texts(number: int, change: str, issue_title: str) -> PlanTexts:
    """The title and the body of the plan pull request of item `number`, whose change folder is
    `change`, from the summary of `issue_title`."""
    summary = issue_summary(issue_title)
    return PlanTexts(staging_title(number, summary), _body(number, change, summary))


__all__ = ["PlanTexts", "issue_summary", "plan_texts"]
