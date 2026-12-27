"""Devcontainer management commands."""

from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from devops_cli.ai.instruction_generator import scaffold_agent_instructions
from devops_cli.config import os_keyring
from devops_cli.config.constants import (
    CONST_AGENTS_DIR_NAME,
    CONST_AGENTS_MD_FILENAME,
    CONST_DEVCONTAINER_DIR_NAME,
    CONST_DEVCONTAINER_IMAGE_PREFIX,
    CONST_DEVCONTAINER_JSON_NAME,
    CONST_DEVCONTAINER_JSON_PATH,
    CONST_DEVCONTAINER_PUBLISHED_IMAGE,
    CONST_GH_LOGIN_ENV_VARS,
    CONST_GH_TOKEN_ENV_VARS,
    CONST_GIT_GLOBAL_CONFIG_ENV,
    CONST_K8S_MINIKUBE_CONTEXT,
    CONST_KEYRING_BACKUP_COUNT,
    CONST_KEYRING_PACKAGES,
    CONST_MCP_JSON_NAME,
    CONST_ROOT_DIR,
    CONST_SYSTEM_TEMP_DIRS,
    CONST_VSCODE_DIR_NAME,
)
from devops_cli.config.defaults import DEFAULT_CURRENT_PATH
from devops_cli.config.metadata import get_project_python_version
from devops_cli.config.settings import load_settings
from devops_cli.core.cli import new_typer, repo_label
from devops_cli.core.polling import poll
from devops_cli.core.process import run_subprocess, spawn_detached
from devops_cli.core.repo import main_worktree_root
from devops_cli.core.serialization import strip_json_comments
from devops_cli.core.templating import render_json_template
from devops_cli.devcontainer import agent_state, agent_state_backup
from devops_cli.devcontainer.agent_files import (
    link_workspace_skills,
    safe_project_name,
    takes_agent_files,
    takes_machine_paths,
    write_agent_files,
)
from devops_cli.devcontainer.devcontainer_plans import (
    _gh_hosts_file,
    _gh_plaintext_token_hosts,
)
from devops_cli.devcontainer.doctor import DoctorRow, local_rows, needs_fix, workstation_rows
from devops_cli.devcontainer.own_clones import install_clone_hooks, install_git_hooks
from devops_cli.dry_run import is_dry_run
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.exceptions import AgentStateError, DevOpsCLIError
from devops_cli.git.operations import iter_workspace_repos
from devops_cli.lang import ERRORS, HELP, MESSAGES
from devops_cli.output import (
    TableColumn,
    get_stderr_console,
    print_error,
    print_info,
    print_success,
    print_table,
    print_warning,
    write_json_file,
    write_stderr,
    write_stdout,
    write_text_file,
)
from devops_cli.output.serialization import emit_serialized, serialize
from devops_cli.telemetry.tracer import trace_span

logger = logging.getLogger(__name__)

app = new_typer(help=HELP.devcontainer.app, no_args_is_help=True)

_TEMPLATES_DIR = Path(__file__).parent.parent / "templates"
_PROJECT_ROOT = Path(__file__).resolve().parents[2]


# =============================================================================
# Template & Environment Helpers
# =============================================================================


# =============================================================================
# Command: devops devcontainer init
# =============================================================================


