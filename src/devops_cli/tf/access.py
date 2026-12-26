"""Agent access level, core budget floor, and reader App credentials for `tf/github` stacks (#5320)."""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, NoReturn

from devops_cli.config.constants import (
    CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS,
    CONST_TF_GITHUB_READER_SLUG,
)
from devops_cli.config.defaults import (
    DEFAULT_TF_GITHUB_CORE_BUDGET_FLOOR,
    DEFAULT_TF_INTERRUPT_GRACE_SECONDS,
)
from devops_cli.core.caller import is_agent_caller
from devops_cli.exceptions import ConfigurationError
from devops_cli.exceptions.git import GitHubUnauthenticatedError
from devops_cli.exceptions.tf import TFAccessRefusedError, TFBudgetError
from devops_cli.lang import ERRORS

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings

TF_STACKS_KEY: Final[str] = "tf.stacks"
TF_AGENT_ACCESS_KEY: Final[str] = f"{TF_STACKS_KEY}[].agent_access"
TF_GITHUB_READER_APP_ID_KEY: Final[str] = "tf.github_reader.app_id"
TF_GITHUB_READER_INSTALLATION_ID_KEY: Final[str] = "tf.github_reader.installation_id"
TF_GITHUB_READER_PRIVATE_KEY_KEY: Final[str] = "tf.github_reader.private_key"
_AGENT_PLAN_ALLOWED_ACTIONS: Final[frozenset[str]] = frozenset(
    {"plan", "show", "output", "state:list", "state:show"}
)
_STATE_WRITE_VERBS: Final[frozenset[str]] = frozenset({"apply", "destroy", "import"})
_STATE_READ_ACTIONS: Final[frozenset[str]] = frozenset(
    {"state", "state:list", "state:show", "state:pull"}
)
# `plan-stack` of WorkflowTemplate `github-settings-drift` joins the path to the root of its clone.
_DRIFT_STACK_PREFIX: Final[str] = "tf/github/"


class TFAccessLevel(StrEnum):
    """What an agent may do on a configured OpenTofu stack. A person may do everything."""

    PLAN = "plan"
    APPLY = "apply"


def normalize_stack_path(path: Path | str) -> str:
    """Normalize stack path separators and leading/trailing markers for deterministic comparisons."""
    parts = [part for part in str(path).replace("\\", "/").split("/") if part and part != "."]
    return "/".join(parts)


def is_github_stack_path(path: Path | str) -> bool:
    """Whether `path` points inside a `tf/github` directory tree."""
    parts = Path(str(path).replace("\\", "/")).parts
    return any((first, second) == ("tf", "github") for first, second in itertools.pairwise(parts))


def _stack_matches_target(target: Path, configured_path: str) -> bool:
    norm = normalize_stack_path(configured_path)
    if not norm:
        return False
    entry_parts = tuple(norm.split("/"))
    resolved_target = target.resolve()
    target_parts = resolved_target.parts
    if len(target_parts) >= len(entry_parts) and target_parts[-len(entry_parts) :] == entry_parts:
        return True
    return Path(configured_path).resolve() == resolved_target


def stack_agent_access(target: Path, settings: Settings | None = None) -> TFAccessLevel | None:
    """Resolve `agent_access` for `target`, defaulting `tf/github` stacks to `plan`."""
    from devops_cli.config.settings import load_settings

    active = settings or load_settings()
    for entry in active.tf.stacks:
        if _stack_matches_target(target, entry.path):
            if entry.agent_access is not None:
                return entry.agent_access
            return TFAccessLevel.PLAN if is_github_stack_path(target) else None
    return TFAccessLevel.PLAN if is_github_stack_path(target) else None


def stack_repo(target: Path, settings: Settings | None = None) -> str | None:
    """Configured `owner/name` repository for `target` from `tf.stacks`, or None (#5328)."""
    from devops_cli.config.settings import load_settings

    active = settings or load_settings()
    for entry in active.tf.stacks:
        if _stack_matches_target(target, entry.path):
            return entry.repo
    return None


def drift_stacks(settings: Settings | None = None) -> list[dict[str, str]]:
    """The `repo` and `path` of each `tf.stacks` entry that the nightly GitHub settings drift run
    plans: an entry with a `repo` and a path from the root of that repository under `tf/github/`.
    The path is in its normal form, as `TFConfig` compares it, so `./tf/github/x/` gives
    `tf/github/x`.

    Raises `ConfigurationError` that names `tf.stacks` when no entry qualifies, so the run fails
    and its alert fires, as `run_drift_all` fails on an empty `infra.repos` (#9284).
    """
    from devops_cli.config.settings import load_settings

    active = settings or load_settings()
    entries = ((entry.repo, normalize_stack_path(entry.path)) for entry in active.tf.stacks)
    stacks = [
        {"repo": repo, "path": path}
        for repo, path in entries
        if repo and path.startswith(_DRIFT_STACK_PREFIX)
    ]
    if not stacks:
        raise ConfigurationError(
            ERRORS.tf.drift_stacks_none.format(key=TF_STACKS_KEY, prefix=_DRIFT_STACK_PREFIX),
            key=TF_STACKS_KEY,
        )
    return stacks


