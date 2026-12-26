"""Kubernetes stack deployment, Helm lifecycle, conflict adoption, and Open-WebUI bootstrapping."""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Final, NotRequired, TypedDict, assert_never

import durationpy
import typer
from packaging.version import InvalidVersion, Version
from pydantic import ValidationError

import devops_cli.commands.k8s.cluster_runtime as runtime
import devops_cli.commands.k8s.networking as net
from devops_cli.argo.crd import get_argo_crd_service
from devops_cli.commands.k8s.cluster_runtime import run_subprocess as run_subprocess
from devops_cli.commands.k8s.cluster_secret_push import (
    push_for_stacks,
    require_keyring_for_push,
)
from devops_cli.config.constants import (
    CONST_ARGO_PLURAL_APPLICATIONS,
    CONST_HELM_DAEMONSET_RELEASES,
    CONST_HELM_MIN_VERSION,
    CONST_HELM_TEARDOWN_RETAINED_RELEASES,
    CONST_K8S_DEVOPS_CONFIGMAP,
    CONST_K8S_DEVOPS_CONFIGMAP_HISTORY,
    CONST_K8S_DEVOPS_NAMESPACE,
    CONST_K8S_DEVOPS_SANDBOX_CONFIGMAP,
    CONST_KUBECTL_ERROR_PREFIX,
)
from devops_cli.config.defaults import DEFAULT_K8S_STACK
from devops_cli.dry_run import dry_run_class, is_dry_run, render_dry_run_result
from devops_cli.exceptions.argo import ArgoError, ArgoResourceNotFoundError
from devops_cli.exceptions.k8s import (
    ClusterSecretPushError,
    KubernetesContextError,
    KubernetesDeployError,
)
from devops_cli.k8s.app_render import path_source_folder
from devops_cli.k8s.app_sources import (
    ChartSource,
    SourceTrees,
    application_sources,
    chart_sources,
    repository_origin,
)
from devops_cli.k8s.argocd_gate import discover_argocd_applications
from devops_cli.k8s.cluster_secrets import (
    BASE_STACK,
    DETACHED_STACKS,
    ClusterSecret,
    load_cluster_secrets_table,
    secrets_for_stacks,
)
from devops_cli.k8s.configmap import (
    DevopsConfigMapChangeRecord,
    build_devops_configmap_change,
    build_devops_configmap_history_manifest,
    build_devops_configmap_history_patch,
    emit_devops_configmap_changed_log,
    read_devops_configmap_template_commit,
    render_active_devops_configmap,
    render_active_devops_sandbox_configmap,
)
from devops_cli.k8s.environment import (
    PRODUCT_OPTION,
    EnvironmentTree,
    resolve_environment,
    resolve_product_root,
)
from devops_cli.k8s.gpu_placement import ollama_tiers, placement_warnings
from devops_cli.k8s.secret_push import namespace_exists
from devops_cli.k8s.template import build_manifest_path, is_kustomization
from devops_cli.lang import ERRORS, HELP, MESSAGES
from devops_cli.output import (
    print_error,
    print_info,
    print_success,
    print_warning,
    write_stdout,
)

if TYPE_CHECKING:
    from devops_cli.k8s.credentials import CredentialSync

HELM_REPOS_BY_STACK: dict[str, dict[str, str]] = {
    "infra": {
        "argo": "https://argoproj.github.io/argo-helm",
        "prometheus-community": "https://prometheus-community.github.io/helm-charts",
        "grafana": "https://grafana.github.io/helm-charts",
        "grafana-community": "https://grafana-community.github.io/helm-charts",
        "open-telemetry": "https://open-telemetry.github.io/opentelemetry-helm-charts",
        "nvidia-dcgm": "https://nvidia.github.io/dcgm-exporter/helm-charts",
        "traefik": "https://traefik.github.io/charts",
        "cloudnative-pg": "https://cloudnative-pg.github.io/charts",
        "jetstack": "https://charts.jetstack.io",
        "seaweedfs-operator": "https://seaweedfs.github.io/seaweedfs-operator",
        "aquasecurity": "https://aquasecurity.github.io/helm-charts/",
    },
    "llm": {
        "open-webui": "https://open-webui.github.io/helm-charts",
        "qdrant": "https://qdrant.github.io/qdrant-helm",
    },
    "logging": {
        "grafana-community": "https://grafana-community.github.io/helm-charts",
    },
    "gitea": {
        "gitea-charts": "https://dl.gitea.com/charts/",
    },
    "chat": {
        "mattermost": "https://helm.mattermost.com",
    },
}
_HELM_REPOS_BY_STACK = HELM_REPOS_BY_STACK

_HELM_REPOS: dict[str, str] = {
    **_HELM_REPOS_BY_STACK["infra"],
    **_HELM_REPOS_BY_STACK["llm"],
    **_HELM_REPOS_BY_STACK["logging"],
    **_HELM_REPOS_BY_STACK["gitea"],
    **_HELM_REPOS_BY_STACK["chat"],
}


class StackRelease(TypedDict):
    """One Helm release that deploy-stack installs, as the Argo CD Application of the chart does."""

    name: str
    chart: str
    namespace: str
    # The values files and the chart version, which deploy-stack reads from the Argo CD
    # Application of the release in the environment tree, so each has one place. The values files
    # are in the order of the `valueFiles` of the Application: a later file overrides an earlier
    # one (#6680). The version pins the chart (#6060).
    values: NotRequired[list[str]]
    version: NotRequired[str]


HELM_RELEASES_BY_STACK: dict[str, list[StackRelease]] = {
    "infra": [
        # First: argocd's metrics.serviceMonitor, argo-workflows' controller.serviceMonitor,
        # pyroscope's serviceMonitor, qdrant's metrics.serviceMonitor and
        # llm/gateway/servicemonitor.yaml of the environment tree define ServiceMonitors,
        # and no other chart ships their CRD (k8s-monitoring 4.x dropped it).
        {
            "name": "prometheus-operator-crds",
            "chart": "prometheus-community/prometheus-operator-crds",
            "namespace": "monitoring",
        },
        # The database operator of every stack that holds a CloudNativePG Cluster: the gateway
        # database of `llm` and the Mattermost database of `chat`. Its podMonitor needs the CRD above.
        {
            "name": "cloudnative-pg",
            "chart": "cloudnative-pg/cloudnative-pg",
            "namespace": "cnpg-system",
        },
        # The TLS certificates of the Barman Cloud plugin. Its start-up check Job holds `--wait`
        # until the webhook answers, so the plugin chart below can create its Issuer.
        {
            "name": "cert-manager",
            "chart": "jetstack/cert-manager",
            "namespace": "cert-manager",
        },
        # The backup plugin of CloudNativePG runs in the operator's namespace, and its chart renders
        # cert-manager objects, so it comes after both releases above (#4764).
        {
            "name": "plugin-barman-cloud",
            "chart": "cloudnative-pg/plugin-barman-cloud",
            "namespace": "cnpg-system",
        },
        # The operator of the object store (#4750). Its chart issues the certificate of its
        # admission webhooks with cert-manager, so it comes after that release; the Seaweed CR of
        # the post-Helm path `object-store` needs its CRD.
        {
            "name": "seaweedfs-operator",
            "chart": "seaweedfs-operator/seaweedfs-operator",
            "namespace": "object-store",
            "values": ["object-store/operator-values.yaml"],
        },
        {
            "name": "argocd",
            "chart": "argo/argo-cd",
            "namespace": "argocd",
        },
        {
            "name": "argo-workflows",
            "chart": "argo/argo-workflows",
            "namespace": "argo-workflows",
        },
        {
            "name": "k8s-monitoring",
            "chart": "grafana/k8s-monitoring",
            "namespace": "monitoring",
        },
        {
            "name": "prometheus",
            "chart": "prometheus-community/prometheus",
            "namespace": "monitoring",
        },
        {
            "name": "grafana",
            "chart": "grafana-community/grafana",
            "namespace": "monitoring",
        },
        {
            "name": "dcgm-exporter",
            "chart": "nvidia-dcgm/dcgm-exporter",
            "namespace": "monitoring",
        },
        # tempo first: the collector's trace exporter has a Tempo to reach when it starts (#409)
        {
            "name": "tempo",
            "chart": "grafana-community/tempo",
            "namespace": "otel",
        },
        {
            "name": "otel-collector",
            "chart": "open-telemetry/opentelemetry-collector",
            "namespace": "otel",
        },
        {
            "name": "pyroscope",
            "chart": "grafana/pyroscope",
            "namespace": "monitoring",
        },
        {
            "name": "traefik",
            "chart": "traefik/traefik",
            "namespace": "kube-system",
        },
        # Continuous image vulnerability scanner for running third-party containers (#4998). Its
        # chart creates a ServiceMonitor, so it follows `prometheus-operator-crds`.
        {
            "name": "trivy-operator",
            "chart": "aquasecurity/trivy-operator",
            "namespace": "trivy-system",
        },
    ],
    "llm": [
        {
            "name": "open-webui",
            "chart": "open-webui/open-webui",
            "namespace": "llm",
        },
        {
            "name": "qdrant",
            "chart": "qdrant/qdrant",
            "namespace": "llm",
        },
    ],
    "logging": [
        {
            "name": "loki",
            "chart": "grafana-community/loki",
            "namespace": "logging",
        },
    ],
    # The internal forge and container registry (#1081). Its pod waits for Secret gitea-admin,
    # which the push of stack `gitea` writes before the chart installs.
    "gitea": [
        {
            "name": "gitea",
            "chart": "gitea-charts/gitea",
            "namespace": "gitea",
        },
    ],
    "chat": [
        {
            "name": "mattermost-operator",
            "chart": "mattermost/mattermost-operator",
            "namespace": "mattermost-operator",
        },
    ],
}

_HELM_RELEASES: list[StackRelease] = HELM_RELEASES_BY_STACK["infra"]

# The Argo CD Applications of the environment tree whose path sources deploy-stack builds and
# applies before the charts, after the paths below, and deletes in reverse order before them
# (#6681). Each build holds the objects that Argo CD applies from the source, such as those of a
# component or a base of another repository. The Applications come from the tree wherever it is.
APPLICATIONS_BY_STACK: dict[str, tuple[str, ...]] = {
    "infra": ("argocd", "otel"),
    "logging": ("logging",),
    "research": ("research",),
    "devops": ("agents",),
    "gitea": ("gitea-manifests",),
}

# Paths under --k8s-dir, the environment tree (#5131), applied right after the Secret push, before
# any chart: a directory with `kubectl apply -k` and a file with `kubectl apply -f`, in order, and
# deleted in reverse order before the charts uninstall. A path stays here only where the build of
# its Application holds objects that the path does not hold (#6681). `llm/gateway` is a
# kustomization: it generates the gateway's ConfigMap from its config.yaml with a content-hash
# name, so a changed config rolls the gateway (#1929).
MANIFESTS_BY_STACK: dict[str, list[Path]] = {
    "infra": [
        # The build of Application `argo-workflows-manifests` also holds the WorkflowTemplate of
        # `POST_HELM_BY_STACK`, which needs the CRD of the chart.
        Path("argo-workflows", "networkpolicy.yaml"),
    ],
    # The build of Application `llm` also holds the gateway database, the reranker and the
    # ServiceMonitor of `POST_HELM_BY_STACK`, which need the CRDs of the charts, and the CORS origins
    # of Open WebUI are in the build of Application `ingress`, which also owns the routes of each
    # service.
    "llm": [
        Path("llm", "networkpolicy.yaml"),
        Path("llm", "valkey"),
        Path("llm", "valkey-devops.yaml"),
        Path("llm", "profiles", "services.yaml"),
        Path("llm", "profiles", "ollama-profiles.yaml"),
        Path("llm", "tei-embedding.yaml"),
        Path("llm", "gateway"),
        # Open WebUI reads its CORS origins from this ConfigMap at start, so it goes before the
        # chart. Argo CD's `ingress` Application renders it beside the Ingress hosts (#5306).
        Path("ingress", "open-webui-origins.yaml"),
    ],
}