@app.command()
@dry_run_class("no-external-request")
def init(
    repo_path: Annotated[
        Path, typer.Argument(help=HELP.devcontainer.repo_path)
    ] = DEFAULT_CURRENT_PATH,
    project_name: Annotated[
        str | None, typer.Option("--name", "-n", help=HELP.devcontainer.project_name)
    ] = None,
    image: Annotated[
        str | None,
        typer.Option(
            "--image",
            "-i",
            help=HELP.devcontainer.image,
        ),
    ] = None,
    minikube: Annotated[
        bool,
        typer.Option("--minikube/--no-minikube", help=HELP.devcontainer.minikube),
    ] = True,
    home_volume: Annotated[
        str | None,
        typer.Option(
            "--home-volume",
            help=HELP.devcontainer.volume_name,
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            "-f",
            help=HELP.devcontainer.overwrite,
        ),
    ] = False,
    agent_files: Annotated[
        bool,
        typer.Option("--agent-files", help=HELP.devcontainer.agent_files),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Scaffold .devcontainer/ using the published DevOps CLI devcontainer image."""
    dc_dir = repo_path / CONST_DEVCONTAINER_DIR_NAME
    dc_file = dc_dir / CONST_DEVCONTAINER_JSON_NAME

    if agent_files:
        if dry_run or is_dry_run():
            print_info(
                MESSAGES.devcontainer.agent_files_dry_run.format(path=repo_path.resolve()),
                prefix=False,
            )
            return
        _create_agent_files(
            repo_path, safe_project_name(project_name or repo_path.resolve().name), force=force
        )
        return

    if dc_file.exists() and not force:
        print_warning(MESSAGES.devcontainer.already_exists.format(path=dc_file), prefix=False)
        raise typer.Exit(1)

    if dry_run or is_dry_run():
        print_info(
            f"Would create devcontainer configuration in {repo_path.resolve()}", prefix=False
        )
        return

    name = safe_project_name(project_name or repo_path.resolve().name)
    dc_dir.mkdir(parents=True, exist_ok=True)

    if image:
        selected_image = image
        is_published = selected_image.startswith("ghcr.io/dan-petty/devops-cli/devcontainer")
    else:
        selected_image = CONST_DEVCONTAINER_PUBLISHED_IMAGE
        is_published = True

    resolved_home_vol = home_volume or f"{name}-home"

    rendered = render_json_template(
        "devcontainer.json.j2",
        project_name=name,
        image=selected_image,
        published=is_published,
        home_volume=resolved_home_vol,
        minikube=minikube,
    )
    write_text_file(dc_file, rendered.strip() + "\n")
    print_success(MESSAGES.devcontainer.created_file.format(path=dc_file))

    _create_agent_files(repo_path, name, force=force)


def _create_agent_files(repo_path: Path, project_name: str, *, force: bool) -> None:
    """Write the missing agent files, instructions and skill links, or with `force` each file."""
    created = [path for _, path in write_agent_files(repo_path, project_name, force=force)]
    created += link_workspace_skills(repo_path)
    created += scaffold_agent_instructions(repo_path, force=force, template=True)
    for path in created:
        print_success(MESSAGES.devcontainer.created_file.format(path=path))
    if not created:
        print_info(MESSAGES.devcontainer.agent_files_exist.format(path=repo_path), prefix=False)


# =============================================================================
# Command: devops devcontainer update
# =============================================================================


@app.command()
@dry_run_class("no-external-request")
def update(
    repo_path: Annotated[
        Path, typer.Argument(help=HELP.devcontainer.repo_path)
    ] = DEFAULT_CURRENT_PATH,
    python_version: Annotated[
        str, typer.Option("--python", help=HELP.devcontainer.python_version)
    ] = get_project_python_version(),
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Update the Python image version in an existing devcontainer.json."""
    dc_file = repo_path / CONST_DEVCONTAINER_JSON_PATH
    if not dc_file.exists():
        print_error(MESSAGES.devcontainer.no_manifest_found.format(path=dc_file))
        raise typer.Exit(1)

    try:
        data = json.loads(dc_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print_error(ERRORS.devcontainer.invalid_json.format(path=dc_file, exc=exc))
        raise typer.Exit(1) from exc

    if dry_run or is_dry_run():
        new_image = f"{CONST_DEVCONTAINER_IMAGE_PREFIX}{python_version}"
        print_info(f"Would update image in {dc_file} to {new_image}", prefix=False)
        return

    data["image"] = f"{CONST_DEVCONTAINER_IMAGE_PREFIX}{python_version}"
    write_json_file(dc_file, data)
    print_success(MESSAGES.devcontainer.updated_image.format(version=python_version))


# =============================================================================
# Validation Logic
# =============================================================================


def _validate_manifest_content(data: object, base_dir: Path) -> list[str]:  # noqa: C901
    """Validate parsed DevContainer manifest dictionary structure and referenced paths."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Manifest root must be a JSON object."]

    name = data.get("name")
    if not name or not isinstance(name, str) or not name.strip():
        errors.append("Missing or empty required field: 'name'")

    has_image = "image" in data and isinstance(data["image"], str) and bool(data["image"].strip())
    has_build = "build" in data and (
        isinstance(data["build"], dict) or isinstance(data["build"], str)
    )
    has_dockerfile = "dockerFile" in data and isinstance(data["dockerFile"], str)

    if not (has_image or has_build or has_dockerfile):
        errors.append(
            "Manifest must specify a base container via 'image', 'build', or 'dockerFile'."
        )

    if has_build and isinstance(data["build"], dict):
        build_dict = data["build"]
        dockerfile = build_dict.get("dockerfile") or build_dict.get("dockerFile")
        if dockerfile and isinstance(dockerfile, str):
            dockerfile_path = (base_dir / dockerfile).resolve()
            if not dockerfile_path.exists():
                errors.append(f"Referenced build dockerfile does not exist: {dockerfile}")

    if has_dockerfile and isinstance(data["dockerFile"], str):
        df_path = (base_dir / data["dockerFile"]).resolve()
        if not df_path.exists():
            errors.append(f"Referenced dockerFile does not exist: {data['dockerFile']}")

    if "features" in data and not isinstance(data["features"], dict):
        errors.append("'features' must be a JSON object (mapping feature IDs to options).")

    if "mounts" in data and not isinstance(data["mounts"], list):
        errors.append("'mounts' must be a list of volume or bind mount definitions.")

    if "forwardPorts" in data and not isinstance(data["forwardPorts"], list):
        errors.append("'forwardPorts' must be a list of port numbers.")

    if "customizations" in data and not isinstance(data["customizations"], dict):
        errors.append("'customizations' must be a JSON object.")

    return errors


def _validate_manifest_file(dc_file: Path) -> None:
    """Read, parse, and validate devcontainer.json manifest from disk."""
    if not dc_file.exists():
        print_error(ERRORS.devcontainer.manifest_not_found.format(path=dc_file), prefix=False)
        raise typer.Exit(1)

    try:
        raw_text = dc_file.read_text(encoding="utf-8")
        clean_text = strip_json_comments(raw_text)
        data = json.loads(clean_text)
    except Exception as exc:
        print_error(ERRORS.devcontainer.parse_failed.format(path=dc_file, exc=exc), prefix=False)
        raise typer.Exit(1) from exc

    errors = _validate_manifest_content(data, dc_file.parent)
    if errors:
        print_error(
            MESSAGES.devcontainer.manifest_validation_failed.format(path=dc_file),
            prefix=False,
        )
        for err in errors:
            print_error(f"  • {err}", prefix=False)
        raise typer.Exit(1)

    name = data.get("name", "unknown")
    base = data.get("image") or (
        data.get("build") if isinstance(data.get("build"), str) else "Dockerfile build"
    )
    n_features = len(data.get("features", {})) if isinstance(data.get("features"), dict) else 0
    n_mounts = len(data.get("mounts", [])) if isinstance(data.get("mounts"), list) else 0
    n_ports = len(data.get("forwardPorts", [])) if isinstance(data.get("forwardPorts"), list) else 0

    print_success(f"DevContainer manifest is valid: {dc_file}")
    print_info(f"  Name: {name}", prefix=False)
    print_info(f"  Base: {base}", prefix=False)
    print_info(f"  Features: {n_features} configured", prefix=False)
    print_info(f"  Mounts: {n_mounts} configured", prefix=False)
    print_info(f"  Forward Ports: {n_ports} configured", prefix=False)


# =============================================================================
# Command: devops devcontainer validate
# =============================================================================


@app.command("validate")
@dry_run_class("no-external-request")
def validate(
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help=HELP.devcontainer.workspace_dir),
    ] = DEFAULT_CURRENT_PATH,
    config_path: Annotated[
        Path | None, typer.Option("--config", "-c", help=HELP.devcontainer.config_file)
    ] = None,
) -> None:
    """Validate .devcontainer/devcontainer.json manifest syntax and configuration schema."""
    ws = workspace.resolve()

    if config_path:
        dc_file = config_path.resolve()
    else:
        candidates = [
            ws / CONST_DEVCONTAINER_JSON_PATH,
            ws / CONST_DEVCONTAINER_JSON_NAME,
        ]
        dc_file = next((c for c in candidates if c.exists()), candidates[0])

    _validate_manifest_file(dc_file)


# =============================================================================
# Command: devops devcontainer list
# =============================================================================


@app.command("list")
@dry_run_class("no-external-request")
def list_devcontainers(
    base_dir: Annotated[Path | None, typer.Option("--base-dir", "-d")] = None,
) -> None:
    """List repos with their devcontainer status."""
    settings = load_settings()
    root = base_dir or settings.repos.base_dir

    if not root.exists():
        print_warning(MESSAGES.repos.repos_dir_not_found.format(root=root), prefix=False)
        raise typer.Exit(0)

    rows = [
        [
            repo_label(repo_dir),
            MESSAGES.devcontainer.status_configured
            if (repo_dir / CONST_DEVCONTAINER_JSON_PATH).exists()
            else MESSAGES.devcontainer.status_missing,
        ]
        for repo_dir in iter_workspace_repos(root)
    ]

    print_table(
        title=MESSAGES.devcontainer.status_table_title,
        columns=[(MESSAGES.devcontainer.col_repository, "accent"), CONST_DEVCONTAINER_JSON_NAME],
        rows=rows,
    )


# =============================================================================
# Lifecycle Task Helpers
# =============================================================================


def _parse_mount_spec(mount: str | dict[str, str], workspace_dir: Path) -> tuple[Path, str] | None:
    """Parse a single mount definition into resolved target path and mount type."""
    if isinstance(mount, str):
        parts = [p.strip() for p in mount.split(",")]
        kv = dict(p.split("=", 1) for p in parts if "=" in p)
        raw_target = kv.get("target") or kv.get("dst") or kv.get("destination")
        mount_type = kv.get("type", "volume")
    elif isinstance(mount, dict):
        raw_target = mount.get("target") or mount.get("dst") or mount.get("destination")
        mount_type = mount.get("type", "volume")
    else:
        return None

    if not raw_target or not isinstance(raw_target, str):
        return None

    from devops_cli.core.paths import is_forbidden_system_path, validate_no_path_traversal

    try:
        validate_no_path_traversal(raw_target, label="mount target")
    except DevOpsCLIError as exc:
        logger.warning("Invalid devcontainer mount target %s: %s", raw_target, exc)
        return None

    resolved = (
        raw_target.replace("${containerWorkspaceFolder}", str(workspace_dir))
        .replace("${workspaceFolder}", str(workspace_dir))
        .replace("${containerWorkspaceFolderBasename}", workspace_dir.name)
        .replace("${workspaceFolderBasename}", workspace_dir.name)
        .replace("${env:HOME}", str(Path.home()))
        .replace("${localEnv:HOME}", str(Path.home()))
        .replace("${localEnv:USERPROFILE}", str(Path.home()))
    )
    if resolved.startswith("~"):
        resolved = str(Path.home() / resolved[1:].lstrip("/"))

    resolved_path = Path(resolved).resolve()
    if is_forbidden_system_path(resolved_path):
        return None

    return resolved_path, mount_type


def _extract_dc_mounts(dc_file: Path, workspace_dir: Path) -> list[tuple[Path, str]]:
    """Extract mount specs from a devcontainer.json configuration."""
    results: list[tuple[Path, str]] = []
    try:
        clean_text = strip_json_comments(dc_file.read_text(encoding="utf-8"))
        data = json.loads(clean_text)
        mounts = data.get("mounts", [])
        if isinstance(mounts, list):
            for m in mounts:
                parsed = _parse_mount_spec(m, workspace_dir)
                if parsed:
                    results.append(parsed)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Failed to extract mounts from %s: %s", dc_file, exc)
    return results


def _extract_mount_targets(workspace_dir: Path) -> list[tuple[Path, str]]:
    """Extract resolved volume mount target paths and types from devcontainer manifest and standard dirs."""
    targets: list[tuple[Path, str]] = []
    seen: set[Path] = set()

    candidates = [
        workspace_dir / CONST_DEVCONTAINER_JSON_PATH,
        workspace_dir / CONST_DEVCONTAINER_JSON_NAME,
    ]
    dc_file = next((c for c in candidates if c.exists()), None)
    if dc_file:
        for parsed in _extract_dc_mounts(dc_file, workspace_dir):
            if parsed[0] not in seen:
                seen.add(parsed[0])
                targets.append(parsed)

    # Standard devcontainer cache / environment directories in workspace
    for name in (
        ".venv",
        ".data",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".uv",
    ):
        p = (workspace_dir / name).resolve()
        if p not in seen:
            seen.add(p)
            targets.append((p, "volume"))

    return targets


def _chown_recursive_as_root(target_path: Path, uid: int, gid: int) -> None:
    """Recursively chown directory tree when running as root."""
    try:
        os.chown(str(target_path), uid, gid)
        if not target_path.is_dir():
            return
        for root, dirs, files in os.walk(target_path):
            for d in dirs:
                os.chown(os.path.join(root, d), uid, gid)
            for f in files:
                os.chown(os.path.join(root, f), uid, gid)
    except OSError as exc:
        logger.debug("Failed to chown %s: %s", target_path, exc)


def _ensure_path_ownership(target_path: Path) -> None:
    """Ensure target path and subpaths are owned by current process user."""
    get_uid = getattr(os, "getuid", None)
    get_gid = getattr(os, "getgid", None)
    if get_uid is None or get_gid is None:
        return

    current_uid = get_uid()
    current_gid = get_gid()

    try:
        stat_info = target_path.stat()
        if stat_info.st_uid == current_uid and stat_info.st_gid == current_gid:
            return
    except OSError:
        return

    if current_uid == 0:
        _chown_recursive_as_root(target_path, current_uid, current_gid)
    elif shutil.which("sudo"):
        run_subprocess(
            ["sudo", "chown", "-R", f"{current_uid}:{current_gid}", str(target_path)],
            check=False,
            quiet=True,
        )


def _safe_chmod_path(target_path: Path, mode: int, sudo_mode_str: str) -> None:
    """Apply chmod with sudo fallback on PermissionError."""
    try:
        target_path.chmod(mode)
    except PermissionError, OSError:
        if shutil.which("sudo"):
            run_subprocess(
                ["sudo", "chmod", sudo_mode_str, str(target_path)], check=False, quiet=True
            )


def _safe_mkdir_path(target_path: Path) -> None:
    """Create directory with sudo fallback on PermissionError."""
    try:
        target_path.mkdir(parents=True, exist_ok=True)
    except PermissionError, OSError:
        if shutil.which("sudo"):
            run_subprocess(["sudo", "mkdir", "-p", str(target_path)], check=False, quiet=True)


def _ensure_mount_permissions(
    target_path: Path, mount_type: str, *, dry_run: bool = False
) -> str | None:
    """Ensure directory creation, ownership, and mode permissions for a volume mount."""
    if target_path in CONST_SYSTEM_TEMP_DIRS:  # nosec B108 # compares a path with the system temp directories; writes nothing
        if not dry_run:
            _safe_chmod_path(target_path, 0o1777, "1777")
        return MESSAGES.devcontainer.temp_dir_permissions_configured.format(path=target_path)

    if target_path.name == ".ssh" or str(target_path).endswith("/.ssh"):
        if not dry_run and target_path.exists():
            _ensure_path_ownership(target_path)
            _chmod_ssh_dir_and_keys(target_path)
        return f"Hardened SSH key permissions in {target_path}"

    if target_path == Path.home() or str(target_path) == "/home/vscode":
        if not dry_run and not target_path.exists():
            _safe_mkdir_path(target_path)
        return MESSAGES.devcontainer.mount_permissions_configured.format(path=target_path)

    if not dry_run:
        if not target_path.exists():
            _safe_mkdir_path(target_path)
        if target_path.exists():
            _ensure_path_ownership(target_path)
            _safe_chmod_path(target_path, 0o755, "755")

    return MESSAGES.devcontainer.mount_permissions_configured.format(path=target_path)


def _setup_volume_mount_permissions(workspace_dir: Path, *, dry_run: bool = False) -> list[str]:
    """Ensure all devcontainer volume mounts and workspace cache directories have proper permissions."""
    actions: list[str] = []
    targets = _extract_mount_targets(workspace_dir)
    for target_path, mount_type in targets:
        if target_path == CONST_ROOT_DIR:
            continue
        msg = _ensure_mount_permissions(target_path, mount_type, dry_run=dry_run)
        if msg:
            actions.append(msg)
    return actions


def _sync_mcp_configuration(workspace_dir: Path, *, dry_run: bool = False) -> list[str]:
    """Scaffold and synchronize MCP configuration across IDE and agent paths."""
    actions: list[str] = []
    vscode_mcp = workspace_dir / CONST_VSCODE_DIR_NAME / CONST_MCP_JSON_NAME
    if takes_agent_files(workspace_dir):
        actions.extend(
            MESSAGES.devcontainer.scaffolded_agent_file.format(label=label, path=path)
            for label, path in write_agent_files(workspace_dir, dry_run=dry_run)
        )
    if skills := link_workspace_skills(workspace_dir, dry_run=dry_run):
        actions.append(
            MESSAGES.devcontainer.linked_skills.format(count=len(skills), path=skills[0].parent)
        )

    if vscode_mcp.exists():
        for mcp_dest in (
            Path.home() / ".gemini" / "config" / "mcp_config.json",
            Path.home() / ".gemini" / "antigravity-ide" / "mcp_config.json",
        ):
            if not dry_run:
                raw_text = vscode_mcp.read_text(encoding="utf-8")
                synced_text = raw_text.replace("${workspaceFolder}", str(workspace_dir)).replace(
                    "${env:HOME}", str(Path.home())
                )
                write_text_file(mcp_dest, synced_text)
            actions.append(f"Synced MCP configuration to {mcp_dest}")

        agents_mcp_dest = workspace_dir / CONST_AGENTS_DIR_NAME / "mcp_config.json"
        if agents_mcp_dest.parent.exists() and takes_machine_paths(agents_mcp_dest):
            if not dry_run:
                raw_text = vscode_mcp.read_text(encoding="utf-8")
                synced_text = raw_text.replace("${workspaceFolder}", str(workspace_dir)).replace(
                    "${env:HOME}", str(Path.home())
                )
                write_text_file(agents_mcp_dest, synced_text)
            actions.append(f"Synced MCP configuration to {agents_mcp_dest}")

    return actions


def _bootstrap_developer_tools(*, dry_run: bool = False) -> list[str]:
    """Bootstrap essential developer CLI tools (uv, pre-commit, claude) if missing."""
    if dry_run:
        return []
    actions: list[str] = []
    tool_installers: tuple[tuple[str, list[str], str, str], ...] = (
        (
            "uv",
            ["bash", "-o", "pipefail", "-c", "curl -LsSf https://astral.sh/uv/install.sh | sh"],
            "Installed standalone uv binary into $HOME/.local/bin",
            "Warning: Failed to install standalone uv binary",
        ),
        (
            "pre-commit",
            ["uv", "tool", "install", "pre-commit"],
            "Installed standalone pre-commit tool into $HOME/.local/bin",
            "Warning: Failed to install standalone pre-commit tool via uv",
        ),
        (
            "claude",
            ["bash", "-o", "pipefail", "-c", "curl -fsSL https://claude.ai/install.sh | bash"],
            "Installed standalone claude CLI into $HOME/.local/bin",
            "Warning: Failed to install standalone claude CLI",
        ),
    )
    for bin_name, cmd, success_msg, failure_msg in tool_installers:
        if shutil.which(bin_name) is None:
            res = run_subprocess(cmd, check=False, quiet=True)
            actions.append(success_msg if res.returncode == 0 else failure_msg)
    return actions


# Sourced by bash and zsh alike. It asks only while post-start's marker says the keyring is
# still locked, and flock keeps several restored terminals from all prompting at once.
_KEYRING_UNLOCK_HOOK_MARKER = "devops-cli keyring unlock"
_KEYRING_UNLOCK_HOOK = (
    f"\n# ── {_KEYRING_UNLOCK_HOOK_MARKER} ──────────────────────────────────────────────\n"
    '_devops_kr="${DBUS_SESSION_BUS_ADDRESS#unix:path=}"\n'
    '_devops_kr="${_devops_kr%/*}"\n'
    'if [ -t 0 ] && [ -e "$_devops_kr/.keyring-unlock-pending" ] \\\n'
    "  && command -v devops >/dev/null 2>&1; then\n"
    "  if command -v flock >/dev/null 2>&1; then\n"
    '    flock -n "$_devops_kr/.keyring-unlock.lock" devops devcontainer unlock-keyring || true\n'
    "  else\n"
    "    devops devcontainer unlock-keyring || true\n"
    "  fi\n"
    "fi\n"
    "unset _devops_kr\n"
)


def _install_keyring_packages(*, dry_run: bool = False) -> list[str]:
    """Install gnome-keyring on images that lack it, so the configured bus can serve secrets.

    The published image ships it; a project scaffolded onto another image gets the same
    Secret Service here instead of gh falling back to a plaintext token.
    """
    if dry_run or _session_bus_socket() is None or shutil.which("gnome-keyring-daemon"):
        return []
    if not shutil.which("apt-get"):
        return ["Warning: gnome-keyring is not installed and apt-get is unavailable"]

    get_euid = getattr(os, "geteuid", None)
    as_root = [] if get_euid is not None and get_euid() == 0 else ["sudo"]
    apt = [*as_root, "env", "DEBIAN_FRONTEND=noninteractive", "apt-get"]
    for cmd in (
        [*apt, "update"],
        [*apt, "install", "-y", "--no-install-recommends", *CONST_KEYRING_PACKAGES],
    ):
        res = run_subprocess(cmd, check=False, quiet=True, timeout=900)
        if res.returncode != 0:
            return [f"Warning: Failed to install gnome-keyring (exit {res.returncode})"]
    return [f"Installed {', '.join(CONST_KEYRING_PACKAGES)} for the container's keyring"]


def _run_post_create_lifecycle(  # noqa: C901
    workspace_dir: Path,
    *,
    dry_run: bool = False,
) -> list[str]:
    """Execute DevContainer post-create setup tasks in pure Python."""
    actions: list[str] = []

    # 1. Volume mount permissions & ownership
    actions.extend(_setup_volume_mount_permissions(workspace_dir, dry_run=dry_run))

    # 2. Bootstrap developer tools if not present, including the keyring on images that lack it.
    # The locked tools are in the image, so a rebuild of the image is the way to change them.
    actions.extend(_bootstrap_developer_tools(dry_run=dry_run))
    actions.extend(_install_keyring_packages(dry_run=dry_run))

    # 3. Persistent bash history
    hist_file = Path.home() / ".bash_history"
    if not dry_run:
        hist_file.touch(mode=0o600, exist_ok=True)
    actions.append(f"Configured persistent bash history at {hist_file}")

    # Update ~/.bashrc
    bashrc = Path.home() / ".bashrc"
    bashrc_content = bashrc.read_text(encoding="utf-8") if bashrc.exists() else ""

    bashrc_additions: list[str] = []
    if "HISTFILE=~/.bash_history" not in bashrc_content:
        bashrc_additions.append(
            "\n# ── Persistent bash history ──────────────────────────────────────────────────\n"
            "export HISTFILE=~/.bash_history\n"
            "export HISTSIZE=10000\n"
            "export HISTFILESIZE=20000\n"
            "shopt -s histappend\n"
            'PROMPT_COMMAND="history -a${PROMPT_COMMAND:+; $PROMPT_COMMAND}"\n'
        )
        actions.append("Added persistent history and PATH variables to ~/.bashrc")

    if "_DEVOPS_COMPLETE" not in bashrc_content:
        bashrc_additions.append(
            "\n# ── devops-cli shell completion & alias ──────────────────────────────────────\n"
            "if command -v devops &>/dev/null; then\n"
            '  eval "$(_DEVOPS_COMPLETE=source_bash devops 2>/dev/null || true)"\n'
            "  alias dot='devops'\n"
            "fi\n"
        )
        actions.append("Added shell completion and dot alias to ~/.bashrc")

    if _KEYRING_UNLOCK_HOOK_MARKER not in bashrc_content:
        bashrc_additions.append(_KEYRING_UNLOCK_HOOK)
        actions.append("Added the keyring unlock prompt to ~/.bashrc")

    if bashrc_additions and not dry_run:
        with bashrc.open("a", encoding="utf-8") as file_handle:
            for addition in bashrc_additions:
                file_handle.write(addition)

    # Update ~/.zshrc
    zshrc = Path.home() / ".zshrc"
    zshrc_content = zshrc.read_text(encoding="utf-8") if zshrc.exists() else ""

    zshrc_additions: list[str] = []

    if "_DEVOPS_COMPLETE" not in zshrc_content:
        zshrc_additions.append(
            "\n# ── devops-cli shell completion & alias ──────────────────────────────────────\n"
            "if command -v devops &>/dev/null; then\n"
            '  eval "$(_DEVOPS_COMPLETE=source_zsh devops 2>/dev/null || true)"\n'
            "  alias dot='devops'\n"
            "fi\n"
        )
        actions.append("Added shell completion and dot alias to ~/.zshrc")

    if _KEYRING_UNLOCK_HOOK_MARKER not in zshrc_content:
        zshrc_additions.append(_KEYRING_UNLOCK_HOOK)
        actions.append("Added the keyring unlock prompt to ~/.zshrc")

    if zshrc_additions and not dry_run:
        with zshrc.open("a", encoding="utf-8") as file_handle:
            for addition in zshrc_additions:
                file_handle.write(addition)

    # 4. Config directory prep
    gemini_cfg = Path.home() / ".gemini" / "config"
    if not dry_run:
        gemini_cfg.mkdir(parents=True, exist_ok=True)
    actions.append(f"Ensured config directory exists at {gemini_cfg}")
    actions.extend(_sync_mcp_configuration(workspace_dir, dry_run=dry_run))

    # 5. Agent instructions initialization
    agents_file = workspace_dir / CONST_AGENTS_MD_FILENAME
    if not agents_file.exists():
        if not dry_run:
            created = scaffold_agent_instructions(workspace_dir, force=False, template=True)
            if created:
                file_names = ", ".join(p.name for p in created)
                actions.append(
                    f"Scaffolded AI agent instructions ({file_names}) in {workspace_dir}"
                )
        else:
            actions.append(f"Scaffolded AI agent instructions (AGENTS.md) in {workspace_dir}")

    devops_cfg = os.getenv("DEVOPS_CLI_CONFIG")
    if devops_cfg and not Path(devops_cfg).exists():
        actions.append(f"Warning: Specified DEVOPS_CLI_CONFIG file does not exist: {devops_cfg}")

    return actions


def _chmod_ssh_dir_and_keys(ssh_dir: Path) -> None:
    """Set secure 0700 permissions on .ssh directory and 0600 on private keys."""
    try:
        ssh_dir.chmod(0o700)
        for key_path in ssh_dir.iterdir():
            if not key_path.is_file():
                continue
            if key_path.name.endswith(".pub"):
                key_path.chmod(0o644)
            else:
                key_path.chmod(0o600)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Failed to set SSH permissions: %s", exc)


def _configure_git_signing_for_workspace(workspace_dir: Path, key_path: Path) -> None:
    """Configure git commit signing with *key_path* on the workspace repo only."""
    if not (workspace_dir / ".git").exists():
        return
    signing_args = (
        ["gpg.format", "ssh"],
        ["user.signingkey", str(key_path)],
        ["commit.gpgsign", "true"],
    )
    for args in signing_args:
        run_subprocess(
            ["git", "-C", str(workspace_dir), "config", "--local", *args],
            check=False,
            quiet=True,
        )


def _wait_for_docker_daemon(timeout_seconds: int = 45) -> bool:
    """Poll for Docker daemon availability up to timeout_seconds."""
    from devops_cli.docker.engine import get_engine

    return poll(
        lambda: get_engine().ping(),
        bool,
        interval=2,
        timeout=timeout_seconds,
        on_timeout=lambda last: False,
    )


def _start_minikube_cluster(
    dry_run: bool, *, env: dict[str, str] | None = None
) -> tuple[bool, str]:
    """Start Minikube cluster with GPU support fallback to CPU."""
    from devops_cli.commands.k8s.cluster_runtime import _start_minikube, minikube_docker_env
    from devops_cli.security.sanitizer import mask_secrets

    resolved_env = env if env is not None else minikube_docker_env()
    success, raw_msg = _start_minikube(dry_run=dry_run, env=resolved_env)
    msg = mask_secrets(raw_msg)[:256] if raw_msg else ""
    if not success and not msg.startswith("Warning:"):
        return False, f"Warning: {msg}"
    return success, msg


def _run_k8s_bootstrap_worker(
    workspace_dir: Path, stack: str | None = None, *, dry_run: bool = False
) -> list[str]:
    """Execute complete Minikube startup and context update."""
    from devops_cli.commands.k8s.cluster_runtime import minikube_docker_env

    actions: list[str] = []
    if not shutil.which("minikube"):
        actions.append("Warning: Minikube binary is not available; skipping cluster start")
        return actions

    if not dry_run and not _wait_for_docker_daemon():
        actions.append("Warning: Docker daemon is not running; skipping Minikube start")
        return actions

    docker_env = minikube_docker_env()
    res = run_subprocess(
        ["minikube", "status", "--format", "{{.Host}}"], check=False, quiet=True, env=docker_env
    )
    is_running = res.returncode == 0 and "Running" in str(res.stdout)

    if not is_running:
        healthy, action_msg = _start_minikube_cluster(dry_run, env=docker_env)
        actions.append(action_msg)
        if healthy and not dry_run:
            run_subprocess(["minikube", "update-context"], check=False, quiet=True, env=docker_env)
    else:
        if not dry_run:
            run_subprocess(["minikube", "update-context"], check=False, quiet=True, env=docker_env)
        actions.append("Minikube cluster is already running")

    return actions


def _spawn_background_k8s_bootstrap(
    workspace_dir: Path, stack: str | None = None, *, dry_run: bool = False
) -> str:
    """Spawn detached background process for Minikube cluster startup."""
    log_file = Path(tempfile.gettempdir()) / "devops-k8s-bootstrap.log"
    cmd = [
        "devops",
        "devcontainer",
        "bootstrap-k8s",
        "--workspace",
        str(workspace_dir),
    ]
    if stack:
        cmd.extend(["--stack", stack])

    if dry_run:
        return f"Spawned background Minikube & Kubernetes bootstrap (log: {log_file})"

    try:
        with log_file.open("a", encoding="utf-8") as log_handle:
            timestamp_str = datetime.now(UTC).isoformat()
            log_handle.write(f"\n# --- Background K8s Bootstrap spawned at {timestamp_str} ---\n")
        spawn_detached(
            cmd,
            cwd=workspace_dir,
            stdout=log_file,
            isolate_env=False,
        )
        return f"Spawned background Minikube & Kubernetes bootstrap (log: {log_file})"
    except Exception as exc:  # noqa: BLE001
        logger.debug("Failed to spawn background k8s bootstrap: %s", exc)
        return f"Warning: Failed to spawn background Minikube bootstrap: {exc}"


def _run_post_start_lifecycle(workspace_dir: Path, *, dry_run: bool = False) -> list[str]:  # noqa: C901
    """Execute DevContainer post-start lifecycle tasks in pure Python."""
    actions: list[str] = []

    # 1. Volume mount permissions & ownership
    actions.extend(_setup_volume_mount_permissions(workspace_dir, dry_run=dry_run))

    # 2. Git defaults
    if not dry_run:
        run_subprocess(
            ["git", "config", "--global", "push.autoSetupRemote", "true"],
            check=False,
            quiet=True,
            extra_allowed_env=CONST_GIT_GLOBAL_CONFIG_ENV,
        )
        run_subprocess(
            ["git", "config", "--global", "init.defaultBranch", "main"],
            check=False,
            quiet=True,
            extra_allowed_env=CONST_GIT_GLOBAL_CONFIG_ENV,
        )
    actions.append("Configured git push.autoSetupRemote=true and init.defaultBranch=main")

    # 3. SSH key permissions & commit signing
    ssh_dir = Path.home() / ".ssh"
    if ssh_dir.exists():
        if not dry_run:
            _chmod_ssh_dir_and_keys(ssh_dir)

        from devops_cli.crypto.ssh_keys import (
            find_newest_key,
            get_ssh_key_prefix,
            parse_key_prefix,
        )

        prefix = get_ssh_key_prefix(workspace_dir)
        newest = find_newest_key(ssh_dir, prefix=prefix) or find_newest_key(ssh_dir, prefix="")
        if newest is None:
            # Fallback only to unmanaged keys matching id_; never foreign projects
            fallback_keys = sorted(
                [
                    p
                    for p in ssh_dir.iterdir()
                    if p.is_file()
                    and not p.name.endswith(".pub")
                    and "id_" in p.name
                    and p.name
                    not in {"config", "known_hosts", "authorized_keys", "allowed_signers"}
                    and parse_key_prefix(p) is None
                ],
                key=lambda p: p.stat().st_mtime if p.exists() else 0,
                reverse=True,
            )
            if fallback_keys:
                newest = fallback_keys[0]

        if newest:
            if not dry_run:
                _configure_git_signing_for_workspace(workspace_dir, newest)
            actions.append(f"Configured Git SSH commit signing with key {newest.name}")

    # 3. Kubeconfig initialization
    kube_dir = Path.home() / ".kube"
    kube_file = kube_dir / "config"
    if not dry_run:
        kube_dir.mkdir(parents=True, exist_ok=True)
        if not kube_file.exists():
            kube_skeleton = (
                "apiVersion: v1\n"
                "kind: Config\n"
                "clusters: []\n"
                "contexts: []\n"
                'current-context: ""\n'
                "preferences: {}\n"
                "users: []\n"
            )
            write_text_file(kube_file, kube_skeleton, mode=0o600)
    actions.append(f"Initialized kubeconfig file at {kube_file}")

    # 4. MCP configuration sync
    actions.extend(_sync_mcp_configuration(workspace_dir, dry_run=dry_run))

    # 5. AI Agent instructions initialization
    agents_file = workspace_dir / CONST_AGENTS_MD_FILENAME
    if not agents_file.exists():
        if not dry_run:
            created = scaffold_agent_instructions(workspace_dir, force=False, template=True)
            if created:
                file_names = ", ".join(p.name for p in created)
                actions.append(
                    f"Scaffolded AI agent instructions ({file_names}) in {workspace_dir}"
                )
        else:
            actions.append(f"Scaffolded AI agent instructions (AGENTS.md) in {workspace_dir}")

    # 6. Minikube autostart (background supervisor)
    from devops_cli.commands.k8s.cluster_runtime import should_autostart_minikube

    auto_start = should_autostart_minikube()
    stack = os.getenv("DEVOPS_K8S_STACK", "infra")

    if auto_start and shutil.which("minikube"):
        action_msg = _spawn_background_k8s_bootstrap(
            workspace_dir,
            stack=stack,
            dry_run=dry_run,
        )
        actions.append(action_msg)

    # 6. Pre-commit Git hook installation in the workspace folder and in its own clones
    if (workspace_dir / ".pre-commit-config.yaml").exists() and (workspace_dir / ".git").exists():
        if dry_run or install_git_hooks(workspace_dir):
            actions.append("Installed pre-commit Git hooks (uv run pre-commit install)")
        else:
            actions.append("Warning: Failed to install pre-commit Git hooks")
    actions.extend(install_clone_hooks(workspace_dir, dry_run=dry_run))

    # 6b. Private gitleaks-domain hook config (.data/gitleaks/domain.toml) (#10002)
    from devops_cli.security.gitleaks import sync_gitleaks_domain_config

    actions.append(sync_gitleaks_domain_config(workspace_dir, dry_run=dry_run))

    # 7. D-Bus session bus, on which gnome-keyring is activated for gh, git and Python keyring,
    # and any gh token that fell back to plain text while the keyring was unavailable
    actions.extend(_start_session_bus(dry_run=dry_run))
    actions.extend(_gh_plaintext_token_warnings())

    # 7b. One backup a day of the agent state, in the background (#11581)
    if not dry_run:
        actions.extend(
            agent_state_backup.daily_backup(workspace_dir, keyring_locked=_login_keyring_locked)
        )

    # 8. Align kubectl with the configured context -- last, because the minikube supervisor
    # above runs `minikube start`, and that rewrites current-context to "minikube". Aligning
    # any earlier is undone immediately, which is exactly how a container configured for one
    # cluster ends up pointing at another on every rebuild.
    from devops_cli.k8s.context import apply_configured_k8s_context

    actions.extend(apply_configured_k8s_context(dry_run=dry_run, run_cmd=run_subprocess))

    return actions


def _session_bus_socket() -> Path | None:
    """Return the socket path named by a unix:path= DBUS_SESSION_BUS_ADDRESS, if one is set."""
    address = os.getenv("DBUS_SESSION_BUS_ADDRESS", "").strip()
    if not address:
        return None
    try:
        from jeepney.bus import parse_addresses  # type: ignore[import-untyped]

        for transport, params in parse_addresses(address):
            if transport == "unix" and "path" in params:
                return Path(params["path"])
    except ValueError, KeyError:
        return None
    return None


def _start_session_bus(*, dry_run: bool = False) -> list[str]:
    """Ensure the session bus that gnome-keyring is D-Bus activated on is running.

    The socket and its runtime directory stay under /run, which is private to each container:
    /tmp is a volume shared between containers, where one container's keyring daemon would
    replace another's control socket.

    The bus gets no display. It starts gcr-prompter, and gnome-keyring's GUI unlock prompt
    changes the login keyring password to the last password that --unlock rejected (#4240).
    """
    actions: list[str] = []
    socket_path = _session_bus_socket()
    if socket_path is None or not shutil.which("dbus-daemon"):
        return actions
    if os_keyring.session_bus_running(socket_path):
        actions.append(f"D-Bus session bus is already running at {socket_path}")
        return actions

    runtime_dir = socket_path.parent
    if not dry_run:
        _safe_mkdir_path(runtime_dir)
        _ensure_path_ownership(runtime_dir)
        _safe_chmod_path(runtime_dir, 0o700, "700")
        socket_path.unlink(missing_ok=True)  # a socket nobody answers on is stale
        res = run_subprocess(
            [
                "dbus-daemon",
                "--session",
                "--fork",
                "--nopidfile",
                f"--address=unix:path={socket_path}",
            ],
            env={"XDG_RUNTIME_DIR": str(runtime_dir)},
            check=False,
            quiet=True,
        )
        if res.returncode != 0:
            actions.append(
                f"Warning: Failed to start D-Bus session bus (exit {res.returncode}): {res.stderr}"
            )
            return actions
        # A fresh bus means a fresh keyring daemon, and that always starts locked. The marker
        # tells the first interactive shell to ask for the password.
        if shutil.which("gnome-keyring-daemon"):
            _keyring_unlock_pending(socket_path).touch()
    actions.append(
        f"Started D-Bus session bus at {socket_path}; "
        "run `devops devcontainer unlock-keyring` to unlock the keyring"
    )
    return actions


def _gh_plaintext_token_warnings() -> list[str]:
    """Explain how to move each plaintext gh token into the keyring without minting a new one."""
    hosts_file = _gh_hosts_file()
    return [
        f"Warning: gh keeps a plaintext token for {host} in {hosts_file}; once the keyring is "
        f"unlocked, move it with `gh auth token -h {host} | gh auth login -h {host} --with-token`"
        for host in _gh_plaintext_token_hosts()
    ]


def _login_keyring_file() -> Path:
    """Return the file gnome-keyring keeps the login keyring in."""
    data_home = os.getenv("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(data_home) / "keyrings" / "login.keyring"


def _login_keyring_locked() -> bool:
    """Whether the login keyring exists and is locked. The check of a missing one asks
    gnome-keyring to prompt."""
    return _login_keyring_file().exists() and os_keyring.default_collection_locked() is True


def _keyring_backup_dir() -> Path:
    """Return the folder of the keyring copies. gnome-keyring loads no subfolder."""
    return _login_keyring_file().parent / "backups"


def _keep_keyring_copy() -> None:
    """Copy the login keyring that the password has just opened, and keep the newest copies.

    The same password opens the copy, so it can bring the keyring back when the file becomes
    unreadable. A copy equal to the newest one is not made, so the kept copies differ. The
    keyring is open whatever happens here, so a failed copy is a warning, not a failure.
    """
    from datetime import UTC, datetime

    keyring_file = _login_keyring_file()
    if not keyring_file.is_file():
        return
    backups = _keyring_backup_dir()
    pattern = f"{keyring_file.name}.*"
    try:
        backups.mkdir(mode=0o700, exist_ok=True)
        backups.chmod(0o700)
        copies = sorted(backups.glob(pattern))
        if copies and copies[-1].read_bytes() == keyring_file.read_bytes():
            return
        copy = backups / f"{keyring_file.name}.{datetime.now(UTC):%Y%m%d-%H%M%S}"
        shutil.copy2(keyring_file, copy)
        copy.chmod(0o600)
        for old in sorted(backups.glob(pattern))[:-CONST_KEYRING_BACKUP_COUNT]:
            old.unlink()
    except OSError as exc:
        print_warning(MESSAGES.devcontainer.keyring_copy_failed.format(error=exc), prefix=False)
        return
    print_info(MESSAGES.devcontainer.keyring_copy_kept.format(path=copy), prefix=False)


# =============================================================================
# Command: devops devcontainer unlock-keyring
# =============================================================================


@app.command("unlock-keyring")
@dry_run_class("request-plan")
def unlock_keyring(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help=HELP.options.json_output),
    ] = False,
) -> None:
    """Create or unlock the gnome-keyring login keyring that gh, git and devops store secrets in."""
    if dry_run or is_dry_run():
        from devops_cli.devcontainer.devcontainer_plans import plan_unlock_keyring

        plans = plan_unlock_keyring()
        if json_output:
            emit_serialized(
                {"dry_run": True, "requests": [r.__dict__ for r in plans]},
                "json",
            )
            return
        render_request_plan("devops devcontainer unlock-keyring", plans)
        return

    if not _unlock_keyring():
        raise typer.Exit(1)
    for action in agent_state_backup.start_due_backup(main_worktree_root()):
        print_info(action, prefix=False)


def _keyring_unlock_pending(socket_path: Path) -> Path:
    """Return the marker post-start leaves while the keyring it started is still locked."""
    return socket_path.parent / ".keyring-unlock-pending"


def _move_plaintext_gh_tokens() -> list[str]:
    """Move each plaintext gh token into the unlocked keyring, reusing the same token.

    Returns the hosts moved. Logging in again with the token already held mints nothing, unlike
    `gh auth refresh`, which counts against GitHub's ten-tokens-per-app limit.
    """
    if any(os.getenv(name) for name in CONST_GH_TOKEN_ENV_VARS):
        return []  # gh prefers an environment token and refuses to log in over it
    # gh needs the bus to reach the keyring; without it the login falls back to plain text again.
    gh_env = CONST_GH_LOGIN_ENV_VARS
    moved: list[str] = []
    for host in _gh_plaintext_token_hosts():
        token = run_subprocess(
            ["gh", "auth", "token", "-h", host], extra_allowed_env=gh_env, check=False, quiet=True
        )
        if token.returncode != 0 or not token.stdout.strip():
            continue
        run_subprocess(
            ["gh", "auth", "login", "-h", host, "--with-token"],
            input=token.stdout.strip(),
            extra_allowed_env=gh_env,
            check=False,
            quiet=True,
        )
        if host not in _gh_plaintext_token_hosts():
            moved.append(host)
    return moved


def _unlock_keyring() -> bool:
    """Prompt for the keyring password, unlock or create the keyring, keep a copy of it, and
    move gh tokens into it."""
    import getpass

    socket_path = _session_bus_socket()
    if socket_path is None or not shutil.which("gnome-keyring-daemon"):
        print_error(ERRORS.devcontainer.keyring_unavailable)
        return False
    _start_session_bus()  # a no-op once post-start has started it
    pending = _keyring_unlock_pending(socket_path)

    first_time = not _login_keyring_file().exists()
    # Checked only for an existing keyring: probing a missing one asks gnome-keyring to prompt.
    if not first_time and os_keyring.default_collection_locked() is False:
        pending.unlink(missing_ok=True)
        print_info(MESSAGES.devcontainer.keyring_already_unlocked, prefix=False)
        return True

    try:
        password = getpass.getpass(
            MESSAGES.devcontainer.keyring_new_password
            if first_time
            else MESSAGES.devcontainer.keyring_password
        )
        if not password:
            # An empty password stores every secret in the keyring file as plain text.
            print_error(ERRORS.devcontainer.keyring_empty_password)
            return False
        if (
            first_time
            and getpass.getpass(MESSAGES.devcontainer.keyring_repeat_password) != password
        ):
            print_error(ERRORS.devcontainer.keyring_password_mismatch)
            return False
    except EOFError, KeyboardInterrupt:
        write_stdout("\n")  # getpass ends the prompt's line only once it is answered
        print_info(MESSAGES.devcontainer.keyring_unlock_skipped, prefix=False)
        return False

    # --unlock reads the password from stdin and creates the login keyring when it is missing.
    # Only --replace reaches the daemon already running, and a wrong password still exits 0,
    # so the lock state is read back afterwards. The replacement daemon gets its own session:
    # otherwise closing the terminal it was started from hangs it up, and D-Bus activates a
    # fresh, locked one on the next request. The daemon gets no display: a wrong password here
    # must not reach the GUI prompt, which would make it the keyring password (#4240).
    new_session = ["setsid"] if shutil.which("setsid") else []
    run_subprocess(
        [*new_session, "gnome-keyring-daemon", "--replace", "--unlock", "--components=secrets"],
        input=password,
        env={"XDG_RUNTIME_DIR": str(socket_path.parent)},
        extra_allowed_env={"DBUS_SESSION_BUS_ADDRESS"},
        check=False,
        quiet=True,
    )
    locked = os_keyring.default_collection_locked()
    if locked is None:
        print_error(ERRORS.devcontainer.keyring_not_created)
        return False
    if locked:
        print_error(
            ERRORS.devcontainer.keyring_wrong_password.format(
                path=_login_keyring_file(), backups=_keyring_backup_dir()
            )
        )
        return False

    pending.unlink(missing_ok=True)
    print_success(MESSAGES.devcontainer.keyring_unlocked, prefix=False)
    _keep_keyring_copy()
    for host in _move_plaintext_gh_tokens():
        print_success(MESSAGES.devcontainer.gh_token_moved.format(host=host), prefix=False)
    for warning in _gh_plaintext_token_warnings():
        print_warning(warning, prefix=False)
    return True


# =============================================================================
# Command: devops devcontainer post-create
# =============================================================================


@app.command("post-create")
@dry_run_class("request-plan")
def post_create(
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help=HELP.options.workspace_dir)
    ] = DEFAULT_CURRENT_PATH,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
) -> None:
    """Execute DevContainer post-create setup tasks (history, shell completions, config prep)."""
    ws = workspace.resolve()
    if dry_run or is_dry_run():
        from devops_cli.devcontainer.devcontainer_plans import plan_post_create

        plans = plan_post_create(workspace=ws)
        if json_output:
            emit_serialized(
                {"dry_run": True, "requests": [r.__dict__ for r in plans]},
                "json",
            )
            return
        render_request_plan("devops devcontainer post-create", plans)
        return

    print_info(MESSAGES.devcontainer.post_create_start.format(workspace=ws), prefix=False)
    actions = _run_post_create_lifecycle(ws, dry_run=False)
    for action in actions:
        print_info(f"  [status.ok]✓[/status.ok] {action}", prefix=False)
    print_success(MESSAGES.devcontainer.post_create_ready, prefix=False)


# =============================================================================
# Command: devops devcontainer post-start
# =============================================================================


@app.command("post-start")
@dry_run_class("request-plan")
def post_start(
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help=HELP.options.workspace_dir)
    ] = DEFAULT_CURRENT_PATH,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
) -> None:
    """Execute DevContainer post-start tasks (SSH keys, git defaults, kubeconfig, MCP sync)."""
    ws = workspace.resolve()
    if dry_run or is_dry_run():
        from devops_cli.devcontainer.devcontainer_plans import plan_post_start

        plans = plan_post_start(workspace=ws)
        if json_output:
            emit_serialized(
                {"dry_run": True, "requests": [r.__dict__ for r in plans]},
                "json",
            )
            return
        render_request_plan("devops devcontainer post-start", plans)
        return

    print_info(MESSAGES.devcontainer.post_start_start.format(workspace=ws), prefix=False)
    actions = _run_post_start_lifecycle(ws, dry_run=False)
    for action in actions:
        print_info(f"  [status.ok]✓[/status.ok] {action}", prefix=False)

    # No keyring prompt here: the VS Code lifecycle terminal sends each key twice, so the
    # password is always wrong (#4240). The first interactive terminal asks (post-create hook).
    print_success(MESSAGES.devcontainer.post_start_ready, prefix=False)
    if needs_fix(local_rows(ws)):
        print_warning(MESSAGES.devcontainer.doctor_hint, prefix=False)


# =============================================================================
# Command: devops devcontainer doctor
# =============================================================================


def _print_workstation_rows(rows: list[DoctorRow], workspace_dir: Path) -> None:
    """Print the rows as a table, and the fixes below it.

    A table cuts or wraps a long command, so each fix has a line of its own to copy.
    """
    text = MESSAGES.devcontainer
    print_table(
        title=text.doctor_title,
        columns=[
            TableColumn(header=text.doctor_col_check, style="accent"),
            TableColumn(header=text.doctor_col_state),
            TableColumn(header=text.doctor_col_evidence, overflow="fold"),
        ],
        rows=[[row.name, row.state.value, row.evidence] for row in rows],
    )
    if fixes := dict.fromkeys(row.fix for row in rows if row.fix):
        print_info(text.doctor_fixes.format(workspace=workspace_dir), prefix=False)
        write_stdout("".join(f"{fix}\n" for fix in fixes))


@app.command("doctor", help=HELP.devcontainer.doctor)
@dry_run_class("request-plan")
@trace_span("devcontainer.doctor")
def doctor(
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help=HELP.options.workspace_dir)
    ] = DEFAULT_CURRENT_PATH,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
) -> None:
    """Report what this workstation still needs, and change nothing."""
    if dry_run or is_dry_run():
        from devops_cli.devcontainer.devcontainer_plans import plan_doctor

        plans = plan_doctor()
        if json_output:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in plans]}, "json")
            return
        render_request_plan("devops devcontainer doctor", plans)
        return

    rows = workstation_rows(workspace)
    if json_output:
        emit_serialized({"rows": [row._asdict() for row in rows]}, "json")
    else:
        _print_workstation_rows(rows, workspace.resolve())
    if needs_fix(rows):
        raise typer.Exit(1)


# =============================================================================
# Command: devops devcontainer run-lifecycle
# =============================================================================


@app.command("run-lifecycle")
@dry_run_class("request-plan")
def run_lifecycle(
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help=HELP.options.workspace_dir)
    ] = DEFAULT_CURRENT_PATH,
    post_create_flag: Annotated[
        bool, typer.Option("--post-create", help=HELP.devcontainer.run_post_create)
    ] = False,
    post_start_flag: Annotated[
        bool, typer.Option("--post-start", help=HELP.devcontainer.run_post_start)
    ] = False,
    all_flag: Annotated[bool, typer.Option("--all", "-a", help=HELP.devcontainer.run_all)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
) -> None:
    """Run specified DevContainer lifecycle hook tasks natively in Python."""
    ws = workspace.resolve()
    do_create = post_create_flag or all_flag
    do_start = post_start_flag or all_flag
    if not (do_create or do_start):
        do_create = True
        do_start = True

    if dry_run or is_dry_run():
        from devops_cli.devcontainer.devcontainer_plans import plan_run_lifecycle

        plans = plan_run_lifecycle(workspace=ws, post_create=do_create, post_start=do_start)
        if json_output:
            emit_serialized(
                {"dry_run": True, "requests": [r.__dict__ for r in plans]},
                "json",
            )
            return
        render_request_plan("devops devcontainer run-lifecycle", plans)
        return

    if do_create:
        post_create(workspace=ws, dry_run=False)
    if do_start:
        post_start(workspace=ws, dry_run=False)


# =============================================================================
# Command: devops devcontainer bootstrap-k8s
# =============================================================================


@app.command("bootstrap-k8s")
@dry_run_class("request-plan")
def bootstrap_k8s_cmd(
    workspace: Annotated[
        Path, typer.Option("--workspace", "-w", help=HELP.options.workspace_dir)
    ] = DEFAULT_CURRENT_PATH,
    stack: Annotated[str, typer.Option("--stack", "-s", help=HELP.devcontainer.stack)] = "infra",
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
) -> None:
    """Execute Minikube cluster startup in the background."""
    ws = workspace.resolve()
    if dry_run or is_dry_run():
        from devops_cli.devcontainer.devcontainer_plans import plan_bootstrap_k8s

        plans = plan_bootstrap_k8s(workspace=ws, stack=stack)
        if json_output:
            emit_serialized(
                {"dry_run": True, "requests": [r.__dict__ for r in plans]},
                "json",
            )
            return
        render_request_plan("devops devcontainer bootstrap-k8s", plans)
        return

    with trace_span(
        "devcontainer_bootstrap_k8s", attributes={"workspace": str(ws), "stack": stack}
    ):
        print_info(MESSAGES.devcontainer.bootstrap_k8s_start.format(workspace=ws), prefix=False)
        actions = _run_k8s_bootstrap_worker(ws, stack=stack, dry_run=False)
        for act in actions:
            if act.startswith("Warning:"):
                print_warning(act, prefix=False)
            else:
                print_info(f"  [status.ok]✓[/status.ok] {act}", prefix=False)
        print_success(MESSAGES.devcontainer.bootstrap_k8s_ready, prefix=False)
        if stack and not any(act.startswith("Warning:") for act in actions):
            print_info(
                MESSAGES.devcontainer.bootstrap_k8s_deploy_hint.format(
                    stack=stack, context=CONST_K8S_MINIKUBE_CONTEXT
                ),
                prefix=False,
            )


# =============================================================================
# Commands: devops devcontainer export-state, import-state, backup-state, restore-state
# =============================================================================

_STREAM = "-"  # The archive argument that names stdin or stdout.


def _print_plan(command: str, plans: list[PlannedRequest], json_output: bool) -> None:
    if json_output:
        emit_serialized({"dry_run": True, "requests": [plan.__dict__ for plan in plans]}, "json")
        return
    render_request_plan(command, plans)


def _print_left_out(export: agent_state.StateExport, console: Any = None) -> None:
    for item in export.left_out:
        message = MESSAGES.devcontainer.state_left_out.format(path=item.path, reason=item.reason)
        print_warning(message, console=console)


def _left_out_rows(export: agent_state.StateExport) -> list[dict[str, str]]:
    return [{"path": item.path, "reason": item.reason} for item in export.left_out]


@app.command("export-state", help=HELP.devcontainer.export_state)
@dry_run_class("no-external-request")
@trace_span("devcontainer.export-state")
def export_state(
    archive: Annotated[Path, typer.Argument(help=HELP.devcontainer.export_archive)],
    workspace: Annotated[
        Path | None, typer.Option("--workspace", "-w", help=HELP.devcontainer.export_workspace)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
) -> None:
    """Write the settings and memory notes of the agents to an archive, and no credential."""
    dry_run = dry_run or is_dry_run()
    streams = str(archive) == _STREAM
    if not streams and archive.exists():
        raise AgentStateError(ERRORS.devcontainer.state_archive_exists.format(path=archive))
    export = agent_state.collect_state(workspace)
    if streams and not dry_run:
        sys.stdout.buffer.write(agent_state.pack_archive(export.files))
        sys.stdout.buffer.flush()
    elif not dry_run:
        agent_state.write_archive(archive, export.files)

    rebuild = agent_state.rows_of(agent_state.StateKind.REBUILD)
    credentials = agent_state.rows_of(agent_state.StateKind.CREDENTIAL)
    if json_output:
        payload = {
            "archive": str(archive),
            "dry_run": dry_run,
            "files": [str(file.name) for file in export.files],
            "left_out": _left_out_rows(export),
            "rebuild": [{"path": row.path, "reason": row.reason} for row in rebuild],
            "credentials": [{"path": row.path, "reason": row.reason} for row in credentials],
        }
        write = write_stderr if streams else write_stdout
        write(serialize(payload, "json") + "\n")
        return
    console = get_stderr_console() if streams else None
    print_table(
        title=MESSAGES.devcontainer.state_table_title,
        columns=[
            (MESSAGES.devcontainer.state_col_path, "accent"),
            MESSAGES.devcontainer.state_col_kind,
            MESSAGES.devcontainer.state_col_next,
        ],
        rows=[(row.path, row.kind.value, row.reason) for row in (*rebuild, *credentials)],
        console=console,
    )
    _print_left_out(export, console)
    done = (
        MESSAGES.devcontainer.export_state_dry_run
        if dry_run
        else MESSAGES.devcontainer.export_state_done
    )
    print_success(done.format(count=len(export.files), path=archive), console=console)


def _import_files(
    files: tuple[agent_state.StateFile, ...],
    source: str,
    *,
    checkout_map: list[str] | None,
    workspace: Path | None,
    dry_run: bool,
    json_output: bool,
    console: Any = None,
) -> None:
    """Write `files` of `source` for the new checkout paths, and report each one."""
    moves = [agent_state.CheckoutMove.parse(text) for text in checkout_map or []]
    steps = agent_state.plan_import(files, moves, workspace)
    backup = None if dry_run else agent_state.apply_import(steps)

    if json_output:
        emit_serialized(
            {
                "archive": source,
                "dry_run": dry_run,
                "backup": str(backup) if backup else None,
                "files": [
                    {"path": str(step.file.name), "status": step.status.value} for step in steps
                ],
            },
            "json",
        )
        return
    text = MESSAGES.devcontainer
    status = agent_state.ImportStatus
    kept_texts = {status.KEPT_NEWER: text.state_kept_newer, status.KEPT: text.state_kept}
    for step in steps:
        if step.status in kept_texts:
            print_warning(kept_texts[step.status].format(path=step.target), console=console)
    if backup:
        print_info(text.state_backup.format(path=backup), console=console)
    for folder in agent_state.target_memory_folders(steps):
        print_info(text.import_state_memory_folder.format(path=folder), console=console)
    counts = Counter(step.status for step in steps)
    done = text.import_state_dry_run if dry_run else text.import_state_done
    print_success(
        done.format(
            path=source,
            added=counts[status.ADDED],
            replaced=counts[status.REPLACED],
            unchanged=counts[status.UNCHANGED],
            kept=counts[status.KEPT_NEWER] + counts[status.KEPT],
        ),
        console=console,
    )


@app.command("import-state", help=HELP.devcontainer.import_state)
@dry_run_class("no-external-request")
@trace_span("devcontainer.import-state")
def import_state(
    archive: Annotated[Path, typer.Argument(help=HELP.devcontainer.import_archive)],
    checkout_map: Annotated[
        list[str] | None,
        typer.Option("--map", metavar="OLD=NEW", help=HELP.devcontainer.import_map),
    ] = None,
    workspace: Annotated[
        Path | None, typer.Option("--workspace", "-w", help=HELP.devcontainer.import_workspace)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
) -> None:
    """Restore the settings and memory notes of an archive, for the new checkout paths."""
    streams = str(archive) == _STREAM
    _import_files(
        agent_state.read_archive(archive, sys.stdin.buffer.read() if streams else None),
        str(archive),
        checkout_map=checkout_map,
        workspace=workspace,
        dry_run=dry_run or is_dry_run(),
        json_output=json_output,
        console=get_stderr_console() if streams else None,
    )


@app.command("backup-state", help=HELP.devcontainer.backup_state)
@dry_run_class("request-plan")
@trace_span("devcontainer.backup-state")
def backup_state(
    workspace: Annotated[
        Path | None, typer.Option("--workspace", "-w", help=HELP.devcontainer.backup_workspace)
    ] = None,
    init: Annotated[bool, typer.Option("--init", help=HELP.devcontainer.backup_init)] = False,
    daily: Annotated[bool, typer.Option("--daily", help=HELP.devcontainer.backup_daily)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
) -> None:
    """Back up the settings and memory notes of the agents to a restic repository."""
    folder = (workspace or main_worktree_root()).resolve()
    if dry_run or is_dry_run():
        from devops_cli.devcontainer.devcontainer_plans import plan_backup_state

        _print_plan("devops devcontainer backup-state", plan_backup_state(folder), json_output)
        return
    export = agent_state_backup.back_up(folder, init=init, daily=daily)
    if json_output:
        files = [str(file.name) for file in export.files] if export else []
        left_out = _left_out_rows(export) if export else []
        emit_serialized({"files": files, "left_out": left_out}, "json")
    elif export is None:
        print_info(MESSAGES.devcontainer.backup_not_due)
    else:
        _print_left_out(export)
        print_success(MESSAGES.devcontainer.backup_done.format(count=len(export.files)))


@app.command("restore-state", help=HELP.devcontainer.restore_state)
@dry_run_class("request-plan")
@trace_span("devcontainer.restore-state")
def restore_state(
    checkout_map: Annotated[
        list[str] | None,
        typer.Option("--map", metavar="OLD=NEW", help=HELP.devcontainer.import_map),
    ] = None,
    workspace: Annotated[
        Path | None, typer.Option("--workspace", "-w", help=HELP.devcontainer.backup_workspace)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
) -> None:
    """Restore the settings and memory notes of the agents from the newest snapshot."""
    folder = (workspace or main_worktree_root()).resolve()
    if dry_run or is_dry_run():
        from devops_cli.devcontainer.devcontainer_plans import plan_restore_state

        _print_plan("devops devcontainer restore-state", plan_restore_state(), json_output)
        return
    name = agent_state_backup.ARCHIVE_NAME
    files = agent_state.read_archive(name, agent_state_backup.latest_archive())
    _import_files(
        files,
        name,
        checkout_map=checkout_map,
        workspace=folder,
        dry_run=False,
        json_output=json_output,
    )
    agent_state_backup.record_success(folder, files)
