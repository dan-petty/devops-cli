"""The streamable HTTP transport of the MCP server: one endpoint for each job role, behind a
bearer token (#3219). The app runs in process, and no test opens a socket."""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from devops_cli.ai.mcp.remote import BearerTokenVerifier, build_http_app, resolve_token
from devops_cli.ai.mcp.server import run_mcp_server
from devops_cli.exceptions import SecurityError
from devops_cli.lang import ERRORS
from devops_cli.roadmap.tools import tool_names
from tests.support.fakes.process import ProcessAnswer, ProcessFake

_TOKEN = "t0ken-" + "a" * 40
_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def _rpc(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}


def _post(
    client: TestClient,
    path: str,
    body: dict[str, Any],
    token: str | None = _TOKEN,
    session_id: str | None = None,
) -> Any:
    headers = dict(_HEADERS)
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if session_id is not None:
        headers["Mcp-Session-Id"] = session_id
    return client.post(path, headers=headers, json=body)


def _sse_json(response: Any) -> dict[str, Any]:
    """Parse the first JSON-RPC `data:` payload from a `text/event-stream` response."""
    assert response.headers["content-type"].startswith("text/event-stream")
    for line in response.text.splitlines():
        if line.startswith("data:"):
            payload = line.removeprefix("data:").strip()
            if payload:
                result: dict[str, Any] = json.loads(payload)
                return result
    raise AssertionError(f"No SSE data payload in response: {response.text!r}")


def _open_session(client: TestClient, role: str) -> str:
    """Open an MCP streamable-http session (`initialize` + `notifications/initialized`)."""
    init = _post(
        client,
        f"/{role}/mcp",
        _rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1.0"},
            },
        ),
    )
    assert init.status_code == 200, init.text
    session_id = str(init.headers["mcp-session-id"])
    assert session_id
    notify = _post(
        client,
        f"/{role}/mcp",
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        session_id=session_id,
    )
    assert notify.status_code == 202, notify.text
    return session_id


def _tool_names(client: TestClient, role: str, session_id: str | None = None) -> set[str]:
    sid = session_id or _open_session(client, role)
    response = _post(client, f"/{role}/mcp", _rpc("tools/list"), session_id=sid)
    assert response.status_code == 200, response.text
    return {tool["name"] for tool in _sse_json(response)["result"]["tools"]}


pytestmark = pytest.mark.usefixtures("keyring_store")


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(build_http_app(_TOKEN)) as test_client:
        yield test_client


def test_each_role_endpoint_lists_the_tools_of_its_role(client: TestClient) -> None:
    planning, implementation, review = (
        _tool_names(client, role) for role in ("planning", "implementation", "review")
    )
    assert (planning, implementation, review) == tuple(
        set(tool_names(role)) for role in ("planning", "implementation", "review")
    )
    assert "k8s_pods" in planning
    assert "brain_search" in implementation
    assert "brain_show" in review
    assert "k8s_pods" not in review


@pytest.mark.parametrize("token", [None, "", "wrong-" + "a" * 40, _TOKEN[:-1], _TOKEN + "x"])
def test_a_request_without_the_token_is_refused_with_401(
    client: TestClient, token: str | None
) -> None:
    response = _post(client, "/planning/mcp", _rpc("tools/list"), token=token)
    assert (response.status_code, response.headers["www-authenticate"].startswith("Bearer")) == (
        401,
        True,
    )