# The stacks whose product base, the folder `k8s/devops` that devops-cli ships (#5131), is a
# Kustomize kustomization. `deploy-stack` builds that folder and applies each object of the build,
# as Argo CD builds it, and `teardown-stack` deletes those objects in reverse (#8452). The
# kustomization is the one copy of the set of files of the base, so a new file needs no line here.
PRODUCT_BASE_STACKS: tuple[str, ...] = ("devops",)

# The kinds that the CRDs of a chart of a stack provide. `deploy-stack` applies each object of the
# product base of one of these kinds after the Helm releases of the selection, because its chart
# installs the CRD (#8452).
PRODUCT_BASE_POST_HELM_KINDS: frozenset[str] = frozenset({"WorkflowTemplate", "CronWorkflow"})

# Kustomizations under --k8s-dir that a native deploy applies with `kubectl apply -k` right after
# the root one, before any Secret or chart. The root leaves `monitoring` out so that Argo CD's
# `monitoring` Application alone owns its objects (#1279); a cluster without Argo CD gets the same
# kustomization from here: the namespace's perimeter (#913) and the Grafana dashboards (#1297).
KUSTOMIZATIONS_BY_STACK: dict[str, tuple[Path, ...]] = {
    "infra": (Path("monitoring"),),
}

# Paths under --k8s-dir applied after Helm releases install their CRDs (step 9) and deleted in
# reverse order before Helm releases uninstall: a directory goes through `_apply_kustomizations`
# (`kubectl apply -k`) and a file through `_apply_manifest_files` (`kubectl apply -f`) (#1367, #1391).
POST_HELM_BY_STACK: dict[str, tuple[Path, ...]] = {
    "infra": (Path("object-store"),),
    "llm": (
        Path("llm", "gateway-db.yaml"),
        # The file of the reranker also holds its PodMonitor.
        Path("llm", "tei-reranker.yaml"),
        Path("llm", "gateway", "servicemonitor.yaml"),
    ),
    "chat": (Path("mattermost"),),
}


# The Helm command that recovers each pending status, from `helm list --pending`, and the verb of
# its warning line. Helm holds three pending statuses, so the domain is closed (#8519).
_PENDING_RECOVERY_COMMANDS: dict[str, tuple[str, ...]] = {
    "pending-install": ("uninstall", "--wait", "--cascade", "foreground"),
    "pending-upgrade": ("rollback",),
    "pending-rollback": ("rollback",),
}
_RECOVERY_VERBS: dict[str, str] = {"rollback": "Rolling back", "uninstall": "Uninstalling"}

# The bound of each `helm upgrade`, `helm rollback` and `helm uninstall` child is three times
# `--timeout` plus this margin, because Helm can wait for more than one Kubernetes operation under
# one `--timeout`. It is a backstop and not a guarantee (#8519).
_HELM_CHILD_TIMEOUT_FACTOR: Final[int] = 3
_HELM_CHILD_TIMEOUT_MARGIN_SECONDS: Final[int] = 120


def _helm_child_timeout_seconds(timeout: str) -> float:
    """The child bound of one Helm command: three times `timeout` plus the margin."""
    return (
        _HELM_CHILD_TIMEOUT_FACTOR * durationpy.from_str(timeout).total_seconds()
        + _HELM_CHILD_TIMEOUT_MARGIN_SECONDS
    )


def _helm_timeout(value: str) -> str:
    """Refuse a `--timeout` that is no Go duration of more than zero, and write it in Go units."""
    try:
        parsed = durationpy.from_str(value)
    except durationpy.DurationError as exc:
        raise typer.BadParameter(ERRORS.k8s.helm_timeout_invalid.format(value=value)) from exc
    if parsed <= timedelta(0):
        raise typer.BadParameter(ERRORS.k8s.helm_timeout_invalid.format(value=value))
    return durationpy.to_str(parsed)


def _pending_helm_releases(
    releases: Sequence[StackRelease], helm_ctx: list[str]
) -> dict[tuple[str, str], str]:
    """Read the pending releases of each namespace of `releases`, with one read for each."""
    pending: dict[tuple[str, str], str] = {}
    for namespace in dict.fromkeys(release["namespace"] for release in releases):
        res = runtime._run_cmd(
            ["helm", "list", "-n", namespace, "--pending", "-o", "json", *helm_ctx],
            check=False,
            capture=True,
        )
        if res.returncode != 0 or not res.stdout.strip():
            raise _pending_read_failure(namespace, (res.stderr or res.stdout).strip())
        for name, status in _parse_pending_releases(namespace, res.stdout).items():
            pending[(namespace, name)] = status
    return pending


def _pending_read_failure(namespace: str, detail: str) -> KubernetesDeployError:
    """The error of a `helm list --pending` read that names no readable list of releases."""
    return KubernetesDeployError(
        ERRORS.k8s.helm_pending_read_failed.format(
            namespace=namespace, detail=detail or "the command printed no output"
        )
    )


def _parse_pending_releases(namespace: str, answer: str) -> dict[str, str]:
    """The status of each pending release that a `helm list --pending -o json` answer names."""
    try:
        items = json.loads(answer)
    except json.JSONDecodeError as exc:
        raise _pending_read_failure(namespace, f"the output is not JSON ({exc})") from exc
    if not isinstance(items, list):
        raise _pending_read_failure(namespace, f"the output is not a list of releases: {answer}")
    pending: dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict) or not all(
            isinstance(item.get(key), str) for key in ("name", "namespace", "status")
        ):
            raise _pending_read_failure(
                namespace, f"a release holds no name, namespace and status: {item}"
            )
        pending[item["name"]] = item["status"]
    return pending


def _recover_stuck_helm_release(
    release_name: str,
    namespace: str,
    status: str,
    *,
    helm_ctx: list[str],
    timeout: str,
    child_timeout: float,
) -> None:
    """Roll back or uninstall a release that Helm reports as pending, or raise on a failure."""
    command = _PENDING_RECOVERY_COMMANDS[status]
    print_warning(
        f"Helm release '{release_name}' in namespace '{namespace}' is stuck in "
        f"'{status}'. {_RECOVERY_VERBS[command[0]]} release before upgrade..."
    )
    res = runtime._run_cmd(
        [
            "helm",
            command[0],
            release_name,
            "-n",
            namespace,
            *command[1:],
            *helm_ctx,
            "--timeout",
            timeout,
        ],
        check=False,
        capture=True,
        timeout=child_timeout,
    )
    if res.returncode != 0:
        raise KubernetesDeployError(
            ERRORS.k8s.helm_recovery_failed.format(
                release=release_name,
                namespace=namespace,
                detail=(res.stderr or res.stdout).strip(),
            )
        )


def _get_openwebui_bootstrap_credentials() -> dict[str, str]:
    """Resolve OpenWebUI admin bootstrap credentials from environment or secure defaults."""
    env_password = os.environ.get("OPENWEBUI_ADMIN_PASSWORD")
    if not env_password:
        env_password = secrets.token_urlsafe(24)
    return {
        "email": os.environ.get("OPENWEBUI_ADMIN_EMAIL", "admin@localhost"),
        "name": os.environ.get("OPENWEBUI_ADMIN_NAME", "Admin"),
        "password": env_password,
    }


def _bootstrap_openwebui_account(
    context: str | None = None,
    email: str | None = None,
    name: str | None = None,
    password: str | None = None,
) -> tuple[bool, bool]:
    """Ensure Open-WebUI signups are enabled and a local admin account is bootstrapped.

    Returns:
        tuple[bool, bool]: (success, created) where created indicates whether a new admin
        account was inserted or an existing account was retained.
    """
    creds = _get_openwebui_bootstrap_credentials()
    admin_email = email or creds["email"]
    admin_name = name or creds["name"]
    admin_password = password or creds["password"]
    py_script = (
        "import sqlite3, uuid, time, json, bcrypt, os\n"  # noqa: S608  # parameterized sqlite3 queries in inline pod bootstrap script
        "db_path = '/app/backend/data/webui.db'\n"
        "if not os.path.exists(db_path):\n"
        "    exit(0)\n"
        "conn = sqlite3.connect(db_path)\n"
        "cur = conn.cursor()\n"
        "now = int(time.time())\n"
        "cur.execute('UPDATE config SET value = ?, updated_at = ? WHERE key = ?', (json.dumps(True), now, 'ui.enable_signup'))\n"
        "cur.execute('UPDATE config SET value = ?, updated_at = ? WHERE key = ?', (json.dumps('user'), now, 'ui.default_user_role'))\n"
        "cur.execute('SELECT COUNT(*) FROM \"user\"')\n"
        "count = cur.fetchone()[0]\n"
        "if count == 0:\n"
        "    uid = str(uuid.uuid4())\n"
        f"    hashed = bcrypt.hashpw({admin_password!r}.encode('utf-8'), bcrypt.gensalt(12)).decode('utf-8')\n"  # nosec B608  # Embedded admin bootstrap credentials in inline pod script
        "    cur.execute('INSERT INTO \"user\" (id, name, email, role, profile_image_url, last_active_at, updated_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)', "
        f"(uid, {admin_name!r}, {admin_email!r}, 'admin', '/user.png', now, now, now))\n"
        f"    cur.execute('INSERT INTO auth (id, email, password, active) VALUES (?, ?, ?, ?)', (uid, {admin_email!r}, hashed, 1))\n"
        "    print('CREATED')\n"
        "else:\n"
        "    cur.execute('UPDATE auth SET active = 1')\n"
        '    cur.execute(\'UPDATE "user" SET role = "admin" WHERE role = "pending"\')\n'
        "    print('EXISTING')\n"
        "conn.commit()\n"
    )
    pod_cmd = [
        "kubectl",
        "get",
        "pods",
        "-n",
        "llm",
        "-l",
        "app.kubernetes.io/name=open-webui",
        "--field-selector=status.phase=Running",
        "-o",
        "jsonpath={.items[0].metadata.name}",
    ]
    if context:
        pod_cmd.extend(["--context", context])
    res_pod = runtime._run_cmd(pod_cmd, check=False, capture=True)
    pod_name = (res_pod.stdout or "").strip()
    if not pod_name:
        return (False, False)

    exec_cmd = ["kubectl", "exec", "-i", "-n", "llm", pod_name]
    if context:
        exec_cmd.extend(["--context", context])
    exec_cmd.extend(["--", "python", "-"])
    res = runtime._run_cmd(exec_cmd, input=py_script, check=False, capture=True)
    created = "CREATED" in (res.stdout or "")
    return (res.returncode == 0, created)


