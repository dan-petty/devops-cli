"""The step `fix-checks` on the phases `prepare`, `agent` and `publish` (#3702, #6601).

The fix-checks Job is the first step on the phases (`roadmap/phases`). Each phase reads and writes
the run folder:

- `prepare` (App key, no agent code) judges the round (`judge_round`): the bounds, the claim, the
  checks, the caps and the failed log. A round that ends there gives its report for the Job, and
  writes a state file that says so.
  A round that needs a repair clones the repository into `work/` on the head branch
  (`Repair.checkout`), and writes the state file (`state/`) and the inputs of the agent
  (`work/input.json`). It runs git and GitHub calls only: no program of the branch.
- `agent` (model key only) reads its inputs, rebases a branch that is behind the default branch
  onto the tip that `prepare` read (#6639), runs the agent on the failed check in the checkout
  (`phases/agent.py`), and writes the patch, `outcome.json` and `summary.json`. It makes no GitHub
  call.
- `publish` (App key) reads the outputs of the agent as data (`read_run_file`). It checks the
  judged round against the pull request as GitHub holds it: the head branch, the item and the
  judged head. It builds the target of the push from GitHub and `prepare`: the head branch and the
  judged head of the pull request, the base (the judged head, or the `onto` that `prepare`
  recorded), the bot of the App, the workflow files that the merged plan of the item names on the
  default branch (`Repair.workflows`), and the repository on GitHub. A separate `publish` reads the
  state file as data, and takes the failed check and its count of errors from GitHub. It checks
  the claim (`check_preconditions`), applies the patch in a new repository, writes one commit of
  the bot, checks the claim again, and pushes with a lease on the judged head (`publish_patch`).
  Then it writes the record of the round and the comment of the repair.

The lease is the judged head. A branch that holds the tip of the default branch needs no rebase:
the base is the judged head, and the fix is one commit on it. A branch that is behind it is rebased
onto that tip, which `prepare` records as `onto`, so `publish` replaces the branch with one commit
on `onto`. When the agent adds no commit to a rebased branch, the round pushes the rebase alone,
with the result `rebased`, so the new head gets new checks. The agent phase needs no network git call: the clone of `prepare` holds `onto` (#6601). The
runner template runs each phase in its own container (#3700, #8540). Only the agent container holds
no GitHub credential, so only `--phase agent` installs the git hooks of the repository.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from devops_cli.ai.client.factory import task_model_for_item
from devops_cli.config.constants import (
    CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS,
    CONST_GITHUB_CLONE_URL,
    CONST_ROADMAP_FIX_CHECKS_RUNS_DIR,
    CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS,
    CONST_ROADMAP_IMPLEMENT_LOG_CHARS,
    CONST_ROADMAP_IMPLEMENT_SCRATCH_DIR,
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    CONST_ROADMAP_PHASE_OUTCOME_FILE,
    CONST_ROADMAP_PHASE_STATE_FILE,
    CONST_ROADMAP_PHASE_SUMMARY_FILE,
    CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME,
    publish_token_permissions,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import token_permissions_scope
from devops_cli.core.repo import ensure_data_gitignore, resolve_data_path
from devops_cli.exceptions import GitOperationError
from devops_cli.exceptions.roadmap import (
    HeadMovedError,
    PhaseOutputError,
    PublishRefusedError,
    RoadmapImplementError,
)
from devops_cli.git.branch_form import parse_branch
from devops_cli.github.check_verdict import CheckBucket, read_check_runs
from devops_cli.github.client import PullStatus
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.clone_git import default_branch
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.fix_checks_row import is_lost
from devops_cli.roadmap.implement.implement_pull import DraftKind, failed_log, kind_of
from devops_cli.roadmap.item_comments import SectionForm, fit_comments
from devops_cli.roadmap.phases.agent import AgentReport, AgentRequest, run_agent
from devops_cli.roadmap.phases.checkout import clone_branch
from devops_cli.roadmap.phases.conflict_blocks import ConflictedFile, ConflictResolution
from devops_cli.roadmap.phases.files import (
    AgentOutcome,
    AgentSummary,
    OutcomeKind,
    RunFolders,
    read_outcome,
    read_run_file,
    write_json,
)
from devops_cli.roadmap.phases.publish import (
    NewTree,
    Published,
    PublishTarget,
    plan_workflows,
    publish_branch,
)
from devops_cli.roadmap.phases.rebase import (
    ConflictResolver,
    holds,
    rebase_or_abort,
    resolve_stop_with_model,
)
from devops_cli.roadmap.phases.run_counts import report_run_counts, tallied_run, write_run_counts
from devops_cli.roadmap.plan_files import plan_change_folder
from devops_cli.roadmap.steps.fix_checks import (
    FixChecksReport,
    FixRound,
    PullCheckout,
    Repair,
    check_preconditions,
    count_errors,
    end_round,
    head_moved,
    judge_round,
    record_outcome,
    repair_comment,
    review_findings,
    shown_check,
)
from devops_cli.roadmap.steps.review_state import REVIEW_FIX_CHECK
from devops_cli.roadmap.stores.comment_registry import CommentJob, CommentKind, JobComment
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.roadmap.stores.store import FixChecksRecordKey, FixChecksResult, Item, RoadmapStore
from devops_cli.security.sanitizer import mask_secrets

# The most characters of a reason of the agent that the report keeps: the head names the cause,
# and the tail holds the error line, so a longer reason loses its middle.
_REASON_HEAD = 500
_REASON_TAIL = 1500
# The operation that a failed git call of the step names.
_OPERATION: Final[str] = "roadmap.fix_checks"
# The task of the model of the agent (`ai.tasks.fix_checks`), so a model trial moves this job alone
# (#5903), and the row of its telemetry.
_TASK: Final[str] = "fix_checks"
# A commit, or empty for a branch that needs no rebase.
_ONTO = r"^([0-9a-f]{40})?$"
# The results that an outcome of the agent phase may give.
_AGENT_RESULTS = frozenset(
    {
        FixChecksResult.REPAIRED,
        FixChecksResult.REBASED,
        FixChecksResult.FAILED,
        FixChecksResult.STOPPED,
    }
)
# The results whose patch `publish` pushes.
_PUSHES = frozenset({FixChecksResult.REPAIRED, FixChecksResult.REBASED})
# The reason of a round that pushed the rebased branch with no fix (#6639).
_REBASED = "Rebased onto main with no fix of the agent, so the new head gets new checks"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FixState(_Model):
    """`state/state.json`, which `prepare` writes and a separate `publish` reads: that the round
    ended in `prepare`, or the facts of the round that `prepare` judged. `publish` builds the
    target of the push from the pull request as GitHub holds it then, and checks these facts
    against it: the state names no branch, author or workflow file that `publish` pushes."""

    repo: str
    pull: int
    item: int = 0
    ended: bool = False
    status: dict[str, Any] | None = None
    check: str = ""
    onto: str = Field(default="", pattern=_ONTO)
    plan_folder: str | None = None


@dataclass(frozen=True)
class JudgedRound:
    """What `publish` takes from `prepare`: the pull request, the item, the judged status, the
    failed check, the count of errors of its log, and `onto`, the tip of the default branch that
    the agent rebased the branch onto, or empty. `publish` builds it from the state file and
    checks each part against GitHub (`_judged_from_state`)."""

    repo: str
    pull: int
    item: int
    status: PullStatus
    check: str
    errors: int
    onto: str = ""
    plan_folder: str | None = None


class AgentInput(_Model):
    """`work/input.json`, the inputs of the agent phase: the checkout, the judged head, the tip of
    the default branch to rebase onto (empty for a branch that holds it), the item, the failed
    check and its log."""

    repo: str
    checkout: str
    base: str
    onto: str = Field(default="", pattern=_ONTO)
    item: int
    check: str
    log: str
    comments: str = ""
    ends: AwareDatetime | None = None
    kind: DraftKind


class _ClaimedError(Exception):
    """The claim check before the push found that the round must stop: `report` says why."""

    def __init__(self, report: FixChecksReport) -> None:
        super().__init__(report.reason)
        self.report = report


def _text(text: str) -> str:
    """A reason of the agent for the report: masked, on one line, with its head and its tail when
    it is long."""
    line = mask_secrets(" ".join(text.split()))
    if len(line) <= _REASON_HEAD + _REASON_TAIL:
        return line
    return f"{line[:_REASON_HEAD]} ... {line[-_REASON_TAIL:]}"


def _read_state(folders: RunFolders) -> FixState:
    """The state file of the run, read as data (`read_run_file`). Its text never reaches an error."""
    data = read_run_file(
        folders,
        folders.state,
        CONST_ROADMAP_PHASE_STATE_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        return FixState.model_validate_json(data)
    except ValidationError as exc:
        raise PhaseOutputError(
            f"The state file of the run is not of its model: {exc.error_count()} error(s)"
        ) from None


# ── prepare ──


def open_checkout(repo: str, status: PullStatus, item: int, work: Path) -> PullCheckout:
    """The clone of `repo` in the work folder `work` on the head branch of the pull request of
    `status`, the branch of `item` (#3702). The switch refuses a branch with a commit past main that
    the App did not write, and the branch must be at the judged head. It runs git calls only, and
    no program of the branch."""
    clone = clone_branch(
        work, url=CONST_GITHUB_CLONE_URL.format(repo=repo), issue=item, branch=status.head_ref
    )
    if clone.lease != status.head_sha:
        message = (
            f"The head branch `{clone.branch}` is at {clone.lease[:12]}, not at the judged head "
            f"{status.head_sha[:12]}."
        )
        if clone.lease:
            raise HeadMovedError(message)
        raise RoadmapImplementError(message)
    ensure_data_gitignore(clone.path / ".data")
    (clone.path / CONST_ROADMAP_IMPLEMENT_SCRATCH_DIR).mkdir(parents=True, exist_ok=True)
    return PullCheckout(clone.path, clone.base)


def prepare_round(
    facts: FixRound, repair: Repair, folders: RunFolders
) -> tuple[PullCheckout, JudgedRound] | FixChecksReport:
    """The part of `prepare` after the judgment: the checkout, the state file and the inputs of
    the agent. Gives the checkout and the judged round, or a skipped report when the remote head
    branch moved past `facts.status.head_sha` (#6359)."""
    ends = datetime.now(UTC) + timedelta(
        seconds=load_settings().roadmap.implement.step_time_limit_seconds
    )
    with token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS):
        folders.make()
        try:
            checkout = repair.checkout(facts.status, facts.item_num, folders.work)
        except HeadMovedError:
            return facts.report(FixChecksResult.SKIPPED, "Head has moved")
        head = facts.status.head_sha
        behind = checkout.base and not holds(
            checkout.path, checkout.base, head, operation=_OPERATION
        )
        onto = checkout.base if behind else ""
        kind = kind_of(facts.item, facts.pull, facts.status.title)
        plan_folder = (
            plan_change_folder(checkout.path, facts.item_num)
            if kind is DraftKind.STAGE_PLAN
            else None
        )
        state = FixState(
            repo=facts.repo,
            pull=facts.pull,
            item=facts.item_num,
            status=facts.status.model_dump(mode="json"),
            check=facts.check,
            onto=onto,
            plan_folder=plan_folder,
        )
        form = SectionForm()
        comments = form.text(
            fit_comments(facts.comments, CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS, form)
        )
        write_json(folders.state / CONST_ROADMAP_PHASE_STATE_FILE, state)
        inputs = AgentInput(
            repo=facts.repo,
            checkout=str(checkout.path),
            base=head,
            onto=onto,
            item=facts.item_num,
            check=facts.check,
            log=mask_secrets(facts.log),
            comments=comments,
            ends=ends,
            kind=kind,
        )
        write_json(folders.work / CONST_ROADMAP_PHASE_INPUT_FILE, inputs)
        return checkout, JudgedRound(
            facts.repo,
            facts.pull,
            facts.item_num,
            facts.status,
            facts.check,
            facts.errors,
            onto,
            plan_folder,
        )


def prepare_phase(
    store: RoadmapStore,
    client: Any,
    repo: str,
    pull: int,
    *,
    head: str | None,
    check: str | None,
    repair: Repair,
    folders: RunFolders,
) -> FixChecksReport | None:
    """`--phase prepare`: judge the round, and write its state and the inputs of the agent to the
    run folder. A round that ends here gives its report, which the command prints for the Job,
    and a state that says so."""
    with token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS):
        from devops_cli.core.process import acts_as_github_app
        from devops_cli.roadmap.shared_state import install_shared_windows

        install_shared_windows(repo, optional=not acts_as_github_app())
        judged = judge_round(store, client, repo, pull, head=head, check=check, confirm=True)
        if isinstance(judged, FixChecksReport):
            folders.make()
            write_json(
                folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
                FixState(repo=repo, pull=pull, ended=True),
            )
            return judged
        prepared = prepare_round(judged, repair, folders)
        if isinstance(prepared, FixChecksReport):
            folders.make()
            write_json(
                folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
                FixState(repo=repo, pull=pull, ended=True),
            )
            return prepared
        return None


