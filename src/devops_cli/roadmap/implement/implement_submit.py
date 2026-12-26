"""The Service's submission of the implement Job (#2667).

The Service never runs a step: its image holds no dev tool, and the step needs CPU, memory and an
hour. A round of its `implement` row asks the Kubernetes API for the runner Jobs of the repository,
in three moves.

**Report.** An item whose record holds `implement.job` and no `implement.job_state` has a Job
that no round reported. The round reports the Job of each such open item, and of each such closed
item whose Job the cluster still holds, because the pull request of a Job can merge and close its
item before the round (#4703). A closed item is no stop. When the Job has ended, the round
records `implement.job_state` as `succeeded` or `failed`. It comments the state and the tail of
the log of its pod on the item only when the runner left no result: the finished or stop comment
of a runner is the report of its run, once (#6194). A Job that no longer exists is recorded as
`gone`, with a comment. A runner writes `implement.result` as the last mark
of its end (#4071); a Job with the result `drafted` or `yielded` ended on purpose and
causes no stop. A Job with no result that leaves its item In Progress, or Ready and
not stopped, is a stop that the runner could not write, such as a pod killed for its memory: the
round sets the item to Blocked and records `implement.stopped` as `job`, or the next round would
create the same Job again. A clear rule of the Service takes the item out of Blocked
(`stop_clear.py`), as it does for the stop of the job.

**Left out** (#8001). A Job judges its item again at its start, with the rules of the round. When
its own selection leaves the item out, it runs no step and records `implement.result` as
`skipped`. The report of that Job counts no attempt: it writes no stop, no comment and no result
line, spends no continuation, and sets an item that is In Progress back to Planned or Ready, so a
later round can take it. `implement.skips` counts such Jobs of an item in a row. After
`CONST_ROADMAP_IMPLEMENT_FREE_SKIPS` of them, the next one is a stop as above: the round and the
Job then do not agree, and each new Job would end the same way.

**Deadline.** A Job that has not ended gets a deadline that follows its progress: the Service
extends it while the log of the Job changes, and ends a Job whose log stays the same for the stall
time (`implement_deadline.py`, #3063).

**Wait.** A Job of the repository that has not ended blocks the round, whether or not an item
records it, and a person's `devops roadmap implement --item` starts such a Job too (#2913). The API
is the lock, so a restart of the Service loses nothing. The lock is best effort: the round lists
the Jobs again just before it creates one, but a Job that starts between that list and the create
is not seen. A hard lock needs an object on the server, such as a Lease. The round also waits when
the model Jobs of the cluster leave no place for a new Job (`job_launcher.model_slots`, #5027): a
fix-checks Job that waits suspended holds its place, so the fix goes first.

**Submit.** Else the round plans the Staged and Planned items that the default filter names. The
walk over the items can take minutes, and in that time the row `watch` can mark a plan ready or a
stage Job can check an item out. So the round judges each selected item again right before its
create, and creates no Job for an item that this judge leaves out (#8001). It
creates one Job for the first of the rest, from CronJob `devops-cli-runner` through the launcher seam
(`job_launcher.launch`), with the item's arguments and a token for the one repository
(`service.github_app.token_repository`). The record
of the item then names the Job. The Job has the CPU and the memory of the row of the size table,
each limit equal to its request (`implement_size.py`, #3193, #7422, #8213).

**Clear.** After the report, the round clears the stop of each item that the Service set Blocked
when a person asked for a retry, when the stop is `job` and a continuation is left (#3721), or when
the watch row stopped the item at its plan pull request and the plan merged (`stop_clear.py`, #2912,
#11339). A cleared item is eligible in the same round, so the plan below can take it.
`implement.job_digest` is the digest in the template at the time of the create, recorded with
the Job.

**Hold** (#11389). A Job that ends with an error line of the CLI and records no result and no token
failed at its start, with the class `job_start_failed`. It is no stop and no attempt of its item
while the item has a continuation left. After 3 such Jobs of the repository in a row the lane is
held (`consecutive_failures.py`), and the round creates no Job. A new runner image, or 1 hour after
the last stop, lets one test Job run at a time. A Job that recorded tokens ends the hold. The limit
of the parallel Jobs is the one place that reads the hold (`_lane_limit`).

**Failure class** (#3065). Each Job that left a stop is counted once, in the counter
`devops_cli_service_implement_failures_total` by `class` and `repo`, when the round reports it. The
counter `devops_cli_service_implement_jobs_total` counts the same Job once with the `result`
`stopped` for a stop that a runner wrote and exited 0 with (#4703), `evicted` for a pod that the
kubelet evicted, and `failed` for another Job that left a class (#10639). The runner
records the class of its own stop in `implement.failure`. A Job that left the item without a result
has only its log, so the round classifies that log (`failure.py`), records the class with the stop,
and names the class and the action left in its comment. A Job that failed with no result on an item
that the round does not stop, such as an item that closed during the run, gets its class the same
way: the round counts the class and writes it on the result line, and records no stop (#8176). The
runner pod is not scraped, so the Service counts.

**Status.** After it reports the Jobs, and again after it creates one, the round sets the Status
label of each item from the record and the plans on the default branch (`status_sync.py`, #2920):
Planned once the plan is merged, and In Progress as soon as the record names a Job. The round reads
the plans once, for the sweep and for the plan. A sweep that fails for an item does not stop the
round: the failures come back in `SubmitResult.status_failed` for the row to raise.

**Effort** (#11289). Intake and split give an effort to each item that they place, but the incident
step files its item with no effort, and the effort passes then never take it. So the round gives
each planned bug item with no effort the effort of the size of its plan (`missing_effort`), before
it waits for a Job and before it plans. An effort that the item holds stays. A write that fails
comes back in `SubmitResult.status_failed` too.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Final

from pydantic import ValidationError

from devops_cli.config.constants import (
    CONST_K8S_REASON_EVICTED,
    CONST_ROADMAP_IMPLEMENT_ANNOTATION_STALLED,
    CONST_ROADMAP_IMPLEMENT_ANNOTATION_UNSCHEDULABLE,
    CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
    CONST_ROADMAP_IMPLEMENT_FREE_SKIPS,
    CONST_ROADMAP_IMPLEMENT_JOB_LABEL,
    CONST_ROADMAP_IMPLEMENT_JOB_LOG_LINES,
    CONST_ROADMAP_IMPLEMENT_JOB_STEP,
    CONST_ROADMAP_IMPLEMENT_LOG_CHARS,
    CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS,
    CONST_ROADMAP_STATUS_IN_PROGRESS,
    CONST_ROADMAP_STATUS_PLANNED,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions.git import (
    GitHubNotAnIssueError,
    GitHubRateLimitError,
    GitOperationError,
)
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.exceptions.roadmap import RoadmapImplementError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.catalog import CatalogServiceEntry
from devops_cli.k8s.cluster_job import (
    ITEM_LABEL,
    RUNNER_TEMPLATE,
    implement_workflow,
    repository_label,
    runner_job_name,
)
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState, PodEnd
from devops_cli.lang import ERRORS, MESSAGES
from devops_cli.roadmap.checkout import CheckoutJob, attempt_count, current_attempt, next_attempt
from devops_cli.roadmap.claim import claimed_by, service_claim, service_release
from devops_cli.roadmap.error_budget import (
    ERROR_BUDGET_READ_ERRORS,
    SloBudgetState,
    evaluate_error_budget_hold,
    load_service_catalog,
    read_slo_budgets,
)
from devops_cli.roadmap.failure import (
    FailureClass,
    FailureEvidence,
    classify_failure,
    failure_lines,
)
from devops_cli.roadmap.fence import code_fence
from devops_cli.roadmap.implement.consecutive_failures import (
    get_consecutive_failures,
    hold_refuses,
)
from devops_cli.roadmap.implement.implement import (
    GIT_OPERATION,
    ImplementTarget,
    parse_implement_filters,
    plan_implement,
)
from devops_cli.roadmap.implement.implement_deadline import manage_deadlines
from devops_cli.roadmap.implement.implement_parallel import change_files, conflicts
from devops_cli.roadmap.implement.memory_fit import require_fit
from devops_cli.roadmap.job_launcher import (
    is_service_poll_paused,
    model_slots,
    refusal_noted,
)
from devops_cli.roadmap.job_result import (
    SUCCESS_RESULTS,
    JobBrain,
    RoadmapJob,
    item_effort,
    job_brain,
    log_job_line,
    log_job_result,
    stop_names,
)
from devops_cli.roadmap.pause import format_utc_iso
from devops_cli.roadmap.plan_read import tasks_at, tree_files
from devops_cli.roadmap.planned import PlannedChanges, read_planned_changes
from devops_cli.roadmap.round_log import log_implement_attempt
from devops_cli.roadmap.run_record import workflow_start_recorder
from devops_cli.roadmap.stage.stage import StageFailure, write_each
from devops_cli.roadmap.stage.stage_size import item_class_of, missing_effort, recorded_bucket
from devops_cli.roadmap.status_sync import (
    StatusFacts,
    clear_closed_issues,
    plan_merged,
    sync_statuses,
    write_status,
)
from devops_cli.roadmap.stop_clear import ClearLimits, clear_stops, next_continuation
from devops_cli.roadmap.stores.store import (
    CommentJob,
    CommentKind,
    CommentTarget,
    GitHubState,
    ImplementRecordKey,
    ImplementResult,
    Item,
    ItemField,
    JobComment,
    RoadmapStore,
    StageRecordKey,
)
from devops_cli.security.sanitizer import mask_secrets
from devops_cli.telemetry.instruments import (
    SERVICE_IMPLEMENT_FAILURES_TOTAL,
    SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP,
    SERVICE_IMPLEMENT_JOBS_TOTAL,
    SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL,
    SERVICE_IMPLEMENT_TOKENS_TOTAL,
    emit,
    emit_primed,
)

logger = logging.getLogger(__name__)

_GONE = "gone"
IMPLEMENT_RESULT_EVICTED = "evicted"
# The results of a run that ended on purpose and is no stop.
_ENDS_WITHOUT_STOP = frozenset({ImplementResult.DRAFTED.value, ImplementResult.YIELDED.value})
# The exit status of a Job that the Job controller ended for its active deadline (SIGTERM).
_DEADLINE_EXIT_STATUS = 143


@dataclass(frozen=True)
class SubmitResult:
    """What a round did: the Jobs it reported, whether a running Job held it, the Job it created,
    and the item it left because an agent or a person claimed it after the plan (#2910), and the
    items whose Status or effort it could not set, and the items whose stop it cleared (#2912).
    `effort` and `fallback` name the effort pass that selected the item (#3385)."""

    reported: tuple[str, ...] = ()
    waiting: bool = False
    created: tuple[str, ...] = ()
    left: int | None = None
    status_failed: tuple[StageFailure, ...] = ()
    cleared: tuple[int, ...] = ()
    effort: str = ""
    fallback: bool = False


def _record(item: Item, key: ImplementRecordKey) -> str | None:
    return item.job_record.get(key)


def _spend_tokens(item: Item) -> int:
    """The input and output tokens in `implement.spend`. A spend that is absent or cannot be read
    holds no tokens."""
    try:
        data = json.loads(_record(item, ImplementRecordKey.SPEND) or "{}")
        if isinstance(data, dict):
            return max(int(data.get("input_tokens", 0)) + int(data.get("output_tokens", 0)), 0)
    except json.JSONDecodeError, ValueError, TypeError:
        pass
    return 0


def _counted_tokens(item: Item) -> int:
    """The tokens of the spend that the token counter holds: `implement.spend_counted`, or none."""
    try:
        return max(int(_record(item, ImplementRecordKey.SPEND_COUNTED) or 0), 0)
    except ValueError:
        return 0


def _new_tokens(item: Item) -> int:
    """The tokens that the Job added to the record. The spend is the sum of all Jobs, so only the
    part after the count is new. A spend below the count means the record started again: the whole
    spend is new (#4200)."""
    spend, counted = _spend_tokens(item), _counted_tokens(item)
    return spend - counted if spend >= counted else spend


def _unreported(store: RoadmapStore, held: Mapping[str, ClusterJob]) -> list[tuple[Item, str]]:
    """The items that record a Job and no state of it, with the Job's name: each open item, and
    each closed item whose Job the cluster still holds. An item closes before the report when the
    pull request of its Job merges first (#4703). A closed item whose Job is gone is not reported,
    so a closed item of an earlier version is not counted again."""
    return [
        (item, name)
        for item in store.items()
        if (name := _record(item, ImplementRecordKey.JOB))
        and not _record(item, ImplementRecordKey.JOB_STATE)
        and (item.state is GitHubState.OPEN or name in held)
    ]


def _settles_as_stop(item: Item) -> bool:
    """Whether an item that a Job ended is a stop that nobody wrote: it is In Progress, or Ready or
    Planned and not stopped. Any other Status, In Review and Done included, is the Job's own
    result. An item that an agent or a person claimed is theirs, and the Job ended its run for that
    claim. A Job whose runner wrote a result that is no stop (`drafted` or `yielded`)
    ended its run on purpose, so the Status it left is its own (#4071). A closed item is no stop:
    nothing creates a Job for it again (#4703)."""
    if item.state is not GitHubState.OPEN or claimed_by(item) is not None:
        return False
    if _record(item, ImplementRecordKey.RESULT) in _ENDS_WITHOUT_STOP:
        return False
    stopped = _record(item, ImplementRecordKey.STOPPED)
    return item.status == CONST_ROADMAP_STATUS_IN_PROGRESS or (
        item.status in {CONST_ROADMAP_STATUS_READY, CONST_ROADMAP_STATUS_PLANNED} and not stopped
    )


def _skips(item: Item) -> int:
    """The Jobs of `item` in a row that left it out: `implement.skips`, or none."""
    recorded = _record(item, ImplementRecordKey.SKIPS) or ""
    return int(recorded) if recorded.isdecimal() else 0


def _free_skip(item: Item) -> bool:
    """Whether the Job left its item out and the report counts no attempt (#8001): its runner
    recorded `skipped`, and the item had fewer than `CONST_ROADMAP_IMPLEMENT_FREE_SKIPS` such Jobs
    in a row, or no stop can hold it."""
    return _record(item, ImplementRecordKey.RESULT) == ImplementResult.SKIPPED.value and (
        _skips(item) < CONST_ROADMAP_IMPLEMENT_FREE_SKIPS or not _settles_as_stop(item)
    )


def _fresh(store: RoadmapStore, number: int, *, repo: str = "") -> Item:
    # Fresh read: read live state after a runner Job of another process.
    held = store.item(number, fresh=True)
    if held is None:
        target_repo = repo or getattr(store, "repo", getattr(store, "_repo", ""))
        raise GitHubNotAnIssueError(target_repo, number, operation="roadmap.implement")
    return held


def _recorded_failure(item: Item) -> FailureClass | None:
    """The failure class that the runner recorded with its stop, or None."""
    try:
        return FailureClass(_record(item, ImplementRecordKey.FAILURE) or "")
    except ValueError:
        return None


def _failure_of(
    item: Item,
    log: str,
    *,
    pod: PodEnd,
    stops: bool,
    stalled: bool,
    failed: bool,
    tokens: int,
    unschedulable: bool = False,
) -> FailureClass | None:
    """The class of the failure that a Job left. A stop that the runner wrote has its class on
    record. A Job that left the item without a result has only its log and the status of its pod,
    so the class comes from them (#3065, #3727): the exit status and the reason of the container,
    and the reason and the message of a pod that the kubelet evicted (#5960). A Job that the
    Service ended for a stall went over its deadline, which is the exit status 143 of a Job over
    its active deadline (#3063). A Job that `failed` and left no result gets the class of its end
    also when the report stops nothing, as for an item that closed during the run (#8176). Each
    other Job that the report does not stop has no failure. A Workflow that the Service ended for an
    unschedulable pod gets the class `unschedulable` (#10639). `tokens` are the tokens that the Job
    recorded: a Job with no result, no token and an error line of the CLI failed at its start
    (#11389)."""
    if not stops:
        if _record(item, ImplementRecordKey.STOPPED):
            return _recorded_failure(item)
        if not failed or _record(item, ImplementRecordKey.RESULT):
            return None
    if unschedulable:
        return FailureClass.UNSCHEDULABLE
    evidence = (
        FailureEvidence(text=log, exit_status=_DEADLINE_EXIT_STATUS)
        if stalled
        else FailureEvidence(
            text=log,
            exit_status=pod.exit_status,
            container_reason=pod.container_reason,
            pod_reason=pod.reason,
            pod_message=pod.message,
            result=_record(item, ImplementRecordKey.RESULT) or "",
            tokens=tokens,
        )
    )
    return classify_failure(evidence)


def _start_continuation(item: Item, failure: FailureClass | None) -> int | None:
    """The count of continuations of an item whose Job failed at its start and that the Service
    takes again, or None. After `roadmap.implement.continuations_per_item` of them, the next such
    Job is a stop, so one faulty item cannot hold the lane of its repository without end
    (#11389)."""
    if failure is not FailureClass.JOB_START_FAILED:
        return None
    return next_continuation(item, ClearLimits.from_settings())


def _comment(
    name: str,
    state: str,
    log: str,
    *,
    failure: FailureClass | None,
    stopped: bool,
    digest: str | None,
    stall: str | None = None,
    evicted: str = "",
    continuation: int | None = None,
) -> str:
    texts = MESSAGES.roadmap
    shown = texts.implement_job_report_digest.format(digest=digest) if digest else ""
    if state == _GONE:
        body = texts.implement_job_report_gone.format(
            marker=CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER, name=name, digest=shown
        )
    else:
        excerpt = mask_secrets(log).strip()[-CONST_ROADMAP_IMPLEMENT_LOG_CHARS:]
        quoted = (
            texts.implement_job_report_log.format(fence=code_fence(excerpt), log=excerpt)
            if excerpt
            else texts.implement_job_report_no_log
        )
        body = texts.implement_job_report.format(
            marker=CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
            name=name,
            state=state,
            digest=shown,
            log=quoted,
        )
    if stall:
        body += texts.implement_job_report_stalled.format(seconds=stall)
    if evicted:
        body += texts.implement_job_report_evicted.format(message=evicted)
    if not stopped or failure is None:
        return body
    if continuation is not None:
        return body + texts.implement_job_report_start_failed.format(
            failure_class=failure.value,
            used=continuation,
            limit=ClearLimits.from_settings().continuations,
            stops=CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS,
        )
    return body + texts.implement_job_report_stopped.format(failure=failure_lines(failure))


def _log_of(jobs: ClusterJobs, name: str, *, workflow: bool = False) -> str:
    """The tail of the log of Job or Workflow `name`, or empty when the API refuses it."""
    try:
        return jobs.log_tail(name, CONST_ROADMAP_IMPLEMENT_JOB_LOG_LINES, workflow=workflow)
    except ClusterJobError:
        return ""


def _pod_end_of(jobs: ClusterJobs, name: str, *, workflow: bool = False) -> PodEnd:
    """The end of Job or Workflow `name`'s pod, or an empty end when the API refuses the read."""
    try:
        return jobs.pod_end(name, workflow=workflow)
    except ClusterJobError:
        return PodEnd()


def _report_skip(
    store: RoadmapStore, repo: str, item: Item, name: str, state: str, planned: PlannedChanges
) -> None:
    """Report Job `name`, which left its item out, and count no attempt (#8001). An item that is
    In Progress for that Job alone goes back to the Status that its plan gives. The Status comes
    first, so a write that fails is reported again."""
    in_progress = CONST_ROADMAP_STATUS_IN_PROGRESS
    if (
        _settles_as_stop(item)
        and item.status == in_progress
        and item.job_record.get(ItemField.STATUS) == in_progress
    ):
        write_status(store, item, StatusFacts(plan_merged=plan_merged(item, planned)))
    count = _skips(item) + 1
    service_release(
        store,
        item.number,
        {ImplementRecordKey.JOB_STATE: state, ImplementRecordKey.SKIPS: str(count)},
    )
    log_job_line(
        MESSAGES.roadmap.implement_job_skipped.format(
            name=name, number=item.number, repo=repo, count=count
        )
    )


def _report(
    store: RoadmapStore,
    jobs: ClusterJobs,
    repo: str,
    item: Item,
    name: str,
    ended: ClusterJob | None,
    planned: PlannedChanges,
) -> None:
    """Record the state of the Job of the item, comment on the item what became of a Job that
    left no result, and stop the item when the Job left it eligible. A Job whose runner wrote its
    result, a stop included, gets no comment: the comment of the runner is the report, and the
    record holds the state and the digest (#6194). A Job that is gone gets the comment. The
    comment comes first, so a write that fails is reported again. The item is read again after
    the log, which is a request to the cluster: the runner can write its stop in that time, and a
    stop that it wrote keeps its class (#3476). This narrows the race and does not close it: a stop
    that the runner writes after this read can still be overwritten. A Job that failed at its start
    is no stop and no attempt while its item has a continuation left: the item goes back to the
    Status that its plan gives, and the round writes no result line (#11389)."""
    state = ended.state.value if ended else _GONE
    log = _log_of(jobs, name, workflow=ended.workflow) if ended else ""
    pod = _pod_end_of(jobs, name, workflow=ended.workflow) if ended else PodEnd()
    item = _fresh(store, item.number, repo=repo)
    if _record(item, ImplementRecordKey.JOB_STATE):
        return
    if _free_skip(item):
        _report_skip(store, repo, item, name, state, planned)
        return
    stops = _settles_as_stop(item)
    stall = ended.annotations.get(CONST_ROADMAP_IMPLEMENT_ANNOTATION_STALLED) if ended else None
    stalled = stall is not None
    unschedulable = bool(
        ended and CONST_ROADMAP_IMPLEMENT_ANNOTATION_UNSCHEDULABLE in ended.annotations
    )
    failed = ended is not None and ended.state is JobState.FAILED
    # The release below counts the spend of the record, so the new tokens are read before it.
    new_tokens = _new_tokens(item)
    failure = _failure_of(
        item,
        log,
        pod=pod,
        stops=stops,
        stalled=stalled,
        failed=failed,
        tokens=new_tokens,
        unschedulable=unschedulable,
    )
    continuation = _start_continuation(item, failure)
    digest = _record(item, ImplementRecordKey.JOB_DIGEST)
    if stops or ended is None:
        store.job_comment(
            CommentTarget.issue(item.number),
            JobComment(
                job=CommentJob.IMPLEMENT,
                key=name,
                kind=CommentKind.EVENT,
                body=_comment(
                    name,
                    state,
                    log,
                    failure=failure,
                    stopped=stops,
                    digest=digest,
                    stall=stall,
                    evicted=pod.message if pod.reason == CONST_K8S_REASON_EVICTED else "",
                    continuation=continuation,
                ),
                facts={
                    "kind": "submit_stop",
                    "job": name,
                    "state": state,
                    "failure": failure.value if failure else "",
                },
            ),
        )
    attempt_n = current_attempt(item, CheckoutJob.IMPLEMENT)
    result = _attempt_result(item)
    marks = _release_marks(item, state, result, free=continuation is not None)
    service_release(store, item.number, marks)
    if stops and failure is not None:
        item = _fresh(store, item.number, repo=repo)
        if failure is FailureClass.SPEND_LIMIT and ERRORS.ai.gateway_budget_spend_limit in log:
            write_status(store, item, StatusFacts(plan_merged=plan_merged(item, planned)))
        elif continuation is not None and _settles_as_stop(item):
            write_status(
                store,
                item,
                StatusFacts(plan_merged=plan_merged(item, planned)),
                marks={ImplementRecordKey.CONTINUATIONS: str(continuation)},
            )
        elif _settles_as_stop(item):
            write_status(
                store,
                item,
                StatusFacts(stopped=True),
                marks={
                    ImplementRecordKey.STOPPED: CONST_ROADMAP_IMPLEMENT_JOB_STEP,
                    ImplementRecordKey.FAILURE: failure.value,
                },
            )
        else:
            failure = _failure_of(
                item,
                log,
                pod=pod,
                stops=False,
                stalled=stalled,
                failed=failed,
                tokens=new_tokens,
                unschedulable=unschedulable,
            )
            result = _attempt_result(item)
            if (
                result in SUCCESS_RESULTS[RoadmapJob.IMPLEMENT]
                and ImplementRecordKey.ATTEMPTS not in marks
            ):
                store.set_marks(item, {ImplementRecordKey.ATTEMPTS: "0"})
    _emit_implement_metrics(
        repo,
        item,
        _outcome(state, failure, evicted=pod.reason == CONST_K8S_REASON_EVICTED),
        failure,
        new_tokens,
        digest,
    )
    log_implement_attempt(
        repo,
        item.number,
        state=state,
        failure_class=failure.value if failure else None,
        repair_rounds=_repair_rounds(item),
        tokens=new_tokens,
        digest=digest,
    )
    if continuation is None or failure is not FailureClass.JOB_START_FAILED:
        _report_result_line(repo, item, name, ended, result, failure, new_tokens, attempt_n)


def _release_marks(
    item: Item, state: str, result: str, *, free: bool
) -> dict[ImplementRecordKey, str | None]:
    """Build the marks written by `service_release` at the end of an implement Job. A `free` Job,
    which failed at its start and is no stop, gives back the attempt of its create (#11389)."""
    marks: dict[ImplementRecordKey, str | None] = {ImplementRecordKey.JOB_STATE: state}
    if result in SUCCESS_RESULTS[RoadmapJob.IMPLEMENT]:
        marks[ImplementRecordKey.ATTEMPTS] = "0"
    attempt = current_attempt(item, CheckoutJob.IMPLEMENT)
    if free and attempt is not None:
        marks[ImplementRecordKey.ATTEMPTS] = str(attempt - 1)
    if (spend := _spend_tokens(item)) > 0:
        marks[ImplementRecordKey.SPEND_COUNTED] = str(spend)
    left_out = _record(item, ImplementRecordKey.RESULT) == ImplementResult.SKIPPED.value
    if not left_out and _record(item, ImplementRecordKey.SKIPS) is not None:
        marks[ImplementRecordKey.SKIPS] = None
    return marks


def _report_result_line(
    repo: str,
    item: Item,
    name: str,
    ended: ClusterJob | None,
    result: str,
    failure: FailureClass | None,
    new_tokens: int,
    attempt_n: int | None,
) -> None:
    """Log the `roadmap job result:` line for a reported implement Job."""
    counts = {
        **attempt_count(attempt_n),
        "repair_rounds": _repair_rounds(item),
        "tokens": new_tokens,
        "seconds": _seconds(ended),
    }
    tool_counts, tool_names = _tool_stats(item)
    counts.update(tool_counts)
    names = {**tool_names, **_stop_names(item, result)}
    # The draft of the Job, so the job grade scores the lines of one pull request by it (#6559).
    pull = _record(item, ImplementRecordKey.PR) or ""
    if pull.isdecimal():
        counts["pull"] = int(pull)
    with job_brain(_brain_of(item)):
        log_job_result(
            RoadmapJob.IMPLEMENT,
            repo,
            item.number,
            result,
            failure=failure,
            counts=counts,
            names=names or None,
            effort=item_effort(item),
            unit=name,
        )


def _brain_of(item: Item) -> JobBrain | None:
    """What the run got of the project brain, as `publish` recorded it (#9695); None for a run that
    recorded none and for a text of another form."""
    try:
        return JobBrain.model_validate_json(_record(item, ImplementRecordKey.BRAIN) or "")
    except ValidationError:
        return None


def _attempt_result(item: Item) -> str:
    """The result of the attempt of a Job, as its runner recorded it: `drafted`, `yielded` or
    `stopped`. A Job that recorded no result, such as a pod that the kernel killed, stopped
    (#4845). So did a Job that left its item out and is an attempt, after the free ones (#8001)."""
    recorded = _record(item, ImplementRecordKey.RESULT)
    results = {result.value for result in ImplementResult} - {ImplementResult.SKIPPED.value}
    return recorded if recorded in results else ImplementResult.STOPPED.value


def _seconds(ended: ClusterJob | None) -> int:
    """The seconds from the start of the pod of a Job to its end, or 0 when the API does not hold
    both times, as for a Job that is gone."""
    if ended is None or ended.started is None or ended.ended is None:
        return 0
    return round((ended.ended - ended.started).total_seconds())


_TOOL_INT_FIELDS: Final[tuple[tuple[str, str], ...]] = (
    ("calls", "tool_calls"),
    ("errors", "tool_errors"),
    ("models", "models"),
    ("input_tokens_p50", "input_tokens_p50"),
    ("input_tokens_max", "input_tokens_max"),
    ("cost_usd_micros", "cost_usd_micros"),
)
_TOOL_STR_FIELDS: Final[tuple[tuple[str, str], ...]] = (
    ("top", "tool_error_top"),
    ("class", "tool_error_class"),
    ("model", "model"),
    ("route", "route"),
)


def _tool_stats(item: Item) -> tuple[dict[str, int], dict[str, str]]:
    """Read tool call/error and model/token summary marks written by the implement runner (#5176, #5179)."""
    raw = _record(item, ImplementRecordKey.TOOLS)
    if not raw:
        return {}, {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}, {}
    if not isinstance(data, dict):
        return {}, {}
    counts = {
        dst: max(val, 0)
        for src, dst in _TOOL_INT_FIELDS
        if isinstance(val := data.get(src), int) and not isinstance(val, bool)
    }
    names = {
        dst: val for src, dst in _TOOL_STR_FIELDS if isinstance(val := data.get(src), str) and val
    }
    return counts, names


def _stop_names(item: Item, result: str) -> dict[str, str]:
    """The `step` and `error` names of a `stopped` result line, as the runner recorded them, or
    `none` for a stop that it did not record (#9275). Another result names neither."""
    if result != ImplementResult.STOPPED.value:
        return {}
    return stop_names(
        _record(item, ImplementRecordKey.STOP_STEP), _record(item, ImplementRecordKey.STOP_ERROR)
    )


def _repair_rounds(item: Item) -> int:
    """The repair rounds that the record of `item` holds, or 0 when it holds no number."""
    recorded = _record(item, ImplementRecordKey.REPAIR_ROUNDS) or ""
    return int(recorded) if recorded.isdigit() else 0


def _outcome(state: str, failure: FailureClass | None, *, evicted: bool = False) -> str:
    """The result of an attempt: the state of its Job when it left no failure class, `evicted`
    for a pod that the kubelet evicted, `stopped` for a stop that a runner wrote before it exited 0
    (the Job is Complete, #4703), else `failed`. A stop and an eviction are no `failed` Job any
    more, so each attempt has one result (#10639)."""
    if failure is None:
        return state
    if evicted:
        return IMPLEMENT_RESULT_EVICTED
    if state == JobState.SUCCEEDED.value:
        return ImplementResult.STOPPED.value
    return JobState.FAILED.value


def _emit_implement_metrics(
    repo: str,
    item: Item,
    result: str,
    failure: FailureClass | None,
    new_tokens: int,
    digest: str | None,
) -> None:
    item_class = item_class_of(item.title)
    size_bucket = recorded_bucket(item).value
    emit_primed(
        SERVICE_IMPLEMENT_JOBS_TOTAL,
        1.0,
        {
            "repo": repo,
            "item_class": item_class,
            "size_bucket": size_bucket,
            "result": result,
        },
    )
    if (repair_rounds := _repair_rounds(item)) > 0:
        emit_primed(
            SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL,
            float(repair_rounds),
            {"repo": repo, "item_class": item_class},
        )
    if new_tokens > 0:
        emit_primed(
            SERVICE_IMPLEMENT_TOKENS_TOTAL,
            float(new_tokens),
            {"repo": repo, "item_class": item_class},
        )
    tracker = get_consecutive_failures()
    if failure is not None:
        emit_primed(
            SERVICE_IMPLEMENT_FAILURES_TOTAL,
            1.0,
            {"class": failure.value, "repo": repo},
        )
        tracker.failed(repo, failure.value, tokens=new_tokens, job_digest=digest or "")
    else:
        tracker.delivered(repo)


def _report_ended(
    store: RoadmapStore,
    jobs: ClusterJobs,
    held: Mapping[str, ClusterJob],
    repo: str,
    planned: PlannedChanges,
) -> tuple[str, ...]:
    """Report each ended Job of an item that has not been reported, as the module says. A held Job
    whose item label does not name the item is not the Job of that item: the round leaves it and the
    item alone (#5551)."""
    reported: list[str] = []
    for item, name in _unreported(store, held):
        job = held.get(name)
        if job is not None and job.labels.get(ITEM_LABEL) != str(item.number):
            continue
        if job is not None and job.state is JobState.RUNNING:
            continue
        try:
            _report(store, jobs, repo, item, name, job, planned)
        except GitHubNotAnIssueError as gone:
            gone.require_issue(item.number)
            continue
        reported.append(name)
    return tuple(reported)


def _runner_digest(jobs: ClusterJobs) -> str | None:
    """The digest of the runner image in CronJob `devops-cli-runner`, which the release pins to the
    image of the implement Workflow. None when the image names no digest or the API refuses the
    read: a create needs no CronJob (#3105), and a hold then waits for its hour (#11389)."""
    try:
        return jobs.template_digest(RUNNER_TEMPLATE)
    except ClusterJobError as error:
        logger.warning("The digest of the runner image is not known: %s", error)
        return None


def _create(
    store: RoadmapStore,
    jobs: ClusterJobs,
    repo: str,
    target: ImplementTarget,
    label: str,
    source: Path | str,
) -> str | None:
    """Claim the item and record the Workflow on it, then create the Workflow from
    WorkflowTemplate `roadmap-implement` (#3105). A create that fails takes the record and claim
    back."""
    del label
    ref = RepoRef(repo)
    number = target.item.number
    name = runner_job_name(ref, number)
    prior_attempts = target.item.job_record.get(ImplementRecordKey.ATTEMPTS)
    attempt = next_attempt(target.item, CheckoutJob.IMPLEMENT)
    marks: dict[ImplementRecordKey, str | None] = {
        ImplementRecordKey.JOB: name,
        ImplementRecordKey.ATTEMPTS: str(attempt),
        ImplementRecordKey.JOB_DIGEST: _runner_digest(jobs),
        ImplementRecordKey.JOB_STATE: None,
        ImplementRecordKey.RESULT: None,
        ImplementRecordKey.TOOLS: None,
        ImplementRecordKey.BRAIN: None,
        ImplementRecordKey.REPAIR_ROUNDS: None,
    }
    if not service_claim(store, number, marks):
        return None
    if is_service_poll_paused():
        service_release(
            store,
            number,
            {ImplementRecordKey.JOB: None, ImplementRecordKey.ATTEMPTS: prior_attempts},
        )
        raise ClusterJobError(
            "Service maintenance pause is active; refusing to create a new implement Workflow."
        )
    workflow = implement_workflow(
        ref,
        number,
        name,
        branch=target.branch,
        worktree=str(source),
        now=datetime.now(UTC),
    )
    try:
        with refusal_noted(ServiceRow.IMPLEMENT, ref):
            require_fit(jobs)
            jobs.create_workflow(
                workflow,
                created=workflow_start_recorder(
                    workflow, repo=ref, row=ServiceRow.IMPLEMENT, item=number
                ),
            )
    except ClusterJobError:
        service_release(
            store,
            number,
            {ImplementRecordKey.JOB: None, ImplementRecordKey.ATTEMPTS: prior_attempts},
        )
        raise
    return name


def _collect_running_change_sets(
    active_jobs: list[ClusterJob],
    store: RoadmapStore,
    planned: PlannedChanges,
    source: Path | str,
) -> tuple[set[int], list[frozenset[str]]]:
    running_items: set[int] = set()
    running_change_sets: list[frozenset[str]] = []
    for job in active_jobs:
        item_text = job.labels.get(ITEM_LABEL, "")
        if not item_text.isdigit():
            continue
        n = int(item_text)
        running_items.add(n)
        item = store.item(n)
        branch = item.job_record.get(StageRecordKey.BRANCH) if item else None
        rev = f"origin/{branch}" if branch else f"origin/{planned.default}"
        try:
            r_files = tree_files(Path(source), rev, operation=GIT_OPERATION)
            tasks_text = tasks_at(Path(source), rev, n, operation=GIT_OPERATION)
            running_change_sets.append(change_files(tasks_text, files=r_files))
        except GitOperationError, FileNotFoundError, ValueError, KeyError:
            running_change_sets.append(frozenset())
    return running_items, running_change_sets


def _change_folder_for_target(
    source: Path | str, planned: PlannedChanges, target: ImplementTarget
) -> Path | None:
    if target.planned and target.item.number in planned.active:
        return Path(source) / "openspec" / "changes" / planned.active[target.item.number]
    if not target.planned:
        return (
            Path(source)
            / "openspec"
            / "changes"
            / f"{target.item.number}-{target.branch.split('-', 1)[-1]}"
        )
    return None


def _target_change_files(
    source: Path | str, planned: PlannedChanges, target: ImplementTarget
) -> frozenset[str]:
    rev = f"origin/{planned.default if target.planned else target.branch}"
    change_folder = _change_folder_for_target(source, planned, target)
    try:
        r_files = tree_files(Path(source), rev, operation=GIT_OPERATION)
        tasks = tasks_at(Path(source), rev, target.item.number, operation=GIT_OPERATION)
        return change_files(tasks, change_path=change_folder, files=r_files)
    except GitOperationError, FileNotFoundError, ValueError, KeyError:
        return frozenset()


def _select_disjoint_targets(
    targets: Iterable[ImplementTarget],
    slots: int,
    running_items: set[int],
    running_change_sets: list[frozenset[str]],
    planned: PlannedChanges,
    source: Path | str,
) -> tuple[list[ImplementTarget], int | None]:
    selected_targets: list[ImplementTarget] = []
    selected_change_sets: list[frozenset[str]] = []
    left_number: int | None = None

    for target in targets:
        if len(selected_targets) >= slots:
            break
        if target.item.number in running_items:
            continue
        if claimed_by(target.item) in ("agent", "human"):
            if left_number is None:
                left_number = target.item.number
            continue

        c_files = _target_change_files(source, planned, target)
        if any(conflicts(c_files, r_set) for r_set in running_change_sets):
            continue
        if any(conflicts(c_files, s_set) for s_set in selected_change_sets):
            continue

        selected_targets.append(target)
        selected_change_sets.append(c_files)
        if not c_files:
            break

    return selected_targets, left_number


def _create_if_taken(
    store: RoadmapStore,
    api: ClusterJobs,
    repo: str,
    number: int,
    label: str,
    source: Path | str,
    planned: PlannedChanges,
) -> tuple[str | None, bool]:
    """Create the Job of item `number` when the selection still takes it, as the facts of the item
    are now (#8001). The Job judges the item with the same rules, so an item that this plan leaves
    out gets no Job. The name of the Job, or None; and whether an agent or a person claimed the
    item since the walk of the round."""
    now = plan_implement(
        store,
        repo=repo,
        source=source,
        filters=parse_implement_filters(()),
        item_number=number,
        planned=planned,
    )
    if now.selected:
        (target,) = now.selected
        name = _create(store, api, repo, target, label, source)
        return name, name is None
    held = store.item(number)
    if held is not None and claimed_by(held) is not None:
        return None, True
    logger.info(MESSAGES.roadmap.implement_round_changed.format(number=number, repo=repo))
    return None, False


def _submit_selected_targets(
    store: RoadmapStore,
    api: ClusterJobs,
    repo: str,
    selected_targets: list[ImplementTarget],
    label: str,
    source: Path | str,
    planned: PlannedChanges,
    left_number: int | None,
) -> tuple[list[str], int | None]:
    settings = load_settings()
    budget_mode = settings.roadmap.error_budget.mode
    catalog: tuple[CatalogServiceEntry, ...] = ()
    budget_states: tuple[SloBudgetState, ...] = ()
    if budget_mode != "off" and selected_targets:
        catalog = load_service_catalog(start=Path(source), settings=settings)
        try:
            budget_states = read_slo_budgets(
                Path(source),
                repo=repo,
                prometheus_url=settings.prometheus.url,
            )
        except ERROR_BUDGET_READ_ERRORS as exc:
            logger.warning(
                "Error-budget hold: no budget data for %s (%s); starting items without hold.",
                repo,
                exc,
            )
            budget_states = ()

    created_jobs: list[str] = []
    for target in selected_targets:
        number = target.item.number
        if budget_mode != "off":
            c_files = _target_change_files(source, planned, target)
            decision = evaluate_error_budget_hold(
                labels=target.item.labels,
                changed_paths=c_files,
                budget_states=budget_states,
                catalog=catalog,
            )
            if decision.action == "hold":
                if budget_mode == "on":
                    logger.info(
                        "Error-budget hold [on]: holding #%s in %s (service=%s, slo=%s, reason=%s).",
                        number,
                        repo,
                        decision.service,
                        decision.slo,
                        decision.reason,
                    )
                    continue
                logger.info(
                    "Error-budget hold [plan]: would hold #%s in %s (service=%s, slo=%s, reason=%s); starting item.",
                    number,
                    repo,
                    decision.service,
                    decision.slo,
                    decision.reason,
                )
        try:
            created_name, claimed = _create_if_taken(
                store, api, repo, number, label, source, planned
            )
        except GitHubNotAnIssueError as gone:
            gone.require_issue(number)
            continue
        if created_name is not None:
            created_jobs.append(created_name)
        elif claimed and left_number is None:
            left_number = number
    return created_jobs, left_number


def _give_effort(store: RoadmapStore, item: Item) -> None:
    """Write the effort that `item` lacks. The issue is read again first, as `sync_status` does: an
    item that a person changed or closed since the listing of the round is left as it is."""
    # Fresh read: keep an item that a person changed or closed since the listing.
    current = store.item(item.number, fresh=True)
    if current is None or (effort := missing_effort(current)) is None:
        return
    store.set_field(current, ItemField.EFFORT, effort)
    logger.info("The round gave #%d the effort %s from its plan size", item.number, effort)


def _give_efforts(store: RoadmapStore) -> tuple[StageFailure, ...]:
    """Give each planned bug item with no effort the effort of its plan (#11289), and return the
    writes that failed. The items come from the listing that the round holds. An item that fails
    does not stop the others; a rate limit and each error of `STOP_THE_RUN` stop the pass."""
    failed: list[StageFailure] = []
    writes = [
        (item, partial(_give_effort, store, item))
        for item in store.items()
        if missing_effort(item) is not None
    ]
    write_each(writes, [], failed, also_stop=(GitHubRateLimitError,))
    return tuple(failed)


def _lane_limit(api: ClusterJobs, repo: str) -> int:
    """The most implement Jobs of `repo` that may run at one time. This is
    `roadmap.implement.max_parallel_jobs`, but a held lane has 0, or 1 for the test Job that a new
    runner image or the end of the wait allows (#11389). The CronJob is read only for a held lane.
    A round sends the start time of the hold, and no series when the lane is not held."""
    hold = get_consecutive_failures().hold(repo)
    if hold is None:
        return load_settings().roadmap.implement.max_parallel_jobs
    cause = FailureClass.JOB_START_FAILED.value
    emit(
        SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP,
        hold.since.timestamp(),
        {"repo": repo, "class": cause},
    )
    if not hold_refuses(hold, digest=_runner_digest(api), now=datetime.now(UTC)):
        return 1
    logger.info(
        MESSAGES.roadmap.implement_held.format(
            repo=repo, since=format_utc_iso(hold.since), failure_class=cause
        )
    )
    return 0


def run_implement_round(
    store: RoadmapStore, *, repo: str, source: Path | str, jobs: ClusterJobs | None = None
) -> SubmitResult:
    """One round of the `implement` row: report the Jobs that ended, wait while one runs, else
    create the Job for the first Staged or Planned item that the default filter names. Before it
    waits, the round sets the Status of the items that the Service owns, removes the `status/*`
    and `owner/*` labels of each closed issue (#4660), and gives each planned bug item with no
    effort the effort of its plan (#11289). While the lane is held, the round creates no Job, or
    one test Job (#11389).

    Raises ClusterJobError when the Kubernetes API refuses a call, other than the patch of a
    deadline (#11248) and the read of the runner image (#11389). Raises RoadmapImplementError
    before any request when `repo` is empty: each counter of the round has the label `repo`, and a
    series with no repository is read by no rule of a repository (#4703).
    """
    if not repo:
        raise RoadmapImplementError(MESSAGES.roadmap.implement_round_no_repo)
    api = jobs or ClusterJobs()
    label = repository_label(repo)
    held = {job.name: job for job in api.list_units({CONST_ROADMAP_IMPLEMENT_JOB_LABEL: label})}
    planned = read_planned_changes(Path(source), operation=GIT_OPERATION)
    reported = _report_ended(store, api, held, repo, planned)
    manage_deadlines(api, held.values())
    swept = sync_statuses(store, repo=repo, planned=planned).failed
    closed = clear_closed_issues(store, repo=repo).failed
    stops = clear_stops(store, planned=planned)
    efforts = _give_efforts(store)
    failed = (*swept, *closed, *stops.failed, *efforts)
    max_parallel = _lane_limit(api, repo)
    active_jobs = [job for job in held.values() if job.state is JobState.RUNNING]
    if any(job.started is None for job in active_jobs):
        return SubmitResult(
            reported=reported, waiting=True, status_failed=failed, cleared=stops.cleared
        )
    free_model = model_slots(api).for_new
    if len(active_jobs) >= max_parallel or free_model <= 0:
        return SubmitResult(
            reported=reported, waiting=True, status_failed=failed, cleared=stops.cleared
        )

    running_items, running_change_sets = _collect_running_change_sets(
        active_jobs, store, planned, source
    )

    plan = plan_implement(
        store,
        repo=repo,
        source=source,
        filters=parse_implement_filters(()),
        limit=max_parallel + len(active_jobs),
        planned=planned,
    )
    if not plan.selected or is_service_poll_paused():
        return SubmitResult(
            reported=reported,
            waiting=bool(active_jobs),
            status_failed=failed,
            cleared=stops.cleared,
        )

    latest_jobs = api.list_units({CONST_ROADMAP_IMPLEMENT_JOB_LABEL: label})
    latest_active = [job for job in latest_jobs if job.state is JobState.RUNNING]
    free_slots = min(max_parallel - len(latest_active), model_slots(api).for_new)
    if any(job.started is None for job in latest_active) or free_slots <= 0:
        return SubmitResult(
            reported=reported,
            waiting=True,
            status_failed=failed,
            cleared=stops.cleared,
        )
    selected_targets, left_number = _select_disjoint_targets(
        plan.selected, free_slots, running_items, running_change_sets, planned, source
    )
    created_jobs, left_number = _submit_selected_targets(
        store, api, repo, selected_targets, label, source, planned, left_number
    )

    synced = sync_statuses(store, repo=repo, planned=planned).failed
    failed = (*closed, *stops.failed, *efforts, *synced)
    return SubmitResult(
        reported=reported,
        waiting=not created_jobs and bool(active_jobs),
        created=tuple(created_jobs),
        left=left_number,
        status_failed=failed,
        cleared=stops.cleared,
        effort=plan.effort,
        fallback=plan.fallback,
    )


__all__ = ["SubmitResult", "run_implement_round"]
