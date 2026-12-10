"""Call the devops-cli MCP server the way an MCP client does, over FastMCP's in-memory transport.

A tool of a lazy domain is no tool for a session until the session hydrates its domain (#8509),
so each helper hydrates in the session that it uses.
"""

from __future__ import annotations

from fastmcp import Client
from fastmcp.tools import Tool

from devops_cli.ai.mcp import server as mcp_server
from devops_cli.config.constants import CONST_MCP_LAZY_DOMAINS


async def hydrate(client: Client, *domains: str) -> None:
    """Hydrate each domain in the session of `client`."""
    for domain in domains:
        await client.call_tool("hydrate_tool_domain", {"domain": domain})


async def call_tool(tool: str, arguments: dict[str, object]) -> tuple[bool, str]:
    """Call a tool the way an MCP client does, returning whether it failed and its reply.

    The session hydrates the domain of the tool first, so the call reaches the tool.
    """
    async with Client(mcp_server.mcp) as client:
        await hydrate(client, tool.split("_", 1)[0])
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    return result.is_error, "\n".join(getattr(block, "text", "") for block in result.content)


async def published_schemas() -> dict[str, dict]:
    """Every registered tool's input schema as a client receives it, with all domains hydrated."""
    async with Client(mcp_server.mcp) as client:
        await hydrate(client, *sorted(CONST_MCP_LAZY_DOMAINS))
        tools = await client.list_tools()
    return {
        tool.name: (getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None))
        for tool in tools
    }


async def registered_tool(name: str) -> Tool | None:
    """The registered tool of `name`, whatever a session lists, or None when no such tool exists."""
    return await mcp_server.mcp.local_provider.get_tool(name)
