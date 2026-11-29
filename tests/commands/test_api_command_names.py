"""Verify single-route HTTP API command names match route nouns and verbs per ADR 0037 (#5230)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from devops_cli.argo.argo_plans import (
    plan_argocd_apps_list,
    plan_argocd_apps_status,
    plan_argocd_apps_sync,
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

Cli = Callable[..., Any]

_API_PREFIX_SEGMENTS = frozenset({"api", "v1", "v2", "v3", "v4"})
_ID_LOCATOR_SEGMENTS = frozenset({"uid"})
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

    if len(raw_segments) >= 3:
        parent = raw_segments[-2]
        if parent in sample_ids or (parent.startswith("<") and parent.endswith(">")):
            resource = raw_segments[-3].replace("_", "-")
            verb = last.replace("_", "-")
            return resource, verb

    resource = last.replace("_", "-")
    verb = _COLLECTION_VERBS[upper_method]
    return resource, verb


def expected_command_path(
    group: tuple[str, ...],
    method: str,
    target: str,
    sample_ids: frozenset[str] = frozenset({"demo", "<name>"}),
) -> str:
    """Derive the expected `devops <group> <resource> <verb>` path from one API route."""
    resource, verb = _derive_resource_and_verb(method, target, sample_ids)
    return "devops " + " ".join((*group, resource, verb))


def check_api_command_name(
    group: tuple[str, ...],
    cli_path: tuple[str, ...],
    method: str,
    target: str,
    sample_ids: frozenset[str] = frozenset({"demo", "<name>"}),
) -> str | None:
    """Return a mismatch diagnostic when `cli_path` disagrees with its route-derived path."""
    actual = "devops " + " ".join(cli_path)
    expected = expected_command_path(group, method, target, sample_ids)
    if actual != expected:
        return f"API command '{actual}' does not match route '{method} {target}' (expected '{expected}')"
    return None


def _last_non_session_request(requests: list[PlannedRequest]) -> PlannedRequest:
    non_session = [req for req in requests if not req.target.endswith("/api/v1/session")]
    assert non_session, f"Plan contains no non-session request: {requests!r}"
    return non_session[-1]


COVERED_API_COMMANDS: tuple[CoveredApiCommand, ...] = (
    CoveredApiCommand(
        group=("argo", "cd"),
        cli_path=("argo", "cd", "applications", "list"),
        dry_run_argv=("argo", "cd", "applications", "list", "--dry-run"),
        plan_factory=plan_argocd_apps_list,
        sample_ids=frozenset({"demo"}),
    ),
    CoveredApiCommand(
        group=("argo", "cd"),
        cli_path=("argo", "cd", "applications", "get"),
        dry_run_argv=("argo", "cd", "applications", "get", "demo", "--dry-run"),
        plan_factory=lambda: plan_argocd_apps_status("demo"),
        sample_ids=frozenset({"demo"}),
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
)


@pytest.mark.parametrize("spec", COVERED_API_COMMANDS, ids=lambda item: " ".join(item.cli_path))
def test_covered_api_commands_match_route_names(cli: Cli, spec: CoveredApiCommand) -> None:
    """Each covered API command resolves in the CLI tree and matches its dry-run route name."""
    assert resolve_devops_argv(spec.dry_run_argv) is None
    res = cli(*spec.dry_run_argv)
    assert res.exit_code == 0

    req = _last_non_session_request(spec.plan_factory())
    mismatch = check_api_command_name(
        spec.group, spec.cli_path, req.method, req.target, spec.sample_ids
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
