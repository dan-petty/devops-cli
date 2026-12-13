"""Tests for the roadmap MCP client integration (#3221).

Tests run in-process against FastMCP role endpoints, making no network requests.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from fastmcp import FastMCP
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturn,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from devops_cli.ai.mcp.remote import build_role_server
from devops_cli.ai.mcp.roles import ROLE_PLANNING
from devops_cli.config.settings import (
    RoadmapMcpConfig,
    get_mcp_stage_token,
)
from devops_cli.exceptions.roadmap import RoadmapMcpUnavailableError
from devops_cli.roadmap.agent_run import RunTrace, ToolOutcome
from devops_cli.roadmap.mcp import (
    RoadmapMcpToolset,
)
from devops_cli.roadmap.refine.refine_investigation import investigate
from tests.support.fakes.mcp_dispatcher import DispatcherFake

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_mcp_settings_drop_the_url() -> None:
    """The settings model drops the unread `url` field and keeps the timeout (#9218).

    No code reads the URL setting, and the caller gives the remote URL. The model ignores
    extra keys, so a user file or a ConfigMap that still holds `url` loads.
    """
    leftover = RoadmapMcpConfig.model_validate(
        {"url": "http://mcp.example.com/mcp", "timeout_seconds": 5}
    )

    assert RoadmapMcpConfig().timeout_seconds > 0
    assert ("url" in RoadmapMcpConfig.model_fields, leftover.timeout_seconds) == (False, 5.0)


def test_roadmap_mcp_unavailable_error_attributes() -> None:
    err = RoadmapMcpUnavailableError("http://mcp.local:8000")
    assert err.url == "http://mcp.local:8000"
    assert err.url in str(err)
    assert err.error_code == "ROADMAP_MCP_UNAVAILABLE"


def test_get_mcp_stage_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVOPS_CLI_MCP_STAGE_TOKEN", "stage-secret-token")
    assert get_mcp_stage_token() == "stage-secret-token"


@pytest.mark.asyncio
async def test_roadmap_mcp_toolset_raw_tool_return(monkeypatch: pytest.MonkeyPatch) -> None:
    server = FastMCP("in-process-raw")
    toolset = RoadmapMcpToolset(server)

    async def fake_super_call(*args: Any, **kwargs: Any) -> Any:
        return ToolReturn("custom result", metadata={"custom": "meta"})

    monkeypatch.setattr(MCPToolset, "call_tool", fake_super_call)
    res = await toolset.call_tool("echo_server", {}, None, None)  # type: ignore[arg-type]
    assert isinstance(res, ToolReturn)
    assert res.metadata["custom"] == "meta"
    assert res.metadata["outcome"] == ToolOutcome.OK


@pytest.mark.asyncio
async def test_remote_tools_join_toolset_and_trace() -> None:
    server = FastMCP("in-process-mcp")

    @server.tool
    def echo_server(message: str) -> str:
        return f"echo: {message}"

    toolset = RoadmapMcpToolset(server, timeout_seconds=10.0)
    model = TestModel(call_tools=["echo_server"])
    agent = Agent(model, toolsets=[toolset])
    trace = RunTrace()
    result = await agent.run("ping")
    assert result.output is not None

    trace.absorb(result.all_messages(), tools=toolset.tool_names)
    assert len(trace.tool_calls) == 1
    call = trace.tool_calls[0]
    assert call.name == "echo_server"
    assert call.outcome == ToolOutcome.OK
    assert call.timeout == 10.0
    assert call.chars is not None
    assert call.chars > 0


_BRAIN_ENTRY = (
    '{"records": [{"number": 7, "verdict": "partly", '
    '"sources": ["https://github.com/acme/widgets/issues/7"]}], "tier": "shared"}'
)


@pytest.fixture
def planning_role_server() -> FastMCP:
    """The in-process role server of the planning job, which holds its read-only tools."""
    return build_role_server(ROLE_PLANNING)


def _search_the_brain_once(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
    """A model that calls `brain_search` once with an owner/name `repo`, then stops. `TestModel`
    fills a string with a fixed value and ignores the `pattern` that a role endpoint sets on
    `repo`, so its call would be refused."""
    if any(isinstance(part, ToolReturnPart) for message in messages for part in message.parts):
        return ModelResponse(parts=[TextPart("done")])
    arguments = {"text": "token budget", "repo": "acme/widgets"}
    return ModelResponse(parts=[ToolCallPart("brain_search", arguments)])


async def _brain_search_through(
    server: FastMCP, dispatcher: DispatcherFake
) -> tuple[list[ToolReturnPart], list[Any]]:
    """Call `brain_search` through the toolset of the planning role against its in-process role
    server, and give the tool returns and the recorded tool calls. The client replaces the URL and
    the token of the role server."""
    dispatcher.answer(_BRAIN_ENTRY, command=("brain", "search"))
    toolset = RoadmapMcpToolset(server)
    trace = RunTrace()
    agent = Agent(FunctionModel(_search_the_brain_once), toolsets=[toolset])
    result = await agent.run("Search the project brain for the token budget.")
    trace.absorb(result.all_messages(), tools=toolset.tool_names)
    returns = [
        part
        for message in result.all_messages()
        for part in getattr(message, "parts", ())
        if isinstance(part, ToolReturnPart) and part.tool_name == "brain_search"
    ]
    return returns, list(trace.tool_calls)


@pytest.mark.asyncio
async def test_the_planning_job_reaches_brain_search(
    planning_role_server: FastMCP, mcp_dispatcher: DispatcherFake
) -> None:
    """The planning toolset holds `brain_search`: the call reaches the brain through the role
    server, the tool returns the one entry, and the dispatcher records one `brain search`."""
    returns, calls = await _brain_search_through(planning_role_server, mcp_dispatcher)

    assert (len(returns), [call.name for call in calls]) == (1, ["brain_search"])
    assert '"number": 7' in str(returns[0].content)
    assert mcp_dispatcher.last.sub_args[:2] == ("brain", "search")


@pytest.mark.asyncio
async def test_local_tools_win_on_name_clash() -> None:
    server = FastMCP("in-process-clash")

    @server.tool
    def my_tool(arg: str) -> str:
        return "remote"

    def my_tool_local(arg: str) -> str:
        return "local"

    # Set function name for local tool
    my_tool_local.__name__ = "my_tool"

    toolset = RoadmapMcpToolset(server, local_tool_names=["my_tool"])
    tools = await toolset.list_tools()
    assert not any(t.name == "my_tool" for t in tools)

    model = TestModel(call_tools=["my_tool"])
    agent = Agent(model, tools=[my_tool_local], toolsets=[toolset])
    trace = RunTrace()
    result = await agent.run("call")
    assert result.output is not None

    trace.absorb(result.all_messages(), tools={"my_tool"})
    assert len(trace.tool_calls) == 1
    call = trace.tool_calls[0]
    assert call.name == "my_tool"
    assert call.outcome == ToolOutcome.OK
    # Local tool calls do not have a timeout recorded
    assert call.timeout is None


@pytest.mark.asyncio
async def test_remote_call_timeout() -> None:
    server = FastMCP("in-process-timeout")

    @server.tool
    async def slow_call() -> str:
        await asyncio.sleep(0.5)
        return "finished"

    toolset = RoadmapMcpToolset(server, timeout_seconds=0.05)
    model = TestModel(call_tools=["slow_call"])
    agent = Agent(model, toolsets=[toolset])
    trace = RunTrace()
    result = await agent.run("call slow")
    assert result.output is not None

    trace.absorb(result.all_messages(), tools=toolset.tool_names)
    assert len(trace.tool_calls) == 1
    call = trace.tool_calls[0]
    assert call.name == "slow_call"
    assert call.outcome == ToolOutcome.ERROR
    assert call.timeout == 0.05


@pytest.mark.asyncio
async def test_remote_failure_is_tool_error() -> None:
    server = FastMCP("in-process-failure")

    @server.tool
    def failing_call() -> str:
        raise RuntimeError("simulated server crash")

    toolset = RoadmapMcpToolset(server, timeout_seconds=5.0)
    model = TestModel(call_tools=["failing_call"])
    agent = Agent(model, toolsets=[toolset])
    trace = RunTrace()
    # Agent run must not crash
    result = await agent.run("call failing")
    assert result.output is not None

    trace.absorb(result.all_messages(), tools=toolset.tool_names)
    assert len(trace.tool_calls) == 1
    call = trace.tool_calls[0]
    assert call.name == "failing_call"
    assert call.outcome == ToolOutcome.ERROR
    assert call.timeout == 5.0


@pytest.mark.asyncio
async def test_server_unavailable_at_start(refusing_port: int) -> None:
    url = f"http://127.0.0.1:{refusing_port}/mcp"
    toolset = RoadmapMcpToolset(url, target_url=url)
    with pytest.raises(RoadmapMcpUnavailableError) as exc_info:
        async with toolset:
            pass
    assert exc_info.value.url == url


class _OutputSchema(BaseModel):
    reply: str


def test_investigate_with_mcp_toolset() -> None:
    server = FastMCP("stage-investigate-mcp")

    @server.tool
    def investigate_remote() -> str:
        return "remote data"

    mcp_toolset = RoadmapMcpToolset(server)
    model = TestModel(call_tools=["investigate_remote"])

    class FakeToolSet:
        def tools(self) -> list[Any]:
            return []

    trace = RunTrace()
    result = investigate(
        model,
        "instructions",
        "request",
        FakeToolSet(),
        _OutputSchema,
        toolsets=[mcp_toolset],
        trace=trace,
        name="test_agent",
    )
    assert not isinstance(result, type(None))
    assert len(trace.tool_calls) == 1
    assert trace.tool_calls[0].name == "investigate_remote"
    assert trace.tool_calls[0].outcome == ToolOutcome.OK
