"""Subprocess execution utility with consolidated timeouts, error handling, and dry-run support."""

from __future__ import annotations

import asyncio
import contextlib
import errno
import fnmatch
import logging
import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import IO, Any, Protocol

# The stop of a child tree (#8401) is the one user of psutil: pyproject.toml bans it elsewhere.
import psutil  # noqa: TID251

from devops_cli.config.constants import (
    CONST_CODE_LOADING_ENV_PATTERNS,
    CONST_DATA_EGRESS_ENV_VARS,
    CONST_EXIT_COMMAND_NOT_FOUND,
    CONST_GH_AUTH_ENV_VAR,
    CONST_GH_AUTH_SUBCOMMAND,
    CONST_GH_CLI,
    CONST_GH_LOGIN_ENV_VARS,
    CONST_GH_NON_API_COMMANDS,
    CONST_GH_TOKEN_ENV_VARS,
    CONST_GIT_ACCEPTED_ENV,
    CONST_GIT_CLI,
    CONST_GIT_CONFIG_ENV_PATTERNS,
    CONST_GIT_ISOLATED_CONFIG_ENV,
    CONST_GIT_LOCAL_ONLY_ENV,
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
)
from devops_cli.config.defaults import (
    DEFAULT_CHILD_STOP_GRACE_SECONDS,
    DEFAULT_GH_AUTH_TOKEN_ATTEMPTS,
    DEFAULT_GH_AUTH_TOKEN_TIMEOUT_SECONDS,
    DEFAULT_GITHUB_APP_TOKEN_RENEW_SECONDS,
    DEFAULT_SHELL_STOP_GRACE_SECONDS,
    DEFAULT_SHELL_STOP_POLL_SECONDS,
    DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
)
from devops_cli.core import clock
from devops_cli.dry_run import is_dry_run
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.git import (
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnauthenticatedError,
    GitHubUnreadError,
)
from devops_cli.telemetry.instruments import SUBPROCESS_DURATION, emit
from devops_cli.telemetry.tracer import SpanHandle, get_tracer, trace_span

logger = logging.getLogger(__name__)

_PROC_ROOT = Path("/proc")
# PIDFD_SIGNAL_PROCESS_GROUP of Linux 6.9 and later; the stdlib has no constant for it.
_PIDFD_SIGNAL_PROCESS_GROUP = 4

# The children that the seam started and that still run (#8514), by pid. A worker thread adds and
# removes an entry; a SIGTERM handler copies the dict in one call and takes no lock, so it never
# waits on a lock that the interrupted thread can hold.
_LIVE_CHILDREN: dict[int, Any] = {}
_CHILD_STOP_LOCK = threading.Lock()
_STOPPING = False

# How long a child of its own session has to end after the SIGINT of a Ctrl+C, before its tree
# gets SIGTERM: the wait of `subprocess.run` for a child after a Ctrl+C (#6691).
_SIGINT_WAIT_SECONDS = 0.25

_QUIET_SUBPROCESS_ARGS = frozenset(
    {
        "rev-parse",
        "symbolic-ref",
        "for-each-ref",
        "diff",
        "cat-file",
        "tag",
        "remote",
        "status",
    }
)

DEFAULT_ALLOWED_ENV_VARS: frozenset[str] = frozenset(
    {
        "PATH",
        "PATHEXT",
        "COMSPEC",
        "SYSTEMROOT",
        "WINDIR",
        "SYSTEMDRIVE",
        "HOME",
        "USER",
        "LOGNAME",
        "HOMEDRIVE",
        "HOMEPATH",
        "USERPROFILE",
        "TMPDIR",
        "TMP",
        "TEMP",
        "TERM",
        "COLORTERM",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "LC_MESSAGES",
        "LC_COLLATE",
        "TZ",
        "PYTHONUNBUFFERED",
        "PYTHONDONTWRITEBYTECODE",
        "TRACEPARENT",
        "TRACESTATE",
        "KUBECONFIG",
        "DOCKER_HOST",
        "DOCKER_CONFIG",
        "DOCKER_TLS_VERIFY",
        "DOCKER_CERT_PATH",
        "GIT_AUTHOR_NAME",
        "GIT_AUTHOR_EMAIL",
        "GIT_COMMITTER_NAME",
        "GIT_COMMITTER_EMAIL",
        "CI",
        # A number only. `pytest-xdist` counts the CPUs of the node, not of the pod, so a child that
        # runs `pytest` (the test suite) must keep the bound that the runner pod sets
        # (#2806).
        "PYTEST_XDIST_AUTO_NUM_WORKERS",
        "XDG_RUNTIME_DIR",
        "DBUS_SESSION_BUS_ADDRESS",
    }
)

# uv's own settings reach a child `uv run`, so it keeps the interpreter, cache and Python install
# directory the environment was built with instead of rebuilding it (#1735); a uv credential such
# as UV_PUBLISH_TOKEN still matches a denied pattern. The prefix lets UV_PYTHON and
# UV_PYTHON_INSTALL_DIR through from the environment of the person, although a caller may not set
# them: the gate on a CI runner needs both (#2673).
DEFAULT_ALLOWED_ENV_PREFIXES: tuple[str, ...] = (
    "DEVOPS_CLI_",
    "OTEL_",
    "W3C_",
    "LC_",
    "UV_",
)

DEFAULT_DENIED_ENV_PATTERNS: tuple[str, ...] = (
    "*TOKEN*",
    "*SECRET*",
    "*KEY*",
    "*PASSWORD*",
    "*CREDENTIAL*",
    "*AUTH*",
    "*PRIVATE*",
    # Names the environment whose bin/python uv starts. No file of the repository sets it, so the
    # prefix of DEFAULT_ALLOWED_ENV_PREFIXES does not pass it (#2673).
    "UV_PROJECT_ENVIRONMENT",
    # Name a directory of tools that uv starts, and a file of keys that uv puts into the program of
    # `uv run`. No file of the repository sets either key (#2750).
    "UV_TOOL_DIR",
    "UV_ENV_FILE",
)


def _is_env_var_denied(
    key: str, denied_patterns: tuple[str, ...] = DEFAULT_DENIED_ENV_PATTERNS
) -> bool:
    """Whether the upper-case key matches one of `denied_patterns`, by default the credentials."""
    upper_key = key.upper()
    return any(fnmatch.fnmatchcase(upper_key, pat) for pat in denied_patterns)


def _is_env_override_refused(key: str, value: str) -> bool:
    """Whether a caller may not set `key` to `value`: a pattern of `CONST_CODE_LOADING_ENV_PATTERNS`
    matches it, and it is not a git key that `CONST_GIT_ACCEPTED_ENV` names, nor a key of
    `CONST_GIT_ISOLATED_CONFIG_ENV` or `CONST_GIT_LOCAL_ONLY_ENV` with its one value."""
    if value in (CONST_GIT_ISOLATED_CONFIG_ENV.get(key), CONST_GIT_LOCAL_ONLY_ENV.get(key)):
        return False
    return (
        key.upper() not in CONST_GIT_ACCEPTED_ENV
        and _is_env_var_denied(key, CONST_CODE_LOADING_ENV_PATTERNS)
    ) or key.upper() in CONST_DATA_EGRESS_ENV_VARS


def _is_env_var_allowed(
    key: str,
    *,
    allowed_vars: frozenset[str] = DEFAULT_ALLOWED_ENV_VARS,
    allowed_prefixes: tuple[str, ...] = DEFAULT_ALLOWED_ENV_PREFIXES,
    extra_allowed: frozenset[str] | set[str] | None = None,
) -> bool:
    """Predicate determining if an environment variable key is safe to pass to child processes."""
    upper_key = key.upper()
    if upper_key in allowed_vars:
        return True
    if extra_allowed and (key in extra_allowed or upper_key in extra_allowed):
        return True
    return any(upper_key.startswith(p.upper()) for p in allowed_prefixes)