# ── agent ──


def _task(inputs: AgentInput, default: str) -> str:
    texts = MESSAGES.roadmap
    if inputs.kind is DraftKind.STAGE_PLAN:
        template = texts.agent_task_plan
    elif inputs.check == REVIEW_FIX_CHECK:
        template = texts.agent_task_review
    else:
        template = texts.agent_task_check
    task = template.format(
        check=inputs.check,
        number=inputs.item,
        repo=inputs.repo,
        default=default,
        log=inputs.log[-CONST_ROADMAP_IMPLEMENT_LOG_CHARS:],
    )
    return f"{task}\n\n{inputs.comments}" if inputs.comments else task


def _outcome(report: AgentReport, *, rebased: bool) -> AgentOutcome:
    """The outcome of the run of the agent. A run that added no commit to a rebased branch
    pushes the rebase alone."""
    counts = {"tokens": report.spend.input_tokens + report.spend.output_tokens}
    fields: dict[str, Any] = {"counts": counts, "warnings": report.warnings}
    if not report.reason and report.added:
        return AgentOutcome(kind=OutcomeKind.DONE, result=FixChecksResult.REPAIRED, **fields)
    if not report.reason and rebased:
        return AgentOutcome(kind=OutcomeKind.DONE, result=FixChecksResult.REBASED, **fields)
    reason = report.reason or MESSAGES.roadmap.agent_no_commit
    reason = f"{reason} Last message of the agent: {report.last_message}"
    # The class of the run goes on as a value of its own: the reason holds the last message of
    # the agent, which the classifier never reads (#3476, #8188).
    return AgentOutcome(
        kind=OutcomeKind.STOPPED,
        result=FixChecksResult.FAILED,
        reason=reason,
        failure=report.failure.value if report.failure else "",
        **fields,
    )


