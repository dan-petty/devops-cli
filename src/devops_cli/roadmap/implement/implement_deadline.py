"""The deadline of a runner Job follows its progress (#3063).

The runner Job starts with a short deadline, `roadmap.implement.deadline_extension_seconds`. The
Service moves it in each round of the `implement` row, for each Job that it made and that has not
ended. The runner pod has no Kubernetes token, so it cannot move its own deadline.

**Progress.** The runner writes one line to the Job log for each tool call, and a Job that waits
writes none. The Service reads the last `CONST_ROADMAP_IMPLEMENT_DEADLINE_LOG_LINES` lines and
compares their digest with the digest it kept on the Job. A digest that differs is progress. An
empty log, or a log that the API refuses, is no signal.

**Extension.** On progress the deadline becomes the seconds since the Job started plus the
extension step, cut to the ceiling `roadmap.implement.deadline_ceiling_seconds`. It never goes
down on progress. The extension is also the limit of a Service that is down: the Job ends at most
one extension after the last progress that the Service saw.

**Stall.** A log that stayed the same for `roadmap.implement.deadline_stall_seconds` is a stall,
counted for a Workflow from no earlier than the start of its newest Pod node.
The Service sets the deadline to the seconds since the Job started, so the Job controller ends the
Job by its deadline at once. It marks the Job, and the report of the Job says so.

**State.** The state is on the Job, as annotations: the digest, the time (epoch seconds) of the
last progress that the Service saw, and the seconds of silence at a stall. A Job without the
second annotation is not a Job of the Service, such as a Job that `devops k8s run-job` makes, and
it keeps its deadline. A restart of the Service loses nothing.

**Unschedulable.** A Workflow whose pod has had the condition `PodScheduled=False` with the reason
`Unschedulable` for more than `CONST_ROADMAP_IMPLEMENT_UNSCHEDULABLE_SECONDS` ends as for a stall:
the pod holds the slot of the lane `implement` and writes no log. The report counts the run like a
stall, so a new attempt follows (#10615). The Workflow also gets the annotation `unschedulable`, so
the report gives the run the class `unschedulable`, not `timeout` (#10639). A Workflow that waits
for a slot of the semaphore `implement` has no pod, so this rule does not end it (#11248).

**Wait for the memory of another job.** The volume of a Workflow is on one node, the node of its
earlier pods. While that node holds a live pod of a stage, a fix-checks or another implement unit,
an unschedulable pod can start when that unit ends. The first pod of a Workflow has no node yet, so
it can start when such a unit ends on any node: two implement Workflows run at one time, and the
first pod of one can wait for the other (#11536). So each round counts the wait as progress, and
the limit above counts from the last such round (#11248). After the stall time, a wait is no
progress any more. So a pod that can never start ends too, and `continuations_per_item` bounds the
tries.

**Refused patch.** ValidatingAdmissionPolicy `roadmap-service-workflows` names each annotation of
this module. When the API refuses the patch of one Job, the Service logs a warning with the item
and goes on with the next Job. The next round tries the patch again (#11248).

Each change of the deadline is a span `implement.deadline` and a log line.
"""

from __future__ import annotations

import hashlib
import logging
import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS,
    CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS_AT,
    CONST_ROADMAP_IMPLEMENT_ANNOTATION_STALLED,
    CONST_ROADMAP_IMPLEMENT_ANNOTATION_UNSCHEDULABLE,
    CONST_ROADMAP_IMPLEMENT_DEADLINE_LOG_LINES,
    CONST_ROADMAP_IMPLEMENT_UNSCHEDULABLE_SECONDS,
)
from devops_cli.config.settings import RoadmapImplementConfig, load_settings
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.k8s.cluster_job import ITEM_LABEL
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
from devops_cli.lang import MESSAGES
from devops_cli.telemetry.tracer import get_tracer

logger = logging.getLogger(__name__)

REASON_PROGRESS = "progress"
REASON_CEILING = "progress, ceiling"
REASON_STALL = "stall"
REASON_UNSCHEDULABLE = "unschedulable"


@dataclass(frozen=True)
class DeadlineChange:
    """A deadline that the Service moved: the Job, the deadline before and after, in seconds, and
    why."""

    job: str
    previous: int
    seconds: int
    reason: str


