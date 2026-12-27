"""Shared item check-out, check-in, and poll recovery protocol (#5524)."""

from __future__ import annotations

import logging
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict

from devops_cli.config.constants import (
    CONST_K8S_REASON_EVICTED,
    CONST_K8S_REASON_OOM_KILLED,
    CONST_ROADMAP_INBOX_CLAIM_DAYS,
    CONST_ROADMAP_OWNER_AGENT,
    CONST_ROADMAP_RECOVER_MAX_CLAIM_RELEASES,
)
from devops_cli.exceptions import GitHubNotAnIssueError, RoadmapItemChangedError
from devops_cli.git.branch_form import issue_of_branch
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import ITEM_LABEL, REPO_LABEL
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobPodSnapshot, JobState
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.claim import ClaimPlan, apply_claim, claimed_by, service_release
from devops_cli.roadmap.job_result import SUCCESS_RESULTS, RoadmapJob, log_job_result
from devops_cli.roadmap.status_sync import job_holds
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    BranchHead,
    ChangeKind,
    ClaimRecordKey,
    ClosedPull,
    CommentJob,
    CommentKind,
    CommentTarget,
    GitHubState,
    ImplementRecordKey,
    IntakeRecordKey,
    Item,
    ItemField,
    JobComment,
    RefineRecordKey,
    RoadmapStore,
    StageRecordKey,
    as_utc,
    field_label,
    item_of,
    select_items,
)

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# The result of a unit that wrote nothing, because another writer changed the item during its work.
CHECKOUT_CHANGED: Final[str] = "changed"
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


# The jobs whose rounds run inside the Service: their units have no Kubernetes Job (#9167).
_IN_PROCESS_JOBS: Final[frozenset[CheckoutJob]] = frozenset(
    {CheckoutJob.REFINE, CheckoutJob.INTAKE, CheckoutJob.ALTERNATIVES}
)


@dataclass(frozen=True)
class CheckoutKeys:
    """Record keys holding the check-out, check-in, and attempt counter state of one job."""

    job: Any
    at: Any
    deadline: Any
    result: Any
    attempts: Any
    state: Any = None


