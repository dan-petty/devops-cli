"""The stage row of the Service: one stage Job for each Ready item (#4559).

The Service plans no item. A round of its `stage` row talks to the Kubernetes API and GitHub, in
four moves, as the `implement` row does (`implement_submit.py`). The Job list is the lock: the
round lists the stage Jobs of every repository by their component label (ADR 0022), so a restart
of the Service loses nothing.

**Recover.** An item whose record holds a check-out (`stage.job`) has a Job that has not checked
in. The round compares the check-out with the Job that the list holds, and checks in for the Job
that ended with no check-in (`stage_job.check_in`). The record is text of the issue, which its
author can edit, so the round acts on a listed Job only when the item label of the Job, which the
Service sets, names the item. The round reads its items before it lists the Jobs, so a Job can
check in between the two: `check_in` reads the item again, and an item that no check-out names now
is no recovery. Recovery runs in the poll (`checkout.recover_checkouts`, #5524), not in the stage round.

- `evicted`: the Job is gone, such as a Job that a person or a drain deleted. The item is due at
  once, and the round records the count of these ends on the body in `stage.evictions`. The
  ends after `CONST_ROADMAP_STAGE_FREE_EVICTIONS` on one body count as `ci_infra` failures.
- `deadline`: the Job failed with `DeadlineExceeded`, or it still runs
  `CONST_ROADMAP_STAGE_JOB_OVERRUN_SECONDS` after the deadline of the check-out, and the round
  deletes it. The class is `timeout` when its pod ran, and `ci_infra` when its pod has no log,
  such as a pod that waited for its image or a node until the deadline.
- `failed`: the Job failed by its pod failure policy or its backoff limit. The class comes from
  the exit code in the message of the condition and the tail of the log of its pod.
- `succeeded`: the Job completed and its check-in was lost. The item is free, with no failure.

An end that fails gets the failure marks and waits for the wait of its class (`RETRY_AFTER`).
Only a class of `SPLIT_CLASSES` counts toward `roadmap.stage.plan_defect_limit`: the end that
reaches the limit returns the item to New and asks refine to split it. An item that holds its
draft is `succeeded`. No pod of the Job writes the record of a recovered item any more, so its
orphan waits for the `cleanup` row. The removal of an orphan keeps the failure marks, the count
and `stage.evictions`.

**Clean.** The round cleans nothing. The `cleanup` row removes the staged branches of closed items
and the orphans, and writes the rejections (`steps/cleanup.py`, #5026). The round writes only the
resets of records that were written for another issue.

**Submit.** The selection is the normal one (`read_stage_round`), with each item that a running
stage Job works on left out, up to `roadmap.stage.jobs` less the stage Jobs that run in the
cluster, for every repository: each Job gets its own `service.instance.id` equal to its Job name,
and the 2026-11-19 owner decision holds the default at 1 until #6319 and #4563 (#6364). The count
also stays inside the places that the model Jobs of the cluster leave free, less one for each
fix-checks Job that waits suspended, so a fix goes first (`job_launcher.model_slots`, #5027). For each item that
it takes, the round writes the check-out with the claim `owner/service` first, then creates the Job
from CronJob `roadmap-stage`, named `RepoRef.unit_name` of the item and the hash of its body. A
create that gets 409 finds the Job of the same item and body: the check-out names it. A Job of
that name that ended is deleted first, so the item gets its new Job only when its failure wait
allows it. A create that fails takes the check-out and the claim back.

**Status and counts.** The round sets the Status of each item from the record and the plans
(`status_sync.py`), counts the left-out items in `devops_cli_roadmap_stage_total`, and counts each
Job in `devops_cli_service_stage_jobs_total` by `result` and `class`.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, ConfigDict

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_JOB_LOG_LINES,
    CONST_ROADMAP_STAGE_FREE_EVICTIONS,
    CONST_SERVICE_METRIC_STAGE_JOBS,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import GitHubNotAnIssueError, RoadmapStageError
from devops_cli.exceptions.k8s import ClusterJobError, ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    ITEM_LABEL,
    OWNER_LABEL,
    REPO_LABEL,
    STAGE_TEMPLATE,
    stage_job_annotations,
    stage_job_env,
    stage_job_labels,
    stage_job_name,
    stage_jobs_selector,
)
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobPodSnapshot, JobState
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.claim import service_claim, service_release
from devops_cli.roadmap.failure import FailureClass, FailureEvidence, classify_failure
from devops_cli.roadmap.job_launcher import model_slots, refusal_noted
from devops_cli.roadmap.job_result import LINE_PREFIX, RoadmapJob, item_effort, log_job_result
from devops_cli.roadmap.round_log import log_failed_item
from devops_cli.roadmap.stage.stage import (
    StageFailure,
    StagePlan,
    StageResult,
    StageTarget,
    StageWriter,
    emit_stage_results,
    parse_filters,
    plan_body_hash,
    read_stage_round,
)
from devops_cli.roadmap.stage.stage_job import StageJobEnd, check_in
from devops_cli.roadmap.status_sync import sync_statuses
from devops_cli.roadmap.stores.store import Item, RoadmapStore, StageRecordKey
from devops_cli.telemetry.metrics import GLOBAL_METRICS

logger = logging.getLogger(__name__)

# The message of a pod failure policy rule names the exit code of the container.
_EXIT_CODE: Final = re.compile(r"exit code (\d+)")
_NONE: Final[str] = "none"
_CHECK_OUT: Final[tuple[StageRecordKey, ...]] = (
    StageRecordKey.JOB,
    StageRecordKey.JOB_AT,
    StageRecordKey.JOB_DEADLINE,
)


class Evictions(BaseModel):
    """The record `stage.evictions`: the hash of the body and the count of its evicted Jobs."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    body: str
    count: int

    @property
    def record(self) -> str:
        """The value of `stage.evictions`."""
        return self.model_dump_json()


