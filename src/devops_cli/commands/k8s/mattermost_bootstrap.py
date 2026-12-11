"""Bootstrap Mattermost teams, channels, and incoming webhooks in Kubernetes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer

import devops_cli.commands.k8s.cluster_runtime as runtime
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.lang import HELP
from devops_cli.output.console import print_error, print_info, print_success


def _expect_json_list(payload: Any, label: str) -> list[Any]:
    if not isinstance(payload, list):
        print_error(f"Unexpected {label} JSON payload: expected a list.", prefix=False)
        raise typer.Exit(1)
    return payload


def _expect_id_field(payload: Any, label: str) -> str:
    if not isinstance(payload, dict) or not payload.get("id"):
        print_error(f"{label} returned no id.", prefix=False)
        raise typer.Exit(1)
    return str(payload["id"])


def _find_admin_user_id(users: Any, preferred_user: str | None = None) -> str:
    """Select an admin user ID from `mmctl user list --json` output."""
    items = _expect_json_list(users, "mmctl user list")

    non_bots: list[tuple[str, str]] = [
        (str(user["id"]), str(user.get("username") or ""))
        for user in items
        if isinstance(user, dict) and user.get("id") and user.get("is_bot") is not True
    ]
    if not non_bots:
        print_error("No non-bot Mattermost user found in mmctl user list.", prefix=False)
        raise typer.Exit(1)

    if preferred_user:
        for uid, uname in non_bots:
            if preferred_user in (uid, uname):
                return uid

    return non_bots[0][0]


def _first_running_pod(items: list[Any]) -> str:
    """Return the name of the first Running pod in a `kubectl get pods -o json` items list."""
    for item in items:
        if (
            isinstance(item, dict)
            and isinstance(item.get("status"), dict)
            and item["status"].get("phase") == "Running"
            and isinstance(item.get("metadata"), dict)
            and item["metadata"].get("name")
        ):
            return str(item["metadata"]["name"])
    return ""


def _resolve_mattermost_pod(effective_context: str | None) -> str:
    print_info(
        f"Checking Mattermost deployment in namespace 'mattermost' (context: {effective_context or 'default'})..."
    )
    for selector in ("app.kubernetes.io/name=mattermost", "app=mattermost"):
        pod_cmd = [
            "kubectl",
            "get",
            "pods",
            "-n",
            "mattermost",
            "-l",
            selector,
            "--field-selector=status.phase=Running",
            "-o",
            "json",
        ]
        if effective_context:
            pod_cmd.extend(["--context", effective_context])
        res_pod = runtime._run_cmd(pod_cmd, check=False, capture=True)
        raw_pod = (res_pod.stdout or "").strip()
        if res_pod.returncode != 0 or not raw_pod:
            continue
        try:
            payload = json.loads(raw_pod)
        except json.JSONDecodeError:
            continue
        items = payload.get("items") if isinstance(payload, dict) else None
        pod_name = _first_running_pod(items) if isinstance(items, list) else ""
        if pod_name:
            return pod_name

    print_error("No Mattermost pod found in namespace 'mattermost'.", prefix=False)
    raise typer.Exit(1)


def _exec_mmctl(pod_name: str, effective_context: str | None, args: list[str]) -> tuple[int, str]:
    cmd = ["kubectl", "exec", "-n", "mattermost", pod_name]
    if effective_context:
        cmd.extend(["--context", effective_context])
    cmd.extend(["--", "mmctl", "--local", *args])
    res = runtime._run_cmd(cmd, check=False, capture=True)
    return res.returncode, res.stdout or ""


def _run_mmctl_json(pod_name: str, effective_context: str | None, args: list[str]) -> Any:
    returncode, stdout = _exec_mmctl(pod_name, effective_context, args)
    label = " ".join(args)
    if returncode != 0:
        print_error(f"mmctl {label} failed with exit status {returncode}.", prefix=False)
        raise typer.Exit(1)
    raw = stdout.strip()
    if not raw:
        print_error(f"mmctl {label} returned an empty response.", prefix=False)
        raise typer.Exit(1)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        print_error(f"mmctl {label} returned invalid JSON: {exc.msg}.", prefix=False)
        raise typer.Exit(1) from exc


def _ensure_team(pod_name: str, effective_context: str | None, team: str) -> str:
    teams = _expect_json_list(
        _run_mmctl_json(pod_name, effective_context, ["team", "list", "--json"]),
        "mmctl team list",
    )
    for t in teams:
        if isinstance(t, dict) and t.get("name") == team:
            return str(t.get("id") or team)

    print_info(f"Creating Mattermost team '{team}'...")
    t_data = _run_mmctl_json(
        pod_name,
        effective_context,
        [
            "team",
            "create",
            "--name",
            team,
            "--display-name",
            team.capitalize(),
            "--json",
        ],
    )
    return _expect_id_field(t_data, f"mmctl team create for '{team}'")


def _ensure_channel(
    pod_name: str,
    effective_context: str | None,
    team: str,
    name: str,
    display_name: str,
    header: str,
    existing_id: str | None,
) -> str:
    if existing_id:
        return existing_id
    print_info(f"Creating channel '{name}'...")
    c_data = _run_mmctl_json(
        pod_name,
        effective_context,
        [
            "channel",
            "create",
            "--team",
            team,
            "--name",
            name,
            "--display-name",
            display_name,
            "--header",
            header,
            "--json",
        ],
    )
    return _expect_id_field(c_data, f"mmctl channel create for '{name}'")


def _ensure_channels(pod_name: str, effective_context: str | None, team: str) -> tuple[str, str]:
    channels = _expect_json_list(
        _run_mmctl_json(pod_name, effective_context, ["channel", "list", team, "--json"]),
        "mmctl channel list",
    )
    alerts_id: str | None = None
    deploys_id: str | None = None
    for ch in channels:
        if isinstance(ch, dict):
            if ch.get("name") == "alerts":
                alerts_id = ch.get("id")
            elif ch.get("name") == "deploys":
                deploys_id = ch.get("id")

    resolved_alerts = _ensure_channel(
        pod_name,
        effective_context,
        team,
        "alerts",
        "Alerts",
        "Cluster alerts from Alertmanager",
        alerts_id,
    )
    resolved_deploys = _ensure_channel(
        pod_name,
        effective_context,
        team,
        "deploys",
        "Deploys",
        "Deployment notifications from Argo CD",
        deploys_id,
    )
    return resolved_alerts, resolved_deploys


def _ensure_incoming_webhook(
    pod_name: str,
    effective_context: str | None,
    channel_id: str,
    creator_id: str,
    display_name: str,
    description: str,
    existing_token: str | None,
) -> str:
    if existing_token:
        return existing_token
    print_info(f"Creating incoming webhook for {display_name}...")
    h_data = _run_mmctl_json(
        pod_name,
        effective_context,
        [
            "webhook",
            "create-incoming",
            "--channel",
            channel_id,
            "--user",
            creator_id,
            "--display-name",
            display_name,
            "--description",
            description,
            "--lock-to-channel",
            "--json",
        ],
    )
    return _expect_id_field(h_data, f"mmctl webhook create-incoming for '{display_name}'")


def _ensure_webhooks(
    pod_name: str,
    effective_context: str | None,
    team: str,
    creator_id: str,
    alerts_id: str | None,
    deploys_id: str | None,
) -> tuple[str | None, str | None]:
    webhooks = _expect_json_list(
        _run_mmctl_json(pod_name, effective_context, ["webhook", "list", team, "--json"]),
        "mmctl webhook list",
    )
    alerts_token: str | None = None
    deploys_token: str | None = None

    for hook in webhooks:
        if isinstance(hook, dict):
            cid = hook.get("channel_id")
            if cid == alerts_id and hook.get("channel_locked", True):
                alerts_token = hook.get("id")
            elif cid == deploys_id and hook.get("channel_locked", True):
                deploys_token = hook.get("id")

    if alerts_id:
        alerts_token = _ensure_incoming_webhook(
            pod_name,
            effective_context,
            alerts_id,
            creator_id,
            "Alertmanager",
            "Cluster alerts from Alertmanager",
            alerts_token,
        )
    if deploys_id:
        deploys_token = _ensure_incoming_webhook(
            pod_name,
            effective_context,
            deploys_id,
            creator_id,
            "Argo CD",
            "Deployment notifications from Argo CD",
            deploys_token,
        )
    return alerts_token, deploys_token


def _save_tokens_to_keyring(
    alerts_token: str | None,
    deploys_token: str | None,
) -> None:
    from devops_cli.config.os_keyring import store_keyring_secret
    from devops_cli.config.settings import _KEYRING_KEYS

    if alerts_token:
        store_keyring_secret(_KEYRING_KEYS["mattermost.alerts_hook"], alerts_token)
        print_success("Saved 'mattermost.alerts_hook' to OS keyring.")
    if deploys_token:
        store_keyring_secret(_KEYRING_KEYS["mattermost.deploys_hook"], deploys_token)
        print_success("Saved 'mattermost.deploys_hook' to OS keyring.")


def _push_cluster_secrets(effective_context: str | None, k8s_dir: Path | None) -> None:
    print_info("Pushing updated cluster secrets...")
    from devops_cli.commands.k8s.cluster_secret_push import push_secrets as k8s_push_secrets

    k8s_push_secrets(
        only=[
            "monitoring/alertmanager-mattermost",
            "argocd/argocd-notifications-secret",
        ],
        context=effective_context,
        k8s_dir=k8s_dir,
    )


@dry_run_class("request-plan")
def bootstrap_mattermost(
    team: Annotated[
        str | None,
        typer.Option(
            "--team",
            help="Mattermost team name (default: the setting mattermost.team).",
        ),
    ] = None,
    admin_user: Annotated[
        str | None,
        typer.Option(
            "--admin-user",
            help="Administrator username or ID to own integrations.",
        ),
    ] = None,
    push_secrets: Annotated[
        bool,
        typer.Option(
            "--push-secrets/--no-push-secrets",
            help="Push updated cluster secrets after saving tokens to keyring.",
        ),
    ] = True,
    context: Annotated[
        str | None,
        typer.Option(
            "--context",
            "-c",
            help="Kubernetes context to target (defaults to config default or active).",
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    k8s_dir: Annotated[Path | None, typer.Option("--k8s-dir", help=HELP.k8s.k8s_dir)] = None,
) -> None:
    """Bootstrap Mattermost teams, channels, and incoming webhooks in Kubernetes."""
    if team is None:
        from devops_cli.config.settings import load_settings

        team = load_settings().mattermost.team
    effective_context = runtime.resolve_effective_context(context)
    if effective_context:
        runtime._validate_kubeconfig_context_name(effective_context, "context")

    if push_secrets:
        # The push comes last: a tree with no Secret table stops the run before it changes anything.
        from devops_cli.k8s.cluster_secrets import load_cluster_secrets_table

        load_cluster_secrets_table(k8s_dir=k8s_dir)

    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.manifest_plans import plan_k8s_bootstrap_mattermost

        requests = plan_k8s_bootstrap_mattermost(
            team=team,
            context=effective_context,
            push_secrets=push_secrets,
        )
        render_request_plan("devops k8s bootstrap-mattermost", requests)
        return

    pod_name = _resolve_mattermost_pod(effective_context)

    # 1. Resolve administrator user
    users = _run_mmctl_json(pod_name, effective_context, ["user", "list", "--json"])
    creator_id = _find_admin_user_id(users, admin_user)

    # 2. Ensure team exists
    _ensure_team(pod_name, effective_context, team)

    # 3. Ensure channels alerts and deploys exist
    alerts_id, deploys_id = _ensure_channels(pod_name, effective_context, team)

    # 4. Ensure incoming webhooks exist
    alerts_token, deploys_token = _ensure_webhooks(
        pod_name, effective_context, team, creator_id, alerts_id, deploys_id
    )

    # 5. Store tokens in OS keyring
    _save_tokens_to_keyring(alerts_token, deploys_token)

    # 6. Push cluster secrets if enabled
    if push_secrets:
        _push_cluster_secrets(effective_context, k8s_dir)

    print_success("Mattermost bootstrap complete: team, channels, and webhooks configured.")
