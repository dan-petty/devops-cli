"""The planner client that calls the read-only tools (#3037).

`ToolboxClient` implements `StageClient`, so the planner, the gates and the golden-set run keep
their code. A call for a `StageProposal` is one agent run with the tools of `StageTools`: the nine of
the toolset `base`, and with `extended`, the setting `roadmap.stage.toolset`, three more (#3238). A
call for a `Verification`, or a `LaterVerification` of a later review (#5409), is one agent run of
the same tools, with the pass as its instructions and no text or message of the planner (#3039).
A call for another schema goes to the inner client, with
no tool. Each run has a new budget of tool calls and requests, ends its tools when the messages
fill the context window (#3037), and keeps a `RunTrace` of what it did. It sends the counts of the
run as metrics (`tool_metrics`, #3240). The output tokens have no count of their own (#3206). A run
that ends with no reply raises `RoadmapStageError` and names the limit it hit, or
`StructuredOutputValidationError` when the model broke the schema of its reply past its retries.
A review run that stops names its typed cause, such as the tool of a refused call or the retry
limit that the run used (#3717).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic import BaseModel
from pydantic_ai.usage import UsageLimits

from devops_cli.ai.client.models import AIClientError, StructuredOutputValidationError
from devops_cli.ai.models.claude_group import takes_cache_breaks
from devops_cli.ai.pydantic_ai_bridge import request_output_limit, served_by_claude_group
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_ROADMAP_STAGE_MIN_TOOL_CALLS,
    CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN,
)
from devops_cli.config.defaults import StageToolset
from devops_cli.config.settings import load_settings
from devops_cli.exceptions.roadmap import RoadmapStageError
from devops_cli.lang import MESSAGES
from devops_cli.openspec.tool import OpenSpecTool
from devops_cli.roadmap.agent_run import RunLimit, RunTrace, StopCause, StopReason
from devops_cli.roadmap.ask_tools import research_ask
from devops_cli.roadmap.mcp import ROLE_PLANNING, RoadmapMcpToolset, build_roadmap_mcp_toolset
from devops_cli.roadmap.page_fetch import TOOLSET_STAGE, PageFetch
from devops_cli.roadmap.refine.refine_investigation import InvestigationStopped, investigate
from devops_cli.roadmap.stage.stage_change import StageProposal
from devops_cli.roadmap.stage.stage_github import StageGitHub
from devops_cli.roadmap.stage.stage_return import cache_parts
from devops_cli.roadmap.stage.stage_tools import StageTools, with_call_budget
from devops_cli.roadmap.stage.stage_verify import (
    Finding,
    LaterVerification,
    Verification,
    VerificationInput,
    agent_instructions,
    verify,
    verify_later,
)
from devops_cli.roadmap.tool_metrics import end_run, start_run

if TYPE_CHECKING:
    from pydantic_ai.messages import CachePoint, ModelMessage

    from devops_cli.roadmap.item_comments import HeldComment
    from devops_cli.roadmap.stage.stage import StageClient

TOOLS_TASK = "roadmap_stage_tools.md"
EXTENDED_TOOLS_TASK = "roadmap_stage_tools_extended.md"
RESEARCH_TOOLS_TASK = "roadmap_stage_tools_research.md"
# The schemas that one agent run with the tools answers, a plan (#3037) and a verification (#3039)
# of a first review or of a later review (#5409), with the job row of each in the metrics of the
# tool calls (`row` label, #3240). The rows differ, so the reads of the verifier do not hide a tool
# that the planner does not use.
PLAN_ROW: Final = "stage"
REVIEW_ROW: Final = "stage_verify"
FIX_PLAN_ROW: Final = "fix_plan"
_FIX_PLAN_TASKS: Final = frozenset({"fix_plan", "fix_plan_review"})
_AGENT_ROWS: Final[Mapping[type[BaseModel], str]] = {
    StageProposal: PLAN_ROW,
    Verification: REVIEW_ROW,
    LaterVerification: REVIEW_ROW,
}
# The tasks of `ai.tasks` whose model and window the stage job plans and reviews with (#5903).
# Another job that plans with the stage planner, such as `fix-plan`, passes tasks of its own.
STAGE_TASK: Final = "stage"
STAGE_REVIEW_TASK: Final = "stage_review"
_DEFAULT_TASKS: Final[Mapping[type[BaseModel], str]] = {
    StageProposal: STAGE_TASK,
    Verification: STAGE_REVIEW_TASK,
    LaterVerification: STAGE_REVIEW_TASK,
}


def run_limits() -> UsageLimits:
    """The limits of each plan run and review run when the caller gives none: the loop guard of
    the stage job (#3206), `roadmap.stage.max_requests` and `max_tool_calls` as the settings hold
    them now (#5440)."""
    stage = load_settings().roadmap.stage
    return UsageLimits(request_limit=stage.max_requests, tool_calls_limit=stage.max_tool_calls)


@dataclass(frozen=True)
class ToolboxModel:
    """The pydantic-ai model of an agent run that has the tools. Give it where the job takes a
    model to ask for a plan or a review with the toolbox; a client instead plans with the one call
    and no tool."""

    model: Any


class ToolboxClient:
    """A stage client whose plan runs and review runs read the repository at `sha` with read-only
    tools.

    `model` is the pydantic-ai model of the run, and `inner` answers every call that is not for a
    plan or a review. `traces` holds one `RunTrace` for each of these runs, in order; the caller
    clears it. With a `window`, the context window of the model in tokens, a request that would
    leave too little of it for the reply offers no tool. `openspec` reads the specs for `read_spec`. `toolset` is
    `base`, `extended` or `research`; without it the setting `roadmap.stage.toolset` decides. `github` serves
    `read_issue` and `find_issues` of `extended` and `research`; the Service passes it, and a run without it
    answers that GitHub is not available. `usage_limits` holds the requests and the tool calls of
    each run: `run_limits` when the caller gives none (#4688, #5440). The client reads the call
    budget of each run from `roadmap.stage` when it is made, so each round reads the settings.
    `task` is the task of `ai.tasks` whose window the client has, which the error of a run that the
    window starves names; without it, the task of the stage job for the schema of the run (#5903).

    Raises `RoadmapStageError` when the checkout is not the commit `sha` with no change, because
    three tools read its files and the others read the commit.
    """

    def __init__(
        self,
        model: Any,
        inner: StageClient,
        source: Path,
        sha: str,
        *,
        window: int | None = None,
        openspec: OpenSpecTool | None = None,
        toolset: StageToolset | None = None,
        github: StageGitHub | None = None,
        traces: list[RunTrace] | None = None,
        mcp_toolset: RoadmapMcpToolset | None = None,
        usage_limits: UsageLimits | None = None,
        task: str | None = None,
        history: Sequence[ModelMessage] = (),
    ) -> None:
        self._model = model
        self._task = task
        self._history: tuple[ModelMessage, ...] = tuple(history)
        self._usage_limits = usage_limits or run_limits()
        self._inner = inner
        settings = load_settings()
        self._notices: dict[type[BaseModel], int] = {
            StageProposal: settings.roadmap.stage.plan_calls_notice,
            Verification: settings.roadmap.stage.review_calls_notice,
            LaterVerification: settings.roadmap.stage.review_calls_notice,
        }
        chosen = toolset or settings.roadmap.stage.toolset
        pages = PageFetch(TOOLSET_STAGE) if settings.browser.url else None
        research = research_ask(pages, TOOLSET_STAGE) if pages is not None else None
        self._tools = StageTools(
            source=source,
            sha=sha,
            openspec=openspec,
            toolset=chosen,
            github=github,
            pages=pages,
            research=research,
        )
        self._instructions = with_call_budget(load_task_prompt(TOOLS_TASK), settings.roadmap.stage)
        if chosen in ("extended", "research"):
            self._instructions += f"\n\n{load_task_prompt(EXTENDED_TOOLS_TASK)}"
        if chosen == "research":
            self._instructions += f"\n\n{load_task_prompt(RESEARCH_TOOLS_TASK)}"
        self._window = window
        self._toolset = chosen
        self._tool_names = tuple(tool.name for tool in self._tools.tools())
        self._mcp_toolset: RoadmapMcpToolset | None = mcp_toolset
        if self._mcp_toolset is None and settings.roadmap.stage.mcp:
            self._mcp_toolset = build_roadmap_mcp_toolset(
                ROLE_PLANNING, local_tool_names=self._tool_names, settings=settings
            )
        # A caller that wants the runs of two clients in one order passes one list to both (#3039).
        self.traces: list[RunTrace] = [] if traces is None else traces
        problem = self._tools.checkout_problem()
        if problem is not None:
            raise RoadmapStageError(problem)

    @property
    def reads_specs(self) -> bool:
        """Whether `read_spec` can read the specs: the run has OpenSpec."""
        return self._tools.openspec is not None

    def hold_comments(self, comments: Sequence[HeldComment]) -> None:
        """Give `read_comment` the comments of the item that the next runs plan or review
        (#6167)."""
        self._tools.comments.hold(comments)

    def _user_prompt(self, schema: type[BaseModel], prompt: str) -> str | list[str | CachePoint]:
        """The user prompt of a run for `schema`. A plan run of a model that takes cache breaks
        gets one after the part that every return of the item repeats (#7922)."""
        if schema is StageProposal and takes_cache_breaks(self._model):
            return cache_parts(prompt)
        return prompt

    def chat_structured[M: BaseModel](
        self, system: str, prompt: str, schema: type[M], *, max_retries: int
    ) -> M:
        """The reply of one agent run for `StageProposal`, `Verification` or `LaterVerification`,
        or the inner client's reply for any other schema."""
        if schema not in _AGENT_ROWS:
            return self._inner.chat_structured(system, prompt, schema, max_retries=max_retries)
        # The planner reads the rules of its tools with its plan. A review gets only its own pass
        # as its instructions, with no text of the planner (#3039).
        instructions = (
            f"{system}\n\n{self._instructions}"
            if schema is StageProposal
            else agent_instructions(system)
        )
        row = _AGENT_ROWS[schema]
        metric_row = FIX_PLAN_ROW if self._task in _FIX_PLAN_TASKS else row
        # A plan run and a review run have their own call budgets (#4346).
        self._tools.begin_run(self._notices[schema])
        trace = RunTrace(row=row, run_index=len(self.traces) + 1)
        self.traces.append(trace)
        start_run(self._tool_names, row=metric_row, toolset=self._toolset)
        finished = False
        history = self._history
        self._history = ()
        try:
            toolsets = [self._mcp_toolset] if self._mcp_toolset is not None else None
            result = investigate(
                self._model,
                instructions,
                self._user_prompt(schema, prompt),
                self._tools,
                schema,
                toolsets=toolsets,
                limits=self._usage_limits,
                output_retries=max_retries,
                trace=trace,
                window=self._window,
                message_history=history or None,
                include_call_index=True,
            )
            finished = True
        except AIClientError as failed:
            # The model call of the run failed, and the case of the eval report names that phase
            # and not a cause of a reply (#3717).
            trace.stop_reason = StopReason.MODEL_ERROR
            trace.stop_detail = type(failed).__name__
            raise
        finally:
            end_run(trace, row=metric_row, toolset=self._toolset, finished=finished)
        task = self._task or _DEFAULT_TASKS[schema]
        if self._window_starved(trace):
            trace.stop_reason = StopReason.WINDOW_STARVED
            trace.stop_detail = str(self._window)
            template = (
                MESSAGES.roadmap.stage_window_starved
                if schema is StageProposal
                else MESSAGES.roadmap.stage_verify_window_starved
            )
            raise RoadmapStageError(
                template.format(
                    window=self._window,
                    calls=len(trace.tool_calls),
                    minimum=CONST_ROADMAP_STAGE_MIN_TOOL_CALLS,
                    task=task,
                )
            )
        if isinstance(result, InvestigationStopped):
            raise _stopped(result, trace, schema, task)
        return result

    @staticmethod
    def _window_starved(trace: RunTrace) -> bool:
        """Whether the window ended the tools of the run before the least number of tool calls
        (#3880). The model then writes its plan about code that it did not read, and the
        placeholders in the plan hide the cause. A review run that the window starves has read
        almost none of the code too, so it fails too (#3911)."""
        return (
            trace.limit is RunLimit.WINDOW
            and len(trace.tool_calls) < CONST_ROADMAP_STAGE_MIN_TOOL_CALLS
        )


def output_limit_text(task: str, trace: RunTrace, reason: str = "") -> str:
    """The error message for a reply cut by the output token limit (#8057): names the answered
    model, the limit sent (or provider default), `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` for a
    Claude group or `ai.tasks.<task>.max_tokens`, and the finish reason and output token count."""
    ai_cfg = load_settings().ai.for_task(task)
    model = trace.answered or ai_cfg.model or "unknown"
    limit = request_output_limit(model, ai_cfg)
    if served_by_claude_group(model):
        applied = f"max_tokens={limit}"
        setting = "CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS"
    elif limit is not None:
        applied = str(limit)
        setting = f"ai.tasks.{task}.max_tokens"
    else:
        applied = "provider default (no output limit on request)"
        setting = f"ai.tasks.{task}.max_tokens"
    return MESSAGES.roadmap.stage_output_limit.format(
        limit=applied,
        model=model,
        finish_reason=trace.finish_reason or "length",
        output_tokens=trace.last_output_tokens,
        reason=reason,
        setting=setting,
    )


def _stopped(
    result: InvestigationStopped, trace: RunTrace, schema: type[BaseModel], task: str
) -> Exception:
    """The error for a run that ended with no reply: a plan run, or a review run of a plan that
    already passed the gates. It reads the typed field of the stop and not the text of its
    message. A review stop names its typed cause, so a person can act on it (#3717)."""
    if result.output_limit:
        return RoadmapStageError(output_limit_text(task, trace, result.message))
    if result.invalid_arguments:
        return RoadmapStageError(
            MESSAGES.roadmap.stage_invalid_arguments.format(reason=result.message)
        )
    message = (
        MESSAGES.roadmap.stage_verify_stopped.format(reason=_stop_detail(result.cause))
        if _AGENT_ROWS[schema] is REVIEW_ROW
        else MESSAGES.roadmap.stage_run_stopped.format(reason=result.message)
    )
    if result.schema_broken:
        # A reply with errors in the retry prompt broke the schema. A reply with none held no call
        # to a tool at all (#4269).
        return StructuredOutputValidationError(
            message,
            violations=trace.violations,
            violation_texts=trace.violation_texts,
            stop_reason=(
                MESSAGES.roadmap.stage_stop_validation
                if trace.violations
                else MESSAGES.roadmap.stage_stop_no_tool_call
            ),
        )
    return RoadmapStageError(message)


def _stop_detail(cause: StopCause) -> str:
    """The text of the cause of a review stop (#3717), which `stage_verify_stopped` names: the text
    reply that pydantic-ai refused, the tool of a call that the run does not offer, the tool of an
    offered call whose arguments break its schema, the output retry limit that the run used, or
    the limit that ended its tools. `_stopped` names a cut reply and arguments that are no JSON
    text with texts of their own, and `stop_cause` gives no other reason."""
    texts = MESSAGES.roadmap
    templates: Mapping[StopReason, str] = {
        StopReason.TEXT_REPLY: texts.stage_verify_stop_text_reply,
        StopReason.REFUSED_TOOL_CALL: texts.stage_verify_stop_refused_tool,
        StopReason.TOOL_RETRIES_EXHAUSTED: texts.stage_verify_stop_tool_retries,
        StopReason.OUTPUT_RETRIES_EXHAUSTED: texts.stage_verify_stop_output_retries,
        StopReason.BUDGET_EXHAUSTED: texts.stage_verify_stop_budget,
    }
    return templates[cause.reason].format(
        text=" ".join(cause.texts),
        tool=cause.detail,
        limit="" if cause.limit is None else cause.limit,
        limit_name=cause.detail,
    )


def violation_summary(exc: StructuredOutputValidationError) -> str:
    """The text of a schema failure for a failure line or a log: the count of violations, the stop
    reason and at most `CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN` violations (#4269). Their texts are
    masked and cut when `ViolationText` makes them, and the text holds no value of the reply."""
    text = MESSAGES.roadmap.stage_violations.format(count=exc.violations)
    if exc.stop_reason:
        text += MESSAGES.roadmap.stage_violations_stop.format(reason=exc.stop_reason)
    lines = [
        MESSAGES.roadmap.stage_violation_line.format(
            loc=detail.loc, type=detail.type, message=detail.message
        )
        for detail in exc.violation_texts[:CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN]
    ]
    if lines:
        text += MESSAGES.roadmap.stage_violations_first.format(
            lines=MESSAGES.roadmap.stage_violation_separator.join(lines)
        )
    return text


def review(
    client: ToolboxClient, given: VerificationInput
) -> tuple[list[Finding], VerificationInput]:
    """The findings of one agent run on `given`, and `given` with the tool answers of that run, so
    a quote of what the run read counts as evidence (#3039)."""
    findings = verify(client, given)
    return findings, given.with_reads(client.traces[-1].tool_answers)


def review_later(
    client: ToolboxClient, given: VerificationInput
) -> tuple[LaterVerification, VerificationInput]:
    """The reply of one agent run on the later review `given`, and `given` with the tool answers
    of that run, as `review` gives them (#5409)."""
    reply = verify_later(client, given)
    return reply, given.with_reads(client.traces[-1].tool_answers)


__all__ = ["ToolboxClient", "ToolboxModel", "review", "review_later", "violation_summary"]