def record_drift(root: Path, changes: int) -> None:
    """Set the gauge of the `tf.stacks` entry whose checkout holds the OpenTofu root `root` to the
    number of counted changes. A root that no entry names sends nothing, so the labels hold a
    bounded set of values (rule TM3 of docs/SERVICE_PATTERNS.md). The names are compared as text: an
    origin can be another host than GitHub, and no name may end the check."""
    from devops_cli.config.settings import load_settings
    from devops_cli.core.repo import find_repo_root, get_repo_origin_name
    from devops_cli.telemetry.instruments import TF_DRIFT_CHANGES, bounded_label, emit

    checkout = find_repo_root(root)
    origin = get_repo_origin_name(checkout)
    if origin is None:
        return
    repo = origin.casefold()
    path = normalize_stack_path(root.resolve().relative_to(checkout).as_posix())
    named = {
        (entry.repo.casefold(), normalize_stack_path(entry.path))
        for entry in load_settings().tf.stacks
        if entry.repo
    }
    if (repo, path) in named:
        labels = {"repo": bounded_label(repo), "stack": bounded_label(path)}
        emit(TF_DRIFT_CHANGES, float(changes), labels)


def _has_flag(args: Sequence[str], flag_name: str) -> bool:
    """Whether `args` sets `-<flag_name>` or `--<flag_name>` (unless explicitly `=false`)."""
    for arg in args:
        if arg == "--":
            break
        if not arg.startswith("-"):
            continue
        stripped = arg.lstrip("-")
        name, sep, value = stripped.partition("=")
        if name == flag_name and (not sep or value.lower() != "false"):
            return True
    return False


def tf_guard_action(verb: str, extra_args: Sequence[str] = ()) -> str:
    """Build the canonical guard action string for a `devops tf` verb and its trailing args."""
    if verb == "state":
        subcommand: str | None = None
        for arg in extra_args:
            if arg == "--":
                break
            if not arg.startswith("-"):
                subcommand = arg
                break
        base = f"state:{subcommand}" if subcommand else "state"
    else:
        base = verb
    suffixes: list[str] = []
    if verb == "show" and _has_flag(extra_args, "json"):
        suffixes.append("json")
    if _has_flag(extra_args, "show-sensitive"):
        suffixes.append("sensitive")
    return "+".join([base, *suffixes])


def tf_interrupt_grace(args: Sequence[str]) -> float | None:
    """The `interrupt_grace` of `run_subprocess` for `tofu <args>`: the time to save the state for a
    command that writes it, and None for each other command. `tofu` loses a resource in flight at
    a second signal, and SIGKILL leaves the lock on the state."""
    verb, *rest = args
    action = tf_guard_action(verb, rest).partition("+")[0]
    if verb in _STATE_WRITE_VERBS or (verb == "state" and action not in _STATE_READ_ACTIONS):
        return DEFAULT_TF_INTERRUPT_GRACE_SECONDS
    return None


def refuse_agent_sensitive_read(detail: str, *, key: str = TF_AGENT_ACCESS_KEY) -> NoReturn:
    """Raise `TFAccessRefusedError` for a sensitive OpenTofu read by an agent caller."""
    raise TFAccessRefusedError(
        ERRORS.tf.agent_sensitive_read_refused.format(detail=detail),
        key=key,
    )


def require_agent_access(target: Path, *, action: str, settings: Settings | None = None) -> None:
    """Enforce agent sensitive-read refusals (every stack) and plan-level write refusals."""
    if not is_agent_caller():
        return
    parts = action.split("+")
    base = parts[0]
    flags = set(parts[1:])
    if "sensitive" in flags:
        refuse_agent_sensitive_read("OpenTofu with -show-sensitive")
    if base == "show" and "json" in flags:
        refuse_agent_sensitive_read("devops tf show -json")
    if base == "state:pull":
        refuse_agent_sensitive_read("devops tf state pull")
    if base in _AGENT_PLAN_ALLOWED_ACTIONS:
        return
    level = stack_agent_access(target, settings)
    if level is None or level is TFAccessLevel.APPLY:
        return
    raise TFAccessRefusedError(
        ERRORS.tf.agent_access_refused.format(
            action=base,
            stack=str(target),
            level=level.value,
            needed=TFAccessLevel.APPLY.value,
            key=TF_AGENT_ACCESS_KEY,
        ),
        key=TF_AGENT_ACCESS_KEY,
    )


