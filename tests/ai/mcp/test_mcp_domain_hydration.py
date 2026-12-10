"""The server advertises a few domains at first and adds the rest when a client hydrates them.

The tests run the server for real through FastMCP's in-memory client. A hydration is a call of
`hydrate_tool_domain` in the client's own session (#8509).
"""

from __future__ import annotations

import asyncio
from typing import Literal

import pytest
from fastmcp import Client
from fastmcp.client.messages import MessageHandler
from fastmcp.exceptions import ToolError

from devops_cli.ai.mcp import server as mcp_server
from devops_cli.ai.mcp.generator import domain_tags
from devops_cli.config.constants import CONST_MCP_EAGER_DOMAINS, CONST_MCP_LAZY_DOMAINS
from tests.support.mcp_client import hydrate

_Mode = Literal["auto", "legacy"]
_WITHHELD_TOOL = "k8s_tempo_info"


class _ListChanges(MessageHandler):
    """Count the `notifications/tools/list_changed` that a client receives."""

    def __init__(self) -> None:
        super().__init__()
        self.count = 0

    async def on_tool_list_changed(self, message: object) -> None:
        self.count += 1


async def _listed(client: Client) -> set[str]:
    return {tool.name for tool in await client.list_tools()}


async def _hydration_reply(client: Client, domain: str) -> dict[str, object]:
    result = await client.call_tool("hydrate_tool_domain", {"domain": domain})
    return dict(result.structured_content or {})


async def test_the_advertised_set_is_a_fraction_of_the_registered_one() -> None:
    """All 155 tools were advertised on every turn.

    Their names and summaries alone cost about 2,700 tokens per request before the
    per-parameter JSON Schema the protocol adds, and a model choosing among 155 tools
    chooses worse than one choosing among a few dozen.
    """
    registered = await mcp_server.mcp._list_tools()
    async with Client(mcp_server.mcp) as client:
        advertised = await _listed(client)
    assert len(advertised) < len(registered) / 2


async def test_filtering_never_removes_a_tool_from_the_server() -> None:
    """An earlier version removed them, which mutated an object every consumer shares.

    The schema exporter, the in-process bridge and every later test then saw whatever the
    last caller had left behind.
    """
    before = {tool.name for tool in await mcp_server.mcp._list_tools()}
    async with Client(mcp_server.mcp) as client:
        await hydrate(client, "k8s")
    after = {tool.name for tool in await mcp_server.mcp._list_tools()}
    assert before == after


async def test_an_eager_domain_needs_no_hydration() -> None:
    """The domains this CLI's agent uses constantly must not cost a round trip first."""
    registered = {tool.name for tool in await mcp_server.mcp._list_tools()}
    eager = {name for name in registered if name.split("_", 1)[0] in CONST_MCP_EAGER_DOMAINS}
    async with Client(mcp_server.mcp) as client:
        listed = await _listed(client)
    assert eager
    assert eager <= listed


async def test_only_the_eager_tools_and_the_hydration_tool_are_listed_at_first() -> None:
    """A tool of a domain that is in neither set stays hidden: nothing hydrates it."""
    registered = {tool.name for tool in await mcp_server.mcp._list_tools()}
    expected = {
        name
        for name in registered
        if name.split("_", 1)[0] in CONST_MCP_EAGER_DOMAINS or name == "hydrate_tool_domain"
    }
    async with Client(mcp_server.mcp) as client:
        listed = await _listed(client)
    assert listed == expected


async def test_every_registered_tool_is_listed_once_all_the_lazy_domains_are_hydrated() -> None:
    """Each tool of a lazy domain carries the tag that its domain enables."""
    registered = {tool.name for tool in await mcp_server.mcp._list_tools()}
    async with Client(mcp_server.mcp) as client:
        await hydrate(client, *sorted(CONST_MCP_LAZY_DOMAINS))
        listed = await _listed(client)
    assert registered - listed == set()


async def test_a_withheld_domain_appears_once_hydrated() -> None:
    """Hydration is the way back; without it the withheld tools are undiscoverable."""
    async with Client(mcp_server.mcp) as client:
        before = _WITHHELD_TOOL in await _listed(client)
        await hydrate(client, "k8s")
        after = _WITHHELD_TOOL in await _listed(client)
    assert (before, after) == (False, True)


async def test_hydrating_an_eager_domain_is_reported_as_unnecessary() -> None:
    """Asking for something already advertised should not look like it changed anything."""
    async with Client(mcp_server.mcp) as client:
        reply = await _hydration_reply(client, sorted(CONST_MCP_EAGER_DOMAINS)[0])
    assert reply["hydrated"] is False


async def test_the_hydration_tool_is_always_advertised() -> None:
    """Withholding it too would make every other withheld domain unreachable."""
    async with Client(mcp_server.mcp) as client:
        listed = await _listed(client)
    assert "hydrate_tool_domain" in listed