def build_subprocess_env(
    env: dict[str, str] | None = None,
    *,
    isolate_env: bool = True,
    extra_allowed_keys: set[str] | list[str] | frozenset[str] | None = None,
) -> dict[str, str]:
    """Build a sanitized subprocess environment isolating ambient credentials and secrets.

    When isolate_env is True (default), ambient environment variables are filtered
    against DEFAULT_ALLOWED_ENV_VARS and DEFAULT_ALLOWED_ENV_PREFIXES, while stripping
    any variables matching DEFAULT_DENIED_ENV_PATTERNS. Caller-provided env overrides
    are merged on top of the sanitized base, preserving explicit caller intent.

    The git configuration keys of the environment (`CONST_GIT_CONFIG_ENV_PATTERNS`) reach each
    child of a person, as a shell gives them, so git reads the credential helper that the
    devcontainer sets. A process that acts as the GitHub App gives them to no child, also with
    isolation off: its image sets the helper in `/etc/gitconfig`, and the shell of the agent
    runs in its own container, which holds no App key (#3700, #6653). A caller cannot set them.
    """
    if not isolate_env:
        base_env = dict(os.environ)
    else:
        extra_set = (
            frozenset(extra_allowed_keys) | frozenset(k.upper() for k in extra_allowed_keys)
            if extra_allowed_keys
            else frozenset()
        )
        base_env = {
            k: v
            for k, v in os.environ.items()
            if not _is_env_var_denied(k) and _is_env_var_allowed(k, extra_allowed=extra_set)
        }
    if env:
        from devops_cli.exceptions.security import SecurityError

        for k, v in env.items():
            if _is_env_override_refused(k, str(v)):
                raise SecurityError(f"Prohibited dangerous environment variable override: '{k}'")
            if "\x00" in k or "\x00" in str(v):
                raise SecurityError(f"Null byte in environment variable prohibited: '{k}'")
            base_env[k] = str(v)
    git_config = {
        key: value
        for key, value in os.environ.items()
        if any(fnmatch.fnmatchcase(key, pattern) for pattern in CONST_GIT_CONFIG_ENV_PATTERNS)
    }
    if acts_as_github_app():
        for key in git_config:
            base_env.pop(key, None)
    elif isolate_env:
        base_env.update(git_config)
    return base_env


def _subprocess_span_attributes(
    cmd: list[str], bin_name: str, cwd: Path | None, timeout: float
) -> dict[str, Any]:
    """The attributes a subprocess span starts with: the program and the number of its arguments.

    The arguments go in `process.command_args` only when `telemetry.capture_command_args` turns
    them on, each one through the secret mask. The OpenTelemetry semantic conventions make
    `process.command_args` and `process.command_line` Opt-In: a command such as `devops uv run`
    or `devops gh api` passes the arguments of a person on, and an argument can be a credential
    that the mask does not find (#2025). No attribute holds `process.command_line`, which the
    conventions say not to assemble from the arguments.
    """
    attrs: dict[str, Any] = {
        "subprocess.bin": bin_name,
        "subprocess.args_count": len(cmd),
        "subprocess.cwd": str(cwd or ""),
        "subprocess.timeout_seconds": timeout,
        "process.executable.name": bin_name,
        "process.args_count": len(cmd),
        "process.working_directory": str(cwd or ""),
    }
    if get_tracer().capture_command_args:
        from devops_cli.security.sanitizer import mask_secrets

        attrs["process.command_args"] = [mask_secrets(arg) for arg in cmd]
    return attrs


def _validate_subprocess_cwd(cwd: Path | str | None) -> None:
    """Validate that subprocess working directory does not violate traversal or system path security."""
    if cwd is None:
        return
    from devops_cli.core.paths import (
        is_forbidden_system_path,
        validate_no_path_traversal,
    )
    from devops_cli.exceptions.security import SecurityError

    validate_no_path_traversal(str(cwd), label="subprocess cwd")
    resolved_cwd = Path(cwd).resolve()
    if is_forbidden_system_path(resolved_cwd):
        raise SecurityError(f"Subprocess cwd cannot reside in forbidden system directory: '{cwd}'.")


# The tokens of the process's one GitHub identity (#767), each with when it expires, by the
# permission set that it asks for: empty until a lookup finds a token. gh's token is kept for the
# life of the process, under the key None. A GitHub App's installation token keeps when it
# expires, and the next call after it comes within DEFAULT_GITHUB_APP_TOKEN_RENEW_SECONDS of that
# time mints a new one (ADR 0015). Each phase scope keeps its own token, so the lanes of the
# Service, which are threads with their own scopes, mint no token when another lane changes its
# scope (#7785). A lookup that finds none is not kept, so the next gh call looks again (#6671). A
# git child of a person keeps that failed lookup (`_git_lookup_failed`), so a process with no login
# starts no `gh auth token` before each git call (#6691).
type _TokenCacheKey = (
    tuple[str, frozenset[tuple[str, str]] | None] | frozenset[tuple[str, str]] | None
)
_github_tokens: dict[_TokenCacheKey, tuple[str, datetime | None]] = {}
_git_lookup_failed = False
# The permission keys whose failed renewal is already logged. A run of failed renewals logs once;
# a renewal that works ends the run, so the next failure logs again (#8410).
_renewal_failure_logged: set[_TokenCacheKey] = set()
_GITHUB_TOKEN_LOCK = threading.Lock()
_PHASE_TOKEN_PERMISSIONS: ContextVar[dict[str, str] | None] = ContextVar(
    "github_phase_token_permissions", default=None
)
_ACTIVE_INSTALLATION_ID: ContextVar[int | None] = ContextVar(
    "github_active_installation_id", default=None
)


def _permissions_key(permissions: Mapping[str, str] | None) -> frozenset[tuple[str, str]] | None:
    """Order-independent key identifying the active installation token permission map."""
    return None if permissions is None else frozenset(permissions.items())


def active_token_permissions() -> dict[str, str] | None:
    """Return a copy of the active phase token permission map, or None when unscoped."""
    permissions = _PHASE_TOKEN_PERMISSIONS.get()
    return None if permissions is None else dict(permissions)


@contextlib.contextmanager
def token_permissions_scope(permissions: Mapping[str, str] | None) -> Iterator[None]:
    """Scope GitHub App installation tokens minted within the context to `permissions`."""
    scoped = None if permissions is None else dict(permissions)
    token = _PHASE_TOKEN_PERMISSIONS.set(scoped)
    try:
        yield
    finally:
        _PHASE_TOKEN_PERMISSIONS.reset(token)


@dataclass(frozen=True)
class GitHubIdentity:
    """Who the process's GitHub calls act as.

    `key` names the identity's quota ledger and session: gh's token itself, or the App's
    installation, so every token of one installation shares them. It is never shown. `login` is
    the identity's login when the identity names it without a request: the App's bot login.
    `renews` is True for the App, whose token the process mints again before it expires.
    """

    key: str = field(repr=False)
    login: str | None = None
    renews: bool = False
    installation_id: int | None = None

    def token(self) -> str:
        """The token to send as this identity: the App's current installation token, minted again
        before it expires, or gh's token, which is the identity's own key."""
        if not self.renews:
            return self.key
        if self.installation_id is not None:
            return github_token(installation_id=self.installation_id)
        return github_token()


def acts_as_github_app() -> bool:
    """Whether the process acts as the GitHub App: its environment holds the App's private key.

    Secret `devops/devops-cli` gives the key to the cluster's pods. A workstation keeps the key
    in the OS keyring only, for `devops k8s push-secrets`, so it keeps the gh login of its person,
    as gh lets GH_TOKEN take precedence over a stored login.
    """
    return bool(os.environ.get(CONST_GITHUB_APP_PRIVATE_KEY_ENV, "").strip())


def github_identity() -> GitHubIdentity:
    """The process's GitHub identity: the App's installation and bot login when the process acts
    as the App, which mints no token; otherwise gh's token, looked up as `github_token` does."""
    if acts_as_github_app():
        from devops_cli.github.app_installation import configured_app

        app = configured_app(permissions=active_token_permissions())
        return GitHubIdentity(
            key=app.ledger_key,
            login=app.bot_login,
            renews=True,
            installation_id=app.installation_id,
        )
    return GitHubIdentity(key=github_token())


def _lookup_github_token() -> tuple[str, str]:
    """Run `gh auth token`; it applies GH_TOKEN, then GITHUB_TOKEN, then gh's stored login.

    The child is a `gh auth` call, so it gets the ambient tokens and never a pinned one. A timeout
    tries again, because a loaded host can start gh slower than the limit (#4940). Returns the
    token, or "" and the unauthenticated error's message when there is none.
    """
    from tenacity import Retrying, retry_if_exception_type, stop_after_attempt

    from devops_cli.lang import ERRORS

    timeout = DEFAULT_GH_AUTH_TOKEN_TIMEOUT_SECONDS
    # Built in each call, so a test that replaces `clock.sleep` sees it.
    retrying = Retrying(
        stop=stop_after_attempt(DEFAULT_GH_AUTH_TOKEN_ATTEMPTS),
        retry=retry_if_exception_type(subprocess.TimeoutExpired),
        sleep=clock.sleep,
        reraise=True,
    )
    try:
        proc = retrying(
            run_subprocess,
            [CONST_GH_CLI, CONST_GH_AUTH_SUBCOMMAND, "token"],
            check=False,
            quiet=True,
            timeout=timeout,
            extra_allowed_env=CONST_GH_LOGIN_ENV_VARS,
        )
    except subprocess.TimeoutExpired:
        reason = ERRORS.git.github_token_lookup_timed_out.format(seconds=timeout)
        return "", ERRORS.git.github_token_lookup_failed.format(reason=reason)
    except OSError as err:
        return "", ERRORS.git.github_token_lookup_failed.format(reason=type(err).__name__)
    token = proc.stdout.strip() if proc.returncode == 0 else ""
    if token:
        return token, ""
    if proc.returncode == CONST_EXIT_COMMAND_NOT_FOUND:
        reason = ERRORS.git.github_token_lookup_not_found
        return "", ERRORS.git.github_token_lookup_failed.format(reason=reason)
    return "", ERRORS.git.github_unauthenticated.format(status=proc.returncode)


