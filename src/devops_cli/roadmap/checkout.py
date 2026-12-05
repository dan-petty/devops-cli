"""Shared item check-out, check-in, and poll recovery protocol (#5524)."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict

from devops_cli.config.constants import (
    CONST_K8S_REASON_EVICTED,
    CONST_K8S_REASON_OOM_KILLED,
)
from devops_cli.exceptions import GitHubNotAnIssueError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import ITEM_LABEL, REPO_LABEL
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobPodSnapshot, JobState
from devops_cli.roadmap.claim import claimed_by, service_release
from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    ImplementRecordKey,
    IntakeRecordKey,
    Item,
    RefineRecordKey,
    RoadmapStore,
    StageRecordKey,
    item_of,
)

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

_DEFAULT_DEADLINE: Final[timedelta] = timedelta(minutes=30)
_DEADLINE_MARGIN: Final[timedelta] = timedelta(minutes=5)
_DEADLINE_EXCEEDED: Final[str] = "DeadlineExceeded"
_ACTIVE_POD_PHASES: Final[frozenset[str]] = frozenset({"Running", "Pending"})
_FAILED_POD_PHASE: Final[str] = "Failed"
# Implement Jobs report via implement_submit._report_ended first; poll only frees stale
# check-outs once implement.job_state has settled as failed or gone (#5524).
_IMPLEMENT_RECOVERABLE_STATES: Final[frozenset[str]] = frozenset({"failed", "gone"})


class CheckoutJob(StrEnum):
    """Jobs that participate in the item check-out / check-in protocol."""

    REFINE = "refine"
    INTAKE = "intake"
    ALTERNATIVES = "alternatives"
    STAGE = "stage"
    IMPLEMENT = "implement"


@dataclass(frozen=True)
class CheckoutKeys:
    """Record keys holding the check-out and check-in state of one job."""

    job: Any
    at: Any
    deadline: Any
    result: Any
    state: Any = None


CHECKOUT_KEYS: Final[Mapping[CheckoutJob, CheckoutKeys]] = {
    CheckoutJob.REFINE: CheckoutKeys(
        RefineRecordKey.JOB,
        RefineRecordKey.JOB_AT,
        RefineRecordKey.JOB_DEADLINE,
        RefineRecordKey.JOB_RESULT,
    ),
    CheckoutJob.INTAKE: CheckoutKeys(
        IntakeRecordKey.JOB,
        IntakeRecordKey.JOB_AT,
        IntakeRecordKey.JOB_DEADLINE,
        IntakeRecordKey.JOB_RESULT,
    ),
    CheckoutJob.ALTERNATIVES: CheckoutKeys(
        AlternativesRecordKey.JOB,
        AlternativesRecordKey.JOB_AT,
        AlternativesRecordKey.JOB_DEADLINE,
        AlternativesRecordKey.JOB_RESULT,
    ),
    CheckoutJob.STAGE: CheckoutKeys(
        StageRecordKey.JOB,
        StageRecordKey.JOB_AT,
        StageRecordKey.JOB_DEADLINE,
        StageRecordKey.JOB_RESULT,
    ),
    CheckoutJob.IMPLEMENT: CheckoutKeys(
        ImplementRecordKey.JOB,
        ImplementRecordKey.JOB_AT,
        ImplementRecordKey.JOB_DEADLINE,
        ImplementRecordKey.JOB_RESULT,
        state=ImplementRecordKey.JOB_STATE,
    ),
}


class CheckoutResult(BaseModel):
    """JSON payload stored in `<job>.job_result` on check-in."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job: str
    result: str
    time: AwareDatetime

    @property
    def record(self) -> str:
        """Compact JSON encoding for `<job>.job_result`."""
        return self.model_dump_json()


@dataclass(frozen=True)
class RecoveredCheckout:
    """One stale check-out freed by poll recovery."""

    number: int
    job: CheckoutJob
    unit: str
    result: str


def new_unit_name(job: CheckoutJob, repo: str, number: int) -> str:
    """Build a unique unit identifier for an in-process job execution."""
    nonce = uuid4().hex[:8]
    if repo and "/" in repo and job.value in ServiceRow:
        return RepoRef(repo).unit_name(ServiceRow(job.value), nonce, number)
    return f"devops-cli-{job.value}-{number}-{nonce}"


def _parse_time(raw: str | None) -> datetime | None:
    """Parse an ISO timestamp string if present and valid."""
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _read_target(store: RoadmapStore, number: int) -> Item | None:
    """Read an item or unplaced issue candidate freshly as an `Item`."""
    issue = store.issue(number, fresh=True)
    return None if issue is None else item_of(issue)


