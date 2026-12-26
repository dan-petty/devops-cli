"""What the record and the labels say about the two reviews of a pull request (#5521).

The step `review` writes the state: the key of the judged head, the verdict and the verdict label.
The watch row and the step `fix-checks` read it with these functions, so each one gives the same
answer. `review_next` is the one place that says what a green head needs next: its reviews, a fix,
the ready mark, a stop, or nothing.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from enum import StrEnum
from typing import Final, NamedTuple, Self

from devops_cli.config.settings import load_settings
from devops_cli.roadmap.pr_verdict import VERDICT_LABEL_NAMES, VERDICT_LABELS, Verdict
from devops_cli.roadmap.stores.store import (
    ImplementRecordKey,
    ImplementResult,
    JobRecord,
    ReviewRecordKey,
    StageRecordKey,
)

# The unit name of a fix of the findings of the reviews, where a fix unit names its failed check.
REVIEW_FIX_CHECK: Final[str] = "roadmap review"
MERGEABLE_LABEL: Final[str] = "verdict/mergeable"
NEEDS_FIX_LABEL: Final[str] = "verdict/fix-implementation"
# The label of each recorded verdict. A verdict has the same label for both kinds of pull request.
_LABEL_OF_VERDICT: Final[Mapping[str, str]] = {
    verdict.value: name for labels in VERDICT_LABELS.values() for name, verdict in labels.items()
}
# The review Jobs of one head that may end with no verdict before the item stops.
MAX_REVIEW_TRIES: Final[int] = 3
# The time after which a review Job with no verdict has ended: its `activeDeadlineSeconds`.
# Stays below the 3600-second `KubeContainerWaiting` window (#10935).
REVIEW_JOB_DEADLINE_SECONDS: Final[int] = 3300


class ReviewNext(StrEnum):
    """What a green head needs next, where the reviews gate the ready mark."""

    READY = "ready"
    REVIEW = "review"
    FIX = "fix"
    # The reviews held the head and no unit repairs it.
    STOP = "stop"
    # No review Job of the head gave a verdict.
    GIVE_UP = "give_up"
    WAIT = "wait"


class ReviewTries(NamedTuple):
    """The review Jobs of one head, as `review.tries` holds them:
    `<pull>:<head> <last> <answered> <time>`. `last` is the number of the last Job, and it never
    goes down, because it names the Job.
    `answered` is that number at the last verdict or stop, and `started` is the start of a Job (epoch
    seconds) that has no verdict yet, or 0."""

    last: int = 0
    answered: int = 0
    started: int = 0

    @classmethod
    def read(cls, record: JobRecord, pull: int, head: str) -> Self:
        """The tries of `head`; none for a record of another head or an unreadable one."""
        mark, *counts = (record.get(ReviewRecordKey.TRIES) or "").split(" ")
        if mark != f"{pull}:{head}" or len(counts) != 3 or not all(c.isdigit() for c in counts):
            return cls()
        return cls(*(int(count) for count in counts))

    def text(self, pull: int, head: str) -> str:
        """The value of `review.tries`."""
        return f"{pull}:{head} {self.last} {self.answered} {self.started}"

    def start(self, now: datetime) -> Self:
        """The tries with one more Job, which starts at `now`."""
        return self._replace(last=self.last + 1, started=int(now.timestamp()))

    def answer(self) -> Self:
        """The tries after a verdict or a stop: the next Job of the head starts a new count."""
        return self._replace(answered=self.last, started=0)

    @property
    def spent(self) -> bool:
        """Whether the head had all its Jobs since the last verdict or stop."""
        return self.last - self.answered >= MAX_REVIEW_TRIES

    def runs(self, now: datetime) -> bool:
        """Whether the last Job can still give its verdict."""
        return self.started > 0 and now.timestamp() < self.started + REVIEW_JOB_DEADLINE_SECONDS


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


class LabelMismatch(NamedTuple):
    """The verdict labels `held` by a pull request, the recorded `verdict` of the reviews of its
    head, and the `label` of that verdict."""

    held: tuple[str, ...]
    verdict: str
    label: str


def label_mismatch(
    record: JobRecord, labels: Sequence[str], pull: int, head: str
) -> LabelMismatch | None:
    """The verdict labels of `pull` and the recorded verdict of `head`, when they do not agree: a
    person or an agent set another label (#11646). None for a head with no recorded verdict. None
    also for a head whose reviews ask for a fix and whose label still says so (`review_needs_fix`),
    with or without a second verdict label: the fix units take that draft, so the labels stop
    nothing."""
    verdict = record.get(ReviewRecordKey.VERDICT) or ""
    label = _LABEL_OF_VERDICT.get(verdict)
    held = tuple(sorted(name for name in set(labels) if name in VERDICT_LABEL_NAMES))
    if not head or label is None or review_head(record, pull) != head or held in ((), (label,)):
        return None
    if review_needs_fix(record, labels, pull, head):
        return None
    return LabelMismatch(held, verdict, label)


def stopped_head(record: JobRecord, pull: int, head: str) -> bool:
    """Whether the watch row stopped the item for the reviews of this head."""
    return bool(head) and record.get(ReviewRecordKey.STOPPED) == f"{pull}:{head}"


def _resumed(record: JobRecord, pull: int) -> bool:
    """Whether the work on `pull` goes on after the stop of a head was cleared. For a delivery, the
    implement Job ran again and ended at the draft. For a plan, the clear is enough, because no Job
    works on it."""
    if record.get(ImplementRecordKey.STOPPED):
        return False
    if record.get(ImplementRecordKey.PR) == str(pull):
        return record.get(ImplementRecordKey.RESULT) == ImplementResult.DRAFTED.value
    return record.get(StageRecordKey.PR) == str(pull)


def _owned(record: JobRecord, pull: int) -> bool:
    """Whether the item still has `pull` as its plan or its delivery. A return clears the delivery
    and keeps the plan."""
    return str(pull) in (record.get(ImplementRecordKey.PR), record.get(StageRecordKey.PR))


def review_next(
    record: JobRecord,
    labels: Sequence[str],
    pull: int,
    head: str,
    *,
    draft: bool,
    repairs: bool,
    now: datetime,
) -> ReviewNext:
    """What the green head `head` of `pull` needs next. `repairs` says whether a fix unit can still
    work on the findings of this head.

    - A judged head has a verdict in the record and a verdict label. A head with one of the two is
      judged again: a write failed between them, or a person took the label off.
    - The cap `roadmap.review.rounds` ends the fixes and not the reviews: a new head always gets
      its reviews, and a failed one with no round left stops.
    - A head stops once. After the stop is cleared, it waits for the implement Job, or gets new
      reviews when no Job works on it.
    - Only a draft that the item still owns stops the item."""
    if review_passed(record, labels, pull, head):
        return ReviewNext.READY
    stops = draft and _owned(record, pull)
    resumed = False
    if stopped_head(record, pull, head):
        resumed = _resumed(record, pull)
        if not resumed:
            return ReviewNext.WAIT
    labelled = any(name in VERDICT_LABEL_NAMES for name in labels)
    if labelled and not resumed and review_head(record, pull) == head:
        fix = review_needs_fix(record, labels, pull, head)
        if fix and repairs and not rounds_spent(record, pull):
            return ReviewNext.FIX
        return ReviewNext.STOP if stops else ReviewNext.WAIT
    tries = ReviewTries.read(record, pull, head)
    if tries.runs(now):
        return ReviewNext.WAIT
    if tries.spent:
        return ReviewNext.GIVE_UP if stops else ReviewNext.WAIT
    return ReviewNext.REVIEW


__all__ = [
    "MAX_REVIEW_TRIES",
    "MERGEABLE_LABEL",
    "NEEDS_FIX_LABEL",
    "REVIEW_FIX_CHECK",
    "REVIEW_JOB_DEADLINE_SECONDS",
    "LabelMismatch",
    "ReviewNext",
    "ReviewTries",
    "label_mismatch",
    "review_head",
    "review_needs_fix",
    "review_next",
    "review_passed",
    "review_rounds",
    "rounds_spent",
    "stopped_head",
]