@dataclass(frozen=True)
class Recovered:
    """A Job that ended with no check-in, and the class of the failure that its end counts as."""

    number: int
    job: str
    end: StageJobEnd
    failure: FailureClass | None = None


@dataclass(frozen=True)
class StageSubmitResult:
    """What a round did: the plan of its selection, the Jobs it recovered, created, found by
    409 and deleted, the Jobs that run after the round, and the items whose Status it could not
    set."""

    plan: StagePlan
    recovered: tuple[Recovered, ...] = ()
    created: tuple[str, ...] = ()
    existed: tuple[str, ...] = ()
    deleted: tuple[str, ...] = ()
    running: int = 0
    status_failed: tuple[StageFailure, ...] = ()


def job_name_of(repo: str, item: Item) -> str:
    """The name of the stage Job of `item`: the unit name of the item and the hash of its body,
    so a second create for the same body gets 409."""
    return stage_job_name(RepoRef(repo), item.number, plan_body_hash(item))


def _count(repo: str, result: str, failure: FailureClass | None = None) -> None:
    GLOBAL_METRICS.increment_counter(
        CONST_SERVICE_METRIC_STAGE_JOBS,
        labels={"repo": repo, "result": result, "class": failure.value if failure else _NONE},
    )


def _evictions(item: Item) -> Evictions:
    """The evictions of the body of `item` with this one: a record of another body, or no
    record, starts at 1."""
    body = plan_body_hash(item)
    try:
        held = Evictions.model_validate_json(item.job_record.get(StageRecordKey.EVICTIONS) or "")
    except ValueError:
        return Evictions(body=body, count=1)
    return Evictions(body=body, count=held.count + 1 if held.body == body else 1)


def _log_tail(api: ClusterJobs, name: str) -> str:
    """The tail of the log of the pod of Job `name`, or empty when the API refuses it: a pod that
    was evicted or never started has no log. A pod of the three containers (#6814) gives the log
    of the container that runs, else of the one that ended it; a pod of the old template has one."""
    try:
        return api.log_tail(name, CONST_ROADMAP_IMPLEMENT_JOB_LOG_LINES)
    except ClusterJobError:
        return ""


def _storage_limit_eviction(pods: Sequence[JobPodSnapshot]) -> bool:
    """Whether the kubelet evicted a pod over its own storage limit (#7078). A new run fills the
    same volume, so such an eviction is no free eviction. The classifier reads the pod reason and
    the pod message, as it does for an implement pod."""
    return any(
        classify_failure(FailureEvidence(pod_reason=pod.end.reason, pod_message=pod.end.message))
        is FailureClass.LIMIT_REACHED
        for pod in pods
    )


def _failure_of(
    api: ClusterJobs,
    job: ClusterJob | None,
    end: StageJobEnd,
    evictions: Evictions,
    pods: Sequence[JobPodSnapshot] = (),
) -> FailureClass | None:
    """The class of the failure that `end` is, or None for an end that is no failure. A
    `deadline` end of a pod that has no log is `ci_infra`: the pod never ran. An eviction over the
    storage limit of the pod is `limit_reached`. Another eviction is free up to
    `CONST_ROADMAP_STAGE_FREE_EVICTIONS`, then `ci_infra`."""
    if end is StageJobEnd.EVICTED:
        if _storage_limit_eviction(pods):
            return FailureClass.LIMIT_REACHED
        free = evictions.count <= CONST_ROADMAP_STAGE_FREE_EVICTIONS
        return None if free else FailureClass.CI_INFRA
    if end is StageJobEnd.DEADLINE:
        ran = job is not None and _log_tail(api, job.name).strip()
        return FailureClass.TIMEOUT if ran else FailureClass.CI_INFRA
    if end is StageJobEnd.FAILED and job is not None:
        code = _EXIT_CODE.search(job.message)
        evidence = FailureEvidence(
            text=_log_tail(api, job.name), exit_status=int(code.group(1)) if code else None
        )
        return classify_failure(evidence)
    return None


