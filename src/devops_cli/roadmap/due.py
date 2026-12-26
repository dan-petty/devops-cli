"""Pure single-source due-job predicates for roadmap items (ADR 0049, #5504).

Derives `due_jobs(subject) -> frozenset[Job]` strictly from:
- Issue labels (`owner/*`, `status/*`, `needs-split`, priority/type labels)
- Structured body hashes outside the refine and alternatives marker blocks (`body_hash.py`)
- Job record keys (`stores/store.py`), the hash of the resolver answers, pipeline phase (`phase.py`), and person causes
- Pull request facts and watch states (`watch.due_steps`)
- Running cluster units (`running_units`)

Makes no network, git, or model call, and leaves no due stamp behind.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Final

from devops_cli.config.constants import (
    CONST_ROADMAP_OWNER_SERVICE,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_ALTERNATIVES_RECHECK_DAYS,
    DEFAULT_ROADMAP_ALTERNATIVES_RETRY_DAYS,
)
from devops_cli.github.client import PullStatus
from devops_cli.roadmap.alternatives_due import check_is_due
from devops_cli.roadmap.alternatives_retry import retry_at
from devops_cli.roadmap.body_hash import hash_text, text_of_a_person
from devops_cli.roadmap.claim import claim_labels
from devops_cli.roadmap.phase import Phase, date_wait_end, has_person_cause, phase
from devops_cli.roadmap.refine.refine_resolve import resolve_answers_changed
from devops_cli.roadmap.retitle import _is_skipped as _retitle_skipped
from devops_cli.roadmap.retitle import _needs_retitle
from devops_cli.roadmap.steps.premise import is_premise_due
from devops_cli.roadmap.steps.watch import DueStep, WatchState, due_steps
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    GitHubState,
    Item,
    RefineRecordKey,
    StageRecordKey,
)

_NEEDS_SPLIT_LABEL: Final[str] = "needs-split"
# The phases and the statuses in which the selection of refine takes an item again on a changed
# resolve answer (#8528). The selection holds each other status (`refine_held_status`).
_REFINE_PHASES: Final[frozenset[Phase]] = frozenset(
    {Phase.NEW, Phase.JUDGED, Phase.RESEARCHED, Phase.READY}
)
_REFINE_STATUSES: Final[frozenset[str]] = frozenset(
    {CONST_ROADMAP_STATUS_NEW, CONST_ROADMAP_STATUS_READY}
)


class Job(StrEnum):
    """Runnable roadmap jobs or pull-request steps evaluated by `due_jobs` (#5504)."""

    INTAKE = "intake"
    PREMISE = "premise"
    RETITLE = "retitle"
    ALTERNATIVES = "alternatives"
    REFINE = "refine"
    STAGE = "stage"
    IMPLEMENT = "implement"
    FIX_CHECKS = "fix-checks"
    FIX_CONFLICT = "fix-conflict"
    READY = "ready"
    STATUS_SYNC = "status-sync"
    CLEANUP = "cleanup"
    STOP = "stop"


_DUE_STEP_TO_JOB: Final[dict[DueStep, Job]] = {
    DueStep.READY: Job.READY,
    DueStep.STOP: Job.STOP,
    DueStep.FIX_CHECKS: Job.FIX_CHECKS,
    DueStep.FIX_CONFLICT: Job.FIX_CONFLICT,
    DueStep.STATUS_SYNC: Job.STATUS_SYNC,
    DueStep.CLEANUP: Job.CLEANUP,
}


@dataclass(frozen=True)
class DueSubject:
    """Pure input bundle for `due_jobs`: item, PR facts, running units, watch states, and check time.
    `plan_names_workflow` says that the plan of the item names a workflow file, which implement
    writes only after a person merges the plan (#9265). `alternatives_retry_days` is the setting
    `roadmap.alternatives.retry_days` (#11686), and `alternatives_recheck_days` is
    `roadmap.alternatives.recheck_days`. `alternatives_adr_hash` is the hash of the ADRs now, or
    None when the caller read none (#11798)."""

    item: Item
    pulls: Mapping[int, PullStatus] = field(default_factory=dict)
    running_units: Collection[int] = ()
    watch_states: Sequence[WatchState] = ()
    effort_passes: bool = True
    plan_names_workflow: bool = False
    outside_hash: str | None = None
    now: datetime | None = None
    alternatives_retry_days: int = DEFAULT_ROADMAP_ALTERNATIVES_RETRY_DAYS
    alternatives_recheck_days: int = DEFAULT_ROADMAP_ALTERNATIVES_RECHECK_DAYS
    alternatives_adr_hash: str | None = None


def _is_skipped(subject: DueSubject) -> bool:
    """True when an item is claimed, split-marked, stopped on a person cause, or running."""
    item = subject.item
    if claim_labels(item.labels) or (
        item.owner is not None and item.owner.casefold() != CONST_ROADMAP_OWNER_SERVICE.casefold()
    ):
        return True
    if _NEEDS_SPLIT_LABEL in item.labels:
        return True
    if has_person_cause(item):
        return True
    return item.number in subject.running_units


def _outside_hash(subject: DueSubject) -> str:
    """SHA-256 hash of `item.body` outside both refine and alternatives marker blocks."""
    if subject.outside_hash is not None:
        return subject.outside_hash
    return hash_text(text_of_a_person(subject.item.body))


def _watch_jobs(watch_states: Sequence[WatchState]) -> set[Job]:
    """Translate active `watch.due_steps` verdicts on associated PRs into `Job` entries."""
    found: set[Job] = set()
    for state in watch_states:
        for step in due_steps(state):
            mapped = _DUE_STEP_TO_JOB.get(step)
            if mapped is not None:
                found.add(mapped)
    return found


def _needs_intake(item: Item, current_phase: Phase) -> bool:
    if current_phase is not Phase.NEW or item.status is not None:
        return False
    return not any(lbl.startswith(("status/", "priority/", "type/")) for lbl in item.labels)


def _date_wait_active(item: Item, outside: str, at: datetime) -> bool:
    """Whether `item` holds an active `date` wait whose `refine.wait_until` has not passed (#8936).
    A verdict of the alternatives check does not end the wait, as in the round of refine (#11710)."""
    until = date_wait_end(item, outside_hash=outside)
    return until is not None and at < until


def _alternatives_due(subject: DueSubject, at: datetime) -> bool:
    """Whether the check of the item is due (`check_is_due`), and no delay after a failed check
    holds the item (#11686)."""
    item = subject.item
    if not check_is_due(
        item,
        recheck_days=subject.alternatives_recheck_days,
        now=at,
        adr_hash=subject.alternatives_adr_hash,
    ):
        return False
    until = retry_at(item, subject.alternatives_retry_days)
    return until is None or at >= until


def _new_or_judged_jobs(
    subject: DueSubject, current_phase: Phase, outside: str, at: datetime
) -> set[Job]:
    """Jobs due in `NEW`, `JUDGED`, or `RESEARCHED` phases."""
    item = subject.item
    record = item.job_record
    due: set[Job] = set()
    if _needs_intake(item, current_phase):
        due.add(Job.INTAKE)
    if is_premise_due(item, outside_hash=outside):
        due.add(Job.PREMISE)
    if _needs_retitle(item.title) and not _retitle_skipped(item):
        due.add(Job.RETITLE)
    if _alternatives_due(subject, at):
        due.add(Job.ALTERNATIVES)
    if (
        record.get(RefineRecordKey.NEXT_STEP) != "ready"
        and not _date_wait_active(item, outside, at)
        and (
            current_phase is Phase.NEW
            or record.get(RefineRecordKey.NEXT_STEP) == "date"
            or record.get(RefineRecordKey.BODY_HASH) != outside
            or record.get(AlternativesRecordKey.VERDICT) is not None
        )
    ):
        due.add(Job.REFINE)
    return due


def _staged_jobs(subject: DueSubject, watch: set[Job]) -> set[Job]:
    """Single-path rule for `Phase.STAGED`: effort continuation OR G1 watch/wait, never both. A plan
    that names a workflow file waits for G1 whatever its effort (#9265)."""
    if subject.effort_passes and not subject.plan_names_workflow:
        # Effort passes: repair failing plan PR if watch demands it, else proceed directly once.
        repairs = watch & {Job.FIX_CHECKS, Job.FIX_CONFLICT}
        if repairs:
            return repairs
        return {Job.IMPLEMENT}
    # Effort does not pass: wait for gate G1 (ready/fix watch steps only; no implement or re-stage).
    return watch - {Job.IMPLEMENT, Job.STAGE}


def _ready_jobs(subject: DueSubject, outside: str, at: datetime) -> set[Job]:
    """Jobs due in `Phase.READY`."""
    item = subject.item
    due: set[Job] = set()
    if _needs_retitle(item.title) and not _retitle_skipped(item):
        due.add(Job.RETITLE)
    if _alternatives_due(subject, at):
        due.add(Job.ALTERNATIVES)
    if not item.job_record.get(StageRecordKey.READY):
        due.add(Job.STAGE)
    return due


def due_jobs(subject: DueSubject | Item) -> frozenset[Job]:
    """Return the set of due jobs for `subject` as one pure deterministic function (#5504)."""
    normalized = subject if isinstance(subject, DueSubject) else DueSubject(item=subject)
    if _is_skipped(normalized):
        return frozenset()

    item = normalized.item
    watch = _watch_jobs(normalized.watch_states)
    if item.state is GitHubState.CLOSED or item.is_tracker or item.is_task:
        return frozenset(watch)

    current_phase = phase(item, pulls=normalized.pulls)
    if current_phase is Phase.STAGED:
        return frozenset(_staged_jobs(normalized, watch))

    outside = _outside_hash(normalized)
    at = (normalized.now or datetime.now(UTC)).astimezone(UTC)
    due = set(watch)
    if current_phase in (Phase.NEW, Phase.JUDGED, Phase.RESEARCHED):
        due.update(_new_or_judged_jobs(normalized, current_phase, outside, at))
    elif current_phase is Phase.READY:
        due.update(_ready_jobs(normalized, outside, at))
    elif current_phase is Phase.PLANNED and not watch:
        due.add(Job.IMPLEMENT)
    if (
        current_phase in _REFINE_PHASES
        and item.status in _REFINE_STATUSES
        and resolve_answers_changed(item)
    ):
        due.add(Job.REFINE)

    return frozenset(due)


__all__ = [
    "DueSubject",
    "Job",
    "due_jobs",
]
