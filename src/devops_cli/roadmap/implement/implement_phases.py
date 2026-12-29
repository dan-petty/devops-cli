"""The implement job on the phases `prepare`, `agent` and `publish` (#3702).

The phases work the issue branch as a developer does, on the run folder of `roadmap/phases`:

- `prepare` (App token, no code of the pull request) checks the claim, makes a plain clone of the
  repository on GitHub in `work/`, switches to the issue branch, sets Status In Progress and
  records the base and the lease: the base is the tip of the default branch, or the lease when
  the run makes no rebase of a pushed branch. It records the summary of the plan once. It writes
  the state file in `state/` and the inputs of the agent in `work/`: the item, its comments, the
  clone and the rebase choice.
- `agent` (no GitHub credential) rebases onto the base and runs one agent on the change of the item
  (`phases/agent.py`), which checks its commits with the hooks of the repository. A run that ends
  with committed work that passes them writes the patch from the base. `outcome.json` holds the
  end of the run and its report.
- `publish` (App token, no code of the pull request) reads the outputs as data, masks each text of
  them, checks the claim, and makes the GitHub writes of the outcome (`RunReport`). For a run that
  ended well, it applies the patch in a new repository as one commit of the bot and pushes with a
  lease on the old tip (`publish_patch`); it reads the title and the body from the new tree. It
  then opens or updates the draft, comments the run and sets the Status. It never marks the draft
  ready.

**A stop.** A rebase that a conflict stops, a run of the agent with no commit or with a failed hook,
and a failed command stop the item: `publish` pushes nothing, comments the step, the reason and the
last message of the agent, sets Status Blocked, and records `implement.stopped`. The item gets no
new run until a clear rule of the Service removes the stop (`stop_clear.py`): a person's comment
`implement: retry`, or, for a Job that ended with no result, a continuation (#3721).

**A claim** (#2910). The Service holds the item with `owner/service` while the Job runs. `prepare`
reads the item before it clones, and `publish` before it writes and again right before the push.
When an agent or a person holds it by then, the job ends the item at once: it pushes nothing,
opens no pull request, comments why, and changes neither the Status nor the owner.

The runner template runs each phase in its own container (#3700, #8540). Only the agent container
holds no GitHub credential, so only `--phase agent` installs the git hooks of the repository.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
from collections.abc import Collection, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any, Final

import yaml
from markdown_it.tree import SyntaxTreeNode
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    ValidationError,
    model_validator,
)

from devops_cli.ai.client.models import AIClientError, AICredentialsError
from devops_cli.config.constants import (
    CONST_COMMIT_SUBJECT_MAX_CHARS,
    CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS,
    CONST_GITHUB_CLONE_URL,
    CONST_OPENSPEC_ARCHIVE_DIR,
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS,
    CONST_ROADMAP_IMPLEMENT_SCRATCH_DIR,
    CONST_ROADMAP_LABELS_PATH,
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    CONST_ROADMAP_PHASE_OUTCOME_FILE,
    CONST_ROADMAP_PHASE_STATE_FILE,
    CONST_ROADMAP_PHASE_SUMMARY_FILE,
    CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME,
    CONST_ROADMAP_SCOPE_LABEL_PREFIX,
    publish_token_permissions,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import acts_as_github_app, token_permissions_scope
from devops_cli.core.repo import ensure_data_gitignore
from devops_cli.exceptions import (
    DevOpsCLIError,
    GitHubUnauthenticatedError,
    GitOperationError,
    RoadmapImplementError,
    SecurityError,
    ServiceStoppingError,
    SharedStateUnavailableError,
)
from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.exceptions.validation import ValidationError as BodyFormError
from devops_cli.github.client import PullRequestFile
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.openspec.project import uses_openspec
from devops_cli.roadmap.body_hash import body_hashes, plan_older_than_text
from devops_cli.roadmap.claim import claimed_by
from devops_cli.roadmap.commit_title import commit_type, scopeless_title
from devops_cli.roadmap.failure import FailureAction, FailureClass, StepName
from devops_cli.roadmap.implement.implement import GIT_OPERATION, ImplementPlan, ImplementTarget
from devops_cli.roadmap.implement.implement_pull import (
    Answer,
    ChangeFacts,
    Draft,
    DraftKind,
    draft_readiness,
    is_stage_plan_pull,
)
from devops_cli.roadmap.implement.implement_report import RunReport, StopFacts
from devops_cli.roadmap.item_comments import SectionForm, fit_comments, held_comments
from devops_cli.roadmap.job_result import JobBrain, log_job_line
from devops_cli.roadmap.markdown import commonmark_parser
from devops_cli.roadmap.phases.agent import AgentReport, AgentRequest, AgentSpend, run_agent
from devops_cli.roadmap.phases.brain import (
    RunBrain,
    brain_task,
    hand_over_brain,
    prepare_brain,
    publish_brain,
)
from devops_cli.roadmap.phases.checkout import clone_branch
from devops_cli.roadmap.phases.files import (
    AgentSummary,
    OutcomeKind,
    RunFolders,
    read_output,
    read_run_file,
    write_json,
)
from devops_cli.roadmap.phases.publish import (
    NewTree,
    Published,
    PublishTarget,
    delete_branch,
    git_call,
    plan_workflows,
    publish_branch,
)
from devops_cli.roadmap.phases.rebase import rebase_or_abort
from devops_cli.roadmap.pull_form import BODY_MAX_CHARS, build_body
from devops_cli.roadmap.refine.refine import sanitize_text
from devops_cli.roadmap.shared_state import install_shared_windows
from devops_cli.roadmap.stage.stage_change import (
    closing_keyword_in,
    delivery_title,
    plan_summary,
    safe_text,
)
from devops_cli.roadmap.stage.stage_engine import StageEngine
from devops_cli.roadmap.status_sync import StatusFacts, job_holds, write_status
from devops_cli.roadmap.step_files import section_text
from devops_cli.roadmap.step_metrics import observe_implement
from devops_cli.roadmap.stores.store import (
    ImplementRecordKey,
    ImplementResult,
    ImplementStep,
    Item,
    RoadmapStore,
    StageRecordKey,
    no_item_reason,
)
from devops_cli.roadmap.title_labels import declared_label_names, title_labels
from devops_cli.security.sanitizer import mask_secrets

logger = logging.getLogger(__name__)

_SHA = r"^[0-9a-f]{40}$"
_LEASE = r"^([0-9a-f]{40})?$"
_ROW: Final[str] = "implement"
_WHAT_CHANGES_SECTION: Final[str] = "What Changes"
_WHY_SECTION: Final[str] = "Why"
_LIST_BLOCKS: Final[frozenset[str]] = frozenset({"bullet_list", "ordered_list"})
_CODE_BLOCKS: Final[frozenset[str]] = frozenset({"fence", "code_block"})
_BACKTICKS: Final[re.Pattern[str]] = re.compile(r"`+")
_CODE_SPAN: Final[re.Pattern[str]] = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)")
_SENTENCE_END: Final[re.Pattern[str]] = re.compile(r"(?<=[.?!])\s+")
# The message of the commit of the run, which `publish` writes.
_WORK_MESSAGE: Final[str] = "{title} (#{number})"
_WHY_HEADINGS: Final[frozenset[str]] = frozenset({"why"})
_SUMMARY_HEADINGS: Final[frozenset[str]] = frozenset({"summary"})
_WHAT_CHANGES_HEADINGS: Final[frozenset[str]] = frozenset({"what changes"})
# The scopes that the check `PR title / Semantic PR title` accepts in every repository, with no
# `scope/*` label (`.github/workflows/pr-title.yml`). The check refuses another scope that the
# label file of the target repository declares no label for, so the delivery title drops it (#8179).
_PR_TITLE_SPECIAL_SCOPES: Final[tuple[str, ...]] = ("ci", "deps", "docs", "main", "spec")


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ImplementState(_Model):
    """`state/state.json`, which `prepare` writes and a separate `publish` reads: the item, its
    branch and draft, the base of the patch, the lease, the default branch, the summary of the
    plan from the git log, whether the target archives a change, and what the run got of the project
    brain. `ended` says that `prepare` ended the run and wrote its end, and `reason` says why the
    plan left the item out, which `publish` prints for the log that the Service reads (#6743)."""

    repo: str
    item: int
    branch: str = ""
    pull: int | None = None
    base: str = Field(default="", pattern=r"^([0-9a-f]{40})?$")
    lease: str = Field(default="", pattern=_LEASE)
    default: str = ""
    plan_summary: str | None = None
    archive_required: bool = False
    plan_older: bool = False
    text_hash: str = ""
    ended: bool = False
    reason: str = ""
    brain: RunBrain | None = None


class AgentInput(_Model):
    """`work/input.json`, the inputs of the agent phase: the clone, the base of the patch, the
    tip of the default branch that the rebase goes onto, whether the run rebases, as `prepare`
    chose it with the base, the item, its comments, and what the run got of the project brain."""

    repo: str
    checkout: str
    base: str = Field(pattern=_SHA)
    onto: str = Field(pattern=_SHA)
    rebase: bool = True
    default: str
    item: int
    title: str
    body: str = ""
    comments: str = ""
    plan_older: bool = False
    brain: RunBrain | None = None


class ImplementOutcome(_Model):
    """`out/outcome.json` of the implement agent phase: the end of the run, the report of the
    agent, the facts of a stop, and the count of proposals files for the project brain that the
    wrapper refused."""

    kind: OutcomeKind
    report: AgentReport = AgentReport()
    stop: StopFacts | None = None
    brain_dropped: NonNegativeInt = 0

    @model_validator(mode="after")
    def _complete(self) -> ImplementOutcome:
        if (self.kind is OutcomeKind.STOPPED) != (self.stop is not None):
            raise ValueError("only a stopped outcome names a stop")
        return self


@dataclass(frozen=True)
class AgentTools:
    """What the agent phase runs with: the model and its window, whether to install the git hooks,
    which only a process with no GitHub credential does, and the folder of the `local` clone, or
    None to work in the clone of `prepare`."""

    model: Any
    window: int
    install_hooks: bool = False
    local: Path | None = None


@dataclass(frozen=True)
class _Facts:
    """What `publish` reads from the new tree: the folder of the change, the title, the body and
    the tasks of the change, and the changed paths."""

    change: str
    archived: bool
    title: str
    body: str | None
    tasks: str
    changed: tuple[str, ...]


class _PublishStop(Exception):
    """`publish` stops the item: the facts of the stop."""

    def __init__(self, stop: StopFacts) -> None:
        super().__init__(stop.reason)
        self.stop = stop


class _Claimed(Exception):
    """An agent or a person holds the item at the claim check before the push."""

    def __init__(self, owner: str) -> None:
        super().__init__(owner)
        self.owner = owner


@dataclass(frozen=True)
class ImplementFailure:
    """An item whose run failed in a way that left it alone: the class of the error and why."""

    number: int
    title: str
    error: str
    reason: str = ""


@dataclass(frozen=True)
class ImplementApplied:
    """What a run did: the items it took to a draft pull request with the final title and body
    (#6559), the items it stopped, the items it ended because an agent or a person claimed them
    (#2910), and the items whose stop or finish could not be written."""

    drafted: tuple[int, ...] = ()
    stopped: tuple[int, ...] = ()
    failed: tuple[ImplementFailure, ...] = ()
    yielded: tuple[int, ...] = ()


def plan_commit_type(paths: Iterable[str], issue_type: str | None) -> str | None:
    """The Conventional Commit type that the changed paths select (#4127). A change of only
    `tests/` uses `test`; only `docs/`, `openspec/` or Markdown files uses `docs`; only
    `.github/workflows/` or `.github/actions/` uses `ci`; any other set keeps the type of the
    issue title."""
    relevant = [
        p for p in paths if not (p == "openspec/changes" or p.startswith("openspec/changes/"))
    ]
    if not relevant or issue_type is None:
        return issue_type
    if all(p.startswith("tests/") for p in relevant):
        return "test"
    if all(
        p.startswith(("docs/", "openspec/")) or PurePosixPath(p).suffix == ".md" for p in relevant
    ):
        return "docs"
    if all(p.startswith((".github/workflows/", ".github/actions/")) for p in relevant):
        return "ci"
    return issue_type


def proposal_summary(text: str | None, section: str = "all") -> str | None:
    """The summary from `text`, the text of a `proposal.md`, or None when there is none: the first
    non-empty line of `## Summary` when `section` is 'summary' or 'all', else the first bullet of
    `## What Changes` when `section` is 'changes' or 'all', else None (#4127)."""
    if text is None:
        return None
    if section in ("summary", "all") and (sec := section_text(text, _SUMMARY_HEADINGS)):
        body = sec.partition("\n")[2]
        first_line = next((line.strip() for line in body.splitlines() if line.strip()), None)
        if first_line:
            return first_line
    if section in ("changes", "all") and (sec := section_text(text, _WHAT_CHANGES_HEADINGS)):
        body = sec.partition("\n")[2]
        for line in body.splitlines():
            s = line.strip()
            if s.startswith(("- ", "* ")) and (bullet := s[2:].strip()):
                return bullet
    return None


def _fresh(store: RoadmapStore, number: int) -> Item:
    held = store.item(number)
    if held is None:
        raise RoadmapImplementError(no_item_reason(store.issue(number)))
    return held


def _error_stop(step: ImplementStep, exc: Exception) -> StopFacts:
    """The stop that an error ends the run with: its class, its message with secrets masked, and
    the class name of the error, which the Job log and the result line name (#9275). A command
    that the process runner refuses before it starts (`SecurityError`) is `refused_tool`, as a new
    runner image meets the same refusal (#5887)."""
    error = type(exc).__name__
    reason = MESSAGES.roadmap.implement_stop_error.format(
        error=error, message=mask_secrets(str(exc))
    )
    klass = FailureClass.REFUSED_TOOL if isinstance(exc, SecurityError) else None
    return StopFacts(step=step, reason=reason, failure_class=klass, error=error)


# ── prepare ──


def _comments(store: RoadmapStore, number: int) -> str:
    """The comments of the item that the agent reads, as one section of its task (#6167)."""
    held = held_comments(store.comments_on(number))
    form = SectionForm()
    return form.text(fit_comments(held, CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS, form))


def prepare_implement(
    store: RoadmapStore,
    repo: str,
    target: ImplementTarget,
    folders: RunFolders,
    *,
    rebase: bool = True,
) -> ImplementState | ImplementResult:
    """`prepare` of one item: the state of the run, or how the run ended here. It runs git calls
    and GitHub calls only, and no program of the branch."""
    with token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS):
        install_shared_windows(repo, optional=not acts_as_github_app())
        number = target.item.number
        report = RunReport(store, repo, target, target.pull)
        folders.make()
        if (owner := claimed_by(_fresh(store, number))) is not None:
            report.yield_to(owner, MESSAGES.roadmap.implement_boundary_start)
            write_json(
                folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
                ImplementState(repo=repo, item=number, ended=True),
            )
            return ImplementResult.YIELDED
        clone = clone_branch(
            folders.work,
            url=CONST_GITHUB_CLONE_URL.format(repo=repo),
            issue=number,
            branch=target.branch,
        )
        ensure_data_gitignore(clone.path / ".data")
        (clone.path / CONST_ROADMAP_IMPLEMENT_SCRATCH_DIR).mkdir(parents=True, exist_ok=True)
        implement_pr: str | None = None
        if target.pull is not None and not is_stage_plan_pull(
            store, repo, target.item, target.pull
        ):
            implement_pr = str(target.pull)
        marks: dict[Any, str | None] = {
            ImplementRecordKey.BRANCH: target.branch,
            ImplementRecordKey.RESULT: None,
            ImplementRecordKey.PUBLISHED_SHA: None,
            ImplementRecordKey.REPAIR_ROUNDS: None,
            # The draft of this run: a draft of an earlier Job that the plan did not find open goes.
            ImplementRecordKey.PR: implement_pr,
        }
        if target.retry:
            for key in (
                ImplementRecordKey.STOPPED,
                ImplementRecordKey.STOP_STEP,
                ImplementRecordKey.STOP_ERROR,
                ImplementRecordKey.FAILURE,
                ImplementRecordKey.LEFT_ACTION,
                ImplementRecordKey.CHECK,
                ImplementRecordKey.SPEND,
                ImplementRecordKey.SPEND_COUNTED,
            ):
                marks[key] = None
        write_status(store, _fresh(store, number), StatusFacts(job_active=True), marks=marks)
        record = target.item.job_record
        try:
            proposal = f":(glob){CONST_OPENSPEC_CHANGES_DIR}/{number}-*/proposal.md"
            subject = git_call(
                clone.path,
                "log",
                "-1",
                "--diff-filter=A",
                "--format=%s",
                "HEAD",
                "--",
                proposal,
                home=folders.state,
            )
            archive = uses_openspec(clone.path, f"origin/{clone.default}", operation=GIT_OPERATION)
            comments = _comments(store, number)
        except (DevOpsCLIError, subprocess.TimeoutExpired) as exc:
            report.stop(_error_stop(ImplementStep.REBASE, exc))
            write_json(
                folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
                ImplementState(repo=repo, item=number, ended=True),
            )
            return ImplementResult.STOPPED
        base = clone.lease if clone.lease and not rebase else clone.base
        current = _fresh(store, number)
        plan_older = plan_older_than_text(current)
        text_hash = body_hashes(current.body)[0]
        summary = record.get(ImplementRecordKey.PLAN_SUMMARY) or plan_summary(
            subject.strip(), number
        )
        if summary and not record.get(ImplementRecordKey.PLAN_SUMMARY):
            store.set_marks(current, {ImplementRecordKey.PLAN_SUMMARY: summary})
        brain = prepare_brain(
            folders,
            clone.path,
            repo=repo,
            title=current.title,
            body=current.body,
            run=current.job_record.get(ImplementRecordKey.JOB) or "",
        )
        state = ImplementState(
            repo=repo,
            item=number,
            branch=target.branch,
            pull=target.pull,
            base=base,
            lease=clone.lease,
            default=clone.default,
            plan_summary=summary,
            archive_required=archive,
            plan_older=plan_older,
            text_hash=text_hash,
            brain=brain,
        )
        write_json(folders.state / CONST_ROADMAP_PHASE_STATE_FILE, state)
        inputs = AgentInput(
            repo=repo,
            checkout=str(clone.path),
            base=base,
            onto=clone.base,
            rebase=rebase,
            default=clone.default,
            item=number,
            title=current.title,
            body=mask_secrets(current.body),
            comments=comments,
            plan_older=plan_older,
            brain=brain,
        )
        write_json(folders.work / CONST_ROADMAP_PHASE_INPUT_FILE, inputs)
        return state