def _stage_end_for_class(cls: str) -> StageJobEnd:
    """Map a poll recovery class name to its `StageJobEnd` category."""
    if cls in {"gone", "evicted"}:
        return StageJobEnd.EVICTED
    if cls == "deadline":
        return StageJobEnd.DEADLINE
    if cls == "succeeded":
        return StageJobEnd.SUCCEEDED
    return StageJobEnd.FAILED


def recover_stage_checkout(
    store: RoadmapStore,
    api: ClusterJobs,
    *,
    repo: str,
    item: Item,
    unit: str,
    cls: str,
    job_obj: ClusterJob | None,
    now: datetime,
    pods: Sequence[JobPodSnapshot] = (),
) -> str | None:
    """Apply stage failure/eviction accounting and check in a stale `stage.job` (#4559, #5524).
    `pods` is the snapshot of the pods of the Job, which holds the end of an evicted pod (#7078)."""
    if job_obj is not None and job_obj.labels.get(ITEM_LABEL) != str(item.number):
        return None
    end = _stage_end_for_class(cls)
    evictions = _evictions(item)
    failure = FailureClass.OOM if cls == "oom" else _failure_of(api, job_obj, end, evictions, pods)
    marks: dict[StageRecordKey, str | None] = {}
    if end is StageJobEnd.EVICTED and failure is None:
        marks[StageRecordKey.EVICTIONS] = evictions.record
    written = check_in(
        store,
        item.number,
        repo=repo,
        job=unit,
        result=cls,
        now=now,
        failure=failure,
        marks=marks,
        log_line=not (job_obj is not None and LINE_PREFIX in _log_tail(api, job_obj.name)),
    )
    if written is None:
        return None
    metric_result = (
        StageJobEnd.SUCCEEDED.value if written.result == StageJobEnd.SUCCEEDED.value else end.value
    )
    _count(repo, metric_result, written.failure)
    return written.result


def _of_repo(job: ClusterJob, ref: RepoRef) -> bool:
    """Whether stage Job `job` works on an item of `ref`, by its owner and repository labels."""
    labels = job.labels
    return labels.get(OWNER_LABEL) == ref.owner_label and labels.get(REPO_LABEL) == ref.repo_label


def _busy(running: Iterable[ClusterJob]) -> dict[int, str]:
    """The running stage Job of each item, by the item label of the Job."""
    return {
        int(text): job.name
        for job in running
        if (text := job.labels.get(ITEM_LABEL, "")).isdecimal()
    }


def stage_deadline(cronjob: dict[str, Any], now: datetime) -> datetime:
    """The time at which a stage Job that starts at `now` ends: the `activeDeadlineSeconds` of
    CronJob `roadmap-stage` after `now`, in UTC. Raises ClusterJobError when the CronJob has no
    valid `activeDeadlineSeconds`, so a template change that drops it is an error that the caller
    handles, not a KeyError (#9493)."""
    path = "spec.jobTemplate.spec.activeDeadlineSeconds"
    try:
        seconds = int(cronjob["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"])
    except (KeyError, TypeError, ValueError) as error:
        raise ClusterJobError(
            MESSAGES.k8s.job_cronjob_field_missing.format(cronjob=STAGE_TEMPLATE.cronjob, path=path)
        ) from error
    return (now + timedelta(seconds=seconds)).astimezone(UTC)


def stage_job_call(
    repo: str, number: int, *, name: str, deadline: datetime, branch: str, source: Path | str
) -> tuple[list[str], dict[str, Any]]:
    """The args and the keyword arguments of `ClusterJobs.create` for the stage Job `name` of
    item `number` of `repo`: the command of the Job, its template, the env, the labels and the
    annotations. Pure: `_submit` and the probe of the Job creates both create the Job from it
    (#9493)."""
    ref = RepoRef(repo)
    args = ["roadmap", "stage", "--repo", repo, "--job-item", str(number), "--confirm"]
    options: dict[str, Any] = {
        "template": STAGE_TEMPLATE,
        "env": stage_job_env(ref, name, deadline),
        "labels": stage_job_labels(ref, number),
        "annotations": stage_job_annotations(branch, str(source)),
        "name": name,
    }
    return args, options