def _rebase_and_repair(
    inputs: AgentInput, repair: Repair, *, install_hooks: bool
) -> tuple[AgentOutcome, AgentReport]:
    """The rebase and the run of the agent in the checkout: the outcome, and the report of the
    agent, which is empty when the rebase stopped the round."""
    path = Path(inputs.checkout)
    default = default_branch(path, operation=_OPERATION)
    resolver: ConflictResolver | None = None
    if repair.conflict_model is not None:
        loader = repair.conflict_model

        def _resolve(conflicts: Sequence[ConflictedFile], scope: str) -> ConflictResolution:
            model, window = loader(inputs.item)
            return resolve_stop_with_model(model, conflicts, scope, row=_TASK, window=window)

        resolver = _resolve
    rebased = (
        rebase_or_abort(
            path, inputs.onto, operation=_OPERATION, issue=inputs.item, resolver=resolver, row=_TASK
        )
        if inputs.onto
        else None
    )
    if rebased is not None and rebased.reason:
        outcome = AgentOutcome(
            kind=OutcomeKind.STOPPED,
            result=FixChecksResult.STOPPED,
            reason=rebased.reason,
            failure=FailureClass.CONFLICT.value
            if rebased.conflict
            else FailureClass.CI_INFRA.value,
        )
        return outcome, AgentReport()
    report = repair.agent(
        AgentRequest(
            checkout=path,
            base=f"origin/{default}",
            default_ref=f"origin/{default}",
            task=_task(inputs, default),
            row=_TASK,
            install_hooks=install_hooks,
            item=inputs.item,
            ends=inputs.ends,
        )
    )
    return _outcome(report, rebased=bool(inputs.onto)), report


