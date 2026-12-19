"""The agent of the task job: step 2 of 3 (#10746).

The agent has read tools only: the repository tools, the web search and the checked page fetch of
`InvestigationTools`. It has no write tool and no shell, so it cannot change anything. It returns
one `TaskReply`, a finding with its sources and the writes that it proposes. The publish step makes
each write from a reply that passed this check, and no model holds a credential.

A stop by the token budget or the time limit ends the run with the result `stopped` and no reply, so
no action stands.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Final, Self

from pydantic import model_validator
from pydantic_ai.capabilities import Hooks
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.tools import Tool
from pydantic_ai.usage import UsageLimits

from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_ROADMAP_REFINE_INVESTIGATION_MAX_REQUESTS,
    CONST_ROADMAP_REFINE_INVESTIGATION_MAX_TOOL_CALLS,
)
from devops_cli.roadmap.agent_run import RunTrace
from devops_cli.roadmap.page_fetch import TOOLSET_REFINE, PageFetch, named_urls
from devops_cli.roadmap.refine.refine_investigation import (
    InvestigationStopped,
    InvestigationTools,
    investigate,
    task_window,
)
from devops_cli.roadmap.task_github import TaskGitHubTools
from devops_cli.security.sanitizer import redact_text

RESULT_STOPPED: Final[str] = "stopped"
_PROMPT: Final[str] = "roadmap_task.md"
_TASK: Final[str] = "task"


class TaskVerdict(StrEnum):
    """How far the finding answers the title of the item."""

    ANSWERED = "answered"
    PARTLY = "partly"
    CANNOT_ANSWER = "cannot_answer"


class ActionKind(StrEnum):
    """A write that the agent may propose. The publish step makes it."""

    COMMENT = "comment"
    FILE_ISSUE = "file_issue"
    UPDATE_ISSUE = "update_issue"


class TaskAction(StructuredReply):
    """One proposed write. `comment` needs `body`; `file_issue` needs `title` and `body`;
    `update_issue` needs `number` and `body`."""

    kind: ActionKind
    title: str = ""
    body: str = ""
    number: int = 0

    @model_validator(mode="after")
    def _complete(self) -> Self:
        missing = [
            field
            for field, needed in {
                "title": self.kind is ActionKind.FILE_ISSUE,
                "body": True,
                "number": self.kind is ActionKind.UPDATE_ISSUE,
            }.items()
            if needed and not getattr(self, field)
        ]
        if missing:
            raise ValueError(f"The action `{self.kind.value}` needs: {', '.join(missing)}.")
        return self


class TaskReply(StructuredReply):
    """The result of one task run: the finding, how far it answers, the sources it rests on and
    the writes that it proposes."""

    finding: str
    verdict: TaskVerdict
    sources: list[str]
    actions: list[TaskAction]


@dataclass(frozen=True)
class TaskRun:
    """The outcome of the run: the verdict value or `stopped`, the reply (none when stopped) and the
    reason of a stop."""

    result: str
    reply: TaskReply | None = None
    reason: str = ""


def task_request(number: int, title: str, body: str) -> str:
    """The user message: the item as JSON data. The body is masked, so no secret reaches the model."""
    return json.dumps(
        {"number": number, "title": redact_text(title), "body": redact_text(body)}, indent=1
    )


@dataclass
class TaskTools(InvestigationTools):
    """The tools of the investigation and, when `github` is set, the GitHub read tools (#10768)."""

    github: TaskGitHubTools | None = None

    def tools(self) -> list[Tool[None]]:
        """The tools of the investigation, then the GitHub read tools."""
        listed = super().tools()
        if self.github is not None:
            listed += [Tool(method, takes_ctx=False) for method in self.github.tools()]
        return listed


def task_tools(
    source: Path,
    sha: str,
    pages: PageFetch | None = None,
    github: TaskGitHubTools | None = None,
) -> TaskTools:
    """The read tools of the run on commit `sha` of the checkout at `source`: the existing tools of
    the investigation, with the web search and the checked fetch when `pages` is set, and the
    GitHub read tools when `github` is set. No tool writes."""
    return TaskTools(source=source, sha=sha, web=pages is not None, pages=pages, github=github)


def _deadline(limit_seconds: float, clock: Callable[[], float]) -> Hooks[Any]:
    """The hook that stops the run before a model request after `limit_seconds`."""
    started = clock()

    async def _before(ctx: Any, request_context: Any) -> Any:
        if clock() - started >= limit_seconds:
            raise UsageLimitExceeded(f"The run passed its time limit of {limit_seconds:.0f} s.")
        return request_context

    return Hooks(before_model_request=_before)


def run_task_agent(
    *,
    model: Any,
    number: int,
    title: str,
    body: str,
    source: Path,
    sha: str,
    token_budget: int,
    time_limit_minutes: int,
    fetch: bool = False,
    github: TaskGitHubTools | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> TaskRun:
    """Run the agent once and return its reply, or `stopped` with no reply when the token budget,
    the time limit or the retries of the reply end the run."""
    pages = PageFetch(TOOLSET_REFINE, named=named_urls(title, body)) if fetch else None
    outcome = investigate(
        model,
        load_task_prompt(_PROMPT),
        task_request(number, title, body),
        task_tools(source, sha, pages, github),
        TaskReply,
        limits=UsageLimits(
            request_limit=CONST_ROADMAP_REFINE_INVESTIGATION_MAX_REQUESTS,
            tool_calls_limit=CONST_ROADMAP_REFINE_INVESTIGATION_MAX_TOOL_CALLS,
            total_tokens_limit=token_budget,
        ),
        trace=RunTrace(row=_TASK),
        window=task_window(_TASK),
        row=_TASK,
        toolset=_TASK,
        record_metrics=True,
        capabilities=[_deadline(time_limit_minutes * 60, clock)],
        name="task_agent",
    )
    if isinstance(outcome, InvestigationStopped):
        return TaskRun(RESULT_STOPPED, reason=outcome.stop_reason or outcome.reason)
    return TaskRun(outcome.verdict.value, reply=outcome)


__all__ = [
    "RESULT_STOPPED",
    "ActionKind",
    "TaskAction",
    "TaskReply",
    "TaskRun",
    "TaskVerdict",
    "run_task_agent",
    "task_request",
    "task_tools",
]
