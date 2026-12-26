"""The clear rules of a stop (#2912): how an item leaves Blocked.

A stop of the implement job sets the Status Blocked and records `implement.stopped`
(`implement_phases.py`, `implement_submit.py`), and so does a stop of the watch row at a pull request
(`watch_row.py`). Three rules take it out of Blocked, and the row `implement` runs them before it
plans:

- **`retry`**: the owner, a member or a collaborator commented `implement: retry` after the last
  comment of the job. It clears at once, whatever the runner image.
- **`continue`**: the stop is `job`, which the round records for a Job that ended without a result
  (a pod that the kernel killed or evicted, a Job that the Service ended by its stall, a Job that
  no longer exists), and the class of the stop has the action `retry` in `ACTION_BY_CLASS`
  (#3721). The new Job takes the branch from `origin`. Only `publish` pushes, at the end of a run
  (#3702), so a continuation runs the whole item again. The record `implement.continuations`
  counts the Jobs that the Service started this way, and the setting
  `roadmap.implement.continuations_per_item` bounds it. Only a sign in the log gives the class
  `oom`, because the Service reads no pod status (#3727). A stop of a step that the runner wrote
  has its own classes and rules, and is no continuation.
- **`merged`** (#11339): the watch row stopped the item at its plan pull request, and the plan is on
  the default branch now. The stop is `pull request`, `stage.pr` names the plan pull request, and
  `implement.pr` names no other one. A stop of a separate delivery pull request stays. A stop that
  the runner wrote also stays (`implement.stop_step`), because the merge of a plan does not show that
  the cause of that stop is gone.

A `retry` also gives the same head of a pull request a new fix round (`restart_marks`, #11284): the
end of the last round goes, each ended fix-checks unit starts its count of attempts again, and each
fix-conflict unit that did not resolve starts its count again too (#11584). A resolved fix-conflict
unit stays. The caps on the repair rounds and on the failed heads of the pull request stay. A
`continue` and a `merged` start no unit again, because the Service itself clears that stop.

A clear removes `implement.stopped`, sets the Status that `derive_status` gives (Ready, or Planned
when the plan is on the default branch) through the one Status writer (`write_status`), and
comments the rule that ran.

**What it clears.** Only a stop that the Service set: the item is open, holds Blocked with the
label that a job last recorded, and records a stop. A Blocked label that a person set stays. The
Service takes no item that an agent or a person claimed, or that a runner Job still holds. The
pass reads the issue again before it writes, and skips an item that changed since the cached read.

**Cost.** A Blocked stop that no rule clears costs one request in the first round of a process:
the listing of its comments. A later round lists them again only when the `updated_at` of the
issue moved, as a new comment moves it (`retry_asked_on`, #4854). The rules `continue` and `merged`
send no request: they read the record and the plans that the round holds. The issue is read again only
when a rule holds, right before the write.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import StrEnum
from functools import partial
from typing import Any, NamedTuple

from pydantic import NonNegativeInt, TypeAdapter, ValidationError

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
    CONST_ROADMAP_IMPLEMENT_JOB_STEP,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import GitHubRateLimitError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.claim import claimed_by
from devops_cli.roadmap.failure import ACTION_BY_CLASS, FailureAction, FailureClass
from devops_cli.roadmap.implement.implement import retry_asked_on
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.stage.stage import StageFailure, write_each
from devops_cli.roadmap.status_sync import StatusFacts, job_holds, plan_merged, write_status
from devops_cli.roadmap.steps.fix_checks import restart_marks
from devops_cli.roadmap.steps.review_facts import record_number
from devops_cli.roadmap.stores.store import (
    CommentJob,
    CommentKind,
    CommentTarget,
    GitHubState,
    ImplementRecordKey,
    ImplementStep,
    Item,
    JobComment,
    RoadmapStore,
    StageRecordKey,
)

logger = logging.getLogger(__name__)


class ClearRule(StrEnum):
    """The rule that cleared a stop. The comment of the Service names it."""

    RETRY = "retry"
    CONTINUE = "continue"
    MERGED = "merged"


@dataclass(frozen=True)
class StopsCleared:
    """What a pass did: the numbers of the items whose stop it cleared, and the items it could not
    write."""

    cleared: tuple[int, ...] = ()
    failed: tuple[StageFailure, ...] = ()


def is_service_stop(item: Item) -> bool:
    """Whether `item` holds a stop that the Service set and may clear: it is open and Blocked with
    the label that a job last recorded, a stop is on record, no runner Job holds it, and no agent
    or person claimed it."""
    return (
        item.state is GitHubState.OPEN
        and item.holds_service_stop()
        and not job_holds(item)
        and claimed_by(item) is None
    )


class ClearLimits(NamedTuple):
    """The most continuations of one item. 0 turns the rule off."""

    continuations: int

    @classmethod
    def from_settings(cls) -> ClearLimits:
        implement = load_settings().roadmap.implement
        return cls(implement.continuations_per_item)


@dataclass(frozen=True)
class _Decision:
    """The rule that clears a stop. For the rule `continue` it holds the class of the failure and
    the count of continuations after this one, and for the rule `merged` the number of the plan pull
    request."""

    rule: ClearRule
    failure_class: FailureClass | None = None
    continuations: int = 0
    plan_pull: int | None = None


def _retry_class(item: Item) -> FailureClass | None:
    """The class of the stop of `item` when its action in `ACTION_BY_CLASS` is `retry`, else None.
    A stop with no class on record, or with a class that the table does not hold, gives None."""
    try:
        klass = FailureClass(item.job_record.get(ImplementRecordKey.FAILURE) or "")
    except ValueError:
        return None
    return klass if ACTION_BY_CLASS.get(klass) is FailureAction.RETRY else None


_COUNT = TypeAdapter(NonNegativeInt)


def next_continuation(item: Item, limits: ClearLimits) -> int | None:
    """The count of continuations of `item` with one more, or None when the limit has no room for
    it. A record that is no count gives None, with a warning: a person clears the stop with
    `implement: retry`."""
    try:
        used = _COUNT.validate_python(item.job_record.get(ImplementRecordKey.CONTINUATIONS) or 0)
    except ValidationError as error:
        logger.warning("Item #%d: no continuation, a record is not valid: %s", item.number, error)
        return None
    return used + 1 if used < limits.continuations else None


def _continue_decision(item: Item, limits: ClearLimits) -> _Decision | None:
    """The rule `continue` for `item`, or None. It holds for the stop `job` of a class whose action
    is `retry`, while the Jobs that the Service started for the item are fewer than the limit."""
    if item.job_record.get(ImplementRecordKey.STOPPED) != CONST_ROADMAP_IMPLEMENT_JOB_STEP:
        return None
    klass = _retry_class(item)
    if klass is None or (count := next_continuation(item, limits)) is None:
        return None
    return _Decision(ClearRule.CONTINUE, failure_class=klass, continuations=count)


def _merged_decision(item: Item, planned: PlannedChanges) -> _Decision | None:
    """The rule `merged` for `item`, or None. It holds for a stop of the watch row at the plan pull
    request of the item, once the plan is on the default branch. The record tells the plan from a
    delivery: `implement.pr` names a pull request that is not the plan, and only the runner writes
    `implement.stop_step`."""
    record = item.job_record
    pull = record_number(item, StageRecordKey.PR)
    at_plan = (
        record.get(ImplementRecordKey.STOPPED)
        == MESSAGES.roadmap.implement_step_names[ImplementStep.PULL_REQUEST]
        and not record.get(ImplementRecordKey.STOP_STEP)
        and pull is not None
        and record.get(ImplementRecordKey.PR) in (None, str(pull))
    )
    if not at_plan or not plan_merged(item, planned):
        return None
    return _Decision(ClearRule.MERGED, plan_pull=pull)


def _rule(
    item: Item, retry: bool, limits: ClearLimits, planned: PlannedChanges
) -> _Decision | None:
    """The rule that clears the stop of `item`, or None, where `retry` says that a person asked
    for a retry. A retry wins and clears a stop of any class. No stop meets the rules `continue` and
    `merged` at once, because each names its own step."""
    if retry:
        return _Decision(ClearRule.RETRY)
    return _continue_decision(item, limits) or _merged_decision(item, planned)


def _comment(decision: _Decision, item: Item, status: str, limits: ClearLimits) -> str:
    texts = MESSAGES.roadmap
    stopped = item.job_record.get(ImplementRecordKey.STOPPED)
    if decision.rule is ClearRule.RETRY:
        return texts.stop_clear_retry.format(
            marker=CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
            rule=decision.rule.value,
            stopped=stopped,
            status=status,
        )
    if decision.rule is ClearRule.MERGED:
        return texts.stop_clear_merged.format(
            marker=CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
            rule=decision.rule.value,
            stopped=stopped,
            pull=decision.plan_pull,
            status=status,
        )
    return texts.stop_clear_continue.format(
        marker=CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
        rule=decision.rule.value,
        job=item.job_record.get(ImplementRecordKey.JOB),
        failure_class=decision.failure_class.value if decision.failure_class else "",
        used=decision.continuations,
        limit=limits.continuations,
        left=(
            texts.stop_clear_continue_last if decision.continuations >= limits.continuations else ""
        ),
        status=status,
    )


def _marks(decision: _Decision, item: Item) -> dict[Any, str | None]:
    """What a clear writes in the record of `item` with the Status: it removes the stop, its step
    key, its error, its class, the action left and the failed check. It keeps the log of the check
    and the conflicted files: the next Job hands them to its first step and clears them (#4071). A
    retry, and no other rule, also starts the ended fix units again (#11284) and clears the one new
    try, so a cancelled check or a failed check of class `ci_infra` gets its one new try again
    (#11599, #11652)."""
    marks: dict[Any, str | None] = {
        ImplementRecordKey.STOPPED: None,
        ImplementRecordKey.STOP_STEP: None,
        ImplementRecordKey.STOP_ERROR: None,
        ImplementRecordKey.FAILURE: None,
        ImplementRecordKey.LEFT_ACTION: None,
        ImplementRecordKey.CHECK: None,
    }
    if decision.rule is ClearRule.CONTINUE:
        marks[ImplementRecordKey.CONTINUATIONS] = str(decision.continuations)
    elif decision.rule is ClearRule.RETRY:
        marks |= restart_marks(item.job_record)
        marks[ImplementRecordKey.CANCEL_TRY] = None
    return marks


def _clear_one(
    store: RoadmapStore,
    item: Item,
    planned: PlannedChanges,
    cleared: list[int],
    limits: ClearLimits,
) -> None:
    """Clear the stop of `item` by the first rule that holds. The rule comes from the cached item,
    the plans on the default branch (`planned`) and the comments, which are listed only when the issue
    changed (`retry_asked_on`). Only when a
    rule holds, the issue is read again: an item that a person, another lane or an earlier write
    changed since `item` was read is left for the next round. The write comes before the comment,
    because the comment starts with the marker of the job and so ends a retry that the stop waited
    for."""
    retry = retry_asked_on(store, item)
    if _rule(item, retry, limits, planned) is None:
        return
    # Fresh read: clear the stop of the item as another lane holds it now.
    current = store.item(item.number, fresh=True)
    if current is None or not is_service_stop(current):
        return
    if (decided := _rule(current, retry, limits, planned)) is None:
        return
    facts = StatusFacts(plan_merged=plan_merged(current, planned))
    status = write_status(store, current, facts, marks=_marks(decided, current)).status
    job_key = current.job_record.get(ImplementRecordKey.JOB) or str(current.number)
    store.job_comment(
        CommentTarget.issue(current.number),
        JobComment(
            job=CommentJob.IMPLEMENT,
            key=job_key,
            kind=CommentKind.EVENT,
            body=_comment(decided, current, status, limits),
        ),
    )
    cleared.append(current.number)


def clear_stops(
    store: RoadmapStore,
    *,
    planned: PlannedChanges,
    limits: ClearLimits | None = None,
) -> StopsCleared:
    """Clear each stop of the Service that a rule clears. `limits` defaults to the setting
    `roadmap.implement.continuations_per_item`. An item that fails does not stop the others; a rate
    limit and each error of `STOP_THE_RUN` stop the pass."""
    held = limits or ClearLimits.from_settings()
    cleared: list[int] = []
    failed: list[StageFailure] = []
    writes = [
        (
            item,
            partial(_clear_one, store, item, planned, cleared, held),
        )
        for item in store.items()
        if is_service_stop(item)
    ]
    write_each(writes, [], failed, also_stop=(GitHubRateLimitError,))
    logger.info("The stop pass cleared %d item(s) and failed for %d", len(cleared), len(failed))
    return StopsCleared(tuple(cleared), tuple(failed))


__all__ = [
    "ClearLimits",
    "ClearRule",
    "StopsCleared",
    "clear_stops",
    "is_service_stop",
    "next_continuation",
]
