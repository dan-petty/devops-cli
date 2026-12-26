"""What a workstation still needs: the checks of `devops devcontainer doctor` (#11374).

Each check gives one row for each thing that is missing, with the command that fixes it, or one
row that says what is in order. The checks only read, and no row holds text of another program or
the value of a setting that is a credential.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import tomllib
from collections.abc import Iterator
from enum import StrEnum
from pathlib import Path
from typing import Any, Final, NamedTuple

from pydantic import BaseModel

from devops_cli.config import os_keyring
from devops_cli.config.constants import (
    CONST_CLAUDE_CONFIG_DIR_ENV,
    CONST_CLAUDE_SETTINGS_PATH,
    CONST_CLAUDE_STATE_NAME,
    CONST_GIT_DIR_NAME,
    CONST_K8S_MINIKUBE_CONTEXT,
    CONST_PYPROJECT_FILENAME,
    CONST_WORKSTATION_CHECK_TIMEOUT_SECONDS,
)
from devops_cli.config.settings import Settings, dotted_get, load_settings
from devops_cli.core.cli import repo_label
from devops_cli.core.process import run_subprocess
from devops_cli.devcontainer.agent_state_backup import S3_PREFIX
from devops_cli.devcontainer.own_clones import (
    HOOK_ERRORS,
    is_own_repository,
    missing_hook_types,
    workspace_clones,
)
from devops_cli.github.rate_limiter import run_gh
from devops_cli.k8s.context import configured_context
from devops_cli.lang import MESSAGES
from devops_cli.security.secrets import build_secret_registry, resolve_secret

_TEXT = MESSAGES.workstation

ENVIRONMENT: Final[str] = "Environment"
GIT_HOOKS: Final[str] = "Git hooks"
SETTINGS_PATHS: Final[str] = "Settings paths"
CREDENTIALS: Final[str] = "Credentials"
SIGN_INS: Final[str] = "Sign-ins"
PLUGINS: Final[str] = "Plugins"

_UV_SYNC = ("uv", "sync", "--all-groups", "--all-extras")
UV_CHECK: Final[tuple[str, ...]] = (*_UV_SYNC, "--check")
GH_STATUS: Final[tuple[str, ...]] = ("auth", "status")
CLUSTER_STATUS: Final[tuple[str, ...]] = ("auth", "can-i", "get", "pods", "--all-namespaces")
PLUGIN_LIST: Final[tuple[str, ...]] = ("claude", "plugin", "list", "--json")
PLUGIN_OPTIONS: Final[tuple[str, ...]] = ("claude", "plugin", "configure")
_UNLOCK_KEYRING = "devops devcontainer unlock-keyring"


class RowState(StrEnum):
    """`fail` is a missing thing, and `warn` one that is unknown or that a service may not need."""

    OK = "ok"
    WARN = "warn"
    FAIL = "fail"


class DoctorRow(NamedTuple):
    """One answer of a check: its state, what shows it, and the command that fixes it."""

    name: str
    state: RowState
    evidence: str
    fix: str = ""


class _ServiceCredential(NamedTuple):
    """The credentials of which a service needs one when `setting` has a value that starts with
    `prefix`.

    `required` is False for a service that can answer with no credential, or for which the CLI can
    get one from the cluster.
    """

    setting: str
    any_of: tuple[str, ...]
    required: bool = True
    prefix: str = ""


_SERVICE_CREDENTIALS: Final[tuple[_ServiceCredential, ...]] = (
    _ServiceCredential("gitea.url", ("gitea.token",)),
    _ServiceCredential("cloudflare.account_id", ("cloudflare.api_token",)),
    _ServiceCredential("service.api.url", ("service.api.cli_token",)),
    _ServiceCredential("store.s3_endpoint", ("store.access_key_id",)),
    _ServiceCredential("store.s3_endpoint", ("store.secret_access_key",)),
    _ServiceCredential("devcontainer.backup_repository", ("devcontainer.backup_password",)),
    _ServiceCredential(
        "devcontainer.backup_repository",
        ("devcontainer.backup_access_key_id",),
        prefix=S3_PREFIX,
    ),
    _ServiceCredential(
        "devcontainer.backup_repository",
        ("devcontainer.backup_secret_access_key",),
        prefix=S3_PREFIX,
    ),
    _ServiceCredential("grafana.url", ("grafana.token", "grafana.password"), required=False),
    _ServiceCredential("argocd.url", ("argocd.token", "argocd.password"), required=False),
    _ServiceCredential("ai.gateway_url", ("ai.api_key",), required=False),
    _ServiceCredential("qdrant.url", ("qdrant.api_key",), required=False),
    _ServiceCredential("valkey.url", ("valkey.password",), required=False),
    _ServiceCredential("roadmap.state.url", ("roadmap.state.password",), required=False),
)

# The CLI makes the folders of this section when it first writes to them.
_SECTIONS_MADE_ON_USE: Final[frozenset[str]] = frozenset({"data"})


class _Checkouts(NamedTuple):
    """The checkouts that need an environment and hooks, as seen from the workspace folder."""

    workspace: Path
    repos: list[Path]

    def label(self, repo: Path) -> str:
        """The name of a checkout in a row."""
        return repo.name if repo == self.workspace else repo_label(repo)

    def command(self, repo: Path, *argv: str) -> str:
        """The command line that runs `argv` in a checkout from the workspace folder."""
        line = shlex.join(argv)
        if repo == self.workspace:
            return line
        inside = repo.is_relative_to(self.workspace)
        folder = repo.relative_to(self.workspace) if inside else repo
        return f"cd {shlex.quote(str(folder))} && {line}"


def workstation_rows(workspace_dir: Path) -> list[DoctorRow]:
    """The rows of all checks for the workspace at `workspace_dir`."""
    settings = load_settings()
    locked = os_keyring.default_collection_locked() is True
    return [
        *local_rows(workspace_dir),
        *_credentials(settings, locked=locked),
        *(_sign_ins(locked=locked) or [_ok(SIGN_INS, _TEXT.sign_ins_ok)]),
    ]


def local_rows(workspace_dir: Path) -> list[DoctorRow]:
    """The rows of the checks that need no keyring and no answer of GitHub or of a cluster.

    A container start shows these only. Its keyring is locked until a person opens a terminal.
    """
    workspace = workspace_dir.resolve()
    settings = load_settings()
    checkouts = _Checkouts(workspace, _own_checkouts(workspace, settings))
    return [
        *(_environment(checkouts) or [_ok(ENVIRONMENT, _TEXT.environment_ok)]),
        *(_git_hooks(checkouts) or [_ok(GIT_HOOKS, _TEXT.hooks_ok)]),
        *(_settings_paths(settings) or [_ok(SETTINGS_PATHS, _TEXT.paths_ok)]),
        *(_plugins(workspace) or [_ok(PLUGINS, _TEXT.plugins_ok)]),
    ]


def needs_fix(rows: list[DoctorRow]) -> bool:
    """Whether a row has the state `fail`. A row in the state `warn` does not count."""
    return any(row.state is RowState.FAIL for row in rows)


def _ok(name: str, evidence: str) -> DoctorRow:
    return DoctorRow(name, RowState.OK, evidence)


def _fail(name: str, evidence: str, fix: str = "") -> DoctorRow:
    return DoctorRow(name, RowState.FAIL, evidence, fix)


def _own_checkouts(workspace: Path, settings: Settings) -> list[Path]:
    """The workspace when it is a checkout, its own clones and the own `gitea.extra_checkouts`."""
    extra = [Path(path).expanduser() for path in settings.gitea.extra_checkouts]
    found = [
        *([workspace] if (workspace / CONST_GIT_DIR_NAME).exists() else []),
        *workspace_clones(workspace, settings).own,
        *(path for path in extra if is_own_repository(path, settings)),
    ]
    checkouts: dict[Path, Path] = {}
    for path in found:
        checkouts.setdefault(path.resolve(), path)
    return list(checkouts.values())


def _answers(argv: tuple[str, ...], cwd: Path | None = None) -> str | None:
    """The output of `argv`, or None when it fails, does not start or does not end in time."""
    try:
        result = run_subprocess(
            list(argv),
            cwd=cwd,
            quiet=True,
            timeout=CONST_WORKSTATION_CHECK_TIMEOUT_SECONDS,
            extra_allowed_env={CONST_CLAUDE_CONFIG_DIR_ENV},
        )
    except OSError, subprocess.SubprocessError:
        return None
    return result.stdout if result.returncode == 0 else None


# =============================================================================
# The checkouts
# =============================================================================


def _environment(checkouts: _Checkouts) -> list[DoctorRow]:
    rows = []
    for repo in checkouts.repos:
        label = checkouts.label(repo)
        if _is_python_project(repo) and _answers(UV_CHECK, repo) is None:
            fix = checkouts.command(repo, *_UV_SYNC)
            rows.append(_fail(ENVIRONMENT, _TEXT.venv_outdated.format(repo=label), fix))
        if (repo / "package.json").is_file() and not (repo / "node_modules").is_dir():
            install = "ci" if (repo / "package-lock.json").is_file() else "install"
            fix = checkouts.command(repo, "npm", install)
            rows.append(_fail(ENVIRONMENT, _TEXT.no_node_modules.format(repo=label), fix))
    return rows


def _is_python_project(repo: Path) -> bool:
    """Whether uv can sync `repo`: a `pyproject.toml` can also hold only the settings of tools."""
    try:
        text = (repo / CONST_PYPROJECT_FILENAME).read_text(encoding="utf-8")
        return "project" in tomllib.loads(text)
    except FileNotFoundError:
        return False
    except ValueError:
        return True  # uv gives the error, so the row of the checkout fails


def _git_hooks(checkouts: _Checkouts) -> list[DoctorRow]:
    rows = []
    for repo in checkouts.repos:
        label = checkouts.label(repo)
        try:
            missing = missing_hook_types(repo)
        except HOOK_ERRORS:
            rows.append(_fail(GIT_HOOKS, _TEXT.hooks_unreadable.format(repo=label)))
            continue
        if missing:
            evidence = _TEXT.hooks_missing.format(repo=label, types=", ".join(missing))
            fix = checkouts.command(repo, "uv", "run", "pre-commit", "install")
            rows.append(_fail(GIT_HOOKS, evidence, fix))
    return rows


# =============================================================================
# The settings
# =============================================================================


def _settings_paths(settings: Settings) -> list[DoctorRow]:
    paths = [
        *_set_paths(settings),
        *(("gitea.extra_checkouts", Path(path)) for path in settings.gitea.extra_checkouts),
    ]
    return [
        _fail(
            SETTINGS_PATHS,
            _TEXT.path_missing.format(key=key, path=path),
            f"devops config set {key.partition('[')[0]} <value>",
        )
        for key, path in paths
        if (absolute := path.expanduser()).is_absolute() and not absolute.exists()
    ]


def _set_paths(model: BaseModel, prefix: str = "") -> Iterator[tuple[str, Path]]:
    """Each path of `model` that a file or a variable sets, with its dotted key."""
    for name in sorted(model.model_fields_set):
        value: Any = getattr(model, name, None)
        key = f"{prefix}{name}"
        if key in _SECTIONS_MADE_ON_USE:
            continue
        if isinstance(value, Path):
            yield key, value
        elif isinstance(value, BaseModel):
            yield from _set_paths(value, f"{key}.")
        elif isinstance(value, list):
            for index, item in enumerate(value):
                if isinstance(item, BaseModel):
                    yield from _set_paths(item, f"{key}[{index}].")


def _credentials(settings: Settings, *, locked: bool) -> list[DoctorRow]:
    configured = [
        entry
        for entry in _SERVICE_CREDENTIALS
        if (value := dotted_get(settings, entry.setting)) and str(value).startswith(entry.prefix)
    ]
    if configured and locked:
        warning = _TEXT.credentials_locked
        return [DoctorRow(CREDENTIALS, RowState.WARN, warning, _UNLOCK_KEYRING)]
    rows, present = [], []
    for entry in configured:
        found = [key for key in entry.any_of if _has_value(key, settings)]
        present += found
        if not found:
            state = RowState.FAIL if entry.required else RowState.WARN
            evidence = _TEXT.no_credential if entry.required else _TEXT.no_optional_credential
            text = evidence.format(keys=" or ".join(entry.any_of), setting=entry.setting)
            rows.append(DoctorRow(CREDENTIALS, state, text, f"devops config set {entry.any_of[0]}"))
    if present:
        rows.insert(0, _ok(CREDENTIALS, _TEXT.credentials_ok.format(keys=", ".join(present))))
    return rows or [_ok(CREDENTIALS, _TEXT.credentials_not_needed)]


def _has_value(key: str, settings: Settings) -> bool:
    """Whether the credential has a value. A masked value is what an export leaves in its place."""
    value = resolve_secret(build_secret_registry()[key], lambda: settings)
    return bool(value) and not str(value).startswith("*")


# =============================================================================
# The sign-ins and the plugins
# =============================================================================


def _sign_ins(*, locked: bool) -> list[DoctorRow]:
    rows = []
    # gh keeps its token in the keyring, and waits for a locked one.
    if locked:
        rows.append(DoctorRow(SIGN_INS, RowState.WARN, _TEXT.github_locked, _UNLOCK_KEYRING))
    elif not _github_answers():
        rows.append(_fail(SIGN_INS, _TEXT.github_signed_out, "gh auth login"))
    context = cluster_to_check()
    if context and _answers(("kubectl", "--context", context, *CLUSTER_STATUS)) is None:
        evidence = _TEXT.cluster_signed_out.format(context=context)
        fix = f"devops k8s doctor --context {shlex.quote(context)}"
        rows.append(_fail(SIGN_INS, evidence, fix))
    return rows


def cluster_to_check() -> str | None:
    """The configured context. minikube is a cluster of the workstation and needs no sign-in."""
    context = configured_context()
    return None if context == CONST_K8S_MINIKUBE_CONTEXT else context


def _github_answers() -> bool:
    try:
        result = run_gh(
            list(GH_STATUS), quiet=True, timeout=CONST_WORKSTATION_CHECK_TIMEOUT_SECONDS
        )
    except OSError, subprocess.SubprocessError:
        return False
    return result.returncode == 0


def _plugins(workspace: Path) -> list[DoctorRow]:
    settings_file = workspace / CONST_CLAUDE_SETTINGS_PATH
    if not settings_file.is_file():
        return []
    try:
        enabled = json.loads(settings_file.read_text(encoding="utf-8")).get("enabledPlugins", {})
        wanted = sorted(name for name, turned_on in enabled.items() if turned_on)
    except ValueError, AttributeError:
        return [_fail(PLUGINS, _TEXT.plugin_settings_unreadable)]
    if not wanted:
        return []
    listed = _installed_plugins(workspace)
    if listed is None:
        return [_fail(PLUGINS, _TEXT.claude_no_answer, "claude doctor")]
    rows = []
    for name in wanted:
        if name not in listed:
            fix = f"claude plugin install {shlex.quote(name)} --scope project"
            rows.append(_fail(PLUGINS, _TEXT.plugin_missing.format(plugin=name), fix))
            continue
        unset = _unset_required_options(name, workspace)
        fix = f"/plugin configure {name}"
        if unset is None:
            evidence = _TEXT.plugin_options_unknown.format(plugin=name)
            rows.append(DoctorRow(PLUGINS, RowState.WARN, evidence, fix))
        elif unset:
            evidence = _TEXT.plugin_option_unset.format(plugin=name, options=", ".join(unset))
            rows.append(_fail(PLUGINS, evidence, fix))
    return rows


def _installed_plugins(workspace: Path) -> set[str] | None:
    """The plugins that load in the workspace, or None when Claude Code gives no list.

    The first run of `claude` writes its state file, and this command writes no file. With no
    state file, no plugin is installed.
    """
    if not _claude_state_file().is_file():
        return set()
    try:
        plugins = json.loads(_answers(PLUGIN_LIST, workspace) or "")
        return {plugin["id"] for plugin in plugins if not plugin.get("errors")}
    except ValueError, KeyError, TypeError, AttributeError:
        return None


def _claude_state_file() -> Path:
    """The file in which Claude Code keeps its state."""
    return (
        Path(os.environ.get(CONST_CLAUDE_CONFIG_DIR_ENV) or Path.home()) / CONST_CLAUDE_STATE_NAME
    )


def _unset_required_options(plugin: str, workspace: Path) -> list[str] | None:
    """The required options of `plugin` that have no value, or None when Claude Code names none.

    The answer also holds the values of the options that are no secret. No row shows them.
    """
    try:
        answer = json.loads(_answers((*PLUGIN_OPTIONS, plugin, "--json"), workspace) or "")
        return [name for name in answer["unconfigured"] if answer["schema"][name].get("required")]
    except ValueError, KeyError, TypeError, AttributeError:
        return None
