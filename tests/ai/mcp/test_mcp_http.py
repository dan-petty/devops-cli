"""The streamable HTTP transport of the MCP server: one endpoint for each job role, behind a
bearer token (#3219). The app runs in process, and no test opens a socket."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from devops_cli.ai.mcp.remote import BearerTokenVerifier, build_http_app, resolve_token
from devops_cli.ai.mcp.server import run_mcp_server
from devops_cli.exceptions import SecurityError
from devops_cli.lang import ERRORS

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
    assert (len(planning), len(implementation), len(review)) == (28, 16, 17)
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
    25 planning tools (#9787)."""
    first = _open_session(client, "planning")
    second = _open_session(client, "planning")

    assert first != second
    assert len(_tool_names(client, "planning", first)) == 28
    assert len(_tool_names(client, "planning", second)) == 28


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
    assert len(_sse_json(list_response)["result"]["tools"]) == 28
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
    assert len(_tool_names(client, "planning", fresh)) == 28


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
