"""The MCP client toolset of the stage job (#3221).

`RoadmapMcpToolset` inherits `pydantic_ai.mcp.MCPToolset`. It connects a roadmap job to role-scoped
remote tools over streamable HTTP. It bounds each remote tool call with `roadmap.mcp.timeout_seconds`.
When a remote tool call fails or times out, it returns a tool error and records the outcome and timeout
in `RunTrace`. When a remote tool has the name of a local tool, the local tool wins and the remote
tool is omitted. When the MCP server is down at start, the job stops and raises
`RoadmapMcpUnavailableError`.

An optional toolset (`optional=True`, #4672) makes one connection attempt and raises the same
error at once when the server is down. Its caller, such as the reference step of the alternatives
check, then leaves the server out and continues.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Collection, Mapping
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    import mcp.types as mcp_types
from pydantic_ai import RunContext
from pydantic_ai.exceptions import AgentRunError, ModelRetry, ToolFailedError, UserError
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import ToolReturn
from pydantic_ai.toolsets import ToolsetTool
from tenacity import AsyncRetrying, retry_if_exception, wait_exponential
from typer._click.exceptions import UsageError

from devops_cli.config import constants
from devops_cli.config.settings import (
    setting_default,
)
from devops_cli.core import clock
from devops_cli.core.polling import StopAfterDelay
from devops_cli.exceptions.roadmap import RoadmapMcpUnavailableError
from devops_cli.roadmap.agent_run import ToolErrorClass, ToolOutcome
from devops_cli.telemetry.usage_errors import usage_error_sequence

logger = logging.getLogger(__name__)


def _connection_refused(exc: BaseException) -> bool:
    """Whether `exc` is a refused or failed connection that the start delay can cause (#4372)."""
    return (
        isinstance(exc, (ConnectionRefusedError, OSError))
        or "connect" in type(exc).__name__.lower()
    )


def _is_session_terminated(exc: BaseException) -> bool:
    """Whether `exc` or any exception in its cause/group chain is an MCP SDK lost-session error (#9833)."""
    stack: list[BaseException] = [exc]
    seen: set[int] = set()
    while stack:
        current = stack.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        error_obj = getattr(current, "error", None)
        error_message = getattr(error_obj, "message", "")
        if (
            type(current).__name__ in ("MCPError", "McpError")
            and isinstance(error_message, str)
            and error_message.strip().casefold() == "session terminated"
        ):
            return True
        if isinstance(current, BaseExceptionGroup):
            stack.extend(current.exceptions)
        if current.__cause__ is not None:
            stack.append(current.__cause__)
        if current.__context__ is not None:
            stack.append(current.__context__)
    return False


class RoadmapMcpToolset(MCPToolset):
    """An MCP toolset for roadmap jobs with timeout bounds, local tool precedence, and startup error
    handling."""

    def __init__(
        self,
        client: Any,
        *,
        local_tool_names: Collection[str] = (),
        timeout_seconds: float | None = None,
        target_url: str | None = None,
        optional: bool = False,
        **kwargs: Any,
    ) -> None:
        super().__init__(client, **kwargs)
        self._optional = optional
        self._local_tool_names = frozenset(local_tool_names)
        self._timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else float(setting_default("roadmap.mcp.timeout_seconds"))
        )
        self._target_url = target_url or (str(client) if isinstance(client, str) else "")
        self.tool_names: set[str] = set()

    async def __aenter__(self) -> Self:
        """Enter the toolset, and retry a refused first connection for a short, bounded time
        (#4372). A new Job pod can meet a network policy that kube-router has not programmed yet,
        and the connection is refused at once. An authentication failure is not refused, so it
        goes to `RoadmapMcpUnavailableError` at once. An optional toolset does not wait for its
        server: its first refused connection raises the error (#4672)."""
        budget = 0.0 if self._optional else constants.ROADMAP_MCP_CONNECT_RETRY_SECONDS

        async def _sleep(seconds: float) -> None:
            await clock.sleep_async(seconds)

        try:
            async for attempt in AsyncRetrying(
                retry=retry_if_exception(_connection_refused),
                stop=StopAfterDelay(budget),
                wait=wait_exponential(
                    multiplier=1,
                    min=constants.ROADMAP_MCP_CONNECT_RETRY_INITIAL_SECONDS,
                    max=constants.ROADMAP_MCP_CONNECT_RETRY_MAX_SECONDS,
                ),
                sleep=_sleep,
                reraise=True,
            ):
                with attempt:
                    return await super().__aenter__()
        except Exception as exc:
            raise RoadmapMcpUnavailableError(self._target_url, message=str(exc)) from exc
        raise RoadmapMcpUnavailableError(self._target_url, message="No connection attempt ran.")

    async def list_tools(self) -> list[mcp_types.Tool]:
        tools = await super().list_tools()
        if self._local_tool_names:
            tools = [tool for tool in tools if tool.name not in self._local_tool_names]
        self.tool_names.update(tool.name for tool in tools)
        return tools

    async def get_tools(self, ctx: RunContext[Any]) -> dict[str, ToolsetTool[Any]]:
        tools = await super().get_tools(ctx)
        if self._local_tool_names:
            tools = {k: v for k, v in tools.items() if k not in self._local_tool_names}
        self.tool_names.update(tools.keys())
        return tools

    async def _reopen_session(self) -> None:
        """Close the terminated MCP session and open a fresh session under `_enter_lock` (#9833)."""
        async with self._enter_lock:
            if self._exit_stack is not None:
                try:
                    await self._exit_stack.aclose()
                except Exception:
                    logger.debug("Ignoring cleanup error on dead MCP session", exc_info=True)
                self._exit_stack = None
                self._server_info = None
                self._server_capabilities = None
                self._instructions = None
                self._session_run_context = None
                self._calling_run_contexts = None
                self._cached_tools = None
                self._cached_resources = None
                self._cached_prompts = None
            await self._open_session()

    async def _call_with_session_retry(
        self,
        name: str,
        tool_args: dict[str, Any],
        ctx: RunContext[Any],
        tool: ToolsetTool[Any],
    ) -> Any:
        try:
            return await super().call_tool(name, tool_args, ctx, tool)
        except Exception as exc:
            if not _is_session_terminated(exc):
                raise
            logger.warning(
                "MCP session terminated during tool '%s'; opening a new session and retrying once.",
                name,
            )
            await self._reopen_session()
            return await super().call_tool(name, tool_args, ctx, tool)

    async def call_tool(
        self,
        name: str,
        tool_args: dict[str, Any],
        ctx: RunContext[Any],
        tool: ToolsetTool[Any],
    ) -> Any:
        self.tool_names.add(name)
        usage_before = usage_error_sequence()
        try:
            async with asyncio.timeout(self._timeout_seconds):
                raw = await self._call_with_session_retry(name, tool_args, ctx, tool)
        except TimeoutError:
            return ToolReturn(
                f"Tool '{name}' timed out after {self._timeout_seconds} seconds.",
                metadata={
                    "outcome": ToolOutcome.ERROR,
                    "error_class": ToolErrorClass.TIMEOUT,
                    "timeout": self._timeout_seconds,
                },
            )
        except UsageError as exc:
            return ToolReturn(
                f"Tool '{name}' failed: {exc}",
                metadata={
                    "outcome": ToolOutcome.ERROR,
                    "error_class": ToolErrorClass.CLI_USAGE,
                    "timeout": self._timeout_seconds,
                },
            )
        except (
            ModelRetry,
            ToolFailedError,
            UserError,
            AgentRunError,
            OSError,
            RuntimeError,
            ValueError,
            TypeError,
            KeyError,
            ExceptionGroup,
        ) as exc:
            if usage_error_sequence() != usage_before:
                error_class = ToolErrorClass.CLI_USAGE
            elif isinstance(exc, (UserError, ValueError, TypeError)):
                error_class = ToolErrorClass.INVALID_ARGS
            else:
                error_class = ToolErrorClass.EXIT_NONZERO
            return ToolReturn(
                f"Tool '{name}' failed: {exc}",
                metadata={
                    "outcome": ToolOutcome.ERROR,
                    "error_class": error_class,
                    "timeout": self._timeout_seconds,
                },
            )

        if isinstance(raw, ToolReturn):
            meta = dict(raw.metadata) if isinstance(raw.metadata, Mapping) else {}
            meta.setdefault(
                "outcome",
                ToolOutcome.OK if str(raw.return_value).strip() else ToolOutcome.EMPTY,
            )
            if usage_error_sequence() != usage_before:
                meta["outcome"] = ToolOutcome.ERROR
                meta["error_class"] = ToolErrorClass.CLI_USAGE
            meta.setdefault("timeout", self._timeout_seconds)
            return ToolReturn(raw.return_value, metadata=meta)

        text = str(raw) if raw is not None else ""
        if usage_error_sequence() != usage_before:
            return ToolReturn(
                raw,
                metadata={
                    "outcome": ToolOutcome.ERROR,
                    "error_class": ToolErrorClass.CLI_USAGE,
                    "timeout": self._timeout_seconds,
                },
            )
        outcome = ToolOutcome.OK if text.strip() else ToolOutcome.EMPTY
        return ToolReturn(raw, metadata={"outcome": outcome, "timeout": self._timeout_seconds})


__all__ = [
    "RoadmapMcpToolset",
]