def check_out(
    store: RoadmapStore,
    number: int,
    job: CheckoutJob,
    *,
    repo: str = "",
    unit: str | None = None,
    deadline: datetime | None = None,
    now: datetime | None = None,
    marks: Mapping[Any, str | None] | None = None,
    item: Item | None = None,
) -> str | None:
    """Write `<job>.job`, `<job>.job_at`, and `<job>.job_deadline` before work starts.

    Returns the claimed unit identifier, or None if the item does not exist, is already checked
    out under `<job>.job`, or is held by `owner/human` or `owner/agent`.
    """
    keys = CHECKOUT_KEYS[job]
    target = item if item is not None else _read_target(store, number)
    if target is None or claimed_by(target) is not None or target.job_record.get(keys.job):
        return None
    at = (now or datetime.now(UTC)).astimezone(UTC)
    due = (deadline or (at + _DEFAULT_DEADLINE)).astimezone(UTC)
    chosen_unit = unit or new_unit_name(job, repo, number)
    write_marks: dict[Any, str | None] = {
        keys.job: chosen_unit,
        keys.at: at.isoformat(),
        keys.deadline: due.isoformat(),
        **(marks or {}),
    }
    store.set_marks(target, write_marks)
    return chosen_unit


def end_write_check_in(
    store: RoadmapStore,
    number: int,
    job: CheckoutJob,
    *,
    unit: str | None,
    result: str,
    now: datetime | None = None,
) -> dict[Any, str | None]:
    """Return check-in marks to fold into a job's end write when `<job>.job == unit`.

    Returns `{}` when `unit` is empty or `<job>.job` names another unit so the end write
    writes no `<job>.job_result` and leaves the check-out unchanged.
    """
    if not unit:
        return {}
    keys = CHECKOUT_KEYS[job]
    item = _read_target(store, number)
    if item is None or item.job_record.get(keys.job) != unit:
        return {}
    at = (now or datetime.now(UTC)).astimezone(UTC)
    return {
        keys.result: CheckoutResult(job=unit, result=result, time=at).record,
        keys.job: None,
        keys.at: None,
        keys.deadline: None,
    }


def write_check_in_end(
    store: RoadmapStore,
    item: Item,
    job: CheckoutJob,
    *,
    unit: str | None,
    result: str,
    marks: Mapping[Any, str | None] | None = None,
    body: str | None = None,
    now: datetime | None = None,
) -> None:
    """Write `marks` and `body` together with `<job>.job_result` and cleared `<job>.job*`."""
    checkin = end_write_check_in(store, item.number, job, unit=unit, result=result, now=now)
    all_marks = {**(marks or {}), **checkin}
    if all_marks or body is not None:
        store.set_marks(item, all_marks, body=body)


def check_in(
    store: RoadmapStore,
    number: int,
    job: CheckoutJob,
    *,
    unit: str | None,
    result: str,
    now: datetime | None = None,
    marks: Mapping[Any, str | None] | None = None,
) -> str | None:
    """Record `<job>.job_result` and clear `<job>.job*` in one write if `<job>.job == unit`.

    Returns `result` when checked in, or None when no matching check-out is held.
    """
    checkin = end_write_check_in(store, number, job, unit=unit, result=result, now=now)
    if not checkin:
        return None
    service_release(store, number, {**checkin, **(marks or {})})
    return result


def active_checkouts(item: Item) -> tuple[tuple[CheckoutJob, str, datetime | None], ...]:
    """Return `(job, unit, deadline)` for each active check-out on `item`."""
    found: list[tuple[CheckoutJob, str, datetime | None]] = []
    record = item.job_record
    for job, keys in CHECKOUT_KEYS.items():
        unit = record.get(keys.job)
        if not unit:
            continue
        if keys.state is not None and record.get(keys.state) not in _IMPLEMENT_RECOVERABLE_STATES:
            continue
        found.append((job, unit, _parse_time(record.get(keys.deadline))))
    return tuple(found)


def _is_active_replacement_pod(pod: JobPodSnapshot) -> bool:
    """Whether `pod` is actively running or pending without eviction/OOM termination."""
    if pod.phase not in _ACTIVE_POD_PHASES:
        return False
    return (
        pod.end.reason != CONST_K8S_REASON_EVICTED
        and pod.end.container_reason != CONST_K8S_REASON_OOM_KILLED
    )


def _pod_failure_class(pods: tuple[JobPodSnapshot, ...]) -> str | None:
    """Classify eviction or OOM from pod statuses when no active replacement pod is running."""
    for pod in pods:
        if pod.end.container_reason == CONST_K8S_REASON_OOM_KILLED:
            return "oom"
    for pod in pods:
        if pod.end.reason == CONST_K8S_REASON_EVICTED:
            return "evicted"
    return None


def _classify_no_job(
    pods: tuple[JobPodSnapshot, ...],
    deadline: datetime | None,
    now: datetime,
) -> tuple[str | None, bool]:
    """Classify a check-out when the Kubernetes API has no Job object for its unit."""
    if not pods:
        return "gone", False
    if any(_is_active_replacement_pod(pod) for pod in pods):
        if deadline is not None and now > deadline + _DEADLINE_MARGIN:
            return "deadline", False
        return None, False
    if (pod_cls := _pod_failure_class(pods)) is not None:
        return pod_cls, False
    if deadline is not None and now > deadline + _DEADLINE_MARGIN:
        return "deadline", False
    if any(pod.phase == _FAILED_POD_PHASE for pod in pods):
        return "failed", False
    return None, False