def prepare_left_out(plan: ImplementPlan, item: int, folders: RunFolders) -> None:
    """`prepare` of an item that the plan leaves out: a state that says the run ended, and why.
    `agent` and `publish` run after `prepare` in their own containers (#3700), and they end with
    nothing to do, as the one process did."""
    with token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS):
        reason = next(
            (out.reason for out in (*plan.left_out, *plan.unmatched) if out.number == item), ""
        )
        folders.make()
        write_json(
            folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
            ImplementState(repo=plan.repo, item=item, ended=True, reason=reason),
        )


# ── agent ──


def _task(inputs: AgentInput, taken: tuple[str, ...]) -> str:
    """The task of the agent: the change of the item, the files of the default branch that the
    rebase took, the project brain, and the item and its comments as data."""
    texts = MESSAGES.roadmap
    folder = Path(inputs.checkout) / CONST_OPENSPEC_CHANGES_DIR
    changes = sorted(path.name for path in folder.glob(f"{inputs.item}-*") if path.is_dir())
    template = texts.agent_task_implement if changes else texts.agent_task_archived
    parts = [
        template.format(
            change=f"{CONST_OPENSPEC_CHANGES_DIR}/{changes[0]}" if changes else "",
            number=inputs.item,
            repo=inputs.repo,
            default=inputs.default,
        )
    ]
    if inputs.plan_older:
        parts.append(texts.agent_task_revise_plan)
    if taken:
        parts.append(texts.agent_task_taken.format(files=", ".join(f"`{name}`" for name in taken)))
    parts.extend(brain_task(inputs.brain))
    parts.append(texts.agent_task_item.format(title=inputs.title, body=inputs.body))
    if inputs.comments:
        parts.append(inputs.comments)
    return "\n\n".join(parts)