def _mask_email_display(email: str) -> str:
    """Mask user email in CLI outputs to prevent leaking PII, while keeping local dev clear."""
    if email.endswith("@localhost") or email.endswith(".local") or email.endswith(".internal"):
        return email
    parts = email.split("@", 1)
    if len(parts) == 2:
        prefix = parts[0][:2] if len(parts[0]) > 2 else parts[0][:1]
        return f"{prefix}***@{parts[1]}"
    return "***"


@dry_run_class("request-plan")
def bootstrap_openwebui(
    email: Annotated[
        str,
        typer.Option(
            "--email",
            "-e",
            help="Email address for the local administrator account.",
        ),
    ] = "admin@localhost",
    password: Annotated[
        str | None,
        typer.Option(
            "--password",
            "-p",
            help="Password for administrator. If omitted, securely generated and stored in OS Keyring.",
        ),
    ] = None,
    name: Annotated[
        str,
        typer.Option(
            "--name",
            "-n",
            help="Full display name for the administrator.",
        ),
    ] = "Local Administrator",
    context: Annotated[
        str | None,
        typer.Option(
            "--context",
            "-c",
            help="Kubernetes context to target (defaults to config default or active).",
        ),
    ] = None,
    show_password: Annotated[
        bool,
        typer.Option(
            "--show-password",
            help="Display generated admin password in plain text instead of masking.",
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Bootstrap or activate a local administrator account for Open-WebUI."""
    creds = _get_openwebui_bootstrap_credentials()
    effective_password = password or creds["password"]
    raw_env_password = os.environ.get("OPENWEBUI_ADMIN_PASSWORD", "").strip()
    was_generated = password is None and not raw_env_password

    effective_context = runtime.resolve_effective_context(context)
    if effective_context:
        runtime._validate_kubeconfig_context_name(effective_context, "context")

    display_email = _mask_email_display(email)
    if dry_run or is_dry_run():
        render_dry_run_result(
            command="devops k8s bootstrap-openwebui",
            target=display_email,
            action="bootstrap_openwebui_admin",
            details={
                "email": display_email,
                "name": name,
                "context": effective_context,
            },
        )
        return

    print_info(f"Bootstrapping Open-WebUI local admin account ({display_email})...")
    ok, created = _bootstrap_openwebui_account(
        context=effective_context, email=email, name=name, password=effective_password
    )
    if ok:
        print_success(f"Open-WebUI admin account ready: [bold]{display_email}[/bold]")
        if created:
            from devops_cli.config.os_keyring import store_keyring_secret

            store_keyring_secret("openwebui_admin_password", effective_password)
            if was_generated:
                if show_password:
                    print_success(
                        f"Generated secure Open-WebUI admin password: [bold]{effective_password}[/bold]"
                    )
                else:
                    masked = effective_password[:3] + "..." + effective_password[-3:]
                    print_success(
                        f"Generated secure Open-WebUI admin password: [bold]{masked}[/bold] (use --show-password to reveal)"
                    )
        else:
            print_info(
                "Open-WebUI user database already initialized; existing admin credentials retained."
            )
    else:
        print_error(
            "Failed to bootstrap Open-WebUI account. Ensure the open-webui pod is running in namespace 'llm'."
        )
        raise typer.Exit(1)


def _require_helm_version() -> Version:
    """Ensure installed Helm is version 3.17 or later, returning the parsed version."""
    proc = runtime._run_cmd(
        ["helm", "version", "--template", "{{.Version}}"], check=False, capture=True
    )
    if proc.returncode != 0 or not proc.stdout:
        raise KubernetesDeployError("Helm CLI is required but failed to report its version.")
    raw_ver = proc.stdout.strip()
    ver_clean = raw_ver.lstrip("v")
    try:
        ver = Version(ver_clean)
    except InvalidVersion as exc:
        raise KubernetesDeployError(f"Could not parse Helm version: {raw_ver}.") from exc
    min_ver = Version(CONST_HELM_MIN_VERSION)
    if ver < min_ver:
        raise KubernetesDeployError(
            f"Helm {CONST_HELM_MIN_VERSION} or later is required; found {raw_ver}."
        )
    return ver


def _check_helm_version_for_deploy(all_releases: Sequence[StackRelease]) -> bool:
    """Verify Helm meets minimum version if releases are deployed, returning if Helm is v4+."""
    if not all_releases:
        return False
    try:
        helm_ver = _require_helm_version()
        return helm_ver.major >= 4
    except KubernetesDeployError as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from exc


def _build_helm_upgrade_cmd(
    release: StackRelease,
    helm_ctx: list[str],
    wait: bool,
    timeout: str,
    is_v4: bool,
) -> list[str]:
    """Construct helm upgrade --install command matching installed Helm capabilities."""
    helm_cmd = ["helm", "upgrade", "--install", "--take-ownership"]
    if is_v4:
        helm_cmd.append("--force-conflicts")
    helm_cmd.extend(
        [
            release["name"],
            release["chart"],
        ]
    )
    if version := release.get("version"):
        helm_cmd.extend(["--version", version])
    helm_cmd.extend(["--namespace", release["namespace"]])
    for values in release.get("values", []):
        helm_cmd.extend(["--values", values])
    helm_cmd.extend(helm_ctx)
    if wait:
        helm_cmd.extend(["--wait", "--timeout", timeout])
    return helm_cmd


def _is_cluster_argo_managed(effective_context: str | None = None) -> bool:
    """Check if the cluster is managed by Argo CD (Application 'cluster' exists in namespace 'argocd')."""
    svc = get_argo_crd_service(context=effective_context)
    try:
        svc.get_resource(CONST_ARGO_PLURAL_APPLICATIONS, "cluster", namespace="argocd")
        return True
    except ArgoResourceNotFoundError:
        return False


def _build_helm_repo_cmds(selected_stacks: Sequence[str]) -> list[list[str]]:
    """Build helm repo add and update commands for the selected stacks."""
    repos_to_add: dict[str, str] = {}
    for s_name in selected_stacks:
        repos_to_add.update(HELM_REPOS_BY_STACK.get(s_name, {}))
    if not repos_to_add:
        return []
    cmds: list[list[str]] = [
        ["helm", "repo", "add", repo_name, repo_url] for repo_name, repo_url in repos_to_add.items()
    ]
    cmds.append(["helm", "repo", "update"])
    return cmds


@dataclass
class _StepFailures:
    """Each failed step of a stack command, with its error, printed when it occurs."""

    failed: bool = False

    def add(self, step: str, error: str) -> None:
        self.failed = True
        print_error(f"Failed to {step}: {error}", prefix=False, safe=True)

    def record(self, step: str, result: subprocess.CompletedProcess[str]) -> None:
        if result.returncode == 0:
            return
        error = (result.stderr or result.stdout or "").strip() or f"exit code {result.returncode}"
        self.add(step, error)

    def exit_if_failed(self) -> None:
        if self.failed:
            raise typer.Exit(1)


def _deploy_helm_repos(selected_stacks: Sequence[str], failures: _StepFailures) -> None:
    """Add and update Helm repositories required for the selected stacks."""
    cmds = _build_helm_repo_cmds(selected_stacks)
    if not cmds:
        return
    print_info(MESSAGES.k8s.adding_helm_repos, prefix=False)
    for cmd in cmds[:-1]:
        result = runtime._run_cmd(cmd, check=False, capture=True)
        failures.record(f"add Helm repository {cmd[3]}", result)
    runtime._run_cmd(cmds[-1])


def _apply_single_manifest(
    manifest_path: str,
    kubectl_ctx: list[str],
    domain: str | None,
    failures: _StepFailures,
) -> None:
    """Apply one manifest file, rendering templates if a domain is available, or one kustomization
    directory with `kubectl apply -k`."""
    p = Path(manifest_path)
    if p.is_dir():
        print_info(f"[bold]Applying kustomization {p.name}...[/bold]", prefix=False)
        _apply_kustomizations([p], kubectl_ctx)
        return
    print_info(f"[bold]Applying manifest {p.name}...[/bold]", prefix=False)
    if domain and p.is_file():
        from devops_cli.k8s.template import render_manifest_template

        raw_text = p.read_text(encoding="utf-8")
        rendered = render_manifest_template(raw_text, domain=domain)
        if rendered != raw_text:
            result = runtime._run_cmd(
                ["kubectl", "apply", "-f", "-"] + kubectl_ctx,
                input=rendered,
                check=False,
                capture=True,
            )
            failures.record(f"apply manifest {p.name}", result)
            return
    result = runtime._run_cmd(
        ["kubectl", "apply", "-f", manifest_path] + kubectl_ctx, check=False, capture=True
    )
    failures.record(f"apply manifest {p.name}", result)


def _apply_manifest_files(
    manifests: Sequence[str],
    kubectl_ctx: list[str],
    domain: str | None = None,
    builds: Sequence[_PathBuild] = (),
    *,
    failures: _StepFailures,
) -> None:
    """Apply Kubernetes native manifest files, then the builds of path sources, rendering
    templates if a domain is resolved."""
    effective_domain = domain
    if not effective_domain:
        try:
            from devops_cli.k8s.template import resolve_template_domain

            effective_domain = resolve_template_domain()
        except Exception:  # noqa: BLE001
            effective_domain = None

    for manifest_path in manifests:
        _apply_single_manifest(manifest_path, kubectl_ctx, effective_domain, failures)
    for build in builds:
        _apply_build(build, kubectl_ctx, effective_domain)


def _apply_build(build: _PathBuild, kubectl_ctx: list[str], domain: str | None) -> None:
    """Apply the build of a path source with `kubectl apply -f -`, with the template domain
    replaced as in a manifest file, or exit with kubectl's reason. A build with no object is not
    applied (#6681)."""
    if build.text is None or not build.objects():
        return
    print_info(
        f"[bold]Applying the build of Application {build.application} ({build.path})...[/bold]",
        prefix=False,
    )
    text = build.text
    if domain:
        from devops_cli.k8s.template import render_manifest_template

        text = render_manifest_template(text, domain=domain)
    res = runtime._run_cmd(
        ["kubectl", "apply", "-f", "-"] + kubectl_ctx, input=text, check=False, capture=True
    )
    if res.returncode != 0:
        print_error(
            f"Could not apply the build of Application {build.application} ({build.path}): "
            f"{(res.stderr or res.stdout).strip()}",
            prefix=False,
        )
        raise typer.Exit(1)


def _delete_build(build: _PathBuild, kubectl_ctx: list[str], failures: _StepFailures) -> None:
    """Delete the objects of the build of a path source with `kubectl delete -f -`, or record the
    failure with kubectl's reason, so the teardown goes on to the other objects (#6681)."""
    if build.text is None or not build.objects():
        return
    print_info(
        f"[bold]Deleting the build of Application {build.application} ({build.path})...[/bold]",
        prefix=False,
    )
    res = runtime._run_cmd(
        ["kubectl", "delete", "-f", "-", "--ignore-not-found"] + kubectl_ctx,
        input=build.text,
        check=False,
        capture=True,
    )
    failures.record(f"delete the build of Application {build.application} ({build.path})", res)


def _install_single_release(
    release: StackRelease,
    helm_ctx: list[str],
    wait: bool,
    timeout: str,
    *,
    failures: _StepFailures,
    is_v4: bool,
    pending: Mapping[tuple[str, str], str],
    unready_nodes: Sequence[str] = (),
) -> None:
    """Install or upgrade a single Helm release after recovering its pending state if stuck."""
    effective_wait = wait
    if wait and unready_nodes and release["name"] in CONST_HELM_DAEMONSET_RELEASES:
        print_warning(
            f"Cluster has unready nodes ({', '.join(unready_nodes)}). Skipping Helm '--wait' for DaemonSet release '{release['name']}'."
        )
        effective_wait = False
    child_timeout = _helm_child_timeout_seconds(timeout)
    status = pending.get((release["namespace"], release["name"]))
    if status is not None:
        _recover_stuck_helm_release(
            release["name"],
            release["namespace"],
            status,
            helm_ctx=helm_ctx,
            timeout=timeout,
            child_timeout=child_timeout,
        )
    print_info(f"[bold]Installing {release['name']}...[/bold]", prefix=False)
    helm_cmd = _build_helm_upgrade_cmd(release, helm_ctx, effective_wait, timeout, is_v4=is_v4)
    result = runtime._run_cmd(helm_cmd, check=False, capture=True, timeout=child_timeout)
    if result.returncode != 0:
        failures.record(f"install {release['name']}", result)
    else:
        print_success(f"{release['name']} installed")


def _post_deploy_networking(
    stack: str,
    effective_context: str | None,
    port_forward: bool,
    configure_urls: bool,
) -> None:
    """Handle optional port-forwarding and service URL configuration."""
    if port_forward:
        net.port_forward(
            stack=stack,
            context=effective_context,
            update_config=configure_urls,
        )
    elif configure_urls:
        net.configure_urls(stack=stack, context=effective_context)


def _report_credential_sync(results: Mapping[str, CredentialSync]) -> bool:
    """Print one line for each credential of a sync; return False when a step failed."""
    from devops_cli.k8s.credentials import SyncState

    succeeded = True
    for name, outcome in results.items():
        label = name.replace("_", " ").title()
        match outcome.state:
            case SyncState.SYNCED:
                print_success(f"{label} credentials securely stored in OS Keyring.")
            case SyncState.MISSING if name == "grafana":
                print_info(MESSAGES.k8s.grafana_password_missing, prefix=False)
            case SyncState.MISSING:
                print_info(
                    f"{name.capitalize()} secret not found in active cluster.",
                    prefix=False,
                )
            case SyncState.FAILED:
                print_error(f"{label}: {outcome.cause}", prefix=False)
                succeeded = False
            case _:
                assert_never(outcome.state)
    return succeeded


def _post_deploy_credentials(
    selected_stacks: Sequence[str],
    effective_context: str | None,
) -> None:
    """Sync credentials to OS Keyring and display service endpoints."""
    if "infra" in selected_stacks:
        from devops_cli.k8s.credentials import sync_k8s_credentials

        infra_stack = "infra"
        _report_credential_sync(sync_k8s_credentials(context=effective_context, stack=infra_stack))
        print_info(
            "[muted]Tempo HTTP API: http://localhost:3200 (namespace: otel)[/muted]",
            prefix=False,
        )
        print_info(
            "[muted]Tempo OTLP Traces: localhost:4317 (gRPC) / localhost:4318 (HTTP)[/muted]",
            prefix=False,
        )
        print_info(
            "[muted]Pyroscope UI: http://localhost:4040 (namespace: monitoring)[/muted]",
            prefix=False,
        )
    if "llm" in selected_stacks:
        _bootstrap_openwebui_account(context=effective_context)
        print_info(
            "[muted]Ollama: http://localhost:11434 (namespace: ollama)[/muted]", prefix=False
        )
        print_info(
            "[muted]Open-WebUI: http://localhost:3000 (Admin: admin@localhost | Sign-ups: enabled)[/muted]",
            prefix=False,
        )
        print_info(
            "[muted]Qdrant Vector DB: http://localhost:6333 (HTTP) / :6334 (gRPC)[/muted]",
            prefix=False,
        )
        print_info("[muted]Valkey Cache: localhost:6379 (namespace: llm)[/muted]", prefix=False)
    if "devops" in selected_stacks:
        k_ctx = ["--context", effective_context] if effective_context else []
        runtime._run_cmd(
            ["kubectl", "rollout", "restart", "deploy/roadmap-service", "-n", "devops"] + k_ctx,
            check=False,
        )
        print_info(
            "[muted]Roadmap Service: http://localhost:8000 (namespace: devops)[/muted]",
            prefix=False,
        )


def _push_stacks_for(selected_stacks: Sequence[str], context: str | None) -> list[str]:
    """The base rows, the deployed stacks' and each detached stack whose namespace exists.

    Detached stacks are pushed only where their namespace exists and they were not explicitly selected.
    """
    try:
        detached = [
            name
            for name in DETACHED_STACKS
            if name not in selected_stacks and namespace_exists(name, context)
        ]
    except ClusterSecretPushError as exc:
        print_error(MESSAGES.k8s.push_failed.format(reason=str(exc)), prefix=False, safe=True)
        raise typer.Exit(1) from exc
    return [BASE_STACK, *selected_stacks, *detached]


def _dry_run_secrets(
    selected_stacks: Sequence[str], push_secrets: bool, env: EnvironmentTree | None = None
) -> list[str]:
    """The Secrets and key names a deploy would push, from the table alone, running nothing.

    A detached stack's rows are pushed only where its namespace exists, which a dry run does
    not ask the cluster, so they are listed with that condition. No value is listed.
    """
    if not push_secrets:
        return []
    detached = set(DETACHED_STACKS) - set(selected_stacks)
    table = load_cluster_secrets_table(env=env)
    return [
        f"{secret.ref}: {', '.join(entry.key for entry in secret.entries)}"
        + (f" (if namespace {secret.namespace} exists)" if secret.stack in detached else "")
        for secret in secrets_for_stacks([BASE_STACK, *selected_stacks, *detached], table=table)
    ]


def _verify_cluster_ready(effective_context: str | None) -> None:
    """Verify cluster reachability before deployment, exiting if unreachable."""
    if not runtime._cluster_reachable(context=effective_context):
        print_error(MESSAGES.k8s.cluster_not_reachable, prefix=False)
        if not effective_context or effective_context.strip().lower() == "minikube":
            print_info(MESSAGES.k8s.start_minikube_tip, prefix=False)
        raise typer.Exit(1)


def _render_devops_configmap(product: Path) -> str:
    """ConfigMap devops-cli-config rendered from the active config, or exit naming what is missing."""
    return _render_from_active_config(
        product, CONST_K8S_DEVOPS_CONFIGMAP, render_active_devops_configmap
    )


def _render_sandbox_configmap(product: Path) -> str:
    """ConfigMap devops-cli-config-sandbox rendered from the active config with no credential key,
    or exit naming what is missing (#4147)."""
    return _render_from_active_config(
        product, CONST_K8S_DEVOPS_SANDBOX_CONFIGMAP, render_active_devops_sandbox_configmap
    )


def _render_devops_configmaps(product: Path) -> tuple[str, str]:
    """ConfigMap devops-cli-config and its credential-free copy (#4147)."""
    return _render_devops_configmap(product), _render_sandbox_configmap(product)


def _render_from_active_config(product: Path, name: str, render: Callable[[Path], str]) -> str:
    """A ConfigMap that `render` makes from the active config, or exit naming what is missing."""
    try:
        return render(product)
    except (FileNotFoundError, KubernetesContextError, ValidationError) as exc:
        print_error(f"Cannot render ConfigMap {name}: {exc}", prefix=False)
        raise typer.Exit(1) from exc


def _apply_rendered(manifest: str, what: str, kubectl_ctx: list[str]) -> None:
    """Apply a manifest rendered in memory, or exit with kubectl's reason."""
    res = runtime._run_cmd(
        ["kubectl", "apply", "-f", "-"] + kubectl_ctx,
        input=manifest,
        check=False,
        capture=True,
    )
    if res.returncode != 0:
        print_error(
            f"Failed to apply {what}: {(res.stderr or res.stdout).strip()}",
            prefix=False,
        )
        raise typer.Exit(1)
    print_success(f"{what} applied from the active config")


def _read_live_configmap_data(name: str, kubectl_ctx: list[str]) -> dict[str, Any] | None:
    """Return the live ConfigMap's `data` mapping, or `None` when absent on the cluster."""
    res = runtime._run_cmd(
        [
            "kubectl",
            "get",
            "configmap",
            name,
            "-n",
            CONST_K8S_DEVOPS_NAMESPACE,
            "-o",
            "json",
            *kubectl_ctx,
        ],
        check=False,
        capture=True,
    )
    if res.returncode != 0:
        combined = f"{res.stderr or ''}\n{res.stdout or ''}".lower()
        if "notfound" in combined or "not found" in combined:
            return None
        print_error(
            f"Failed to read ConfigMap {name}: {(res.stderr or res.stdout).strip()}",
            prefix=False,
        )
        raise typer.Exit(1)
    if not res.stdout.strip():
        return None
    payload = json.loads(res.stdout)
    data = payload.get("data")
    return dict(data) if isinstance(data, dict) else {}


def _patch_devops_configmap_history(
    record: DevopsConfigMapChangeRecord, kubectl_ctx: list[str]
) -> None:
    """Create `devops-cli-config-changes` if absent and merge-patch the change entry (#5221)."""
    live_history = _read_live_configmap_data(CONST_K8S_DEVOPS_CONFIGMAP_HISTORY, kubectl_ctx)
    if live_history is None:
        _apply_rendered(
            build_devops_configmap_history_manifest(),
            f"ConfigMap {CONST_K8S_DEVOPS_CONFIGMAP_HISTORY}",
            kubectl_ctx,
        )
        live_history = {}
    patch_json = build_devops_configmap_history_patch(record, live_history)
    res = runtime._run_cmd(
        [
            "kubectl",
            "patch",
            "configmap",
            CONST_K8S_DEVOPS_CONFIGMAP_HISTORY,
            "-n",
            CONST_K8S_DEVOPS_NAMESPACE,
            "--type",
            "merge",
            "-p",
            patch_json,
            *kubectl_ctx,
        ],
        check=False,
        capture=True,
    )
    if res.returncode != 0:
        print_error(
            f"Failed to patch ConfigMap {CONST_K8S_DEVOPS_CONFIGMAP_HISTORY}: "
            f"{(res.stderr or res.stdout).strip()}",
            prefix=False,
        )
        raise typer.Exit(1)


def _apply_devops_configmap(
    config_map: str | None,
    sandbox_config_map: str | None,
    product: Path | None,
    kubectl_ctx: list[str],
    *,
    reason: str | None = None,
) -> None:
    """Apply `devops-cli-config`, its sandbox copy, and record any change (#5221)."""
    record = None
    if config_map is not None:
        live_data = _read_live_configmap_data(CONST_K8S_DEVOPS_CONFIGMAP, kubectl_ctx)
        commit = read_devops_configmap_template_commit(product) if product is not None else ""
        manifest, record = build_devops_configmap_change(
            config_map, live_data, config_template_commit=commit, reason=reason
        )
        _apply_rendered(manifest, f"ConfigMap {CONST_K8S_DEVOPS_CONFIGMAP}", kubectl_ctx)
    if sandbox_config_map is not None:
        _apply_rendered(
            sandbox_config_map, f"ConfigMap {CONST_K8S_DEVOPS_SANDBOX_CONFIGMAP}", kubectl_ctx
        )
    if record is not None:
        _patch_devops_configmap_history(record, kubectl_ctx)
        emit_devops_configmap_changed_log(record)


def _apply_kustomizations(kustomizations: Sequence[Path], kubectl_ctx: list[str]) -> None:
    """Apply each kustomization directory with `kubectl apply -k`, in order. kubectl clones each
    remote base into `TMPDIR`, so each apply gets a private one (#9775)."""
    for kustomization in kustomizations:
        runtime._run_cmd(
            ["kubectl", "apply", "-k", str(kustomization)] + kubectl_ctx, private_tmpdir=True
        )


def _warn_about_gpu_placement(env: EnvironmentTree, context: str | None) -> None:
    """Warn about every GPU node no Ollama tier accepts, and say so when none is placed.

    The accepted labels come from the tiers' own node affinity. The deploy goes on in every
    case: a cluster with no usable GPU label still gets the stack's other workloads (#1367).
    """
    nodes = runtime._read_nodes(context)
    if nodes is None:
        print_warning(MESSAGES.k8s.gpu_nodes_unreadable)
        return
    tiers = ollama_tiers(env.ollama_profiles)
    for warning in placement_warnings(nodes, tiers):
        print_warning(warning)


def _warn_about_version_skew(context: str | None) -> None:
    """Warn when kubectl version skew exceeds the Kubernetes version skew policy."""
    from devops_cli.k8s.doctor import check_kubectl_version_skew, kubectl_client_version
    from devops_cli.k8s.service import KubernetesService

    server_ver = KubernetesService.get_instance().server_version(context=context)
    if not server_ver:
        return
    warning = check_kubectl_version_skew(server_ver, kubectl_client_version())
    if warning:
        print_warning(warning)


def _cluster_serves_kind(api_version: str, kind: str, kubectl_ctx: list[str]) -> bool:
    """Return whether the cluster serves the specified apiVersion and kind."""
    api_group = api_version.split("/")[0] if "/" in api_version else ""
    cmd = ["kubectl", "api-resources"]
    if api_group:
        cmd.append(f"--api-group={api_group}")
    cmd.extend(kubectl_ctx)
    res = runtime._run_cmd(cmd, check=False, capture=True)
    for line in res.stdout.splitlines():
        tokens = line.split()
        if len(tokens) >= 4 and tokens[0] != "NAME":
            line_kind = tokens[-1]
            line_api_version = tokens[-3]
            if line_kind == kind and (
                line_api_version == api_version
                or (api_group and line_api_version == api_version.split("/")[-1])
            ):
                return True
    return False


def _unserved_manifest_kinds(path: Path, kubectl_ctx: list[str]) -> list[tuple[str, str]]:
    """Return distinct (apiVersion, kind) pairs in the manifest that the cluster does not serve."""
    if not path.is_file():
        return []
    import yaml

    try:
        content = path.read_text(encoding="utf-8")
        docs = yaml.safe_load_all(content)
        pairs: list[tuple[str, str]] = []
        for doc in docs:
            if isinstance(doc, dict):
                api_version = doc.get("apiVersion")
                kind = doc.get("kind")
                if (
                    isinstance(api_version, str)
                    and isinstance(kind, str)
                    and (api_version, kind) not in pairs
                ):
                    pairs.append((api_version, kind))
        return [
            (api_version, kind)
            for api_version, kind in pairs
            if not _cluster_serves_kind(api_version, kind, kubectl_ctx)
        ]
    except yaml.YAMLError, OSError:
        return []


def _apply_post_helm_paths(
    paths: Sequence[Path],
    kubectl_ctx: list[str],
    domain: str | None = None,
    *,
    failures: _StepFailures,
) -> None:
    """Apply post-Helm kustomizations (`-k`) and manifest files (`-f`), in order (#1367, #1391)."""
    for path in paths:
        if path.is_dir() or not path.suffix:
            _apply_kustomizations([path], kubectl_ctx)
        else:
            unserved = _unserved_manifest_kinds(path, kubectl_ctx)
            if unserved:
                for api_version, kind in unserved:
                    print_warning(
                        MESSAGES.k8s.post_helm_apply_failed.format(
                            path=path.name, kind=kind, api_version=api_version
                        )
                    )
                continue
            _apply_manifest_files([str(path)], kubectl_ctx, domain=domain, failures=failures)


def _delete_post_helm_paths(paths: Sequence[Path], kubectl_ctx: list[str]) -> None:
    """Delete post-Helm kustomizations (`-k`) and manifest files (`-f`) before Helm uninstalls."""
    for path in paths:
        if path.is_dir() or not path.suffix:
            flag = "-k"
        else:
            unserved = _unserved_manifest_kinds(path, kubectl_ctx)
            if unserved:
                for api_version, kind in unserved:
                    print_warning(
                        MESSAGES.k8s.post_helm_delete_skipped.format(
                            path=path.name, kind=kind, api_version=api_version
                        )
                    )
                continue
            flag = "-f"
        print_info(f"[bold]Deleting {path.name}...[/bold]", prefix=False)
        runtime._run_cmd(
            ["kubectl", "delete", flag, str(path), "--ignore-not-found"] + kubectl_ctx,
            private_tmpdir=flag == "-k",
        )


def _documents(text: str) -> list[dict[str, Any]]:
    """The documents of the YAML stream `text`, in their order, read with the safe loader of the
    project."""
    import yaml

    from devops_cli.core.serialization import YAML_SAFE_LOADER

    return [doc for doc in yaml.load_all(text, Loader=YAML_SAFE_LOADER) if isinstance(doc, dict)]


def _object_labels(documents: Sequence[Mapping[str, Any]]) -> list[str]:
    """Each of `documents`, in its order, as `<kind> <namespace>/<name>`, or as `<kind> <name>` for
    an object with no namespace: an object of the cluster scope, or an object that kubectl applies
    in the namespace of the context. Strings keep the list inside the nesting depth of the details
    of a dry run."""
    labels = []
    for document in documents:
        metadata = document.get("metadata") or {}
        scope = f"{metadata['namespace']}/" if metadata.get("namespace") else ""
        labels.append(f"{document.get('kind')} {scope}{metadata.get('name')}")
    return labels


def _yaml_stream(documents: Sequence[Mapping[str, Any]]) -> str:
    """`documents` as one YAML stream, in their order and with no key sorted."""
    import yaml

    return yaml.safe_dump_all(list(documents), sort_keys=False)


@dataclass(frozen=True)
class _ProductBaseBuild:
    """The build of the product base of a stack, split by kind (#8452): the documents that
    `deploy-stack` applies before the Helm step, the documents of a kind that a chart of the stack
    provides, and the error of a failed build of a dry run as one line. A dry run builds the folder
    with no route to a host that is not a loopback address, so a build of a remote base fails and
    lists no object."""

    before_helm: tuple[dict[str, Any], ...] = ()
    after_helm: tuple[dict[str, Any], ...] = ()
    failure: str | None = None

    def details(self) -> dict[str, list[str] | None]:
        """The objects of each part in the order of the build, or None for each part when the
        build failed."""
        if self.failure is not None:
            return {"before_helm": None, "after_helm": None}
        return {
            "before_helm": _object_labels(self.before_helm),
            "after_helm": _object_labels(self.after_helm),
        }

    def deletes(self) -> list[str] | None:
        """Each object in the order of the deletes of `teardown-stack`: the part that waits for
        the Helm step first, then the other part, each in the reverse of its own order."""
        if self.failure is not None:
            return None
        return [
            *_object_labels(self.after_helm)[::-1],
            *_object_labels(self.before_helm)[::-1],
        ]


def _product_base_build(product: Path, *, dry_run: bool) -> _ProductBaseBuild:
    """The build of the product base `product` with `kubectl kustomize`, as Argo CD builds it,
    split by kind (#8452).

    A dry run builds the folder as a local read with no route to a host that is not a loopback
    address, so a build of a remote base sends no request, fails, and gives its error as one line
    while the dry run goes on. The real run builds with the normal environment and stops on it.
    """
    try:
        text = build_manifest_path(product, local_read=True, offline=dry_run)
    except KubernetesContextError as exc:
        if not dry_run:
            raise
        return _ProductBaseBuild(failure=_error_line(str(exc)))
    documents = _documents(text)
    return _ProductBaseBuild(
        before_helm=tuple(
            document
            for document in documents
            if document.get("kind") not in PRODUCT_BASE_POST_HELM_KINDS
        ),
        after_helm=tuple(
            document
            for document in documents
            if document.get("kind") in PRODUCT_BASE_POST_HELM_KINDS
        ),
    )


def _product_base_of(
    selected_stacks: Sequence[str], product: Path, *, dry_run: bool
) -> _ProductBaseBuild:
    """The build of the product base of a selection that holds a stack with one, or no build."""
    if not any(stack in PRODUCT_BASE_STACKS for stack in selected_stacks):
        return _ProductBaseBuild()
    return _product_base_build(product, dry_run=dry_run)


def _apply_product_base(
    documents: Sequence[Mapping[str, Any]], kubectl_ctx: list[str], domain: str | None
) -> None:
    """Apply the objects of the build of the product base with `kubectl apply -f -`, with the
    template domain replaced as in a manifest file, or exit with kubectl's reason. A part with no
    object is not applied (#8452)."""
    if not documents:
        return
    print_info(
        f"[bold]Applying the product base ({len(documents)} objects)...[/bold]", prefix=False
    )
    text = _yaml_stream(documents)
    if domain:
        from devops_cli.k8s.template import render_manifest_template

        text = render_manifest_template(text, domain=domain)
    res = runtime._run_cmd(
        ["kubectl", "apply", "-f", "-"] + kubectl_ctx, input=text, check=False, capture=True
    )
    if res.returncode != 0:
        print_error(
            f"Could not apply the product base: {(res.stderr or res.stdout).strip()}", prefix=False
        )
        raise typer.Exit(1)


def _served_documents(
    documents: Sequence[Mapping[str, Any]],
    kubectl_ctx: list[str],
    warning: Callable[[str, str], str],
) -> list[Mapping[str, Any]]:
    """The objects of `documents` whose kind the cluster serves, and the warning of each kind that
    it does not serve, as `warning(api_version, kind)`."""
    served: list[Mapping[str, Any]] = []
    checked: dict[tuple[str, str], bool] = {}
    for document in documents:
        pair = (str(document.get("apiVersion") or ""), str(document.get("kind") or ""))
        if pair not in checked:
            checked[pair] = _cluster_serves_kind(*pair, kubectl_ctx)
        if checked[pair]:
            served.append(document)
    for (api_version, kind), is_served in checked.items():
        if not is_served:
            print_warning(warning(api_version, kind))
    return served


def _apply_product_base_after_helm(
    documents: Sequence[Mapping[str, Any]], kubectl_ctx: list[str], domain: str | None
) -> None:
    """Apply the objects of the build of the product base that wait for the Helm step, with the
    warning and the skip of `_apply_post_helm_paths` for each kind that the cluster does not serve,
    so a cluster without the chart still gets the rest (#8452)."""
    served = _served_documents(
        documents,
        kubectl_ctx,
        lambda api_version, kind: MESSAGES.k8s.post_helm_apply_failed.format(
            path="the product base", kind=kind, api_version=api_version
        ),
    )
    _apply_product_base(served, kubectl_ctx, domain)


def _delete_product_base(
    documents: Sequence[Mapping[str, Any]], kubectl_ctx: list[str], failures: _StepFailures
) -> None:
    """Delete the objects of the build of the product base in the reverse of their order with
    `kubectl delete -f -`, or record the failure with kubectl's reason, so the teardown goes on to
    the other objects (#8452)."""
    if not documents:
        return
    print_info(
        f"[bold]Deleting the product base ({len(documents)} objects)...[/bold]", prefix=False
    )
    res = runtime._run_cmd(
        ["kubectl", "delete", "-f", "-", "--ignore-not-found"] + kubectl_ctx,
        input=_yaml_stream(list(documents)[::-1]),
        check=False,
        capture=True,
    )
    failures.record("delete the product base", res)


@dataclass(frozen=True)
class _PathBuild:
    """The build of one path source of an Argo CD Application, which deploy-stack applies before
    the charts (#6681): the Application, the `path` of the source, and the text of the build. The
    text is None in a dry run that would fetch the repository of the source, and in a dry run
    whose build failed, such as one that would fetch a remote target: `failure` gives the error
    of that build as one line."""

    application: str
    path: str
    text: str | None
    failure: str | None = None

    def objects(self) -> list[str] | None:
        """Each object of the build, in its order, as `<kind> <namespace>/<name>`, or as
        `<kind> <name>` for an object with no namespace in the build: an object of the cluster
        scope, or an object that kubectl applies in the namespace of the context. None with no
        build. Strings keep the list inside the nesting depth of the details of a dry run."""
        if self.text is None:
            return None
        return _object_labels(_documents(self.text))

    @property
    def label(self) -> str:
        """The key of the build in the details of a dry run: `<application>: <path>`."""
        return f"{self.application}: {self.path}"


def _path_builds(
    selected_stacks: Sequence[str], env: EnvironmentTree, trees: SourceTrees
) -> list[_PathBuild]:
    """The build of each path source of each Application that `APPLICATIONS_BY_STACK` names for
    `selected_stacks`, in their order, from the sources of `trees` (#6681). A build of a folder is
    a local read, so a dry run builds it too, with no route to a host that is not a loopback
    address. A dry run builds no source of another repository.

    Raises:
        KubernetesDeployError: `env` holds no Application of a name of the table.
        ApplicationSourceError: a path source goes out of the folder of its repository.
    """
    wanted = [
        (stack, name) for stack in selected_stacks for name in APPLICATIONS_BY_STACK.get(stack, ())
    ]
    if not wanted:
        return []
    applications = discover_argocd_applications(env.application_dirs)
    builds: list[_PathBuild] = []
    for stack, name in wanted:
        doc = applications.get(name)
        if doc is None:
            folders = ", ".join(str(folder) for folder in env.application_dirs)
            raise KubernetesDeployError(
                ERRORS.k8s.application_not_found.format(
                    folders=folders, application=name, stack=stack
                ),
                chart_or_manifest=name,
                exit_code=1,
            )
        builds.extend(
            _path_build(name, source, trees)
            for source in application_sources(doc)
            if "path" in source
        )
    return builds


def _path_build(application: str, source: Mapping[str, Any], trees: SourceTrees) -> _PathBuild:
    """The build of the path source `source` of `application`. A dry run builds the folder with
    `CONST_K8S_KUSTOMIZE_OFFLINE_ENV`, so a remote target at a host that is not a loopback address
    fails the build at once and sends no request. Go still sends a download of a loopback address.
    A failed build of a dry run gives no text, only its error as one line, and the dry run goes on;
    the real run stops on it (#6681)."""
    folder = path_source_folder(trees, source)
    path = str(source["path"])
    if folder is None:
        return _PathBuild(application, path, None)
    if not trees.dry_run:
        return _PathBuild(application, path, build_manifest_path(folder, local_read=True))
    try:
        text = build_manifest_path(folder, local_read=True, offline=True)
    except KubernetesContextError as exc:
        return _PathBuild(application, path, None, _error_line(str(exc)))
    return _PathBuild(application, path, text)


def _error_line(error: str) -> str:
    """The error of kubectl in `error` as one line, from its prefix `error: ` to its end, or all
    of `error` when kubectl gave no such prefix. A warning of Kustomize can come before the error,
    such as the warning for a `git::` URL. The error of a builtin transformer holds its config on
    lines of its own, and the cause, such as the error of the proxy, comes last (#6681)."""
    start = error.find(CONST_KUBECTL_ERROR_PREFIX)
    return " ".join(error[max(start, 0) :].split())


def _tree_paths(env: EnvironmentTree, paths: Sequence[Path]) -> list[Path]:
    """Each of `paths`, a path of the stack tables, in the tree `env`. A dry run that lists a
    file that is not there, and a teardown that ignores it, would report success (#7290).

    Raises:
        ConfigurationError: the tree lacks one of them.
    """
    return [env.require(env.path(path)) for path in paths]


def _collect_deploy_targets(
    selected_stacks: Sequence[str], env: EnvironmentTree, trees: SourceTrees
) -> tuple[list[StackRelease], list[str], list[Path], list[Path]]:
    """Collect Helm releases, pre-Helm manifests, kustomizations, and post-Helm paths for stacks:
    the environment paths under `env`, and the values files that the Applications of `env` name,
    in the sources of `trees`.

    Raises:
        ConfigurationError: `env` lacks a path of a stack.
    """
    all_releases: list[StackRelease] = []
    all_manifests: list[str] = []
    all_kustomizations: list[Path] = []
    all_post_helm: list[Path] = []
    sources = chart_sources(env.application_dirs)
    for s_name in selected_stacks:
        all_releases.extend(
            _release_at(release, env, sources, trees)
            for release in HELM_RELEASES_BY_STACK.get(s_name, [])
        )
        all_manifests.extend(str(p) for p in _tree_paths(env, MANIFESTS_BY_STACK.get(s_name, [])))
        all_kustomizations.extend(_tree_paths(env, KUSTOMIZATIONS_BY_STACK.get(s_name, ())))
        all_post_helm.extend(_tree_paths(env, POST_HELM_BY_STACK.get(s_name, ())))
    return all_releases, all_manifests, all_kustomizations, all_post_helm


def _release_at(
    release: StackRelease,
    env: EnvironmentTree,
    sources: Mapping[str, ChartSource],
    trees: SourceTrees,
) -> StackRelease:
    """`release` with the chart version and the values files of its Application in `env`
    (`sources`, by the name of the Application). Each values file is a path in the source that it
    names (`trees`), in the order of the Application (#6680)."""
    source = sources.get(release["name"])
    if source is None:
        folders = ", ".join(str(folder) for folder in env.application_dirs)
        raise KubernetesDeployError(
            ERRORS.k8s.chart_version_not_pinned.format(folders=folders, release=release["name"]),
            chart_or_manifest=release["chart"],
            exit_code=1,
        )
    return StackRelease(
        name=release["name"],
        chart=release["chart"],
        namespace=release["namespace"],
        values=[str(trees.value_file(values, source.refs)) for values in source.value_files],
        version=source.version,
    )


def _source_trees(env: EnvironmentTree, workdir: Path, *, dry_run: bool) -> SourceTrees:
    """The git sources of the Applications of `env`, with each fetch in `workdir`, or only its
    commands in a dry run. The checkout of `env` is relative to the current folder when the root
    of `env` is, so a relative root gives relative values files, as it gives relative manifests
    (`tree_at`)."""
    checkout = env.repo if env.root.is_absolute() else Path(os.path.relpath(env.repo))
    return SourceTrees(checkout, repository_origin(env.repo), workdir, dry_run=dry_run)


def _collect_teardown_targets(
    selected_stacks: Sequence[str], env: EnvironmentTree
) -> tuple[list[StackRelease], list[Path], list[str]]:
    """Collect Helm uninstalls, post-Helm deletes, and manifest deletes in reverse stack order.

    Raises:
        ConfigurationError: `env` lacks a path of a stack.
    """
    all_uninstalls: list[StackRelease] = []
    all_post_helm_deletes: list[Path] = []
    all_manifest_deletes: list[str] = []
    for s_name in reversed(selected_stacks):
        all_uninstalls.extend(
            release
            for release in reversed(HELM_RELEASES_BY_STACK.get(s_name, []))
            if release["name"] not in CONST_HELM_TEARDOWN_RETAINED_RELEASES
        )
        all_post_helm_deletes.extend(_tree_paths(env, POST_HELM_BY_STACK.get(s_name, ()))[::-1])
        all_manifest_deletes.extend(
            str(p) for p in _tree_paths(env, MANIFESTS_BY_STACK.get(s_name, []))[::-1]
        )
    return all_uninstalls, all_post_helm_deletes, all_manifest_deletes


def _stack_roots(
    k8s_dir: Path | None, product_dir: Path | None, selected_stacks: Sequence[str]
) -> tuple[EnvironmentTree, Path]:
    """The environment tree and the product base that the stacks read, or exit naming the option
    when a stack with a product base selects a folder that is not there or that holds no
    kustomization."""
    env = resolve_environment(k8s_dir)
    env.require_applications()
    # deploy-stack applies the root kustomization, and the teardown of stack `all` deletes it.
    env.require(env.root_kustomization)
    product = resolve_product_root(product_dir)
    if not any(stack in PRODUCT_BASE_STACKS for stack in selected_stacks):
        return env, product
    if not product.is_dir():
        print_error(
            ERRORS.k8s.product_root_not_found.format(path=product, option=PRODUCT_OPTION),
            prefix=False,
        )
        raise typer.Exit(1)
    # `build_manifest_path` falls back to a plain concatenation of the YAML files of a folder with
    # no kustomization, which would apply the top-level files and skip each folder (#8452).
    if not is_kustomization(product):
        print_error(
            ERRORS.k8s.product_base_not_kustomization.format(path=product, option=PRODUCT_OPTION),
            prefix=False,
        )
        raise typer.Exit(1)
    return env, product


def _deploy_native_manifests(
    all_manifests: list[str],
    all_builds: Sequence[_PathBuild],
    config_map: str | None,
    sandbox_config_map: str | None,
    kubectl_ctx: list[str],
    domain: str | None,
    *,
    failures: _StepFailures,
    product_base: Sequence[Mapping[str, Any]] = (),
    product: Path | None = None,
    reason: str | None = None,
) -> None:
    """Apply the product base, then the native manifests and builds, then overlay active devops
    ConfigMaps on non-Argo clusters so workstation overrides are preserved."""
    _apply_product_base(product_base, kubectl_ctx, domain)
    _apply_manifest_files(
        all_manifests, kubectl_ctx, domain=domain, builds=all_builds, failures=failures
    )
    _apply_devops_configmap(config_map, sandbox_config_map, product, kubectl_ctx, reason=reason)


def _handle_argo_managed_deployment(
    selected_stacks: Sequence[str],
    effective_context: str | None,
    table: tuple[ClusterSecret, ...] | None,
    config_map: str | None,
    sandbox_config_map: str | None,
    *,
    product: Path | None = None,
    reason: str | None = None,
) -> None:
    """Supply the Secrets that deploy-stack holds, and leave every manifest and ConfigMap to Argo
    CD. `table` is the Secret table of the push, or None with no push.

    The environment repo holds cluster-specific host patches and `devops-cli-config-overrides`
    patches on the Applications (#7257, #7821).
    """
    if table is not None:
        print_info(MESSAGES.k8s.pushing_secrets, prefix=False)
        push_for_stacks(
            _push_stacks_for(selected_stacks, effective_context), effective_context, table=table
        )

    print_info(
        "Argo CD manages the cluster (Application 'cluster' found in namespace 'argocd'). "
        "Skipping manifest and Helm deployment; see GitOps in k8s/README.md.",
        prefix=False,
    )


_STACK_SERVICE_URLS: Final[dict[str, list[tuple[str, Any]]]] = {
    "infra": [
        ("tempo.url", "http://localhost:3200"),
        ("pyroscope.url", "http://localhost:4040"),
    ],
    "llm": [
        ("ai.gateway_url", "http://localhost:4000/v1"),
        ("qdrant.url", "http://localhost:6333"),
        ("ai.ollama_urls", ["http://localhost:11434"]),
    ],
}


def _get_setting_value(settings: Any, dotted_key: str) -> Any:
    cur: Any = settings
    for part in dotted_key.split("."):
        if cur is None:
            return None
        cur = getattr(cur, part, None)
    return cur


def _compute_stack_config_writes(
    selected_stacks: Sequence[str], settings: Any
) -> list[tuple[str, Any]]:
    writes: list[tuple[str, Any]] = []
    for s in selected_stacks:
        for key, default_val in _STACK_SERVICE_URLS.get(s, []):
            cur_val = _get_setting_value(settings, key)
            if cur_val is None or cur_val == [] or cur_val == "":
                writes.append((key, default_val))
    return writes


def _apply_stack_config_writes(selected_stacks: Sequence[str]) -> None:
    from devops_cli.config.settings import dotted_set, load_settings, save_settings

    active_settings = load_settings()
    writes = _compute_stack_config_writes(selected_stacks, active_settings)
    if not writes:
        return
    for k, v in writes:
        dotted_set(active_settings, k, v)
        print_info(f"Configured service URL: {k} -> {v}", prefix=False)
    save_settings(active_settings)


def _render_deploy_stack_dry_run(
    *,
    env: EnvironmentTree,
    product: Path,
    stack: str,
    domain: str | None,
    selected_stacks: Sequence[str],
    effective_context: str | None,
    wait: bool,
    timeout: str,
    port_forward: bool,
    configure_urls: bool,
    push_secrets: bool,
    all_releases: Sequence[StackRelease],
    all_manifests: Sequence[str],
    all_builds: Sequence[_PathBuild],
    all_kustomizations: Sequence[Path],
    all_post_helm: Sequence[Path],
    product_base: _ProductBaseBuild,
    config_map: str | None,
    sandbox_config_map: str | None,
    helm_ctx: list[str],
    source_fetches: Sequence[Sequence[str]],
) -> None:
    """Render the dry run result for deploy-stack. `source_fetches` are the git commands that the
    real run starts to fetch the sources of the values files and of the path sources."""
    from devops_cli.config.settings import load_settings

    active_settings = load_settings()
    config_writes = [
        f"{k}: {v}" for k, v in _compute_stack_config_writes(selected_stacks, active_settings)
    ]
    helm_commands = [
        *_build_helm_repo_cmds(selected_stacks),
        *[_build_helm_upgrade_cmd(r, helm_ctx, wait, timeout, is_v4=False) for r in all_releases],
    ]
    render_dry_run_result(
        command="devops k8s deploy-stack",
        target=str(env.root),
        action="deploy_k8s_stack",
        details={
            "kustomize_dir": str(env.root),
            "product_dir": str(product),
            "stack": stack,
            "domain": domain,
            "stacks": selected_stacks,
            "context": effective_context,
            "wait": wait,
            "timeout": timeout,
            "port_forward": port_forward,
            "configure_urls": configure_urls,
            "config_writes": config_writes,
            "secrets": _dry_run_secrets(selected_stacks, push_secrets, env=env),
            "helm_releases": [r["name"] for r in all_releases],
            "helm_commands": helm_commands,
            "source_fetches": [list(command) for command in source_fetches],
            "manifests": all_manifests,
            "product_base": product_base.details(),
            "product_base_failure": product_base.failure,
            "path_sources": {build.label: build.objects() for build in all_builds},
            "kustomize_fetches": {
                build.label: build.failure for build in all_builds if build.failure is not None
            },
            "kustomizations": [str(k) for k in all_kustomizations],
            "post_helm": [str(p) for p in all_post_helm],
            "config_map": (
                f"devops/{CONST_K8S_DEVOPS_CONFIGMAP} (rendered from the active config)"
                if config_map is not None
                else None
            ),
            "sandbox_config_map": (
                f"devops/{CONST_K8S_DEVOPS_SANDBOX_CONFIGMAP} (rendered from the active config "
                "with every credential-named key removed)"
                if sandbox_config_map is not None
                else None
            ),
        },
    )


@dry_run_class("request-plan")
def deploy_stack(
    k8s_dir: Annotated[Path | None, typer.Option("--k8s-dir", help=HELP.k8s.k8s_dir)] = None,
    product_dir: Annotated[
        Path | None, typer.Option(PRODUCT_OPTION, help=HELP.k8s.product_dir)
    ] = None,
    stack: Annotated[str, typer.Option("--stack", "-s", help=HELP.k8s.stack)] = DEFAULT_K8S_STACK,
    context: Annotated[
        str | None, typer.Option("--context", "-c", help=HELP.options.context)
    ] = None,
    domain: Annotated[
        str | None, typer.Option("--domain", "-d", help=HELP.k8s.template_domain)
    ] = None,
    wait: Annotated[
        bool,
        typer.Option(
            "--wait/--no-wait",
            help="Wait for Helm releases and workloads to become ready before returning.",
        ),
    ] = True,
    timeout: Annotated[
        str,
        typer.Option(
            "--timeout",
            "-t",
            help=(
                "Time to wait for each Helm operation, as a Go duration such as 90s, 10m or "
                "1h30m. Refuses zero and a negative value."
            ),
            callback=_helm_timeout,
        ),
    ] = "10m",
    port_forward: Annotated[
        bool,
        typer.Option(
            "--port-forward/--no-port-forward",
            help=HELP.k8s.port_forward_flag,
        ),
    ] = False,
    configure_urls: Annotated[
        bool,
        typer.Option(
            "--configure-urls/--no-configure-urls",
            help=HELP.k8s.configure_urls_flag,
        ),
    ] = False,
    push_secrets: Annotated[
        bool,
        typer.Option("--push-secrets/--no-push-secrets", help=HELP.k8s.push_secrets_flag),
    ] = True,
    reason: Annotated[str | None, typer.Option("--reason", help=HELP.k8s.change_reason)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.k8s.deploy_dry_run)] = False,
) -> None:
    """Deploy the selected stacks to Kubernetes; `HELP.k8s.deploy_stack` is its help."""
    effective_context = runtime.resolve_effective_context(context)
    if effective_context:
        runtime._validate_kubeconfig_context_name(effective_context, "context")

    selected_stacks = net._resolve_stacks(stack)
    env, product = _stack_roots(k8s_dir, product_dir, selected_stacks)
    # A fetched source of a values file stays in the work folder until the charts are installed.
    # A dry run fetches nothing: the trees record each fetch (#6680).
    with tempfile.TemporaryDirectory(prefix="devops-deploy-stack-") as workdir:
        trees = _source_trees(env, Path(workdir), dry_run=dry_run or is_dry_run())
        env.require_value_files(trees)
        all_releases, all_manifests, all_kustomizations, all_post_helm = _collect_deploy_targets(
            selected_stacks, env, trees
        )
        all_builds = _path_builds(selected_stacks, env, trees)
        product_base = _product_base_of(selected_stacks, product, dry_run=trees.dry_run)

        # 1. Render what git does not hold before anything else: a missing setting stops a dry run
        # and a deploy alike, before either touches the cluster
        config_map, sandbox_config_map = (
            _render_devops_configmaps(product) if "devops" in selected_stacks else (None, None)
        )

        helm_ctx = ["--kube-context", effective_context] if effective_context else []

        if dry_run or is_dry_run():
            _render_deploy_stack_dry_run(
                env=env,
                product=product,
                stack=stack,
                domain=domain,
                selected_stacks=selected_stacks,
                effective_context=effective_context,
                wait=wait,
                timeout=timeout,
                port_forward=port_forward,
                configure_urls=configure_urls,
                push_secrets=push_secrets,
                all_releases=all_releases,
                all_manifests=all_manifests,
                all_builds=all_builds,
                all_kustomizations=all_kustomizations,
                all_post_helm=all_post_helm,
                product_base=product_base,
                config_map=config_map,
                sandbox_config_map=sandbox_config_map,
                helm_ctx=helm_ctx,
                source_fetches=trees.planned,
            )
            return

        # 2. A push needs the Secret table and the unlocked keyring: check both before anything
        # reads or writes the cluster
        table = load_cluster_secrets_table(env=env) if push_secrets else None
        if push_secrets:
            require_keyring_for_push()

        # 3. Verify cluster reachability, then warn about GPU nodes no Ollama tier accepts. The read
        # comes before the Argo CD early return, so the warning prints on either kind of cluster.
        _verify_cluster_ready(effective_context)
        _warn_about_version_skew(effective_context)
        if "llm" in selected_stacks:
            _warn_about_gpu_placement(env, effective_context)

        try:
            is_argo = _is_cluster_argo_managed(effective_context)
        except ArgoError:
            is_argo = False

        if is_argo:
            _handle_argo_managed_deployment(
                selected_stacks,
                effective_context,
                table,
                config_map,
                sandbox_config_map,
                product=product,
                reason=reason,
            )
            return

        kubectl_ctx = ["--context", effective_context] if effective_context else []
        failures = _StepFailures()

        # 4. Apply kustomize base (namespaces), then the stacks' kustomizations the base leaves out
        print_info("[bold]Applying namespaces...[/bold]", prefix=False)
        _apply_kustomizations([env.root, *all_kustomizations], kubectl_ctx)

        # 5. Push the stacks' Secrets before anything reads them
        if table is not None:
            print_info(MESSAGES.k8s.pushing_secrets, prefix=False)
            push_for_stacks(
                _push_stacks_for(selected_stacks, effective_context),
                effective_context,
                table=table,
            )

        # 5b. Verify Helm version requirement before Helm operations
        is_v4 = _check_helm_version_for_deploy(all_releases)

        # 5c. Read the pending releases of each namespace before any Helm change, so a read that
        # fails stops the run and each recovery command runs checked (#8519)
        pending = _pending_helm_releases(all_releases, helm_ctx) if all_releases else {}

        # 6. Add Helm repos for selected stacks
        _deploy_helm_repos(selected_stacks, failures)

        # 7. Install native manifests
        _deploy_native_manifests(
            all_manifests,
            all_builds,
            config_map,
            sandbox_config_map,
            kubectl_ctx,
            domain,
            failures=failures,
            product_base=product_base.before_helm,
            product=product,
            reason=reason,
        )

        # 8. Check for unready cluster nodes to avoid DaemonSet wait timeouts
        unready_nodes = runtime._get_unready_nodes(context=effective_context)
        if unready_nodes and wait:
            print_warning(
                f"Detected unready cluster nodes: {', '.join(unready_nodes)}. Skipping Helm '--wait' for DaemonSet releases to prevent deadline timeouts."
            )

        # 9. Install Helm releases
        for release in all_releases:
            _install_single_release(
                release,
                helm_ctx,
                wait,
                timeout,
                failures=failures,
                is_v4=is_v4,
                pending=pending,
                unready_nodes=unready_nodes,
            )

        # 9b. Apply post-Helm custom resources and kustomizations whose CRDs the charts installed
        _apply_post_helm_paths(all_post_helm, kubectl_ctx, domain=domain, failures=failures)
        _apply_product_base_after_helm(product_base.after_helm, kubectl_ctx, domain)

        # 10. Post-deployment networking & credentials
        _report_deployed(stack, failures)
        _post_deploy_networking(stack, effective_context, port_forward, configure_urls)
        _post_deploy_credentials(selected_stacks, effective_context)

        _apply_stack_config_writes(selected_stacks)
        failures.exit_if_failed()


def _report_deployed(stack: str, failures: _StepFailures) -> None:
    """Print the success line of `deploy-stack` when no step failed."""
    if failures.failed:
        return
    write_stdout("\n")
    print_success(f"Kubernetes stack ({stack}) deployed.")
    write_stdout("\n")


@dry_run_class("request-plan")
def sync_secrets(
    stack: Annotated[str, typer.Option("--stack", "-s", help=HELP.k8s.stack)] = DEFAULT_K8S_STACK,
    context: Annotated[
        str | None, typer.Option("--context", "-c", help=HELP.options.context)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Copy chart-generated admin credentials (Argo CD, Grafana) from the cluster into the OS keyring.

    The direction is cluster → workstation keyring, the reverse of `push-secrets`. The command
    keeps a stored Argo CD or Grafana API token that the service accepts, and mints a new token
    only when the service refuses the stored one. When a token check fails, the stored token
    stays. Each failed step shows its cause, and the command then exits with status 1.
    """
    effective_context = runtime.resolve_effective_context(context)
    if effective_context:
        runtime._validate_kubeconfig_context_name(effective_context, "context")

    if dry_run or is_dry_run():
        render_dry_run_result(
            command="devops k8s sync-secrets",
            target=stack,
            action="sync_stack_secrets",
            details={
                "stack": stack,
                "context": effective_context,
                "credentials": ["argocd", "grafana"] if stack in ("infra", "all") else [],
            },
        )
        return

    if not runtime._cluster_reachable(context=effective_context):
        print_error(MESSAGES.k8s.cluster_not_reachable, prefix=False)
        raise typer.Exit(1)

    from devops_cli.k8s.credentials import sync_k8s_credentials

    print_info(f"Synchronizing Kubernetes credentials for stack ({stack})...", prefix=False)
    if not _report_credential_sync(sync_k8s_credentials(context=effective_context, stack=stack)):
        raise typer.Exit(1)


# The end of the error of `helm uninstall` for a release that is not on the cluster. Helm hides each
# failed read of the release with `--ignore-not-found`, also a refused one, so the teardown does not
# give that flag.
_HELM_RELEASE_ABSENT: Final = "release: not found"


def _delete_rendered_configmaps(kubectl_ctx: list[str], failures: _StepFailures) -> None:
    """Delete ConfigMaps devops-cli-config and its credential-free copy, which no manifest holds."""
    for name in (CONST_K8S_DEVOPS_CONFIGMAP, CONST_K8S_DEVOPS_SANDBOX_CONFIGMAP):
        print_info(f"[bold]Deleting ConfigMap {name}...[/bold]", prefix=False)
        res = runtime._run_cmd(
            ["kubectl", "delete", "configmap", name, "-n", "devops"]
            + ["--ignore-not-found"]
            + kubectl_ctx,
            check=False,
            capture=True,
        )
        failures.record(f"delete ConfigMap devops/{name}", res)


# The Namespaces that the API server never deletes, so the delete of the root kustomization leaves
# them out.
_KEPT_NAMESPACES: Final[tuple[str, ...]] = ("default", "kube-system", "kube-public")


def _delete_root_kustomization(
    k8s_dir: Path, kubectl_ctx: list[str], failures: _StepFailures
) -> None:
    """Delete the objects of the root kustomization except the Namespaces that always stay, with
    the build rendered first."""
    try:
        text = build_manifest_path(k8s_dir)
    except KubernetesContextError as exc:
        failures.add("delete the root kustomization", str(exc))
        return
    documents = [
        document
        for document in _documents(text)
        if not (
            document.get("kind") == "Namespace"
            and (document.get("metadata") or {}).get("name") in _KEPT_NAMESPACES
        )
    ]
    if not documents:
        return
    res = runtime._run_cmd(
        ["kubectl", "delete", "-f", "-", "--ignore-not-found"] + kubectl_ctx,
        input=_yaml_stream(documents),
        check=False,
        capture=True,
    )
    failures.record("delete the root kustomization", res)


def _teardown_namespaces(
    stack: str, k8s_dir: Path, kubectl_ctx: list[str], failures: _StepFailures
) -> None:
    """Delete Kubernetes namespaces corresponding to torn-down stacks."""
    normalized_stack = stack.lower()
    if normalized_stack == "all":
        print_info(MESSAGES.k8s.removing_stack_namespaces, prefix=False)
        _delete_root_kustomization(k8s_dir, kubectl_ctx, failures)
        return

    ns_map: dict[str, tuple[str, ...]] = {
        "infra": ("argocd", "argo-workflows", "monitoring", "otel"),
        "llm": ("llm",),
        "logging": ("logging",),
    }
    targets = ns_map.get(normalized_stack, ())
    if targets:
        print_info(f"Removing {normalized_stack} namespace(s)...", prefix=False)
        for ns in targets:
            res = runtime._run_cmd(
                ["kubectl", "delete", "namespace", ns, "--ignore-not-found"] + kubectl_ctx,
                check=False,
                capture=True,
            )
            failures.record(f"delete namespace {ns}", res)


def _uninstall_releases(
    releases: list[StackRelease], helm_ctx: list[str], failures: _StepFailures
) -> None:
    """Uninstall each Helm release. A release that is not on the cluster is no failure."""
    for release in releases:
        print_info(f"[bold]Uninstalling {release['name']}...[/bold]", prefix=False)
        res = runtime._run_cmd(
            ["helm", "uninstall", release["name"], "--namespace", release["namespace"]] + helm_ctx,
            check=False,
            capture=True,
        )
        if not res.stderr.strip().endswith(_HELM_RELEASE_ABSENT):
            failures.record(f"uninstall {release['name']}", res)


@dry_run_class("request-plan")
def teardown_stack(
    k8s_dir: Annotated[Path | None, typer.Option("--k8s-dir", help=HELP.k8s.k8s_dir)] = None,
    product_dir: Annotated[
        Path | None, typer.Option(PRODUCT_OPTION, help=HELP.k8s.product_dir)
    ] = None,
    stack: Annotated[str, typer.Option("--stack", "-s", help=HELP.k8s.stack)] = DEFAULT_K8S_STACK,
    context: Annotated[
        str | None, typer.Option("--context", "-c", help=HELP.options.context)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Uninstall the k8s infrastructure / LLM stack and delete namespaces."""
    effective_context = runtime.resolve_effective_context(context)
    if effective_context:
        runtime._validate_kubeconfig_context_name(effective_context, "context")

    selected_stacks = net._resolve_stacks(stack)
    env, product = _stack_roots(k8s_dir, product_dir, selected_stacks)
    # A build is text, so the fetched sources need not stay after the builds. A dry run fetches
    # nothing (#6681).
    with tempfile.TemporaryDirectory(prefix="devops-teardown-stack-") as workdir:
        trees = _source_trees(env, Path(workdir), dry_run=dry_run or is_dry_run())
        env.require_value_files(trees)
        all_uninstalls, all_post_helm_deletes, all_manifest_deletes = _collect_teardown_targets(
            selected_stacks, env
        )
        all_build_deletes = _path_builds(selected_stacks, env, trees)[::-1]
        product_base = _product_base_of(selected_stacks, product, dry_run=trees.dry_run)
        source_fetches = trees.planned

    if dry_run or is_dry_run():
        render_dry_run_result(
            command="devops k8s teardown-stack",
            target=str(env.root),
            action="teardown_k8s_stack",
            details={
                "kustomize_dir": str(env.root),
                "product_dir": str(product),
                "stack": stack,
                "stacks": selected_stacks,
                "context": effective_context,
                "helm_uninstalls": [r["name"] for r in all_uninstalls],
                "product_base_deletes": product_base.deletes(),
                "product_base_failure": product_base.failure,
                "post_helm_deletes": [str(p) for p in all_post_helm_deletes],
                "path_source_deletes": {
                    build.label: build.objects() for build in all_build_deletes
                },
                "kustomize_fetches": {
                    build.label: build.failure
                    for build in all_build_deletes
                    if build.failure is not None
                },
                "manifest_deletes": all_manifest_deletes,
                "source_fetches": [list(command) for command in source_fetches],
                "config_map_delete": (
                    f"devops/{CONST_K8S_DEVOPS_CONFIGMAP}" if "devops" in selected_stacks else None
                ),
                "sandbox_config_map_delete": (
                    f"devops/{CONST_K8S_DEVOPS_SANDBOX_CONFIGMAP}"
                    if "devops" in selected_stacks
                    else None
                ),
            },
        )
        return

    if not runtime._cluster_reachable(context=effective_context):
        print_error(MESSAGES.k8s.cluster_not_reachable, prefix=False)
        raise typer.Exit(1)

    try:
        is_argo = _is_cluster_argo_managed(effective_context)
    except ArgoError as exc:
        print_error(
            f"Failed to check Argo CD management status ({exc}). Refusing teardown.",
            prefix=False,
        )
        raise typer.Exit(1) from exc

    if is_argo:
        print_error(
            "Argo CD manages the cluster (Application 'cluster' found in namespace 'argocd'). "
            "Refusing teardown; see GitOps in k8s/README.md.",
            prefix=False,
        )
        raise typer.Exit(1)

    kubectl_ctx = ["--context", effective_context] if effective_context else []
    helm_ctx = ["--kube-context", effective_context] if effective_context else []
    failures = _StepFailures()

    # 1. Delete post-Helm custom resources and kustomizations while their operators still run,
    # then the builds of the path sources, then native manifests
    after_helm = _served_documents(
        product_base.after_helm,
        kubectl_ctx,
        lambda api_version, kind: MESSAGES.k8s.post_helm_delete_skipped.format(
            path="the product base", kind=kind, api_version=api_version
        ),
    )
    _delete_product_base(after_helm, kubectl_ctx, failures)
    _delete_post_helm_paths(all_post_helm_deletes, kubectl_ctx)
    for build in all_build_deletes:
        _delete_build(build, kubectl_ctx, failures)
    for manifest_path in all_manifest_deletes:
        flag = "-k" if Path(manifest_path).is_dir() else "-f"
        print_info(
            f"[bold]Deleting manifest {Path(manifest_path).name}...[/bold]",
            prefix=False,
        )
        res = runtime._run_cmd(
            ["kubectl", "delete", flag, manifest_path, "--ignore-not-found"] + kubectl_ctx,
            check=False,
            capture=True,
            private_tmpdir=flag == "-k",
        )
        failures.record(f"delete manifest {Path(manifest_path).name}", res)
    _delete_product_base(product_base.before_helm, kubectl_ctx, failures)

    # 2. Delete any legacy history/sandbox ConfigMaps not covered by manifests
    if "devops" in selected_stacks:
        _delete_rendered_configmaps(kubectl_ctx, failures)

    # 3. Uninstall Helm releases in reverse order
    _uninstall_releases(all_uninstalls, helm_ctx, failures)

    # 4. Clean up namespaces
    _teardown_namespaces(stack, env.root, kubectl_ctx, failures)
    failures.exit_if_failed()

    print_success(f"Kubernetes stack ({stack}) torn down.")