def agent_phase(folders: RunFolders, repair: Repair, *, install_hooks: bool) -> None:
    """`--phase agent`: the rebase and the run of the agent in the checkout, then the patch, the
    outcome and the counts of the run (#4589). A run folder whose `prepare` ended the round holds
    no inputs, and the phase writes nothing."""
    inputs_file = folders.work / CONST_ROADMAP_PHASE_INPUT_FILE
    if not inputs_file.is_file():
        return
    inputs = AgentInput.model_validate_json(inputs_file.read_text(encoding="utf-8"))
    with tallied_run() as tally:
        outcome, report = _rebase_and_repair(inputs, repair, install_hooks=install_hooks)
    out = folders.make_out()
    write_json(out / CONST_ROADMAP_PHASE_OUTCOME_FILE, outcome)
    write_json(out / CONST_ROADMAP_PHASE_SUMMARY_FILE, AgentSummary())
    counts = tally.counts(
        stop_reason=outcome.failure or outcome.result,
        tool_calls=report.tools.calls,
        limit=report.limit,
    )
    write_run_counts(out, counts)


# ── publish ──


def _result(outcome: AgentOutcome) -> FixChecksResult:
    """The result of `outcome`, from the enum of the step only."""
    try:
        result = FixChecksResult(outcome.result)
    except ValueError as exc:
        raise PhaseOutputError(
            "The outcome of the agent phase names no result of the step"
        ) from exc
    if result not in _AGENT_RESULTS or (result in _PUSHES) != (outcome.kind is OutcomeKind.DONE):
        raise PhaseOutputError("The outcome of the agent phase names no result of the step")
    return result