def _agent_outcome(inputs: AgentInput, tools: AgentTools) -> ImplementOutcome:
    """The rebase and the run of the agent: the outcome of the phase."""
    path = Path(inputs.checkout)
    step = ImplementStep.REBASE
    try:
        taken: tuple[str, ...] = ()
        if inputs.rebase:
            rebased = rebase_or_abort(
                path,
                inputs.onto,
                operation=GIT_OPERATION,
                model=tools.model,
                issue=inputs.item,
                row=_ROW,
                window=tools.window,
            )
            if rebased.reason:
                stop = StopFacts(
                    step=step,
                    reason=rebased.reason,
                    failure_class=FailureClass.CONFLICT
                    if rebased.conflict
                    else FailureClass.CI_INFRA,
                    action_left=FailureAction.WAIT if rebased.conflict else None,
                )
                return ImplementOutcome(kind=OutcomeKind.STOPPED, stop=stop)
            taken = rebased.taken
        step = ImplementStep.AGENT
        report = run_agent(
            tools.model,
            AgentRequest(
                checkout=path,
                base=inputs.onto,
                default_ref=f"origin/{inputs.default}",
                task=_task(inputs, taken),
                row=_ROW,
                install_hooks=tools.install_hooks,
            ),
            window=tools.window,
        )
    except AICredentialsError, GitHubUnauthenticatedError, ServiceStoppingError:
        raise
    except (DevOpsCLIError, AIClientError, subprocess.TimeoutExpired) as exc:
        return ImplementOutcome(kind=OutcomeKind.STOPPED, stop=_error_stop(step, exc))
    if not report.reason:
        return ImplementOutcome(kind=OutcomeKind.DONE, report=report)
    stop = StopFacts(
        step=step,
        reason=report.reason,
        last_message=report.last_message,
        check=report.check,
        check_log=report.log,
        repair_rounds=report.repair_rounds,
        failure_class=report.failure,
        error=report.error,
    )
    return ImplementOutcome(kind=OutcomeKind.STOPPED, report=report, stop=stop)


