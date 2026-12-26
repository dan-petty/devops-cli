"""The tool set of each MCP role, and that a connection holds the tools of its role only (#3219)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterable
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from devops_cli.ai.mcp.remote import build_role_server
from devops_cli.ai.mcp.roles import (
    _JOB_ROLE_TOOLS,
    JOB_ROLES,
    ROLE_BRAIN,
    ROLE_IMPLEMENTATION,
    ROLE_OPS,
    ROLE_PLANNING,
    ROLE_REVIEW,
    named_job_tools,
    tools_for_role,
)
from devops_cli.ai.mcp.server import mcp
from devops_cli.roadmap.tools import TOOLS, check_tables, tool_names
from tests.support.fakes.mcp_dispatcher import DispatcherFake

_MUTATING_TOOLS = ("gh_issue_create", "k8s_deploy_stack", "k8s_teardown_stack")
# The options that a role endpoint leaves out: they plan the command, shape the output for a
# person, repeat another option, or hold the call open (#9767).
_LEFT_OUT_OPTIONS = frozenset(
    {
        "dry_run",
        "json_fields",
        "jq_expr",
        "template",
        "color",
        "json_output",
        "follow",
        "watch",
        "interval",
    }
)
# The tools that give no data in the pod of the server (#9741, #9767).
_TOOLS_THE_POD_CANNOT_SERVE = frozenset(
    {"k8s_audit", "gh_project_list", "k8s_tempo_info", "telemetry_profile", "telemetry_logfire"}
)
# The options of `k8s_logs` that only its LogQL mode reads; the pod has no route to Loki.
_LOGQL_OPTIONS = frozenset({"query_arg", "query", "limit", "since"})


def _listed(role: str) -> list[Any]:
    server = build_role_server(role)

    async def listing() -> list[Any]:
        async with Client(server) as client:
            return await client.list_tools()

    return asyncio.run(listing())


def _names(role: str) -> set[str]:
    return {tool.name for tool in _listed(role)}


def _call(role: str, tool: str, arguments: dict[str, Any]) -> tuple[bool, str]:
    server = build_role_server(role)

    async def call() -> tuple[bool, str]:
        async with Client(server) as client:
            result = await client.call_tool(tool, arguments, raise_on_error=False)
        return result.is_error, result.content[0].text

    return asyncio.run(call())


def _catalogue() -> list[Any]:
    return asyncio.run(mcp._list_tools())


def _list_cost(tools: Iterable[Any]) -> int:
    """The characters that a chat client gives its model for `tools`: each description, and each
    input schema as compact JSON (the measure of #9767)."""
    return sum(
        len(tool.description or "") + len(json.dumps(tool.input_schema, separators=(",", ":")))
        for tool in tools
    )


def _fake_tool(name: str, *, read_only: bool | None) -> Any:
    annotations = None if read_only is None else SimpleNamespace(read_only_hint=read_only)
    return SimpleNamespace(name=name, annotations=annotations)


def test_two_connections_with_different_roles_see_different_tool_lists() -> None:
    planning, implementation, review = (_names(role) for role in JOB_ROLES)
    assert (len(planning), len(implementation), len(review)) == (29, 16, 17)
    assert (review < implementation, review < planning, implementation - planning) == (
        False,
        True,
        {"pr_describe"},
    )
    assert (planning & {"k8s_pods"}, implementation & {"k8s_pods"}) == ({"k8s_pods"}, set())


def test_the_implementation_role_holds_no_security_lookup() -> None:
    tools = tools_for_role(ROLE_IMPLEMENTATION, _catalogue())
    names = {tool.name for tool in tools}
    assert "security_intel_network" not in names
    assert "security_intel_package" not in names
    assert len(names) == 16


def test_ops_holds_every_tool_but_the_hydrate_tool() -> None:
    catalogue = {tool.name for tool in _catalogue()}
    assert _names(ROLE_OPS) == catalogue - {"hydrate_tool_domain"}


@pytest.mark.parametrize("role", JOB_ROLES)
def test_a_job_role_holds_read_only_tools_only(role: str) -> None:
    held = {tool.name for tool in tools_for_role(role, _catalogue())}
    mutating = {
        tool.name
        for tool in _catalogue()
        if getattr(tool.annotations, "read_only_hint", None) is not True
    }
    assert (held & mutating, held & set(_MUTATING_TOOLS)) == (set(), set())


@pytest.mark.parametrize("role", JOB_ROLES)
@pytest.mark.parametrize("tool", _MUTATING_TOOLS)
def test_a_job_role_cannot_call_a_mutating_tool_by_name(role: str, tool: str) -> None:
    server = build_role_server(role)

    async def call() -> None:
        async with Client(server) as client:
            await client.call_tool(tool, {})

    with pytest.raises(ToolError, match=f"Unknown tool: '{tool}'"):
        asyncio.run(call())


def test_a_read_only_tool_outside_the_role_cannot_be_called() -> None:
    server = build_role_server(ROLE_REVIEW)

    async def call() -> None:
        async with Client(server) as client:
            await client.call_tool("k8s_pods", {})

    with pytest.raises(ToolError, match="Unknown tool: 'k8s_pods'"):
        asyncio.run(call())


def test_a_hydrated_domain_does_not_change_the_tools_of_a_role() -> None:
    async def hydrate() -> None:
        async with Client(mcp) as client:
            await client.call_tool("hydrate_tool_domain", {"domain": "docker"})

    before = _names(ROLE_REVIEW)
    asyncio.run(hydrate())
    assert (_names(ROLE_REVIEW), "hydrate_tool_domain" in _names(ROLE_PLANNING)) == (before, False)


def test_a_role_server_offers_no_resource_and_no_prompt() -> None:
    server = build_role_server(ROLE_PLANNING)

    async def listing() -> tuple[list[Any], list[Any]]:
        async with Client(server) as client:
            return await client.list_resources(), await client.list_prompts()

    assert asyncio.run(listing()) == ([], [])


def test_every_tool_that_a_job_table_names_exists() -> None:
    assert named_job_tools() <= {tool.name for tool in _catalogue()}


def test_a_tool_that_is_not_read_only_leaves_every_job_role() -> None:
    tools = [_fake_tool(name, read_only=True) for name in named_job_tools()]
    flagged = [_fake_tool(t.name, read_only=t.name != "pr_diff") for t in tools]
    assert "pr_diff" in {t.name for t in tools_for_role(ROLE_IMPLEMENTATION, tools)}
    assert "pr_diff" not in {t.name for t in tools_for_role(ROLE_IMPLEMENTATION, flagged)}


def test_a_tool_without_a_read_only_flag_is_in_no_job_role() -> None:
    tools = [_fake_tool(name, read_only=None) for name in named_job_tools()]
    assert [tools_for_role(role, tools) for role in JOB_ROLES] == [[], [], []]


def test_a_table_name_that_no_tool_carries_is_refused() -> None:
    tools = [_fake_tool(name, read_only=True) for name in named_job_tools() - {"pr_diff"}]
    with pytest.raises(ValueError, match="names tools that do not exist: \\['pr_diff'\\]"):
        tools_for_role(ROLE_REVIEW, tools)


def test_an_unknown_role_is_refused() -> None:
    with pytest.raises(ValueError, match="Unknown MCP role 'admin'"):
        tools_for_role("admin", [])


def test_each_job_role_table_equals_the_registry_names() -> None:
    for role in JOB_ROLES:
        assert _JOB_ROLE_TOOLS[role] == frozenset(tool_names(role))
    assert (
        len(_JOB_ROLE_TOOLS[ROLE_PLANNING]),
        len(_JOB_ROLE_TOOLS[ROLE_IMPLEMENTATION]),
        len(_JOB_ROLE_TOOLS[ROLE_REVIEW]),
    ) == (29, 16, 17)
    assert check_tables(_JOB_ROLE_TOOLS) == []
    assert check_tables({"planning": ["unknown_tool"]}) == [
        "The table 'planning' names the tool 'unknown_tool', which the registry does not hold."
    ]


def test_job_roles_hold_gh_issue_triage_and_not_status() -> None:
    """Each job role lists `gh_issue_triage` instead of `gh_issue_status` (#4848)."""
    for role in JOB_ROLES:
        registry_names = tool_names(role)
        role_names = _names(role)
        assert "gh_issue_triage" in registry_names
        assert "gh_issue_status" not in registry_names
        assert "gh_issue_triage" in role_names
        assert "gh_issue_status" not in role_names


@pytest.mark.parametrize("role", JOB_ROLES)
def test_a_role_tool_publishes_no_option_that_a_chat_client_has_no_use_for(role: str) -> None:
    """A chat client pays for each option in each chat, and these options give it no data (#9767)."""
    published = {
        (tool.name, option)
        for tool in _listed(role)
        for option in tool.input_schema.get("properties", {})
        if option in _LEFT_OUT_OPTIONS
    }
    assert published == set()


def test_the_planning_role_holds_no_tool_that_the_pod_cannot_serve() -> None:
    listed = {tool.name: tool for tool in _listed(ROLE_PLANNING)}
    logs_options = set(listed["k8s_logs"].input_schema["properties"])
    assert (set(listed) & _TOOLS_THE_POD_CANNOT_SERVE, logs_options & _LOGQL_OPTIONS) == (
        set(),
        set(),
    )
    assert {"pod", "namespace", "container", "tail"} <= logs_options


@pytest.mark.parametrize("role", JOB_ROLES)
def test_a_role_tool_with_a_repository_option_requires_it(role: str) -> None:
    """The pod has no git checkout, so a call with no `repo` cannot find its repository (#9741)."""
    with_repo = [tool for tool in _listed(role) if "repo" in tool.input_schema["properties"]]
    optional = [
        tool.name for tool in with_repo if "repo" not in tool.input_schema.get("required", [])
    ]
    repo_types = {tool.input_schema["properties"]["repo"].get("type") for tool in with_repo}
    assert (bool(with_repo), optional, repo_types) == (True, [], {"string"})
    assert all(
        "no default repository" in tool.input_schema["properties"]["repo"]["description"]
        for tool in with_repo
    )


def test_a_role_call_with_no_repository_is_refused_before_a_command_runs(
    mcp_dispatcher: DispatcherFake,
) -> None:
    is_error, reply = _call(ROLE_PLANNING, "gh_issue_view", {"number": 7})
    assert (is_error, "`repo`" in reply, mcp_dispatcher.call_count) == (True, True, 0)


@pytest.mark.parametrize(
    "repo", ["--web", "https://github.com/octo/example", "octo", "octo.example/name"]
)
def test_a_role_call_with_a_repository_that_is_not_owner_and_name_is_refused(
    repo: str, mcp_dispatcher: DispatcherFake
) -> None:
    is_error, reply = _call(ROLE_PLANNING, "gh_issue_view", {"number": 7, "repo": repo})
    assert (is_error, "`repo`" in reply, mcp_dispatcher.call_count) == (True, True, 0)


@pytest.mark.parametrize(
    "arguments",
    [{"pod": '{namespace="kube-system"}'}, {}, {"namespace": "devops"}, {"pod": "Web-0"}],
)
def test_a_role_call_of_k8s_logs_without_one_pod_name_is_refused(
    arguments: dict[str, Any], mcp_dispatcher: DispatcherFake
) -> None:
    """A LogQL selector in `pod` would select the LogQL mode of the command (#9767)."""
    is_error, reply = _call(ROLE_PLANNING, "k8s_logs", arguments)
    assert (is_error, "`pod`" in reply, mcp_dispatcher.call_count) == (True, True, 0)


def test_a_role_call_of_k8s_logs_reads_the_named_pod(mcp_dispatcher: DispatcherFake) -> None:
    is_error, _ = _call(ROLE_PLANNING, "k8s_logs", {"pod": "web-0", "namespace": "devops"})
    assert (is_error, mcp_dispatcher.last.sub_args[:5]) == (
        False,
        ("k8s", "logs", "web-0", "--namespace", "devops"),
    )


def test_a_role_call_of_k8s_events_reads_the_namespace(mcp_dispatcher: DispatcherFake) -> None:
    """#9903: planning-role `k8s_events` records one `k8s events` sub-command with `--namespace`."""
    is_error, _ = _call(ROLE_PLANNING, "k8s_events", {"namespace": "devops"})
    assert (is_error, mcp_dispatcher.last.sub_args) == (
        False,
        ("k8s", "events", "--namespace", "devops"),
    )


def test_the_planning_tool_list_costs_at_most_two_thirds_of_the_stdio_form_of_its_tools() -> None:
    """Before #9767, `/planning/mcp` served the stdio form of its tools and of the 5 tools that
    the pod cannot serve. The list of the role server must cost a third less."""
    before = set(tool_names(ROLE_PLANNING)) | _TOOLS_THE_POD_CANNOT_SERVE
    stdio = [tool.to_mcp_tool() for tool in _catalogue() if tool.name in before]
    assert (len(stdio), _list_cost(_listed(ROLE_PLANNING)) * 3 <= _list_cost(stdio) * 2) == (
        34,
        True,
    )


def test_a_role_call_with_an_option_that_the_role_leaves_out_is_refused(
    mcp_dispatcher: DispatcherFake,
) -> None:
    arguments = {"number": 7, "repo": "octo/example", "dry_run": True}
    is_error, reply = _call(ROLE_PLANNING, "gh_issue_view", arguments)
    assert (is_error, "`dry_run`" in reply, mcp_dispatcher.call_count) == (True, True, 0)


def test_a_role_call_runs_the_command_of_the_stdio_tool(mcp_dispatcher: DispatcherFake) -> None:
    is_error, _ = _call(ROLE_PLANNING, "gh_issue_view", {"number": 7, "repo": "octo/example"})
    assert (is_error, mcp_dispatcher.last.sub_args) == (
        False,
        ("gh", "issue", "view", "7", "--repo", "octo/example"),
    )


@pytest.mark.parametrize(
    ("tool", "arguments", "sub_args", "answer"),
    [
        pytest.param(
            "pr_view",
            {"number": 7, "repo": "octo/example"},
            ("pr", "view", "7", "--repo", "octo/example"),
            "Title: Fix the tool\nBody: Add the tool.",
            id="pr_view",
        ),
        pytest.param(
            "grafana_search",
            {"query": "api"},
            ("grafana", "search", "--query", "api"),
            "API latency (dash-db)",
            id="grafana_search",
        ),
        pytest.param(
            "prometheus_alerts_list",
            {},
            ("prometheus", "alerts", "list", "--state", "firing"),
            "HighMemoryUsage | firing | warning",
            id="prometheus_alerts_list",
        ),
    ],
)
def test_a_planning_role_call_of_a_chat_read_returns_the_answer_of_its_command(
    tool: str,
    arguments: dict[str, Any],
    sub_args: tuple[str, ...],
    answer: str,
    mcp_dispatcher: DispatcherFake,
) -> None:
    """A chat client reads the title and body of one pull request, and finds a Grafana
    dashboard, through the planning endpoint (#9769)."""
    mcp_dispatcher.answer(answer, command=sub_args[:2])

    is_error, reply = _call(ROLE_PLANNING, tool, arguments)

    assert (is_error, answer in reply, mcp_dispatcher.last.sub_args) == (False, True, sub_args)


@pytest.mark.parametrize("role", JOB_ROLES)
def test_a_role_tool_describes_itself_with_the_purpose_of_its_registry_entry(role: str) -> None:
    descriptions = {tool.name: tool.description for tool in _listed(role)}
    assert descriptions == {name: TOOLS[name].purpose for name in descriptions}


def test_the_stdio_server_keeps_the_options_that_a_role_endpoint_leaves_out() -> None:
    stdio = {tool.name: tool for tool in _catalogue()}
    issue_view = stdio["gh_issue_view"].parameters
    logs = stdio["k8s_logs"].parameters
    assert {"dry_run", "json_fields", "jq_expr", "template"} <= set(issue_view["properties"])
    assert "json_output" in stdio["brain_search"].parameters["properties"]
    assert (
        "repo" in issue_view["required"],
        "pod" in logs.get("required", []),
        _LOGQL_OPTIONS <= set(logs["properties"]),
    ) == (False, False, True)
    assert "follow" not in logs["properties"]
    assert _TOOLS_THE_POD_CANNOT_SERVE <= set(stdio)


BRAIN_TOOLS = frozenset(
    {
        "brain_search",
        "brain_show",
        "brain_list",
        "brain_digest",
        "brain_add",
        "brain_update",
        "brain_feedback",
    }
)
BRAIN_WRITE_TOOLS = frozenset({"brain_add", "brain_update", "brain_feedback"})


def test_the_brain_role_holds_the_seven_brain_tools() -> None:
    """The brain role holds the 4 reads and the 3 proposal writes, and no other tool."""
    assert _names(ROLE_BRAIN) == BRAIN_TOOLS


def test_the_three_brain_write_tools_carry_the_proposal_write_flag() -> None:
    """The registry flags the 3 writes, and no other tool carries the flag."""
    flagged = {name for name, entry in TOOLS.items() if entry.proposal_write}
    assert flagged == BRAIN_WRITE_TOOLS


def test_a_brain_write_tool_without_the_flag_stays_out_of_the_brain_role(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A tool that holds the brain table and is neither read-only nor flagged is not served."""
    monkeypatch.setitem(TOOLS, "brain_add", replace(TOOLS["brain_add"], proposal_write=False))

    assert "brain_add" not in {t.name for t in tools_for_role(ROLE_BRAIN, _catalogue())}


def test_no_job_role_holds_a_brain_write_tool() -> None:
    """The job roles keep `brain_search` and `brain_show` and hold no brain write tool."""
    for role in JOB_ROLES:
        names = _names(role)
        assert names & BRAIN_TOOLS == {"brain_search", "brain_show"}


def test_only_the_brain_role_publishes_the_private_scope(mcp_dispatcher: DispatcherFake) -> None:
    """A job reads the entries of its own repository, so a call that names a private scope is
    refused before a command runs (#11659)."""
    published = {
        role: {
            tool.name
            for tool in _listed(role)
            if "private_scope" in tool.input_schema["properties"]
        }
        for role in (ROLE_BRAIN, *JOB_ROLES)
    }
    arguments = {"text": "x", "repo": "octo/example", "private_scope": "octo/secret"}

    refused = {_call(role, "brain_search", arguments)[0] for role in JOB_ROLES}

    assert published.pop(ROLE_BRAIN) == {"brain_search", "brain_show"}
    assert set().union(*published.values()) == set()
    assert (refused, mcp_dispatcher.call_count) == ({True}, 0)


def test_the_brain_role_is_no_job_role_and_ops_is_not_served() -> None:
    """The role tables name the brain role apart from the job roles."""
    assert (ROLE_BRAIN in JOB_ROLES, ROLE_OPS in JOB_ROLES) == (False, False)