async def test_hydrating_invalid_domain_name_is_rejected() -> None:
    """Invalid characters or empty strings are rejected without advertising anything."""
    async with Client(mcp_server.mcp) as client:
        replies = [await _hydration_reply(client, name) for name in ("", "; rm -rf /", "k8s$bad")]
        advertised = _WITHHELD_TOOL in await _listed(client)
    assert ([reply["hydrated"] for reply in replies], advertised) == ([False] * 3, False)


async def test_hydrating_unknown_domain_is_rejected() -> None:
    """Nonexistent domains like 'secrets' are rejected with clear explanation."""
    async with Client(mcp_server.mcp) as client:
        secrets = await _hydration_reply(client, "secrets")
        vault = await _hydration_reply(client, "vault")
    assert (secrets["hydrated"], secrets["detail"], vault["hydrated"]) == (
        False,
        "unknown domain: secrets",
        True,
    )


async def test_a_hydration_names_the_domains_the_session_holds() -> None:
    """The reply lists each domain that the session has enabled, the new one included."""
    async with Client(mcp_server.mcp) as client:
        await hydrate(client, "k8s")
        reply = await _hydration_reply(client, "vault")
    assert reply["advertised_domains"] == ["k8s", "vault"]


async def test_the_brain_domain_lists_four_tools_by_role() -> None:
    """`brain` is a lazy domain of four tools: the two reads and the two writes. The `ops` role
    holds all four, and each job role holds the two reads only."""
    from devops_cli.ai.mcp.roles import JOB_ROLES, ROLE_OPS, tools_for_role

    brain = {"brain_add", "brain_search", "brain_show", "brain_update"}
    async with Client(mcp_server.mcp) as client:
        hydrated = (await _hydration_reply(client, "brain"))["hydrated"]
        advertised = await _listed(client) & brain
    catalogue = await mcp_server.mcp._list_tools()
    ops = {tool.name for tool in tools_for_role(ROLE_OPS, catalogue)} & brain
    roles = {
        role: {tool.name for tool in tools_for_role(role, catalogue)} & brain for role in JOB_ROLES
    }

    assert (hydrated, advertised) == (True, brain)
    assert ops == brain
    assert roles == {role: {"brain_search", "brain_show"} for role in JOB_ROLES}


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_one_hydration_sends_one_list_changed_notification(mode: _Mode) -> None:
    """A client that negotiates the modern protocol also hears about the new tools, since
    the notification carries the id of the request that caused it (#8509)."""
    handler = _ListChanges()
    async with Client(mcp_server.mcp, message_handler=handler, mode=mode) as client:
        await hydrate(client, "k8s")
        await _listed(client)
    assert handler.count == 1


async def test_a_second_session_does_not_see_the_domain_a_first_session_hydrated() -> None:
    """Each handshake-era session keeps its own hydrated domains."""
    async with Client(mcp_server.mcp, mode="legacy") as first:
        await hydrate(first, "k8s")
        first_sees = _WITHHELD_TOOL in await _listed(first)
        async with Client(mcp_server.mcp, mode="legacy") as second:
            second_sees = _WITHHELD_TOOL in await _listed(second)
    assert (first_sees, second_sees) == (True, False)


async def test_a_call_to_a_tool_of_a_domain_not_yet_hydrated_is_unknown() -> None:
    """A withheld tool is no tool for the session until its domain is hydrated."""
    async with Client(mcp_server.mcp) as client:
        with pytest.raises(ToolError, match="Unknown tool") as raised:
            await client.call_tool(_WITHHELD_TOOL, {})
        await hydrate(client, "k8s")
        reply = await client.call_tool(_WITHHELD_TOOL, {})
    assert (
        "Unknown tool" in str(raised.value),
        "Tempo Tracing Endpoints" in getattr(reply.content[0], "text", ""),
    ) == (True, True)


async def test_each_registered_tool_carries_the_tags_of_its_domain() -> None:
    """A tool without its tag matches no visibility rule and is listed at first, so a tool that
    someone adds by hand with no tag would leak into the first listing."""
    mismatched = {
        tool.name: sorted(tool.tags)
        for tool in await mcp_server.mcp._list_tools()
        if tool.name != "hydrate_tool_domain"
        and set(tool.tags) != (domain_tags(tool.name) or set())
    }
    assert mismatched == {}


async def test_the_old_gate_is_gone() -> None:
    """The process-wide set and the middleware that read it are replaced by FastMCP rules."""
    assert [
        name
        for name in (
            "_HYDRATED_DOMAINS",
            "_is_advertised",
            "DomainGateMiddleware",
            "_notify_tool_list_changed",
            "_BACKGROUND_TASKS",
        )
        if hasattr(mcp_server, name)
    ] == []


async def test_the_reset_forgets_the_domains_of_every_session() -> None:
    """A test that hydrates leaves no domain to the next test."""
    async with Client(mcp_server.mcp) as client:
        await hydrate(client, "k8s")
        await asyncio.to_thread(mcp_server.reset_hydrated_domains)
        listed = await _listed(client)
    assert _WITHHELD_TOOL not in listed