@contextmanager
def _local_clone(inputs: AgentInput, local: Path | None) -> Iterator[AgentInput]:
    """The inputs with a copy of the clone of `prepare` in the folder `local` as the checkout
    (#12070). The issue branch goes back to the clone of `prepare` when the run ends or an
    exception stops it, so `publish` and a retry of the step find the commits. Files that no
    commit holds stay in the copy. A signal that ends the process gives nothing back: no retry
    follows it, and the claim goes with the Workflow."""
    if local is None:
        yield inputs
        return
    clone = Path(inputs.checkout)
    branch = git_call(clone, "symbolic-ref", "--short", "HEAD").strip()
    if local.exists():
        shutil.rmtree(local)
    shutil.copytree(clone, local, symlinks=True)
    try:
        yield inputs.model_copy(update={"checkout": str(local)})
    finally:
        # The rebase of the run rewrites the branch, and the clone has it checked out.
        refspec = f"+refs/heads/{branch}:refs/heads/{branch}"
        git_call(clone, "fetch", "--quiet", "--no-tags", "--update-head-ok", str(local), refspec)
        git_call(clone, "reset", "--quiet", "--hard", "HEAD")


def agent_implement(folders: RunFolders, tools: AgentTools) -> None:
    """The agent phase of one item: the run in the clone of `prepare`, or in its local copy, then
    the outcome. A run folder whose `prepare` ended the run holds no inputs, and the phase writes
    nothing. It reads no store and makes no GitHub call."""
    inputs_file = folders.work / CONST_ROADMAP_PHASE_INPUT_FILE
    if not inputs_file.is_file():
        return
    inputs = AgentInput.model_validate_json(inputs_file.read_text(encoding="utf-8"))
    outcome: ImplementOutcome | None = None
    try:
        with _local_clone(inputs, tools.local) as inputs:
            outcome = _agent_outcome(inputs, tools)
    except GitOperationError as exc:
        # The run ended, but its branch did not go back: the item stops, and it keeps its report.
        if outcome is None:
            raise
        stop = outcome.stop or _error_stop(ImplementStep.AGENT, exc)
        outcome = ImplementOutcome(kind=OutcomeKind.STOPPED, report=outcome.report, stop=stop)
    out = folders.make_out()
    dropped = hand_over_brain(folders, Path(inputs.checkout), inputs.brain)
    outcome = outcome.model_copy(update={"brain_dropped": dropped})
    write_json(out / CONST_ROADMAP_PHASE_OUTCOME_FILE, outcome)
    write_json(out / CONST_ROADMAP_PHASE_SUMMARY_FILE, AgentSummary())


