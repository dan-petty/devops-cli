"""Planned requests for devcontainer commands (#412, #886, #2256).

A dry run makes zero external requests and returns ordered PlannedRequest items.
"""

from __future__ import annotations

import os
from pathlib import Path

from devops_cli.config.commands import BIN_RESTIC
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.k8s.context import configured_context


def plan_bootstrap_k8s(
    workspace: Path | str = ".",
    stack: str = "infra",
) -> list[PlannedRequest]:
    """Plan Minikube cluster startup and context update."""
    return [
        PlannedRequest(
            method="minikube",
            target="status",
            argv=("minikube", "status", "--format", "{{.Host}}"),
        ),
        PlannedRequest(
            method="minikube",
            target="start",
            argv=("minikube", "start"),
            condition="minikube is not running",
        ),
        PlannedRequest(
            method="minikube",
            target="update-context",
            argv=("minikube", "update-context"),
        ),
    ]


def plan_post_create(workspace: Path | str = ".") -> list[PlannedRequest]:
    """Plan developer tool bootstrapping."""
    requests: list[PlannedRequest] = [
        PlannedRequest(
            method="curl",
            target="https://astral.sh/uv/install.sh",
            argv=(
                "bash",
                "-o",
                "pipefail",
                "-c",
                "curl -LsSf https://astral.sh/uv/install.sh | sh",
            ),
            condition="uv is not installed",
        ),
        PlannedRequest(
            method="uv",
            target="tool install pre-commit",
            argv=("uv", "tool", "install", "pre-commit"),
            condition="pre-commit is not installed",
        ),
        PlannedRequest(
            method="curl",
            target="https://claude.ai/install.sh",
            argv=("bash", "-o", "pipefail", "-c", "curl -fsSL https://claude.ai/install.sh | bash"),
            condition="claude is not installed",
        ),
    ]
    return requests


def _plan_local_checks() -> list[PlannedRequest]:
    """Plan the checks of a workstation that a container start also makes."""
    from devops_cli.devcontainer.doctor import PLUGIN_LIST, PLUGIN_OPTIONS, UV_CHECK

    return [
        PlannedRequest(
            method="uv",
            target="sync --check",
            argv=UV_CHECK,
            condition="the clone has a Python project",
            repeat="for each own clone",
        ),
        PlannedRequest(
            method="claude",
            target="plugin list",
            argv=PLUGIN_LIST,
            condition="the project settings turn on a plugin",
        ),
        PlannedRequest(
            method="claude",
            target="plugin configure",
            argv=(*PLUGIN_OPTIONS, "<plugin>", "--json"),
            condition="the plugin is installed",
            repeat="for each plugin that the project settings turn on",
        ),
    ]


def plan_doctor() -> list[PlannedRequest]:
    """Plan the programs that the checks of a workstation ask."""
    from devops_cli.devcontainer.doctor import CLUSTER_STATUS, GH_STATUS, cluster_to_check

    return [
        *_plan_local_checks(),
        PlannedRequest(
            method="gh",
            target="auth status",
            argv=("gh", *GH_STATUS),
            condition="the keyring is not locked",
        ),
        PlannedRequest(
            method="kubectl",
            target="auth can-i",
            argv=("kubectl", "--context", cluster_to_check() or "<context>", *CLUSTER_STATUS),
            condition="k8s.context names a cluster that is not minikube",
        ),
    ]


def plan_post_start(workspace: Path | str = ".") -> list[PlannedRequest]:
    """Plan git configuration, the git hooks, kubectl context alignment and the workstation checks."""
    desired = configured_context()
    target_ctx = desired or "<context>"
    return [
        PlannedRequest(
            method="git",
            target="config --global push.autoSetupRemote true",
            argv=("git", "config", "--global", "push.autoSetupRemote", "true"),
        ),
        PlannedRequest(
            method="git",
            target="config --global init.defaultBranch main",
            argv=("git", "config", "--global", "init.defaultBranch", "main"),
        ),
        PlannedRequest(
            method="uv",
            target="run pre-commit install",
            argv=("uv", "run", "pre-commit", "install"),
            condition="the folder has a .pre-commit-config.yaml, and a clone lacks a hook",
            repeat="for the workspace folder and each own clone",
        ),
        PlannedRequest(
            method="devops",
            target="devcontainer backup-state --daily",
            argv=("devops", "devcontainer", "backup-state", "--daily"),
            condition="the last backup of the agent state is older than one day",
        ),
        PlannedRequest(
            method="kubectl",
            target="config get-contexts -o name",
            argv=("kubectl", "config", "get-contexts", "-o", "name"),
        ),
        PlannedRequest(
            method="kubectl",
            target=f"config use-context {target_ctx}",
            argv=("kubectl", "config", "use-context", target_ctx),
            condition="context in kubeconfig",
        ),
        *_plan_local_checks(),
    ]


