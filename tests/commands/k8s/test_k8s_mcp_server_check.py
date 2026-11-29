"""Tests for `devops k8s mcp-server-check` and `mcp-server` cluster settings (#7348)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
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

    def __init__(self, *, allow_delete_pods: bool = False) -> None:
        self.allow_delete_pods = allow_delete_pods
        self.requests: list[Any] = []

    def create_subject_access_review(self, body: Any) -> _FakeReviewResponse:
        self.requests.append(body)
        return _FakeReviewResponse(status=_FakeReviewStatus(allowed=self.allow_delete_pods))


def _patch_probe_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    responses: dict[str, str],
    *,
    allow_delete_pods: bool = False,
) -> tuple[list[str], _FakeAuthClient]:
    """Patch cluster check seams inside `devops_cli.commands.k8s.mcp_server_check`."""
    from devops_cli.commands.k8s import mcp_server_check as cmd_mod

    called: list[str] = []
    auth_client = _FakeAuthClient(allow_delete_pods=allow_delete_pods)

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
    """All four planning tools return data and delete pods is denied -> exits 0 with one line each."""
    called, auth = _patch_probe_dependencies(
        monkeypatch,
        {
            "k8s_status": "Nodes: 3 Ready",
            "k8s_pods": "roadmap-service-1  Running",
            "argo_cd_applications_list": "devops  Synced  Healthy",
            "grafana_dashboards_list": "devops-cli-telemetry",
        },
        allow_delete_pods=False,
    )

    res = cli("k8s", "mcp-server-check")

    assert res.exit_code == 0, res.output
    assert called == [
        "k8s_status",
        "k8s_pods",
        "argo_cd_applications_list",
        "grafana_dashboards_list",
    ]
    for tool in called:
        assert tool in res.output
    assert len(auth.requests) == 1


def test_mcp_server_check_fails_on_settings_error_naming_tool_and_error(
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A settings error on `grafana_dashboards_list` exits non-zero and prints tool + error."""
    error_text = "Grafana URL not configured. Run: devops config set grafana.url <url>"
    _patch_probe_dependencies(
        monkeypatch,
        {
            "k8s_status": "Nodes: 3 Ready",
            "k8s_pods": "roadmap-service-1  Running",
            "argo_cd_applications_list": "devops  Synced  Healthy",
            "grafana_dashboards_list": error_text,
        },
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
        {
            "k8s_status": "Nodes: 3 Ready",
            "k8s_pods": "roadmap-service-1  Running",
            "argo_cd_applications_list": "devops  Synced  Healthy",
            "grafana_dashboards_list": "devops-cli-telemetry",
        },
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
        {
            "k8s_status": 'Forbidden: cannot list resource "nodes"',
            "k8s_pods": "roadmap-service-1  Running",
            "argo_cd_applications_list": "devops  Synced  Healthy",
            "grafana_dashboards_list": "devops-cli-telemetry",
        },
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


def test_mcp_server_secrets_and_manifest_registration() -> None:
    """Cluster secrets and devops stack manifests include mcp-server tokens, SA, and ClusterRole."""
    from devops_cli.commands.k8s.stack_lifecycle import PRODUCT_MANIFESTS_BY_STACK
    from devops_cli.k8s.cluster_secrets import CLUSTER_SECRETS

    server_secret = next(s for s in CLUSTER_SECRETS if s.ref == "devops/mcp-server")
    keys = {e.key: e.required for e in server_secret.entries}
    assert keys["DEVOPS_CLI_MCP_TOKEN"] is True
    assert keys["DEVOPS_CLI_ARGOCD_TOKEN"] is False
    assert keys["DEVOPS_CLI_GRAFANA_TOKEN"] is False

    devops_manifests = PRODUCT_MANIFESTS_BY_STACK["devops"]
    assert Path("mcp-server", "serviceaccount.yaml") in devops_manifests
    assert Path("mcp-server", "clusterrole.yaml") in devops_manifests
    assert devops_manifests.index(
        Path("mcp-server", "serviceaccount.yaml")
    ) < devops_manifests.index(Path("mcp-server", "deployment.yaml"))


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
    assert caller("k8s_pods") == "k8s_pods:{'namespace': 'default'}"