def check_github_core_budget(*, floor: int = DEFAULT_TF_GITHUB_CORE_BUDGET_FLOOR) -> None:
    """Refuse a `tf/github` plan when the shared `run_gh` core ledger is below `floor`."""
    from devops_cli.github.rate_limiter import get_github_rate_limiter

    quota = get_github_rate_limiter().get_quota("core")
    if not quota.is_valid():
        return
    remaining = quota.remaining or 0
    if remaining >= floor:
        return
    reset_at = (
        datetime.fromtimestamp(quota.reset_epoch, UTC).isoformat()
        if quota.reset_epoch is not None
        else "unknown"
    )
    raise TFBudgetError(
        ERRORS.tf.core_budget_below_floor.format(remaining=remaining, floor=floor, reset=reset_at),
        remaining=remaining,
        floor=floor,
    )


def reader_github_env(settings: Settings | None = None) -> dict[str, str]:
    """Mint a read-only installation token for `devops-settings-reader` on agent plans."""
    if not is_agent_caller():
        return {}
    from devops_cli.config.settings import (
        get_tf_github_reader_private_key,
        load_settings,
    )
    from devops_cli.github.app_installation import GitHubApp, mint_installation_token

    active = settings or load_settings()
    reader = active.tf.github_reader
    private_key = (get_tf_github_reader_private_key(active) or "").strip()
    if reader.app_id is None or reader.installation_id is None or not private_key:
        raise ConfigurationError(
            ERRORS.tf.reader_credentials_missing.format(
                app_id_key=TF_GITHUB_READER_APP_ID_KEY,
                installation_id_key=TF_GITHUB_READER_INSTALLATION_ID_KEY,
                private_key_key=TF_GITHUB_READER_PRIVATE_KEY_KEY,
            ),
            key=TF_GITHUB_READER_PRIVATE_KEY_KEY,
        )

    app = GitHubApp(
        app_id=reader.app_id,
        installation_id=reader.installation_id,
        slug=CONST_TF_GITHUB_READER_SLUG,
        private_key=private_key,
        permissions=CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS,
        key_source=TF_GITHUB_READER_PRIVATE_KEY_KEY,
    )
    try:
        token, _expires_at = mint_installation_token(app)
    except GitHubUnauthenticatedError as exc:
        raise TFAccessRefusedError(
            ERRORS.tf.reader_token_failed.format(reason=exc.message),
            key=TF_GITHUB_READER_PRIVATE_KEY_KEY,
        ) from exc
    return {"GITHUB_TOKEN": token}


def drift_github_env(target: Path, settings: Settings | None = None) -> dict[str, str]:
    """Mint a Service App token scoped to `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` (#5328)."""
    from devops_cli.config.settings import (
        get_service_github_app_private_key,
        load_settings,
    )
    from devops_cli.github.app_installation import (
        configured_app,
        mint_installation_token,
    )

    active = settings or load_settings()
    configured_repo = stack_repo(target, active)
    app = configured_app(
        CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS,
        repository=configured_repo,
    )
    if not app.private_key:
        fallback_key = (get_service_github_app_private_key(active) or "").strip()
        if fallback_key:
            app = replace(app, private_key=fallback_key)
    try:
        token, _expires_at = mint_installation_token(app)
    except GitHubUnauthenticatedError as exc:
        raise TFAccessRefusedError(
            ERRORS.tf.reader_token_failed.format(reason=exc.message),
            key="service.github_app.private_key",
        ) from exc
    return {"GITHUB_TOKEN": token}


def prepare_tf_stack_run(
    target: Path,
    *,
    action: str,
    dry_run: bool = False,
    settings: Settings | None = None,
) -> dict[str, str] | None:
    """Enforce agent access, core budget floor, and reader/drift App token before running `tofu`."""
    from devops_cli.config.settings import load_settings

    active = settings or load_settings()
    require_agent_access(target, action=action, settings=active)
    if not is_github_stack_path(target) or action.split("+", 1)[0] != "plan":
        return None
    check_github_core_budget()
    if dry_run:
        return None
    if active.service.github_app.drift_check:
        return drift_github_env(target, active)
    if not is_agent_caller():
        return None
    return reader_github_env(active)


__all__ = [
    "TF_AGENT_ACCESS_KEY",
    "TF_GITHUB_READER_APP_ID_KEY",
    "TF_GITHUB_READER_INSTALLATION_ID_KEY",
    "TF_GITHUB_READER_PRIVATE_KEY_KEY",
    "TF_STACKS_KEY",
    "TFAccessLevel",
    "check_github_core_budget",
    "drift_github_env",
    "drift_stacks",
    "is_github_stack_path",
    "normalize_stack_path",
    "prepare_tf_stack_run",
    "reader_github_env",
    "refuse_agent_sensitive_read",
    "require_agent_access",
    "stack_agent_access",
    "stack_repo",
    "tf_guard_action",
]