def _failure(outcome: AgentOutcome) -> FailureClass | None:
    """The failure class of `outcome`, from `FailureClass` only, or None when it names none."""
    if not outcome.failure:
        return None
    try:
        return FailureClass(outcome.failure)
    except ValueError as exc:
        raise PhaseOutputError("The outcome of the agent phase names no failure class") from exc


def _claim(client: Any, store: RoadmapStore, facts: FixRound) -> FixChecksReport | None:
    """The claim check of `publish`: the bounds of the step on the pull request and the item as
    GitHub holds them now, with the judged head (`check_preconditions`)."""
    status: PullStatus = client.get_pull_status(facts.repo, facts.pull)
    item = store.item(facts.item_num)
    return check_preconditions(status, facts.status.head_sha, item, facts.repo, facts.pull)


def _message(facts: FixRound, item: Item | None, onto: str) -> str:
    """The message of the commit that `publish` writes, from the facts of the round only, on one
    line and masked: the title of the item for a rebased branch, whose commit holds all its work,
    else the check that the commit repairs."""
    if onto:
        title = item.title if item is not None else facts.status.title
        return f"{mask_secrets(' '.join(title.split()))} (#{facts.item_num})"
    if facts.check == REVIEW_FIX_CHECK:
        return f"fix: repair the findings of the reviews (#{facts.item_num})"
    check = mask_secrets(" ".join(facts.check.split()))
    return f"fix: make check {check} pass (#{facts.item_num})"


