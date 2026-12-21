"""Tests for `devops k8s mcp-server-check` and `mcp-server` cluster settings (#7348)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest


@dataclass
class _FakeReviewStatus:
    allowed: bool


@dataclass
class _FakeReviewResponse:
    status: _FakeReviewStatus


class _FakeAuthClient:
    """Fake Kubernetes AuthorizationV1Api client answering SubjectAccessReview checks."""

    def __init__(self, *, allow_delete_pods: bool = False, allow_pod_logs: bool = True) -> None:
        self.allow_delete_pods = allow_delete_pods
        self.allow_pod_logs = allow_pod_logs
        self.requests: list[Any] = []

    def create_subject_access_review(self, body: Any) -> _FakeReviewResponse:
        self.requests.append(body)
        attributes = body.spec.resource_attributes
        allowed = self.allow_pod_logs if attributes.subresource == "log" else self.allow_delete_pods
        return _FakeReviewResponse(status=_FakeReviewStatus(allowed=allowed))


def _review_fields(body: Any) -> tuple[str, str, str, str, str | None]:
    """The user and resource attributes of one SubjectAccessReview request."""
    attributes = body.spec.resource_attributes
    return (
        body.spec.user,
        attributes.namespace,
        attributes.verb,
        attributes.resource,
        attributes.subresource,
    )


# A reply with data from each tool that the check calls.
_DATA = {
    "k8s_status": "Nodes: 3 Ready",
    "k8s_pods": "roadmap-service-1  Running",
    "argo_cd_applications_list": "devops  Synced  Healthy",
    "grafana_dashboards_list": "devops-cli-telemetry",
    "prometheus_query": "{} 1",
}


def _patch_probe_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    responses: dict[str, str],
    *,
    allow_delete_pods: bool = False,
    allow_pod_logs: bool = True,
) -> tuple[list[str], _FakeAuthClient]:
    """Patch cluster check seams inside `devops_cli.commands.k8s.mcp_server_check`."""
    from devops_cli.commands.k8s import mcp_server_check as cmd_mod

    called: list[str] = []
    auth_client = _FakeAuthClient(
        allow_delete_pods=allow_delete_pods, allow_pod_logs=allow_pod_logs
    )

    def fake_call_tool(tool_name: str) -> str:
        called.append(tool_name)
        return responses[tool_name]

    monkeypatch.setattr(cmd_mod, "_call_mcp_tool_session", lambda _ctx: fake_call_tool)
    monkeypatch.setattr(cmd_mod, "_authorization_client", lambda _ctx: auth_client)
    return called, auth_client


def test_mcp_server_check_passes_when_all_tools_return_data_and_delete_denied(
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """All five planning tools return data, delete pods is denied and pod logs are readable."""
    called, auth = _patch_probe_dependencies(monkeypatch, _DATA, allow_delete_pods=False)

    res = cli("k8s", "mcp-server-check")

    assert res.exit_code == 0, res.output
    assert called == [
        "k8s_status",
        "k8s_pods",
        "argo_cd_applications_list",
        "grafana_dashboards_list",
        "prometheus_query",
    ]
    for tool in called:
        assert tool in res.output
    assert [_review_fields(body) for body in auth.requests] == [
        ("system:serviceaccount:devops:mcp-server", "devops", "delete", "pods", None),
        ("system:serviceaccount:devops:mcp-server", "devops", "get", "pods", "log"),
    ]


def test_mcp_server_check_fails_when_service_account_cannot_read_pod_logs(
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The tool `k8s_logs` needs `get` on `pods/log`: a denied review fails and names it."""
    _patch_probe_dependencies(monkeypatch, _DATA, allow_pod_logs=False)

    res = cli("k8s", "mcp-server-check")

    assert res.exit_code == 1
    assert (
        "ServiceAccount system:serviceaccount:devops:mcp-server cannot get pods/log in namespace "
        "'devops', so the tool k8s_logs gets HTTP 403."
    ) in " ".join(res.output.split())