def _lookup_session_token() -> tuple[str, str, datetime | None]:
    """A new token for the session, the reason when there is none, and when the token expires.

    The App mints an installation token; otherwise `gh auth token` prints gh's token, which does
    not expire within the process.
    """
    if acts_as_github_app():
        from devops_cli.github.app_installation import configured_app, mint_installation_token

        permissions = active_token_permissions()
        app = configured_app(
            permissions=permissions,
            installation_id=_ACTIVE_INSTALLATION_ID.get(),
        )
        return mint_installation_token(app=app, permissions=permissions)
    token, why = _lookup_github_token()
    return token, why, None


def _renewal_due(expires_at: datetime | None) -> bool:
    """Whether a token that expires at `expires_at` is close enough to it to mint a new one."""
    if expires_at is None:
        return False
    left = expires_at - datetime.now(UTC)
    return left <= timedelta(seconds=DEFAULT_GITHUB_APP_TOKEN_RENEW_SECONDS)


def _kept_token(token_key: _TokenCacheKey) -> str:
    """The kept installation token of `token_key` while it has not expired, else "". The
    caller holds `_GITHUB_TOKEN_LOCK`."""
    kept = _github_tokens.get(token_key)
    if kept is not None and kept[1] is not None and kept[1] > datetime.now(UTC):
        return kept[0]
    return ""


def _wait_github_hold(token_key: _TokenCacheKey, identity_key: str | None) -> None:
    """Wait any hold on the installation ledger outside `_GITHUB_TOKEN_LOCK` when a mint is due."""
    if not acts_as_github_app() or identity_key is None:
        return
    with _GITHUB_TOKEN_LOCK:
        held = _github_tokens.get(token_key)
        mint_due = held is None or _renewal_due(held[1])
    if not mint_due:
        return
    from devops_cli.github.rate_limiter import identity_rate_limiter

    identity_rate_limiter(identity_key).wait_hold()


def _hold_after_rate_limited_mint(error: GitHubRateLimitError, identity_key: str | None) -> None:
    """Record a hold on the installation ledger after a rate-limited mint, outside the lock."""
    if not acts_as_github_app() or identity_key is None:
        return
    from devops_cli.github.rate_limiter import identity_rate_limiter

    retry_after = error.details.get("retry_after")
    wait = float(retry_after) if isinstance(retry_after, int | float) else None
    identity_rate_limiter(identity_key).hold_for_rate_limit(wait, resource="core")


def _pinned_unconfigured_token(installation_id: int | None) -> str | None:
    """Return a test-pinned token when no GitHub App settings are configured."""
    if not acts_as_github_app() or installation_id is not None:
        return None
    if active_token_permissions() is not None:
        return None
    from devops_cli.config.settings import load_settings

    cfg = load_settings().service.github_app
    if cfg.app_id is not None or cfg.installation_ids or cfg.slug is not None:
        return None
    with _GITHUB_TOKEN_LOCK:
        pinned = _github_tokens.get(None)
    if pinned is not None and not _renewal_due(pinned[1]):
        return pinned[0]
    return None


def _resolve_session_token_target(
    installation_id: int | None,
) -> tuple[_TokenCacheKey, str | None]:
    """Resolve cache key and rate-limiter key using `github_identity()` (unless overridden)."""
    if not acts_as_github_app():
        return None, None
    permissions = active_token_permissions()
    if installation_id is not None:
        from devops_cli.github.app_installation import configured_app

        identity_key = configured_app(
            permissions=permissions, installation_id=installation_id
        ).ledger_key
    else:
        identity_key = github_identity().key
    return (identity_key, _permissions_key(permissions)), identity_key


def _log_failed_renewal(
    token_key: _TokenCacheKey,
    failure: GitHubUnreadError | GitHubRateLimitError | None,
    why: str,
) -> None:
    """Warn once for a run of failed renewals, with the error or the reason of the lookup. The
    kept token serves, so the state of the session changes only when the run starts. The caller
    holds `_GITHUB_TOKEN_LOCK`."""
    if token_key in _renewal_failure_logged:
        return
    _renewal_failure_logged.add(token_key)
    cause = str(failure) if failure is not None else why
    detail = f" ({cause})" if cause else ""
    logger.warning(
        "The renewal of the GitHub token failed%s; the kept token serves until it expires",
        detail,
        exc_info=failure,
    )


def _fetch_and_store_session_token(
    token_key: _TokenCacheKey, installation_id: int | None
) -> tuple[str, str, GitHubRateLimitError | None]:
    """Look up, mint, or reuse the cached token while `_GITHUB_TOKEN_LOCK` is held."""
    held = _github_tokens.get(token_key)
    if held is not None and not _renewal_due(held[1]):
        return held[0], "", None
    rate_limit_error: GitHubRateLimitError | None = None
    failure: GitHubUnreadError | GitHubRateLimitError | None = None
    reset_token = (
        _ACTIVE_INSTALLATION_ID.set(installation_id) if installation_id is not None else None
    )
    try:
        token, why, expires_at = _lookup_session_token()
    except GitHubUnreadError as err:
        if not _kept_token(token_key):
            raise
        failure = err
        token, why, expires_at = "", "", None
    except GitHubRateLimitError as err:
        rate_limit_error = err
        if not _kept_token(token_key):
            raise
        failure = err
        token, why, expires_at = "", "", None
    finally:
        if reset_token is not None:
            _ACTIVE_INSTALLATION_ID.reset(reset_token)
    if token:
        _github_tokens[token_key] = (token, expires_at)
        _renewal_failure_logged.discard(token_key)
        return token, "", rate_limit_error
    if kept := _kept_token(token_key):
        _log_failed_renewal(token_key, failure, why)
        return kept, "", rate_limit_error
    return "", why, rate_limit_error


def _session_github_token(*, installation_id: int | None = None) -> tuple[str, str]:
    """The session's token, looked up on first use; or "" and why there is none.

    gh's token is kept for the life of the process, and an App's installation token of each
    installation and phase permission scope until its renewal is due. A lookup that finds none is
    not kept, so the next call looks again. When the renewal fails, the kept token serves until it
    expires, and the next call mints again, after any rate-limit hold on the installation's ledger
    ends (#6671, #7934, #5327).
    """
    if pinned := _pinned_unconfigured_token(installation_id):
        return pinned, ""
    token_key, identity_key = _resolve_session_token_target(installation_id)
    _wait_github_hold(token_key, identity_key)
    rate_limit_error: GitHubRateLimitError | None = None
    try:
        with _GITHUB_TOKEN_LOCK:
            token, why, rate_limit_error = _fetch_and_store_session_token(
                token_key, installation_id
            )
            return token, why
    except GitHubRateLimitError as err:
        rate_limit_error = err
        raise
    finally:
        if rate_limit_error is not None:
            _hold_after_rate_limited_mint(rate_limit_error, identity_key)


def github_token(*, installation_id: int | None = None) -> str:
    """The session's current GitHub token, raising the unauthenticated error when there is none:
    gh's token, or the App's installation token, minted again before it expires."""
    token, why = _session_github_token(installation_id=installation_id)
    if not token:
        raise GitHubUnauthenticatedError(why)
    return token


def finds_github_login() -> bool:
    """Whether the lookup of `github_token` finds a GitHub token for the session: a token variable
    or a stored gh login. The agent phase of the stage Job refuses to start with one (#6705)."""
    try:
        github_token()
    except GitHubOperationError:
        return False
    return True


def _git_github_token() -> str:
    """The session's token for a git child of a person, or "" when there is none. A lookup that
    finds no token is kept for git for the life of the process, so the next git child starts no
    lookup; a token that a later gh call finds reaches the next git child (#6671, #6691)."""
    global _git_lookup_failed
    with _GITHUB_TOKEN_LOCK:
        if _git_lookup_failed and not _github_tokens:
            return ""
    token = _session_github_token()[0]
    if not token:
        with _GITHUB_TOKEN_LOCK:
            _git_lookup_failed = True
    return token