CHECKOUT_KEYS: Final[Mapping[CheckoutJob, CheckoutKeys]] = {
    CheckoutJob.REFINE: CheckoutKeys(
        RefineRecordKey.JOB,
        RefineRecordKey.JOB_AT,
        RefineRecordKey.JOB_DEADLINE,
        RefineRecordKey.JOB_RESULT,
        RefineRecordKey.ATTEMPTS,
    ),
    CheckoutJob.INTAKE: CheckoutKeys(
        IntakeRecordKey.JOB,
        IntakeRecordKey.JOB_AT,
        IntakeRecordKey.JOB_DEADLINE,
        IntakeRecordKey.JOB_RESULT,
        IntakeRecordKey.ATTEMPTS,
    ),
    CheckoutJob.ALTERNATIVES: CheckoutKeys(
        AlternativesRecordKey.JOB,
        AlternativesRecordKey.JOB_AT,
        AlternativesRecordKey.JOB_DEADLINE,
        AlternativesRecordKey.JOB_RESULT,
        AlternativesRecordKey.ATTEMPTS,
    ),
    CheckoutJob.STAGE: CheckoutKeys(
        StageRecordKey.JOB,
        StageRecordKey.JOB_AT,
        StageRecordKey.JOB_DEADLINE,
        StageRecordKey.JOB_RESULT,
        StageRecordKey.ATTEMPTS,
    ),
    CheckoutJob.IMPLEMENT: CheckoutKeys(
        ImplementRecordKey.JOB,
        ImplementRecordKey.JOB_AT,
        ImplementRecordKey.JOB_DEADLINE,
        ImplementRecordKey.JOB_RESULT,
        ImplementRecordKey.ATTEMPTS,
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
    # Fresh read: another lane can claim the item before this check-out write.
    issue = store.issue(number, fresh=True)
    return None if issue is None else item_of(issue)


def current_attempt(item: Item | None, job: CheckoutJob) -> int | None:
    """Return the recorded positive attempt count of `job` on `item`, or None (#7077)."""
    if item is None:
        return None
    raw = item.job_record.get(CHECKOUT_KEYS[job].attempts)
    if not raw or not raw.isdecimal():
        return None
    value = int(raw)
    return value if value > 0 else None


def next_attempt(item: Item | None, job: CheckoutJob) -> int:
    """Return the next attempt number for `job` on `item` (starts at 1 after 0 or unset, #7077)."""
    return (current_attempt(item, job) or 0) + 1


def run_attempt(item: Item | None, job: CheckoutJob) -> int:
    """Return the attempt number for a run-context call of `job` on `item` (#7077).

    When `item` is already checked out under `<job>.job`, returns the active attempt; otherwise
    returns the next attempt number that check-out will record.
    """
    if item is not None and item.job_record.get(CHECKOUT_KEYS[job].job):
        return current_attempt(item, job) or 1
    return next_attempt(item, job)


def attempt_count(attempt: int | None) -> dict[str, int]:
    """Return `{"attempt": attempt}` when `attempt` is a positive int, else `{}` (#7077)."""
    return {"attempt": attempt} if attempt is not None and attempt > 0 else {}


def check_out_with_attempt(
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
) -> tuple[str | None, int | None]:
    """Write `<job>.job`, `<job>.job_at`, `<job>.job_deadline`, and incremented `<job>.attempts`
    in one write (#5524, #7077).

    Returns `(unit, attempt)`, or `(None, None)` if the item does not exist, is already checked
    out under `<job>.job`, or is held by `owner/human` or `owner/agent`.
    """
    keys = CHECKOUT_KEYS[job]
    target = item if item is not None else _read_target(store, number)
    if target is None or claimed_by(target) is not None or target.job_record.get(keys.job):
        return None, None
    at = (now or datetime.now(UTC)).astimezone(UTC)
    due = (deadline or (at + _DEFAULT_DEADLINE)).astimezone(UTC)
    chosen_unit = unit or new_unit_name(job, repo, number)
    attempt = next_attempt(target, job)
    write_marks: dict[Any, str | None] = {
        keys.job: chosen_unit,
        keys.at: at.isoformat(),
        keys.deadline: due.isoformat(),
        keys.attempts: str(attempt),
        **(marks or {}),
    }
    store.set_marks(target, write_marks)
    return chosen_unit, attempt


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
    """Write `<job>.job`, `<job>.job_at`, `<job>.job_deadline`, and incremented `<job>.attempts`
    before work starts.

    Returns the claimed unit identifier, or None if the item does not exist, is already checked
    out under `<job>.job`, or is held by `owner/human` or `owner/agent`.
    """
    chosen_unit, _ = check_out_with_attempt(
        store,
        number,
        job,
        repo=repo,
        unit=unit,
        deadline=deadline,
        now=now,
        marks=marks,
        item=item,
    )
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
    writes no `<job>.job_result` and leaves the check-out unchanged. Resets `<job>.attempts`
    to `"0"` when `result` is an intended result of `job` (`SUCCESS_RESULTS`, #7077). The result
    `CHECKOUT_CHANGED` takes the attempt of the check-out back: another writer ended it, so it says
    nothing about the item (#11968).
    """
    if not unit:
        return {}
    keys = CHECKOUT_KEYS[job]
    item = _read_target(store, number)
    if item is None or item.job_record.get(keys.job) != unit:
        return {}
    at = (now or datetime.now(UTC)).astimezone(UTC)
    marks: dict[Any, str | None] = {
        keys.result: CheckoutResult(job=unit, result=result, time=at).record,
        keys.job: None,
        keys.at: None,
        keys.deadline: None,
    }
    if result in SUCCESS_RESULTS.get(RoadmapJob(job.value), frozenset()):
        marks[keys.attempts] = "0"
    elif result == CHECKOUT_CHANGED:
        marks[keys.attempts] = str((current_attempt(item, job) or 1) - 1)
    return marks


@contextmanager
def changed_checks_in(
    store: RoadmapStore, number: int, job: CheckoutJob, *, unit: str | None
) -> Iterator[None]:
    """Check `unit` in with the result `CHECKOUT_CHANGED` when the store refuses the end write of
    the job because item `number` changed since the read, and give the error on (#11968). The next
    round reads the item again, with no wait for the deadline of the check-out."""
    try:
        yield
    except RoadmapItemChangedError:
        check_in(store, number, job, unit=unit, result=CHECKOUT_CHANGED)
        raise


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
    """Write `marks` and `body` together with `<job>.job_result` and cleared `<job>.job*`. An item
    that changed since the read gets only the check-in, and the error goes on
    (`changed_checks_in`)."""
    checkin = end_write_check_in(store, item.number, job, unit=unit, result=result, now=now)
    all_marks = {**(marks or {}), **checkin}
    if all_marks or body is not None:
        with changed_checks_in(store, item.number, job, unit=unit):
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
    *,
    in_process: bool = False,
) -> tuple[str | None, bool]:
    """Classify a check-out when the Kubernetes API has no Job object for its unit.

    A unit of a job that runs in the Service (`_IN_PROCESS_JOBS`) never has a Job or a pod, so the
    missing Job says nothing about it. A live round holds it until its deadline, and the poll row
    runs beside the round: it frees such a unit only after the deadline (#9167).
    """
    if not pods:
        if in_process and deadline is not None and now <= deadline:
            return None, False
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
    if job_obj.workflow and job_obj.exit_code is None:
        # Argo reads only the exit code of the container `main`. A Workflow that ended with none
        # lost its pod to a disruption, or an init container ended it (#6594).
        return "evicted", False
    return "failed", False


def _classify_unit(
    item_number: int,
    job_obj: ClusterJob | None,
    pods: tuple[JobPodSnapshot, ...],
    deadline: datetime | None,
    now: datetime,
    *,
    in_process: bool = False,
) -> tuple[str | None, bool]:
    """Return `(class_name, should_delete_job)` for a checked-out unit, or `(None, False)`."""
    if job_obj is None:
        return _classify_no_job(pods, deadline, now, in_process=in_process)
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
    # The stage unit is a Workflow (#6594), so a stage unit with no object is one too.
    workflow = job_obj.workflow if job_obj is not None else ck_job is CheckoutJob.STAGE
    pods: tuple[JobPodSnapshot, ...] = (
        ()
        if (job_obj is not None and job_obj.state is JobState.SUCCEEDED)
        else api.job_pods(unit, workflow=workflow)
    )
    cls, should_delete = _classify_unit(
        item.number, job_obj, pods, deadline, now, in_process=ck_job in _IN_PROCESS_JOBS
    )
    if cls is None:
        return None
    attempt = current_attempt(item, ck_job)
    try:
        if should_delete and job_obj is not None and job_obj.state is JobState.RUNNING:
            api.delete_unit(job_obj)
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
                pods=pods,
            )
        else:
            written = check_in(store, item.number, ck_job, unit=unit, result=cls, now=now)
    except GitHubNotAnIssueError as gone:
        gone.require_issue(item.number)
        return None
    if written is None:
        return None
    if ck_job is not CheckoutJob.STAGE:
        log_job_result(
            RoadmapJob(ck_job.value),
            repo,
            item.number,
            written,
            counts=attempt_count(attempt) or None,
        )
    return RecoveredCheckout(item.number, ck_job, unit, written)


def recover_checkouts(
    store: RoadmapStore,
    *,
    repo: str,
    jobs: ClusterJobs | None = None,
    now: datetime | None = None,
    dry_run: bool = False,
) -> tuple[RecoveredCheckout, ...]:
    """Inspect active item check-outs against Kubernetes state and free stale or ended units, then
    release idle agent claims (#5524, #8937)."""
    if dry_run:
        return ()
    at = (now or datetime.now(UTC)).astimezone(UTC)
    issues = store.issues()
    candidates = [
        (item, ck_job, unit, deadline)
        for issue in issues
        if claimed_by(item := item_of(issue)) is None
        for ck_job, unit, deadline in active_checkouts(item)
    ]
    recovered: list[RecoveredCheckout] = []
    if candidates:
        api = jobs or ClusterJobs()
        held_jobs = {
            job.name: job for job in api.list_units({REPO_LABEL: RepoRef(repo).repo_label})
        }
        recovered = [
            entry
            for cand in candidates
            if (entry := _free_stale_unit(store, api, repo, cand, held_jobs, at)) is not None
        ]
    recover_idle_claims(store, repo=repo, items=select_items(issues), now=at)
    return tuple(recovered)


def _parse_claim_at(raw: str | None) -> datetime | None:
    """Parse an ISO timestamp from `claim.at`, returning UTC datetime or None."""
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return as_utc(parsed)


def _agent_claim_at(store: RoadmapStore, item: Item) -> datetime | None:
    """When `owner/agent` was recorded on `item`, from `claim.at` or its newest label event."""
    recorded = _parse_claim_at(item.job_record.get(ClaimRecordKey.AT))
    if recorded is not None:
        return recorded
    agent_label = field_label(ItemField.OWNER, CONST_ROADMAP_OWNER_AGENT)
    labeled = [
        as_utc(change.at)
        for change in store.label_changes(item.number)
        if change.kind is ChangeKind.LABELED and change.label == agent_label
    ]
    return max(labeled) if labeled else None


def _last_closed_pull(pulls: list[ClosedPull]) -> ClosedPull | None:
    """The newest closed pull request in `pulls` by close time then number."""
    epoch = datetime.min.replace(tzinfo=UTC)
    return max(
        pulls,
        key=lambda pull: (as_utc(pull.closed_at) if pull.closed_at else epoch, pull.number),
        default=None,
    )


def _idle_claim_comment(
    claim_at: datetime,
    last_pull: ClosedPull | None,
    branch_notes: list[str],
) -> str:
    """Format the explanatory comment posted when releasing an idle agent claim (#8937)."""
    if last_pull is None:
        pull_text = "none"
    else:
        closed_text = as_utc(last_pull.closed_at).isoformat() if last_pull.closed_at else "unknown"
        pull_text = f"#{last_pull.number} (closed {closed_text})"
    branches_text = (
        "- Branches:\n" + "\n".join(branch_notes) if branch_notes else "- Branches: none"
    )
    return MESSAGES.roadmap.idle_claim_released_comment.format(
        days=CONST_ROADMAP_INBOX_CLAIM_DAYS,
        claim_at=claim_at.isoformat(),
        last_pull=pull_text,
        branches=branches_text,
    )


def _release_one_idle_claim(
    store: RoadmapStore,
    repo: str,
    item: Item,
    claim_at: datetime,
    branches: list[tuple[BranchHead, datetime | None]],
    closed_pulls: list[ClosedPull],
    unmerged_shas: frozenset[str],
    now: datetime,
) -> bool:
    """Release `item`'s idle `owner/agent` claim, delete stale unmerged PR branches, and comment."""
    plan = ClaimPlan(item.number, item.title, repo, item.owner, None)
    if not apply_claim(store, plan, now=now):
        return False
    branch_notes: list[str] = []
    for branch, commit_time in sorted(branches, key=lambda pair: pair[0].name):
        time_text = as_utc(commit_time).isoformat() if commit_time is not None else "unknown"
        if branch.head_sha and branch.head_sha in unmerged_shas:
            store.delete_branch(branch.name)
            action = "deleted (head matches closed unmerged pull request)"
        else:
            action = "kept"
        branch_notes.append(f"  - `{branch.name}` (last commit {time_text}; {action})")
    note = _idle_claim_comment(claim_at, _last_closed_pull(closed_pulls), branch_notes)
    store.job_comment(
        CommentTarget.issue(item.number),
        JobComment(
            job=CommentJob.RELEASE,
            key=f"idle-claim:{claim_at.isoformat()}",
            kind=CommentKind.EVENT,
            body=note,
        ),
    )
    return True


def _aged_agent_claims(
    store: RoadmapStore,
    all_items: list[Item],
    at: datetime,
    max_age: timedelta,
) -> list[tuple[Item, datetime]]:
    """Open `owner/agent` items past `max_age` with no open pull request or active Job."""
    candidates = sorted(
        (
            item
            for item in all_items
            if item.state is GitHubState.OPEN
            and item.owner == CONST_ROADMAP_OWNER_AGENT
            and not job_holds(item)
        ),
        key=lambda item: item.number,
    )
    if not candidates:
        return []
    open_pull_issues = {
        issue
        for pull in store.open_pulls()
        if (issue := issue_of_branch(pull.head_ref)) is not None
    }
    aged: list[tuple[Item, datetime]] = []
    for item in candidates:
        if item.number in open_pull_issues:
            continue
        claim_at = _agent_claim_at(store, item)
        if claim_at is not None and (at - claim_at) > max_age:
            aged.append((item, claim_at))
    return aged


def recover_idle_claims(
    store: RoadmapStore,
    *,
    repo: str,
    items: list[Item] | None = None,
    now: datetime | None = None,
    limit: int = CONST_ROADMAP_RECOVER_MAX_CLAIM_RELEASES,
) -> tuple[int, ...]:
    """Release up to `limit` idle `owner/agent` claims past `CONST_ROADMAP_INBOX_CLAIM_DAYS`."""
    at = (now or datetime.now(UTC)).astimezone(UTC)
    max_age = timedelta(days=CONST_ROADMAP_INBOX_CLAIM_DAYS)
    all_items = items if items is not None else store.open_items()
    aged = _aged_agent_claims(store, all_items, at, max_age)
    if not aged:
        return ()

    by_issue_branches: dict[int, list[BranchHead]] = {}
    for branch in store.branch_heads():
        if (num := issue_of_branch(branch.name)) is not None:
            by_issue_branches.setdefault(num, []).append(branch)

    closed_all = store.closed_pulls()
    closed_by_issue: dict[int, list[ClosedPull]] = {}
    for pull in closed_all:
        if (num := issue_of_branch(pull.head_ref)) is not None:
            closed_by_issue.setdefault(num, []).append(pull)
    unmerged_shas = frozenset(
        pull.head_sha for pull in closed_all if pull.merged_at is None and pull.head_sha
    )

    released: list[int] = []
    for item, claim_at in aged:
        if len(released) >= limit:
            break
        item_branches = [
            (branch, store.commit_at(branch.head_sha))
            for branch in by_issue_branches.get(item.number, ())
        ]
        if any(
            commit_time is not None and (at - as_utc(commit_time)) <= max_age
            for _, commit_time in item_branches
        ):
            continue
        if _release_one_idle_claim(
            store,
            repo,
            item,
            claim_at,
            item_branches,
            closed_by_issue.get(item.number, []),
            unmerged_shas,
            at,
        ):
            released.append(item.number)
    return tuple(released)


__all__ = [
    "CHECKOUT_CHANGED",
    "CHECKOUT_KEYS",
    "CheckoutJob",
    "CheckoutKeys",
    "CheckoutResult",
    "RecoveredCheckout",
    "active_checkouts",
    "attempt_count",
    "changed_checks_in",
    "check_in",
    "check_out",
    "check_out_with_attempt",
    "current_attempt",
    "new_unit_name",
    "next_attempt",
    "recover_checkouts",
    "recover_idle_claims",
    "run_attempt",
]