def _live_round(
    store: RoadmapStore, client: Any, judged: JudgedRound
) -> FixRound | FixChecksReport:
    """The facts of the round from the pull request and the item as GitHub holds them now, checked
    against the judged round: the head branch, the item and the judged head. The report of a round
    that the check ends."""
    live: PullStatus = client.get_pull_status(judged.repo, judged.pull)
    parsed = parse_branch(live.head_ref)
    item_num = parsed.issue if parsed else judged.pull
    item = store.item(item_num)
    if claimed := check_preconditions(live, judged.status.head_sha, item, judged.repo, judged.pull):
        return claimed
    record = item.job_record if item is not None else {}
    heads = [head for head in (record.get(FixChecksRecordKey.HEADS) or "").split(",") if head]
    if live.head_sha not in heads:
        heads.append(live.head_sha)
    facts = FixRound(
        judged.repo,
        judged.pull,
        live,
        item_num,
        item,
        heads,
        judged.check,
        "",
        int(record.get(FixChecksRecordKey.ROUNDS) or 0),
        judged.errors,
    )
    if live.head_ref != judged.status.head_ref or item_num != judged.item:
        return facts.report(
            FixChecksResult.STOPPED,
            "The head branch of the pull request is not the branch that prepare judged",
        )
    return facts


def _target(
    repair: Repair, facts: FixRound, base: str, plan_folder: str | None = None
) -> PublishTarget:
    """The target of the push, from the pull request as GitHub holds it now and from what
    `publish` reads itself: the repository on GitHub, the bot, and the workflow files that the
    merged plan of the item names on the default branch. A plan draft writes no workflow file.
    `base` is the judged head, or the tip of the default branch of a rebased branch, which the
    push replaces; the lease is the judged head."""
    status = facts.status
    author, email = repair.author()
    plan = kind_of(facts.item, facts.pull, status.title) is DraftKind.STAGE_PLAN
    workflows = (
        ()
        if plan
        else repair.workflows(facts.repo, status.default_branch or status.base_ref, facts.item_num)
    )
    return PublishTarget(
        url=CONST_GITHUB_CLONE_URL.format(repo=facts.repo),
        branch=status.head_ref,
        base=base,
        lease=status.head_sha,
        author=author,
        email=email,
        workflow_paths=workflows,
        plan_folder=plan_folder if plan else None,
    )


def _push(
    store: RoadmapStore,
    client: Any,
    facts: FixRound,
    repair: Repair,
    clone_path: Path,
    onto: str,
    plan_folder: str | None = None,
) -> Published | FixChecksReport:
    """The publish of the branch clone with the claim check right before the push: the commit, or
    the report of a round that the claim, a refusal, a move of the head or no commit ends."""

    def before_push(_tree: NewTree) -> None:
        if report := _claim(client, store, facts):
            raise _ClaimedError(report)

    try:
        target = _target(repair, facts, onto or facts.status.head_sha, plan_folder)
        default = facts.status.default_branch or facts.status.base_ref
        with token_permissions_scope(
            publish_token_permissions(workflows=bool(target.workflow_paths))
        ):
            message = _message(facts, facts.item, onto)
            published = repair.publish(target, clone_path, default, message, before_push)
    except _ClaimedError as claim:
        return claim.report
    except PublishRefusedError as exc:
        end_round(store, facts, FixChecksResult.STOPPED)
        return facts.report(FixChecksResult.STOPPED, str(exc))
    except HeadMovedError as exc:
        return facts.report(
            FixChecksResult.SKIPPED,
            mask_secrets(str(exc)),
            failure=FailureClass.HEAD_MOVED,
        )
    except GitOperationError:
        if not head_moved(client, facts):
            raise
        return facts.report(
            FixChecksResult.SKIPPED,
            "Head has moved: the lease refused the push",
            failure=FailureClass.HEAD_MOVED,
        )
    if published is None:
        end_round(store, facts, FixChecksResult.FAILED)
        return facts.report(FixChecksResult.FAILED, "The repair made no commit to push")
    return published