# ── publish ──


def _masked(value: Any) -> Any:
    """`value`, a value of JSON, with each text masked."""
    if isinstance(value, str):
        return mask_secrets(value)
    if isinstance(value, list):
        return [_masked(item) for item in value]
    if isinstance(value, dict):
        # An error of the model names a key that the model does not declare.
        return {safe_text(mask_secrets(str(key))): _masked(item) for key, item in value.items()}
    return value


def read_implement_outcome(folders: RunFolders) -> ImplementOutcome:
    """`outcome.json` of the agent phase, read as data, with each text masked."""
    data = read_output(
        folders, CONST_ROADMAP_PHASE_OUTCOME_FILE, limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES
    )
    try:
        outcome = ImplementOutcome.model_validate(_masked(json.loads(data)))
    except (ValueError, ValidationError) as exc:
        raise PhaseOutputError("The output `outcome.json` is not of its model") from exc
    # A tool names a line of the result line of the Job, so it goes on one line.
    tools = outcome.report.tools
    safe = tools.model_copy(
        update={"top": safe_text(tools.top), "error_class": safe_text(tools.error_class)}
    )
    update: dict[str, Any] = {"report": outcome.report.model_copy(update={"tools": safe})}
    if outcome.stop is not None:
        # The error names a line of the Job log and a name of the result line (#9275).
        update["stop"] = replace(outcome.stop, error=safe_text(outcome.stop.error))
    return outcome.model_copy(update=update)


def _report(
    store: RoadmapStore,
    state: ImplementState,
    outcome: ImplementOutcome,
    brain: JobBrain | None,
) -> RunReport:
    item = _fresh(store, state.item)
    target = ImplementTarget(item=item, branch=state.branch, pull=state.pull)
    held = item.job_record.get(ImplementRecordKey.SPEND)
    return RunReport(
        store,
        state.repo,
        target,
        state.pull,
        run=outcome.report,
        earlier=AgentSpend.model_validate_json(held) if held else AgentSpend(),
        brain=brain,
    )


def _change(tree: NewTree, number: int) -> tuple[str, bool] | None:
    """The folder of the change of item `number` in the new tree, and whether it is archived."""
    archived = re.compile(rf"^\d{{4}}-\d{{2}}-\d{{2}}-{number}-")
    if names := [name for name in tree.names(CONST_OPENSPEC_ARCHIVE_DIR) if archived.match(name)]:
        return f"{CONST_OPENSPEC_ARCHIVE_DIR}/{names[0]}", True
    if names := [n for n in tree.names(CONST_OPENSPEC_CHANGES_DIR) if n.startswith(f"{number}-")]:
        return f"{CONST_OPENSPEC_CHANGES_DIR}/{names[0]}", False
    return None


def valid_scope_labels(declared: Collection[str]) -> tuple[str, ...]:
    """The label names that the title check of the target repository accepts: `declared`, the
    names of the labels of its `.github/labels.yml`, then `scope/<scope>` for each scope of
    `_PR_TITLE_SPECIAL_SCOPES`, which the check accepts with no label (#8179)."""
    special = tuple(
        f"{CONST_ROADMAP_SCOPE_LABEL_PREFIX}{scope}" for scope in _PR_TITLE_SPECIAL_SCOPES
    )
    return (*declared, *special)


def _declared_labels(tree: NewTree, step: ImplementStep) -> tuple[str, ...]:
    """The label names that `.github/labels.yml` of the new tree declares, or none when the tree
    holds no such file. A file that is not YAML or not a label list stops the item at `step`."""
    text = tree.text(CONST_ROADMAP_LABELS_PATH)
    if text is None:
        return ()
    try:
        return declared_label_names(text)
    except (yaml.YAMLError, ValidationError) as exc:
        reason = MESSAGES.roadmap.implement_stop_labels_refused.format(
            path=CONST_ROADMAP_LABELS_PATH, error=exc
        )
        raise _PublishStop(StopFacts(step=step, reason=reason)) from exc


def _refused_scope_title(title: str, declared: Collection[str]) -> str:
    """`title` without its scope when the title check of the target repository refuses it (#8179):
    a scope that is no label of `declared` and is no special scope goes, and the summary stays."""
    if title_labels(title, valid_scope_labels(declared)).undeclared_scope is None:
        return title
    return scopeless_title(title)


def _title(
    item: Item,
    summary: str | None,
    changed: tuple[str, ...],
    step: ImplementStep,
    declared: Collection[str],
) -> str:
    """The title of the pull request (#2714, #4127, #5341): the type of the changed paths, the
    scope of the issue and the summary of the plan; else, or when that title holds a closing
    keyword, the summary of the title of the issue. A scope that the title check of the target
    repository refuses goes from the title, and the summary stays (#8179). A title with no
    Conventional Commit type or over the limit of commitizen, and a title of the issue with a
    closing keyword, which a squash merge would put in the subject, stop the item before the push
    (#3292, #6670)."""
    title = delivery_title(item.title)
    if summary is not None:
        issue_kind = commit_type(item.title)
        kind = plan_commit_type(changed, issue_kind) if (changed and issue_kind) else issue_kind
        candidate = delivery_title(item.title, summary, kind)
        # The squash merge takes the title as its subject, so a closing keyword would close
        # another issue (#6670).
        if issue_kind and closing_keyword_in(candidate) is None:
            title = candidate
    title = _refused_scope_title(title, declared)
    texts = MESSAGES.roadmap
    if (keyword := closing_keyword_in(title)) is not None:
        reason = texts.implement_title_closing_keyword.format(keyword=keyword, title=title)
    elif commit_type(title) is None or len(title) > CONST_COMMIT_SUBJECT_MAX_CHARS:
        reason = texts.implement_stop_title_refused.format(
            limit=CONST_COMMIT_SUBJECT_MAX_CHARS, title=title
        )
    else:
        return title
    raise _PublishStop(StopFacts(step=step, reason=reason))