def is_managed(job: ClusterJob) -> bool:
    """Whether the Service made the Job: it carries the time of its last seen progress."""
    return CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS_AT in job.annotations


def _digest(api: ClusterJobs, job: ClusterJob) -> str:
    """The digest of the tail of the log of Job or Workflow `job`, or empty when the log is empty
    or the API refuses it: a pod that has not started has no log, and that is no progress."""
    try:
        tail = api.log_tail(
            job.name, CONST_ROADMAP_IMPLEMENT_DEADLINE_LOG_LINES, workflow=job.workflow
        )
    except ClusterJobError:
        return ""
    return hashlib.sha256(tail.encode("utf-8")).hexdigest() if tail.strip() else ""


def _epoch(text: str | None, default: float) -> float:
    """The seconds in annotation `text`, or `default` when it holds none: an annotation that a
    person changed restarts the clock of the stall and does not stop the round."""
    try:
        return float(text) if text is not None else default
    except ValueError:
        return default


def _record(change: DeadlineChange, silence: int | None = None) -> None:
    """Write the span and the log line of a change of the deadline."""
    with get_tracer().span(
        "implement.deadline",
        attributes={
            "job": change.job,
            "deadline.previous_seconds": change.previous,
            "deadline.seconds": change.seconds,
            "reason": change.reason,
        },
    ):
        texts = MESSAGES.roadmap
        if silence is None:
            logger.info(
                texts.implement_deadline_extended.format(
                    job=change.job,
                    previous=change.previous,
                    seconds=change.seconds,
                    reason=change.reason,
                )
            )
        else:
            text = (
                texts.implement_deadline_unschedulable
                if change.reason == REASON_UNSCHEDULABLE
                else texts.implement_deadline_stalled
            )
            logger.info(text.format(job=change.job, silence=silence, seconds=change.seconds))


def _progress(
    api: ClusterJobs,
    job: ClusterJob,
    deadline: int,
    elapsed: int,
    digest: str,
    now: float,
    limits: RoadmapImplementConfig,
) -> DeadlineChange | None:
    """Keep the digest and the time of the progress on the Job or Workflow, and move the deadline
    ahead of the work. Return the change, or None when the deadline stays."""
    target = elapsed + limits.deadline_extension_seconds
    wanted = max(deadline, min(limits.deadline_ceiling_seconds, target))
    marks = {
        CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS: digest,
        CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS_AT: str(int(now)),
    }
    patch_deadline = wanted if (wanted != deadline or job.deadline is None) else None
    if job.workflow:
        api.patch_workflow(job.name, deadline=patch_deadline, annotations=marks)
    else:
        api.patch_job(job.name, deadline=patch_deadline, annotations=marks)
    if wanted == deadline and job.deadline is not None:
        return None
    reason = REASON_CEILING if target > limits.deadline_ceiling_seconds else REASON_PROGRESS
    return DeadlineChange(job.name, deadline, wanted, reason)


def _stall(
    api: ClusterJobs,
    job: ClusterJob,
    deadline: int,
    elapsed: int,
    silence: int,
    reason: str = REASON_STALL,
) -> DeadlineChange:
    """End a stalled Job by setting its deadline to elapsed seconds, or terminate a stalled
    Workflow with `spec.shutdown: Terminate` (#3105), and mark the unit with silence seconds."""
    ended = min(deadline, elapsed)
    marks = {CONST_ROADMAP_IMPLEMENT_ANNOTATION_STALLED: str(silence)}
    if reason == REASON_UNSCHEDULABLE:
        marks[CONST_ROADMAP_IMPLEMENT_ANNOTATION_UNSCHEDULABLE] = "true"
    if job.workflow:
        api.patch_workflow(job.name, shutdown="Terminate", annotations=marks)
    else:
        api.patch_job(job.name, deadline=ended, annotations=marks)
    return DeadlineChange(job.name, deadline, ended, reason)