def publish_round(
    store: RoadmapStore,
    client: Any,
    judged: JudgedRound,
    folders: RunFolders,
    repair: Repair,
) -> FixChecksReport:
    """The publish of the outcome of the agent phase for the judged round, as the module text
    says. An outcome that says rebased for a round with no rebase is refused. A lost round writes
    no mark, so the next attempt runs on the same head and check (`is_lost`, #11284)."""
    with token_permissions_scope(publish_token_permissions(workflows=False)):
        facts = _live_round(store, client, judged)
        if isinstance(facts, FixChecksReport):
            return facts
        outcome = read_outcome(folders)
        counts = getattr(outcome, "counts", None)
        tokens = counts.get("tokens") if isinstance(counts, Mapping) else None
        result = _result(outcome)
        failure = _failure(outcome)
        if result is FixChecksResult.REBASED and not judged.onto:
            raise PhaseOutputError("The outcome says rebased, and the round made no rebase")
        if result not in _PUSHES:
            if not is_lost(result, failure):
                end_round(store, facts, result, failure)
            return facts.report(result, _text(outcome.reason), tokens=tokens, failure=failure)
        clone_path = folders.work / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME
        published = _push(store, client, facts, repair, clone_path, judged.onto, judged.plan_folder)
        if isinstance(published, FixChecksReport):
            return published
        review = facts.check == REVIEW_FIX_CHECK
        rounds = facts.rounds if review else facts.rounds + 1
        record_outcome(
            store,
            facts.item,
            facts.status.head_sha,
            facts.check,
            result,
            facts.heads,
            rounds=rounds,
            errors=None if review else facts.errors,
        )
        if result is FixChecksResult.REBASED:
            reason = _REBASED
        else:
            reason = "The agent repaired the findings" if review else "The agent repaired the check"
            # The commit of a rebased branch holds all its work, so it names no file of the fix.
            files = () if judged.onto else published.paths
            body = repair_comment(facts.check, files, outcome.warnings)
            post_client_job_comment(
                facts.repo,
                facts.pull,
                JobComment(
                    job=CommentJob.FIX_CHECKS,
                    key=shown_check(facts.check),
                    kind=CommentKind.STATE,
                    body=body,
                ),
                client=client,
            )
        return facts.report(result, reason, head=published.commit, rounds=rounds, tokens=tokens)


def _judged_from_state(
    client: Any, state: FixState, repo: str, pull: int
) -> JudgedRound | FixChecksReport:
    """The judged round of a separate `publish`, from the state file, with each part that GitHub
    can say taken from GitHub: the check must be a failed check of the judged head, by the name
    that GitHub gives, and the count of errors comes from the log of that check, which `publish`
    reads itself."""
    if (state.repo, state.pull) != (repo, pull) or state.status is None:
        raise PhaseOutputError("The state file of the run names another pull request")
    judged = PullStatus.model_validate(state.status)
    if state.check == REVIEW_FIX_CHECK:
        if review_findings(client, repo, pull, judged.head_sha):
            return JudgedRound(
                repo, pull, state.item, judged, state.check, 0, state.onto, state.plan_folder
            )
        return FixChecksReport(
            repo=repo,
            pull=pull,
            result=FixChecksResult.SKIPPED,
            head=judged.head_sha,
            reason="No review of this login is on the judged head",
        )
    owner, name = repo.split("/", 1)
    failed = [
        run
        for run in read_check_runs(owner, name, judged.head_sha).items
        if run.bucket is CheckBucket.FAIL and run.name == state.check
    ]
    if not failed:
        return FixChecksReport(
            repo=repo,
            pull=pull,
            result=FixChecksResult.SKIPPED,
            head=judged.head_sha,
            reason="The check of the state file is no failed check of the judged head",
        )
    errors = count_errors(failed_log(repo, failed[0]))
    return JudgedRound(
        repo, pull, state.item, judged, failed[0].name, errors, state.onto, state.plan_folder
    )