def reset_github_token() -> None:
    """Forget each token and a failed lookup, so the next GitHub call looks it up or mints it
    again."""
    global _git_lookup_failed
    with _GITHUB_TOKEN_LOCK:
        _github_tokens.clear()
        _renewal_failure_logged.clear()
        _git_lookup_failed = False


def is_local_gh_command(gh_args: list[str]) -> bool:
    """Whether gh's arguments make no call of the session's: `gh auth`, version or help.

    These need no identity, so they run before one is resolved and outside the pin.
    """
    return not gh_args or gh_args[0].lower() in CONST_GH_NON_API_COMMANDS


def _github_client_name(cmd: list[str]) -> str | None:
    """The GitHub client a command runs, gh or git, or None for any other program."""
    name = Path(cmd[0]).name if cmd else ""
    return name if name in (CONST_GH_CLI, CONST_GIT_CLI) else None


@dataclass(frozen=True)
class _GitHubPin:
    """The GitHub token that one child gets: `env` holds the token variables of its environment,
    and `session` says that the child gets the session's token."""

    env: dict[str, str] = field(default_factory=dict)
    session: bool = False


def _github_pin(cmd: list[str], caller_env: dict[str, str] | None = None) -> _GitHubPin | None:
    """The GitHub token that the child `cmd` gets, or None for a program that is no GitHub client.
    It looks the token up and changes no environment, so an async call can run it in a thread.

    A gh or git child gets the session's token as GH_TOKEN, and no other GitHub token. git reads it
    through the credential helper that it is configured with, `gh auth git-credential`.

    gh's local commands (`gh auth` subcommands, version and help) are exempt: they get the
    GH_TOKEN and GITHUB_TOKEN of the environment, or of `caller_env` where the caller set them,
    unchanged. Other gh calls without a token raise the unauthenticated error before they run.
    So does a git child when the process acts as the GitHub App: the failed mint is the cause of
    its failure. A person's git child runs without a token, and the remote gives its own answer
    (#6671). git keeps a failed lookup of a person for the life of the process (#6691).
    """
    client = _github_client_name(cmd)
    if client is None or is_dry_run():
        return None
    if client == CONST_GH_CLI and is_local_gh_command(cmd[1:]):
        given = {**os.environ, **(caller_env or {})}
        return _GitHubPin(
            {name: str(given[name]) for name in CONST_GH_TOKEN_ENV_VARS if name in given}
        )
    if client == CONST_GIT_CLI and not acts_as_github_app():
        token = _git_github_token()
    else:
        token = github_token()
    return _GitHubPin({CONST_GH_AUTH_ENV_VAR: token}, session=True) if token else _GitHubPin()


def _pin(pin: _GitHubPin | None, sub_env: dict[str, str]) -> None:
    """Give the child of `sub_env` the token of `pin`, and no other GitHub token."""
    if pin is None:
        return
    for name in CONST_GH_TOKEN_ENV_VARS:
        sub_env.pop(name, None)
    sub_env.update(pin.env)


def _run_child(
    cmd: list[str],
    *,
    own_session: bool,
    input: str | None = None,
    capture_output: bool = False,
    timeout: float | None = None,
    **kwargs: Any,
) -> subprocess.CompletedProcess[str]:
    """Start `cmd` and wait up to `timeout` for it, as `subprocess.run` does with no `check`. A
    child that gets the session's token starts in a session of its own (`own_session`). A
    timeout, a Ctrl+C or another error while the child runs stops the child and its descendants
    (`_stop_tree`), then raises again."""
    if input is not None:
        kwargs["stdin"] = subprocess.PIPE
    if capture_output:
        kwargs["stdout"] = kwargs["stderr"] = subprocess.PIPE
    with subprocess.Popen(cmd, start_new_session=own_session, **kwargs) as child:
        _record_child(child)
        try:
            try:
                stdout, stderr = child.communicate(input, timeout=timeout)
            except BaseException as error:
                _stop_tree(child, own_session, interrupted=isinstance(error, KeyboardInterrupt))
                raise
        finally:
            _forget_child(child.pid)
    return subprocess.CompletedProcess(cmd, child.returncode, stdout, stderr)


def _descendants(child: Any) -> list[psutil.Process]:
    """Each descendant of `child`, also one in another session, while `child` is not reaped: its
    pid then names no other process. A descendant whose parent already ended is not found."""
    if child.returncode is not None:
        return []
    with contextlib.suppress(psutil.NoSuchProcess, psutil.AccessDenied):
        return psutil.Process(child.pid).children(recursive=True)
    return []


def _signal_each(processes: list[psutil.Process], sig: int) -> None:
    """Send `sig` to each process that still runs. psutil compares the start time of a process
    first, so a process that took the pid of one that ended gets no signal."""
    for process in processes:
        with contextlib.suppress(psutil.NoSuchProcess, psutil.AccessDenied):
            process.send_signal(sig)


def _stop_tree(child: subprocess.Popen[Any], own_session: bool, *, interrupted: bool) -> None:
    """Stop `child` and each of its descendants after a timeout, a Ctrl+C or another error, as
    `run_async` stops a group (#8401).

    The walk of the descendants runs one time, before any signal: a child that ends during a
    wait leaves its descendants with no parent link, and a later walk does not find them. After a
    Ctrl+C, the group of a child in its own session first gets SIGINT, which the terminal does not
    send to it, and up to `_SIGINT_WAIT_SECONDS`: git removes `.git/index.lock` in that time. Then
    the child, each descendant and that group get SIGTERM, and up to
    `DEFAULT_SHELL_STOP_GRACE_SECONDS` to end. SIGKILL then stops each survivor, also after a
    second Ctrl+C during the grace. Only `Popen` reaps the child, so its exit code stays true.

    Limits: a grandchild whose parent ended before the walk is not found, and a process that
    starts between the walk and the signals can escape, unless it stays in the group of a child in
    its own session. No helper that the child started, such as `git-remote-https`, keeps the
    token in its environment after the stop."""
    descendants = _descendants(child)
    try:
        if interrupted and own_session and _signal_process_group(child.pid, signal.SIGINT):
            with contextlib.suppress(subprocess.TimeoutExpired):
                child.wait(timeout=_SIGINT_WAIT_SECONDS)
        deadline = time.monotonic() + DEFAULT_SHELL_STOP_GRACE_SECONDS
        child.terminate()
        _signal_each(descendants, signal.SIGTERM)
        if own_session:
            _signal_process_group(child.pid, signal.SIGTERM)
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.wait(timeout=DEFAULT_SHELL_STOP_GRACE_SECONDS)
        psutil.wait_procs(descendants, timeout=max(0.0, deadline - time.monotonic()))
    finally:
        _signal_each(descendants, signal.SIGKILL)
        if own_session:
            _signal_process_group(child.pid, signal.SIGKILL)
        child.kill()
        child.wait()


def _child_ended(child: Any) -> bool:
    """Whether a direct child has ended, read without reaping it (#8514).

    `os.waitid` with `WNOWAIT` leaves the exit code to the thread that owns the child, and it does
    not wait for the `_waitpid_lock` of `Popen`: `Popen.poll()` returns None while another thread
    holds that lock. A `ChildProcessError` says that the owner reaped the child already.
    """
    if not hasattr(os, "waitid"):
        return child.poll() is not None
    try:
        return os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
    except ChildProcessError:
        return True


def _record_child(child: Any) -> None:
    """Record a child that a seam method started, so the stop of a SIGTERM finds it (#8514)."""
    with _CHILD_STOP_LOCK:
        _LIVE_CHILDREN[child.pid] = child


def _forget_child(pid: int) -> None:
    """Drop the record of a child whose call ended."""
    with _CHILD_STOP_LOCK:
        _LIVE_CHILDREN.pop(pid, None)


def _live_children() -> list[Any]:
    """A copy of the recorded children that still run, with each entry whose child has ended
    dropped. The copy is one operation, so a worker thread that records a child corrupts
    nothing."""
    with _CHILD_STOP_LOCK:
        recorded = list(_LIVE_CHILDREN.values())
    live: list[Any] = []
    for child in recorded:
        if _child_ended(child):
            _forget_child(child.pid)
        else:
            live.append(child)
    return live


def _signal_child(child: Any, sig: int) -> None:
    """Send `sig` to a direct child through its own object, unless it has ended.

    A `Popen` polls without waiting for its `_waitpid_lock`, so a signal can reach a pid that ended
    in that window, and the error of the pid is suppressed.
    """
    if _child_ended(child):
        return
    with contextlib.suppress(ProcessLookupError, PermissionError):
        child.send_signal(sig)


def _wait_for_children_to_end(children: list[Any], deadline: float) -> None:
    """Wait up to `deadline` for each direct child to end, read without reaping it."""
    while clock.monotonic() < deadline:
        if all(_child_ended(child) for child in children):
            return
        clock.sleep(DEFAULT_SHELL_STOP_POLL_SECONDS)


