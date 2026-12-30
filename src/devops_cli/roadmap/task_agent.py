"""The agent of the task job: step 2 of 3 (#10746).

The agent has read tools only: the repository tools, the web search and the checked page fetch of
`InvestigationTools`. It has no write tool and no shell, so it cannot change anything. It returns
one `TaskReply`, a finding with its sources and the writes that it proposes. The publish step makes
each write from a reply that passed this check, and no model holds a credential.

Near the token budget or the time limit the run loses its tools and answers from what it read. A stop
by either limit ends the run with the result `stopped` and no reply, so no action stands.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Final, Self

from pydantic import model_validator
from pydantic_ai.capabilities import Hooks, PrepareTools
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.tools import RunContext, Tool, ToolDefinition
from pydantic_ai.usage import RunUsage, UsageLimits

from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_GITHUB_TITLE_MAX_CHARS,
    CONST_ROADMAP_TASK_MAX_REQUESTS,
    CONST_ROADMAP_TASK_MAX_TOOL_CALLS,
    CONST_ROADMAP_TASK_SCOPES,
    CONST_ROADMAP_TASK_TYPE,
)
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES,
    DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX,
)
from devops_cli.roadmap.agent_run import RunTrace
from devops_cli.roadmap.commit_title import commit_scope, commit_summary, commit_type
from devops_cli.roadmap.page_fetch import TOOLSET_REFINE, PageFetch, named_urls
from devops_cli.roadmap.pull_form import SUMMARY_MAX_CHARS, summary_length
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
# The share of the time or of the token budget after which the run must answer.
_ANSWER_SHARE: Final[float] = 0.8
# The shortest finding that a reply may hold, in characters: longer than one or two words.
_FINDING_MIN_CHARS: Final[int] = 30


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


def _title_fault(title: str) -> str | None:
    """Why the jobs that take an issue later leave out one with `title`, or None. Stage takes no
    title without a type, and intake refuses a long summary and an unknown task scope."""
    kind, scope = commit_type(title), commit_scope(title)
    if kind is None or not commit_summary(title):
        return "The title needs the form `<type>(<scope>): <summary>`, such as `fix(cli): ...`."
    if summary_length(commit_summary(title)) > SUMMARY_MAX_CHARS:
        return f"The summary of the title holds at most {SUMMARY_MAX_CHARS} characters."
    if len(title) > CONST_GITHUB_TITLE_MAX_CHARS:
        return f"The title holds at most {CONST_GITHUB_TITLE_MAX_CHARS} characters."
    if kind == CONST_ROADMAP_TASK_TYPE and scope not in (None, *CONST_ROADMAP_TASK_SCOPES):
        return f"The scope of a `task` title is one of: {', '.join(CONST_ROADMAP_TASK_SCOPES)}."
    return None


class TaskAction(StructuredReply):
    """One proposed write. `comment` needs `body`; `file_issue` needs `title`, a title that the jobs
    take (`_title_fault`), and `body`; `update_issue` needs `number` and `body`."""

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
        if self.kind is ActionKind.FILE_ISSUE and (fault := _title_fault(self.title)):
            raise ValueError(fault)
        return self


class TaskReply(StructuredReply):
    """The result of one task run: the finding, how far it answers, the sources it rests on and
    the writes that it proposes. A finding with no substance, or an answer with no source, is
    refused, so the model answers again (#11368)."""

    finding: str
    verdict: TaskVerdict
    sources: list[str]
    actions: list[TaskAction]

    @model_validator(mode="after")
    def _substance(self) -> Self:
        if len(self.finding.strip()) < _FINDING_MIN_CHARS:
            raise ValueError(
                "The finding is too short. State what you read in this run, what it shows and "
                "what you did not check."
            )
        if self.verdict is not TaskVerdict.CANNOT_ANSWER and not self.sources:
            raise ValueError(
                f"The verdict `{self.verdict.value}` needs at least one source that you read."
            )
        return self


@dataclass(frozen=True)
class TaskRun:
    """The outcome of the run: the verdict value or `stopped`, the reply (none when stopped) and the
    reason of a stop."""

    result: str
    reply: TaskReply | None = None
    reason: str = ""


def task_request(
    number: int,
    title: str,
    body: str,
    *,
    max_actions: int,
    follow_ups: Iterable[tuple[int, str]] = (),
) -> str:
    """The user message as JSON data: the item, the cap of actions, and the number and title of each
    open issue that an earlier run of the item filed. The texts are masked, so no secret reaches the
    model."""
    return json.dumps(
        {
            "number": number,
            "title": redact_text(title),
            "body": redact_text(body),
            "max_actions": max_actions,
            "follow_ups": [
                {"number": filed, "title": redact_text(named)} for filed, named in follow_ups
            ],
        },
        indent=1,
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
    max_search_queries: int = DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES,
) -> TaskTools:
    """The read tools of the run on commit `sha` of the checkout at `source`: the existing tools of
    the investigation, with the web search and the checked fetch when `pages` is set, and the
    GitHub read tools when `github` is set. No tool writes. The web search runs at most
    `max_search_queries` searches (#12081)."""
    return TaskTools(
        source=source,
        sha=sha,
        web=pages is not None,
        pages=pages,
        github=github,
        max_searches=max_search_queries,
    )


def new_tokens(usage: RunUsage) -> int:
    """The new tokens of `usage`: the input that no cache of the provider served, and the output.
    Each request sends the whole history again, so the total counts the same text many times."""
    return usage.input_tokens - usage.cache_read_tokens + usage.output_tokens


def run_budget(
    limit_seconds: float, token_budget: int, clock: Callable[[], float]
) -> list[PrepareTools[Any] | Hooks[Any]]:
    """The two limits of the run. After `_ANSWER_SHARE` of the time or of the new tokens, a request
    offers no tool, so the model answers from what it read (#11368). At the limit, the run stops
    before the request."""
    started = clock()

    def _tools(ctx: RunContext[Any], tool_defs: list[ToolDefinition]) -> list[ToolDefinition]:
        spent = max((clock() - started) / limit_seconds, new_tokens(ctx.usage) / token_budget)
        return [] if spent >= _ANSWER_SHARE else tool_defs

    async def _before(ctx: Any, request_context: Any) -> Any:
        if clock() - started >= limit_seconds:
            raise UsageLimitExceeded(f"The run passed its time limit of {limit_seconds:.0f} s.")
        if new_tokens(ctx.usage) >= token_budget:
            raise UsageLimitExceeded(f"The run used its token budget of {token_budget} new tokens.")
        return request_context

    return [PrepareTools(_tools), Hooks(before_model_request=_before)]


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
    max_actions: int,
    follow_ups: Iterable[tuple[int, str]] = (),
    fetch: bool = False,
    github: TaskGitHubTools | None = None,
    page_fetch_max: int = DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX,
    max_search_queries: int = DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES,
    clock: Callable[[], float] = time.monotonic,
) -> TaskRun:
    """Run the agent once and return its reply, or `stopped` with no reply when the token budget,
    the time limit or the retries of the reply end the run. The web tools take the limits
    `page_fetch_max` and `max_search_queries` of the run (#12081)."""
    pages = (
        PageFetch(TOOLSET_REFINE, named=named_urls(title, body), max_fetches=page_fetch_max)
        if fetch
        else None
    )
    outcome = investigate(
        model,
        load_task_prompt(_PROMPT),
        task_request(number, title, body, max_actions=max_actions, follow_ups=follow_ups),
        task_tools(source, sha, pages, github, max_search_queries=max_search_queries),
        TaskReply,
        limits=UsageLimits(
            request_limit=CONST_ROADMAP_TASK_MAX_REQUESTS,
            tool_calls_limit=CONST_ROADMAP_TASK_MAX_TOOL_CALLS,
        ),
        trace=RunTrace(row=_TASK),
        window=task_window(_TASK),
        row=_TASK,
        toolset=_TASK,
        record_metrics=True,
        capabilities=run_budget(time_limit_minutes * 60, token_budget, clock),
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
    "new_tokens",
    "run_budget",
    "run_task_agent",
    "task_request",
    "task_tools",
]
