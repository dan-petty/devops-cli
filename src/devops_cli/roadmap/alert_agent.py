"""The agent of an alert investigation: one read-only run on one alert issue (#12183).

The run has the repository tools and the GitHub read tools of the task job, and the live reads of
`AlertReads`. It has no web search and no page fetch: a log line can hold the text of an outside
account, and a run that reads live data must have no way to send it out. It has no shell and no
write tool. It returns one `AlertReply`, and `alert_publish` makes each write.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Final, Self
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.tools import Tool
from pydantic_ai.usage import UsageLimits

from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.spend.pricing import get_pricing_registry
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_AI_GATEWAY_PROVIDER,
    CONST_PRICING_SOURCE_UNKNOWN,
    CONST_ROADMAP_ALERT_MAX_EVIDENCE,
    CONST_ROADMAP_TASK_MAX_REQUESTS,
    CONST_ROADMAP_TASK_MAX_TOOL_CALLS,
)
from devops_cli.roadmap.agent_run import RunTrace
from devops_cli.roadmap.alert_tools import AlertEvidence, AlertReads
from devops_cli.roadmap.refine.refine_investigation import (
    InvestigationStopped,
    investigate,
    task_window,
)
from devops_cli.roadmap.task_agent import RESULT_STOPPED, TaskTools, run_budget
from devops_cli.roadmap.task_github import TaskGitHubTools
from devops_cli.security.sanitizer import redact_text

_PROMPT: Final[str] = "roadmap_alert.md"
_TASK: Final[str] = "task"
_TOOLSET: Final[str] = "alert"
# The shortest cause that a reply may hold, in characters: longer than one or two words.
_CAUSE_MIN_CHARS: Final[int] = 30


class AlertStep(StrEnum):
    """The one next step of an alert issue."""

    NO_CHANGE = "no_change"
    FIX = "fix"
    PERSON = "person"
    UNKNOWN = "unknown"


class AlertReply(StructuredReply):
    """The result of one investigation. A cause with no substance, a step with no evidence and a
    step that does not say what to do are refused, so the model answers again."""

    cause: str
    evidence: list[AlertEvidence] = Field(max_length=CONST_ROADMAP_ALERT_MAX_EVIDENCE)
    sources: list[str]
    not_checked: str
    next_step: AlertStep
    place: str = ""
    action: str = ""

    @model_validator(mode="after")
    def _complete(self) -> Self:
        if len(self.cause.strip()) < _CAUSE_MIN_CHARS:
            raise ValueError("The cause is too short. State what you read and what it shows.")
        if self.next_step in (AlertStep.NO_CHANGE, AlertStep.FIX) and not self.evidence:
            raise ValueError(f"The step `{self.next_step.value}` needs at least one query.")
        if self.next_step is AlertStep.FIX and not self.place.strip():
            raise ValueError("The step `fix` needs `place`: the repository and the path to change.")
        if self.next_step in (AlertStep.FIX, AlertStep.PERSON) and not self.action.strip():
            raise ValueError(f"The step `{self.next_step.value}` needs `action`: what to do.")
        return self


@dataclass(frozen=True)
class ModelUse:
    """The tokens of one run and their cost. `cached` is the part of `input` that a cache of the
    provider served. `cost_usd` is None when no price of the model is known."""

    input: int = 0
    cached: int = 0
    output: int = 0
    cost_usd: float | None = None

    @property
    def new(self) -> int:
        """The new tokens, as the budget of the run counts them."""
        return self.input - self.cached + self.output

    @classmethod
    def of(cls, model: Any, messages: Sequence[ModelMessage]) -> ModelUse:
        """The sum over the replies of `model` among `messages`, at the price that the spend record
        of the run uses (`record_run_spend`)."""
        replies = [message for message in messages if isinstance(message, ModelResponse)]
        used = cls(
            input=sum(reply.usage.input_tokens for reply in replies),
            cached=sum(reply.usage.cache_read_tokens for reply in replies),
            output=sum(reply.usage.output_tokens for reply in replies),
        )
        gateway = getattr(model, "served_by", None)
        named = next((reply.model_name for reply in reversed(replies) if reply.model_name), None)
        cost = get_pricing_registry().calculate_request_cost(
            model=str(getattr(model, "model_name", "unknown")),
            prompt_tokens=used.input,
            completion_tokens=used.output,
            cache_read_tokens=used.cached,
            provider=CONST_AI_GATEWAY_PROVIDER if gateway else str(getattr(model, "system", "")),
            server=urlsplit(gateway).netloc if gateway else "unknown",
            served_by=getattr(model, "served_backend", None),
            served_model=getattr(model, "served_model", None) or named,
        )
        known = cost.pricing_source != CONST_PRICING_SOURCE_UNKNOWN
        return replace(used, cost_usd=cost.cost_usd if known else None)


@dataclass(frozen=True)
class AlertRun:
    """The outcome of one run: the next step or `stopped`, the reply (none when stopped), the reason
    of a stop, and what the run used."""

    result: str
    reply: AlertReply | None = None
    reason: str = ""
    use: ModelUse = field(default_factory=ModelUse)


@dataclass
class AlertTools(TaskTools):
    """The repository tools, the GitHub read tools and the live reads. The web tools stay off."""

    live: AlertReads | None = None

    def tools(self) -> list[Tool[None]]:
        """The tools of the task run, then the live reads."""
        listed = super().tools()
        if self.live is not None:
            listed += [Tool(method, takes_ctx=False) for method in self.live.tools()]
        return listed


def alert_tools(
    source: Path, sha: str, live: AlertReads, github: TaskGitHubTools | None = None
) -> AlertTools:
    """The tools of the run on commit `sha` of the checkout at `source`. There is no parameter for
    the web tools, so no caller can turn them on."""
    return AlertTools(source=source, sha=sha, web=False, pages=None, github=github, live=live)


def alert_request(number: int, title: str, body: str, *, episode: str, now: datetime) -> str:
    """The user message as JSON data, with secrets masked."""
    return json.dumps(
        {
            "number": number,
            "title": redact_text(title),
            "body": redact_text(body),
            "episode": redact_text(episode),
            "now": now.isoformat(timespec="seconds"),
        },
        indent=1,
    )


def run_alert_agent(
    *,
    model: Any,
    number: int,
    title: str,
    body: str,
    episode: str,
    source: Path,
    sha: str,
    live: AlertReads,
    token_budget: int,
    time_limit_minutes: int,
    github: TaskGitHubTools | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> AlertRun:
    """Run the agent once and return its reply, or `stopped` with no reply when the token budget,
    the time limit or the retries of the reply end the run."""
    trace = RunTrace(row=_TASK)
    outcome = investigate(
        model,
        load_task_prompt(_PROMPT),
        alert_request(number, title, body, episode=episode, now=live.started),
        alert_tools(source, sha, live, github),
        AlertReply,
        limits=UsageLimits(
            request_limit=CONST_ROADMAP_TASK_MAX_REQUESTS,
            tool_calls_limit=CONST_ROADMAP_TASK_MAX_TOOL_CALLS,
        ),
        trace=trace,
        window=task_window(_TASK),
        row=_TASK,
        toolset=_TOOLSET,
        record_metrics=True,
        capabilities=run_budget(time_limit_minutes * 60, token_budget, clock),
        name="alert_agent",
    )
    use = ModelUse.of(model, trace.messages)
    if isinstance(outcome, InvestigationStopped):
        return AlertRun(RESULT_STOPPED, reason=outcome.stop_reason or outcome.reason, use=use)
    return AlertRun(outcome.next_step.value, reply=outcome, use=use)


__all__ = [
    "AlertReply",
    "AlertRun",
    "AlertStep",
    "AlertTools",
    "ModelUse",
    "alert_request",
    "alert_tools",
    "run_alert_agent",
]