def _submit(
    store: RoadmapStore,
    api: ClusterJobs,
    repo: str,
    target: StageTarget,
    name: str,
    cronjob: dict[str, Any],
    now: datetime,
    source: Path,
) -> str | None:
    """Check the item of `target` out for the Job `name`, then create the Job. The check-out comes first: a
    round that dies between the two leaves a check-out of a Job that does not exist, which the
    next round recovers as `evicted`. `created`, `existed` for a create that got 409, or None, with
    nothing written, when an agent or a person claimed the item since the read."""
    item = target.item
    ref = RepoRef(repo)
    deadline = stage_deadline(cronjob, now)
    marks = {
        StageRecordKey.JOB: name,
        StageRecordKey.JOB_AT: now.astimezone(UTC).isoformat(),
        StageRecordKey.JOB_DEADLINE: deadline.isoformat(),
    }
    if not service_claim(store, item.number, marks):
        return None
    try:
        args, options = stage_job_call(
            repo, item.number, name=name, deadline=deadline, branch=target.branch, source=source
        )
        with refusal_noted(ServiceRow.STAGE, ref):
            api.create(args, cronjob=cronjob, **options)
    except ClusterJobExistsError:
        return "existed"
    except ClusterJobError:
        service_release(store, item.number, dict.fromkeys(_CHECK_OUT))
        # The API refused the create, as a policy does: a fault of the configuration, not a cut
        # of the infrastructure. The attempt has no Job, so no check-in writes its line (#9575).
        log_job_result(
            RoadmapJob.STAGE,
            repo,
            item.number,
            StageResult.FAILED.value,
            failure=FailureClass.REFUSED_TOOL,
            effort=item_effort(item),
            unit=name,
        )
        raise
    return "created"


def run_stage_round(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path | str,
    jobs: ClusterJobs | None = None,
    now: datetime | None = None,
) -> StageSubmitResult:
    """One round of the `stage` row, as the module says, in the clone `source` of `repo`.

    Raises ClusterJobError when the Kubernetes API refuses a call or CronJob `roadmap-stage` is
    missing. Raises RoadmapStageError before any request when `repo` is empty: each counter of
    the round has the label `repo`.
    """
    if not repo:
        raise RoadmapStageError(MESSAGES.roadmap.stage_round_no_repo)
    api = jobs or ClusterJobs()
    at = now or datetime.now(UTC)
    ref = RepoRef(repo)
    listed = api.list_jobs(stage_jobs_selector())
    held = {job.name: job for job in listed if _of_repo(job, ref)}
    recovered: tuple[Recovered, ...] = ()
    deleted: list[str] = []
    running = [job for job in held.values() if job.state is JobState.RUNNING]
    elsewhere = sum(1 for job in listed if job.state is JobState.RUNNING and job.name not in held)
    stage_slots = max(load_settings().roadmap.stage.jobs - len(running) - elsewhere, 0)
    slots = min(stage_slots, model_slots(api).for_new) if stage_slots else 0
    read = read_stage_round(
        store,
        repo=repo,
        source=Path(source),
        filters=parse_filters(()),
        limit=slots,
        now=at,
        busy=_busy(running),
        cleanup=False,
    )
    writer = StageWriter(store, source, now=at)
    writer.begin(read.plan, {target.item.number for target in read.selected})
    created: list[str] = []
    existed: list[str] = []
    cronjob = api.cronjob(STAGE_TEMPLATE) if read.selected else {}
    for target in read.selected:
        name = job_name_of(repo, target.item)
        old = held.get(name)
        try:
            if old is not None and old.state is not JobState.RUNNING and name not in deleted:
                api.delete_job(name)
                deleted.append(name)
            result = _submit(store, api, repo, target, name, cronjob, at, Path(source))
        except GitHubNotAnIssueError as gone:
            gone.require_issue(target.item.number)
            continue
        if result is not None:
            _count(repo, result)
            (created if result == "created" else existed).append(name)
    applied = writer.applied()
    emit_stage_results(read.plan, applied, repo=repo)
    for failure in (*read.plan.failed, *applied.failed):
        log_failed_item(repo, failure.number, failure.step.value, failure.failure_class.value)
    swept = sync_statuses(store, repo=repo, planned=read.planned).failed
    return StageSubmitResult(
        read.plan,
        recovered=recovered,
        created=tuple(created),
        existed=tuple(existed),
        deleted=tuple(deleted),
        running=elsewhere + len(running) + len(created) + len(existed),
        status_failed=tuple(swept),
    )


__all__ = [
    "Evictions",
    "Recovered",
    "StageSubmitResult",
    "job_name_of",
    "recover_stage_checkout",
    "run_stage_round",
    "stage_deadline",
    "stage_job_call",
]