_RESTIC_ENVIRONMENT = (
    ("RESTIC_REPOSITORY", "<devcontainer.backup_repository>"),
    ("RESTIC_PASSWORD", "<password>"),
    ("AWS_ACCESS_KEY_ID", "<S3 access key ID>"),
    ("AWS_SECRET_ACCESS_KEY", "<S3 secret access key>"),
)


def plan_backup_state(workspace: Path) -> list[PlannedRequest]:
    """Plan the snapshot of the agent state."""
    from devops_cli.devcontainer.agent_state_backup import INIT_ARGUMENTS, backup_arguments

    return [
        PlannedRequest(
            method=BIN_RESTIC,
            target="init",
            argv=(BIN_RESTIC, *INIT_ARGUMENTS),
            env=_RESTIC_ENVIRONMENT,
            condition="--init is given",
        ),
        PlannedRequest(
            method=BIN_RESTIC,
            target="backup",
            argv=(BIN_RESTIC, *backup_arguments(workspace)),
            env=_RESTIC_ENVIRONMENT,
            condition="without --daily, or the last backup is older than one day",
        ),
    ]


def plan_restore_state() -> list[PlannedRequest]:
    """Plan the read of the newest snapshot."""
    from devops_cli.devcontainer.agent_state_backup import DUMP_ARGUMENTS

    return [
        PlannedRequest(
            method=BIN_RESTIC,
            target="dump",
            argv=(BIN_RESTIC, *DUMP_ARGUMENTS),
            env=_RESTIC_ENVIRONMENT,
        ),
    ]


def plan_run_lifecycle(
    workspace: Path | str = ".",
    post_create: bool = True,
    post_start: bool = True,
) -> list[PlannedRequest]:
    """Plan lifecycle actions for post-create and/or post-start."""
    requests: list[PlannedRequest] = []
    if post_create:
        requests.extend(plan_post_create(workspace))
    if post_start:
        requests.extend(plan_post_start(workspace))
    return requests


def _gh_hosts_file() -> Path:
    """Return the file gh keeps per-host login state in."""
    config_home = os.getenv("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(os.getenv("GH_CONFIG_DIR") or Path(config_home) / "gh") / "hosts.yml"


def _gh_plaintext_token_hosts() -> list[str]:
    """Return the hosts gh keeps a plaintext token for instead of using the keyring.

    gh falls back to hosts.yml whenever the keyring is locked or unreachable at login, and
    a token there wins over the keyring, so a fallback stays in effect until moved.
    """
    import yaml

    try:
        hosts = yaml.safe_load(_gh_hosts_file().read_text(encoding="utf-8"))
    except OSError, yaml.YAMLError:
        return []
    if not isinstance(hosts, dict):
        return []

    found: list[str] = []
    for host, entry in hosts.items():
        if not isinstance(entry, dict):
            continue
        users = entry.get("users")
        user_entries = users.values() if isinstance(users, dict) else []
        if entry.get("oauth_token") or any(
            isinstance(user, dict) and user.get("oauth_token") for user in user_entries
        ):
            found.append(str(host))
    return found


def plan_unlock_keyring() -> list[PlannedRequest]:
    """Plan gnome-keyring unlock and gh credential migration."""
    hosts = _gh_plaintext_token_hosts() or ["<host>"]
    requests: list[PlannedRequest] = [
        PlannedRequest(
            method="gnome-keyring-daemon",
            target="--replace --unlock",
            argv=("gnome-keyring-daemon", "--replace", "--unlock", "--components=secrets"),
            stdin="<password>",
        )
    ]
    for host in hosts:
        requests.extend(
            [
                PlannedRequest(
                    method="gh",
                    target=f"auth token -h {host}",
                    argv=("gh", "auth", "token", "-h", host),
                ),
                PlannedRequest(
                    method="gh",
                    target=f"auth login -h {host} --with-token",
                    argv=("gh", "auth", "login", "-h", host, "--with-token"),
                    stdin="<token>",
                ),
            ]
        )
    return requests