def _stop_recorded_children(sig: int) -> None:
    """Stop each child that the seam recorded and each of its descendants, as a SIGTERM does
    (#8514).

    The walk of the descendants runs one time, before any signal: a child that ends during a wait
    leaves its descendants with no parent link. The direct child gets `sig` through its own object
    and is read with `os.waitid`, so the thread that owns it keeps its exit code. Each survivor
    gets SIGKILL after `DEFAULT_CHILD_STOP_GRACE_SECONDS`, above the export of a nested devops
    child. A child that a worker thread records during the wait gets the SIGKILL too.

    Limits: a grandchild whose parent ended before the walk is not found, and a process that
    starts between the walk and the signals can escape, unless it stays in the group of a child in
    its own session. A `spawn_detached` child is not recorded, so it runs on.
    """
    recorded = _live_children()
    if not recorded:
        return
    trees = {child.pid: _descendants(child) for child in recorded}
    for child in recorded:
        _signal_child(child, sig)
        _signal_each(trees[child.pid], sig)
    deadline = clock.monotonic() + DEFAULT_CHILD_STOP_GRACE_SECONDS
    _wait_for_children_to_end(recorded, deadline)
    psutil.wait_procs(
        [descendant for tree in trees.values() for descendant in tree],
        timeout=max(0.0, deadline - clock.monotonic()),
    )
    later = [child for child in _live_children() if child.pid not in trees]
    for child in later:
        trees[child.pid] = _descendants(child)
    for child in [*recorded, *later]:
        _signal_child(child, signal.SIGKILL)
        _signal_each(trees[child.pid], signal.SIGKILL)
    for child in _live_children():
        _forget_child(child.pid)


def stop_children(sig: int = signal.SIGTERM) -> None:
    """Stop each child that the seam recorded and each of its descendants (#8514).

    A SIGTERM handler calls this function through the loaded module, so it reads the runner
    without `_PROCESS_RUNNER_LOCK`: a handler must not wait on a lock that the interrupted thread
    can hold.
    """
    runner = _PROCESS_RUNNER if _PROCESS_RUNNER is not None else DefaultProcessRunner()
    runner.stop_children(sig)


def refuse_new_children() -> None:
    """Refuse each child start from now on, so no child starts after a stop began (#8514)."""
    global _STOPPING
    with _CHILD_STOP_LOCK:
        _STOPPING = True


def reset_child_stop() -> None:
    """Forget each recorded child and allow a child start again (#8514)."""
    global _STOPPING
    with _CHILD_STOP_LOCK:
        _LIVE_CHILDREN.clear()
        _STOPPING = False


def require_child_start_allowed() -> None:
    """Raise `SubprocessError` when a stop began, so no child starts after it (#8514)."""
    with _CHILD_STOP_LOCK:
        if not _STOPPING:
            return
    from devops_cli.exceptions.tools import SubprocessError
    from devops_cli.lang import ERRORS

    raise SubprocessError(ERRORS.tools.child_start_refused)


def _record_outcome(
    span_h: SpanHandle,
    bin_name: str,
    duration: float,
    proc: subprocess.CompletedProcess[str] | None,
    *,
    check: bool,
    error: BaseException | None = None,
) -> None:
    """Record how a child ended: its span attributes, the masked error sample of a failed checked
    call and its `SUBPROCESS_DURATION`. `proc` is None when the run raised `error`, such as a
    timeout or a Ctrl+C."""
    span_h.set_attribute("subprocess.duration_seconds", duration)
    if proc is None:
        status = "timeout" if isinstance(error, subprocess.TimeoutExpired) else "error"
        span_h.set_attribute("subprocess.status", status)
        span_h.add_event("subprocess_stopped", {"status": status, "duration_seconds": duration})
        emit(SUBPROCESS_DURATION, duration, {"bin": bin_name, "status": "error"})
        return

    ret_code = proc.returncode
    span_h.set_attribute("subprocess.exit_code", ret_code)
    span_h.set_attribute("process.exit.code", ret_code)
    span_h.set_attribute("subprocess.status", "ok" if ret_code == 0 else "non_zero")
    for stream, value in (("stdout", proc.stdout), ("stderr", proc.stderr)):
        if value is not None:
            size = len(value.encode("utf-8")) if isinstance(value, str) else len(value)
            span_h.set_attribute(f"subprocess.{stream}_bytes", size)

    if ret_code != 0 and check:
        span_h.set_attribute("error", True)
        output = proc.stderr or proc.stdout
        raw_sample = output[:400] if isinstance(output, str) else ""
        from devops_cli.security.sanitizer import mask_secrets

        err_sample = mask_secrets(raw_sample) if raw_sample else ""
        if err_sample:
            span_h.set_attribute("subprocess.error_sample", err_sample)
        span_h.add_event("subprocess_failed", {"exit_code": ret_code, "error_sample": err_sample})
    else:
        span_h.add_event(
            "subprocess_completed", {"exit_code": ret_code, "duration_seconds": duration}
        )

    emit(
        SUBPROCESS_DURATION,
        duration,
        {"bin": bin_name, "status": "ok" if ret_code == 0 else "error"},
    )


class PlannedProcessResult(subprocess.CompletedProcess[str], PlannedRequest):
    """A dry-run process result that is both a PlannedRequest and a CompletedProcess."""

    def __init__(
        self,
        method: str = "run",
        target: str = "",
        argv: tuple[str, ...] = (),
        stdin: str | None = None,
        env: tuple[tuple[str, str], ...] = (),
        condition: str = "",
        repeat: str = "",
        **kwargs: Any,
    ) -> None:
        args = kwargs.get("args", list(argv))
        returncode = kwargs.get("returncode", 0)
        stdout = kwargs.get("stdout", "")
        stderr = kwargs.get("stderr", "")
        super().__init__(args=list(args), returncode=returncode, stdout=stdout, stderr=stderr)
        object.__setattr__(self, "method", method)
        object.__setattr__(self, "target", target)
        object.__setattr__(self, "argv", tuple(argv) if argv else tuple(args))
        object.__setattr__(self, "stdin", stdin)
        object.__setattr__(self, "env", env)
        object.__setattr__(self, "condition", condition)
        object.__setattr__(self, "repeat", repeat)


def prepare_tool_cmd(cmd: Sequence[str] | list[str]) -> list[str]:
    """Prepare command arguments list, injecting uv preview features when starting uv."""
    full_cmd = list(cmd)
    if full_cmd and full_cmd[0] == "uv" and "--preview-features" not in full_cmd:
        full_cmd[1:1] = ["--preview-features", "malware-check,check-command"]
    return full_cmd


class ProcessRunner(Protocol):
    """Protocol for process runners executing system subprocesses."""

    def prepare_cmd(self, cmd: Sequence[str] | list[str]) -> list[str]: ...

    def run(
        self,
        cmd: Sequence[str] | list[str],
        *,
        input: str | None = None,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        capture_output: bool = True,
        text: bool = True,
        check: bool = False,
        quiet: bool = False,
        timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
        local_read: bool = False,
        intent: str | None = None,
    ) -> subprocess.CompletedProcess[str]: ...

    async def run_async(
        self,
        cmd: Sequence[str] | list[str],
        *,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        capture_output: bool = True,
        text: bool = True,
        check: bool = False,
        quiet: bool = False,
        timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
        local_read: bool = False,
        intent: str | None = None,
    ) -> subprocess.CompletedProcess[str]: ...

    def spawn_detached(
        self,
        cmd: Sequence[str] | list[str],
        *,
        cwd: Path | None = None,
        log: IO[Any] | None = None,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
    ) -> DetachedProcess: ...

    def spawn_sandbox(
        self,
        cmd: Sequence[str] | list[str],
    ) -> Any: ...

    def spawn_attached(
        self,
        cmd: Sequence[str] | list[str],
        *,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
    ) -> subprocess.Popen[bytes]: ...

    def stop_children(
        self,
        sig: int = signal.SIGTERM,
    ) -> None: ...

    def terminate_process_group(
        self,
        pid: int,
        sig: int = signal.SIGTERM,
        *,
        start_ticks: int | None = None,
    ) -> bool: ...

    def process_start_ticks(self, pid: int) -> int | None: ...

    def process_is_running(self, pid: int, start_ticks: int | None) -> bool: ...


class DetachedProcess(Protocol):
    """A child in a session of its own, which runs on after the command that started it ends."""

    pid: int

    def poll(self) -> int | None: ...

    def wait(self, timeout: float | None = None) -> int: ...

    def terminate(self) -> None: ...

    def kill(self) -> None: ...


