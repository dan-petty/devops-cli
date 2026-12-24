"""A command that the workspace does not start in time is a failed tool call (#11240).

The file and shell tools of `Coder` start their commands with `Workspace.run` of pydantic-ai. The
tools give each `WorkspaceError` to the model as a failed call, except
`WorkspaceUnavailableError`, which ends the run. But pydantic-ai 2.83.0 raises a plain
`TimeoutError` when the host does not start a process in 5 s (`_SPAWN_GRACE`), and
pydantic-ai-harness 0.83.0 lets that error end the run. pydantic-ai 2.84.0 and pydantic-ai-harness
1.0.0 do the same. `fail_timed_out_calls` changes the error into a failed call. A failed call uses
the limits and the time of the run, so a workspace that never answers still ends the run. Each
other error keeps its behavior.
"""

from __future__ import annotations

from typing import Any, Final

from pydantic_ai import RunContext
from pydantic_ai.capabilities import Hooks, ValidatedToolArgs
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.coder import FILE_TOOL_NAMES
from pydantic_ai_harness.shell import SHELL_TOOL_NAMES

from devops_cli.lang import MESSAGES

# The tools of `Coder` that work on the files and the commands of the workspace.
WORKSPACE_TOOL_NAMES: Final[frozenset[str]] = frozenset({*FILE_TOOL_NAMES, *SHELL_TOOL_NAMES})


def fail_timed_out_calls(hooks: Hooks[None]) -> Hooks[None]:
    """Add to `hooks` the change of a `TimeoutError` of a file or shell tool into a failed call.
    Returns `hooks`."""

    @hooks.on.tool_execute_error(tools=sorted(WORKSPACE_TOOL_NAMES))
    async def fail_on_timeout(
        _ctx: RunContext[None],
        /,
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        error: Exception,
    ) -> Any:
        if isinstance(error, TimeoutError):
            raise ToolFailed(MESSAGES.roadmap.agent_tool_timeout) from error
        raise error

    return hooks


__all__ = ["WORKSPACE_TOOL_NAMES", "fail_timed_out_calls"]