def _unschedulable_for(api: ClusterJobs, job: ClusterJob, moment: float) -> tuple[int, bool]:
    """The seconds that a pod of Workflow `job` has been unschedulable, and whether it is beside
    another roadmap job: a large pod of one is on the node that holds the volume of the Workflow,
    which is the node of its earlier pods (#11248). The first pod can go to any node, so a large pod
    on any node counts for it (#11536). 0 when no pod is unschedulable, or when the API refuses a
    read: the stall still ends a Workflow that this read cannot judge."""
    try:
        pods = api.job_pods(job.name, workflow=True)
        since = [p.unschedulable_since for p in pods if p.unschedulable_since is not None]
        if not since:
            return 0, False
        own, busy = {p.node for p in pods if p.node}, api.large_model_pod_nodes()
        beside_job = bool(busy & own if own else busy)
    except ClusterJobError:
        return 0, False
    return int(moment - min(since).timestamp()), beside_job


def _watch(
    api: ClusterJobs, job: ClusterJob, deadline: int, started: datetime, moment: float
) -> DeadlineChange | None:
    """Read the log of one Job or Workflow and extend its deadline, end it, or leave it. The
    silence of a Workflow counts from the later of its last progress and the start of its newest
    Pod node: a Workflow that waited for its mutex or semaphore wrote no log then (#10051). A wait
    for the memory of another roadmap job counts as progress, up to the stall time (#11248)."""
    limits = load_settings().roadmap.implement
    elapsed = max(1, math.ceil(moment - started.timestamp()))
    seen = job.annotations.get(CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS, "")
    last = _epoch(job.annotations.get(CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS_AT), moment)
    if job.pod_started is not None:
        last = max(last, job.pod_started.timestamp())
    silence = int(moment - last)
    waited, beside_job = _unschedulable_for(api, job, moment) if job.workflow else (0, False)
    waits = beside_job and waited < limits.deadline_stall_seconds
    if not waits and min(waited, silence) > CONST_ROADMAP_IMPLEMENT_UNSCHEDULABLE_SECONDS:
        ended = _stall(api, job, deadline, elapsed, waited, REASON_UNSCHEDULABLE)
        _record(ended, waited)
        return ended
    digest = _digest(api, job)
    if waits or (digest and digest != seen):
        change = _progress(api, job, deadline, elapsed, digest or seen, moment, limits)
        if change is not None:
            _record(change)
        return change
    if silence >= limits.deadline_stall_seconds:
        change = _stall(api, job, deadline, elapsed, silence)
        _record(change, silence)
        return change
    return None


def manage_deadlines(
    api: ClusterJobs, jobs: Iterable[ClusterJob], *, now: datetime | None = None
) -> tuple[DeadlineChange, ...]:
    """Move the deadline of each Job or Workflow of `jobs` that the Service made and that has not
    ended and has a start time: extend it on progress, or end it when its log stayed the same for
    the stall time. A Workflow with no Pod node, such as one queued on its item mutex, is left
    alone (#3105). A `Pending` step pod writes no log, so it stalls too (#10051). Return the
    changes of the deadline.

    A patch that the API refuses is a warning that names the item, and the other Jobs still get
    their patch. An error here would count as a failed round of the row, and the row stops for each
    item of the repository after `service.max_failed_rounds` of them (#11248).
    """
    moment = (now or datetime.now(UTC)).timestamp()
    default_deadline = load_settings().roadmap.implement.deadline_extension_seconds
    changes: list[DeadlineChange] = []
    for job in jobs:
        if job.workflow and not job.has_pod:
            continue
        effective_deadline = (
            job.deadline
            if job.deadline is not None
            else (default_deadline if job.workflow else None)
        )
        if (
            job.state is not JobState.RUNNING
            or not is_managed(job)
            or CONST_ROADMAP_IMPLEMENT_ANNOTATION_STALLED in job.annotations
            or job.started is None
            or effective_deadline is None
        ):
            continue
        try:
            change = _watch(api, job, effective_deadline, job.started, moment)
        except ClusterJobError as error:
            logger.warning(
                MESSAGES.roadmap.implement_deadline_refused.format(
                    job=job.name, number=job.labels.get(ITEM_LABEL, "?"), error=error
                )
            )
            continue
        if change is not None:
            changes.append(change)
    return tuple(changes)


__all__ = ["DeadlineChange", "is_managed", "manage_deadlines"]
