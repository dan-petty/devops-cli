"""The stage agent on stock `Coder` (#6705).

The agent is one pydantic-ai `Agent` on the model of the task `stage`:

- `LocalWorkspace` at the clone of `prepare`. Its commands get the environment that the install
  of the git hooks gets (`phases.agent.environment`): a scratch `HOME`, the cache of the hook
  environments, the tools of the checkout first on `PATH`, `GIT_CONFIG_NOSYSTEM=1` and
  `GIT_TERMINAL_PROMPT=0`. So a `git commit` of the agent runs the installed hook as the install
  made it.
- `Coder` with no repository context and no `delegate_task`, with its stock shell (a wait of
  `MAX_FOREGROUND_WAIT` for a command) and its context controls on the window of the task.
- `RequireVerification` with no exempt path, so an edit of a plan file counts, and the pattern of
  the one check: `openspec validate <change> --strict`. It sends a run back to its check;
  `publish` runs its own checks again as the gate.
- `Hooks` with a listener of `CompletionUnverifiedEvent`, the count of each tool call
  (`observe_tool_calls`) and a check of the time budget before each model request.

The agent has no tool of its own. The shell is no security boundary: the agent phase holds no
GitHub credential.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final, cast

from pydantic_ai import Agent, RunContext
from pydantic_ai.capabilities import AbstractCapability, Hooks, LocalWorkspace
from pydantic_ai.models import ModelRequestContext
from pydantic_ai_harness.coder import Coder
from pydantic_ai_harness.require_verification import (
    CompletionUnverifiedEvent,
    RequireVerification,
)

from devops_cli.ai.client.factory import spend_capability
from devops_cli.exceptions import RoadmapTimeBudgetError
from devops_cli.lang import MESSAGES
from devops_cli.output import print_muted
from devops_cli.roadmap.agent_run import ToolErrorClass, ToolOutcome
from devops_cli.roadmap.phases.agent import windowed
from devops_cli.roadmap.tool_metrics import observe_tool_calls
from devops_cli.security.sanitizer import mask_secrets

# The check of the stage agent, as `RequireVerification` matches it at the start of a step of a
# command.
STAGE_CHECKS: Final[tuple[str, ...]] = (r"(?:npx\s+)?openspec\s+validate\b(?=[^\n]*\s--strict\b)",)


@dataclass
class StageRunLog:
    """What the hooks of the stage agent saw: the event of a run that ended unverified."""

    unverified: CompletionUnverifiedEvent | None = None
    calls: int = 0

    def seen(self, tool: str, outcome: ToolOutcome, _error_class: ToolErrorClass) -> None:
        """Write one line for a tool call, as the implement agent does (#8205). A line holds no
        argument and no output: either can hold a secret."""
        self.calls += 1
        line = MESSAGES.roadmap.agent_tool_call.format(
            number=self.calls, tool=tool, outcome=outcome.value
        )
        print_muted(mask_secrets(line), safe=True)


def _hooks(log: StageRunLog, deadline: datetime) -> Hooks[None]:
    """The listener of the unverified end, tool error telemetry, and time budget check."""
    hooks = Hooks[None]()

    @hooks.on.event(CompletionUnverifiedEvent)
    async def unverified(_ctx: RunContext[None], event: CompletionUnverifiedEvent) -> None:
        log.unverified = event

    @hooks.on.before_model_request
    async def within_budget(
        _ctx: RunContext[None], request_context: ModelRequestContext
    ) -> ModelRequestContext:
        if datetime.now(UTC) >= deadline:
            raise RoadmapTimeBudgetError(
                MESSAGES.roadmap.stage_agent_budget_spent.format(deadline=deadline.isoformat())
            )
        return request_context

    return observe_tool_calls(hooks, row="stage", toolset="coder", seen=log.seen)


def build_stage_agent(
    model: Any,
    clone: Path,
    *,
    env: dict[str, str],
    instructions: str,
    window: int,
    deadline: datetime,
    log: StageRunLog,
) -> Agent[None, str]:
    """The stage agent, as the module says, in the clone `clone`. `env` is the environment of
    its commands, `instructions` the prompt of the task, `window` the context window of the task,
    `deadline` the end time of the time budget, and `log` what the hooks record."""
    coder = Coder[None](instructions=instructions, repo_context=False, sub_agents=False)
    tuned = cast("AbstractCapability[None]", coder.visit_and_replace(windowed(window)))
    return Agent(
        model,
        name="stage_plan",
        output_type=str,
        capabilities=[
            LocalWorkspace(clone, env=env),
            tuned,
            RequireVerification[None](
                instructions=MESSAGES.roadmap.stage_agent_verify,
                verification_commands=STAGE_CHECKS,
                exempt_paths=(),
            ),
            _hooks(log, deadline),
            spend_capability("agent_run", "stage"),
        ],
    )


__all__ = ["STAGE_CHECKS", "StageRunLog", "build_stage_agent"]
