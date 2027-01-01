"""Shared rule helpers and result enum for the `retitle` sweep step (#3486, #4508, #5507).

Provides:
- `RetitleResult`: result enum (`fault`, `clear`, `skipped`) for `RoadmapJob.RETITLE`
- `skip_hash`: hash of title, text of a person, and `stage.pr` mark for idempotent skip/check tracking
- `_is_skipped`, `_needs_retitle`, `retitle_items`: title rule selection helpers
"""

from __future__ import annotations

from enum import StrEnum

from devops_cli.roadmap.body_hash import hash_text, text_of_a_person
from devops_cli.roadmap.commit_title import commit_summary, commit_type, unlisted_type
from devops_cli.roadmap.pull_form import SUMMARY_MAX_CHARS, summary_length
from devops_cli.roadmap.stores.store import (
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
    """The hash of what the decision for `item` reads: its title, the text of a person in its body
    and its `stage.pr` mark. The text of a person leaves out the section of the refine job and the
    block of the alternatives job, so a round of those jobs does not change it (#9196). The body
    of an Item holds no record block, so the write of the mark leaves it as it is."""
    recorded = str(item.job_record.get(StageRecordKey.PR) or "")
    return hash_text("\0".join((item.title, text_of_a_person(item.body), recorded)))


def _is_skipped(item: Item) -> bool:
    return item.job_record.get(RetitleRecordKey.SKIPPED) == skip_hash(item)


def _needs_retitle(title: str) -> bool:
    """Whether `title` has an unlisted type, no type at all, or a Conventional Commit type and a
    summary over the limit."""
    if unlisted_type(title) is not None:
        return True
    if commit_type(title) is None:
        return True
    return summary_length(commit_summary(title)) > SUMMARY_MAX_CHARS


def retitle_items(store: RoadmapStore, item_number: int | None = None) -> list[Item]:
    """The open Items whose title has an unlisted type, no type at all, or a Conventional Commit
    type and a summary over the limit, the lowest number first, without an item whose skip mark
    holds. With `item_number`, only that item, when it is one of them."""
    found = [
        item
        for item in store.open_items()
        if _needs_retitle(item.title)
        and item_number in (None, item.number)
        and not _is_skipped(item)
    ]
    return sorted(found, key=lambda item: item.number)


__all__ = [
    "RetitleResult",
    "retitle_items",
    "skip_hash",
]
