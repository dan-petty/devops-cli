"""Tests for RoadmapMcpToolset session re-initialization after a lost MCP session (#9833).

Uses an in-process `httpx2.MockTransport` behind `StreamableHttpTransport` so the full MCP SDK
streamable-HTTP client and `RoadmapMcpToolset` run with zero network sockets.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx2
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from pydantic_ai.messages import ToolReturn
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets import ToolsetTool

from devops_cli.roadmap.agent_run import ToolErrorClass, ToolOutcome
from devops_cli.roadmap.mcp import RoadmapMcpToolset


@dataclass
class _FakeMcpHttpServer:
    """In-process Streamable HTTP MCP server that simulates session loss, 500s, and slow handshakes."""

    drop_sessions: set[str] = field(default_factory=set)
    fail_500_sessions: set[str] = field(default_factory=set)
    delay_second_init_seconds: float = 0.0
    next_session_num: int = 0
    init_requests: list[dict[str, str | None]] = field(default_factory=list)
    tool_calls: list[tuple[str | None, str]] = field(default_factory=list)

    async def handle(self, request: httpx2.Request) -> httpx2.Response:
        if request.method == "DELETE":
            return httpx2.Response(200)
        if request.method == "GET":
            return httpx2.Response(405)
        payload = json.loads(request.content.decode("utf-8"))
        method = payload.get("method", "")
        req_id = payload.get("id")
        session_id = request.headers.get("mcp-session-id")

        if method == "initialize":
            self.init_requests.append({"session_id": session_id})
            if len(self.init_requests) == 2 and self.delay_second_init_seconds > 0:
                await asyncio.sleep(self.delay_second_init_seconds)
            self.next_session_num += 1
            new_sid = f"sess-{self.next_session_num}"
            body = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "fake-mcp", "version": "1.0.0"},
                },
            }
            return httpx2.Response(
                200,
                json=body,
                headers={"mcp-session-id": new_sid, "content-type": "application/json"},
            )

        if method == "notifications/initialized":
            return httpx2.Response(202)

        if method == "tools/list":
            return httpx2.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "tools": [
                            {
                                "name": "ping",
                                "description": "Echo ping",
                                "inputSchema": {"type": "object", "properties": {}},
                            }
                        ]
                    },
                },
            )

        if method == "tools/call":
            tool_name = payload["params"]["name"]
            self.tool_calls.append((session_id, tool_name))
            if session_id in self.drop_sessions:
                return httpx2.Response(404, text="Session not found")
            if session_id in self.fail_500_sessions:
                return httpx2.Response(500, text="Internal Server Error")
            return httpx2.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"ok from {session_id}"}],
                        "isError": False,
                    },
                },
            )

        return httpx2.Response(404, text="Unknown method")


def _toolset_for(server: _FakeMcpHttpServer, *, timeout_seconds: float = 5.0) -> RoadmapMcpToolset:
    def make_client(**kwargs: Any) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(transport=httpx2.MockTransport(server.handle), **kwargs)

    transport = StreamableHttpTransport(
        "http://mcp.example.com/mcp", httpx_client_factory=make_client
    )
    return RoadmapMcpToolset(Client(transport), timeout_seconds=timeout_seconds)


def _ping_tool(toolset: RoadmapMcpToolset) -> ToolsetTool[Any]:
    return ToolsetTool(
        toolset=toolset,
        tool_def=ToolDefinition(name="ping", description="Echo ping", parameters_json_schema={}),
        max_retries=0,
        args_validator=None,  # type: ignore[arg-type]
    )


@pytest.mark.asyncio
async def test_reinitializes_and_repeats_call_after_404_session_terminated(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When the server answers 404 for sess-1, call_tool logs one warning, sends initialize with
    no session id, and returns the result from sess-2."""
    server = _FakeMcpHttpServer(drop_sessions={"sess-1"})
    toolset = _toolset_for(server)
    caplog.set_level(logging.WARNING, logger="devops_cli.roadmap.mcp")

    async with toolset:
        res = await toolset.call_tool("ping", {}, None, _ping_tool(toolset))  # type: ignore[arg-type]

    assert isinstance(res, ToolReturn)
    assert res.return_value == "ok from sess-2"
    assert res.metadata["outcome"] == ToolOutcome.OK
    assert server.init_requests == [{"session_id": None}, {"session_id": None}]
    assert server.tool_calls == [("sess-1", "ping"), ("sess-2", "ping")]
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "session" in warnings[0].getMessage().casefold()


@pytest.mark.asyncio
async def test_repeats_lost_session_at_most_once_per_call() -> None:
    """When the new session is also lost with 404, call_tool returns one tool error and sends no
    third initialize."""
    server = _FakeMcpHttpServer(drop_sessions={"sess-1", "sess-2"})
    toolset = _toolset_for(server)

    async with toolset:
        res = await toolset.call_tool("ping", {}, None, _ping_tool(toolset))  # type: ignore[arg-type]

    assert isinstance(res, ToolReturn)
    assert res.metadata["outcome"] == ToolOutcome.ERROR
    assert len(server.init_requests) == 2
    assert server.tool_calls == [("sess-1", "ping"), ("sess-2", "ping")]


@pytest.mark.asyncio
async def test_does_not_reinitialize_on_http_500() -> None:
    """An HTTP 500 failure returns one tool error without sending a second initialize."""
    server = _FakeMcpHttpServer(fail_500_sessions={"sess-1"})
    toolset = _toolset_for(server)

    async with toolset:
        res = await toolset.call_tool("ping", {}, None, _ping_tool(toolset))  # type: ignore[arg-type]

    assert isinstance(res, ToolReturn)
    assert res.metadata["outcome"] == ToolOutcome.ERROR
    assert len(server.init_requests) == 1
    assert server.tool_calls == [("sess-1", "ping")]


@pytest.mark.asyncio
async def test_timeout_covers_reinitialization_and_skips_repeated_call() -> None:
    """A slow second initialize trips the call timeout and never sends the repeated tool call."""
    server = _FakeMcpHttpServer(drop_sessions={"sess-1"}, delay_second_init_seconds=0.3)
    toolset = _toolset_for(server, timeout_seconds=0.1)

    async with toolset:
        res = await toolset.call_tool("ping", {}, None, _ping_tool(toolset))  # type: ignore[arg-type]

    assert isinstance(res, ToolReturn)
    assert res.metadata["outcome"] == ToolOutcome.ERROR
    assert res.metadata["error_class"] == ToolErrorClass.TIMEOUT
    assert len(server.init_requests) == 2
    assert server.tool_calls == [("sess-1", "ping")]
