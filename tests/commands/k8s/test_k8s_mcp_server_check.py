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
    """Secret devops/mcp-server takes its Argo CD token from `argocd.mcp_token` (#9750).

    The token of the read-only Argo CD account `mcp-server`, never `argocd.token`: that is the
    admin session of the person who runs the push, and each client of /planning/mcp acts with it.
    """
    from devops_cli.k8s.cluster_secrets import CLUSTER_SECRETS

    server_secret = next(s for s in CLUSTER_SECRETS if s.ref == "devops/mcp-server")
    assert {e.key: (e.source.label, e.required) for e in server_secret.entries} == {
        "DEVOPS_CLI_MCP_TOKEN": ("keyring mcp_token", True),
        "DEVOPS_CLI_ARGOCD_TOKEN": ("keyring argocd_mcp_token", False),
        "DEVOPS_CLI_GRAFANA_TOKEN": ("keyring grafana_token", False),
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