def _sentence_units(text: str) -> list[str]:
    """The sentences of `text`, with no sentence cut: the split follows `.`, `?` or `!` and
    whitespace, outside a code span."""
    spans = [span.span() for span in _CODE_SPAN.finditer(text)]
    ends = [
        end.span()
        for end in _SENTENCE_END.finditer(text)
        if not any(first < end.start() < last for first, last in spans)
    ]
    starts = [0, *(after for _, after in ends)]
    stops = [*(before for before, _ in ends), len(text)]
    return [text[start:stop] for start, stop in zip(starts, stops, strict=True)]


def _code_unit(code: str) -> str:
    """The text of a code block as one code span. A fence on its own line can stay open in the body
    and take the `Closes` line into the code."""
    text = " ".join(code.split())
    ticks = "`" * (max(map(len, _BACKTICKS.findall(text)), default=0) + 1)
    return f"{ticks} {text} {ticks}" if text else ""


def _section_units(section: str) -> list[str]:
    """The whole units of a proposal section, each on one line: one unit for each top-level list
    point with its continuation lines, one for each sentence of a paragraph, and one for each other
    block. A code block is one code span. The section text is masked before the split."""
    lines = mask_secrets(section).splitlines()
    units: list[str] = []
    for block in SyntaxTreeNode(commonmark_parser().parse("\n".join(lines))).children:
        points = block.children if block.type in _LIST_BLOCKS else [block]
        for point in points:
            if point.type in _CODE_BLOCKS:
                units.append(_code_unit(point.content))
                continue
            first, last = point.map or (0, 0)
            text = " ".join(" ".join(lines[first:last]).split())
            units.extend(_sentence_units(text) if point.type == "paragraph" else [text])
    return [unit for unit in units if unit]


def _joined_sections(what_changes: list[str], why: list[str]) -> str:
    """The two sections joined in order: the units of a section by a newline and the two sections
    by a blank line. A section with no unit adds nothing."""
    return "\n\n".join("\n".join(units) for units in (what_changes, why) if units)


def _fit_sections(what_changes: list[str], why: list[str]) -> str | None:
    """The longest text of at most `BODY_MAX_CHARS` characters that holds whole units only. The
    trailing units of `why` go first, then those of `what_changes`, and each section keeps one
    unit. When one unit of each does not fit, the text holds `what_changes` alone, else `why`
    alone. None says that no first unit fits.

    The rewrite of a handle, a link or a tag reads the full text, because a stray backtick of one
    unit can pair with a code span of another one."""
    choices = (
        *((what_changes, why[:count]) for count in range(len(why), 0, -1)),
        *((what_changes[:count], why[:1]) for count in range(len(what_changes) - 1, 0, -1)),
        *((what_changes[:count], []) for count in range(len(what_changes), 0, -1)),
        *(([], why[:count]) for count in range(len(why), 0, -1)),
    )
    joined = (_joined_sections(what_units, why_units) for what_units, why_units in choices)
    texts = (sanitize_text(text, set()) for text in joined if len(text) <= BODY_MAX_CHARS)
    return next((text for text in texts if len(text) <= BODY_MAX_CHARS), None)


def _section_fallback(what_changes: str, why: str) -> str | None:
    """The WARNING message for the first proposal section that cannot go in the body: absent or
    empty, or with a closing keyword. None says that both sections are valid."""
    texts = MESSAGES.roadmap
    for section, text in (
        (_WHAT_CHANGES_SECTION, what_changes),
        (_WHY_SECTION, why),
    ):
        masked = mask_secrets(text)
        if not safe_text(masked):
            return texts.implement_body_section_empty.format(section=section)
        keyword = closing_keyword_in(masked)
        if keyword is not None:
            return texts.implement_body_section_closing_keyword.format(
                section=section, keyword=keyword
            )
    return None


def _title_body(item: Item, change: str) -> str:
    """The body of the pull request with the title of the item as its text. A title that is
    empty, too long or holds a closing keyword stops the item."""
    text = safe_text(item.title)
    if text and len(text) <= BODY_MAX_CHARS and closing_keyword_in(text) is None:
        try:
            return build_body(why=text, issue=item.number, change=change)
        except BodyFormError:
            pass
    raise _PublishStop(
        StopFacts(
            step=ImplementStep.PULL_REQUEST,
            reason=MESSAGES.roadmap.implement_stop_body_refused.format(problems=change),
            failure_class=FailureClass.REFUSED_REPLY,
        )
    )


def _body(item: Item, change: str, what_changes: str, why: str) -> str:
    """The body of the pull request from the `## What Changes` and `## Why` sections of the
    proposal, checked (#3215, #11553): masked, short enough, and with no closing keyword; else the
    title of the item, with one WARNING record that names the reason. The length of a section
    stops no delivery."""
    texts = MESSAGES.roadmap
    fallback = _section_fallback(what_changes, why)
    if fallback is None:
        text = _fit_sections(_section_units(what_changes), _section_units(why))
        if text is None:
            fallback = texts.implement_body_sections_too_long.format(limit=BODY_MAX_CHARS)
        else:
            try:
                return build_body(why=text, issue=item.number, change=change)
            except BodyFormError as exc:
                fallback = texts.implement_body_section_refused.format(problems=exc)
    logger.warning(fallback)
    return _title_body(item, change)


