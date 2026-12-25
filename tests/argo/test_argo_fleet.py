"""Tests for multi-cluster ArgoCD fleet synchronization and progressive rollouts.

Argo CD answers through the HTTP fake (`web`), and the Rollouts live in the
Kubernetes fake (`cluster`). The commands run through the `cli` fixture, the settings come from the
`config` fixture, and the token from the keyring fake. No test patches a name or imports a private
one: each reads the requests the fake received and the objects the cluster holds.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.config.constants import (
    CONST_ARGO_API_GROUP,
    CONST_ARGO_API_VERSION,
    CONST_ARGO_PLURAL_ROLLOUTS,
)
from devops_cli.models.argo import (
    ArgoFleetAppTarget,
    ArgoFleetSyncResult,
)
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.http import WebFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.kubernetes import FakeCluster, api_exception
from tests.support.fakes.mcp_dispatcher import DispatcherFake
from tests.support.fakes.otlp import FakeCollector

ARGOCD_URL = "https://example.com"
SYNC_URL = f"{ARGOCD_URL}/api/v1/applications/my-app-prod-cluster/sync?appNamespace=argocd"


def test_argo_fleet_models() -> None:
    """Verify serialization and validation of Argo fleet models."""
    target1 = ArgoFleetAppTarget(
        app_name="payment-service",
        cluster="us-east-dev",
        status="Sync requested",
        duration_seconds=1.2,
    )
    target2 = ArgoFleetAppTarget(
        app_name="payment-service",
        cluster="us-east-prod",
        status="Failed",
        message="Cluster connection timeout",
        duration_seconds=3.0,
    )
    result = ArgoFleetSyncResult(
        fleet_name="production-fleet",
        targets=[target1, target2],
        total_requested=1,
        total_failed=1,
        success=False,
    )
    data = result.model_dump()
    assert data["fleet_name"] == "production-fleet"
    assert len(data["targets"]) == 2
    assert result.success is False


def _argocd(config: Callable[..., Path], keyring_store: FakeKeyring, token: str | None) -> None:
    """Point devops-cli at an Argo CD that stores `token`, with private addresses allowed."""
    config(argocd={"url": ARGOCD_URL}, ai={"allow_private_network": True})
    if token is not None:
        keyring_store.values["argocd_token"] = token


def _seed_rollout(cluster: FakeCluster, name: str, namespace: str = "default") -> None:
    """Put a Rollout in the cluster, as the API server holds it."""
    key = (CONST_ARGO_API_GROUP, CONST_ARGO_API_VERSION, CONST_ARGO_PLURAL_ROLLOUTS)
    cluster.custom_objects.objects.setdefault(key, []).append(
        {"metadata": {"name": name, "namespace": namespace}, "spec": {}, "status": {}}
    )


def _rollout(cluster: FakeCluster, name: str) -> dict[str, Any]:
    """The Rollout that the cluster holds under `name`."""
    key = (CONST_ARGO_API_GROUP, CONST_ARGO_API_VERSION, CONST_ARGO_PLURAL_ROLLOUTS)
    return next(
        obj for obj in cluster.custom_objects.objects[key] if obj["metadata"]["name"] == name
    )


# ─────────────────────────────────────────────────────────────────────────────
# 1. Fleet synchronization
# ─────────────────────────────────────────────────────────────────────────────


def test_a_fleet_sync_posts_the_sync_request_with_the_stored_token(
    web: WebFake, config: Callable[..., Path], keyring_store: FakeKeyring
) -> None:
    """A live sync of one target sends one authorized sync request, and the target says that
    the sync is requested."""
    from devops_cli.argo.fleet import sync_single_target

    _argocd(config, keyring_store, "test-token")
    web.respond("POST", SYNC_URL, 200, {})

    target = sync_single_target("my-app", "prod-cluster", prune=True, force=True)

    assert (target.status, target.app_name) == (
        "Sync requested",
        "my-app-prod-cluster",
    )
    [sent] = web.recorded
    assert (sent.method, sent.url, sent.headers["authorization"], sent.json) == (
        "POST",
        SYNC_URL,
        "Bearer test-token",
        {"prune": True, "strategy": {"apply": {"force": True}}, "appNamespace": "argocd"},
    )


def test_a_fleet_sync_sends_no_authorization_for_a_masked_token(
    web: WebFake, config: Callable[..., Path], keyring_store: FakeKeyring
) -> None:
    """A masked token is not a credential, so the sync request carries no Authorization header."""
    from devops_cli.argo.fleet import sync_single_target

    _argocd(config, keyring_store, "******")
    web.respond("POST", SYNC_URL, 200, {})

    target = sync_single_target("my-app", "prod-cluster")

    assert target.status == "Sync requested"
    assert [("authorization" in request.headers) for request in web.recorded] == [False]


def test_a_refused_sync_request_fails_the_target_and_names_the_status(
    web: WebFake, config: Callable[..., Path], keyring_store: FakeKeyring
) -> None:
    """An Argo CD that refuses the sync fails the target with the status, and the others go on."""
    from devops_cli.argo.fleet import sync_single_target

    _argocd(config, keyring_store, "test-token")
    web.respond("POST", SYNC_URL, 403, {"error": "permission denied"})

    target = sync_single_target("my-app", "prod-cluster")

    assert (target.status, "403" in target.message) == ("Failed", True)


def test_a_fleet_sync_without_an_argocd_url_fails_the_target_and_names_the_setting(
    web: WebFake, config: Callable[..., Path], keyring_store: FakeKeyring
) -> None:
    """With no `argocd.url` the target fails before any request, and the message names the key."""
    from devops_cli.argo.fleet import sync_single_target

    config(argocd={"url": None})

    target = sync_single_target("my-app", "prod-cluster")

    assert (target.status, "argocd.url" in target.message, web.recorded) == ("Failed", True, [])


def test_a_fleet_sync_reports_each_cluster_and_counts_the_failures(
    web: WebFake, config: Callable[..., Path], keyring_store: FakeKeyring
) -> None:
    """One cluster that Argo CD refuses fails the fleet, and the sync of the others is
    requested."""
    from devops_cli.argo.fleet import sync_fleet

    _argocd(config, keyring_store, "test-token")
    web.serve(
        lambda request: httpx2.Response(500 if "web-prod" in request.url.path else 200, json={})
    )

    result = sync_fleet("web", clusters=["dev", "prod"], fleet_name="core")

    assert (
        [(target.cluster, target.status) for target in result.targets],
        result.total_requested,
        result.total_failed,
        result.success,
    ) == ([("dev", "Sync requested"), ("prod", "Failed")], 1, 1, False)


def test_a_fleet_target_span_is_a_child_of_the_fleet_span(
    web: WebFake, config: Callable[..., Path], keyring_store: FakeKeyring, otlp: FakeCollector
) -> None:
    """A target that a pool worker syncs is traced inside the fleet span, not as a new root
    (#8504)."""
    from devops_cli.argo.fleet import sync_fleet

    _argocd(config, keyring_store, "test-token")
    web.serve(lambda request: httpx2.Response(200, json={}))

    sync_fleet("app", clusters=["dev", "prod"], fleet_name="core")

    spans = {span.name: [] for span in otlp.spans}
    for span in otlp.spans:
        spans[span.name].append(span)
    (fleet,) = spans["argo.fleet.sync"]
    assert [(t.parent_span_id, t.trace_id) for t in spans["argo.fleet.sync_target"]] == [
        (fleet.span_id, fleet.trace_id)
    ] * 2


def test_a_fleet_sync_counts_itself_and_times_each_target(
    web: WebFake, config: Callable[..., Path], keyring_store: FakeKeyring
) -> None:
    """A fleet sync adds one to the fleet counter and one observation to the target histogram."""
    from devops_cli.argo.fleet import sync_fleet

    GLOBAL_METRICS.reset()
    _argocd(config, keyring_store, "test-token")
    web.serve(lambda request: httpx2.Response(200, json={}))

    result = sync_fleet("app", clusters=["dev"], fleet_name="test-telemetry-fleet")

    assert result.success is True
    assert (
        GLOBAL_METRICS.get_counter(
            "devops_cli_argo_fleet_sync_total", {"fleet": "test-telemetry-fleet", "success": "true"}
        )
        == 1.0
    )
    assert (
        'devops_cli_argo_target_sync_duration_seconds_count{cluster="dev",status="Sync requested"}'
        " 1.0" in GLOBAL_METRICS.export_prometheus_text()
    )


def test_render_table_formatters() -> None:
    """The fleet table has one row for each target, and its title counts the requests and the failures."""
    from devops_cli.argo.fleet import render_fleet_sync_table

    fleet_res = ArgoFleetSyncResult(
        fleet_name="demo-fleet",
        targets=[
            ArgoFleetAppTarget(
                app_name="svc",
                cluster="dev",
                status="Sync requested",
                duration_seconds=0.8,
            ),
            ArgoFleetAppTarget(
                app_name="svc",
                cluster="prod",
                status="Failed",
                message="Error",
                duration_seconds=1.2,
            ),
        ],
        total_requested=1,
        total_failed=1,
        success=False,
    )
    table = render_fleet_sync_table(fleet_res)
    assert table.title == "Argo Fleet Synchronization: demo-fleet (1 requested, 1 failed)"
    assert [row[2] for row in table.rows] == [
        "[status.ok]Sync requested[/status.ok]",
        "[status.error]Failed[/status.error]",
    ]


@pytest.mark.parametrize("extra", [(), ("--json",)])
def test_the_fleet_sync_command_reports_the_sync_of_each_cluster_as_requested(
    extra: tuple[str, ...],
    cli: Callable[..., Any],
    web: WebFake,
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
) -> None:
    """`argo cd fleet sync` posts one sync request for each named cluster, and the table and the
    JSON output say that the sync is requested. Argo CD did not end the sync then (#11386)."""
    _argocd(config, keyring_store, "test-token")
    web.serve(lambda request: httpx2.Response(200, json={}))

    result = cli("argo", "cd", "fleet", "sync", "web", "--clusters", "dev,staging", *extra)

    assert (
        result.exit_code,
        result.output.count("Sync requested"),
        "synced" in result.output.lower(),
        sorted(web.requested),
    ) == (
        0,
        2,
        False,
        [
            f"{ARGOCD_URL}/api/v1/applications/web-dev/sync?appNamespace=argocd",
            f"{ARGOCD_URL}/api/v1/applications/web-staging/sync?appNamespace=argocd",
        ],
    )


def test_the_fleet_sync_command_prints_json(
    cli: Callable[..., Any],
    web: WebFake,
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
) -> None:
    """`argo cd fleet sync --json` counts the requested syncs of the fleet."""
    _argocd(config, keyring_store, "test-token")
    web.serve(lambda request: httpx2.Response(200, json={}))

    result = cli("argo", "cd", "fleet", "sync", "web", "--clusters", "dev", "--json")

    data = json.loads(result.output)
    assert (result.exit_code, data["total_requested"], data["success"]) == (0, 1, True)


def test_the_fleet_sync_command_exits_1_when_argo_cd_refuses_the_request(
    cli: Callable[..., Any],
    web: WebFake,
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
) -> None:
    """A refused sync request gives the status Failed and exit status 1."""
    _argocd(config, keyring_store, "test-token")
    web.serve(lambda request: httpx2.Response(403, json={}))

    result = cli("argo", "cd", "fleet", "sync", "web", "--clusters", "dev", "--json")

    data = json.loads(result.output)
    assert (result.exit_code, data["targets"][0]["status"], data["total_requested"]) == (
        1,
        "Failed",
        0,
    )


@pytest.mark.parametrize("dry_run", [(), ("--dry-run",)])
@pytest.mark.parametrize("clusters", [(), ("--clusters", ""), ("--clusters", " , ")])
def test_the_fleet_sync_command_refuses_a_run_that_names_no_cluster(
    clusters: tuple[str, ...],
    dry_run: tuple[str, ...],
    cli: Callable[..., Any],
    web: WebFake,
    config: Callable[..., Path],
    keyring_store: FakeKeyring,
) -> None:
    """With no cluster name, a run and a dry run name the option `--clusters`, exit 2 and send no
    request, so no cluster is synced that a person did not name (#11386)."""
    _argocd(config, keyring_store, "test-token")

    result = cli("argo", "cd", "fleet", "sync", "web", *clusters, *dry_run)

    assert (result.exit_code, "--clusters" in result.output, web.sent) == (2, True, [])


def test_removed_top_level_argo_sync_command_exits_2(
    cli: Callable[..., Any],
    web: WebFake,
) -> None:
    """Removed top-level `argo sync` exits 2 with zero requests (#5230)."""
    result = cli("argo", "sync", "web", "--fleet", "--clusters", "dev,staging")

    assert (result.exit_code, web.sent) == (2, [])


def test_the_fleet_sync_command_sends_nothing_under_dry_run(
    cli: Callable[..., Any], web: WebFake
) -> None:
    """With `--dry-run` the command plans the requests, sends none and counts none as requested."""
    result = cli("argo", "cd", "fleet", "sync", "web", "--clusters", "dev", "--dry-run", "--json")

    data = json.loads(result.output)
    assert (result.exit_code, data["targets"][0]["status"], data["total_requested"]) == (
        0,
        "DryRun",
        0,
    )
    assert (len(data["requests"]), web.recorded) == (2, [])


# ─────────────────────────────────────────────────────────────────────────────
# 2. Rollout control-plane mutations
# ─────────────────────────────────────────────────────────────────────────────


def test_rollouts_promote_abort_and_restart_patch_control_plane_fields(
    cluster: FakeCluster,
) -> None:
    """Rollout helpers patch the control-plane fields the rollouts controller watches."""
    from devops_cli.argo.rollouts import abort_rollout, promote_rollout, restart_rollout

    _seed_rollout(cluster, "frontend", "web")

    assert promote_rollout("frontend", namespace="web", full=True) is True
    assert _rollout(cluster, "frontend")["status"] == {
        "controllerPause": False,
        "promoteFull": True,
    }

    assert abort_rollout("frontend", namespace="web") is True
    assert _rollout(cluster, "frontend")["status"]["abort"] is True

    assert restart_rollout("frontend", namespace="web") is True
    assert "restartAt" in _rollout(cluster, "frontend")["spec"]


def test_rollout_mutation_failure_returns_false(cluster: FakeCluster) -> None:
    """A rejected Rollout patch is reported as failure rather than raising."""
    from devops_cli.argo.rollouts import promote_rollout

    _seed_rollout(cluster, "frontend", "web")
    cluster.custom_objects.fail(
        "patch_namespaced_custom_object_status", api_exception(503, "Service Unavailable")
    )

    assert promote_rollout("frontend", namespace="web") is False


@pytest.mark.parametrize("verb", ["promote", "abort"])
def test_a_rollout_command_exits_1_when_the_api_server_refuses_the_patch(
    verb: str, cli: Callable[..., Any], cluster: FakeCluster
) -> None:
    """A refused status patch ends the command with status 1 and an error that names the Rollout."""
    _seed_rollout(cluster, "frontend")
    cluster.custom_objects.fail(
        "patch_namespaced_custom_object_status", api_exception(503, "Service Unavailable")
    )

    result = cli("argo", "rollouts", verb, "frontend")

    assert (result.exit_code, f"Failed to {verb} rollout 'frontend'" in result.output) == (1, True)


def test_rollout_dry_run_modes(cluster: FakeCluster) -> None:
    """Verify promote, abort, and restart return True without reaching the Kubernetes API."""
    from devops_cli.argo.rollouts import abort_rollout, promote_rollout, restart_rollout

    assert promote_rollout("web", dry_run=True) is True
    assert abort_rollout("web", dry_run=True) is True
    assert restart_rollout("web", dry_run=True) is True

    assert (cluster.connects, cluster.custom_objects.calls) == ([], [])


@pytest.mark.parametrize(
    ("command", "said"),
    [
        (["rollouts", "promote", "payment-service", "--full"], "promoted"),
        (["rollouts", "abort", "payment-service"], "aborted"),
        (["rollouts", "restart", "payment-service"], "restarted"),
    ],
)
def test_a_rollout_command_changes_the_rollout_and_says_so(
    command: list[str], said: str, cli: Callable[..., Any], cluster: FakeCluster
) -> None:
    """Each rollout command patches the Rollout that the cluster holds and prints the outcome."""
    _seed_rollout(cluster, "payment-service")

    result = cli("argo", *command)

    patched = [name for name, _ in cluster.custom_objects.calls if name.startswith("patch_")]
    assert (result.exit_code, said in result.output.lower(), bool(patched)) == (0, True, True)


@pytest.mark.parametrize(
    ("command", "plan"),
    [
        (["rollouts", "promote", "svc", "--dry-run"], "Plan for promoting rollout"),
        (["rollouts", "abort", "svc", "--dry-run"], "Plan for aborting rollout"),
        (["rollouts", "restart", "svc", "--dry-run"], "Plan for restarting rollout"),
    ],
)
def test_a_rollout_command_under_dry_run_prints_its_plan_and_changes_nothing(
    command: list[str], plan: str, cli: Callable[..., Any], cluster: FakeCluster
) -> None:
    """`--dry-run` prints the plan of the request, and the cluster sees no call."""
    result = cli("argo", *command)

    assert (result.exit_code, plan in result.output, cluster.custom_objects.calls) == (0, True, [])


# ─────────────────────────────────────────────────────────────────────────────
# 3. MCP tools
# ─────────────────────────────────────────────────────────────────────────────


def test_mcp_argo_fleet_sync_tool(mcp_dispatcher: DispatcherFake) -> None:
    """Verify FastMCP tool argo_cd_fleet_sync."""
    from devops_cli.ai.mcp.server import argo_cd_fleet_sync

    mcp_dispatcher.answer('{"success": true}')

    out = argo_cd_fleet_sync(app_name="web", clusters="dev,staging")

    assert ("true" in out, "argo" in mcp_dispatcher.last.argv) == (True, True)


def test_mcp_argo_fleet_status_resource(mcp_dispatcher: DispatcherFake) -> None:
    """Verify FastMCP resource get_argo_fleet_status_resource queries read-only apps list."""
    from devops_cli.ai.mcp.server import get_argo_fleet_status_resource

    mcp_dispatcher.answer("argocd   Synced")

    get_argo_fleet_status_resource()

    assert list(mcp_dispatcher.last.argv) == [
        "uv",
        "run",
        "devops",
        "argo",
        "cd",
        "applications",
        "list",
    ]