def test_a_call_with_a_wrong_token_runs_no_tool(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    body = _rpc("tools/call", {"name": "k8s_pods", "arguments": {}})
    with caplog.at_level(logging.INFO):
        response = _post(client, "/planning/mcp", body, token="wrong-" + "a" * 40)
    assert (response.status_code, [r for r in caplog.messages if "MCP tool call" in r]) == (401, [])


def test_a_request_with_a_basic_credential_is_refused(client: TestClient) -> None:
    headers = {**_HEADERS, "Authorization": f"Basic {_TOKEN}"}
    response = client.post("/planning/mcp", headers=headers, json=_rpc("tools/list"))
    assert response.status_code == 401


def test_a_mutating_tool_called_by_name_on_a_job_endpoint_is_unknown(client: TestClient) -> None:
    session_id = _open_session(client, "planning")
    body = _rpc("tools/call", {"name": "gh_issue_create", "arguments": {}})
    response = _post(client, "/planning/mcp", body, session_id=session_id)
    result = _sse_json(response)["result"]
    assert (result["isError"], result["content"][0]["text"]) == (
        True,
        "Unknown tool: 'gh_issue_create'",
    )


def test_a_tool_call_is_logged_with_its_role_and_no_argument(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    # `number` is a string, so the argument contract refuses the call before the tool runs.
    session_id = _open_session(client, "review")
    body = _rpc("tools/call", {"name": "pr_diff", "arguments": {"number": "1", "repo": "o/secret"}})
    with caplog.at_level(logging.INFO):
        _post(client, "/review/mcp", body, session_id=session_id)
    assert [r for r in caplog.messages if "MCP tool call" in r] == [
        "MCP tool call: role=review tool=pr_diff"
    ]


def test_each_client_has_its_own_session(client: TestClient) -> None:
    """Two clients on `/planning/mcp` receive distinct `Mcp-Session-Id` headers and each lists the
    planning tools (#9787)."""
    first = _open_session(client, "planning")
    second = _open_session(client, "planning")

    assert first != second
    assert _tool_names(client, "planning", first) == set(tool_names("planning"))
    assert _tool_names(client, "planning", second) == set(tool_names("planning"))


def test_role_endpoint_answers_over_event_stream(client: TestClient) -> None:
    """A role endpoint answers both `tools/list` and `tools/call` as `text/event-stream` whose
    `data:` line holds the JSON-RPC result (#9787)."""
    session_id = _open_session(client, "planning")
    list_response = _post(client, "/planning/mcp", _rpc("tools/list"), session_id=session_id)
    call_response = _post(
        client,
        "/planning/mcp",
        _rpc("tools/call", {"name": "gh_issue_create", "arguments": {}}),
        session_id=session_id,
    )

    assert list_response.status_code == 200
    assert call_response.status_code == 200
    listed = {tool["name"] for tool in _sse_json(list_response)["result"]["tools"]}
    assert listed == set(tool_names("planning"))
    call_result = _sse_json(call_response)["result"]
    assert call_result["isError"] is True
    assert call_result["content"][0]["text"] == "Unknown tool: 'gh_issue_create'"


def test_unknown_session_returns_404_and_new_initialize_works(client: TestClient) -> None:
    """A request carrying a session id that the pod never issued gets HTTP 404, and opening a new
    session with `initialize` succeeds (#9787)."""
    stale = _post(
        client,
        "/planning/mcp",
        _rpc("tools/list"),
        session_id="00000000000000000000000000000000",
    )
    assert stale.status_code == 404

    fresh = _open_session(client, "planning")
    assert _tool_names(client, "planning", fresh) == set(tool_names("planning"))


@pytest.mark.parametrize("path", ["/ops/mcp", "/mcp", "/", "/planning", "/planning/sse"])
def test_a_path_that_is_no_job_endpoint_gives_404_even_with_the_token(
    client: TestClient, path: str
) -> None:
    assert _post(client, path, _rpc("tools/list")).status_code == 404


def test_the_health_route_answers_without_the_token_and_names_no_tool(client: TestClient) -> None:
    """The readiness probe of the pod calls the route, and the kubelet holds no token (#6066)."""
    response = client.get("/healthz")

    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_the_health_route_runs_no_tool_call(client: TestClient) -> None:
    assert _post(client, "/healthz", _rpc("tools/list")).status_code == 405


def test_the_app_serves_no_documentation_page(client: TestClient) -> None:
    assert [client.get(path).status_code for path in ("/docs", "/redoc", "/openapi.json")] == [
        404,
        404,
        404,
    ]


def test_the_verifier_accepts_only_the_exact_token() -> None:
    import asyncio

    verifier = BearerTokenVerifier(_TOKEN)
    accepted = asyncio.run(verifier.verify_token(_TOKEN))
    refused = [
        asyncio.run(verifier.verify_token(candidate))
        for candidate in ("", _TOKEN[:-1], _TOKEN.upper(), _TOKEN + " ", "x" * len(_TOKEN))
    ]
    assert (accepted is not None and accepted.client_id, refused) == (
        "mcp-gateway",
        [None] * 5,
    )


@pytest.mark.parametrize("token", ["", "   ", "short"])
def test_the_verifier_refuses_to_exist_without_a_usable_token(token: str) -> None:
    with pytest.raises(SecurityError, match="Refusing to start the streamable-http transport"):
        BearerTokenVerifier(token)


def test_the_remote_transport_refuses_to_start_without_a_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DEVOPS_CLI_MCP_TOKEN", raising=False)
    with pytest.raises(SecurityError) as refused:
        run_mcp_server(transport="streamable-http")
    assert str(refused.value) == ERRORS.mcp.token_required


def test_the_remote_transport_refuses_a_short_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", "short")
    with pytest.raises(SecurityError) as refused:
        run_mcp_server(transport="streamable-http")
    assert str(refused.value) == ERRORS.mcp.token_too_short.format(minimum=32)


def test_the_remote_transport_refuses_a_non_loopback_host_without_allow_remote(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", _TOKEN)
    with pytest.raises(SecurityError, match="Refusing to bind streamable HTTP transport"):
        run_mcp_server(transport="streamable-http", host="192.0.2.10")


def test_the_token_comes_from_the_mcp_token_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", f"  {_TOKEN}\n")
    assert resolve_token() == _TOKEN


def test_the_stop_grace_outlasts_each_tool_of_a_role_endpoint() -> None:
    """Deployment `mcp-server` waits `CONST_MCP_SERVER_STOP_GRACE_SECONDS` before Kubernetes kills
    the pod: first the preStop sleep, then the calls in flight, each up to its own timeout plus
    the stop of a timed-out child and its tree (#9765). The wait for a command slot counts
    against the timeout. A tool with no row of the exposure table is a tool of the server module;
    the test gives it `DEFAULT_MCP_TOOL_TIMEOUT_SECONDS`, the longest timeout that a tool of that
    module may use."""
    from devops_cli.ai.mcp.roles import named_job_tools
    from devops_cli.config.constants import (
        CONST_MCP_EXPOSURE_TABLE,
        CONST_MCP_SERVER_PRESTOP_SLEEP_SECONDS,
        CONST_MCP_SERVER_STOP_GRACE_SECONDS,
    )
    from devops_cli.config.defaults import (
        DEFAULT_CHILD_STOP_GRACE_SECONDS,
        DEFAULT_MCP_TOOL_TIMEOUT_SECONDS,
        DEFAULT_SHELL_STOP_GRACE_SECONDS,
    )

    table = {
        "_".join(path).replace("-", "_"): timeout for path, timeout, *_ in CONST_MCP_EXPOSURE_TABLE
    }
    longest = max(table.get(name, DEFAULT_MCP_TOOL_TIMEOUT_SECONDS) for name in named_job_tools())
    stop = (
        CONST_MCP_SERVER_PRESTOP_SLEEP_SECONDS
        + longest
        + DEFAULT_SHELL_STOP_GRACE_SECONDS
        + DEFAULT_CHILD_STOP_GRACE_SECONDS
    )
    assert CONST_MCP_SERVER_STOP_GRACE_SECONDS > stop


# The brain endpoint (#9693): one role, its own token, one named client.
_BRAIN_TOKEN = "brain-" + "b" * 40
_BRAIN_ENV = "DEVOPS_CLI_ROADMAP_BRAIN_TOKEN"
_BRAIN_TOOLS = {
    "brain_search",
    "brain_show",
    "brain_list",
    "brain_digest",
    "brain_add",
    "brain_update",
    "brain_feedback",
}


def _brain_tools(client: TestClient) -> list[dict[str, Any]]:
    """The tools that `/brain/mcp` lists. The endpoint is stateless, so the call opens no
    session."""
    response = _post(client, "/brain/mcp", _rpc("tools/list"), token=_BRAIN_TOKEN)
    assert response.status_code == 200, response.text
    tools: list[dict[str, Any]] = _sse_json(response)["result"]["tools"]
    return tools


@pytest.fixture
def brain_client() -> Iterator[TestClient]:
    with TestClient(build_http_app(_BRAIN_TOKEN, role="brain")) as test_client:
        yield test_client


def test_the_brain_role_serves_only_the_brain_path(brain_client: TestClient) -> None:
    """`/brain/mcp` lists the 7 brain tools, and the job paths and `/ops/mcp` give 404."""
    names = {tool["name"] for tool in _brain_tools(brain_client)}
    statuses = [
        _post(brain_client, f"/{role}/mcp", _rpc("tools/list"), token=_BRAIN_TOKEN).status_code
        for role in ("planning", "implementation", "review", "ops")
    ]
    assert (names, statuses) == (_BRAIN_TOOLS, [404, 404, 404, 404])


def test_a_server_with_no_role_serves_the_job_paths_and_not_the_brain_path(
    client: TestClient,
) -> None:
    """With no role option, the three job paths answer as before and `/brain/mcp` gives 404."""
    answers = [bool(_tool_names(client, role)) for role in ("planning", "implementation", "review")]
    refused = _post(client, "/brain/mcp", _rpc("tools/list")).status_code
    assert (answers, refused) == ([True, True, True], 404)


@pytest.mark.parametrize("token", [_TOKEN, None, "", _BRAIN_TOKEN[:-1], _BRAIN_TOKEN + "x"])
def test_the_brain_path_refuses_a_token_that_is_not_the_brain_token(
    brain_client: TestClient, caplog: pytest.LogCaptureFixture, token: str | None
) -> None:
    """The value of `mcp.token`, no token and a near miss get 401 before a tool runs."""
    body = _rpc("tools/call", {"name": "brain_search", "arguments": {"text": "x"}})
    with caplog.at_level(logging.INFO):
        response = _post(brain_client, "/brain/mcp", body, token=token)
    assert (response.status_code, [r for r in caplog.messages if "MCP tool call" in r]) == (401, [])


def test_the_brain_verifier_names_the_client_ws_1() -> None:
    """The brain verifier names the client of its token, and the job verifier keeps its name."""
    import asyncio

    brain = asyncio.run(
        BearerTokenVerifier(_BRAIN_TOKEN, client_id="ws-1").verify_token(_BRAIN_TOKEN)
    )
    job = asyncio.run(BearerTokenVerifier(_TOKEN).verify_token(_TOKEN))
    assert (brain is not None and brain.client_id, job is not None and job.client_id) == (
        "ws-1",
        "mcp-gateway",
    )


def test_the_brain_health_route_answers_with_no_token_and_no_store(
    brain_client: TestClient,
) -> None:
    """`/healthz` reads no store and no token."""
    response = brain_client.get("/healthz")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_the_brain_token_comes_from_the_brain_setting_and_not_from_mcp_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The brain role reads `roadmap.brain.token` only."""
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", _TOKEN)
    monkeypatch.setenv(_BRAIN_ENV, f"  {_BRAIN_TOKEN}\n")
    assert (resolve_token("brain"), resolve_token()) == (_BRAIN_TOKEN, _TOKEN)


def test_the_brain_role_refuses_to_start_with_no_brain_token_and_names_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A set `mcp.token` does not start the brain role, and the error names the brain setting."""
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", _TOKEN)
    monkeypatch.delenv(_BRAIN_ENV, raising=False)
    with pytest.raises(SecurityError, match=r"roadmap\.brain\.token"):
        run_mcp_server(transport="streamable-http", role="brain")


def test_the_brain_role_starts_with_a_token_of_32_characters_and_not_31(
    monkeypatch: pytest.MonkeyPatch, server_starter: Any
) -> None:
    """The minimum is 32 characters: 31 stops the start and opens no port; 32 starts."""
    monkeypatch.setenv(_BRAIN_ENV, "c" * 31)
    with pytest.raises(SecurityError, match=r"roadmap\.brain\.token"):
        run_mcp_server(transport="streamable-http", role="brain")
    assert server_starter.calls == []

    monkeypatch.setenv(_BRAIN_ENV, "c" * 32)
    run_mcp_server(transport="streamable-http", role="brain")
    assert len(server_starter.calls) == 1


def test_the_brain_endpoint_is_stateless(brain_client: TestClient) -> None:
    """A `tools/list` with no session answers, because the endpoint keeps no session."""
    assert len(_brain_tools(brain_client)) == 7


def test_no_brain_write_tool_takes_a_client(brain_client: TestClient) -> None:
    """A write tool has no parameter that names a client, so a call cannot act as `ws-2`."""
    writes = [t for t in _brain_tools(brain_client) if t["name"] in _BRAIN_WRITES]
    assert (
        len(writes),
        [t["name"] for t in writes if "client" in t["inputSchema"].get("properties", {})],
    ) == (3, [])


def test_no_brain_tool_takes_a_secret_or_a_url(brain_client: TestClient) -> None:
    """No parameter of the 7 tools is named `secret` or `url`, and no description asks for a
    credential."""
    tools = _brain_tools(brain_client)
    parameters = {
        (tool["name"], name, str(spec.get("description", "")).casefold())
        for tool in tools
        for name, spec in tool["inputSchema"].get("properties", {}).items()
    }
    assert [p for p in parameters if "secret" in p[1] or "url" in p[1]] == []
    # A `source` is a link that the store keeps as text and never fetches, so only a description
    # that asks for a credential is a defect.
    assert [
        p for p in parameters if any(w in p[2] for w in ("credential", "password", "token"))
    ] == []


_BRAIN_WRITES = frozenset({"brain_add", "brain_update", "brain_feedback"})


def _call_brain(
    client: TestClient,
    tool: str,
    arguments: dict[str, Any],
    contract: int | str | None = None,
) -> Any:
    """One stateless `tools/call` of `/brain/mcp`, with the contract header when `contract` is
    given."""
    headers = {"Authorization": f"Bearer {_BRAIN_TOKEN}", **_HEADERS}
    if contract is not None:
        headers["X-Brain-Contract"] = str(contract)
    body = _rpc("tools/call", {"name": tool, "arguments": arguments})
    return client.post("/brain/mcp", headers=headers, json=body)


def _tool_answer(response: Any) -> dict[str, Any]:
    """The JSON object that a tool call answered with, from the text of its first content."""
    result = _sse_json(response)["result"]
    assert not result.get("isError"), result
    answer: dict[str, Any] = json.loads(result["content"][0]["text"])
    return answer


@pytest.mark.usefixtures("mcp_dispatcher")
def test_each_brain_answer_holds_the_contract_and_the_highest_record_schema(
    brain_client: TestClient, mcp_dispatcher: Any
) -> None:
    """The answer of a tool holds an integer `contract` and an integer `max_schema`, and keeps
    the fields of the command."""
    from devops_cli.ai.mcp.brain_endpoint import BRAIN_CONTRACT
    from devops_cli.roadmap.brain_store import SCHEMA

    mcp_dispatcher.answer('{"results": []}', command=("brain", "search"))

    answer = _tool_answer(
        _call_brain(brain_client, "brain_search", {"text": "budget", "repo": "acme/widgets"})
    )

    assert (answer["contract"], answer["max_schema"], answer["results"]) == (
        BRAIN_CONTRACT,
        SCHEMA,
        [],
    )


def test_a_line_on_stderr_is_no_part_of_a_brain_answer(
    brain_client: TestClient, process_fake: ProcessFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A command that succeeds answers with its stdout alone, because the client parses it. The
    server logs the count of the other lines and no text of them (#11799)."""
    process_fake.answer(
        [sys.executable],
        ProcessAnswer(stdout='{"entries": []}\n', stderr="canary warning\n  canary line\n"),
    )

    answer = _tool_answer(_call_brain(brain_client, "brain_list", {"repo": "acme/widgets"}))

    assert (answer["entries"], "output" in answer) == ([], False)
    assert "Dispatch of devops brain list wrote 2 lines to stderr" in caplog.text
    assert "canary" not in caplog.text


def test_a_job_role_still_answers_with_both_streams(
    client: TestClient, brain_client: TestClient, process_fake: ProcessFake
) -> None:
    """A model reads the answer of a job role, so the line on stderr stays in it, also when a brain
    call ran before in the same process (#11799)."""
    process_fake.answer(
        [sys.executable], ProcessAnswer(stdout='{"records": []}\n', stderr="canary line\n")
    )
    arguments = {"text": "budget", "repo": "acme/widgets"}
    brain = _tool_answer(_call_brain(brain_client, "brain_search", arguments))

    response = _post(
        client,
        "/implementation/mcp",
        _rpc("tools/call", {"name": "brain_search", "arguments": arguments}),
        session_id=_open_session(client, "implementation"),
    )

    text = _sse_json(response)["result"]["content"][0]["text"]
    assert ("canary line" in text, "canary line" in json.dumps(brain)) == (True, False)


def test_a_brain_command_that_fails_answers_with_both_streams(
    brain_client: TestClient, process_fake: ProcessFake
) -> None:
    """The error of a command is on stderr, so the client gets it (#11799)."""
    process_fake.answer([sys.executable], ProcessAnswer(returncode=1, stderr="No such entry\n"))

    response = _call_brain(brain_client, "brain_show", {"entry_id": "e1", "repo": "acme/widgets"})

    result = _sse_json(response)["result"]
    assert (result["isError"], "No such entry" in result["content"][0]["text"]) == (True, True)


def test_an_mcp_client_accepts_the_answer_of_each_brain_tool(mcp_dispatcher: Any) -> None:
    """An MCP client checks an answer against the output schema that the tool declares. The answer of
    a brain tool is the JSON of its command with the contract, so no brain tool declares the
    `{"result": text}` of the stdio tool (#9694)."""
    import asyncio

    from fastmcp import Client

    from devops_cli.ai.mcp.remote import build_role_server

    mcp_dispatcher.answer('{"records": []}', command=("brain", "search"))
    server = build_role_server("brain")

    async def call() -> tuple[dict[str, Any], list[str]]:
        async with Client(server) as client:
            answer = await client.call_tool("brain_search", {"text": "x", "repo": "acme/widgets"})
            tools = await client.list_tools()
        return answer.structured_content, [t.name for t in tools if t.output_schema is not None]

    answer, declared = asyncio.run(call())

    assert (answer["records"], answer["contract"], declared) == ([], 1, [])


def test_only_the_brain_role_answers_with_more_than_4000_characters(
    client: TestClient, brain_client: TestClient, mcp_dispatcher: Any
) -> None:
    """The brain role gives a client the whole answer. After that call, each job role, also for a
    call with the contract header of the brain, and the stdio server still give at most 4,000
    characters, because a model reads their answer (#11720)."""
    import asyncio

    from devops_cli.ai.mcp.roles import JOB_ROLES
    from tests.support.mcp_client import call_tool

    records = [{"id": f"item:{number}", "text": "x" * 80} for number in range(100)]
    printed = json.dumps({"records": records, "tier": "shared"})
    mcp_dispatcher.answer(printed, command=("brain", "search"))
    arguments = {"text": "budget", "repo": "acme/widgets"}

    whole = _tool_answer(_call_brain(brain_client, "brain_search", arguments))
    bounded = [asyncio.run(call_tool("brain_search", arguments))[1]]
    for role in JOB_ROLES:
        headers = {
            **_HEADERS,
            "Authorization": f"Bearer {_TOKEN}",
            "Mcp-Session-Id": _open_session(client, role),
            "X-Brain-Contract": "1",
        }
        body = _rpc("tools/call", {"name": "brain_search", "arguments": arguments})
        answer = client.post(f"/{role}/mcp", headers=headers, json=body)
        bounded.append(_sse_json(answer)["result"]["content"][0]["text"])

    assert whole["records"] == records
    assert [len(text) <= 4000 for text in bounded] == [True] * (1 + len(JOB_ROLES))
    assert all(json.loads(text)["_meta"]["dropped"] > 0 for text in bounded)


@pytest.mark.usefixtures("mcp_dispatcher")
def test_the_previous_contract_passes_and_an_older_one_gets_the_upgrade_message(
    brain_client: TestClient, mcp_dispatcher: Any
) -> None:
    """The server accepts the current and the previous contract, and refuses the one before."""
    from devops_cli.ai.mcp.brain_endpoint import BRAIN_CONTRACT

    mcp_dispatcher.answer('{"results": []}', command=("brain", "search"))
    arguments = {"text": "budget", "repo": "acme/widgets"}

    current = _call_brain(brain_client, "brain_search", arguments, BRAIN_CONTRACT)
    previous = _call_brain(brain_client, "brain_search", arguments, BRAIN_CONTRACT - 1)
    older = _call_brain(brain_client, "brain_search", arguments, BRAIN_CONTRACT - 2)

    refused = _sse_json(older)["result"]
    assert (_tool_answer(current)["contract"], _tool_answer(previous)["contract"]) == (
        BRAIN_CONTRACT,
        BRAIN_CONTRACT,
    )
    assert (refused["isError"], "upgrade" in refused["content"][0]["text"].casefold()) == (
        True,
        True,
    )


@pytest.mark.usefixtures("mcp_dispatcher")
def test_a_contract_header_that_is_no_integer_gets_the_upgrade_message(
    brain_client: TestClient, mcp_dispatcher: Any
) -> None:
    """A malformed contract header is refused. It is not read as the previous contract."""
    mcp_dispatcher.answer('{"results": []}', command=("brain", "search"))

    refused = _sse_json(
        _call_brain(brain_client, "brain_search", {"text": "budget", "repo": "acme/widgets"}, "abc")
    )["result"]

    assert (refused["isError"], "upgrade" in refused["content"][0]["text"].casefold()) == (
        True,
        True,
    )


@pytest.mark.usefixtures("mcp_dispatcher")
def test_a_brain_call_is_logged_with_tool_client_outcome_and_no_text(
    brain_client: TestClient, mcp_dispatcher: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """The log names the role, the tool, the client `ws-1`, the outcome and the duration, and
    holds no argument value and no entry text."""
    mcp_dispatcher.answer('{"answer": "pending"}', command=("brain", "add"))
    with caplog.at_level(logging.INFO):
        _call_brain(
            brain_client,
            "brain_add",
            {"title": "canary-title", "body": "canary-body", "repo": "acme/widgets"},
        )

    lines = [r for r in caplog.messages if "MCP tool call" in r]
    assert len(lines) == 1
    assert lines[0].startswith("MCP tool call: role=brain tool=brain_add client=ws-1 outcome=ok ")
    assert "duration=" in lines[0]
    assert "canary" not in caplog.text


@pytest.mark.usefixtures("mcp_dispatcher")
def test_a_brain_call_leaves_no_argument_and_no_entry_text_in_a_span(
    brain_client: TestClient, mcp_dispatcher: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A span of the call names the tool, the client and the outcome, and holds no canary."""
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: provider)
    monkeypatch.setattr(trace, "get_tracer", provider.get_tracer)
    mcp_dispatcher.answer('{"answer": "pending"}', command=("brain", "add"))

    _call_brain(
        brain_client,
        "brain_add",
        {"title": "canary-title", "body": "canary-body", "repo": "acme/widgets"},
    )

    spans = exporter.get_finished_spans()
    attributes = {
        key: str(value) for span in spans for key, value in (span.attributes or {}).items()
    }
    assert "canary" not in json.dumps([s.to_json() for s in spans])
    assert (attributes.get("brain.client"), attributes.get("brain.outcome")) == ("ws-1", "ok")


def test_the_brain_app_runs_the_state_loop_and_a_job_app_does_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The lifespan of the brain app starts the state loop once and stops it at shutdown. The job
    roles start none."""
    from devops_cli.roadmap import brain_state_metrics

    events: list[str] = []

    async def loop(*args: Any, **kwargs: Any) -> None:
        import asyncio

        events.append("start")
        try:
            await asyncio.Event().wait()
        finally:
            events.append("stop")

    monkeypatch.setattr(brain_state_metrics, "state_loop", loop)

    with TestClient(build_http_app(_TOKEN)):
        pass
    assert events == []
    with TestClient(build_http_app(_BRAIN_TOKEN, role="brain")):
        pass
    assert events == ["start", "stop"]


@pytest.mark.parametrize(
    ("answer", "outcome"),
    [
        ('{"results": []}', "ok"),
        ('{"results": [], "unavailable": ["docs"]}', "degraded"),
        ('{"results": [], "unavailable": ["docs"], "tier": "unavailable"}', "unavailable"),
    ],
)
def test_each_brain_call_counts_its_tool_and_outcome_and_its_duration(
    brain_client: TestClient,
    mcp_dispatcher: Any,
    monkeypatch: pytest.MonkeyPatch,
    answer: str,
    outcome: str,
) -> None:
    """A search with a missing tier is `degraded`, and one with no tier is `unavailable`."""
    from devops_cli.ai.mcp import brain_endpoint

    sent: list[tuple[str, float, dict[str, Any]]] = []
    monkeypatch.setattr(
        brain_endpoint,
        "emit",
        lambda instrument, value, attributes=None: sent.append(
            (instrument.name, value, dict(attributes or {}))
        ),
    )
    mcp_dispatcher.answer(answer, command=("brain", "search"))

    _call_brain(brain_client, "brain_search", {"text": "x", "repo": "acme/widgets"})

    counted = [s for s in sent if s[0] == "devops_cli_brain_mcp_requests_total"]
    timed = [s for s in sent if s[0] == "devops_cli_brain_mcp_request_duration_seconds"]
    assert [(c[1], c[2]) for c in counted] == [(1, {"tool": "brain_search", "outcome": outcome})]
    assert [t[2] for t in timed] == [{"tool": "brain_search"}]


def test_a_refused_contract_is_counted_as_refused(
    brain_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The outcome `refused` is the one of a call that the contract check turned away."""
    from devops_cli.ai.mcp import brain_endpoint

    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(
        brain_endpoint,
        "emit",
        lambda instrument, value, attributes=None: sent.append(dict(attributes or {})),
    )

    _call_brain(brain_client, "brain_search", {"text": "x", "repo": "acme/widgets"}, -5)

    assert {"tool": "brain_search", "outcome": "refused"} in sent
