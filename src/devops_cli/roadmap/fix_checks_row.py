"""The fix-checks units that the watch row starts (#5027, ADR 0049).

**Due.** A bot pull request is due when `due_steps` gives `fix_checks`: its verdict is FAILED, a
check failed with the class test, lint or types, and no live unit holds its item
(`steps/watch.py`). A `ci_infra` failure gets no unit. The predicate moves to `due_jobs` with
#5504; there is no due mark.

**Unit.** One Job from CronJob `devops-cli-runner` through the launcher seam (`job_launcher.py`),
named `RepoRef.unit_name(FIX_CHECKS, "<pr>:<head>:<check>", item)`, so the same head and check
give the same name and a second create gets 409. The Job runs `devops roadmap step fix-checks
--repo <owner/name> --pull <pr> --head <head> --check <check>`, with `--confirm` in mode `on`, and
without it in mode `plan`, where the step logs the action that it would take and writes nothing.
The Job has the row of the size table: it runs the check of a whole pull request again. Its
deadline is `fix_checks_deadline`.

**One Job for each pull request.** While a fix Job of a pull request runs or waits, no unit of that
pull request gets a Job (#6018). Thus two checks that fail on one head do not hold two model
places: the second check gets its unit after the first Job ends with no repair, and a repair
pushes a new head, which is a new unit.

**Order.** A fix Job counts against `roadmap.model_jobs`. The round resumes the fix Jobs of the
repository that wait, oldest first, while a place is free. Then it creates the Job of each new
unit, suspended when no place is free or when a fix Job of the repository still waits. The round
deletes each fix Job of any repository that has waited longer than
`roadmap.fix_checks.max_wait_minutes`, with a log line (`job_launcher.stale`).

**Report.** The round reads the result line of each ended fix Job of the repository once: the JSON
line of the step on the log of its pod. It logs the outcome as the result line of the job
`fix_checks`, counts it in `devops_cli_service_fix_checks_jobs_total`, and writes it on the Job in
the annotation `roadmap.devops-cli/outcome`. Two outcomes are no attempt of the job and get no
`roadmap job result:` line: `planned`, the dry run of a Job of mode `plan` (#8176), and `skipped`
for a moved head (#6359). A Job that left no result line has the outcome
`deadline` when its deadline ended it, `error` when its command exited 1, a typed stop such as a
refused checkout, and `none` for each other end: a pod that an eviction or a drain ended with exit
75, or that left no status. The alert `RoadmapFixChecksJobWithoutResult` reads the three.

**Next attempt.** A unit whose last round was lost gets the next attempt as a new Job, named from
`<pr>:<head>:<check>#<n>`. A lost round did not judge the work (`is_lost`, #11284, #11524): its Job
has the outcome `none` with no failure class or with a class whose action in `ACTION_BY_CLASS` is
`retry`, or its result line says `failed` with a class whose action is `retry`, such as `provider`
for a model gateway that gave no answer. The step then records no end of the round. An outcome
`none` with a class whose action is another action, such as `oom` with `raise_limit`, ends the unit
and gets no next attempt. The attempts after the first are at most
`roadmap.implement.continuations_per_item`, and each waits after the end of the last Job, from
`CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS`, doubled at each attempt, up to
`CONST_ROADMAP_FIX_CHECKS_RETRY_CAP_SECONDS`. Each other result line, and the outcome `error` or
`deadline`, ends the unit: the step records what it did, and an error or a slow step would come
again. A new head or another check is a new unit.

**Unit record.** In mode `on`, the round writes the attempt, the outcome, the failure class and the
next allowed time of each reported unit in the item record, `fix_checks.units`, keyed by the unit.
The runner template deletes an ended Job after 24 hours; a unit with no Job takes its last attempt
from the record, so the cap and the wait do not start again (#6018). `implement: retry` starts the
count of an ended unit again (`UnitRecord.restarted`, #11284). It does the same for each
fix-conflict unit that did not resolve (#11584). The number of the attempt goes on, because it names
the Job, and the cluster can still keep the Job of the last attempt.

**Fix-conflict units.** A fix-conflict unit decides its end from `fix_conflict.units` for
`<pull>:<base>:<head>`; `fix_conflict.key` holds the base commit, not the base branch (#11584). On a
delivery draft with a conflict and a failed check, the due step starts the fix-conflict unit. After
`implement: retry`, the row starts that unit again for the same head.

**Mode.** `roadmap.fix_checks.mode`: `off` reads and writes nothing, and `plan` and `on` work as
above. In mode `plan` the Service writes nothing to GitHub, so no unit record holds the class, and
only the outcome `none` gets the next attempt. In mode `on` the Service writes the unit record, and
the watch row runs the ready path of the step in the Service pod: it can mark a repaired draft ready
and record `fix_checks.result`. Only the Job of mode `on` pushes a repair or posts a comment.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import TYPE_CHECKING, Annotated, Any, Final, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
)

from devops_cli.config.constants import (
    CONST_ROADMAP_FIX_CHECKS_JOB_MARGIN_SECONDS,
    CONST_ROADMAP_FIX_CHECKS_JOB_MIN_MARGIN_SECONDS,
    CONST_ROADMAP_FIX_CHECKS_RETRY_CAP_SECONDS,
    CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS,
    CONST_ROADMAP_IMPLEMENT_DEADLINE_CAP_SECONDS,
    CONST_ROADMAP_IMPLEMENT_JOB_LOG_LINES,
    CONST_RUNNER_PHASE_PREPARE,
    CONST_RUNNER_PHASE_PUBLISH,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import (
    ConfigurationError,
    GitHubNotFoundError,
    GitHubOperationError,
    GitHubRateLimitError,
)
from devops_cli.exceptions.k8s import ClusterJobError, ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.github.session import get_github_session
from devops_cli.k8s.cluster_job import (
    ATTEMPT_ANNOTATION,
    COMPONENT_LABEL,
    FIX_CHECKS_COMPONENT,
    FIX_CONFLICT_COMPONENT,
    ITEM_LABEL,
    OUTCOME_ANNOTATION,
    OWNER_LABEL,
    REPO_LABEL,
    UNIT_KEY_ANNOTATION,
)
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState, PodEnd
from devops_cli.roadmap.failure import (
    ACTION_BY_CLASS,
    FailureAction,
    FailureClass,
    FailureEvidence,
    classify_failure,
)
from devops_cli.roadmap.job_launcher import (
    CREATED_AT_ANNOTATION,
    ModelSlots,
    RunnerUnit,
    created_at,
    is_service_poll_paused,
    launch,
    model_slots,
    oldest_first,
    stale,
    waits,
)
from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
from devops_cli.roadmap.stores.store import (
    FixChecksRecordKey,
    FixChecksResult,
    FixConflictRecordKey,
    JobRecord,
)
from devops_cli.telemetry.instruments import (
    SERVICE_FIX_CHECKS_JOBS_TOTAL,
    Instrument,
    emit_primed,
)

if TYPE_CHECKING:
    from devops_cli.config.settings import RoadmapImplementConfig
    from devops_cli.roadmap.stores.store import RoadmapStore

logger = logging.getLogger(__name__)

# The outcomes of an ended Job that left no result line: a kill, a command that exited 1, and the
# end by the deadline of the Job.
OUTCOME_NONE: Final[str] = "none"
OUTCOME_ERROR: Final[str] = "error"
OUTCOME_DEADLINE: Final[str] = "deadline"
# The count of a round that a Kubernetes or a configuration error stopped (#6018).
ROUND_ERROR: Final[str] = "round_error"
_ERROR_EXIT: Final[int] = 1
_MOVED_HEAD_REASON: Final[str] = "Head has moved"
# The result of a step that ran with no `--confirm`, as the Job of mode `plan` runs it: the steps
# `fix-checks` and `fix-conflict` use the same word (`FixConflictResult.PLANNED`).
_DRY_RUN_RESULT: Final[str] = FixChecksResult.PLANNED.value
# The reason of the condition Failed of a Job that its `activeDeadlineSeconds` ended.
_DEADLINE_REASON: Final[str] = "DeadlineExceeded"
# The containers of a Job on the phases that print the result line, in the order that it is read.
_RESULT_CONTAINERS: Final[tuple[str, ...]] = (
    CONST_RUNNER_PHASE_PUBLISH,
    CONST_RUNNER_PHASE_PREPARE,
)
# The `job` value of the result line of each step (`FixChecksReport.to_json`, `FixConflictReport`).
_STEP_JOB: Final[str] = "fix_checks"
_CONFLICT_STEP_JOB: Final[str] = "fix_conflict"
# The units that the record of one item keeps, the last written first to go after the others.
_MAX_UNITS: Final[int] = 8
# Fix-conflict results that end resolution of a conflicting head with no conflict left (#5028).
_CONFLICT_RESOLVED_RESULTS: Final[frozenset[str]] = frozenset({"resolved", "no_conflict"})


def conflict_resolved(outcome: str) -> bool:
    """Whether the fix-conflict outcome `outcome` resolved the conflict or found none, so the unit
    stays after `implement: retry` (#11584)."""
    return outcome in _CONFLICT_RESOLVED_RESULTS


@dataclass(frozen=True)
class FixDue:
    """A fix unit that the watch row found due: the pull request, the head that it judged, the
    failed check, the item that the pull request delivers or plans, and the text of
    `fix_checks.units` of that item when the row read it."""

    pull: int
    head: str
    check: str
    item: int
    units: str | None = field(default=None, compare=False)

    @property
    def key(self) -> str:
        """The input key of the unit name: `<pr>:<head>:<check>`."""
        return f"{self.pull}:{self.head}:{self.check}"


@dataclass(frozen=True)
class FixConflictDue:
    """A fix-conflict unit found due by the watch row: pull request, base branch, head SHA,
    optional item number, and the existing `fix_conflict.units` JSON text (#5028)."""

    pull: int
    base: str
    head: str
    item: int | None = None
    units: str | None = field(default=None, compare=False)

    @property
    def key(self) -> str:
        """The input key of the unit name: `<pr>:<base>:<head>`."""
        return f"{self.pull}:{self.base}:{self.head}"


def class_of(value: object) -> FailureClass | None:
    """The failure class that `value` names, or None. A result line (#8188) and an item record are
    data: a text that is no class of the table gives no class."""
    return FailureClass(value) if isinstance(value, str) and value in FailureClass else None


def is_lost(outcome: str, failure: FailureClass | None) -> bool:
    """Whether a round with `outcome` and the class `failure` is lost: it did not judge the work, so
    the same head gets the next attempt (#11284, #11524). A round that `failed` is lost only with a
    class whose action in `ACTION_BY_CLASS` is `retry`. A Job with no result line is lost with no
    failure class or with a class whose action is `retry`; a class with another action, such as
    `oom` with `raise_limit`, ends its unit. The row and the step read this one rule."""
    retried = failure is not None and ACTION_BY_CLASS[failure] is FailureAction.RETRY
    if outcome == OUTCOME_NONE:
        return failure is None or retried
    return outcome == FixChecksResult.FAILED.value and retried


class UnitRecord(BaseModel):
    """What the item record keeps of one unit (#6018): its last attempt, the outcome and the failure
    class of that attempt, and the time (epoch seconds) before which no next attempt starts, 0 for
    none. `counted_from` is the attempt after which `implement: retry` started the count again, 0
    for none (#11284). A record of an earlier release holds no class and no such count."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    attempt: int = Field(ge=1)
    outcome: str
    retry_at: int = 0
    failure: Annotated[FailureClass | None, BeforeValidator(class_of)] = None
    counted_from: int = Field(default=0, ge=0)

    def goes_on(self, extra: int) -> bool:
        """Whether the unit gets the next attempt: its count started again and no attempt followed,
        or its last round was lost and at most `extra` attempts followed the first."""
        used = self.attempt - self.counted_from
        return used < 1 or (used <= extra and is_lost(self.outcome, self.failure))

    def restarted(self) -> Self:
        """The unit after `implement: retry`: it goes on at once, with all its attempts."""
        update = {"counted_from": self.attempt, "retry_at": 0, "failure": None}
        return self.model_copy(update=update)


_UNITS: Final = TypeAdapter(dict[str, UnitRecord])


def unit_records(text: str | None) -> dict[str, UnitRecord]:
    """The unit records of the text of `fix_checks.units`, by the unit key. Text that does not
    hold them gives none, with a warning."""
    if not text:
        return {}
    try:
        return _UNITS.validate_json(text)
    except ValidationError:
        logger.warning("The record fix_checks.units is not readable; the round reads no unit")
        return {}


def units_text(units: Mapping[str, UnitRecord]) -> str:
    """The text of `units` for the item record."""
    return _UNITS.dump_json(dict(units)).decode()


def _same_pull_other_head(key: str, other: str, head_index: int = 1) -> bool:
    parts = key.split(":", 2)
    other_parts = other.split(":", 2) + ["", "", ""]
    pull = parts[0]
    head = parts[head_index] if len(parts) > head_index else ""
    return other_parts[0] == pull and other_parts[head_index] != head


def with_unit(
    units: Mapping[str, UnitRecord], key: str, record: UnitRecord, *, head_index: int = 1
) -> str:
    """The text of a row's units record with `record` for the unit `key`. A unit of the same
    pull request on another head goes: the row judges only the current head. At most `_MAX_UNITS`
    units stay, the last written last."""
    kept = {
        other: held
        for other, held in units.items()
        if other != key and not _same_pull_other_head(key, other, head_index)
    }
    kept[key] = record
    return units_text(dict(list(kept.items())[-_MAX_UNITS:]))


@dataclass(frozen=True)
class FixChecksRound:
    """What a round did: the Jobs that it created, created suspended, found by 409, resumed and
    deleted after their wait, and the outcome of each Job that it reported, by the name of the
    Job."""

    created: tuple[str, ...] = ()
    queued: tuple[str, ...] = ()
    existed: tuple[str, ...] = ()
    resumed: tuple[str, ...] = ()
    expired: tuple[str, ...] = ()
    reported: Mapping[str, str] = field(default_factory=dict[str, str])


def fix_checks_deadline(implement: RoadmapImplementConfig) -> int:
    """The `activeDeadlineSeconds` of a fix-checks Job: the time limit of its model step plus
    `CONST_ROADMAP_FIX_CHECKS_JOB_MARGIN_SECONDS`. The limits nest: a model request ends before a
    command, a command before the step, the step at least 300 s before the deadline of the Job, and
    that deadline at the latest at the cap of the admission policy.

    Raises ConfigurationError, which names the two settings, when the order breaks.
    """
    deadline = implement.step_time_limit_seconds + CONST_ROADMAP_FIX_CHECKS_JOB_MARGIN_SECONDS
    chain = (
        ("roadmap.implement.request_timeout_seconds", implement.request_timeout_seconds),
        ("roadmap.implement.command_timeout_seconds", implement.command_timeout_seconds),
        ("roadmap.implement.step_time_limit_seconds", implement.step_time_limit_seconds),
    )
    for (inner, short), (outer, long) in pairwise(chain):
        if short >= long:
            raise ConfigurationError(
                f"{inner} ({short}) must be below {outer} ({long}) for a fix-checks Job"
            )
    step = implement.step_time_limit_seconds
    if deadline - step < CONST_ROADMAP_FIX_CHECKS_JOB_MIN_MARGIN_SECONDS:
        raise ConfigurationError("The deadline of a fix-checks Job must be 300 s above its step")
    if deadline > CONST_ROADMAP_IMPLEMENT_DEADLINE_CAP_SECONDS:
        raise ConfigurationError(
            f"roadmap.implement.step_time_limit_seconds ({step}) gives a fix-checks Job a deadline "
            f"of {deadline} s, above the cap of {CONST_ROADMAP_IMPLEMENT_DEADLINE_CAP_SECONDS} s"
        )
    return deadline


def fix_args(repo: str, due: FixDue, *, confirm: bool) -> tuple[str, ...]:
    """The args of the fix-checks Job of `due`: the step on the judged head and the failed check,
    with `--confirm` only in mode `on`."""
    args = (
        "roadmap",
        "step",
        "fix-checks",
        "--repo",
        repo,
        "--pull",
        str(due.pull),
        "--head",
        due.head,
        "--check",
        due.check,
    )
    return (*args, "--confirm") if confirm else args


def fix_conflict_args(repo: str, due: FixConflictDue, *, confirm: bool) -> tuple[str, ...]:
    """The args of the fix-conflict Job of `due` with `--confirm` only in mode `on` (#5028)."""
    args = (
        "roadmap",
        "step",
        "fix-conflict",
        "--repo",
        repo,
        "--pull",
        str(due.pull),
        "--head",
        due.head,
    )
    return (*args, "--confirm") if confirm else args


def _attempt_key(due: FixDue | FixConflictDue, attempt: int) -> str:
    return due.key if attempt == 1 else f"{due.key}#{attempt}"


def fix_unit(
    repo: str, due: FixDue, *, attempt: int, confirm: bool, suspend: bool, now: datetime
) -> RunnerUnit:
    """The runner unit of attempt `attempt` of `due`, as the module says."""
    ref = RepoRef(repo)
    return RunnerUnit(
        row=ServiceRow.FIX_CHECKS,
        repo=ref,
        item=due.item,
        args=fix_args(repo, due, confirm=confirm),
        name=ref.unit_name(ServiceRow.FIX_CHECKS, _attempt_key(due, attempt), due.item),
        deadline=fix_checks_deadline(load_settings().roadmap.implement),
        annotations={
            UNIT_KEY_ANNOTATION: due.key,
            ATTEMPT_ANNOTATION: str(attempt),
            CREATED_AT_ANNOTATION: str(int(now.timestamp())),
        },
        suspend=suspend,
    )


def fix_conflict_unit(
    repo: str, due: FixConflictDue, *, attempt: int, confirm: bool, suspend: bool, now: datetime
) -> RunnerUnit:
    """The runner unit of attempt `attempt` of a fix-conflict unit (#5028, #9813, #10536)."""
    ref = RepoRef(repo)
    return RunnerUnit(
        row=ServiceRow.FIX_CONFLICT,
        repo=ref,
        item=due.item,
        args=fix_conflict_args(repo, due, confirm=confirm),
        name=ref.unit_name(ServiceRow.FIX_CONFLICT, _attempt_key(due, attempt), due.item),
        deadline=fix_checks_deadline(load_settings().roadmap.implement),
        annotations={
            UNIT_KEY_ANNOTATION: due.key,
            ATTEMPT_ANNOTATION: str(attempt),
            CREATED_AT_ANNOTATION: str(int(now.timestamp())),
        },
        suspend=suspend,
    )


def conflict_units_ended(
    units_text: str | None, pull: int, base: str, head: str, extra: int
) -> bool:
    """Whether a fix-conflict units record ended `<pull>:<base>:<head>` without resolving."""
    unit = unit_records(units_text).get(f"{pull}:{base}:{head}")
    if unit is None:
        return False
    return not conflict_resolved(unit.outcome) and not unit.goes_on(extra)


def conflict_unit_ended(record: JobRecord, pull: int, base: str, head: str, extra: int) -> bool:
    """Whether the fix-conflict unit for `<pull>:<base>:<head>` ended without resolving (#5028).
    The unit record decides it; `fix_conflict.key` holds the base commit and no branch name
    (#11584)."""
    return conflict_units_ended(record.get(FixConflictRecordKey.UNITS), pull, base, head, extra)


def last_conflict_failure(
    record: JobRecord, pull: int, base: str, head: str
) -> FailureClass | None:
    """The failure class of the last attempt of the fix-conflict unit `<pull>:<base>:<head>`, or None
    when it has none, as for a Job that gave a result line (#11524)."""
    unit = unit_records(record.get(FixConflictRecordKey.UNITS)).get(f"{pull}:{base}:{head}")
    return unit.failure if unit is not None else None


@dataclass(frozen=True)
class _OutcomeEntry:
    outcome: str
    tokens: int | None = None
    reason: str = ""
    failure: FailureClass | None = None


def _result_entry(log: str, step_job: str = _STEP_JOB) -> _OutcomeEntry | None:
    """The result, optional tokens, optional reason and optional failure class of the last result
    line of `step_job` in `log`, or None."""
    for line in reversed(log.splitlines()):
        text = line.strip()
        if not text.startswith("{"):
            continue
        try:
            data: Any = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("job") == step_job and data.get("result"):
            raw_tokens = data.get("tokens")
            tokens = (
                raw_tokens
                if isinstance(raw_tokens, int) and not isinstance(raw_tokens, bool)
                else None
            )
            reason = str(data.get("reason") or "")
            return _OutcomeEntry(str(data["result"]), tokens, reason, class_of(data.get("class")))
    return None


def result_of(log: str, step_job: str = _STEP_JOB) -> str | None:
    """The `result` of the last result line of `step_job` in `log`, or None."""
    entry = _result_entry(log, step_job=step_job)
    return entry.outcome if entry is not None else None


def _count(
    repo: str, result: str, metric: Instrument | None = SERVICE_FIX_CHECKS_JOBS_TOTAL
) -> None:
    if metric is not None:
        emit_primed(metric, 1.0, {"repo": repo, "result": result})


def _attempt(job: ClusterJob) -> int:
    text = job.annotations.get(ATTEMPT_ANNOTATION, "")
    return int(text) if text.isdecimal() else 1


def _pull_of(job: ClusterJob) -> int | None:
    """The pull request of the fix Job `job`, from its unit key `<pr>:<head>:<check>`."""
    pull = job.annotations.get(UNIT_KEY_ANNOTATION, "").split(":", 1)[0]
    return int(pull) if pull.isdecimal() else None


def _retry_at(ended: datetime | None, used: int) -> int:
    """The time (epoch seconds) after which the next attempt may start, after `used` attempts of the
    count: the end of the Job plus the wait of the module, or 0 when the Job has no end time."""
    wait = min(
        CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS * 2 ** (used - 1),
        CONST_ROADMAP_FIX_CHECKS_RETRY_CAP_SECONDS,
    )
    return int((ended + timedelta(seconds=wait)).timestamp()) if ended else 0


def _log_tail(api: ClusterJobs, name: str, container: str) -> str:
    """The tail of the log of `container` in the pod of Job `name`, or empty when the API refuses
    it: a pod that an eviction ended or that never started has no log."""
    try:
        return api.log_tail(name, CONST_ROADMAP_IMPLEMENT_JOB_LOG_LINES, container=container)
    except ClusterJobError:
        return ""


@dataclass(frozen=True)
class _FixSpec:
    component: str
    step_job: str
    job_kind: RoadmapJob
    record_key: FixChecksRecordKey | FixConflictRecordKey
    unit_builder: Callable[..., RunnerUnit]
    head_index: int
    label: str
    wait_setting: str
    max_wait_minutes: int
    metric: Instrument | None = None
    check_head: bool = False


def _result_entry_of_job(
    api: ClusterJobs, name: str, step_job: str = _STEP_JOB
) -> _OutcomeEntry | None:
    """The parsed result entry of Job `name`. On the phases (#3700), `publish` prints it, and
    `prepare` prints it when it ended the round itself."""
    for container in _RESULT_CONTAINERS:
        found = _result_entry(_log_tail(api, name, container), step_job=step_job)
        if found is not None:
            return found
    return None


def _outcome_with_tokens(
    api: ClusterJobs, job: ClusterJob, step_job: str = _STEP_JOB
) -> _OutcomeEntry:
    """The outcome, optional token count, reason and failure class of ended Job `job`: the result
    of its result line, else `deadline` when its deadline ended it, else `error` for a command
    that exited 1, else `none` (#7151, #6359). A Job with no result line has only its end, so its
    class comes from that end (#8188): `timeout` for `deadline`, and for `none` the class of the
    end of its pod, as the implement report gives it. An `error` end is a fault of the job, such
    as a refused checkout, so it holds no class and stays in the ratio of the job grade."""
    found = _result_entry_of_job(api, job.name, step_job=step_job)
    if found is not None:
        return found
    if job.reason == _DEADLINE_REASON:
        return _OutcomeEntry(OUTCOME_DEADLINE, failure=FailureClass.TIMEOUT)
    try:
        pod = api.pod_end(job.name)
    except ClusterJobError:
        pod = PodEnd()
    if pod.exit_status == _ERROR_EXIT:
        return _OutcomeEntry(OUTCOME_ERROR)
    evidence = FailureEvidence(
        exit_status=pod.exit_status,
        container_reason=pod.container_reason,
        pod_reason=pod.reason,
        pod_message=pod.message,
    )
    return _OutcomeEntry(OUTCOME_NONE, failure=classify_failure(evidence))


def _is_moved_head_skip(outcome: str, reason: str) -> bool:
    """Whether `outcome` and `reason` record a moved-head skip, which writes no job result line
    (#6359)."""
    return outcome == FixChecksResult.SKIPPED.value and reason.startswith(_MOVED_HEAD_REASON)


def _log_reported_job(
    job: ClusterJob, repo: str, job_kind: RoadmapJob, entry: _OutcomeEntry
) -> None:
    """Write the `roadmap job result:` line for a reported Job that is an attempt of its job. A
    moved-head skip is none (#6359). A dry run is none either: it judged the pull request and
    wrote nothing, so its line would count a failed attempt for each day that the unit stays due
    in mode `plan` (#8176)."""
    if entry.outcome == _DRY_RUN_RESULT or _is_moved_head_skip(entry.outcome, entry.reason):
        return
    item = job.labels.get(ITEM_LABEL, "")
    seconds = round((job.ended - job.started).total_seconds()) if job.ended and job.started else 0
    attempt = _attempt(job)
    repair_key = (
        "fix_conflict_attempt" if job_kind is RoadmapJob.FIX_CONFLICT else "fix_checks_attempt"
    )
    counts: dict[str, int] = {"attempt": attempt, repair_key: attempt, "seconds": seconds}
    if entry.tokens is not None:
        counts["tokens"] = entry.tokens
    log_job_result(
        job_kind,
        repo,
        int(item) if item.isdecimal() else None,
        entry.outcome,
        failure=entry.failure,
        counts=counts,
        names={"end": job.reason or job.state.value},
        unit=job.name,
    )


def _record_unit(
    store: RoadmapStore | None,
    job: ClusterJob,
    entry: _OutcomeEntry,
    *,
    record_key: FixChecksRecordKey | FixConflictRecordKey = FixChecksRecordKey.UNITS,
    head_index: int = 1,
    unlinked_units: dict[int, str] | None = None,
) -> None:
    """Write the attempt, the outcome, the failure class and the next allowed time of the unit of
    `job` in the record of its item, as the item holds it now, or in `unlinked_units` for a pull
    request with no item. A Job with no unit key writes nothing."""
    key = job.annotations.get(UNIT_KEY_ANNOTATION, "")
    if not key:
        return

    def written(text: str | None) -> str:
        units = unit_records(text)
        held = units.get(key)
        counted_from = held.counted_from if held is not None else 0
        attempt = _attempt(job)
        lost = is_lost(entry.outcome, entry.failure)
        record = UnitRecord(
            attempt=attempt,
            outcome=entry.outcome,
            retry_at=_retry_at(job.ended, attempt - counted_from) if lost else 0,
            failure=entry.failure,
            counted_from=counted_from,
        )
        return with_unit(units, key, record, head_index=head_index)

    item_text = job.labels.get(ITEM_LABEL, "")
    if item_text.isdecimal():
        if store is None:
            return
        # Fresh read: keep a job record that another row wrote before this write.
        item = store.item(int(item_text), fresh=True)
        if item is None:
            return
        store.set_marks(item, {record_key: written(item.job_record.get(record_key))})
        return
    if unlinked_units is not None and (pull := _pull_of(job)) is not None:
        unlinked_units[pull] = written(unlinked_units.get(pull))


def _report(
    api: ClusterJobs,
    repo: str,
    held: Sequence[ClusterJob],
    store: RoadmapStore | None,
    spec: _FixSpec | None = None,
    *,
    unlinked_units: dict[int, str] | None = None,
) -> dict[str, str]:
    """Report each ended fix Job that has no outcome yet, as the module says, and write its unit
    record in `store` (or `unlinked_units` for an unlinked pull request) when given. The record
    goes first: a write that fails leaves the Job with no annotation, so the next round reports
    it again. The outcome of each, by the name of its Job."""
    step_job = spec.step_job if spec is not None else _STEP_JOB
    record_key = spec.record_key if spec is not None else FixChecksRecordKey.UNITS
    head_index = spec.head_index if spec is not None else 1
    job_kind = spec.job_kind if spec is not None else RoadmapJob.FIX_CHECKS
    metric = spec.metric if spec is not None else SERVICE_FIX_CHECKS_JOBS_TOTAL
    reported: dict[str, str] = {}
    for job in held:
        if job.state is JobState.RUNNING or OUTCOME_ANNOTATION in job.annotations:
            continue
        entry = _outcome_with_tokens(api, job, step_job=step_job)
        outcome = entry.outcome
        if store is not None or unlinked_units is not None:
            _record_unit(
                store,
                job,
                entry,
                record_key=record_key,
                head_index=head_index,
                unlinked_units=unlinked_units,
            )
        api.patch_job(job.name, annotations={OUTCOME_ANNOTATION: outcome})
        _log_reported_job(job, repo, job_kind, entry)
        _count(repo, outcome, metric=metric)
        reported[job.name] = outcome
    return reported


def _last_try(jobs: Sequence[ClusterJob], record: UnitRecord | None) -> UnitRecord | None:
    """The last attempt of a unit: from its unit record, or from its last Job in the cluster when
    the record holds an earlier attempt or none. The record of the last attempt wins: it holds the
    failure class and a count that started again, and the annotation of the Job holds neither."""
    if not jobs:
        return record
    last = max(jobs, key=_attempt)
    attempt = _attempt(last)
    if record is not None and record.attempt >= attempt:
        return record
    counted_from = record.counted_from if record is not None else 0
    return UnitRecord(
        attempt=attempt,
        outcome=last.annotations.get(OUTCOME_ANNOTATION, ""),
        retry_at=_retry_at(last.ended, attempt - counted_from),
        counted_from=counted_from,
    )


def _next_attempt(
    jobs: Sequence[ClusterJob],
    outcomes: Mapping[str, str],
    now: datetime,
    extra: int,
    record: UnitRecord | None = None,
) -> int | None:
    """The attempt to create for a unit whose Jobs are `jobs` and whose unit record is `record`,
    or None: 1 with no attempt, else the attempt after the last when the unit goes on with `extra`
    more attempts, after its wait. A unit with a Job in `outcomes`, which this round reported, waits
    for the next round: `record` is older than that report and has no failure class of it (#11524)."""
    if any(job.state is JobState.RUNNING or job.name in outcomes for job in jobs):
        return None
    last = _last_try(jobs, record)
    if last is None:
        return 1
    if not last.goes_on(extra) or now.timestamp() < last.retry_at:
        return None
    return last.attempt + 1


def _of_repo(job: ClusterJob, ref: RepoRef) -> bool:
    labels = job.labels
    return labels.get(OWNER_LABEL) == ref.owner_label and labels.get(REPO_LABEL) == ref.repo_label


def _expire(
    api: ClusterJobs,
    repo: str,
    jobs: Iterable[ClusterJob],
    now: datetime,
    spec: _FixSpec | None = None,
) -> tuple[str, ...]:
    """Delete each fix Job of `jobs` that has waited longer than its row's `max_wait_minutes`,
    of any repository, with a log line. A delete that the API refuses leaves the Job, which holds
    no place, for the next round."""
    label = spec.label if spec is not None else "fix-checks"
    wait_setting = spec.wait_setting if spec is not None else "roadmap.fix_checks.max_wait_minutes"
    limit = (
        spec.max_wait_minutes
        if spec is not None
        else load_settings().roadmap.fix_checks.max_wait_minutes
    )
    metric = spec.metric if spec is not None else SERVICE_FIX_CHECKS_JOBS_TOTAL
    deleted: list[str] = []
    for job in jobs:
        if not stale(job, now):
            continue
        waited = (now - datetime.fromtimestamp(created_at(job), UTC)).total_seconds() // 60
        try:
            api.delete_job(job.name)
        except ClusterJobError as error:
            logger.warning("Could not delete the waiting %s Job %s: %s", label, job.name, error)
            continue
        logger.warning(
            "Deleted the %s Job %s: it waited %d min for a model place, above %s (%d)",
            label,
            job.name,
            waited,
            wait_setting,
            limit,
        )
        _count(repo, "expired", metric=metric)
        deleted.append(job.name)
    return tuple(deleted)


def _starts(
    due: Sequence[FixDue] | Sequence[FixConflictDue],
    held: Sequence[ClusterJob],
    reported: Mapping[str, str],
    now: datetime,
    extra: int,
) -> list[tuple[Any, int]]:
    """The units of `due` to start, with their attempt: at most one for each pull request, and
    none for a pull request whose fix Job runs or waits."""
    live = {_pull_of(job) for job in held if job.state is JobState.RUNNING}
    starts: list[tuple[Any, int]] = []
    for unit_due in due:
        if unit_due.pull in live:
            continue
        attempt = _next_attempt(
            [job for job in held if job.annotations.get(UNIT_KEY_ANNOTATION) == unit_due.key],
            reported,
            now,
            extra,
            unit_records(unit_due.units).get(unit_due.key),
        )
        if attempt is not None:
            starts.append((unit_due, attempt))
            live.add(unit_due.pull)
    return starts


def _current_pull_head(repo: str, pull: int) -> str | None:
    """The current head SHA of open pull request `pull` in `repo`, or None when it is not open
    (#6359)."""
    status = get_github_session().client.get_pull_status(repo, pull)
    return status.head_sha if status.state == "open" else None


def _run_fix_round(
    repo: str,
    due: Sequence[FixDue] | Sequence[FixConflictDue],
    *,
    mode: str,
    spec: _FixSpec,
    now: datetime,
    jobs: ClusterJobs | None = None,
    store: RoadmapStore | None = None,
    head_of: Callable[[int], str | None] | None = None,
    unlinked_units: dict[int, str] | None = None,
    settled: set[int] | None = None,
) -> FixChecksRound:
    """Execute one watch-row round of fix units described by `spec`. The round adds to `settled`
    each due pull request that it holds on purpose, whose head moved, or that got its Job."""
    settled = set() if settled is None else settled
    if mode == "off":
        settled.update(unit_due.pull for unit_due in due)
        return FixChecksRound()
    settings = load_settings().roadmap
    api = jobs or ClusterJobs()
    ref = RepoRef(repo)
    listed = api.list_jobs({COMPONENT_LABEL: spec.component})
    expired = _expire(api, repo, listed, now, spec)
    held = [job for job in listed if _of_repo(job, ref) and job.name not in expired]
    reported = _report(
        api,
        repo,
        held,
        store if mode == "on" else None,
        spec,
        unlinked_units=unlinked_units if mode == "on" else None,
    )
    starts = _starts(due, held, reported, now, settings.implement.continuations_per_item)
    settled.update({unit_due.pull for unit_due in due} - {unit_due.pull for unit_due, _ in starts})
    waiting = oldest_first(job for job in held if waits(job) and not stale(job, now))
    if not starts and not waiting:
        return _logged(spec.label, repo, mode, FixChecksRound(expired=expired, reported=reported))
    read_head = (
        head_of or (lambda pull: _current_pull_head(repo, pull)) if spec.check_head else None
    )
    queue = _Queue(api, repo, model_slots(api, now=now), metric=spec.metric)
    resumed = queue.resume(waiting)
    for unit_due, attempt in starts:
        try:
            moved = read_head is not None and read_head(unit_due.pull) != unit_due.head
        except (GitHubOperationError, GitHubRateLimitError, GitHubNotFoundError, OSError) as exc:
            logger.warning(
                "Could not read pull request #%d head for %s: %s", unit_due.pull, repo, exc
            )
            continue
        if moved:
            settled.add(unit_due.pull)
            logger.info(
                "Skipping %s unit %s: pull request #%d head moved from %s",
                spec.label,
                unit_due.key,
                unit_due.pull,
                unit_due.head,
            )
            continue
        unit = spec.unit_builder(
            repo, unit_due, attempt=attempt, confirm=mode == "on", suspend=queue.full, now=now
        )
        queue.start(unit)
        settled.add(unit_due.pull)
    return _logged(
        spec.label,
        repo,
        mode,
        FixChecksRound(
            created=tuple(queue.created),
            queued=tuple(queue.queued),
            existed=tuple(queue.existed),
            resumed=resumed,
            expired=expired,
            reported=reported,
        ),
    )


def run_fix_checks_round(
    repo: str,
    due: Sequence[FixDue],
    *,
    now: datetime,
    jobs: ClusterJobs | None = None,
    store: RoadmapStore | None = None,
    head_of: Callable[[int], str | None] | None = None,
    settled: set[int] | None = None,
) -> FixChecksRound:
    """One round of the fix-checks units of `repo`, after a tick of the watch row that found the
    units `due`, as the module says. In mode `on` the round writes the unit record of each Job
    that it reports in `store`. It adds to `settled` each due pull request that it holds on purpose,
    whose head moved, or that got its Job. So the caller knows which pull requests got none because
    the round ended with an exception or GitHub did not give the head (#11681).

    Raises ClusterJobError when the Kubernetes API refuses a call or CronJob `devops-cli-runner` is
    missing, and ConfigurationError when the limits of a fix Job do not nest.
    """
    settings = load_settings().roadmap
    spec = _FixSpec(
        component=FIX_CHECKS_COMPONENT,
        step_job=_STEP_JOB,
        job_kind=RoadmapJob.FIX_CHECKS,
        record_key=FixChecksRecordKey.UNITS,
        unit_builder=fix_unit,
        head_index=1,
        label="fix-checks",
        wait_setting="roadmap.fix_checks.max_wait_minutes",
        max_wait_minutes=settings.fix_checks.max_wait_minutes,
        metric=SERVICE_FIX_CHECKS_JOBS_TOTAL,
        check_head=True,
    )
    return _run_fix_round(
        repo,
        due,
        mode=settings.fix_checks.mode,
        spec=spec,
        now=now,
        jobs=jobs,
        store=store,
        head_of=head_of,
        settled=settled,
    )


def run_fix_conflict_round(
    repo: str,
    due: Sequence[FixConflictDue],
    *,
    now: datetime,
    jobs: ClusterJobs | None = None,
    store: RoadmapStore | None = None,
    unlinked_units: dict[int, str] | None = None,
) -> FixChecksRound:
    """One round of the fix-conflict units of `repo`, launched through `job_launcher` (#5028)."""
    settings = load_settings().roadmap
    spec = _FixSpec(
        component=FIX_CONFLICT_COMPONENT,
        step_job=_CONFLICT_STEP_JOB,
        job_kind=RoadmapJob.FIX_CONFLICT,
        record_key=FixConflictRecordKey.UNITS,
        unit_builder=fix_conflict_unit,
        head_index=2,
        label="fix-conflict",
        wait_setting="roadmap.fix_conflict.max_wait_minutes",
        max_wait_minutes=settings.fix_conflict.max_wait_minutes,
        metric=None,
    )
    return _run_fix_round(
        repo,
        due,
        mode=settings.fix_conflict.mode,
        spec=spec,
        now=now,
        jobs=jobs,
        store=store,
        unlinked_units=unlinked_units,
    )


def round_failed(
    repo: str,
    error: Exception,
    *,
    metric: Instrument | None = SERVICE_FIX_CHECKS_JOBS_TOTAL,
    label: str = "fix-checks",
) -> FixChecksRound:
    """Log and count the error that stopped a fix round of `repo`: the Kubernetes API
    refused a call, the CronJob is missing, or the limits of a fix Job do not nest. The watch row
    goes on with an empty round (#6018, #5028)."""
    logger.warning("The %s round of %s stopped: %s", label, repo, error)
    _count(repo, ROUND_ERROR, metric=metric)
    return FixChecksRound()


class _Queue:
    """The places of the model limit for the fix Jobs of one repository in one round: the round
    resumes the waiting fix Jobs of the repository, oldest first, and then starts each new Job,
    suspended while no place is free or a fix Job of the repository still waits."""

    def __init__(
        self,
        api: ClusterJobs,
        repo: str,
        slots: ModelSlots,
        *,
        metric: Instrument | None = SERVICE_FIX_CHECKS_JOBS_TOTAL,
    ) -> None:
        self.api = api
        self.repo = repo
        self.free = slots.for_fix
        self.metric = metric
        self.waiting = 0
        self.created: list[str] = []
        self.queued: list[str] = []
        self.existed: list[str] = []
        self._cronjobs: dict[str, dict[str, Any]] = {}

    @property
    def full(self) -> bool:
        """Whether a new Job of the repository must wait suspended."""
        return self.free <= 0 or self.waiting > 0

    def resume(self, waiting: Sequence[ClusterJob]) -> tuple[str, ...]:
        """Resume the waiting fix Jobs `waiting` of the repository while a place is free, in
        their order."""
        resumed: list[str] = []
        for job in waiting:
            if self.free <= 0:
                self.waiting += 1
                continue
            self.api.patch_job(job.name, suspend=False)
            _count(self.repo, "resumed", metric=self.metric)
            resumed.append(job.name)
            self.free -= 1
        return tuple(resumed)

    def start(self, unit: RunnerUnit) -> None:
        """Create the Job of `unit`. A 409 finds the Job of the same unit name."""
        if is_service_poll_paused():
            return
        template = unit.template
        cronjob = self._cronjobs.get(template.cronjob)
        if cronjob is None:
            cronjob = self.api.cronjob(template)
            self._cronjobs[template.cronjob] = cronjob
        try:
            name = launch(self.api, unit, cronjob=cronjob)
        except ClusterJobExistsError:
            _count(self.repo, "existed", metric=self.metric)
            self.existed.append(unit.name)
            return
        if unit.suspend:
            _count(self.repo, "queued", metric=self.metric)
            self.queued.append(name)
            self.waiting += 1
            return
        _count(self.repo, "created", metric=self.metric)
        self.created.append(name)
        self.free -= 1


def _logged(label: str, repo: str, mode: str, result: FixChecksRound) -> FixChecksRound:
    """Log what the round did, and give `result`."""
    reported = result.reported
    logger.info(
        "The %s units of %s (mode %s): created %s, queued %s, existed %s, resumed %s, "
        "expired %s, reported %s",
        label,
        repo,
        mode,
        ",".join(result.created) or "none",
        ",".join(result.queued) or "none",
        ",".join(result.existed) or "none",
        ",".join(result.resumed) or "none",
        ",".join(result.expired) or "none",
        ",".join(f"{name}={outcome}" for name, outcome in reported.items()) or "none",
    )
    return result


__all__ = [
    "OUTCOME_DEADLINE",
    "OUTCOME_ERROR",
    "OUTCOME_NONE",
    "ROUND_ERROR",
    "FixChecksRound",
    "FixConflictDue",
    "FixDue",
    "UnitRecord",
    "class_of",
    "conflict_resolved",
    "conflict_unit_ended",
    "conflict_units_ended",
    "fix_args",
    "fix_checks_deadline",
    "fix_conflict_args",
    "fix_conflict_unit",
    "fix_unit",
    "is_lost",
    "last_conflict_failure",
    "result_of",
    "round_failed",
    "run_fix_checks_round",
    "run_fix_conflict_round",
    "unit_records",
    "units_text",
    "with_unit",
]
