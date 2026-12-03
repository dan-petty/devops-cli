"""The live run of the golden set: the real stage code on each case with a chosen model (#3028).

For each case the run checks out the tracked files of the staging commit, makes the `Item` from the
issue text of the case, and calls `plan_item`, which is the planner of the job: the planner call,
the checks of the reply (`check_proposal`), the returns of a refused reply, the measure of the
groups and `openspec validate`. A recording client keeps the replies that the job saw. The first
reply is judged by the gates again, against the tree of the checkout, so the score shows what the
model did before the gates sent a reply back.

The client sends a reply that breaks the schema back to the model inside one call, so the run
cannot see it. A case whose model breaks the schema twice ends `failed` with no first reply: the
score counts it as neither avoided nor caught.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from devops_cli.ai.client.models import (
    AIClientError,
    AICredentialsError,
    StructuredOutputValidationError,
)
from devops_cli.config.constants import CONST_OPENSPEC_CHANGES_DIR
from devops_cli.config.defaults import StageArm, StageToolset
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import (
    GitOperationError,
    RoadmapStageDegenerateError,
    RoadmapStageError,
    ToolExecutionError,
)
from devops_cli.lang import MESSAGES
from devops_cli.openspec.tool import OpenSpecTool
from devops_cli.roadmap.agent_run import RunTrace
from devops_cli.roadmap.clone_git import checkout_at
from devops_cli.roadmap.plan_check import PlanFolder, folder_problems
from devops_cli.roadmap.refine.refine_investigation import task_window
from devops_cli.roadmap.stage.stage import (
    OverBudget,
    StageClient,
    StagedChange,
    openspec_tool,
    plan_item,
)
from devops_cli.roadmap.stage.stage_change import StageProposal, render_change
from devops_cli.roadmap.stage.stage_eval_cases import GateName, StageCase
from devops_cli.roadmap.stage.stage_eval_gates import PlanUnderTest, run_gates
from devops_cli.roadmap.stage.stage_eval_guide import GuideClient
from devops_cli.roadmap.stage.stage_paths import StagedTree
from devops_cli.roadmap.stage.stage_registry import RegistryCount, registry_table
from devops_cli.roadmap.stage.stage_specs import read_base_specs
from devops_cli.roadmap.stage.stage_toolbox import ToolboxClient
from devops_cli.roadmap.stores.store import Item
from devops_cli.security.sanitizer import mask_secrets

_OPERATION = "roadmap.eval.stage"
# Where the issues of the cases link to: the run reads no issue from GitHub.
_ISSUE_URL = "https://example.com/issues/{number}"


class Outcome(StrEnum):
    """How a case ended. `refused` is a plan that the checks refused after the last return.
    `degenerate` is a plan reply with a placeholder in every text, which the job refuses at once
    (#4204)."""

    STAGED = "staged"
    REFUSED = "refused"
    DEGENERATE = "degenerate"
    OVER_BUDGET = "over_budget"
    FAILED = "failed"


@dataclass(frozen=True)
class CaseRun:
    """The run of one case: how it ended and why, the model calls that the planner made, the
    problems that each gate found in the first reply (None when no reply came), the first plan
    that the model gave (None when no reply came), the arm of the run (#5501), and the lines that
    the rules of the plan check find in the first plan (None when no reply came)."""

    name: str
    outcome: Outcome
    reason: str
    calls: int
    first: dict[GateName, list[str]] | None
    plan: StageProposal | None = None
    arm: StageArm = "A"
    first_plan_check: list[str] | None = None


class RecordingClient:
    """A stage client that keeps the replies of the model and counts the calls."""

    def __init__(self, inner: StageClient) -> None:
        self._inner = inner
        self.replies: list[StageProposal] = []
        self.calls = 0

    @property
    def reads_specs(self) -> bool:
        """Whether the inner client reads the specs with `read_spec`, as the job does."""
        return bool(getattr(self._inner, "reads_specs", False))

    def chat_structured[M: BaseModel](
        self, system: str, prompt: str, schema: type[M], *, max_retries: int
    ) -> M:
        """The reply of the inner client, kept when it is a plan."""
        self.calls += 1
        reply = self._inner.chat_structured(system, prompt, schema, max_retries=max_retries)
        if isinstance(reply, StageProposal):
            self.replies.append(reply)
        return reply


def item_of(case: StageCase) -> Item:
    """The item the job plans for the case: the title and the body of the issue."""
    return Item(
        number=case.issue,
        title=case.title,
        url=_ISSUE_URL.format(number=case.issue),
        body=case.issue_body,
    )


def _first_reply_problems(
    case: StageCase,
    reply: StageProposal,
    source: Path,
    openspec: OpenSpecTool | None,
    registry: Sequence[RegistryCount] = (),
    budget: int = 0,
) -> tuple[dict[GateName, list[str]], list[str]]:
    """What each gate finds in the first reply, against the files of the checkout and the change
    folder that the reply would write, and the lines that the rules of the plan check find in that
    folder (#5501). The rules of the title and the body of the pull request stay out, as they need
    the pull request. `openspec` lists the base specs of the checkout."""
    specs = read_base_specs(source, openspec)
    known = frozenset(specs)
    files = render_change(case.change, reply, known, created=datetime.now(UTC).date())
    tree = StagedTree.read(source, operation=_OPERATION).with_files(files)
    requirements = {name: spec.requirements for name, spec in specs.items()}
    gates = run_gates(
        PlanUnderTest.of_reply(reply, tree, known, requirements, case.issue_body, registry=registry)
    )
    folder = PlanFolder(
        root=f"{CONST_OPENSPEC_CHANGES_DIR}/{case.change}",
        files=files,
        checkout=source,
        tree=tree,
        known=known,
        requirements=requirements,
        base_scenarios={name: spec.scenarios for name, spec in specs.items()},
        item_title=case.title,
        item_body=case.issue_body,
        budget=budget,
        registry=registry,
    )
    _, problems = folder_problems(folder)
    return gates, [problem.line for problem in problems]


def _planned_as(planned: StagedChange | OverBudget) -> tuple[Outcome, str]:
    """How a case ended when the planner gave an outcome and raised no error."""
    if isinstance(planned, OverBudget):
        return Outcome.OVER_BUDGET, MESSAGES.roadmap.stage_eval_over_budget
    return Outcome.STAGED, ""


_TIMEOUT_STATUSES = frozenset({HTTPStatus.REQUEST_TIMEOUT, HTTPStatus.GATEWAY_TIMEOUT})


def _failed_reason(exc: Exception) -> str:
    """Classify a failed case exception while keeping its masked message (#6324)."""
    masked = mask_secrets(str(exc))
    if isinstance(exc, StructuredOutputValidationError):
        return f"schema_refusal: {masked}" if masked else "schema_refusal"
    if isinstance(exc, AIClientError):
        if exc.status == HTTPStatus.TOO_MANY_REQUESTS:
            kind = "gateway_429"
        elif exc.timed_out or exc.status in _TIMEOUT_STATUSES:
            kind = "timeout"
        else:
            kind = "provider"
        return f"{kind}: {masked}" if masked else kind
    name = type(exc).__name__
    return f"{name}: {masked}" if masked else name


def _ended(exc: Exception) -> tuple[Outcome, str]:
    """How a case that raised ended, and the reason, never the model's text."""
    if isinstance(exc, RoadmapStageDegenerateError):
        return Outcome.DEGENERATE, mask_secrets(str(exc))
    if isinstance(exc, RoadmapStageError):
        return Outcome.REFUSED, mask_secrets(str(exc))
    return Outcome.FAILED, _failed_reason(exc)


def run_case(
    case: StageCase,
    client: StageClient,
    repository: Path,
    *,
    step_tokens: int | None = None,
    toolbox: Any | None = None,
    openspec: OpenSpecTool | None = None,
    toolset: StageToolset | None = None,
    traces: list[RunTrace] | None = None,
    registry: Sequence[RegistryCount] = (),
    arm: StageArm = "A",
    guide: str = "",
) -> CaseRun:
    """Plan one case in a checkout of its staging commit. Rejected credentials stop the run; any
    other error of the planner ends the case as a `refused` or `failed` case.

    With a `toolbox` model, a plan run reads the checkout with the read-only tools, as the job
    does (#3037), and `client` answers the call that splits the groups. The recorder wraps the
    toolbox client, so it keeps the first plan the model gave. `openspec` reads the specs for the
    tool `read_spec` and for the gates of the first reply. `toolset` is the tools of the plan run;
    without it, the configured toolset of the stage job. `traces` keeps one `RunTrace` for each
    plan run of the toolbox. Without a toolbox, a plan is one call. Arm B adds the `guide` text to
    the instructions of each plan call (#5501); arm A passes the call on as it is."""
    with checkout_at(repository, case.base_commit, operation=_OPERATION) as source:
        planner: StageClient = (
            client
            if toolbox is None
            else ToolboxClient(
                toolbox,
                client,
                source,
                case.base_commit,
                window=task_window("stage"),
                openspec=openspec,
                toolset=toolset,
                traces=traces,
            )
        )
        recorder = RecordingClient(GuideClient(planner, guide) if arm == "B" else planner)
        budget = step_tokens or load_settings().roadmap.stage.step_tokens
        try:
            planned = plan_item(
                item_of(case),
                client=recorder,
                checkout=source,
                sha=case.base_commit,
                step_tokens=step_tokens,
                facts_source=repository,
            )
            outcome, reason = _planned_as(planned)
        except AICredentialsError:
            raise
        except (AIClientError, RoadmapStageError, ToolExecutionError) as exc:
            outcome, reason = _ended(exc)
        first, plan_check = (
            _first_reply_problems(
                case, recorder.replies[0], source, openspec, registry=registry, budget=budget
            )
            if recorder.replies
            else (None, None)
        )
    return CaseRun(
        case.name,
        outcome,
        reason,
        recorder.calls,
        first,
        recorder.replies[0] if recorder.replies else None,
        arm,
        plan_check,
    )


def run_cases(
    cases: Sequence[StageCase],
    client: StageClient,
    repository: Path,
    *,
    step_tokens: int | None = None,
    toolbox: Any | None = None,
    toolset: StageToolset | None = None,
    arm: StageArm = "A",
    guide: str = "",
) -> list[CaseRun]:
    """Plan each case, one at a time, with the `toolbox` model when one is given, and the tools of
    `toolset`, in the `arm` (arm B reads the `guide` text, #5501). A commit that git cannot check out ends its case as `failed`, so the finished cases
    keep their runs and the cases after it run (#3688)."""
    runs: list[CaseRun] = []
    registry = registry_table(repository)
    with openspec_tool() as tool:
        for case in cases:
            try:
                runs.append(
                    run_case(
                        case,
                        client,
                        repository,
                        step_tokens=step_tokens,
                        toolbox=toolbox,
                        openspec=tool,
                        toolset=toolset,
                        registry=registry,
                        arm=arm,
                        guide=guide,
                    )
                )
            except GitOperationError as exc:
                runs.append(
                    CaseRun(case.name, Outcome.FAILED, mask_secrets(str(exc)), 0, None, arm=arm)
                )
    return runs