def _classify_with_job(
    job_obj: ClusterJob,
    pods: tuple[JobPodSnapshot, ...],
    deadline: datetime | None,
    now: datetime,
) -> tuple[str | None, bool]:
    """Classify an existing ClusterJob and its pods."""
    if job_obj.state is JobState.SUCCEEDED:
        return "succeeded", False
    if deadline is not None and now > deadline + _DEADLINE_MARGIN:
        return "deadline", job_obj.state is JobState.RUNNING
    has_replacement = any(_is_active_replacement_pod(pod) for pod in pods)
    if job_obj.state is JobState.RUNNING:
        if not has_replacement and (pod_cls := _pod_failure_class(pods)) is not None:
            return pod_cls, True
        return None, False
    if job_obj.reason == _DEADLINE_EXCEEDED:
        return "deadline", False
    if not has_replacement and (pod_cls := _pod_failure_class(pods)) is not None:
        return pod_cls, False
    return "failed", False


def _classify_unit(
    item_number: int,
    job_obj: ClusterJob | None,
    pods: tuple[JobPodSnapshot, ...],
    deadline: datetime | None,
    now: datetime,
) -> tuple[str | None, bool]:
    """Return `(class_name, should_delete_job)` for a checked-out unit, or `(None, False)`."""
    if job_obj is None:
        return _classify_no_job(pods, deadline, now)
    label_item = job_obj.labels.get(ITEM_LABEL)
    if label_item is not None and label_item != str(item_number):
        return None, False
    return _classify_with_job(job_obj, pods, deadline, now)


def _free_stale_unit(
    store: RoadmapStore,
    api: ClusterJobs,
    repo: str,
    candidate: tuple[Item, CheckoutJob, str, datetime | None],
    held_jobs: Mapping[str, ClusterJob],
    now: datetime,
) -> RecoveredCheckout | None:
    """Inspect one checked-out `(item, ck_job, unit, deadline)` and recover it if stale."""
    item, ck_job, unit, deadline = candidate
    job_obj = held_jobs.get(unit)
    if (
        job_obj is not None
        and ITEM_LABEL in job_obj.labels
        and job_obj.labels.get(ITEM_LABEL) != str(item.number)
    ):
        return None
    pods: tuple[JobPodSnapshot, ...] = (
        () if (job_obj is not None and job_obj.state is JobState.SUCCEEDED) else api.job_pods(unit)
    )
    cls, should_delete = _classify_unit(item.number, job_obj, pods, deadline, now)
    if cls is None:
        return None
    try:
        if should_delete and job_obj is not None and job_obj.state is JobState.RUNNING:
            api.delete_job(unit)
        if ck_job is CheckoutJob.STAGE:
            from devops_cli.roadmap.stage.stage_submit import recover_stage_checkout

            written = recover_stage_checkout(
                store,
                api,
                repo=repo,
                item=item,
                unit=unit,
                cls=cls,
                job_obj=job_obj,
                now=now,
            )
        else:
            written = check_in(store, item.number, ck_job, unit=unit, result=cls, now=now)
    except GitHubNotAnIssueError as gone:
        gone.require_issue(item.number)
        return None
    if written is None:
        return None
    if ck_job is not CheckoutJob.STAGE:
        log_job_result(RoadmapJob(ck_job.value), repo, item.number, written)
    return RecoveredCheckout(item.number, ck_job, unit, written)


def recover_checkouts(
    store: RoadmapStore,
    *,
    repo: str,
    jobs: ClusterJobs | None = None,
    now: datetime | None = None,
    dry_run: bool = False,
) -> tuple[RecoveredCheckout, ...]:
    """Inspect active item check-outs against Kubernetes state and free stale or ended units."""
    if dry_run:
        return ()
    at = (now or datetime.now(UTC)).astimezone(UTC)
    candidates = [
        (item, ck_job, unit, deadline)
        for issue in store.issues()
        if claimed_by(item := item_of(issue)) is None
        for ck_job, unit, deadline in active_checkouts(item)
    ]
    if not candidates:
        return ()
    api = jobs or ClusterJobs()
    held_jobs = {job.name: job for job in api.list_jobs({REPO_LABEL: RepoRef(repo).repo_label})}
    recovered = [
        entry
        for cand in candidates
        if (entry := _free_stale_unit(store, api, repo, cand, held_jobs, at)) is not None
    ]
    return tuple(recovered)


__all__ = [
    "CHECKOUT_KEYS",
    "CheckoutJob",
    "CheckoutKeys",
    "CheckoutResult",
    "RecoveredCheckout",
    "active_checkouts",
    "check_in",
    "check_out",
    "new_unit_name",
    "recover_checkouts",
]