def _describe(store: RoadmapStore, state: ImplementState, item: Item, tree: NewTree) -> _Facts:
    """The facts of the new tree: the change, the title, the body and the tasks."""
    found = _change(tree, state.item)
    proposal = tree.text(f"{found[0]}/proposal.md") if found else None
    if state.plan_older:
        summary = (
            proposal_summary(proposal, "summary")
            or proposal_summary(proposal, "changes")
            or state.plan_summary
        )
    else:
        summary = (
            proposal_summary(proposal, "summary")
            or state.plan_summary
            or proposal_summary(proposal, "changes")
        )
    # The title of a draft that exists is a write of the pull request; a new branch gets it at
    # its first push.
    step = ImplementStep.PULL_REQUEST if state.pull else ImplementStep.PUSH
    title = _title(item, summary, tree.changed, step, _declared_labels(tree, step))
    if found is None:
        return _Facts("", False, title, None, "", tree.changed)
    change, archived = found
    tasks = tree.text(f"{change}/tasks.md") or ""
    what_changes = section_text(proposal or "", _WHAT_CHANGES_HEADINGS).partition("\n")[2]
    why = section_text(proposal or "", _WHY_HEADINGS).partition("\n")[2]
    return _Facts(
        change, archived, title, _body(item, change, what_changes, why), tasks, tree.changed
    )


def _push(
    store: RoadmapStore, state: ImplementState, report: RunReport, folders: RunFolders
) -> tuple[Published | None, _Facts | None]:
    """The publish of the real branch clone: the commit and the facts of the new tree. The claim
    check runs right before the push; a draft that exists gets its title and body first (#3991)."""
    number = state.item
    item = _fresh(store, number)
    clone_path = folders.work / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME
    session = get_github_session()
    target = PublishTarget(
        url=CONST_GITHUB_CLONE_URL.format(repo=state.repo),
        branch=state.branch,
        base=state.base,
        lease=item.job_record.get(ImplementRecordKey.PUBLISHED_SHA) or state.lease,
        author=session.login,
        email=session.commit_email,
        workflow_paths=plan_workflows(state.repo, state.default, number),
    )
    held: list[_Facts] = []

    def before_push(tree: NewTree) -> None:
        if (owner := claimed_by(_fresh(store, number))) is not None:
            raise _Claimed(owner)
        facts = _describe(store, state, item, tree)
        if state.pull is not None and facts.body is not None:
            report.delivery_metadata(state.pull, facts.title, facts.body)
        held.append(facts)

    # The new repository goes to the temporary folder: `publish` mounts the run folder read-only
    # (#3700).
    with token_permissions_scope(publish_token_permissions(workflows=bool(target.workflow_paths))):
        published = publish_branch(
            target, clone_path, default_branch=state.default, before_push=before_push
        )
    if published is not None:
        store.set_marks(_fresh(store, number), {ImplementRecordKey.PUBLISHED_SHA: published.commit})
    return published, (held[0] if held else None)


def _open_draft(
    store: RoadmapStore, state: ImplementState, published: Published, title: str
) -> int:
    """Open the draft pull request of a new branch and record it. An open draft of the branch that
    the App opened, as an earlier `publish` of the run that died before its mark, is updated; an
    open pull request of another account stops the item, and the job writes nothing to it. A draft
    that GitHub refuses takes the branch off `origin` again when this run made it (`prepare` found
    no branch), so no branch stays without a pull request."""
    from devops_cli.roadmap.steps.open import OpenRequest, open_or_update

    found = get_github_session().client.find_open_pull(
        state.repo, head=state.branch, base=state.default
    )
    if found is not None and found.author != load_settings().service.github_app.bot_login:
        raise _PublishStop(
            StopFacts(
                step=ImplementStep.PUSH,
                reason=MESSAGES.roadmap.implement_stop_pull_of_another.format(
                    branch=state.branch, pull=found.number, author=found.author
                ),
            )
        )
    try:
        opened = open_or_update(
            OpenRequest(
                repo=state.repo,
                head=state.branch,
                base=state.default,
                title=title,
                body=MESSAGES.roadmap.implement_pull_body_draft.format(number=state.item),
                kind="delivery",
                item=state.item,
                store=store,
                lookup_existing=found is not None,
                retry_refused=False,
                reviewers=(RepoRef(state.repo).owner,),
            )
        )
    except DevOpsCLIError as exc:
        if not state.lease:
            delete_branch(
                PublishTarget(
                    url=CONST_GITHUB_CLONE_URL.format(repo=state.repo),
                    branch=state.branch,
                    base=published.commit,
                    lease=published.commit,
                    author="",
                    email="",
                )
            )
        raise _PublishStop(
            StopFacts(
                step=ImplementStep.PUSH,
                reason=MESSAGES.roadmap.implement_stop_draft_failed.format(
                    branch=state.branch, output=mask_secrets(str(exc))
                ),
            )
        ) from exc
    store.set_marks(_fresh(store, state.item), {ImplementRecordKey.PR: str(opened.number)})
    return opened.number


def _require_complete(
    store: RoadmapStore,
    state: ImplementState,
    pull: int,
    facts: _Facts,
    report: AgentReport,
) -> None:
    """Stop the item when `draft_readiness` refuses the draft `pull` with no check runs (#6559):
    the change is present, each task is ticked, and it is archived where the target requires it.
    The facts come from the new tree."""
    status = get_github_session().client.get_pull_status(state.repo, pull)
    change: ChangeFacts | None = None
    if facts.change:
        change = ChangeFacts(
            archived=facts.archived,
            tasks_text=facts.tasks,
            archive_required=state.archive_required,
        )
    files = tuple(PullRequestFile(filename=name, status="modified") for name in facts.changed)
    draft = Draft(
        kind=DraftKind.IMPLEMENT,
        pull=status,
        item=_fresh(store, state.item),
        change=change,
        files=files,
    )
    readiness = draft_readiness(draft)
    if readiness.answer is not Answer.READY:
        raise _PublishStop(
            StopFacts(
                step=ImplementStep.READY,
                reason=readiness.reason,
                last_message=report.last_message,
            )
        )