class DefaultProcessRunner:
    """The default production process runner executing real system processes."""

    def prepare_cmd(self, cmd: Sequence[str] | list[str]) -> list[str]:
        """Prepare command arguments list, injecting standardized uv preview features when starting uv."""
        return prepare_tool_cmd(cmd)

    def spawn_detached(
        self,
        cmd: Sequence[str] | list[str],
        *,
        cwd: Path | None = None,
        log: IO[Any] | None = None,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
    ) -> DetachedProcess:
        """Start `cmd` in a session of its own, with no terminal and no input.

        The child runs in `cwd` and writes its output to the open file `log`, or to nowhere when
        there is none. It runs on after this process ends, and a SIGINT from the terminal does not
        reach it. `terminate_process_group` with its pid stops it and its children.
        """
        _validate_subprocess_cwd(cwd)
        sub_env = build_subprocess_env(
            isolate_env=isolate_env, extra_allowed_keys=extra_allowed_env
        )
        output = subprocess.DEVNULL if log is None else log
        return subprocess.Popen(
            list(cmd),
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=output,
            env=sub_env,
            start_new_session=True,
        )

    def spawn_sandbox(
        self,
        cmd: Sequence[str] | list[str],
    ) -> subprocess.Popen[bytes]:
        """Spawn a sandbox process in a new session with piped stdout/stderr (#2149).

        The seam records the child, so a SIGTERM stop signals it (#8514).
        """
        require_child_start_allowed()
        child = subprocess.Popen(
            list(cmd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        _record_child(child)
        return child

    def spawn_attached(
        self,
        cmd: Sequence[str] | list[str],
        *,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
    ) -> subprocess.Popen[bytes]:
        """Start `cmd` in the process group of the caller, with no terminal and no pipes.

        The child lasts for the block of its caller, which stops it, and the seam records it, so a
        SIGTERM stop signals it (#8514). A signal to the group of the caller would reach devops
        itself, so the stop signals this child alone.
        """
        require_child_start_allowed()
        sub_env = build_subprocess_env(
            isolate_env=isolate_env, extra_allowed_keys=extra_allowed_env
        )
        child = subprocess.Popen(
            list(cmd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=sub_env,
        )
        _record_child(child)
        return child

    def stop_children(
        self,
        sig: int = signal.SIGTERM,
    ) -> None:
        """Signal each child that the seam recorded and each of its descendants, then SIGKILL each
        survivor after `DEFAULT_CHILD_STOP_GRACE_SECONDS` (#8514)."""
        _stop_recorded_children(sig)

    def terminate_process_group(
        self,
        pid: int,
        sig: int = signal.SIGTERM,
        *,
        start_ticks: int | None = None,
    ) -> bool:
        """Send `sig` to the group of `pid` when `pid` leads it, else to `pid` alone (#2149, #8510).

        It refuses, and returns False with no signal, pid 0 and 1 and below, the pid of the caller
        and the group of the caller: libc `killpg(1)` is `kill(-1)`, and `killpg(0)` signals the
        caller's group. A group signal needs the leader to be alive or unreaped, and a pid that
        does not lead its group gets `os.kill`, so the leader of a foreign group never gets the
        signal. With `start_ticks`, the signal goes only to the process that started at that time,
        and one pidfd binds the check to the signal. False when the process does not exist or the
        caller may not signal it.
        """
        if pid <= 1 or pid in (os.getpid(), os.getpgrp()):
            return False
        if start_ticks is None:
            return _signal_leader_or_pid(pid, sig)
        return self._signal_started_at(pid, sig, start_ticks)

    def _signal_started_at(self, pid: int, sig: int, start_ticks: int) -> bool:
        """Signal `pid` when it started at `start_ticks`; no pid that the kernel reused gets it.

        A pidfd names the process that held the pid when it opened. The start time is read after
        that, so a mismatch means that the pid went to another process.
        """
        if not hasattr(os, "pidfd_open"):
            return self._signal_after_check(pid, sig, start_ticks)
        try:
            pidfd = os.pidfd_open(pid)
        except ProcessLookupError:
            return False
        except OSError:
            # ENOSYS on an old kernel, or EPERM under a seccomp filter: no pidfd, but the process
            # may run, so check the start time and signal in two steps.
            return self._signal_after_check(pid, sig, start_ticks)
        try:
            if self.process_start_ticks(pid) != start_ticks:
                return False
            return _signal_through_pidfd(
                pidfd, pid, sig, lambda: self.process_start_ticks(pid) == start_ticks
            )
        finally:
            os.close(pidfd)

    def _signal_after_check(self, pid: int, sig: int, start_ticks: int) -> bool:
        """Signal `pid` when it started at `start_ticks`, with no pidfd to bind the two steps."""
        return self.process_start_ticks(pid) == start_ticks and _signal_leader_or_pid(pid, sig)

    def process_start_ticks(self, pid: int) -> int | None:
        """When a process started, in clock ticks after boot (field 22 of /proc/<pid>/stat).

        A pid alone does not name a process: once it exits, the kernel hands the pid to a later
        one. The pid and its start time together do. None when the process does not exist or
        /proc cannot be read.
        """
        if pid <= 0:
            return None
        try:
            stat = (_PROC_ROOT / str(pid) / "stat").read_bytes()
        except OSError:
            return None
        # The command name (field 2) is parenthesised and may itself hold spaces or ")", so the
        # fields are counted from the last ")". State, field 3, is at index 0 and field 22 at 19.
        return int(stat[stat.rindex(b")") + 2 :].split()[19])

    def process_is_running(self, pid: int, start_ticks: int | None) -> bool:
        """Whether the process started as `pid` at `start_ticks` still runs.

        Where /proc can be read, the pid must still carry the start time recorded at launch, so a
        pid the kernel has since handed to another process does not count. Elsewhere the pid only
        has to exist. Pid 1 and below never count: a signal 0 to pid 0 or -1 would succeed.
        """
        if pid <= 1:
            return False
        if (_PROC_ROOT / "self" / "stat").is_file():
            return start_ticks is not None and self.process_start_ticks(pid) == start_ticks
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True

    def run(
        self,
        cmd: Sequence[str] | list[str],
        *,
        input: str | None = None,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        capture_output: bool = True,
        text: bool = True,
        check: bool = False,
        quiet: bool = False,
        timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
        local_read: bool = False,
        intent: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        full_cmd = list(cmd)
        _validate_subprocess_cwd(cwd)
        require_child_start_allowed()
        if is_dry_run() and not (local_read or intent in ("read", "local_read")):
            if not quiet and not _QUIET_SUBPROCESS_ARGS.intersection(full_cmd):
                from devops_cli.output import print_dry_run_command

                print_dry_run_command(full_cmd, cwd=str(cwd) if cwd else None)
            method = full_cmd[0] if full_cmd else "process"
            target = " ".join(full_cmd[1:]) if len(full_cmd) > 1 else "workspace"
            return PlannedProcessResult(
                method=method,
                target=target,
                argv=tuple(full_cmd),
                stdin=input,
            )

        bin_name = Path(full_cmd[0]).name if full_cmd else "unknown"
        start_time = time.perf_counter()

        sub_env = build_subprocess_env(
            env=env,
            isolate_env=isolate_env,
            extra_allowed_keys=extra_allowed_env,
        )
        pin = _github_pin(full_cmd, env)
        _pin(pin, sub_env)

        with (
            trace_span(
                f"subprocess.{bin_name}",
                attributes=_subprocess_span_attributes(full_cmd, bin_name, cwd, timeout),
            ) as span_h,
        ):
            get_tracer().inject_trace_env(sub_env)
            try:
                proc = _run_child(
                    full_cmd,
                    own_session=pin is not None and pin.session,
                    input=input,
                    cwd=cwd,
                    env=sub_env,
                    capture_output=capture_output,
                    text=text,
                    errors="replace" if text else None,
                    timeout=timeout,
                )
            except FileNotFoundError:
                dur = time.perf_counter() - start_time
                span_h.set_attribute("subprocess.executable_found", False)
                span_h.set_attribute("subprocess.exit_code", CONST_EXIT_COMMAND_NOT_FOUND)
                span_h.set_attribute("process.exit.code", CONST_EXIT_COMMAND_NOT_FOUND)
                span_h.set_attribute("subprocess.duration_seconds", dur)
                span_h.set_attribute("subprocess.status", "not_found")
                span_h.add_event("subprocess_not_found", {"bin": bin_name})
                if check:
                    raise
                return subprocess.CompletedProcess(
                    full_cmd,
                    returncode=CONST_EXIT_COMMAND_NOT_FOUND,
                    stdout="",
                    stderr=f"Executable '{bin_name}' not found in PATH",
                )
            except BaseException as error:
                duration = time.perf_counter() - start_time
                _record_outcome(span_h, bin_name, duration, None, check=check, error=error)
                raise

            _record_outcome(span_h, bin_name, time.perf_counter() - start_time, proc, check=check)
            if check and proc.returncode:
                raise subprocess.CalledProcessError(
                    proc.returncode, full_cmd, output=proc.stdout, stderr=proc.stderr
                )
            return proc

    async def run_async(
        self,
        cmd: Sequence[str] | list[str],
        *,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        capture_output: bool = True,
        text: bool = True,
        check: bool = False,
        quiet: bool = False,
        timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
        local_read: bool = False,
        intent: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        full_cmd = list(cmd)
        _validate_subprocess_cwd(cwd)
        require_child_start_allowed()
        if is_dry_run() and not (local_read or intent in ("read", "local_read")):
            if not quiet and not _QUIET_SUBPROCESS_ARGS.intersection(full_cmd):
                from devops_cli.output import print_dry_run_command

                print_dry_run_command(full_cmd, cwd=str(cwd) if cwd else None)
            method = full_cmd[0] if full_cmd else "process"
            target = " ".join(full_cmd[1:]) if len(full_cmd) > 1 else "workspace"
            return PlannedProcessResult(
                method=method,
                target=target,
                argv=tuple(full_cmd),
                stdin=None,
            )

        bin_name = Path(full_cmd[0]).name if full_cmd else "unknown"
        start_time = time.perf_counter()

        sub_env = build_subprocess_env(
            env=env,
            isolate_env=isolate_env,
            extra_allowed_keys=extra_allowed_env,
        )
        pin = await asyncio.to_thread(_github_pin, full_cmd, env)
        _pin(pin, sub_env)

        with (
            trace_span(
                f"subprocess.{bin_name}",
                attributes=_subprocess_span_attributes(full_cmd, bin_name, cwd, timeout),
            ) as span_h,
        ):
            get_tracer().inject_trace_env(sub_env)
            stdout_pipe = asyncio.subprocess.PIPE if capture_output else None
            stderr_pipe = asyncio.subprocess.PIPE if capture_output else None

            try:
                proc = await _spawn_under_stop(
                    full_cmd,
                    cwd=cwd,
                    env=sub_env,
                    stdout=stdout_pipe,
                    stderr=stderr_pipe,
                    start_new_session=(os.name == "posix"),
                )
                _record_child(proc)
                try:
                    stdout_bytes, stderr_bytes = await _communicate_or_stop_group(
                        proc, full_cmd, timeout
                    )
                finally:
                    _forget_child(proc.pid)
            except FileNotFoundError:
                dur = time.perf_counter() - start_time
                span_h.set_attribute("subprocess.executable_found", False)
                span_h.set_attribute("subprocess.exit_code", CONST_EXIT_COMMAND_NOT_FOUND)
                span_h.set_attribute("process.exit.code", CONST_EXIT_COMMAND_NOT_FOUND)
                span_h.set_attribute("subprocess.duration_seconds", dur)
                span_h.set_attribute("subprocess.status", "not_found")
                span_h.add_event("subprocess_not_found", {"bin": bin_name})
                if check:
                    raise
                return subprocess.CompletedProcess(
                    full_cmd,
                    returncode=CONST_EXIT_COMMAND_NOT_FOUND,
                    stdout="",
                    stderr=f"Executable '{bin_name}' not found in PATH",
                )

            ret_code = proc.returncode if proc.returncode is not None else 0
            stdout_str = (
                stdout_bytes.decode("utf-8", errors="replace")
                if (text and stdout_bytes is not None)
                else (stdout_bytes.decode("utf-8", errors="replace") if stdout_bytes else "")
            )
            stderr_str = (
                stderr_bytes.decode("utf-8", errors="replace")
                if (text and stderr_bytes is not None)
                else (stderr_bytes.decode("utf-8", errors="replace") if stderr_bytes else "")
            )

            dur = time.perf_counter() - start_time
            span_h.set_attribute("subprocess.exit_code", ret_code)
            span_h.set_attribute("process.exit.code", ret_code)
            span_h.set_attribute("subprocess.duration_seconds", dur)
            span_h.set_attribute("subprocess.status", "ok" if ret_code == 0 else "non_zero")

            if stdout_bytes:
                span_h.set_attribute("subprocess.stdout_bytes", len(stdout_bytes))
            if stderr_bytes:
                span_h.set_attribute("subprocess.stderr_bytes", len(stderr_bytes))

            if ret_code != 0 and check:
                span_h.set_attribute("error", True)
                raw_sample = (stderr_str or stdout_str or "")[:400]
                from devops_cli.security.sanitizer import mask_secrets

                err_sample = mask_secrets(raw_sample) if raw_sample else ""
                if err_sample:
                    span_h.set_attribute("subprocess.error_sample", err_sample)
                span_h.add_event(
                    "subprocess_failed",
                    {"exit_code": ret_code, "error_sample": err_sample},
                )
                raise subprocess.CalledProcessError(
                    ret_code, full_cmd, output=stdout_str, stderr=stderr_str
                )

            span_h.add_event(
                "subprocess_completed",
                {"exit_code": ret_code, "duration_seconds": dur},
            )

            emit(
                SUBPROCESS_DURATION,
                dur,
                {"bin": bin_name, "status": "ok" if ret_code == 0 else "error"},
            )
            return subprocess.CompletedProcess(
                full_cmd,
                returncode=ret_code,
                stdout=stdout_str,
                stderr=stderr_str,
            )


_PROCESS_RUNNER: ProcessRunner | None = None
_PROCESS_RUNNER_LOCK = threading.Lock()


def get_process_runner() -> ProcessRunner:
    """The active process runner seam: custom runner if set, otherwise DefaultProcessRunner."""
    global _PROCESS_RUNNER
    with _PROCESS_RUNNER_LOCK:
        if _PROCESS_RUNNER is None:
            return DefaultProcessRunner()
        return _PROCESS_RUNNER


def set_process_runner(runner: ProcessRunner | None) -> None:
    """Set custom process runner for testing."""
    global _PROCESS_RUNNER
    with _PROCESS_RUNNER_LOCK:
        _PROCESS_RUNNER = runner


def reset_process_runner() -> None:
    """Reset active process runner back to default."""
    global _PROCESS_RUNNER
    with _PROCESS_RUNNER_LOCK:
        _PROCESS_RUNNER = None


def run_subprocess(
    cmd: Sequence[str] | list[str],
    *,
    input: str | None = None,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    capture_output: bool = True,
    text: bool = True,
    check: bool = False,
    quiet: bool = False,
    timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    isolate_env: bool = True,
    extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
    local_read: bool = False,
    intent: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute a subprocess command with unified timeout bounds, dry-run reporting,
    W3C trace context propagation, OpenTelemetry tracing, and ambient environment isolation."""
    return get_process_runner().run(
        cmd,
        input=input,
        cwd=cwd,
        env=env,
        capture_output=capture_output,
        text=text,
        check=check,
        quiet=quiet,
        timeout=timeout,
        isolate_env=isolate_env,
        extra_allowed_env=extra_allowed_env,
        local_read=local_read,
        intent=intent,
    )


def spawn_detached(
    cmd: Sequence[str] | list[str],
    *,
    cwd: Path | None = None,
    log: IO[Any] | None = None,
    isolate_env: bool = True,
    extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
) -> DetachedProcess:
    """Start `cmd` detached, in a session of its own, through the active process runner.

    The child runs in `cwd` and writes its output to the open file `log`, or to nowhere.
    """
    return get_process_runner().spawn_detached(
        cmd, cwd=cwd, log=log, isolate_env=isolate_env, extra_allowed_env=extra_allowed_env
    )


def spawn_attached(
    cmd: Sequence[str] | list[str],
    *,
    isolate_env: bool = True,
    extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
) -> subprocess.Popen[bytes]:
    """Start `cmd` in the process group of the caller, through the active process runner.

    The child lasts for the block of its caller, which stops it, and the seam records it, so a
    SIGTERM stop signals it (#8514).
    """
    return get_process_runner().spawn_attached(
        cmd, isolate_env=isolate_env, extra_allowed_env=extra_allowed_env
    )


def _signal_process_group(pgid: int, sig: int) -> bool:
    """Send a signal to the process group, returning False if unreachable."""
    if not hasattr(os, "killpg"):
        return False
    try:
        os.killpg(pgid, sig)
    except ProcessLookupError, PermissionError:
        return False
    return True


def _is_invalid_pgid(pgid: int | None) -> bool:
    """Check whether a pgid is invalid or belongs to the current process group."""
    if not isinstance(pgid, int) or pgid <= 1:
        return True
    return bool(hasattr(os, "getpgrp") and pgid == os.getpgrp())


def _signal_leader_or_pid(pid: int, sig: int) -> bool:
    """Send `sig` to the group of `pid` when `pid` leads it, else to `pid` alone.

    False when the process does not exist or the caller may not signal it.
    """
    try:
        if os.getpgid(pid) == pid:
            return _signal_process_group(pid, sig)
        os.kill(pid, sig)
    except ProcessLookupError, PermissionError:
        return False
    return True


def _signal_through_pidfd(
    pidfd: int, pid: int, sig: int, still_started: Callable[[], bool]
) -> bool:
    """Send `sig` through `pidfd` to the group of `pid` when it leads one, else to `pid` alone.

    A kernel before Linux 6.9 does not know the group flag and answers EINVAL: the signal then
    goes through `killpg`, as the pid is a leader. `killpg` has no pidfd, so `still_started` is
    read again just before it, and a mismatch sends nothing.
    """
    try:
        if os.getpgid(pid) != pid:
            signal.pidfd_send_signal(pidfd, sig)
        else:
            try:
                signal.pidfd_send_signal(pidfd, sig, None, _PIDFD_SIGNAL_PROCESS_GROUP)
            except OSError as err:
                if err.errno != errno.EINVAL:
                    raise
                return still_started() and _signal_process_group(pid, sig)
    except ProcessLookupError, PermissionError:
        return False
    return True


def terminate_process_group(
    pid: int,
    sig: int = signal.SIGTERM,
    *,
    start_ticks: int | None = None,
) -> bool:
    """Send `sig` to the group of `pid` when `pid` leads it, else to `pid` alone, and return
    whether a signal went out.

    The active runner refuses pid 0 and 1 and below, the pid of the caller and the group of the
    caller, so a stop never reaches the container init or the calling program. A pid that does not
    lead its group gets `os.kill`, so the leader of a foreign group does not get the signal. With
    `start_ticks`, the signal goes only to the process that started at that time.
    """
    return get_process_runner().terminate_process_group(pid, sig, start_ticks=start_ticks)


def process_start_ticks(pid: int) -> int | None:
    """When a process started, in clock ticks after boot, through the active process runner."""
    return get_process_runner().process_start_ticks(pid)


def process_is_running(pid: int, start_ticks: int | None) -> bool:
    """Whether the process started as `pid` at `start_ticks` still runs, through the active
    process runner."""
    return get_process_runner().process_is_running(pid, start_ticks)


async def _wait_for_group_exit_async(
    proc: asyncio.subprocess.Process, pgid: int, deadline: float
) -> bool:
    """Poll for group exit until deadline. Returns True if group exited. The leader is reaped as
    it exits; once it has, the poll sleeps between probes of the members left (#1669)."""
    while time.monotonic() < deadline:
        if proc.returncode is not None and not _signal_process_group(pgid, 0):
            return True
        if proc.returncode is not None:
            await asyncio.sleep(DEFAULT_SHELL_STOP_POLL_SECONDS)
            continue
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(proc.wait(), timeout=DEFAULT_SHELL_STOP_POLL_SECONDS)
    return not _signal_process_group(pgid, 0)


async def _kill_leader_async(proc: asyncio.subprocess.Process) -> None:
    """Kill only the leader, when its group cannot be signalled; one already reaped is left be."""
    if proc.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
    await proc.wait()


async def _escalate_async(
    proc: asyncio.subprocess.Process,
    pgid: int,
    later_signals: tuple[int, ...],
    grace: float,
) -> bool:
    """Give the group `grace` seconds after the signal already sent, then send each later signal
    with the same grace; whether the group exited."""
    if await _wait_for_group_exit_async(proc, pgid, time.monotonic() + grace):
        return True
    for sig in later_signals:
        if not _signal_process_group(pgid, sig):
            return True
        if await _wait_for_group_exit_async(proc, pgid, time.monotonic() + grace):
            return True
    return False


async def _reap_after_kill_async(
    proc: asyncio.subprocess.Process, grace: float
) -> asyncio.CancelledError | None:
    """Wait up to `grace` seconds for the killed leader to be reaped, through any cancellation;
    the last cancellation absorbed, if any."""
    deadline = time.monotonic() + grace
    absorbed: asyncio.CancelledError | None = None
    while proc.returncode is None and (remaining := deadline - time.monotonic()) > 0:
        try:
            await asyncio.wait_for(proc.wait(), timeout=remaining)
        except TimeoutError:
            break
        except asyncio.CancelledError as cancellation:
            absorbed = cancellation
    return absorbed


async def _terminate_process_group_async(
    proc: asyncio.subprocess.Process,
    *,
    first_signal: int = signal.SIGTERM,
    stop_grace_seconds: float = DEFAULT_SHELL_STOP_GRACE_SECONDS,
) -> None:
    """Stop the process group of proc: `first_signal`, then SIGTERM if that was not it, each with
    `stop_grace_seconds` to end the group, then SIGKILL. The group is stopped even when its
    leader has exited, since killpg still reaches the members left (#1669).

    Once begun, the stop is not given up. A further cancellation cuts the grace short and is
    raised again only once the group is killed, and the SIGKILL is sent from a `finally`. A
    signal handler that raises, as `asyncio.run`'s handler raises KeyboardInterrupt at a second
    Ctrl-C, can raise before the `try` or in the `finally` and skip the SIGKILL, so a caller that
    must not lose it turns each stop signal into a cancellation, as the test runs of CI did
    (#2069)."""
    pgid = proc.pid
    if _is_invalid_pgid(pgid) or not _signal_process_group(pgid, first_signal):
        await _kill_leader_async(proc)
        return
    later = () if first_signal == signal.SIGTERM else (signal.SIGTERM,)
    exited = False
    absorbed: asyncio.CancelledError | None = None
    try:
        exited = await _escalate_async(proc, pgid, later, stop_grace_seconds)
    except asyncio.CancelledError as cancellation:
        absorbed = cancellation
    finally:
        if not exited:
            _signal_process_group(pgid, signal.SIGKILL)
    if not exited:
        absorbed = await _reap_after_kill_async(proc, stop_grace_seconds) or absorbed
    if absorbed is not None:
        raise absorbed


async def _spawn_under_stop(cmd: list[str], **kwargs: Any) -> asyncio.subprocess.Process:
    """Start `cmd`, shielded: a cancellation while the start is still pending lets it finish and
    then stops the child's whole process group, where asyncio's own clean-up kills only the
    child (#1669). The start absorbs every further cancellation until it completes. Under
    `asyncio.run`'s own Ctrl-C handler, a second Ctrl-C while the child is still starting raises
    KeyboardInterrupt instead, `asyncio.Runner.close` cancels the start itself, and asyncio's
    clean-up then kills the direct child alone."""
    spawn = asyncio.ensure_future(asyncio.create_subprocess_exec(*cmd, **kwargs))
    try:
        return await asyncio.shield(spawn)
    except asyncio.CancelledError:
        while not spawn.done():
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait({spawn})
        if not spawn.cancelled() and spawn.exception() is None:
            await _terminate_process_group_async(spawn.result(), first_signal=signal.SIGINT)
        raise


async def _communicate_or_stop_group(
    proc: asyncio.subprocess.Process, cmd: list[str], timeout: float
) -> tuple[bytes | None, bytes | None]:
    """The child's output once it exits. A run past `timeout` stops the child's whole process
    group and raises `subprocess.TimeoutExpired`. A cancelled run stops the group too and stays
    cancelled: the child's session is its own, so no Ctrl-C reaches it, and the stop first sends
    the SIGINT a terminal would have sent, so a pytest runs its KeyboardInterrupt teardown and
    its `finally` blocks before SIGTERM and SIGKILL follow (#1669)."""
    try:
        return await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        await _terminate_process_group_async(proc)
        raise subprocess.TimeoutExpired(cmd, timeout) from None
    except asyncio.CancelledError:
        await _terminate_process_group_async(proc, first_signal=signal.SIGINT)
        raise


async def run_subprocess_async(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    capture_output: bool = True,
    text: bool = True,
    check: bool = False,
    quiet: bool = False,
    timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    isolate_env: bool = True,
    extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute a subprocess command asynchronously with non-blocking I/O, unified timeout bounds,
    dry-run reporting, W3C trace context propagation, OpenTelemetry tracing, and ambient environment isolation,
    through the active process runner."""
    return await get_process_runner().run_async(
        cmd,
        cwd=cwd,
        env=env,
        capture_output=capture_output,
        text=text,
        check=check,
        quiet=quiet,
        timeout=timeout,
        isolate_env=isolate_env,
        extra_allowed_env=extra_allowed_env,
    )
