"""The stage Job: the stage job of one item in a pod of its own (#5483, #4559).

`devops roadmap stage --job-item <n> --confirm --phase <phase> --work <folder>` runs one phase of
this Job in a pod from CronJob `roadmap-stage` (`stage_job_phases.py`). A rollout of the Service
then does not stop the plan. This module holds what the three phases share: the check-in, the
exit codes and the request budget. The pod:

- sends one model request at a time: the agent phase runs one stock coder with no sub-agents, so
  no model call slot of the Service (`set_model_call_limit`) is needed;
- counts each GitHub request in the shared moving windows in `valkey-roadmap` (`RequestWindows`
  through `set_request_gate`, #4563);
- plans in a time budget: `roadmap.stage.time_budget_seconds`, cut to the deadline of the Job less
  `CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS`, so a tool call ends before the plan and the plan ends
  before the deadline of the Job;
- makes the first SIGTERM a kill with a class (`sigterm_raises`, `attempt_kill.py`);
- refuses to run, before a clone or a model call, when it acts as the GitHub App with a token that
  is not limited to its repository (`service.github_app.token_repository`), as the implement
  runner does (#2667). A person who runs it with their own token runs it locally.

**Check-out and check-in.** Before the Service creates the Job, it writes the check-out on the item:
`stage.job`, `stage.job_at` and `stage.job_deadline`, with the claim `owner/service`. At its end
the Job checks in: it writes `stage.job_result`, clears the check-out and releases the claim in one
write, only when `stage.job` names this Job (`roadmap.stage.job`). A Job that no check-out names,
such as a Job that a person starts, writes no check-in. The stage row of the Service checks in for
a Job that ended with no check-in (`stage_submit.py`, #4559).

**Ends that fail.** A `deadline` end, and an end that the Service recovers as `failed` or as an
eviction past the free ones, record the failure marks, and the item waits for the wait of its
class. Only an end whose class points at the size of the plan (`SPLIT_CLASSES`: `timeout` and
`plan_defect`) counts toward `roadmap.stage.plan_defect_limit` on one body, as a refused plan does.
The end that reaches the limit returns the item to New with a comment that asks refine to split it:
a plan that keeps failing is too large for one Job (owner rule, 2026-11-13). An outage of the
provider, of GitHub or of the cluster does not count: a split does not help it. On the phases of
the Job (`stage_job_phases.py`, #6705), `publish` also counts a `ci_infra` end of the agent phase,
in the marks of its check-in: the agent can cause that end. A `setup` end (a fault of the
checkout or of its tools before the first model request) counts nothing.

**The result line.** The actor that writes the check-in of an attempt writes its result line
(`roadmap/job_result.py`), so each attempt counts once in the job grades (#5556). The Job logs the
line of its item after its check-in, and only when the check-in found its check-out, or when no
check-out named the Job at its start: a Job that a person starts, with or without a Job name, is
an attempt that the Service does not know. When the check-in finds no check-out of a Job that the
Service knows, the Service ended the attempt and wrote the line of a failed end. When the check-in
fails, the check-out stays, and the Service checks in for the `failed` end and writes its line; an
item that holds its draft then ends `succeeded`, and no actor writes a line. The line goes to
stderr as a JSON line (`devops roadmap stage --job-item`). `devops_cli_roadmap_stage_total` counts
the item before the check-in, as a round does.

**A published item.** An item whose record holds its draft (`stage.pr`) at the check-in was
published by this Job before its end, such as a pod that a SIGTERM ended during the check-in write.
Its end is `succeeded`, with no failure.

**Ends.** The exit code of the command is the end of the Job:

- 0 (`result`): the item has a result: staged or skipped.
- 1 (`failure`): the plan or a write of the item failed with a non-retryable failure, or the provider key was refused. The writer records the failure.
- 75 (`evicted`): a failure whose class a retry can help (such as `provider` or `ci_infra`), or SIGTERM before the time budget ends, from an eviction, a node drain or a person. The check-out stays, and the pod failure policy of the Job runs the pod again. The check-out names the Job, so that pod removes the branch of the intent mark of the pod before it at once, and plans the item again.
- 143 (`deadline`): SIGTERM after the time budget, or a time budget that ends before a model call.
  The Job records the failure with the class `timeout` and checks in with the result `deadline`.

A stage Job has no run tool.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import IntEnum, StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pydantic import AwareDatetime, BaseModel, ConfigDict

from devops_cli.config.constants import (
    CONST_ROADMAP_OWNER_SERVICE,
    CONST_ROADMAP_STAGE_COMMENT_MARKER,
    CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import acts_as_github_app
from devops_cli.exceptions import DevOpsCLIError, RoadmapStageError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.attempt_kill import AttemptKill
from devops_cli.roadmap.checkout import CheckoutJob, attempt_count, current_attempt
from devops_cli.roadmap.claim import service_release
from devops_cli.roadmap.failure import (
    ACTION_BY_CLASS,
    FailureAction,
    FailureClass,
    StepName,
    failure_class_of,
)
from devops_cli.roadmap.job_result import SUCCESS_RESULTS, RoadmapJob, item_effort, log_job_result
from devops_cli.roadmap.return_item import apply_return, plan_return
from devops_cli.roadmap.round_log import log_failed_item
from devops_cli.roadmap.shared_state import RequestWindows
from devops_cli.roadmap.stage.stage import (
    StageApplied,
    StagePlan,
    StageResult,
    emit_stage_results,
    log_stage_attempts,
    plan_defects,
    stage_results,
)
from devops_cli.roadmap.stage.stage_engine import select_stage_engine
from devops_cli.roadmap.stores.store import Item, RoadmapStore, StageRecordKey

if TYPE_CHECKING:
    from devops_cli.roadmap.attempt_evaluation import RunFacts

BUDGET_SETTING: Final[str] = "roadmap.stage.time_budget_seconds"
# The result of the check-in of a Job that the deadline ended.
DEADLINE_RESULT: Final[str] = "deadline"
_FAILED: Final[frozenset[StageResult]] = frozenset({StageResult.FAILED, StageResult.DEGENERATE})
# The classes of an end that point at the size of the plan, so they count toward the split.
SPLIT_CLASSES: Final[frozenset[FailureClass]] = frozenset(
    {FailureClass.TIMEOUT, FailureClass.PLAN_DEFECT}
)


class StageJobEnd(StrEnum):
    """How the stage row of the Service found a Job that ended with no check-in (#4559): gone
    from the cluster, ended by its deadline, failed, or succeeded with a lost check-in."""

    EVICTED = "evicted"
    DEADLINE = "deadline"
    FAILED = "failed"
    SUCCEEDED = "succeeded"


class StageJobExit(IntEnum):
    """The exit code of a stage Job, as the module says."""

    RESULT = 0
    FAILURE = 1
    EVICTED = 75
    DEADLINE = 143


class JobCheckIn(BaseModel):
    """The record `stage.job_result`: the Job that checked in, its result and the time."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job: str
    result: str
    time: AwareDatetime

    @property
    def record(self) -> str:
        """The value of `stage.job_result`."""
        return self.model_dump_json()


@dataclass(frozen=True)
class CheckedIn:
    """What a check-in wrote: the result of the Job, the class of the failure that its end
    counts as (or None for an end that is no failure), and the checked-out attempt count."""

    result: str
    failure: FailureClass | None = None
    attempt: int | None = None


@dataclass(frozen=True)
class StageJobRun:
    """How a stage Job ended: its exit code, its result, the shared request windows of the pod,
    the class of a kill, and the plan and the writes when the plan ended."""

    exit_code: StageJobExit
    result: str
    windows: RequestWindows | None = None
    kill: AttemptKill | None = None
    plan: StagePlan | None = None
    applied: StageApplied | None = None


def job_time_budget(seconds: int, deadline: datetime | None, now: datetime) -> int:
    """The seconds of the time budget of a stage Job at `now`: `seconds`, cut to the `deadline`
    of the Job less `CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS`, and 0 when no time is left. The
    deadline counts across the pods of the Job, so a pod that runs again gets the time that is
    left."""
    if deadline is None:
        return seconds
    left = int((deadline - now).total_seconds()) - CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS
    return max(0, min(seconds, left))


def require_job_token_scope(repo: str) -> None:
    """Raise `RoadmapStageError` when the process acts as the GitHub App and its token is not
    limited to `repo` by `service.github_app.token_repository`: a Job that sets no such repository,
    or another one, would plan with a token for every repository of the installation (#2667). A
    process that does not act as the App uses the token of its person, and passes."""
    if not acts_as_github_app():
        return
    scoped = load_settings().service.github_app.token_repository
    if (scoped or "").casefold() != repo.casefold():
        raise RoadmapStageError(
            MESSAGES.roadmap.stage_job_token_scope_refused.format(
                repo=repo, scoped=scoped or "unset"
            )
        )


def _retries(failure: FailureClass | None) -> bool:
    """Whether the failure class is retried by default: true when the failure is not None and
    ACTION_BY_CLASS[failure] is FailureAction.RETRY."""
    return failure is not None and ACTION_BY_CLASS.get(failure) is FailureAction.RETRY


def _attempt_failure(plan: StagePlan, applied: StageApplied, number: int) -> FailureClass | None:
    """The class of the entry of `plan.failed` and `applied.failed` whose number is `number`,
    else None."""
    for failure in (*plan.failed, *applied.failed):
        if failure.number == number:
            return failure.failure_class
    return None


def check_in(
    store: RoadmapStore,
    number: int,
    *,
    repo: str,
    job: str | None,
    result: str,
    now: datetime,
    failure: FailureClass | None = None,
    marks: dict[StageRecordKey, str | None] | None = None,
    log_line: bool = True,
    engine: str | None = None,
    facts: RunFacts | None = None,
) -> CheckedIn | None:
    """Write the check-in of the Job `job` on item `number`: its result and `marks`, with the
    check-out cleared and the claim of the Service released, in one write, and return what it
    wrote. With `failure`, the end fails: the check-in records the failure marks and logs the
    result line of the attempt, and a class of `SPLIT_CLASSES` counts toward
    `roadmap.stage.plan_defect_limit`, where the end that reaches the limit returns the item to New.
    An item that holds its draft was published by the Job: the end is `succeeded`, with no failure
    and no `marks`. Nothing is written, and the answer is None, when no check-out names the Job, as
    the item reads now."""
    if job is None:
        return None
    # Fresh read: read the check-out that the Service wrote.
    item = store.item(number, fresh=True)
    if item is None or item.job_record.get(StageRecordKey.JOB) != job:
        return None
    attempt_n = current_attempt(item, CheckoutJob.STAGE)
    if item.job_record.get(StageRecordKey.PR) and (
        failure is not None
        or result in {StageJobEnd.EVICTED.value, "gone", "evicted", "oom", "failed", "deadline"}
    ):
        result, failure, marks = StageJobEnd.SUCCEEDED.value, None, None
    written: dict[StageRecordKey, str | None] = {
        StageRecordKey.JOB_RESULT: JobCheckIn(job=job, result=result, time=now).record,
        StageRecordKey.JOB: None,
        StageRecordKey.JOB_AT: None,
        StageRecordKey.JOB_DEADLINE: None,
        **(marks or {}),
    }
    if failure is None:
        if result in SUCCESS_RESULTS[RoadmapJob.STAGE] or result == StageJobEnd.SUCCEEDED.value:
            written[StageRecordKey.ATTEMPTS] = "0"
        service_release(store, number, written)
        return CheckedIn(result, attempt=attempt_n)
    written |= {
        StageRecordKey.FAILED_AT: now.isoformat(),
        StageRecordKey.FAILED_ERROR: result,
        StageRecordKey.FAILED_STEP: StepName.PLAN.value,
        StageRecordKey.FAILED_CLASS: failure.value,
    }
    count, body = plan_defects(item)
    stage_cfg = load_settings().roadmap.stage
    limit = stage_cfg.plan_defect_limit
    resolved_engine = (
        engine
        or select_stage_engine(
            number,
            job,
            engine=stage_cfg.engine,
            engine_share=stage_cfg.engine_share,
        ).value
    )
    if failure in SPLIT_CLASSES and count >= limit:
        _return_for_split(store, repo, item, result, count, limit, written)
    else:
        if failure in SPLIT_CLASSES:
            written |= {
                StageRecordKey.PLAN_DEFECTS: str(count),
                StageRecordKey.PLAN_DEFECTS_BODY: body,
            }
        service_release(store, number, written)
    if log_line:
        log_job_result(
            RoadmapJob.STAGE,
            repo,
            number,
            StageResult.FAILED.value,
            failure=failure,
            counts=attempt_count(attempt_n) or None,
            effort=item_effort(item),
            engine=resolved_engine,
            unit=job,
        )
        _maybe_evaluate_stage_failure(repo=repo, item=number, facts=facts, attempt=attempt_n)
    return CheckedIn(result, failure, attempt=attempt_n)


def _return_for_split(
    store: RoadmapStore,
    repo: str,
    item: Item,
    result: str,
    count: int,
    limit: int,
    marks: dict[StageRecordKey, str | None],
) -> None:
    """Return `item` to New after the `count`th counted end on one body, at `limit`: post the
    comment that asks refine to split it, set New with `marks` and no count, then release the
    claim of the Service. The comment goes first, so a failed write never leaves a return that no
    one was told about. The item is too large for one plan, so it is divided, not tried again."""
    comment = (
        f"{CONST_ROADMAP_STAGE_COMMENT_MARKER}\n\n"
        + MESSAGES.roadmap.stage_returned_job_ends.format(result=result, count=count, limit=limit)
    )
    apply_return(
        store,
        plan_return(
            store,
            item.number,
            comment,
            repo,
            marks={
                **marks,
                StageRecordKey.PLAN_DEFECTS: None,
                StageRecordKey.PLAN_DEFECTS_BODY: None,
            },
        ),
    )
    # Fresh read: check the owner of the item after its return, before the release.
    held = store.item(item.number, fresh=True)
    if held is not None and held.owner == CONST_ROADMAP_OWNER_SERVICE:
        service_release(store, item.number, {})


def deadline_end(
    store: RoadmapStore,
    repo: str,
    number: int,
    job: str | None,
    windows: RequestWindows | None,
    kill: AttemptKill | None,
    now: datetime | None,
    *,
    known: bool,
    facts: RunFacts | None = None,
) -> StageJobRun:
    """Check in with the failure of a Job that the deadline ended. The end counts. A Job that
    the Service does not know (`known` False) has no check-in, so it logs its result line."""
    at = now or datetime.now(UTC)
    written = check_in(
        store,
        number,
        repo=repo,
        job=job,
        result=DEADLINE_RESULT,
        now=at,
        failure=FailureClass.TIMEOUT,
        facts=facts,
    )
    if written is None and not known:
        stage_cfg = load_settings().roadmap.stage
        log_job_result(
            RoadmapJob.STAGE,
            repo,
            number,
            StageResult.FAILED.value,
            failure=FailureClass.TIMEOUT,
            effort=item_effort(store.item(number)),
            engine=select_stage_engine(
                number,
                job,
                engine=stage_cfg.engine,
                engine_share=stage_cfg.engine_share,
            ).value,
            unit=job,
        )
        _maybe_evaluate_stage_failure(repo=repo, item=number, facts=facts)
    return StageJobRun(StageJobExit.DEADLINE, DEADLINE_RESULT, windows, kill=kill)


def known_job(store: RoadmapStore, number: int, job: str | None) -> bool:
    """Whether the check-out of item `number` names the Job `job` at the start of the Job. The
    Service knows only the attempt of such a Job: it recovers that attempt and writes its line
    when the Job does not check in. A Job that a person starts has no check-out."""
    if job is None:
        return False
    # Fresh read: read the attempt of a stage Job of another process.
    held = store.item(number, fresh=True)
    return held is not None and held.job_record.get(StageRecordKey.JOB) == job


def _clone(repo: str) -> Path:
    """The blobless clone of `repo` in the clone directory `clone` of the pod. The roadmap run
    imports the stage row, which imports this module, so the run is imported here."""
    from devops_cli.roadmap.run import status_clone

    return status_clone(repo, blobless=True)


def job_clone(repo: str) -> Path:
    """The clone of the Job of `repo`: `prepare` of the stage Job reads the round in it
    (#6705)."""
    return _clone(repo)


def stage_error_end(
    exc: DevOpsCLIError,
    store: RoadmapStore,
    repo: str,
    item: int,
    job: str | None,
    windows: RequestWindows | None,
    *,
    known: bool,
) -> StageJobRun:
    """Handle a project error during planning: log its result line and return an evicted run if
    the class is retryable, else re-raise."""
    failure = failure_class_of(exc)
    # Fresh read: count the attempt across unit and row retries.
    held = store.item(item, fresh=True) if known else None
    still_known = (
        held is not None and job is not None and held.job_record.get(StageRecordKey.JOB) == job
    )
    if not known or still_known:
        attempt_n = current_attempt(held, CheckoutJob.STAGE) if still_known else None
        stage_cfg = load_settings().roadmap.stage
        log_job_result(
            RoadmapJob.STAGE,
            repo,
            item,
            StageResult.FAILED.value,
            failure=failure,
            counts=attempt_count(attempt_n) or None,
            effort=item_effort(held if held is not None else store.item(item)),
            engine=select_stage_engine(
                item,
                job,
                engine=stage_cfg.engine,
                engine_share=stage_cfg.engine_share,
            ).value,
            unit=job,
        )
        _maybe_evaluate_stage_failure(repo=repo, item=item, attempt=attempt_n)
    if _retries(failure):
        return StageJobRun(StageJobExit.EVICTED, StageResult.FAILED.value, windows)
    raise


def _maybe_evaluate_stage_failure(
    *,
    repo: str,
    item: int,
    facts: RunFacts | None = None,
    attempt: int | None = None,
) -> None:
    """Run optional post-attempt evaluation when a stage job logs a direct failure (#5525)."""
    from devops_cli.config.defaults import EvaluateMode
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap.attempt_evaluation import build_run_facts, evaluate_attempt

    stage_cfg = load_settings().roadmap.stage
    if stage_cfg.evaluate is EvaluateMode.OFF:
        return
    evaluate_attempt(
        job=RoadmapJob.STAGE,
        repo=repo,
        item=item,
        attempt=attempt or 1,
        success=False,
        mode=stage_cfg.evaluate,
        sample_share=stage_cfg.evaluate_sample,
        facts=facts if facts is not None else build_run_facts(phases=()),
    )


def finish_stage_job(
    store: RoadmapStore,
    *,
    repo: str,
    item: int,
    job: str | None,
    windows: RequestWindows | None,
    plan: StagePlan,
    applied: StageApplied,
    now: datetime | None,
    known: bool,
) -> StageJobRun:
    """Complete a stage Job run: record failure telemetry, check in if not retried, and log the
    attempt result lines."""
    emit_stage_results(plan, applied, repo=repo, attempt_lines=False)
    for failure in (*plan.failed, *applied.failed):
        log_failed_item(repo, failure.number, failure.step.value, failure.failure_class.value)
    result = stage_results(plan, applied).get(item, StageResult.SKIPPED)
    failure_class = _attempt_failure(plan, applied, item)
    if _retries(failure_class):
        # Fresh read: count the attempt across unit and row retries.
        held = store.item(item, fresh=True) if known else None
        still_known = (
            held is not None and job is not None and held.job_record.get(StageRecordKey.JOB) == job
        )
        if not known or still_known:
            attempt_n = current_attempt(held, CheckoutJob.STAGE) if still_known else None
            log_stage_attempts(plan, applied, repo=repo, unit=job, attempt=attempt_n)
        return StageJobRun(StageJobExit.EVICTED, result.value, windows, plan=plan, applied=applied)
    at = now or datetime.now(UTC)
    written = check_in(store, item, repo=repo, job=job, result=result.value, now=at)
    if written is not None or not known:
        attempt_n = written.attempt if written is not None else None
        log_stage_attempts(plan, applied, repo=repo, unit=job, attempt=attempt_n)
    exit_code = StageJobExit.FAILURE if result in _FAILED else StageJobExit.RESULT
    return StageJobRun(exit_code, result.value, windows, plan=plan, applied=applied)


__all__ = [
    "BUDGET_SETTING",
    "DEADLINE_RESULT",
    "SPLIT_CLASSES",
    "CheckedIn",
    "JobCheckIn",
    "StageJobEnd",
    "StageJobExit",
    "StageJobRun",
    "check_in",
    "deadline_end",
    "finish_stage_job",
    "job_clone",
    "job_time_budget",
    "known_job",
    "require_job_token_scope",
    "stage_error_end",
]
