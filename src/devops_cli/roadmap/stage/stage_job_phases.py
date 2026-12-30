"""The stage Job on the phases `prepare`, `agent` and `publish` of one run folder (#6705).

`devops roadmap stage --job-item <n> --confirm --phase <phase> --work <folder>` runs one phase. The
Job of CronJob `roadmap-stage` runs the three phases as three containers (#6814).

- `prepare` (App key, no model call) reads the round of the item and makes the writes of
  `StageWriter.begin`. It decides what needs no model: the CI job-time premise, the false premise
  of the body probe and the blocker of an open plan. A failed GitHub read fails the item with the
  class `ci_infra`, as on `main`. A decision that ends the run checks in, and the state file says
  so. Else it makes a full clone at the staged commit (`clone_for_agent`), commits `.openspec.yaml`
  of the change folder with its own date, writes the state file in `state/` and the inputs of the
  agent in `work/`.
- `agent` (model key only) makes the checkout ready (the branch, `pre-commit --version`, the git
  hooks), runs the stock `Coder` agent of `stage_agent.py` in the clone, and writes the patch of
  the change folder from the base and a `StageOutcome`.
- `publish` (App key) reads the state file and the outputs of the agent as data, and decides
  each end with its own checks, as `publish_stage_job` says: the security refusals and `openspec
  validate --strict` of the change.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum  # noqa: F401
from functools import partial
from pathlib import Path
from typing import Any, Final

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, NonNegativeInt, ValidationError
from pydantic_ai import Agent, capture_run_messages
from pydantic_ai.exceptions import (
    AgentRunError,
    ModelAPIError,
    ModelHTTPError,
    RunTimedOut,
    UnexpectedModelBehavior,
)
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.usage import UsageLimits
from pydantic_ai.workspaces import WorkspaceError

from devops_cli.ai.client.models import AIClientError, AICredentialsError, spend_limit_error
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_GH_ISSUE_STATE_REASON_REOPENED,
    CONST_GITHUB_AGENT_REFUSED_ENV,
    CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS,
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    CONST_ROADMAP_PHASE_OUTCOME_FILE,
    CONST_ROADMAP_PHASE_PATCH_MAX_BYTES,
    CONST_ROADMAP_PHASE_STATE_FILE,
    CONST_ROADMAP_PHASE_SUMMARY_FILE,
    CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME,
    CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS,
    CONST_ROADMAP_STAGE_ALERT_RANGE_STEP,
    CONST_ROADMAP_STAGE_GITHUB_DIR,
    CONST_ROADMAP_STAGE_PLAN_CHECK_MIN_SECONDS,
    CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
    CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS,
    CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES,
    CONST_ROADMAP_STAGE_REFUSED_PROBLEM_MAX_CHARS,
    publish_token_permissions,
)
from devops_cli.config.settings import RoadmapStageConfig, load_settings
from devops_cli.core import clock
from devops_cli.core.process import finds_github_login, token_permissions_scope
from devops_cli.exceptions import (
    DevOpsCLIError,
    GitHubOperationError,
    GitOperationError,
    RoadmapStageError,
)
from devops_cli.exceptions.roadmap import PhaseOutputError, PublishRefusedError
from devops_cli.exceptions.tools import DependencyError, ToolExecutionError
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.output import print_muted
from devops_cli.roadmap.agent_run import RunTrace, bounded_text, ensure_agent_run_context
from devops_cli.roadmap.attempt_evaluation import PhaseFact, RunFacts, build_run_facts
from devops_cli.roadmap.attempt_kill import AttemptKill, AttemptKilled, kill_of, sigterm_raises
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.checkout import CheckoutJob, current_attempt
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.failure import FailureClass, StepName
from devops_cli.roadmap.item_comments import HeldComment, held_comments
from devops_cli.roadmap.job_result import AttemptContext, attempt_context, item_effort, job_brain
from devops_cli.roadmap.phases.agent import (
    environment,
    pre_commit,
    repository_warnings,
    trusted_config,
)
from devops_cli.roadmap.phases.brain import (
    RunBrain,
    brain_task,
    hand_over_brain,
    prepare_brain,
    publish_brain,
)
from devops_cli.roadmap.phases.files import (
    AgentSummary,
    RunFolders,
    read_output,
    read_run_file,
    write_json,
)
from devops_cli.roadmap.phases.patch import write_patch
from devops_cli.roadmap.phases.publish import NewTree, git_call, publish_branch
from devops_cli.roadmap.planned import PlannedChanges, open_plan_creates
from devops_cli.roadmap.refine.refine import stage_comment_text
from devops_cli.roadmap.refine.refine_investigation import task_window
from devops_cli.roadmap.shared_state import RequestWindows, install_shared_windows
from devops_cli.roadmap.stage.stage import (
    ITEM_ERRORS,
    Blocked,
    FalsePremise,
    QuietAlert,
    Rejection,
    StageApplied,
    StageAttempt,
    StagedChange,
    StageFailure,
    StagePlan,
    StageTarget,
    StageWriter,
    item_failure,
    item_left,
    job_time_decision,
    openspec_tool,
    parse_filters,
    plan_body_hash,
    plan_defects,
    read_stage_round,
)
from devops_cli.roadmap.stage.stage_agent import StageRunLog, build_stage_agent
from devops_cli.roadmap.stage.stage_candidate import plan_texts
from devops_cli.roadmap.stage.stage_end import StageEnd
from devops_cli.roadmap.stage.stage_engine import StageEngine, select_stage_engine
from devops_cli.roadmap.stage.stage_engine_kilo import run_kilo_stage_agent
from devops_cli.roadmap.stage.stage_github_snapshot import write_github_snapshot
from devops_cli.roadmap.stage.stage_job import (
    BUDGET_SETTING,
    StageJobExit,
    StageJobRun,
    check_in,
    deadline_end,
    finish_stage_job,
    job_clone,
    job_time_budget,
    known_job,
    require_job_token_scope,
    stage_error_end,
)
from devops_cli.roadmap.stage.stage_phases import clone_at_base, clone_for_agent, target_of
from devops_cli.roadmap.stage.stage_plan_checks import (
    AlertFacts,
    PrometheusFacts,
    alert_facts,
    alert_firing,
    alert_name,
    alert_prometheus,
    citation_findings,
    false_premise,
    is_incident_body,
    merged_fixes,
    secret_findings,
    text_findings,
)
from devops_cli.roadmap.stage.stage_plan_review import (
    WrittenPlan,
    plan_changed,
    read_plan,
    review_plan,
)
from devops_cli.roadmap.stage.stage_probe import blocked_by, probe_premise
from devops_cli.roadmap.stage.stage_rejected import reasons_of
from devops_cli.roadmap.stage.stage_validate import validate_change
from devops_cli.roadmap.stores.store import Item, PremiseRecordKey, RoadmapStore, StageRecordKey
from devops_cli.roadmap.time_budget import TimeBudget
from devops_cli.roadmap.workspace_timeouts import WORKSPACE_TOOL_NAMES
from devops_cli.security.sanitizer import mask_secrets

_GIT_OPERATION: Final[str] = "roadmap.stage.phases"
_CODER_PROMPT: Final[str] = "roadmap_stage_coder.md"
# The result of the plan of one item, as `StageWriter.settle` writes it.
PlanResult = StagedChange | Blocked | FalsePremise | QuietAlert | StageFailure


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class StageState(_Model):
    """`state/state.json`, which `prepare` writes and only `publish` reads (#6705).

    It holds the repository, the item, the Job that the settings name and whether the check-out
    of the item named it at the start of the Job (`known`). For a run that goes on, it holds the
    target of the item (its branch, its change folder and the draft that a re-stage replaces), the
    base (the staged commit), the lease of the push, the default branch, the date of the change,
    the identity of the commits, the rejection of the item, the end time of the time budget, the
    GitHub requests that `prepare` sent, what `StageWriter.begin` wrote, and what the run got of the
    project brain. `ended` says that a decision of `prepare` ended the run with the exit code `end`
    and `result`: the agent phase then has no inputs, and `publish` writes nothing."""

    repo: str
    item: int
    job: str | None = None
    known: bool = False
    attempt: int | None = None
    ended: bool = False
    end: StageJobExit | None = None
    result: str = ""
    target: StageTarget | None = None
    change: str = ""
    base: str = ""
    lease: str = ""
    default: str = ""
    created: date | None = None
    identity: tuple[str, str] = ("", "")
    rejection: Rejection | None = None
    deadline: AwareDatetime | None = None
    requests: int = 0
    begun: StageApplied = Field(default_factory=StageApplied)
    engine: StageEngine = StageEngine.CODER
    brain: RunBrain | None = None


class AgentComment(_Model):
    """One comment of the item that the stage agent reads whole: its number, its author, its time,
    its text with each secret masked, and its page."""

    number: int
    author: str
    at: AwareDatetime
    text: str
    url: str | None = None

    @classmethod
    def of(cls, held: HeldComment) -> AgentComment:
        return cls(number=held.number, author=held.author, at=held.at, text=held.text, url=held.url)


class StageAgentInput(_Model):
    """`work/input.json`, the inputs of the agent phase (#6705): the repository, the item with its
    whole body and each comment, the base, the default branch, the branch, the change folder, the
    reason of a rejected plan, the end time of the time budget, and what the run got of the project
    brain."""

    repo: str
    item: int
    title: str
    url: str
    body: str
    comments: tuple[AgentComment, ...] = ()
    base: str
    default: str
    branch: str
    change: str
    rejected: str | None = None
    deadline: AwareDatetime
    engine: StageEngine = StageEngine.CODER
    attempt: int | None = None
    alert: AlertFacts | None = None
    refused: str | None = None
    brain: RunBrain | None = None


def _write_state(folders: RunFolders, state: StageState) -> None:
    write_json(folders.state / CONST_ROADMAP_PHASE_STATE_FILE, state)


def _with_result(
    plan: StagePlan, result: PlanResult, seconds: float, *, engine: str | None = None
) -> StagePlan:
    """`plan`, the plan of the reads, with the `result` of its item and the attempt."""
    if isinstance(result, StageFailure):
        number, target_item = result.number, result.item
    else:
        target_item = result.target.item
        number = target_item.number
    attempt = StageAttempt(
        number, seconds=round(seconds), effort=item_effort(target_item), engine=engine
    )
    plan = replace(plan, attempts=(attempt,))
    if isinstance(result, StageFailure):
        return replace(plan, failed=(*plan.failed, result))
    if isinstance(result, FalsePremise):
        return replace(plan, premise=(result,))
    if isinstance(result, Blocked):
        return replace(plan, blocked=(result,))
    if isinstance(result, QuietAlert):
        return replace(plan, closed=(result,))
    return replace(plan, ready=(result,))


class _Reads:
    """What `prepare` reads for the agent when no decision ends the run."""

    def __init__(self, comments: tuple[HeldComment, ...], alert: AlertFacts | None) -> None:
        self.comments = comments
        self.alert = alert


def guard_recorded_premise(target: StageTarget) -> FalsePremise | None:
    """Guard against re-judging premise at stage start when `premise.verdict` holds (#5508)."""
    record = target.item.job_record
    verdict = record.get(PremiseRecordKey.VERDICT)
    if verdict is None:
        return None
    recorded_hash = record.get(PremiseRecordKey.BODY_HASH)
    outside_hash, _ = body_hashes(target.item.body)
    if recorded_hash is not None and recorded_hash != outside_hash:
        return None
    if verdict == "reject":
        rule = record.get(PremiseRecordKey.RULE) or "premise_reject"
        reason = record.get(PremiseRecordKey.REASON) or f"rule `{rule}`."
        return FalsePremise(target, (reason,), finder="triage")
    return None


def _decide(
    store: RoadmapStore,
    repo: str,
    clone: Path,
    plan: StagePlan,
    planned: PlannedChanges,
    target: StageTarget,
    *,
    now: datetime,
) -> PlanResult | _Reads | None:
    """The decision of `prepare` on `target`, or the reads of the agent when none ends the run:
    the CI job-time premise, then the comments of the item, the probe of its body for a false
    premise, and the paths that the open plans create for a blocker, in the order of the planner,
    and then the facts of the alert of an incident issue, which close the item when the alert is
    quiet and a merged fix names it (#10319).
    A failed read of one of them fails the item, as the planner fails it. None
    for an item that is no issue of the repository now, which has no result (`item_left`)."""
    if (recorded := guard_recorded_premise(target)) is not None:
        return recorded
    decided = job_time_decision(repo, target)
    if decided is not None:
        return decided
    try:
        comments = held_comments(store.comments_on(target.item.number))
        probe = probe_premise(clone, plan.sha, target.item.body)
        if probe.false_premises:
            return FalsePremise(target, probe.false_premises)
        creates = open_plan_creates(store, clone, planned, operation=_GIT_OPERATION)
    except AICredentialsError:
        raise
    except ITEM_ERRORS as exc:
        return None if item_left(exc, target.item) else item_failure(target, exc)
    paths = tuple(path for path in probe.missing if path in creates)
    if blockers := blocked_by(paths, creates):
        return Blocked(target, blockers, paths)
    try:
        alert = _alert_of(repo, clone, plan.sha, target, now=now)
    except ITEM_ERRORS as exc:
        return None if item_left(exc, target.item) else item_failure(target, exc)
    if isinstance(alert, QuietAlert):
        return alert
    return _Reads(comments, alert)


def _alert_of(
    repo: str, clone: Path, sha: str, target: StageTarget, *, now: datetime
) -> AlertFacts | QuietAlert | None:
    """The facts of the alert of `target`, or None for an item that reports no alert. A quiet alert
    that a merged fix names is a `QuietAlert`, which closes the item. The job closes no issue that
    a person reopened, and no issue whose text only quotes an incident.

    The read of Alertmanager raises `ServiceRequestError` when Alertmanager does not answer and
    `ConfigurationError` when `roadmap.incident.alertmanager_url` is unset, so a run that cannot
    read the firing state plans no item. After the close decision the read of Prometheus adds the
    alerting rule of the alert and the series of its expression (#12054), and a failed read raises
    as the read of Alertmanager does."""
    if (name := alert_name(target.item.body)) is None:
        return None
    firing = alert_firing(load_settings().roadmap.incident.alertmanager_url, name)
    client = get_github_session().client
    facts = alert_facts(
        client, clone, sha, repo=repo, number=target.item.number, name=name, firing=firing
    )
    closable = (
        not firing
        and is_incident_body(target.item.body)
        and target.item.state_reason != CONST_GH_ISSUE_STATE_REASON_REOPENED
    )
    if closable and (fixes := merged_fixes(facts.changes)):
        return QuietAlert(target, alert=name, changes=fixes)
    prometheus = alert_prometheus(load_settings().prometheus.url, name, now=now)
    return AlertFacts(
        name=facts.name,
        filed=facts.filed,
        changes=facts.changes,
        firing=facts.firing,
        prometheus=prometheus,
    )


def _refused_plan(item: Item) -> str | None:
    """The findings that refused the last plan of `item`, or None. They hold for the body that
    that plan came from."""
    record = item.job_record
    if record.get(StageRecordKey.FAILED_CLASS) != FailureClass.PLAN_DEFECT.value or record.get(
        StageRecordKey.PLAN_DEFECTS_BODY
    ) != plan_body_hash(item):
        return None
    detail = record.get(StageRecordKey.FAILED_DETAIL) or ""
    return detail[:CONST_ROADMAP_STAGE_REFUSED_PROBLEM_MAX_CHARS] or None


def _rejected_reason(store: RoadmapStore, plan: StagePlan, target: StageTarget) -> str | None:
    """The reason of the rejected plan of `target`, as the plan request holds it."""
    number = target.item.number
    for found in plan.rejections:
        if found.number == number:
            return stage_comment_text(found.comment)
    return reasons_of(store, [target.item]).get(number)


class _Prepare:
    """One run of `prepare`, as `prepare_stage_job` says."""

    def __init__(
        self,
        store: RoadmapStore,
        folders: RunFolders,
        *,
        repo: str,
        item: int,
        settings: RoadmapStageConfig,
        windows: RequestWindows | None,
        known: bool,
        attempt: int | None = None,
        deadline: datetime,
        now: datetime | None,
    ) -> None:
        self.store = store
        self.folders = folders
        self.repo = repo
        self.item = item
        self.settings = settings
        self.windows = windows
        self.known = known
        self.attempt = attempt
        self.deadline = deadline
        self.now = now
        self.engine = select_stage_engine(
            item,
            settings.job,
            engine=settings.engine,
            engine_share=settings.engine_share,
        )

    def finish(self, plan: StagePlan, applied: StageApplied) -> StageJobRun:
        return finish_stage_job(
            self.store,
            repo=self.repo,
            item=self.item,
            job=self.settings.job,
            windows=self.windows,
            plan=plan,
            applied=applied,
            now=self.now,
            known=self.known,
        )

    def run(self, clone: Path) -> StageJobRun | None:
        """Read the round in `clone`, decide or hand the run on: the end of a run that a
        decision ended, or None for a run that the agent phase takes."""
        writer = StageWriter(self.store, clone, now=self.now)
        read = read_stage_round(
            self.store,
            repo=self.repo,
            source=clone,
            filters=parse_filters(()),
            limit=self.settings.limit,
            item_number=self.item,
            now=self.now,
            job=self.settings.job,
        )
        plan = read.plan
        writer.begin(plan, {target.item.number for target in read.selected})
        if not read.selected:
            return self.finish(plan, writer.applied())
        target = read.selected[0]
        started = clock.monotonic()
        decided = _decide(
            self.store,
            self.repo,
            clone,
            plan,
            read.planned,
            target,
            now=self.now or datetime.now(UTC),
        )
        if decided is None:
            return self.finish(plan, writer.applied())
        if not isinstance(decided, _Reads):
            writer.settle(target, decided)
            plan = _with_result(
                plan, decided, clock.monotonic() - started, engine=self.engine.value
            )
            return self.finish(plan, writer.applied())
        self.hand_on(clone, plan, read.planned, target, decided, writer.applied())
        return None

    def hand_on(
        self,
        source: Path,
        plan: StagePlan,
        planned: PlannedChanges,
        target: StageTarget,
        reads: _Reads,
        begun: StageApplied,
    ) -> None:
        """Clone at the staged commit, commit `.openspec.yaml` of the change folder, and write the
        state file and the inputs of the agent."""
        number = target.item.number
        identity = (
            git_call(source, "config", "user.name").strip(),
            git_call(source, "config", "user.email").strip(),
        )
        clone = clone_for_agent(
            self.folders.work,
            self.repo,
            issue=number,
            branch=target.branch,
            base=plan.sha,
            identity=identity,
        )
        created = (self.now or datetime.now(UTC)).date()
        meta = clone.path / CONST_OPENSPEC_CHANGES_DIR / target.change / ".openspec.yaml"
        meta.parent.mkdir(parents=True, exist_ok=True)
        meta.write_text(f"schema: spec-driven\ncreated: {created.isoformat()}\n", encoding="utf-8")
        git_call(clone.path, "add", "--", f"{CONST_OPENSPEC_CHANGES_DIR}/{target.change}")
        git_call(clone.path, "commit", "--quiet", "-m", f"docs(spec): scaffold #{number}")
        write_github_snapshot(
            self.folders.work / CONST_ROADMAP_STAGE_GITHUB_DIR,
            repo=self.repo,
            item=target.item,
        )
        # The name of the Workflow is the hash of the text of the item, so the attempt tells two runs
        # of one text apart.
        name = f"{self.settings.job}-{self.attempt or 1}" if self.settings.job else ""
        brain = prepare_brain(
            self.folders,
            clone.path,
            repo=self.repo,
            title=target.item.title,
            body=target.item.body,
            run=name,
        )
        rejection = next((r for r in plan.rejections if r.number == number), None)
        write_json(
            self.folders.work / CONST_ROADMAP_PHASE_INPUT_FILE,
            StageAgentInput(
                repo=self.repo,
                item=number,
                title=target.item.title,
                url=target.item.url,
                body=target.item.body,
                comments=tuple(AgentComment.of(held) for held in reads.comments),
                base=plan.sha,
                default=planned.default,
                branch=target.branch,
                change=target.change,
                rejected=_rejected_reason(self.store, plan, target),
                deadline=self.deadline,
                engine=self.engine,
                attempt=self.attempt,
                alert=reads.alert,
                refused=_refused_plan(target.item),
                brain=brain,
            ),
        )
        _write_state(
            self.folders,
            StageState(
                repo=self.repo,
                item=self.item,
                job=self.settings.job,
                known=self.known,
                attempt=self.attempt,
                target=target,
                change=target.change,
                base=plan.sha,
                lease=clone.lease,
                default=clone.default,
                created=created,
                identity=identity,
                rejection=rejection,
                deadline=self.deadline,
                requests=self.windows.spent() if self.windows is not None else 0,
                begun=begun,
                engine=self.engine,
                brain=brain,
            ),
        )


def prepare_stage_job(
    store: RoadmapStore,
    folders: RunFolders,
    *,
    repo: str,
    item: int,
    source: Path | str | None = None,
    now: datetime | None = None,
) -> StageJobRun | None:
    """`prepare` of the stage Job of item `item` of `repo` on the run folder `folders`, as the
    module says. `source` is a clone to read the round in; without it, the Job makes a blobless
    clone. `now` is the time of the records, the time of the system without it.

    The end of the run when a decision of `prepare` ended it, with its check-in and the state
    file that says so, or None when the agent phase takes the run. Raises as the other phases do."""
    require_job_token_scope(repo)
    with token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS):
        from devops_cli.core.process import acts_as_github_app

        settings = load_settings().roadmap.stage
        windows = install_shared_windows(repo, optional=not acts_as_github_app())
        known = known_job(store, item, settings.job)
        # Fresh read: count the attempt at the start of the prepare phase.
        attempt = (
            current_attempt(store.item(item, fresh=True), CheckoutJob.STAGE) if known else None
        )
        at = now or datetime.now(UTC)
        seconds = job_time_budget(settings.time_budget_seconds, settings.job_deadline, at)

        def ended(run: StageJobRun) -> StageJobRun:
            _write_state(
                folders,
                StageState(
                    repo=repo,
                    item=item,
                    job=settings.job,
                    known=known,
                    attempt=attempt,
                    ended=True,
                    end=run.exit_code,
                    result=run.result,
                    requests=windows.spent() if windows is not None else 0,
                ),
            )
            return run

        if seconds <= 0:
            return ended(
                deadline_end(store, repo, item, settings.job, windows, None, now, known=known)
            )
        time_budget = TimeBudget.start(seconds, BUDGET_SETTING)
        prepare = _Prepare(
            store,
            folders,
            repo=repo,
            item=item,
            settings=settings,
            windows=windows,
            known=known,
            attempt=attempt,
            deadline=at + timedelta(seconds=seconds),
            now=now,
        )
        try:
            with sigterm_raises():
                run = prepare.run(Path(source) if source is not None else job_clone(repo))
        except AttemptKilled as killed:
            kill = kill_of(time_budget, killed)
            if kill is AttemptKill.EVICTED:
                return ended(StageJobRun(StageJobExit.EVICTED, kill.value, windows, kill=kill))
            return ended(
                deadline_end(store, repo, item, settings.job, windows, kill, now, known=known)
            )
        except AICredentialsError:
            raise
        except DevOpsCLIError as exc:
            return ended(
                stage_error_end(exc, store, repo, item, settings.job, windows, known=known)
            )
        return None if run is None else ended(run)


# The errors that stop a run of the stage agent, and that `_end_of` reads.
_RUN_ERRORS: Final = (AgentRunError, DevOpsCLIError, WorkspaceError, OSError)


class StageOutcome(_Model):
    """`out/outcome.json` of the agent phase (#6705): the end and fixed counts of the run. It
    holds no text of the model."""

    end: StageEnd
    requests: NonNegativeInt = 0
    tool_calls: NonNegativeInt = 0
    input_tokens: NonNegativeInt = 0
    output_tokens: NonNegativeInt = 0
    seconds: NonNegativeInt = 0
    facts: RunFacts | None = None
    # The proposals files for the project brain that the wrapper refused (#9695).
    brain_dropped: NonNegativeInt = 0
    # What the spend ledger tallied for the run, as the result line of refine holds it (#9645).
    # A run with no counted model request leaves each of them None.
    cost_usd_micros: NonNegativeInt | None = None
    models: NonNegativeInt | None = None
    input_tokens_p50: NonNegativeInt | None = None
    input_tokens_max: NonNegativeInt | None = None
    model: str | None = None
    route: str | None = None


def _refuse_credentials() -> None:
    """Refuse a process that holds the App key, a GitHub token, or a gh login (#6705)."""
    held = sorted(
        name for name in CONST_GITHUB_AGENT_REFUSED_ENV if os.environ.get(name, "").strip()
    )
    if held:
        raise RoadmapStageError(
            MESSAGES.roadmap.stage_agent_phase_key_refused.format(names=", ".join(held))
        )
    if finds_github_login():
        raise RoadmapStageError(MESSAGES.roadmap.stage_agent_phase_login_refused)


def stage_task(inputs: StageAgentInput, github: Path, warnings: tuple[str, ...]) -> str:
    """The user message of the agent: the task, the item and its comments as data, the folder of
    the GitHub snapshot, the project brain, the alert of an incident issue, and each warning of the
    repository."""
    texts = MESSAGES.roadmap
    parts = [
        texts.stage_agent_task.format(
            number=inputs.item,
            repo=inputs.repo,
            change=f"{CONST_OPENSPEC_CHANGES_DIR}/{inputs.change}",
            default=inputs.default,
        )
    ]
    if inputs.rejected:
        parts.append(texts.stage_agent_task_rejected.format(reason=inputs.rejected))
    parts.append(texts.agent_task_item.format(title=inputs.title, body=inputs.body))
    parts.extend(
        texts.stage_agent_task_comment.format(
            author=comment.author, at=comment.at.isoformat(), text=comment.text
        )
        for comment in inputs.comments
    )
    parts.append(texts.stage_agent_task_github.format(folder=github))
    parts.extend(brain_task(inputs.brain))
    if inputs.alert is not None:
        filed = inputs.alert.filed
        parts.append(
            texts.stage_agent_task_alert.format(
                alert=inputs.alert.name,
                since=""
                if filed is None
                else texts.stage_agent_task_alert_since.format(filed=filed.date().isoformat()),
                changes="\n".join(inputs.alert.changes) or texts.stage_agent_task_alert_no_change,
                state=texts.stage_agent_task_alert_firing
                if inputs.alert.firing
                else texts.stage_agent_task_alert_quiet,
            )
        )
    if inputs.alert is not None and inputs.alert.prometheus is not None:
        parts.append(_prometheus_task(inputs.alert.name, inputs.alert.prometheus))
    if inputs.refused is not None:
        parts.append(texts.stage_agent_task_refused.format(findings=inputs.refused))
    parts.extend(warnings)
    return "\n\n".join(parts)


def _prometheus_task(alert: str, facts: PrometheusFacts) -> str:
    """The part of the task of the agent that holds the alerting rules named `alert` and the
    series of their expressions from Prometheus (#12054), with the rule against a live read of a
    series that the text holds. A truncated text holds only the series that the limit kept, so the
    rule then covers the series that the text shows."""
    texts = MESSAGES.roadmap
    if not facts.rules:
        return texts.stage_agent_task_prometheus_no_rule.format(alert=alert)
    parts: list[str] = []
    if facts.truncated:
        parts.append(
            texts.stage_agent_task_prometheus_truncated.format(
                series=CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES,
                chars=CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS,
            )
        )
    for found in facts.rules:
        if found.text:
            template = texts.stage_agent_task_prometheus
        elif found.had_series:
            template = texts.stage_agent_task_prometheus_series_omitted
        else:
            template = texts.stage_agent_task_prometheus_no_series
        parts.append(
            template.format(
                expression=found.expression,
                series=found.text,
                days=CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS,
                step=CONST_ROADMAP_STAGE_ALERT_RANGE_STEP,
            )
        )
    if any(found.text for found in facts.rules):
        rule = (
            texts.stage_agent_task_prometheus_rule_truncated
            if facts.truncated
            else texts.stage_agent_task_prometheus_rule
        )
        parts.append(rule)
    return "\n\n".join(parts)


def _check_branch(clone: Path, inputs: StageAgentInput) -> None:
    """Raise `RoadmapStageError` unless `clone` is on the plan branch. The branch starts at the
    staged commit, which may lag `origin/<default>` by design: publish pushes on that base."""
    branch = git(clone, "rev-parse", "--abbrev-ref", "HEAD", operation=_GIT_OPERATION)
    if branch != inputs.branch:
        raise RoadmapStageError(
            MESSAGES.roadmap.stage_agent_wrong_branch.format(branch=branch, wanted=inputs.branch)
        )


def _ready_workspace(
    clone: Path, inputs: StageAgentInput, home: Path
) -> tuple[dict[str, str], tuple[str, ...]]:
    """Make the checkout ready before the first model request: check the branch, record
    `pre-commit --version`, log what the repository lacks, and install the git hooks from the
    configuration of the base commit, in the environment that the shell of the agent gets. Raises
    `RoadmapStageError` for a fault of the checkout or of the tools, which ends the phase as
    `ci_infra`. Gives that environment and the warnings."""
    texts = MESSAGES.roadmap
    _check_branch(clone, inputs)
    env = environment(clone, home)
    status, output = pre_commit(clone, env, "--version")
    if status != 0:
        raise RoadmapStageError(
            texts.stage_agent_pre_commit_missing.format(status=status, output=output)
        )
    print_muted(texts.stage_agent_pre_commit_version.format(version=output), safe=True)
    config = trusted_config(clone, inputs.base, home)
    warnings = repository_warnings(clone, has_hooks=config is not None)
    for warning in warnings:
        print_muted(warning, safe=True)
    if config is not None:
        status, output = pre_commit(
            clone, env, "install", "--install-hooks", "--config", str(config)
        )
        if status != 0:
            raise RoadmapStageError(texts.agent_hooks_install_failed.format(output=output))
    return env, warnings


def _end_of(error: Exception) -> StageEnd:
    """The end of a run that `error` stopped."""
    if isinstance(error, RunTimedOut):
        return StageEnd.TIMEOUT
    if isinstance(error, ModelHTTPError) and spend_limit_error(error.status_code, error.body):
        return StageEnd.SPEND_LIMIT
    if isinstance(error, ModelAPIError | UnexpectedModelBehavior | AIClientError):
        return StageEnd.PROVIDER
    return StageEnd.CI_INFRA


def _log_stop(end: StageEnd, error: Exception) -> None:
    """Write one line for the error that stopped the agent: the end, the type of the error and its
    HTTP status. The line holds no text of the model and no text of the body of the answer, so a
    person finds the cause of a failed model call in the log of the Job (#8205). An error of the
    workspace also gives its own text, as no other record of the run holds it (#11240)."""
    name = type(error).__name__
    if not isinstance(error, AgentRunError | DevOpsCLIError):
        name = bounded_text(f"{name}: {error}")
    status = (
        error.status_code
        if isinstance(error, ModelHTTPError)
        else error.status
        if isinstance(error, AIClientError)
        else None
    )
    print_muted(
        MESSAGES.roadmap.stage_agent_stopped.format(
            end=end.value, error=name, status="none" if status is None else status
        ),
        safe=True,
    )


def _counts(messages: list[ModelMessage]) -> dict[str, int]:
    """The counts of a run from its messages. `requests` counts the responses, as the spend ledger
    does: a request that fails before any output leaves no response and no ledger row, so it is
    not counted (#9762)."""
    responses = [message for message in messages if isinstance(message, ModelResponse)]
    return {
        "requests": len(responses),
        "tool_calls": sum(
            1 for response in responses for part in response.parts if isinstance(part, ToolCallPart)
        ),
        "input_tokens": sum(response.usage.input_tokens for response in responses),
        "output_tokens": sum(response.usage.output_tokens for response in responses),
    }


def _usage(context: AttemptContext) -> dict[str, Any]:
    """The fields of the outcome that the spend ledger tallied in `context`, with the names that the
    result line of refine uses. A run with no counted model request gives none (#9645)."""
    if not context.model_calls:
        return {}
    counts = context.counts()
    names = context.names()
    keys = ("cost_usd_micros", "models", "input_tokens_p50", "input_tokens_max")
    return {key: counts[key] for key in keys if key in counts} | {
        key: names[key] for key in ("model", "route") if key in names
    }


def _change_root(inputs: StageAgentInput) -> str:
    """The change folder of the plan, from the root of the clone."""
    return f"{CONST_OPENSPEC_CHANGES_DIR}/{inputs.change}"


def _seconds_left(inputs: StageAgentInput) -> float:
    return max(0.0, (inputs.deadline - datetime.now(UTC)).total_seconds())


def _log_check(
    result: str, spend: AttemptContext | None = None, defects: int = 0, seconds: int = 0
) -> None:
    """Write the one log line of the check, with its `seconds` and the model calls and cost of `spend`.
    The outcome of the phase counts the stage agent alone, so this line holds those of the check."""
    print_muted(
        MESSAGES.roadmap.stage_plan_checked.format(
            result=result,
            defects=defects,
            model_calls=spend.model_calls if spend else 0,
            cost_usd_micros=spend.cost_usd_micros if spend else 0,
            seconds=seconds,
        ),
        safe=True,
    )


def _check_plan(
    agent: Agent[None, str],
    clone: Path,
    inputs: StageAgentInput,
    log: StageRunLog,
    history: list[ModelMessage],
) -> tuple[list[ModelMessage], str | None]:
    """Check the plan and give its faults to `agent` one time, after the messages `history` of its
    run: the confirmed defects of the reviewer (#12055) and the findings of the text for which
    `publish` refuses the plan. Gives the messages of the repair, and the commit of the checked plan
    when `publish` must get that one. A reviewer that fails does not hold the plan back, because the
    review of the pull request comes after it. The log says how the check ended."""
    if _seconds_left(inputs) < CONST_ROADMAP_STAGE_PLAN_CHECK_MIN_SECONDS:
        _log_check("no_time")
        return [], None
    root = _change_root(inputs)
    plan: WrittenPlan | None = None
    defects: tuple[str, ...] = ()
    failed = ""
    with attempt_context() as spend:
        try:
            plan = read_plan(clone, inputs.base, root)
            if plan is not None:
                defects = review_plan(
                    clone,
                    inputs.base,
                    root,
                    plan,
                    item=inputs.item,
                    title=inputs.title,
                    body=inputs.body,
                )
        except _RUN_ERRORS as error:
            failed = f"failed ({type(error).__name__})"
        seconds = spend.seconds
    findings = text_findings(plan.files, repo=inputs.repo, body=inputs.body) if plan else []
    if plan is None or not (findings or defects):
        _log_check(failed or ("clean" if plan else "no_check"), spend, seconds=seconds)
        return [], None
    task = _repair_task(findings, defects)
    first = log.unverified
    messages, result = _repair_plan(agent, clone, inputs, log, history, plan.commit, task)
    ended = f"{failed}, {result}" if failed else result
    _log_check(ended, spend, len(findings) + len(defects), seconds)
    # A plan with a finding cannot pass `publish`, which checks the edits of a stopped repair again.
    fall_back = result.startswith("repair_") and not findings
    if fall_back or (result != "repaired" and log.unverified is None):
        log.unverified = first
    return messages, plan.commit if fall_back else None


def _repair_task(findings: Sequence[str], defects: Sequence[str]) -> str:
    """The task of the repair: the findings of the text, then the defects of the reviewer."""
    texts = MESSAGES.roadmap
    parts = []
    if findings:
        parts.append(texts.stage_agent_task_findings.format(findings="\n".join(findings)))
    if defects:
        parts.append(texts.stage_agent_task_defects.format(defects="\n".join(defects)))
    return "\n\n".join(parts)


def _repair_plan(
    agent: Agent[None, str],
    clone: Path,
    inputs: StageAgentInput,
    log: StageRunLog,
    history: list[ModelMessage],
    commit: str,
    task: str,
) -> tuple[list[ModelMessage], str]:
    """Give the repair `task` of the plan in `commit` to `agent`. Gives the messages of the run and
    its result: `repaired`, `kept` when the plan did not change, `repair_failed` when the run
    stopped, or `repair_unverified` when it ended with no check of its edits. `log` holds the
    unverified end of this run only."""
    log.unverified = None
    result = "repaired"
    with capture_run_messages() as messages:
        try:
            agent.run_sync(
                task,
                message_history=history,
                usage_limits=UsageLimits(request_limit=None),
                timeout=_seconds_left(inputs),
            )
            if log.unverified is not None:
                result = "repair_unverified"
            elif not plan_changed(clone, commit, _change_root(inputs)):
                result = "kept"
        except _RUN_ERRORS as error:
            result = f"repair_failed ({type(error).__name__})"
    return messages, result


def _hand_over(
    folders: RunFolders, clone: Path, inputs: StageAgentInput, head: str | None = None
) -> None:
    """Write the patch of the change folder from the base to `out/`: the folder in the commit
    `head`, or as it is in the clone."""
    write_patch(
        clone,
        inputs.base,
        folders.out / CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
        head=head,
        only=_change_root(inputs),
    )


def run_stage_agent(folders: RunFolders, *, model: Any = None) -> StageOutcome | None:
    """The agent phase of the run of `folders` (#6705). It refuses a process that holds a GitHub
    credential. A run folder whose `prepare` ended the run holds no inputs: the phase writes
    nothing and gives None. Else it makes `out/`, which must not be there yet, makes the checkout
    ready (`_ready_workspace`), runs the stage agent in the clone of `prepare` with no request
    limit, checks the plan (`_check_plan`), and writes the patch of the change folder and the
    outcome. A fault of the checkout or of its tools ends the phase as `setup` before any model
    request. `model` replaces the model of the task `stage`.

    A SIGTERM raises `AttemptKilled` with the class of the kill, and the phase writes no
    outcome and no check-in."""
    _refuse_credentials()
    source = folders.work / CONST_ROADMAP_PHASE_INPUT_FILE
    if not source.is_file():
        return None
    inputs = StageAgentInput.model_validate_json(source.read_text(encoding="utf-8"))
    folders.make_out()
    clone = folders.work / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME
    if model is None and inputs.engine is StageEngine.CODER:
        from devops_cli.ai.client.factory import task_model_for_item

        model = task_model_for_item("stage", item=inputs.item)
    home = Path(tempfile.mkdtemp(prefix="devops-stage-home-"))
    log = StageRunLog()
    started = clock.monotonic()
    seconds = max(0, int((inputs.deadline - datetime.now(UTC)).total_seconds()))
    time_budget = TimeBudget.start(seconds, BUDGET_SETTING)
    end = StageEnd.ENDED
    ready = False
    kilo_counts: dict[str, int] | None = None
    repair: list[ModelMessage] = []
    checked: str | None = None
    try:
        with (
            sigterm_raises(),
            capture_run_messages() as messages,
            attempt_context() as spend,
            ensure_agent_run_context("stage", inputs.item, inputs.attempt or 1),
        ):
            try:
                env, warnings = _ready_workspace(clone, inputs, home)
                ready = True
                github = folders.work / CONST_ROADMAP_STAGE_GITHUB_DIR
                instructions = load_task_prompt(_CODER_PROMPT)
                task = stage_task(inputs, github, warnings)
                if inputs.engine is StageEngine.KILO:
                    kilo_result = run_kilo_stage_agent(
                        clone,
                        env=env,
                        prompt=f"{instructions}\n\n{task}",
                        deadline=inputs.deadline,
                        settings=load_settings(),
                    )
                    end = kilo_result.end
                    kilo_counts = {
                        "requests": kilo_result.requests,
                        "tool_calls": kilo_result.tool_calls,
                        "input_tokens": kilo_result.input_tokens,
                        "output_tokens": kilo_result.output_tokens,
                    }
                else:
                    agent = build_stage_agent(
                        model,
                        clone,
                        env=env,
                        instructions=instructions,
                        window=task_window("stage"),
                        log=log,
                    )
                    agent.run_sync(
                        task,
                        usage_limits=UsageLimits(request_limit=None),
                        timeout=_seconds_left(inputs),
                    )
                    repair, checked = _check_plan(agent, clone, inputs, log, list(messages))
            except _RUN_ERRORS as error:
                end = _end_of(error) if ready else StageEnd.SETUP
                _log_stop(end, error)
    except AttemptKilled as killed:
        raise AttemptKilled(kill_of(time_budget, killed)) from None
    finally:
        shutil.rmtree(home, ignore_errors=True)
    if end is StageEnd.ENDED and log.unverified is not None:
        end = StageEnd.UNVERIFIED
    dropped = hand_over_brain(folders, clone, inputs.brain)
    _hand_over(folders, clone, inputs, checked)
    # The messages of the repair begin with the messages of the first run.
    messages = repair or messages
    counts = kilo_counts if kilo_counts is not None else _counts(messages)
    elapsed_seconds = round(clock.monotonic() - started)
    facts: RunFacts | None = None
    if ready and inputs.engine is StageEngine.CODER and messages:
        trace = RunTrace(row="stage")
        trace.absorb(messages, tools=WORKSPACE_TOOL_NAMES)
        facts = build_run_facts(
            traces=[trace],
            phases=[PhaseFact(name="agent", seconds=float(elapsed_seconds))],
        )
    if inputs.engine is StageEngine.KILO:
        write_json(
            folders.out / CONST_ROADMAP_PHASE_SUMMARY_FILE,
            AgentSummary(counts={**counts, "seconds": elapsed_seconds}),
        )
    outcome = StageOutcome(
        end=end,
        seconds=elapsed_seconds,
        facts=facts,
        brain_dropped=dropped,
        **counts,
        **_usage(spend),
    )
    write_json(folders.out / CONST_ROADMAP_PHASE_OUTCOME_FILE, outcome)
    return outcome


# ── publish ──────────────────────────────────────────────────────────────────

# The files of a change folder that `publish` allows: the files of a plan.
_PLAN_FILES: Final[frozenset[str]] = frozenset(
    {".openspec.yaml", "proposal.md", "design.md", "tasks.md"}
)
_SPEC_FILE: Final[re.Pattern[str]] = re.compile(
    r"specs/[a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)?/spec\.md"
)
_TEXT_MODE: Final[str] = "100644"
_DELETED: Final[str] = "D"
# The errors of a check that say nothing of the plan: a missing tool, a network or GitHub error.
_CI_INFRA_ERRORS: Final = (DependencyError, GitHubOperationError, GitOperationError)
# Each control character but the line feed.
_CONTROL: Final[re.Pattern[str]] = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f]")
_CREATED: Final[re.Pattern[str]] = re.compile(r"^created:\s*(\S+)\s*$", re.MULTILINE)


def clean_text(text: str) -> str:
    """`text` with each control character but the line feed removed (#6705)."""
    return _CONTROL.sub("", text)


@dataclass(frozen=True)
class _Change:
    """One entry of `git diff --raw`."""

    new_mode: str
    status: str
    path: str


def _raw_changes(repo: Path, *revisions: str, home: Path | None = None) -> list[_Change]:
    """Each change of `git diff --raw -z --no-renames <revisions>` in `repo`."""
    listed = git_call(repo, "diff", "--raw", "-z", "--no-renames", *revisions, home=home)
    fields = listed.split("\0")
    found: list[_Change] = []
    for head, path in zip(fields[0::2], fields[1::2], strict=False):
        if head.startswith(":"):
            _old_mode, new_mode, _old, _new, status = head[1:].split(" ")
            found.append(_Change(new_mode, status, path))
    return found


def _clone_has_spec_scope(source: Path) -> bool:
    """Whether `source`'s `.github/labels.yml` declares `scope/spec`, defaulting to True if absent."""
    from devops_cli.config.constants import (
        CONST_ROADMAP_LABELS_PATH,
        CONST_ROADMAP_SCOPE_LABEL_PREFIX,
    )
    from devops_cli.roadmap.title_labels import declared_label_names

    labels_file = source / CONST_ROADMAP_LABELS_PATH
    if not labels_file.is_file():
        return True
    text = labels_file.read_text(encoding="utf-8")
    return f"{CONST_ROADMAP_SCOPE_LABEL_PREFIX}spec" in declared_label_names(text)


def _plan_texts(repo: Path, changes: list[_Change], root: str) -> dict[str, str]:
    """The text of each changed file of the change folder `root` in the working tree of `repo`.
    Raises `RoadmapStageError` for a change of another path, a mode other than `100644` or a
    file that is not UTF-8: only the files of a plan pass, before any check (#6705)."""
    texts = MESSAGES.roadmap
    files: dict[str, str] = {}
    for change in changes:
        name = change.path.removeprefix(f"{root}/")
        if name == change.path or not (name in _PLAN_FILES or _SPEC_FILE.fullmatch(name)):
            raise RoadmapStageError(
                texts.stage_publish_path_refused.format(path=mask_secrets(change.path), folder=root)
            )
        if change.status == _DELETED:
            continue
        if change.new_mode != _TEXT_MODE:
            raise RoadmapStageError(
                texts.stage_publish_mode_refused.format(path=change.path, mode=change.new_mode)
            )
        try:
            files[change.path] = (repo / change.path).read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            raise RoadmapStageError(texts.stage_publish_not_text.format(path=change.path)) from None
    return files


@dataclass
class _Findings:
    """The findings of the checks of `publish`, by what they say."""

    plan: list[str]
    ci_infra: list[str]

    def raise_any(self) -> None:
        """Raise for the findings, as the module says: a plan finding first, then a finding of the
        `ci_infra` list."""
        texts = MESSAGES.roadmap
        if self.plan:
            raise RoadmapStageError(
                texts.stage_publish_findings.format(findings=" ".join(self.plan))
            )
        if self.ci_infra:
            raise DevOpsCLIError(
                texts.stage_publish_checks_unavailable.format(findings=" ".join(self.ci_infra))
            )


class _Publish:
    """One run of `publish`, as `publish_stage_job` says."""

    def __init__(
        self,
        store: RoadmapStore,
        folders: RunFolders,
        state: StageState,
        target: StageTarget,
        *,
        settings: RoadmapStageConfig,
        windows: RequestWindows | None,
        now: datetime | None,
    ) -> None:
        self.store = store
        self.folders = folders
        self.state = state
        self.target = target
        self.settings = settings
        self.windows = windows
        self.now = now
        self.plan = StagePlan(
            state.repo,
            state.base,
            rejections=(state.rejection,) if state.rejection is not None else (),
        )
        self.attempt = StageAttempt(
            state.item,
            attempt=state.attempt if state.known else None,
            effort=item_effort(target.item),
            engine=state.engine.value,
        )
        self.patch = b""

    @property
    def root(self) -> str:
        return f"{CONST_OPENSPEC_CHANGES_DIR}/{self.state.change}"

    def finish(self, result: PlanResult | None, writer: StageWriter) -> StageJobRun:
        plan = self.plan
        if result is not None:
            plan = _with_result(plan, result, self.attempt.seconds, engine=self.state.engine.value)
        return finish_stage_job(
            self.store,
            repo=self.state.repo,
            item=self.state.item,
            job=self.state.job,
            windows=self.windows,
            plan=replace(plan, attempts=(self.attempt,)),
            applied=writer.applied(),
            now=self.now,
            known=self.state.known,
        )

    def writer(self, source: Path) -> StageWriter:
        writer = StageWriter(self.store, source, now=self.now, push=self.push)
        writer.resume(self.plan, {self.state.item}, self.state.begun)
        return writer

    def failure(self, failure_class: FailureClass, reason: str) -> StageFailure:
        item = self.target.item
        error = (
            RoadmapStageError.__name__ if failure_class is FailureClass.PLAN_DEFECT else "AgentEnd"
        )
        return StageFailure(
            item.number,
            item.title,
            error,
            mask_secrets(reason),
            item,
            failure_class=failure_class,
            step=StepName.PLAN,
        )

    def refuse(self, failure: StageFailure, source: Path | None = None) -> StageJobRun:
        writer = self.writer(source or self.folders.root)
        writer.settle(self.target, failure)
        return self.finish(failure, writer)

    def run(self) -> StageJobRun:
        """Read the outcome, send the proposals of the agent for the project brain, and end the
        run: each result line of the end holds what the run got of the brain."""
        outcome = self.outcome()
        brain = publish_brain(
            self.folders,
            self.state.brain,
            repo=self.state.repo,
            row="stage",
            engine=self.state.engine.value,
            dropped=outcome.brain_dropped if isinstance(outcome, StageOutcome) else 0,
        )
        with job_brain(brain):
            if isinstance(outcome, StageFailure):
                return self.refuse(outcome)
            return self.end(outcome)

    def outcome(self) -> StageOutcome | StageFailure:
        """The outcome of the agent phase, or the failure of a file that is refused."""
        try:
            return StageOutcome.model_validate_json(
                read_output(
                    self.folders,
                    CONST_ROADMAP_PHASE_OUTCOME_FILE,
                    limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
                )
            )
        except (PhaseOutputError, ValidationError) as exc:
            error = exc if isinstance(exc, PhaseOutputError) else f"{exc.error_count()} error(s)"
            reason = MESSAGES.roadmap.stage_publish_outcome_refused.format(error=error)
            return self.failure(FailureClass.PLAN_DEFECT, reason)

    def end(self, outcome: StageOutcome) -> StageJobRun:
        """End the run as `outcome` says."""
        self.attempt = StageAttempt(
            self.state.item,
            # One agent run is one plan call, however many model requests it sent: the first-pass
            # rule allows one plan call (#8205).
            plan_calls=1,
            model_calls=outcome.requests,
            tokens=outcome.input_tokens + outcome.output_tokens,
            seconds=outcome.seconds,
            attempt=self.state.attempt if self.state.known else None,
            effort=item_effort(self.target.item),
            engine=self.state.engine.value,
            phase_seconds={"agent": float(outcome.seconds)},
            facts=outcome.facts,
            cost_usd_micros=outcome.cost_usd_micros,
            models=outcome.models,
            input_tokens_p50=outcome.input_tokens_p50,
            input_tokens_max=outcome.input_tokens_max,
            model=outcome.model,
            route=outcome.route,
        )
        at = self.now or datetime.now(UTC)
        end = outcome.end
        deadline = self.state.deadline
        if end is StageEnd.TIMEOUT and deadline is not None and datetime.now(UTC) >= deadline:
            return deadline_end(
                self.store,
                self.state.repo,
                self.state.item,
                self.state.job,
                self.windows,
                None,
                self.now,
                known=self.state.known,
                facts=outcome.facts,
            )
        reason = MESSAGES.roadmap.stage_publish_agent_end.format(end=end.value)
        if end in (StageEnd.PROVIDER, StageEnd.SPEND_LIMIT):
            return self.refuse(self.failure(FailureClass(end.value), reason))
        if end in (StageEnd.CI_INFRA, StageEnd.SETUP):
            return self.agent_ci_infra(at, counts=end is StageEnd.CI_INFRA, facts=outcome.facts)
        return self.stage()

    def agent_ci_infra(
        self, at: datetime, *, counts: bool = True, facts: RunFacts | None = None
    ) -> StageJobRun:
        """Record a `ci_infra` end of the agent. It counts toward the split limit, in the marks
        of the check-in: the end that reaches the limit is `plan_defect`, which returns the item
        for a split (#6705). A `setup` end (`counts` false) counts nothing: a fault of the
        checkout or of a tool is no fault of the plan, and a split does not help it (#8039)."""
        count, body = plan_defects(self.target.item) if counts else (0, "")
        at_limit = counts and count >= self.settings.plan_defect_limit
        check_in(
            self.store,
            self.state.item,
            repo=self.state.repo,
            job=self.state.job,
            result=StageEnd.CI_INFRA.value,
            now=at,
            failure=FailureClass.PLAN_DEFECT if at_limit else FailureClass.CI_INFRA,
            marks=None
            if at_limit or not counts
            else {StageRecordKey.PLAN_DEFECTS: str(count), StageRecordKey.PLAN_DEFECTS_BODY: body},
            engine=self.state.engine.value,
            facts=facts,
        )
        return StageJobRun(StageJobExit.FAILURE, StageEnd.CI_INFRA.value, self.windows)

    def stage(self) -> StageJobRun:
        """Read the plan of the agent in a clone of its own, build the change, and settle it with
        the stage writer, whose push checks the new tree."""
        texts = MESSAGES.roadmap
        try:
            self.patch = read_output(
                self.folders,
                CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
                limit=CONST_ROADMAP_PHASE_PATCH_MAX_BYTES,
            )
        except PhaseOutputError as exc:
            reason = texts.stage_publish_patch_refused.format(error=exc)
            return self.refuse(self.failure(FailureClass.PLAN_DEFECT, reason))
        home = Path(tempfile.mkdtemp(prefix="devops-stage-publish-"))
        try:
            source = clone_at_base(
                home / "source", self.state.repo, self.state.base, self.state.identity
            )
            try:
                change = self.change(source)
            except (RoadmapStageError, PublishRefusedError) as exc:
                failure = self.failure(FailureClass.PLAN_DEFECT, str(exc))
                return self.refuse(failure, source)
            result: StagedChange | FalsePremise = change
            if evidence := false_premise(change.files):
                result = FalsePremise(self.target, evidence, finder="plan")
            writer = self.writer(source)
            writer.settle(self.target, result)
            return self.finish(result, writer)
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def change(self, source: Path) -> StagedChange:
        """The change of the plan of the agent, built in the clone `source` at the base: the
        files read from the patch, and the fixed title and body of `stage_candidate`, cleaned. The
        clone is at the base again after the read."""
        patch = source.parent / CONST_ROADMAP_STAGE_PLAN_PATCH_FILE
        patch.write_bytes(self.patch)
        try:
            git_call(source, "apply", "--index", "--binary", str(patch))
        except GitOperationError as exc:
            raise PublishRefusedError(f"git apply refused the patch: {exc}") from exc
        try:
            changes = _raw_changes(source, "--cached", self.state.base)
            files = _plan_texts(source, changes, self.root)
        finally:
            git_call(source, "reset", "--hard", "--quiet", self.state.base)
        item = self.target.item
        has_spec_scope = _clone_has_spec_scope(source)
        texts = plan_texts(
            item.number, self.state.change, item.title, has_spec_scope=has_spec_scope
        )
        return StagedChange(
            self.target, clean_text(texts.title), clean_text(texts.body), files, True
        )

    def push(
        self,
        repo: str,
        *,
        issue: int,
        branch: str,
        files: Mapping[str, str],
        staged: str,
        message: str,
        identity: tuple[str, str],
    ) -> str:
        """The one push of `publish`: the patch of the agent on the base, with the checks in
        `before_push`."""
        texts = MESSAGES.roadmap
        target = target_of(
            repo, branch, base=self.state.base, lease=self.state.lease, identity=identity
        )
        default = self.state.default or "main"
        branch_dir = Path(tempfile.mkdtemp(prefix="devops-stage-branch-"))
        try:
            branch_repo = clone_at_base(branch_dir / "repo", repo, self.state.base, identity)
            git_call(branch_repo, "switch", "--quiet", "-C", branch, self.state.base)
            patch_path = branch_dir / CONST_ROADMAP_STAGE_PLAN_PATCH_FILE
            patch_path.write_bytes(self.patch)
            git_call(branch_repo, "apply", "--index", "--binary", str(patch_path))
            if not git_call(branch_repo, "diff", "--cached", "--name-only").strip():
                raise RoadmapStageError(texts.stage_push_no_change.format(number=issue))
            git_call(branch_repo, "commit", "--quiet", "-m", message)
            try:
                published = publish_branch(
                    target, branch_repo, default_branch=default, before_push=self.check
                )
            except PublishRefusedError as exc:
                raise RoadmapStageError(
                    texts.stage_publish_patch_refused.format(error=exc)
                ) from exc
        finally:
            shutil.rmtree(branch_dir, ignore_errors=True)
        if published is None:
            raise RoadmapStageError(texts.stage_push_no_change.format(number=issue))
        return published.commit

    def check(self, tree: NewTree) -> None:
        """The checks of the new tree before the push, as the module says."""
        diff_base = (
            f"refs/remotes/origin/{self.state.default}" if self.state.default else self.state.base
        )
        changes = _raw_changes(tree.repo, diff_base, "HEAD", home=tree.home)
        files = _plan_texts(tree.repo, changes, self.root)
        self.check_content(files)
        findings = _Findings([], [])
        self.check_text(files, findings)
        try:
            with openspec_tool() as tool:
                if tool is None:
                    findings.ci_infra.append(MESSAGES.openspec.missing_hint)
                else:
                    if problem := validate_change(tool, tree.repo, self.state.change, files):
                        findings.plan.append(" ".join(problem.split()))
        except _CI_INFRA_ERRORS as exc:
            findings.ci_infra.append(mask_secrets(str(exc)))
        except ToolExecutionError as exc:
            findings.plan.append(mask_secrets(str(exc)))
        findings.raise_any()

    def check_text(self, files: Mapping[str, str], findings: _Findings) -> None:
        """Add the findings of the text of the plan: its verdict line, its samples, the cause of an
        alert, and the state on GitHub of each item that it claims (`stage_plan_checks`)."""
        findings.plan.extend(text_findings(files, repo=self.state.repo, body=self.target.item.body))
        try:
            read = partial(get_github_session().client.get_issue, self.state.repo)
            findings.plan.extend(
                citation_findings(files, repo=self.state.repo, item=self.state.item, read=read)
            )
        except GitHubOperationError as exc:
            findings.ci_infra.append(mask_secrets(str(exc)))

    def check_content(self, files: Mapping[str, str]) -> None:
        """Refuse a secret and a date of the change other than the date of `prepare`."""
        texts = MESSAGES.roadmap
        if secrets := secret_findings(files):
            raise RoadmapStageError(" ".join(secrets))
        meta = files.get(f"{self.root}/.openspec.yaml")
        found = _CREATED.search(meta or "")
        created = self.state.created.isoformat() if self.state.created is not None else ""
        if meta is not None and (found is None or found.group(1) != created):
            raise RoadmapStageError(
                texts.stage_publish_date_refused.format(
                    found=found.group(1) if found else "none", created=created
                )
            )


def read_stage_state(folders: RunFolders, *, repo: str, item: int) -> StageState:
    """The state file of the run, read as data. It must name item `item` of `repo`."""
    data = read_run_file(
        folders,
        folders.state,
        CONST_ROADMAP_PHASE_STATE_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        state = StageState.model_validate_json(data)
    except ValidationError as exc:
        raise PhaseOutputError(
            f"The state file of the run is not of its model: {exc.error_count()} error(s)"
        ) from None
    if (state.repo, state.item) != (repo, item):
        raise PhaseOutputError("The state file of the run names another item")
    return state


def publish_stage_job(
    store: RoadmapStore,
    folders: RunFolders,
    *,
    repo: str,
    item: int,
    now: datetime | None = None,
) -> StageJobRun:
    """`publish` of the stage Job of item `item` of `repo` on the run folder `folders` (#6705).

    It counts the GitHub requests of `prepare` in its budget. A run that `prepare` ended ends
    with that end and writes nothing. Else it trusts no end that the agent reports: it reads the
    outcome as data, and

    - an outcome outside its model, or a state, a patch or a plan file that it refuses, is
      `plan_defect`;
    - `timeout` after the end time of the budget checks in the deadline; before it, it is `ended`;
    - `provider`, `spend_limit` and `setup` record their class and their wait, with no count;
    - `ci_infra` counts toward `roadmap.stage.plan_defect_limit` in the marks of the check-in;
    - `ended` and `unverified` give the plan to the writer of the stage round, on a clone of
      `publish` at the base. The one push applies the patch of the agent and runs the checks in
      `before_push`: a plan finding is `plan_defect`, and a finding of the `ci_infra` list only is
      `ci_infra`.
    """
    require_job_token_scope(repo)
    with token_permissions_scope(publish_token_permissions(workflows=False)):
        from devops_cli.core.process import acts_as_github_app

        settings = load_settings().roadmap.stage
        windows = install_shared_windows(repo, optional=not acts_as_github_app())
        try:
            state = read_stage_state(folders, repo=repo, item=item)
        except PhaseOutputError as exc:
            return _unread(store, folders, repo, item, settings, windows, now, exc)
        if state.ended or state.target is None:
            end = StageJobExit.FAILURE if state.end is None else state.end
            return StageJobRun(end, state.result, windows)
        held = store.item(item)
        target = state.target if held is None else replace(state.target, item=held)
        run = _Publish(store, folders, state, target, settings=settings, windows=windows, now=now)
        return run.run()


def _unread(
    store: RoadmapStore,
    folders: RunFolders,
    repo: str,
    item: int,
    settings: RoadmapStageConfig,
    windows: RequestWindows | None,
    now: datetime | None,
    error: PhaseOutputError,
) -> StageJobRun:
    """The end of a `publish` that cannot read its state file: `plan_defect` on the item."""
    held = store.item(item)
    if held is None:
        raise error
    known = known_job(store, item, settings.job)
    attempt = current_attempt(held, CheckoutJob.STAGE) if known else None
    state = StageState(repo=repo, item=item, job=settings.job, known=known, attempt=attempt)
    run = _Publish(
        store,
        folders,
        state,
        StageTarget(held, "", ""),
        settings=settings,
        windows=windows,
        now=now,
    )
    reason = MESSAGES.roadmap.stage_publish_unread.format(error=error)
    return run.refuse(run.failure(FailureClass.PLAN_DEFECT, reason))


__all__ = [
    "AgentComment",
    "PlanResult",
    "StageAgentInput",
    "StageEnd",
    "StageOutcome",
    "StageState",
    "clean_text",
    "prepare_stage_job",
    "publish_stage_job",
    "read_stage_state",
    "run_stage_agent",
    "stage_task",
]