def _publish_done(
    store: RoadmapStore,
    state: ImplementState,
    outcome: ImplementOutcome,
    report: RunReport,
    folders: RunFolders,
) -> ImplementResult:
    """The writes of a run that reached its end: the push, the draft, the comment of the run, the
    readiness of the draft and the end at the draft. The push and the draft are the sample of the
    step `publish` of the metrics."""
    with observe_implement(state.repo, StepName.PUBLISH):
        published, facts = _push(store, state, report, folders)
        if published is None or facts is None:
            raise _PublishStop(
                StopFacts(
                    step=ImplementStep.PUSH,
                    reason=MESSAGES.roadmap.implement_stop_publish_empty,
                )
            )
        # The pushed tree passed the hooks of the repository (#4070).
        done_marks: dict[Any, str | None] = {ImplementRecordKey.CHECKED_SHA: published.commit}
        if state.plan_older and state.text_hash:
            done_marks[StageRecordKey.TEXT_HASH] = state.text_hash
        store.set_marks(_fresh(store, state.item), done_marks)
        pull = state.pull
        if pull is None:
            pull = _open_draft(store, state, published, facts.title)
            report.pull = pull
            report.delivered_title = facts.title
    if state.pull is None and facts.body is not None:
        report.delivery_metadata(pull, facts.title, facts.body)
    report.write_pull_comment(pull)
    _require_complete(store, state, pull, facts, outcome.report)
    report.end_drafted(pull, published.commit)
    return ImplementResult.DRAFTED


def publish_implement(
    store: RoadmapStore, state: ImplementState, folders: RunFolders
) -> ImplementResult | None:
    """`publish` of one item: the GitHub writes of the outcome of the agent phase. A run that
    `prepare` ended gets none, and a second `publish` of the same run, whose first one wrote a
    result, gets none either."""
    if state.ended:
        return None
    with token_permissions_scope(publish_token_permissions(workflows=False)):
        install_shared_windows(state.repo, optional=not acts_as_github_app())
        item = _fresh(store, state.item)
        record = item.job_record
        # `prepare` cleared the result: a result here is the end of an earlier `publish` of this run.
        if ended := record.get(ImplementRecordKey.RESULT):
            return ImplementResult(ended)
        if state.pull is None and (recorded := record.get(ImplementRecordKey.PR)):
            # An earlier `publish` of this run opened the draft of the new branch.
            state = state.model_copy(update={"pull": int(recorded)})
        outcome = read_implement_outcome(folders)
        brain = publish_brain(
            folders,
            state.brain,
            repo=state.repo,
            row=_ROW,
            engine=StageEngine.CODER.value,
            dropped=outcome.brain_dropped,
        )
        report = _report(store, state, outcome, brain)
        try:
            if (owner := claimed_by(item)) is not None:
                raise _Claimed(owner)
            if outcome.stop is not None:
                report.stop(outcome.stop)
                return ImplementResult.STOPPED
            return _publish_done(store, state, outcome, report, folders)
        except _Claimed as claimed:
            report.yield_to(claimed.owner, _boundary(outcome))
            return ImplementResult.YIELDED
        except _PublishStop as exc:
            report.stop(exc.stop)
            return ImplementResult.STOPPED
        except (
            AICredentialsError,
            GitHubUnauthenticatedError,
            ServiceStoppingError,
            SharedStateUnavailableError,
        ):
            raise
        except (DevOpsCLIError, GitOperationError, subprocess.TimeoutExpired) as exc:
            report.stop(_error_stop(ImplementStep.PUSH, exc))
            return ImplementResult.STOPPED


def _boundary(outcome: ImplementOutcome) -> str:
    """Where the run was when an agent or a person claimed the item: the step of the stop, or the
    end of the run."""
    if outcome.stop is None:
        return MESSAGES.roadmap.implement_boundary_end
    return MESSAGES.roadmap.implement_boundary_stop.format(
        step=MESSAGES.roadmap.implement_step_names[outcome.stop.step]
    )


def _read_state(folders: RunFolders) -> ImplementState:
    data = read_run_file(
        folders,
        folders.state,
        CONST_ROADMAP_PHASE_STATE_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        return ImplementState.model_validate_json(data)
    except ValidationError as exc:
        raise PhaseOutputError(
            f"The state file of the run is not of its model: {exc.error_count()} error(s)"
        ) from None


def _record_skip(store: RoadmapStore, number: int) -> ImplementResult | None:
    """Record `skipped`, the end of a Job whose own selection left its item out, so the Service
    counts no stop (#8001). Only the Job that the record names and that no round reported writes
    it, and only on a record with no result: a Job that a person starts has no record of its
    own."""
    # Fresh read: keep a skipped result that a round already reported.
    held = store.item(number, fresh=True)
    if held is None or not job_holds(held) or held.job_record.get(ImplementRecordKey.RESULT):
        return None
    store.set_marks(held, {ImplementRecordKey.RESULT: ImplementResult.SKIPPED})
    return ImplementResult.SKIPPED


def publish_phase(
    store: RoadmapStore, folders: RunFolders, *, repo: str, item: int
) -> ImplementResult | None:
    """`--phase publish` for item `item` of `repo`: the state file, read as data, must name that
    item, and the branch that `prepare` recorded on the item."""
    with token_permissions_scope(publish_token_permissions(workflows=False)):
        state = _read_state(folders)
        if (state.repo, state.item) != (repo, item):
            raise PhaseOutputError("The state file of the run names another item")
        if state.ended:
            if not state.reason:
                return None
            # The Service reads the log of `publish`, so the reason is masked as each line of the
            # log of the runner is.
            line = MESSAGES.roadmap.implement_phase_left_out.format(item=item, reason=state.reason)
            log_job_line(line)
            return _record_skip(store, item)
        recorded = _fresh(store, item).job_record.get(ImplementRecordKey.BRANCH)
        if recorded != state.branch:
            raise PhaseOutputError("The state file of the run names another branch")
        return publish_implement(store, state, folders)


__all__ = [
    "AgentInput",
    "AgentTools",
    "ImplementApplied",
    "ImplementFailure",
    "ImplementOutcome",
    "ImplementState",
    "agent_implement",
    "prepare_implement",
    "publish_implement",
    "publish_phase",
    "read_implement_outcome",
]
