"""What the record and the labels say about the two reviews of a pull request (#5521).

The step `review` writes the state: the key of the judged head, the verdict and the verdict label.
The watch row and the step `fix-checks` read it with these functions, so each one gives the same
answer to two questions: did this head pass its reviews, and do its reviews ask for a fix.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from devops_cli.config.settings import load_settings
from devops_cli.roadmap.pr_verdict import VERDICT_LABEL_NAMES, Verdict
from devops_cli.roadmap.stores.store import JobRecord, ReviewRecordKey

# The unit name of a fix of the findings of the reviews, where a fix unit names its failed check.
REVIEW_FIX_CHECK: Final[str] = "roadmap review"
MERGEABLE_LABEL: Final[str] = "verdict/mergeable"
NEEDS_FIX_LABEL: Final[str] = "verdict/fix-implementation"


def review_head(record: JobRecord, pull: int) -> str:
    """The head of `pull` that the last written verdict judged, or empty (#6011)."""
    parts = (record.get(ReviewRecordKey.KEY) or "").split(":")
    return parts[1] if len(parts) > 1 and parts[0] == str(pull) else ""


def review_rounds(record: JobRecord, pull: int) -> int:
    """The verdicts other than mergeable that the record counts for `pull`; 0 for another one."""
    if record.get(ReviewRecordKey.PULL) != str(pull):
        return 0
    value = record.get(ReviewRecordKey.ROUNDS) or "0"
    return int(value) if value.isdigit() else 0


def rounds_spent(record: JobRecord, pull: int) -> bool:
    """Whether `pull` has as many failed rounds as `roadmap.review.rounds` allows."""
    return review_rounds(record, pull) >= load_settings().roadmap.review.rounds


def review_passed(record: JobRecord, labels: Sequence[str], pull: int, head: str) -> bool:
    """Whether the reviews judged `head`, and `verdict/mergeable` is its only verdict label. An
    agent that overrules a finding changes the label."""
    held = {name for name in labels if name in VERDICT_LABEL_NAMES}
    return bool(head) and review_head(record, pull) == head and held == {MERGEABLE_LABEL}


def review_needs_fix(record: JobRecord, labels: Sequence[str], pull: int, head: str) -> bool:
    """Whether the reviews of `head` ask for a fix, and the label still says so."""
    return (
        bool(head)
        and review_head(record, pull) == head
        and record.get(ReviewRecordKey.VERDICT) == Verdict.NEEDS_FIX.value
        and NEEDS_FIX_LABEL in labels
    )


__all__ = [
    "MERGEABLE_LABEL",
    "NEEDS_FIX_LABEL",
    "REVIEW_FIX_CHECK",
    "review_head",
    "review_needs_fix",
    "review_passed",
    "review_rounds",
    "rounds_spent",
]