def test_mcp_server_check_fails_on_settings_error_naming_tool_and_error(
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A settings error on `grafana_dashboards_list` exits non-zero and prints tool + error."""
    error_text = "Grafana URL not configured. Run: devops config set grafana.url <url>"
    _patch_probe_dependencies(
        monkeypatch,
        {**_DATA, "grafana_dashboards_list": error_text},
    )

    res = cli("k8s", "mcp-server-check")

    assert res.exit_code != 0
    assert "grafana_dashboards_list" in res.output
    assert error_text in res.output


def test_mcp_server_check_fails_when_service_account_can_delete_pods(
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An authorization client allowing `delete` on `pods` fails and prints `delete` and `pods`."""
    _patch_probe_dependencies(
        monkeypatch,
        _DATA,
        allow_delete_pods=True,
    )

    res = cli("k8s", "mcp-server-check")

    assert res.exit_code != 0
    assert "delete" in res.output
    assert "pods" in res.output


def test_mcp_server_check_fails_and_names_verb_and_resource_on_forbidden(
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Forbidden error names both the denied verb and resource in output."""
    _patch_probe_dependencies(
        monkeypatch,
        {**_DATA, "k8s_status": 'Forbidden: cannot list resource "nodes"'},
    )

    res = cli("k8s", "mcp-server-check")

    assert res.exit_code != 0
    assert "list" in res.output
    assert "nodes" in res.output


def test_mcp_server_check_dry_run_exits_zero(cli: Callable[..., Any]) -> None:
    """`devops k8s mcp-server-check --dry-run` plans its checks and exits 0."""
    res = cli("k8s", "mcp-server-check", "--dry-run")
    assert res.exit_code == 0, res.output
    assert "mcp-server" in res.output
    assert (
        "SubjectAccessReview (system:serviceaccount:devops:mcp-server get pods/log in devops)"
    ) in " ".join(res.output.split())


def test_mcp_server_secrets_and_manifest_registration() -> None:
    """Secret devops/mcp-server takes its Argo CD and Grafana tokens from MCP credentials (#9750).

    Never `argocd.token` or `grafana.token`: those give the admin access of the person who runs
    the push, and each client of /planning/mcp acts with the tokens of the pod.
    """
    from devops_cli.k8s.cluster_secrets import CLUSTER_SECRETS

    server_secret = next(s for s in CLUSTER_SECRETS if s.ref == "devops/mcp-server")
    assert {e.key: (e.source.label, e.required) for e in server_secret.entries} == {
        "DEVOPS_CLI_MCP_TOKEN": ("keyring mcp_token", True),
        "DEVOPS_CLI_ARGOCD_TOKEN": ("keyring argocd_mcp_token", False),
        "DEVOPS_CLI_GRAFANA_TOKEN": ("keyring grafana_mcp_token", False),
    }


def test_mcp_server_check_live_session_and_error_edges(
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover missing token, tool exceptions, multi-line details, and live transport wiring."""
    from contextlib import contextmanager
    from types import SimpleNamespace

    from devops_cli.commands.k8s import mcp_server_check as cmd_mod
    from devops_cli.k8s import mcp_server_check as core_mod

    monkeypatch.setattr(cmd_mod, "get_mcp_token", lambda _s: None)
    res_no_token = cli("k8s", "mcp-server-check")
    assert (res_no_token.exit_code, "mcp.token" in res_no_token.output) == (1, True)

    def flaky_call(tool_name: str) -> str:
        if tool_name == "k8s_status":
            raise RuntimeError("boom")
        return "line one\nError: second line"

    monkeypatch.setattr(cmd_mod, "_call_mcp_tool_session", lambda _ctx: flaky_call)
    monkeypatch.setattr(cmd_mod, "_authorization_client", lambda _ctx: _FakeAuthClient())
    res_err = cli("k8s", "mcp-server-check")
    assert (res_err.exit_code, "boom" in res_err.output, "second line" in res_err.output) == (
        1,
        True,
        True,
    )

    @contextmanager
    def fake_forward(**_kwargs: Any) -> Any:
        yield "http://127.0.0.1:18001"

    class _FakeClient:
        def __init__(self, transport: Any, *, timeout: float | None = None) -> None:
            self.transport = transport
            self.timeout = timeout

        async def __aenter__(self) -> _FakeClient:
            return self

        async def __aexit__(self, *_args: Any) -> None:
            return None

        async def call_tool(
            self, name: str, args: dict[str, Any], *, raise_on_error: bool = False
        ) -> Any:
            return SimpleNamespace(
                content=[SimpleNamespace(text=f"{name}:{args}")],
                is_error=False,
            )

    monkeypatch.setattr(core_mod, "forward_service", fake_forward)
    import fastmcp
    import fastmcp.client.transports as transports

    monkeypatch.setattr(fastmcp, "Client", _FakeClient)
    monkeypatch.setattr(transports, "StreamableHttpTransport", lambda **kw: kw)
    caller = core_mod.open_planning_tool_caller(
        local_port=18001, token="t" * 32, context=None, timeout_seconds=5.0
    )
    assert (caller("k8s_pods"), caller("prometheus_query")) == (
        "k8s_pods:{'namespace': 'default'}",
        "prometheus_query:{'expr': 'vector(1)'}",
    )


_BRAIN_TOOLS = [
    "brain_search",
    "brain_show",
    "brain_list",
    "brain_digest",
    "brain_add",
    "brain_update",
    "brain_feedback",
]
_BRAIN_TOKEN = "brain-" + "b" * 40


def _patch_brain_session(monkeypatch: pytest.MonkeyPatch, listed: list[str]) -> dict[str, Any]:
    """Fake the port-forward and the MCP client of the brain target, and record what they get."""
    from contextlib import contextmanager
    from types import SimpleNamespace

    from devops_cli.commands.k8s import mcp_server_check as cmd_mod
    from devops_cli.k8s import mcp_server_check as core_mod

    seen: dict[str, Any] = {}

    @contextmanager
    def fake_forward(**kwargs: Any) -> Any:
        seen["forward"] = kwargs
        yield "http://127.0.0.1:18001"

    class _FakeClient:
        def __init__(self, transport: Any, *, timeout: float | None = None) -> None:
            seen["transport"] = transport
            seen["timeout"] = timeout

        async def __aenter__(self) -> _FakeClient:
            return self

        async def __aexit__(self, *_args: Any) -> None:
            return None

        async def list_tools(self) -> list[Any]:
            return [SimpleNamespace(name=name) for name in listed]

    import fastmcp
    import fastmcp.client.transports as transports

    monkeypatch.setattr(core_mod, "forward_service", fake_forward)
    monkeypatch.setattr(fastmcp, "Client", _FakeClient)
    monkeypatch.setattr(transports, "StreamableHttpTransport", lambda **kw: kw)
    monkeypatch.setattr(cmd_mod, "get_roadmap_brain_token", lambda _s: _BRAIN_TOKEN)
    return seen


def test_the_brain_target_forwards_to_brain_mcp_and_passes_with_the_seven_tools(
    cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check forwards to Service `brain-mcp` port 8001, sends the brain token to `/brain/mcp`
    and passes when the 7 brain tools are listed."""
    seen = _patch_brain_session(monkeypatch, _BRAIN_TOOLS)

    res = cli("k8s", "mcp-server-check", "--target", "brain")

    forward = seen["forward"]
    assert res.exit_code == 0, res.output
    assert (forward["service"], forward["remote_port"]) == ("brain-mcp", 8001)
    assert seen["transport"]["url"] == "http://127.0.0.1:18001/brain/mcp"
    assert seen["transport"]["headers"] == {"Authorization": f"Bearer {_BRAIN_TOKEN}"}
    assert _BRAIN_TOKEN not in res.output


def test_the_brain_target_fails_and_names_the_missing_tool(
    cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A listing of 6 of the 7 tools fails the check and names the tool that is missing."""
    _patch_brain_session(monkeypatch, [n for n in _BRAIN_TOOLS if n != "brain_feedback"])

    res = cli("k8s", "mcp-server-check", "--target", "brain")

    assert (res.exit_code, "brain_feedback" in res.output) == (1, True)


def test_the_brain_target_needs_the_brain_token_and_names_it(
    cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no `roadmap.brain.token` the check stops and names the setting, not `mcp.token`."""
    from devops_cli.commands.k8s import mcp_server_check as cmd_mod

    monkeypatch.setattr(cmd_mod, "get_roadmap_brain_token", lambda _s: None)

    res = cli("k8s", "mcp-server-check", "--target", "brain")

    assert (res.exit_code, "roadmap.brain.token" in res.output) == (1, True)


def test_the_brain_target_dry_run_plans_the_forward_and_the_listing(
    cli: Callable[..., Any],
) -> None:
    """`--dry-run` names Service `brain-mcp` and the path `/brain/mcp`, and sends nothing."""
    res = cli("k8s", "mcp-server-check", "--target", "brain", "--dry-run")

    output = " ".join(res.output.split())
    assert (res.exit_code, "svc/brain-mcp" in output, "/brain/mcp" in output) == (0, True, True)


def test_the_check_timeout_is_longer_than_the_server_budget() -> None:
    """The client waits longer than the server may take, so a slow answer is the server's answer
    and not a timeout of the client."""
    from devops_cli.config.defaults import DEFAULT_MCP_SERVER_CHECK_TIMEOUT_SECONDS
    from devops_cli.config.settings import load_settings

    assert (
        DEFAULT_MCP_SERVER_CHECK_TIMEOUT_SECONDS
        > load_settings().roadmap.brain.server_budget_seconds
    )


def test_an_unknown_target_is_a_usage_error(cli: Callable[..., Any]) -> None:
    """A target other than `planning` and `brain` exits with code 2."""
    assert cli("k8s", "mcp-server-check", "--target", "ops").exit_code == 2
