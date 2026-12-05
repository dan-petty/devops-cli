"""Shared rule helpers and result enum for the `retitle` sweep step (#3486, #4508, #5507).

Provides:
- `RetitleResult`: result enum (`fault`, `clear`, `skipped`) for `RoadmapJob.RETITLE`
- `skip_hash`: hash of title, body, and `stage.pr` mark for idempotent skip/check tracking
- `_is_skipped`, `_needs_retitle`, `retitle_items`: title rule selection helpers
- `person_changed_title`, `_is_job_comment`: person-edit preservation (#4620)
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import hash_text
from devops_cli.roadmap.commit_title import commit_summary, commit_type, unlisted_type
from devops_cli.roadmap.pull_form import SUMMARY_MAX_CHARS, summary_length
from devops_cli.roadmap.stores.comment_registry import is_registered_job_comment
from devops_cli.roadmap.stores.store import (
    IssueComment,
    Item,
    RetitleRecordKey,
    RoadmapStore,
    StageRecordKey,
)


class RetitleResult(StrEnum):
    """The result of an item attempt in the retitle sweep step (#5168, #5507)."""

    FAULT = "fault"
    CLEAR = "clear"
    SKIPPED = "skipped"


def skip_hash(item: Item) -> str:
    """The hash of what the decision for `item` reads: its title, its body and its `stage.pr`
    mark. The body of an Item holds no record block, so the write of the mark leaves it as it is."""
    recorded = str(item.job_record.get(StageRecordKey.PR) or "")
    return hash_text("\0".join((item.title, item.body, recorded)))


def _is_skipped(item: Item) -> bool:
    return item.job_record.get(RetitleRecordKey.SKIPPED) == skip_hash(item)


def _needs_retitle(title: str) -> bool:
    """Whether `title` has an unlisted type, or a Conventional Commit type and a summary over the
    limit."""
    if unlisted_type(title) is not None:
        return True
    return (
        commit_type(title) is not None and summary_length(commit_summary(title)) > SUMMARY_MAX_CHARS
    )


def retitle_items(store: RoadmapStore, item_number: int | None = None) -> list[Item]:
    """The open Items whose title has an unlisted type, or a Conventional Commit type and a
    summary over the limit, the lowest number first, without an item whose skip mark holds. With
    `item_number`, only that item, when it is one of them."""
    found = [
        item
        for item in store.open_items()
        if _needs_retitle(item.title)
        and item_number in (None, item.number)
        and not _is_skipped(item)
    ]
    return sorted(found, key=lambda item: item.number)


def _is_job_comment(comment: IssueComment) -> bool:
    return is_registered_job_comment(comment.body)


def person_changed_title(comments: list[IssueComment], renamed_at: datetime | None) -> bool:
    """Whether someone changed the title after the last comment of a job, or changed it when no
    job commented. The job's own change always comes before its comment.

    The skip comment for a person's unlisted title does not bound the rename (#4620).
    """
    if renamed_at is None:
        return False
    last = max(
        (
            c.created_at
            for c in comments
            if _is_job_comment(c) and MESSAGES.roadmap.retitle_reason_person_edit not in c.body
        ),
        default=None,
    )
    return last is None or renamed_at > last


__all__ = [
    "RetitleResult",
    "person_changed_title",
    "retitle_items",
    "skip_hash",
]
