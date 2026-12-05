"""Verify single-route HTTP API command names match route nouns and verbs per ADR 0037 (#5230)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from devops_cli.ai.ai_plans import plan_ai_gateway_model_info
from devops_cli.argo.argo_plans import (
    plan_argocd_apps_list,
    plan_argocd_apps_status,
    plan_argocd_apps_sync,
)
from devops_cli.cloudflare.cloudflare_plans import (
    plan_cloudflare_access_policies,
    plan_cloudflare_access_status,
    plan_cloudflare_dns_list,
    plan_cloudflare_tunnel_routes,
)
from devops_cli.core.command_resolver import resolve_devops_argv
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.grafana.grafana_plans import (
    plan_grafana_alerts,
    plan_grafana_dashboards_export,
    plan_grafana_datasources,
)
from devops_cli.prometheus.prometheus_plans import (
    plan_prometheus_rules,
    plan_prometheus_targets,
)
from devops_cli.security.vault_plans import plan_vault_status

Cli = Callable[..., Any]

_API_PREFIX_SEGMENTS = frozenset({"api", "client", "v1", "v2", "v3", "v4"})
_ID_LOCATOR_SEGMENTS = frozenset({"uid"})
_SINGLETON_RESOURCES = frozenset({"configurations"})
_NOUN_ONLY_GET_RESOURCES = frozenset({"health"})
_COLLECTION_VERBS = {
    "GET": "list",
    "POST": "create",
}
_ITEM_VERBS = {
    "GET": "get",
    "PUT": "update",
    "PATCH": "update",
    "DELETE": "delete",
}


@dataclass(frozen=True)
class CoveredApiCommand:
    """One covered single-route HTTP API command and its dry-run plan producer."""

    group: tuple[str, ...]
    cli_path: tuple[str, ...]
    dry_run_argv: tuple[str, ...]
    plan_factory: Callable[[], list[PlannedRequest]]
    sample_ids: frozenset[str]
    expected_path: str | None = None


def _derive_resource_and_verb(
    method: str,
    target: str,
    sample_ids: frozenset[str] = frozenset({"demo", "<name>"}),
) -> tuple[str, str]:
    raw_segments = [seg for seg in urlsplit(target).path.split("/") if seg]
    while raw_segments and raw_segments[0] in _API_PREFIX_SEGMENTS:
        raw_segments.pop(0)
    if not raw_segments:
        raise AssertionError(f"Route target has no resource segments: {target!r}")

    upper_method = method.upper()
    last = raw_segments[-1]
    is_placeholder = last in sample_ids or (last.startswith("<") and last.endswith(">"))
    if is_placeholder:
        if len(raw_segments) < 2:
            raise AssertionError(f"Item route missing resource segment: {target!r}")
        resource_idx = (
            -3 if len(raw_segments) >= 3 and raw_segments[-2] in _ID_LOCATOR_SEGMENTS else -2
        )
        resource = raw_segments[resource_idx].replace("_", "-")
        verb = _ITEM_VERBS[upper_method]
        return resource, verb

    if len(raw_segments) >= 3 and upper_method != "GET":
        parent = raw_segments[-2]
        if parent in sample_ids or (parent.startswith("<") and parent.endswith(">")):
            resource = raw_segments[-3].replace("_", "-")
            verb = last.replace("_", "-")
            return resource, verb

    resource = last.replace("_", "-")
    if upper_method == "GET" and resource in _NOUN_ONLY_GET_RESOURCES:
        return resource, ""
    verb = (
        "get"
        if upper_method == "GET" and resource in _SINGLETON_RESOURCES
        else _COLLECTION_VERBS[upper_method]
    )
    return resource, verb


def expected_command_path(
    group: tuple[str, ...],
    method: str,
    target: str,
    sample_ids: frozenset[str] = frozenset({"demo", "<name>"}),
) -> str:
    """Derive the expected `devops <group> <resource> <verb>` path from one API route."""
    resource, verb = _derive_resource_and_verb(method, target, sample_ids)
    suffix = (resource, verb) if verb else (resource,)
    return "devops " + " ".join((*group, *suffix))


def check_api_command_name(
    group: tuple[str, ...],
    cli_path: tuple[str, ...],
    method: str,
    target: str,
    sample_ids: frozenset[str] = frozenset({"demo", "<name>"}),
    expected_path: str | None = None,
) -> str | None:
    """Return a mismatch diagnostic when `cli_path` disagrees with its route-derived path."""
    actual = "devops " + " ".join(cli_path)
    expected = expected_path or expected_command_path(group, method, target, sample_ids)
    if actual != expected:
        return f"API command '{actual}' does not match route '{method} {target}' (expected '{expected}')"
    return None


def _last_non_session_request(requests: list[PlannedRequest]) -> PlannedRequest:
    non_session = [req for req in requests if not req.target.endswith("/api/v1/session")]
    assert non_session, f"Plan contains no non-session request: {requests!r}"
    return non_session[-1]


COVERED_API_COMMANDS: tuple[CoveredApiCommand, ...] = (
    CoveredApiCommand(
        group=("ai", "gateway"),
        cli_path=("ai", "gateway", "model", "info"),
        dry_run_argv=("ai", "gateway", "model", "info", "--dry-run"),
        plan_factory=lambda: plan_ai_gateway_model_info("https://gateway.example.com"),
        sample_ids=frozenset({"demo"}),
        expected_path="devops ai gateway model info",
    ),
    CoveredApiCommand(
        group=("argo", "cd"),
        cli_path=("argo", "cd", "applications", "list"),
        dry_run_argv=("argo", "cd", "applications", "list", "--dry-run"),
        plan_factory=plan_argocd_apps_list,
        sample_ids=frozenset({"demo"}),
    ),
    CoveredApiCommand(
        group=("ai", "gateway"),
        cli_path=("ai", "gateway", "model", "info"),
        dry_run_argv=("ai", "gateway", "model", "info", "--dry-run"),
        plan_factory=lambda: plan_ai_gateway_model_info("https://gateway.example.com"),
        sample_ids=frozenset({"demo"}),
        expected_path="devops ai gateway model info",
    ),
    CoveredApiCommand(
        group=("argo", "cd"),
        cli_path=("argo", "cd", "applications", "get"),
        dry_run_argv=("argo", "cd", "applications", "get", "demo", "--dry-run"),
        plan_factory=lambda: plan_argocd_apps_status("demo"),
        sample_ids=frozenset({"demo"}),
    ),
    CoveredApiCommand(
        group=("ai", "gateway"),
        cli_path=("ai", "gateway", "model", "info"),
        dry_run_argv=("ai", "gateway", "model", "info", "--dry-run"),
        plan_factory=lambda: plan_ai_gateway_model_info("https://gateway.example.com"),
        sample_ids=frozenset({"demo"}),
        expected_path="devops ai gateway model info",
    ),
    CoveredApiCommand(
        group=("argo", "cd"),
        cli_path=("argo", "cd", "applications", "sync"),
        dry_run_argv=(
            "argo",
            "cd",
            "applications",
            "sync",
            "demo",
            "--prune",
            "--force",
            "--dry-run",
        ),
        plan_factory=lambda: plan_argocd_apps_sync("demo", prune=True, force=True),
        sample_ids=frozenset({"demo"}),
    ),
    CoveredApiCommand(
        group=("grafana",),
        cli_path=("grafana", "alert-rules", "list"),
        dry_run_argv=("grafana", "alert-rules", "list", "--dry-run"),
        plan_factory=lambda: plan_grafana_alerts("https://grafana.example.com"),
        sample_ids=frozenset({"demo"}),
    ),
    CoveredApiCommand(
        group=("grafana",),
        cli_path=("grafana", "dashboards", "get"),
        dry_run_argv=("grafana", "dashboards", "get", "demo", "--dry-run"),
        plan_factory=lambda: plan_grafana_dashboards_export("https://grafana.example.com", "demo"),
        sample_ids=frozenset({"demo"}),
    ),
    CoveredApiCommand(
        group=("grafana",),
        cli_path=("grafana", "datasources", "list"),
        dry_run_argv=("grafana", "datasources", "list", "--dry-run"),
        plan_factory=lambda: plan_grafana_datasources("https://grafana.example.com"),
        sample_ids=frozenset({"demo"}),
    ),
    CoveredApiCommand(
        group=("prometheus",),
        cli_path=("prometheus", "rules", "list"),
        dry_run_argv=("prometheus", "rules", "list", "--dry-run"),
        plan_factory=lambda: plan_prometheus_rules("https://prometheus.example.com"),
        sample_ids=frozenset({"demo"}),
    ),
    CoveredApiCommand(
        group=("prometheus",),
        cli_path=("prometheus", "targets", "list"),
        dry_run_argv=("prometheus", "targets", "list", "--dry-run"),
        plan_factory=lambda: plan_prometheus_targets("https://prometheus.example.com"),
        sample_ids=frozenset({"demo"}),
    ),
    CoveredApiCommand(
        group=("cloudflare",),
        cli_path=("cloudflare", "dns-records", "list"),
        dry_run_argv=("cloudflare", "dns-records", "list", "--zone-id", "zone-1", "--dry-run"),
        plan_factory=lambda: plan_cloudflare_dns_list(zone_id="zone-1"),
        sample_ids=frozenset({"zone-1"}),
    ),
    CoveredApiCommand(
        group=("cloudflare", "tunnel"),
        cli_path=("cloudflare", "tunnel", "configurations", "get"),
        dry_run_argv=(
            "cloudflare",
            "tunnel",
            "configurations",
            "get",
            "--tunnel-id",
            "a40935f3-b56c-4a96-a7a5-a409ff330b0a",
            "--account-id",
            "acc-1",
            "--dry-run",
        ),
        plan_factory=lambda: plan_cloudflare_tunnel_routes(
            tunnel_id="a40935f3-b56c-4a96-a7a5-a409ff330b0a", account_id="acc-1"
        ),
        sample_ids=frozenset({"acc-1", "a40935f3-b56c-4a96-a7a5-a409ff330b0a"}),
    ),
    CoveredApiCommand(
        group=("cloudflare", "access"),
        cli_path=("cloudflare", "access", "apps", "list"),
        dry_run_argv=("cloudflare", "access", "apps", "list", "--account-id", "acc-1", "--dry-run"),
        plan_factory=lambda: plan_cloudflare_access_status(account_id="acc-1"),
        sample_ids=frozenset({"acc-1"}),
    ),
    CoveredApiCommand(
        group=("cloudflare", "access", "apps"),
        cli_path=("cloudflare", "access", "apps", "policies", "list"),
        dry_run_argv=(
            "cloudflare",
            "access",
            "apps",
            "policies",
            "list",
            "app-1",
            "--account-id",
            "acc-1",
            "--dry-run",
        ),
        plan_factory=lambda: plan_cloudflare_access_policies(app_id="app-1", account_id="acc-1"),
        sample_ids=frozenset({"acc-1", "app-1"}),
    ),
    CoveredApiCommand(
        group=("vault",),
        cli_path=("vault", "health"),
        dry_run_argv=("vault", "health", "--addr", "https://vault.example.com", "--dry-run"),
        plan_factory=lambda: plan_vault_status("https://vault.example.com"),
        sample_ids=frozenset({"demo"}),
    ),
)


@pytest.mark.parametrize("spec", COVERED_API_COMMANDS, ids=lambda item: " ".join(item.cli_path))
def test_covered_api_commands_match_route_names(
    cli: Cli, spec: CoveredApiCommand, keyring_store: Any
) -> None:
    """Each covered API command resolves in the CLI tree and matches its dry-run route name."""
    _ = keyring_store
    assert resolve_devops_argv(spec.dry_run_argv) is None
    res = cli(*spec.dry_run_argv)
    assert res.exit_code == 0

    req = _last_non_session_request(spec.plan_factory())
    mismatch = check_api_command_name(
        spec.group, spec.cli_path, req.method, req.target, spec.sample_ids, spec.expected_path
    )
    assert mismatch is None, mismatch


def test_stale_apps_name_is_rejected_with_expected_applications_path() -> None:
    """Negative control: `argo cd apps list` against `GET /api/v1/applications` fails and names `devops argo cd applications list`."""
    mismatch = check_api_command_name(
        group=("argo", "cd"),
        cli_path=("argo", "cd", "apps", "list"),
        method="GET",
        target="https://argocd.example.com/api/v1/applications",
    )
    assert mismatch is not None
    assert "devops argo cd applications list" in mismatch


@pytest.mark.parametrize(
    "removed_argv",
    [
        ("argo", "cd", "apps", "list", "--help"),
        ("argo", "cd", "apps", "status", "--help"),
        ("argo", "cd", "apps", "sync", "--help"),
        ("argo", "sync", "--help"),
        ("argo", "fleet", "sync", "--help"),
        ("argo", "gitops", "--help"),
    ],
)
def test_removed_argo_command_paths_exit_2(
    cli: Cli,
    removed_argv: tuple[str, ...],
) -> None:
    """Every removed Argo CD command alias or old noun exits 2 (#5230)."""
    res = cli(*removed_argv)
    assert res.exit_code == 2


@pytest.mark.parametrize(
    "retained_argv",
    [
        ("argo", "cd", "fleet", "sync", "--help"),
        ("argo", "cd", "gitops", "--help"),
    ],
)
def test_retained_argo_cd_subgroups_answer_help(
    cli: Cli,
    retained_argv: tuple[str, ...],
) -> None:
    """Retained `argo cd fleet sync` and `argo cd gitops` continue answering `--help` (#5230)."""
    res = cli(*retained_argv)
    assert res.exit_code == 0


def test_moved_project_verbs_keep_dry_run_plans(
    cli: Cli,
    environment_repo: Path,
    web: Any,
) -> None:
    """`bootstrap-gitops` and `retire-helm-records` run under `argo cd applications` with zero requests."""
    root_app = environment_repo / "k8s" / "argocd" / "bootstrap" / "bootstrap.yaml"
    root_app.parent.mkdir(parents=True, exist_ok=True)
    root_app.write_text("kind: Application\n", encoding="utf-8")

    res_boot = cli("argo", "cd", "applications", "bootstrap-gitops", "--dry-run")
    res_retire = cli("argo", "cd", "applications", "retire-helm-records", "--dry-run")

    assert (res_boot.exit_code, res_retire.exit_code, web.requested) == (0, 0, [])


def test_mcp_exposure_and_tools_registry_hold_renamed_argo_tools() -> None:
    """`CONST_MCP_EXPOSURE_TABLE` and `TOOLS` hold renamed Argo CD tools and zero old names (#5230)."""
    from devops_cli.config.constants import CONST_MCP_EXPOSURE_TABLE
    from devops_cli.roadmap.tools import TOOLS

    exposed_paths = {entry[0] for entry in CONST_MCP_EXPOSURE_TABLE}
    assert ("argo", "cd", "applications", "list") in exposed_paths
    assert ("argo", "cd", "applications", "get") in exposed_paths
    assert ("argo", "cd", "fleet", "sync") in exposed_paths
    for stale_path in (
        ("argo", "cd", "apps", "list"),
        ("argo", "cd", "apps", "status"),
        ("argo", "fleet", "sync"),
    ):
        assert stale_path not in exposed_paths

    assert "argo_cd_applications_list" in TOOLS
    assert "argo_cd_applications_get" in TOOLS
    for stale_tool in ("argo_cd_apps_list", "argo_cd_apps_status", "argo_fleet_sync"):
        assert stale_tool not in TOOLS


@pytest.mark.parametrize(
    "removed_argv",
    [
        ("grafana", "alerts", "--help"),
        ("grafana", "dashboards", "export", "--help"),
        ("grafana", "dashboards", "import", "--help"),
    ],
)
def test_removed_grafana_command_paths_exit_2(
    cli: Cli,
    removed_argv: tuple[str, ...],
) -> None:
    """Every removed Grafana command path or old verb exits 2 (#5231)."""
    res = cli(*removed_argv)
    assert res.exit_code == 2


@pytest.mark.parametrize(
    "retained_argv",
    [
        ("grafana", "dashboards", "list", "--help"),
        ("grafana", "dashboards", "sync", "--help"),
        ("grafana", "dashboards", "lint", "--help"),
        ("grafana", "search", "--help"),
        ("prometheus", "query", "--help"),
        ("prometheus", "query-range", "--help"),
        ("prometheus", "analyze", "--help"),
    ],
)
def test_retained_monitoring_command_paths_answer_help(
    cli: Cli,
    retained_argv: tuple[str, ...],
) -> None:
    """Retained Grafana and Prometheus paths continue answering `--help` (#5231)."""
    res = cli(*retained_argv)
    assert res.exit_code == 0


@pytest.mark.parametrize(
    "removed_argv",
    [
        ("cloudflare", "dns", "list"),
        ("cloudflare", "dns", "sync"),
        ("cloudflare", "dns", "delete", "example.com"),
        ("cloudflare", "tunnel", "routes"),
        ("cloudflare", "tunnel", "sync"),
        ("cloudflare", "access", "status"),
        ("cloudflare", "access", "sync"),
        ("cloudflare", "access", "policies", "app-1"),
    ],
)
def test_removed_cloudflare_command_paths_exit_2(
    cli: Cli,
    removed_argv: tuple[str, ...],
) -> None:
    """Every removed Cloudflare command path exits 2 (#5232)."""
    res = cli(*removed_argv)
    assert res.exit_code == 2


def test_cloudflare_flags_and_force_short_option_contract(cli: Cli) -> None:
    """`-f` means `--format` across cloudflare, `--force` keeps no `-f`, and route options stay (#5232)."""
    import typer
    from click import Context

    from devops_cli.commands.cloudflare import access_app
    from devops_cli.commands.cloudflare import app as cf_app

    assert cli("cloudflare", "status", "--help").exit_code == 0

    cf_cmd = typer.main.get_command(cf_app)
    assert "status" in getattr(cf_cmd, "commands", {})
    assert "dns-records" in getattr(cf_cmd, "commands", {})
    access_cmd = typer.main.get_command(access_app)
    assert "apps" in getattr(access_cmd, "commands", {})

    ctx = Context(cf_cmd)
    dns_records_grp = cf_cmd.get_command(ctx, "dns-records")
    tunnel_grp = cf_cmd.get_command(ctx, "tunnel")
    assert dns_records_grp is not None
    assert tunnel_grp is not None
    tunnel_cfg_grp = tunnel_grp.get_command(ctx, "configurations")
    apps_grp = access_cmd.get_command(ctx, "apps")
    assert tunnel_cfg_grp is not None
    assert apps_grp is not None

    del_leaf = dns_records_grp.get_command(ctx, "delete")
    list_leaf = dns_records_grp.get_command(ctx, "list")
    tunnel_get_leaf = tunnel_cfg_grp.get_command(ctx, "get")
    apps_list_leaf = apps_grp.get_command(ctx, "list")
    assert del_leaf is not None
    assert list_leaf is not None
    assert tunnel_get_leaf is not None
    assert apps_list_leaf is not None

    force_param = next(p for p in del_leaf.params if p.name == "force")
    del_fmt = next(p for p in del_leaf.params if p.name == "output_format")
    list_fmt = next(p for p in list_leaf.params if p.name == "output_format")
    assert "-f" not in force_param.opts
    assert "-f" in del_fmt.opts
    assert "-f" in list_fmt.opts

    for leaf, expected in (
        (list_leaf, {"--zone-id", "--type", "--name"}),
        (del_leaf, {"--zone-id", "--type"}),
        (tunnel_get_leaf, {"--account-id", "--tunnel-id"}),
        (apps_list_leaf, {"--account-id"}),
    ):
        leaf_opts = {o for p in leaf.params for o in p.opts}
        assert expected <= leaf_opts


@pytest.mark.parametrize(
    "removed_argv",
    [
        ("vault", "status", "--help"),
        ("vault", "get", "--help"),
        ("vault", "set", "--help"),
        ("vault", "logout", "--help"),
        ("vault", "leases", "--revoke", "lease-1"),
        ("vault", "audit", "--help"),
    ],
)
def test_removed_vault_command_paths_exit_2(
    cli: Cli,
    removed_argv: tuple[str, ...],
) -> None:
    """Every removed Vault command path or old flag exits 2 (#5234)."""
    res = cli(*removed_argv)
    assert res.exit_code == 2


@pytest.mark.parametrize(
    "active_argv",
    [
        ("vault", "health", "--help"),
        ("vault", "read", "--help"),
        ("vault", "write", "--help"),
        ("vault", "token", "revoke-self", "--help"),
        ("vault", "leases", "revoke", "--help"),
        ("vault", "audit-log", "--help"),
        ("vault", "sync", "--help"),
        ("vault", "login", "--help"),
    ],
)
def test_renamed_and_retained_vault_command_paths_answer_help(
    cli: Cli,
    active_argv: tuple[str, ...],
) -> None:
    """Renamed and retained Vault commands answer `--help` (#5234)."""
    res = cli(*active_argv)
    assert res.exit_code == 0


def test_mcp_exposure_and_tools_registry_hold_renamed_vault_tools() -> None:
    """`CONST_MCP_EXPOSURE_TABLE` and the MCP registry hold renamed Vault tools and zero old names (#5234)."""
    from devops_cli.ai.mcp.server import list_mcp_tools
    from devops_cli.config.constants import CONST_MCP_EXPOSURE_TABLE
    from devops_cli.roadmap.tools import TOOLS

    exposed_paths = {entry[0] for entry in CONST_MCP_EXPOSURE_TABLE}
    assert ("vault", "health") in exposed_paths
    assert ("vault", "read") in exposed_paths
    assert ("vault", "sync") in exposed_paths
    for stale_path in (("vault", "status"), ("vault", "get")):
        assert stale_path not in exposed_paths

    mcp_names = {tool.name for tool in list_mcp_tools()}
    assert "vault_health" in mcp_names
    assert "vault_read" in mcp_names
    assert "vault_sync" in mcp_names
    for stale_tool in ("vault_status", "vault_get", "vault_set", "vault_write"):
        assert stale_tool not in mcp_names
        assert stale_tool not in TOOLS


def test_explicit_expected_path_overrides_derived_path() -> None:
    """`check_api_command_name` compares against explicit expected_path when provided (#5236)."""
    kwargs: dict[str, Any] = {
        "group": ("ai", "gateway"),
        "cli_path": ("ai", "gateway", "model", "info"),
        "method": "GET",
        "target": "https://gateway.example.com/model/info",
    }
    assert check_api_command_name(**kwargs, expected_path="devops ai gateway model info") is None
    mismatch = check_api_command_name(**kwargs)
    assert mismatch is not None
    assert "devops ai gateway info list" in mismatch


@pytest.mark.parametrize(
    "removed_argv",
    [
        ("ai", "gateway", "routes"),
        ("ai", "gateway", "routes", "--help"),
        ("ai", "preload"),
        ("ai", "preload", "--help"),
        ("ai", "rag", "search"),
        ("ai", "rag", "search", "--help"),
    ],
)
def test_removed_ai_command_paths_exit_2(
    cli: Cli,
    removed_argv: tuple[str, ...],
) -> None:
    """Removed AI gateway, preload, and rag search command paths exit 2 (#5236)."""
    res = cli(*removed_argv)
    assert res.exit_code == 2


def test_mcp_exposure_and_tools_hold_ai_gateway_model_info() -> None:
    """`CONST_MCP_EXPOSURE_TABLE` and MCP server expose `ai_gateway_model_info` and drop `ai_gateway_routes` (#5236)."""
    from devops_cli.ai.mcp.server import list_mcp_tools
    from devops_cli.config.constants import CONST_MCP_EXPOSURE_TABLE

    exposed_paths = {entry[0] for entry in CONST_MCP_EXPOSURE_TABLE}
    assert ("ai", "gateway", "model", "info") in exposed_paths
    assert ("ai", "gateway", "routes") not in exposed_paths

    mcp_names = {tool.name for tool in list_mcp_tools()}
    assert "ai_gateway_model_info" in mcp_names
    assert "ai_gateway_routes" not in mcp_names