def publish_phase(
    store: RoadmapStore,
    client: Any,
    folders: RunFolders,
    repair: Repair,
    *,
    repo: str,
    pull: int,
    head: str | None = None,
    check: str | None = None,
) -> FixChecksReport | None:
    """`--phase publish` on the pull request `pull` of `repo`: the state file, read as data, must
    name that pull request. A round that `prepare` ended gives no report here, as `prepare`
    printed it; a judgment with no write refuses a state that says so while a repair or a ready
    mark is due. A round with an outcome goes to `publish_round`. The counts of the agent phase
    become the termination message of the container (#4589)."""
    report_run_counts(folders)
    with token_permissions_scope(publish_token_permissions(workflows=False)):
        from devops_cli.core.process import acts_as_github_app
        from devops_cli.roadmap.shared_state import install_shared_windows

        install_shared_windows(repo, optional=not acts_as_github_app())
        state = _read_state(folders)
        if (state.repo, state.pull) != (repo, pull):
            raise PhaseOutputError("The state file of the run names another pull request")
        if state.ended:
            judged = judge_round(store, client, repo, pull, head=head, check=check, confirm=False)
            if isinstance(judged, FixRound) or judged.result is FixChecksResult.PLANNED:
                raise PhaseOutputError(
                    "The state file says that the round ended, and the round has a step due"
                )
            return None
        from_state = _judged_from_state(client, state, repo, pull)
        if isinstance(from_state, FixChecksReport):
            return from_state
        return publish_round(store, client, from_state, folders, repair)


def _runs() -> Path:
    """The scratch folder of fix-checks runs in the data folder (#6601). On the runner Job, the run
    folder is `/run/roadmap` (volume `run`), and the clone is in its `work/` (#3700)."""
    folder = resolve_data_path(load_settings().data.dir) / CONST_ROADMAP_FIX_CHECKS_RUNS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def job_repair(repo: str) -> Repair:
    """The repair of a runner Job for `repo`, by phase (#6601): the clone in the work folder, the
    agent on the model of the task `fix_checks`, and the publish of its patch as one commit of the
    bot on the base. `publish` reads the bot and the workflow files of the plan itself, and pushes
    to the repository on GitHub."""

    def checkout(status: PullStatus, item: int, work: Path) -> PullCheckout:
        return open_checkout(repo, status, item, work)

    def agent(request: AgentRequest) -> AgentReport:
        window = load_settings().ai.for_task(_TASK).context_window
        return run_agent(task_model_for_item(_TASK, item=request.item), request, window=window)

    def publish(
        target: PublishTarget,
        clone_path: Path,
        default_branch: str,
        message: str,
        before_push: Callable[[NewTree], None],
    ) -> Published | None:
        del message
        # The new repository goes to the temporary folder of `publish` (#3700, #6743).
        return publish_branch(
            target, clone_path, default_branch=default_branch, before_push=before_push
        )

    def author() -> tuple[str, str]:
        session = get_github_session()
        return session.login, session.commit_email

    def conflict_model(item: int) -> tuple[Any, int]:
        window = load_settings().ai.for_task(_TASK).context_window
        return task_model_for_item(_TASK, item=item), window

    return Repair(
        checkout=checkout,
        agent=agent,
        publish=publish,
        author=author,
        workflows=plan_workflows,
        scratch=_runs(),
        conflict_model=conflict_model,
    )


__all__ = [
    "AgentInput",
    "FixState",
    "agent_phase",
    "job_repair",
    "open_checkout",
    "prepare_phase",
    "prepare_round",
    "publish_phase",
    "publish_round",
]
