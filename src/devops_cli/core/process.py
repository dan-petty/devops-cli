"""Subprocess execution utility with consolidated timeouts, error handling, and dry-run support."""

from __future__ import annotations

import contextlib
import errno
import fnmatch
import logging
import os
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import IO, Any, Protocol

# The stop of a child tree (#8401) is the one user of psutil: pyproject.toml bans it elsewhere.
import psutil  # noqa: TID251
import tenacity

from devops_cli.config.constants import (
    CONST_CHILD_TMPDIR_PREFIX,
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
    CONST_GIT_GLOBAL_VALUE_FLAGS,
    CONST_GIT_ISOLATED_CONFIG_ENV,
    CONST_GIT_LOCAL_ONLY_ENV,
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_SUBPROCESS_GH_OPERATIONS,
    CONST_SUBPROCESS_GIT_OPERATIONS,
    CONST_SUBPROCESS_OPERATION_OTHER,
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
from devops_cli.core.signal_hold import SignalHold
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
# Linux PIDFD_SIGNAL_PROCESS_GROUP (6.9 and later); not exported by Python stdlib signal.
_PIDFD_SIGNAL_PROCESS_GROUP = 4

# The children that the seam started and that still run (#8514), by pid. Each read of a registry
# is one `dict.copy()`, and each write is one store, `pop` or `clear`, with no lock. A SIGTERM
# handler runs between two bytecodes of the main thread, also inside a write, so no lock may guard
# these registries: the handler would wait on a lock that its own thread holds (#9818).
_LIVE_CHILDREN: dict[int, Any] = {}
# The `interrupt_grace` of each recorded child that has one, by pid, and the pids of those that got
# their one SIGINT.
_INTERRUPT_GRACES: dict[int, float] = {}
_INTERRUPTED_PIDS: set[int] = set()
_STOPPING = False
# The `TMPDIR` folder of each call with `private_tmpdir` that has not ended, by its path (#9775).
_PRIVATE_TMPDIRS: dict[str, tempfile.TemporaryDirectory[str]] = {}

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
        # An agent pod reaches a public host only through a proxy, so `git`, `gh` and `kubectl
        # kustomize` need its address and the names that go direct (#11328). A proxy URL that holds
        # a credential stays out (`_holds_proxy_credential`).
        "HTTPS_PROXY",
        "NO_PROXY",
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


def _holds_proxy_credential(key: str, value: str) -> bool:
    """Whether `key` is the proxy variable and its URL holds a user or a password."""
    return key.upper() == "HTTPS_PROXY" and "@" in value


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
            if not _is_env_var_denied(k)
            and _is_env_var_allowed(k, extra_allowed=extra_set)
            and not _holds_proxy_credential(k, v)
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


def _git_subcommand(args: Sequence[str]) -> str | None:
    """First non-option git subcommand word after global value flags (#9221)."""
    skip_next = False
    for arg in args:
        if skip_next:
            skip_next = False
            continue
        if arg == "--":
            return None
        if arg in CONST_GIT_GLOBAL_VALUE_FLAGS:
            skip_next = True
            continue
        if arg.startswith("-"):
            continue
        return arg
    return None


def subprocess_operation(cmd: Sequence[str]) -> str | None:
    """Bounded git or gh operation name for ``cmd``, or ``None`` for other programs (#9221)."""
    if not cmd:
        return None
    bin_name = Path(cmd[0]).name
    args = cmd[1:]
    if bin_name == CONST_GIT_CLI:
        word = _git_subcommand(args)
        return word if word in CONST_SUBPROCESS_GIT_OPERATIONS else CONST_SUBPROCESS_OPERATION_OTHER
    if bin_name == CONST_GH_CLI:
        from devops_cli.github.request_classifier import gh_command_words

        words = gh_command_words(args)
        group = words[0] if words is not None else None
        return (
            group if group in CONST_SUBPROCESS_GH_OPERATIONS else CONST_SUBPROCESS_OPERATION_OTHER
        )
    return None


def _subprocess_span_attributes(
    cmd: list[str], bin_name: str, cwd: Path | None, timeout: float
) -> dict[str, Any]:
    """The attributes a subprocess span starts with: the program and the number of its arguments.

    The arguments go in `process.command_args` only when `telemetry.capture_command_args` turns
    them on, each one through the secret mask. The OpenTelemetry semantic conventions make
    `process.command_args` and `process.command_line` Opt-In: a command such as `devops uv run`
    or `devops gh api` passes the arguments of a person on, and an argument can be a credential
    that the mask does not find (#2025). No attribute holds `process.command_line`, which the
    conventions say not to assemble from the arguments. Each value has one name, the `process.*`
    name of the semantic conventions (#9266).
    """
    attrs: dict[str, Any] = {
        "subprocess.timeout_seconds": timeout,
        "process.executable.name": bin_name,
        "process.args_count": len(cmd),
        "process.working_directory": str(cwd or ""),
    }
    op = subprocess_operation(cmd)
    if op is not None:
        attrs["subprocess.subcommand"] = op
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
# permission set that it asks for and the repository of `token_repository_scope` (#11230): empty
# until a lookup finds a token. gh's token is kept for the life of the process, under the key None.
# A GitHub App's installation token keeps when it expires, and the next call after it comes within
# DEFAULT_GITHUB_APP_TOKEN_RENEW_SECONDS of that time mints a new one (ADR 0059). Each phase scope
# keeps its own token, so threads with their own scopes mint no token
# when another thread changes its scope (#7785). A lookup that finds none is not kept, so
# the next gh call looks again (#6671). A git child of a person keeps that failed lookup
# (`_git_lookup_failed`), so a process with no login starts no `gh auth token` before each git call
# (#6691).
type _TokenCacheKey = tuple[str, frozenset[tuple[str, str]] | None, str | None] | None
_github_tokens: dict[_TokenCacheKey, tuple[str, datetime | None]] = {}
_git_lookup_failed = False
# The permission keys whose failed renewal is already logged. A run of failed renewals logs once;
# a renewal that works ends the run, so the next failure logs again (#8410).
_renewal_failure_logged: set[_TokenCacheKey] = set()
_GITHUB_TOKEN_LOCK = threading.Lock()
_PHASE_TOKEN_PERMISSIONS: ContextVar[dict[str, str] | None] = ContextVar(
    "github_phase_token_permissions", default=None
)
_SCOPED_TOKEN_REPOSITORY: ContextVar[str | None] = ContextVar(
    "github_scoped_token_repository", default=None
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


@contextlib.contextmanager
def token_repository_scope(repository: str | None) -> Iterator[None]:
    """Make each GitHub App installation token minted within the context name `repository`
    (`owner/name`) in place of `service.github_app.token_repository`. With None, the tokens name
    the repository of the setting again, for a write inside the scope of another repository
    (#11230). A process that does not act as the App keeps its token."""
    token = _SCOPED_TOKEN_REPOSITORY.set(repository)
    try:
        yield
    finally:
        _SCOPED_TOKEN_REPOSITORY.reset(token)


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

        app = configured_app(
            permissions=active_token_permissions(), repository=_SCOPED_TOKEN_REPOSITORY.get()
        )
        return GitHubIdentity(
            key=app.ledger_key,
            login=app.bot_login,
            renews=True,
            installation_id=app.installation_id,
        )
    return GitHubIdentity(key=github_token())


def _token_from_file() -> str:
    """The token in the file that `roadmap.resolve.github_token_file` or
    `roadmap.alternatives.github_token_file` names, or "" when unset, absent or empty
    (#8884, #4573)."""
    from devops_cli.config.settings import load_settings

    roadmap = load_settings().roadmap
    for path in (roadmap.resolve.github_token_file, roadmap.alternatives.github_token_file):
        if path is not None and path.is_file():
            token = path.read_text(encoding="utf-8").strip()
            if token:
                return token
    return ""


def _lookup_github_token() -> str:
    """Run `gh auth token`; it applies GH_TOKEN, then GITHUB_TOKEN, then gh's stored login.

    The file that `roadmap.resolve.github_token_file` names comes first: the init container of
    the `roadmap-resolve` pod writes it, so the pod's `gh` and `git` children read a read-only
    token and the main container holds no App key (#8884).

    The child is a `gh auth` call, so it gets the ambient tokens and never a pinned one. A timeout
    tries again, because a loaded host can start gh slower than the limit (#4940). Returns the
    token, raising `GitHubUnauthenticatedError` with the reason when there is none (#8729).
    """
    from devops_cli.lang import ERRORS

    if token := _token_from_file():
        return token
    timeout = DEFAULT_GH_AUTH_TOKEN_TIMEOUT_SECONDS

    def _run_once() -> subprocess.CompletedProcess[str]:
        return run_subprocess(
            [CONST_GH_CLI, CONST_GH_AUTH_SUBCOMMAND, "token"],
            check=False,
            quiet=True,
            timeout=timeout,
            extra_allowed_env=CONST_GH_LOGIN_ENV_VARS,
        )

    retrying = tenacity.Retrying(
        stop=tenacity.stop_after_attempt(DEFAULT_GH_AUTH_TOKEN_ATTEMPTS),
        retry=tenacity.retry_if_exception_type(subprocess.TimeoutExpired),
        sleep=clock.sleep,
        reraise=True,
    )
    try:
        proc = retrying(_run_once)
    except subprocess.TimeoutExpired as err:
        reason = ERRORS.git.github_token_lookup_timed_out.format(seconds=timeout)
        raise GitHubUnauthenticatedError(
            ERRORS.git.github_token_lookup_failed.format(reason=reason)
        ) from err
    except OSError as err:
        raise GitHubUnauthenticatedError(
            ERRORS.git.github_token_lookup_failed.format(reason=type(err).__name__)
        ) from err

    token = proc.stdout.strip() if proc.returncode == 0 else ""
    if token:
        return token
    if proc.returncode == CONST_EXIT_COMMAND_NOT_FOUND:
        reason = ERRORS.git.github_token_lookup_not_found
        raise GitHubUnauthenticatedError(
            ERRORS.git.github_token_lookup_failed.format(reason=reason)
        )
    raise GitHubUnauthenticatedError(
        ERRORS.git.github_unauthenticated.format(status=proc.returncode)
    )


def _lookup_session_token() -> tuple[str, datetime | None]:
    """A new token for the session and when it expires; raises `GitHubUnauthenticatedError` when
    there is none.

    The App mints an installation token; otherwise `gh auth token` prints gh's token, which does
    not expire within the process.
    """
    if acts_as_github_app():
        from devops_cli.github.app_installation import configured_app, mint_installation_token

        permissions = active_token_permissions()
        repository = _SCOPED_TOKEN_REPOSITORY.get()
        app = configured_app(
            permissions=permissions,
            repository=repository,
            installation_id=_ACTIVE_INSTALLATION_ID.get(),
        )
        if repository is not None:
            app = replace(app, token_repository=repository)
        return mint_installation_token(app=app, permissions=permissions)
    return _lookup_github_token(), None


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
    token_key = (identity_key, _permissions_key(permissions), _SCOPED_TOKEN_REPOSITORY.get())
    return token_key, identity_key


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
) -> tuple[str, GitHubRateLimitError | None]:
    """Look up, mint, or reuse the cached token while `_GITHUB_TOKEN_LOCK` is held."""
    held = _github_tokens.get(token_key)
    if held is not None and not _renewal_due(held[1]):
        return held[0], None
    rate_limit_error: GitHubRateLimitError | None = None
    failure: GitHubUnreadError | GitHubRateLimitError | None = None
    why = ""
    kept = ""
    reset_token = (
        _ACTIVE_INSTALLATION_ID.set(installation_id) if installation_id is not None else None
    )
    try:
        token, expires_at = _lookup_session_token()
    except GitHubUnreadError as err:
        kept = _kept_token(token_key)
        if not kept:
            raise
        failure = err
    except GitHubRateLimitError as err:
        rate_limit_error = err
        kept = _kept_token(token_key)
        if not kept:
            raise
        failure = err
    except GitHubUnauthenticatedError as err:
        kept = _kept_token(token_key)
        if not kept:
            raise
        why = err.message
    else:
        _github_tokens[token_key] = (token, expires_at)
        _renewal_failure_logged.discard(token_key)
        return token, rate_limit_error
    finally:
        if reset_token is not None:
            _ACTIVE_INSTALLATION_ID.reset(reset_token)
    _log_failed_renewal(token_key, failure, why)
    return kept, rate_limit_error


def _session_github_token(*, installation_id: int | None = None) -> str:
    """The session's token, looked up on first use, or raises `GitHubUnauthenticatedError`.

    gh's token is kept for the life of the process, and an App's installation token of each
    installation, phase permission scope and repository scope until its renewal is due. A lookup
    that finds none is not kept, so the next call looks again. When the renewal fails, the kept
    token serves until it expires, and the next call mints again, after any rate-limit hold on the
    installation's ledger ends (#6671, #7934, #5327).
    """
    if pinned := _pinned_unconfigured_token(installation_id):
        return pinned
    token_key, identity_key = _resolve_session_token_target(installation_id)
    _wait_github_hold(token_key, identity_key)
    rate_limit_error: GitHubRateLimitError | None = None
    try:
        with _GITHUB_TOKEN_LOCK:
            token, rate_limit_error = _fetch_and_store_session_token(token_key, installation_id)
            return token
    except GitHubRateLimitError as err:
        rate_limit_error = err
        raise
    finally:
        if rate_limit_error is not None:
            _hold_after_rate_limited_mint(rate_limit_error, identity_key)


def github_token(*, installation_id: int | None = None) -> str:
    """The session's current GitHub token, raising the unauthenticated error when there is none:
    gh's token, or the App's installation token, minted again before it expires."""
    return _session_github_token(installation_id=installation_id)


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
    try:
        return _session_github_token()
    except GitHubUnauthenticatedError:
        with _GITHUB_TOKEN_LOCK:
            _git_lookup_failed = True
        return ""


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

    A git child whose caller keeps it to local repositories with `CONST_GIT_LOCAL_ONLY_ENV` can use
    no token, so it gets none and starts no lookup (#10392).
    """
    client = _github_client_name(cmd)
    if client is None or is_dry_run():
        return None
    if client == CONST_GIT_CLI and CONST_GIT_LOCAL_ONLY_ENV.items() <= (caller_env or {}).items():
        return _GitHubPin()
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


_CANCEL_POLL_SLICE_SECONDS = 0.1

# The wait for the rest of the output of a child that a signal stopped. A grandchild that the stop
# did not find can hold the pipe open.
_STOPPED_OUTPUT_WAIT_SECONDS = 1.0
_STOPPED_STDOUT_ATTRIBUTE = "stopped_child_stdout"
_STOPPED_STDERR_ATTRIBUTE = "stopped_child_stderr"


def _keep_stopped_stdout(child: subprocess.Popen[Any], error: BaseException) -> None:
    """Put on `error` the standard output that the stopped `child` wrote. `communicate` keeps
    what it read before the error, and this second call adds the rest of the pipe (#10355)."""
    try:
        stdout, _ = child.communicate(timeout=_STOPPED_OUTPUT_WAIT_SECONDS)
    except subprocess.TimeoutExpired as held_open:
        stdout = held_open.output
    setattr(error, _STOPPED_STDOUT_ATTRIBUTE, stdout)


def _put_stopped_output(
    error: BaseException, stdout: str | bytes | None, stderr: str | bytes | None
) -> None:
    """Give `error` the output that `stopped_child_stdout` and `stopped_child_stderr` read."""
    setattr(error, _STOPPED_STDOUT_ATTRIBUTE, stdout)
    setattr(error, _STOPPED_STDERR_ATTRIBUTE, stderr)


def stopped_child_stdout(error: BaseException) -> str | bytes | None:
    """The standard output that a captured child wrote before the signal `error`, such as a
    SIGTERM or a Ctrl+C, stopped it. A child with an `interrupt_grace` has it for a time limit too.
    None for any other error."""
    return getattr(error, _STOPPED_STDOUT_ATTRIBUTE, None)


def stopped_child_stderr(error: BaseException) -> str | bytes | None:
    """The standard error of a stopped child with an `interrupt_grace`. None for any other."""
    return getattr(error, _STOPPED_STDERR_ATTRIBUTE, None)


@contextlib.contextmanager
def _output_files(enabled: bool, *, text: bool) -> Iterator[tuple[IO[Any], IO[Any]] | None]:
    """Two files with no name for the output of one child, or None when `enabled` is False.

    A pipe needs a process that reads it. The SIGTERM handler interrupts the thread that reads, so
    a full pipe then blocks the child. When devops is gone, SIGPIPE ends a child such as `tofu` at
    its next line. A child that writes to a file still saves its work in both cases. Only the user
    can open the files, and the system removes them after their last process."""
    if not enabled:
        yield None
        return
    mode, errors = ("w+", "replace") if text else ("w+b", None)
    with (
        tempfile.TemporaryFile(mode, errors=errors) as stdout,
        tempfile.TemporaryFile(mode, errors=errors) as stderr,
    ):
        yield stdout, stderr


def _read_output(files: tuple[IO[Any], IO[Any]]) -> tuple[Any, Any]:
    """What the child wrote to the standard output and to the standard error in `files`."""
    for file in files:
        file.seek(0)
    return files[0].read(), files[1].read()


def _communicate_with_cancel(
    child: subprocess.Popen[Any],
    cmd: list[str],
    input: str | bytes | None,
    timeout: float | None,
    cancel_probe: Callable[[], None],
) -> tuple[Any, Any]:
    """Wait for `child` in 0.1 s slices while polling `cancel_probe` on each slice timeout."""
    deadline = None if timeout is None else clock.monotonic() + timeout
    first = True
    while True:
        if deadline is None:
            slice_timeout = _CANCEL_POLL_SLICE_SECONDS
        else:
            remaining = deadline - clock.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(cmd, timeout or 0.0)
            slice_timeout = min(_CANCEL_POLL_SLICE_SECONDS, remaining)
        try:
            return child.communicate(input if first else None, timeout=slice_timeout)
        except subprocess.TimeoutExpired as exc:
            first = False
            cancel_probe()
            if deadline is not None and clock.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(
                    cmd, timeout or 0.0, output=exc.output, stderr=exc.stderr
                ) from None


def _run_child(
    cmd: list[str],
    *,
    own_session: bool,
    input: str | bytes | None = None,
    capture_output: bool = False,
    timeout: float | None = None,
    cancel_probe: Callable[[], None] | None = None,
    interrupt_grace: float | None = None,
    files: tuple[IO[Any], IO[Any]] | None = None,
    **kwargs: Any,
) -> subprocess.CompletedProcess[str]:
    """Start `cmd` and wait up to `timeout` for it, as `subprocess.run` does with no `check`. A
    child that gets the session's token starts in a session of its own (`own_session`). A
    timeout, a Ctrl+C, a cancellation probe or another error while the child runs stops the child
    and its descendants (`_stop_tree`), then raises again. A SIGTERM during the start waits for the
    record of the child, so its handler stops this child too. A signal that is no `Exception`
    carries the captured standard output (`stopped_child_stdout`). A child that writes to `files`
    (`_output_files`) has all its output on the error of each stop."""
    if input is not None:
        kwargs["stdin"] = subprocess.PIPE
    if capture_output:
        kwargs["stdout"], kwargs["stderr"] = files or (subprocess.PIPE, subprocess.PIPE)
    # With both signals, the stop of the process is the last one, so the caller sees it.
    hold = SignalHold.start(signal.SIGINT, signal.SIGTERM)
    try:
        with subprocess.Popen(cmd, start_new_session=own_session, **kwargs) as child:
            try:
                if interrupt_grace is not None:
                    _INTERRUPT_GRACES[child.pid] = interrupt_grace
                _record_child(child)
                hold.release()
                if cancel_probe is None:
                    stdout, stderr = child.communicate(input, timeout=timeout)
                else:
                    stdout, stderr = _communicate_with_cancel(
                        child, cmd, input, timeout, cancel_probe
                    )
            except BaseException as error:
                hold.release()
                _stop_tree(
                    child,
                    own_session,
                    interrupted=isinstance(error, KeyboardInterrupt),
                    interrupt_grace=interrupt_grace,
                )
                if files is not None:
                    _put_stopped_output(error, *_read_output(files))
                # A signal stop is no `Exception`; a `TimeoutExpired` holds its output already.
                elif capture_output and not isinstance(error, Exception):
                    _keep_stopped_stdout(child, error)
                raise
            finally:
                _forget_child(child.pid)
    finally:
        # A start that raises has not sent a held signal again.
        hold.release()
    if files is not None:
        stdout, stderr = _read_output(files)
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


def _interrupt_child(child: Any) -> None:
    """Send SIGINT one time to the group that `child` leads, else to `child` alone: a child in the
    group of the caller has no group of its own. A SIGTERM of this process can come while a Ctrl+C
    or a limit gives the child its grace, and then sends no second signal."""
    if child.pid in _INTERRUPTED_PIDS or _child_ended(child):
        return
    _INTERRUPTED_PIDS.add(child.pid)
    if not _signal_process_group(child.pid, signal.SIGINT):
        _signal_child(child, signal.SIGINT)


def _announce_interrupt(child: subprocess.Popen[Any], grace: float) -> None:
    """Say on standard error that `child` saves its work, because nobody sees its captured output.
    A fault of the terminal, such as a closed pipe, must not cut the grace short."""
    from devops_cli.lang import MESSAGES
    from devops_cli.output import print_warning

    argv: Any = child.args
    text = MESSAGES.tools.child_interrupted.format(program=Path(argv[0]).name, seconds=grace)
    with contextlib.suppress(Exception, SystemExit):
        print_warning(text, to_stderr=True)


def _interrupt_and_wait(child: subprocess.Popen[Any], grace: float, hold: SignalHold) -> None:
    """Send one SIGINT to `child` and give it up to `grace` seconds to end by itself. A child that
    takes a second signal as the order to give up, such as `tofu`, saves its work in that time.
    `communicate` gives it the rest of its input meanwhile. A second Ctrl+C ends the wait, also one
    that `hold` holds since before the SIGINT."""
    _interrupt_child(child)
    with contextlib.suppress(subprocess.TimeoutExpired, KeyboardInterrupt):
        hold.release()
        _announce_interrupt(child, grace)
        child.communicate(timeout=grace)


def _stop_tree(
    child: subprocess.Popen[Any],
    own_session: bool,
    *,
    interrupted: bool,
    interrupt_grace: float | None = None,
) -> None:
    """Stop `child` and each of its descendants after a timeout, a Ctrl+C or another error (#8401).

    The walk of the descendants runs one time, before any signal: a child that ends during a
    wait leaves its descendants with no parent link, and a later walk does not find them. After a
    Ctrl+C, the group of a child in its own session first gets SIGINT, which the terminal does not
    send to it, and up to `_SIGINT_WAIT_SECONDS`: git removes `.git/index.lock` in that time. Then
    the child, each descendant and that group get SIGTERM, and up to
    `DEFAULT_SHELL_STOP_GRACE_SECONDS` to end. SIGKILL then stops each survivor, also after a
    second Ctrl+C during the grace. Only `Popen` reaps the child, so its exit code stays true.

    With an `interrupt_grace`, each stop starts with one SIGINT and that time to end
    (`_interrupt_and_wait`). SIGINT is held until then: a second Ctrl+C during the walk would leave
    a child in its own session with no signal at all.

    Limits: a grandchild whose parent ended before the walk is not found, and a process that
    starts between the walk and the signals can escape, unless it stays in the group of a child in
    its own session. No helper that the child started, such as `git-remote-https`, keeps the
    token in its environment after the stop."""
    hold = SignalHold() if interrupt_grace is None else SignalHold.start()
    try:
        descendants = _descendants(child)
        if interrupt_grace is not None:
            _interrupt_and_wait(child, interrupt_grace, hold)
            interrupted = False
    finally:
        hold.restore()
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


def _processes_with_tmpdir(tmpdir: str) -> list[psutil.Process]:
    """Each process that started with `tmpdir` as its `TMPDIR`, such as a process that a child
    left. A process whose environment the user cannot read is not one of them."""
    holders = []
    for process in psutil.process_iter():
        with contextlib.suppress(psutil.NoSuchProcess, psutil.AccessDenied):
            if process.environ().get("TMPDIR") == tmpdir:
                holders.append(process)
    return holders


def _remove_private_tmpdir(folder: tempfile.TemporaryDirectory[str]) -> None:
    """Remove one private `TMPDIR` folder. A child can leave a process behind, as `kustomize` can
    leave a `git`, and that process then writes while the folder goes away: the removal fails, or
    the process makes the folder again (#10439). SIGKILL first stops each process that has the
    folder as its `TMPDIR`, for up to `DEFAULT_SHELL_STOP_GRACE_SECONDS`."""
    deadline = clock.monotonic() + DEFAULT_SHELL_STOP_GRACE_SECONDS
    while (holders := _processes_with_tmpdir(folder.name)) and clock.monotonic() < deadline:
        _signal_each(holders, signal.SIGKILL)
        clock.sleep(DEFAULT_SHELL_STOP_POLL_SECONDS)
    folder.cleanup()


@contextlib.contextmanager
def _private_tmpdir(enabled: bool) -> Iterator[str | None]:
    """A `TMPDIR` folder for one child in the temporary folder of the process, or None when
    `enabled` is False (#9775). The folder stays recorded until the call ends, so that a stop
    removes it too. The record does not depend on the pid of the child: `_run_child` forgets the
    child before this block removes the folder. The block removes the folder first and forgets it
    after, so a SIGTERM during the removal still finds the folder (#9818). `TemporaryDirectory`
    resets the permissions of the read-only objects of a git clone, and ignores an entry that a
    stop removed first."""
    if not enabled:
        yield None
        return
    folder = tempfile.TemporaryDirectory(prefix=CONST_CHILD_TMPDIR_PREFIX)
    _PRIVATE_TMPDIRS[folder.name] = folder
    try:
        yield folder.name
    finally:
        try:
            _remove_private_tmpdir(folder)
        finally:
            _PRIVATE_TMPDIRS.pop(folder.name, None)


def _remove_private_tmpdirs() -> None:
    """Remove the `TMPDIR` folder of each call that has not ended (#9775, #9991). The stop of the
    recorded children calls it after the children ended: a SIGTERM that ends the process with its
    default action runs no `with` block, so the folders of `_private_tmpdir` stay otherwise. The
    read is one `dict.copy()` with no lock (#9818). A failure on one folder does not keep the
    others: every folder is attempted and the first `OSError` is raised after the loop (#9991)."""
    first_error: OSError | None = None
    for folder in _PRIVATE_TMPDIRS.copy().values():
        try:
            _remove_private_tmpdir(folder)
        except OSError as exc:
            if first_error is None:
                first_error = exc
    if first_error is not None:
        raise first_error


def _record_child(child: Any) -> None:
    """Record a child that a seam method started, so the stop of a SIGTERM finds it (#8514)."""
    _LIVE_CHILDREN[child.pid] = child


def _start_recorded(cmd: Sequence[str], **kwargs: Any) -> subprocess.Popen[bytes]:
    """Start a child that lasts longer than this call, and record it. A SIGTERM or a Ctrl+C during
    the start waits for the record, so a handler that stops the children stops this one too (#11672)."""
    hold = SignalHold.start(signal.SIGINT, signal.SIGTERM)
    try:
        child = subprocess.Popen(list(cmd), **kwargs)
        _record_child(child)
        return child
    finally:
        hold.release()


def _forget_child(pid: int) -> None:
    """Drop the record of a child whose call ended."""
    _LIVE_CHILDREN.pop(pid, None)
    _INTERRUPT_GRACES.pop(pid, None)
    _INTERRUPTED_PIDS.discard(pid)


def _live_children() -> list[Any]:
    """A copy of the recorded children that still run, with each entry whose child has ended
    dropped. The copy is one `dict.copy()` with no lock, so a worker thread that records a child
    corrupts nothing, and a SIGTERM handler waits on no lock (#9818)."""
    recorded = list(_LIVE_CHILDREN.copy().values())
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
    """Stop each recorded child and its descendants, then remove the `TMPDIR` folder of each call
    with `private_tmpdir` that has not ended, also when no child still runs (#8514, #9775)."""
    _signal_recorded_children(sig)
    _remove_private_tmpdirs()


def _signal_recorded_children(sig: int) -> None:
    """Stop each child that the seam recorded and each of its descendants, as a SIGTERM does
    (#8514).

    The walk of the descendants runs one time, before any signal: a child that ends during a wait
    leaves its descendants with no parent link. The direct child gets `sig` through its own object
    and is read with `os.waitid`, so the thread that owns it keeps its exit code. Each survivor
    gets SIGKILL after `DEFAULT_CHILD_STOP_GRACE_SECONDS`, above the export of a nested devops
    child. A child that a worker thread records during the wait gets the SIGKILL too.

    A child with an `interrupt_grace` gets one SIGINT in place of `sig`, and its descendants get
    nothing. It has its grace to end, and SIGKILL then ends what is left of its tree.

    Limits: a grandchild whose parent ended before the walk is not found, and a process that
    starts between the walk and the signals can escape, unless it stays in the group of a child in
    its own session. A `spawn_detached` child is not recorded, so it runs on.
    """
    recorded = _live_children()
    if not recorded:
        return
    trees = {child.pid: _descendants(child) for child in recorded}
    graces = {pid: grace for pid, grace in _INTERRUPT_GRACES.copy().items() if pid in trees}
    others = [child for child in recorded if child.pid not in graces]
    start = clock.monotonic()
    for child in recorded:
        if child.pid in graces:
            _interrupt_child(child)
            continue
        _signal_child(child, sig)
        _signal_each(trees[child.pid], sig)
    deadline = start + DEFAULT_CHILD_STOP_GRACE_SECONDS
    _wait_for_children_to_end(others, deadline)
    psutil.wait_procs(
        [descendant for child in others for descendant in trees[child.pid]],
        timeout=max(0.0, deadline - clock.monotonic()),
    )
    _kill_trees(others, trees)
    interrupted = [child for child in recorded if child.pid in graces]
    for child in interrupted:
        _wait_for_children_to_end([child], start + graces[child.pid])
    later = [child for child in _live_children() if child.pid not in trees]
    for child in later:
        trees[child.pid] = _descendants(child)
    _kill_trees([*interrupted, *later], trees)
    for child in _live_children():
        _forget_child(child.pid)


def _kill_trees(children: list[Any], trees: dict[int, list[psutil.Process]]) -> None:
    """Send SIGKILL to each child and to each of its descendants in `trees`."""
    for child in children:
        _signal_child(child, signal.SIGKILL)
        _signal_each(trees[child.pid], signal.SIGKILL)


def stop_children(sig: int = signal.SIGTERM) -> None:
    """Stop each child that the seam recorded and each of its descendants (#8514).

    A SIGTERM handler calls this function through the loaded module, so it reads the runner
    without `_PROCESS_RUNNER_LOCK`: a handler must not wait on a lock that the interrupted thread
    can hold. No step of the stop takes a lock (#9818), and both SIGTERM handlers run it on the
    main thread (#9816).
    """
    runner = _PROCESS_RUNNER if _PROCESS_RUNNER is not None else DefaultProcessRunner()
    runner.stop_children(sig)


def refuse_new_children() -> None:
    """Refuse each child start from now on, so no child starts after a stop began (#8514). The flag
    is one store with no lock, so a SIGTERM handler can call this function at any point of the
    main thread (#9818)."""
    global _STOPPING
    _STOPPING = True


def reset_child_stop() -> None:
    """Forget each recorded child and allow a child start again (#8514)."""
    global _STOPPING
    _LIVE_CHILDREN.clear()
    _INTERRUPT_GRACES.clear()
    _INTERRUPTED_PIDS.clear()
    _STOPPING = False


def require_child_start_allowed() -> None:
    """Raise `SubprocessError` when a stop began, so no child starts after it (#8514)."""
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
    operation: str | None = None,
) -> None:
    """Record how a child ended: its span attributes, the masked error sample of a non-zero exit
    and its `SUBPROCESS_DURATION`. `proc` is None when the run raised `error`, such as a timeout
    or a Ctrl+C.

    A checked call that fails is an error of the span, and its sample comes from stderr, else
    stdout. An unchecked call can expect a non-zero exit, so its span keeps its status, and its
    sample comes from stderr only: `kubectl diff` and `tofu plan -detailed-exitcode` exit
    non-zero with their full output on stdout (#9281)."""
    span_h.set_attribute("subprocess.duration_seconds", duration)
    if proc is None:
        status = "timeout" if isinstance(error, subprocess.TimeoutExpired) else "error"
        span_h.set_attribute("subprocess.status", status)
        span_h.add_event("subprocess_stopped", {"status": status, "duration_seconds": duration})
        labels = {"bin": bin_name, "status": "error"}
        if operation is not None:
            labels["op"] = operation
        emit(SUBPROCESS_DURATION, duration, labels)
        return

    ret_code = proc.returncode
    span_h.set_attribute("process.exit.code", ret_code)
    span_h.set_attribute("subprocess.status", "ok" if ret_code == 0 else "non_zero")
    for stream, value in (("stdout", proc.stdout), ("stderr", proc.stderr)):
        if value is not None:
            size = len(value.encode("utf-8")) if isinstance(value, str) else len(value)
            span_h.set_attribute(f"subprocess.{stream}_bytes", size)

    if ret_code != 0:
        if check:
            span_h.set_attribute("error", True)
        output = (proc.stderr or proc.stdout) if check else proc.stderr
        raw_sample = output[:400] if isinstance(output, str) else ""
        from devops_cli.security.sanitizer import mask_secrets

        err_sample = mask_secrets(raw_sample) if raw_sample else ""
        if err_sample:
            span_h.set_attribute("subprocess.error_sample", err_sample)
        # The sample is in the span attribute only: a copy in the event doubles the bytes of each
        # failed child (#9266).
        span_h.add_event("subprocess_failed", {"exit_code": ret_code})
    else:
        span_h.add_event(
            "subprocess_completed", {"exit_code": ret_code, "duration_seconds": duration}
        )

    labels = {"bin": bin_name, "status": "ok" if ret_code == 0 else "error"}
    if operation is not None:
        labels["op"] = operation
    emit(SUBPROCESS_DURATION, duration, labels)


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


class ProcessRunner(Protocol):
    """Protocol for process runners executing system subprocesses."""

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
        private_tmpdir: bool = False,
        cancel_probe: Callable[[], None] | None = None,
        interrupt_grace: float | None = None,
    ) -> subprocess.CompletedProcess[str]: ...

    def spawn_detached(
        self,
        cmd: Sequence[str] | list[str],
        *,
        cwd: Path | None = None,
        stdout: Path | int | IO[Any] | None = None,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
        new_session: bool = True,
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

    def process_start_ticks(self, pid: int) -> int | None: ...

    def process_is_running(self, pid: int, start_ticks: int | None) -> bool: ...

    def terminate_process_group(
        self,
        pid: int,
        sig: int = signal.SIGTERM,
        *,
        start_ticks: int | None = None,
    ) -> bool: ...


class DetachedProcess(Protocol):
    """A child in a session of its own, which runs on after the command that started it ends."""

    pid: int

    def poll(self) -> int | None: ...

    def terminate(self) -> None: ...

    def wait(self, timeout: float | None = None) -> int: ...

    def kill(self) -> None: ...


class DefaultProcessRunner:
    """The default production process runner executing real system processes."""

    def spawn_detached(
        self,
        cmd: Sequence[str] | list[str],
        *,
        cwd: Path | None = None,
        stdout: Path | int | IO[Any] | None = None,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
        new_session: bool = True,
    ) -> DetachedProcess:
        """Start `cmd` detached, by default in a session of its own.

        The child runs on after this process ends, and a SIGINT from the terminal does not reach
        it when `new_session` is True. `terminate_process_group` with its pid stops it and its
        children.
        """
        _validate_subprocess_cwd(cwd)
        sub_env = build_subprocess_env(
            isolate_env=isolate_env, extra_allowed_keys=extra_allowed_env
        )
        if isinstance(stdout, Path):
            with stdout.open("ab") as log_stream:
                return subprocess.Popen(
                    list(cmd),
                    cwd=cwd,
                    stdin=subprocess.DEVNULL,
                    stdout=log_stream,
                    stderr=log_stream,
                    env=sub_env,
                    start_new_session=new_session,
                )
        out_stream = subprocess.DEVNULL if stdout is None else stdout
        return subprocess.Popen(
            list(cmd),
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=out_stream,
            stderr=out_stream,
            env=sub_env,
            start_new_session=new_session,
        )

    def spawn_sandbox(
        self,
        cmd: Sequence[str] | list[str],
    ) -> subprocess.Popen[bytes]:
        """Spawn a sandbox process in a new session with piped stdout/stderr (#2149).

        The seam records the child, so a SIGTERM stop signals it (#8514).
        """
        require_child_start_allowed()
        return _start_recorded(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )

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
        return _start_recorded(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=sub_env,
        )

    def stop_children(
        self,
        sig: int = signal.SIGTERM,
    ) -> None:
        """Signal each child that the seam recorded and each of its descendants, then SIGKILL each
        survivor after `DEFAULT_CHILD_STOP_GRACE_SECONDS` (#8514), and remove the private `TMPDIR`
        folder of each call that has not ended (#9775)."""
        _stop_recorded_children(sig)

    def process_start_ticks(self, pid: int) -> int | None:
        """Return when a process started, in clock ticks after boot (field 22 of /proc/<pid>/stat).

        A pid alone does not name a process: once it exits, the kernel hands the pid to a later
        one. The pid and its start time together do. None when the process does not exist or
        /proc cannot be read.
        """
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
        has to exist.
        """
        if (_PROC_ROOT / "self" / "stat").is_file():
            return start_ticks is not None and self.process_start_ticks(pid) == start_ticks
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    def terminate_process_group(
        self,
        pid: int,
        sig: int = signal.SIGTERM,
        *,
        start_ticks: int | None = None,
    ) -> bool:
        """Safely signal `pid`: its process group if it leads it, else `pid` alone (#8510)."""
        if not _is_safe_signal_target(pid):
            return False
        if start_ticks is not None:
            return _signal_via_pidfd(self, pid, sig, start_ticks)
        return _signal_target_os(pid, sig)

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
        private_tmpdir: bool = False,
        cancel_probe: Callable[[], None] | None = None,
        interrupt_grace: float | None = None,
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
        # `Popen.communicate` takes bytes when the caller reads the output as bytes, and a body
        # that the caller writes is text (#9476).
        body = input.encode("utf-8") if input is not None and not text else input

        operation = subprocess_operation(full_cmd)
        # The SIGINT of the terminal does not reach a child in a session of its own, so the stop
        # alone decides how many signals the child gets. A child whose output is not captured can
        # need the terminal, so it stays in the session of the caller.
        captured_grace = interrupt_grace is not None and capture_output
        own_session = (pin is not None and pin.session) or captured_grace

        with (
            _private_tmpdir(private_tmpdir) as tmpdir,
            _output_files(captured_grace, text=text) as files,
            trace_span(
                f"subprocess.{bin_name}",
                attributes=_subprocess_span_attributes(full_cmd, bin_name, cwd, timeout),
            ) as span_h,
        ):
            if tmpdir is not None:
                sub_env["TMPDIR"] = tmpdir
            get_tracer().inject_trace_env(sub_env)
            try:
                proc = _run_child(
                    full_cmd,
                    own_session=own_session,
                    input=body,
                    cwd=cwd,
                    env=sub_env,
                    capture_output=capture_output,
                    text=text,
                    errors="replace" if text else None,
                    timeout=timeout,
                    cancel_probe=cancel_probe,
                    interrupt_grace=interrupt_grace,
                    files=files,
                )
            except FileNotFoundError:
                dur = time.perf_counter() - start_time
                folder_missing = cwd is not None and not Path(cwd).is_dir()
                if not folder_missing:
                    span_h.set_attribute("subprocess.executable_found", False)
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
                    stderr=(
                        f"Working directory '{cwd}' not found"
                        if folder_missing
                        else f"Executable '{bin_name}' not found in PATH"
                    ),
                )
            except BaseException as error:
                duration = time.perf_counter() - start_time
                _record_outcome(
                    span_h, bin_name, duration, None, check=check, error=error, operation=operation
                )
                raise

            _record_outcome(
                span_h,
                bin_name,
                time.perf_counter() - start_time,
                proc,
                check=check,
                operation=operation,
            )
            if check and proc.returncode:
                raise subprocess.CalledProcessError(
                    proc.returncode, full_cmd, output=proc.stdout, stderr=proc.stderr
                )
            return proc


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
    private_tmpdir: bool = False,
    cancel_probe: Callable[[], None] | None = None,
    interrupt_grace: float | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute a subprocess command with unified timeout bounds, dry-run reporting,
    W3C trace context propagation, OpenTelemetry tracing, and ambient environment isolation.
    With `private_tmpdir`, the child gets `TMPDIR` set to a folder of its own, which the runner
    removes when the call ends or a stop ends the child (#9775).

    With `interrupt_grace`, each stop of the child, by a Ctrl+C, `timeout` or a SIGTERM of this
    process, starts with one SIGINT and up to that many seconds to end by itself. Use it for a
    child that saves its work at the first signal and gives up at the second, such as `tofu
    apply`. A second Ctrl+C ends the grace. A captured child then has no controlling terminal, and
    writes to files, so it goes on when nobody reads its output or this process is gone."""
    runner = get_process_runner()
    # A runner that knows no such option gets it only when a caller sets it.
    options: dict[str, Any] = {}
    if cancel_probe is not None:
        options["cancel_probe"] = cancel_probe
    if interrupt_grace is not None:
        options["interrupt_grace"] = interrupt_grace
    return runner.run(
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
        private_tmpdir=private_tmpdir,
        **options,
    )


def spawn_detached(
    cmd: Sequence[str] | list[str],
    *,
    cwd: Path | None = None,
    stdout: Path | int | IO[Any] | None = None,
    isolate_env: bool = True,
    extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
    new_session: bool = True,
) -> DetachedProcess:
    """Start `cmd` detached, by default in a session of its own, through the active process runner."""
    return get_process_runner().spawn_detached(
        cmd,
        cwd=cwd,
        stdout=stdout,
        isolate_env=isolate_env,
        extra_allowed_env=extra_allowed_env,
        new_session=new_session,
    )


def process_start_ticks(pid: int) -> int | None:
    """Return when `pid` started in clock ticks after boot, via the active process runner."""
    return get_process_runner().process_start_ticks(pid)


def process_is_running(pid: int, start_ticks: int | None) -> bool:
    """Whether the process started as `pid` at `start_ticks` still runs."""
    return get_process_runner().process_is_running(pid, start_ticks)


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


def _is_safe_signal_target(pid: int, os_module: Any = os) -> bool:
    """Refuse booleans, invalid pid types, pid <= 1, self PID, and the caller's process group.

    libc killpg(1) signals every process (kill(-1)), and killpg(0) signals the caller's group.
    """
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 1:
        return False
    try:
        if pid == os_module.getpid():
            return False
        if hasattr(os_module, "getpgrp") and pid == os_module.getpgrp():
            return False
    except OSError, TypeError:
        return False
    return True


def _signal_target_os(
    pid: int,
    sig: int = signal.SIGTERM,
    os_module: Any = os,
) -> bool:
    """Signal a safe target: its process group if `pid` leads it, else `pid` alone (#8510)."""
    if not _is_safe_signal_target(pid, os_module):
        return False
    try:
        group = os_module.getpgid(pid)
        if group == pid and group > 1 and hasattr(os_module, "killpg"):
            os_module.killpg(pid, sig)
        else:
            os_module.kill(pid, sig)
        return True
    except OSError, ProcessLookupError, PermissionError, TypeError:
        return False


def _send_pidfd_signal(fd: int, pid: int, sig: int) -> bool:
    """Send `sig` through `fd`, using the process-group flag only when `pid` leads its group."""
    group = os.getpgid(pid)
    flags = _PIDFD_SIGNAL_PROCESS_GROUP if group == pid and group > 1 else 0
    try:
        signal.pidfd_send_signal(fd, sig, None, flags)
        return True
    except OSError as err:
        if flags and err.errno == errno.EINVAL:
            return _signal_process_group(pid, sig)
        return False


def _signal_via_pidfd(
    runner: DefaultProcessRunner,
    pid: int,
    sig: int,
    start_ticks: int,
) -> bool:
    """Bind start-time verification and signal delivery to one kernel pidfd when available."""
    if not (hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal")):
        return runner.process_is_running(pid, start_ticks) and _signal_target_os(pid, sig)
    try:
        fd = os.pidfd_open(pid)
    except ProcessLookupError, PermissionError:
        return False
    except OSError as err:
        if err.errno in (errno.EINVAL, errno.ENOSYS):
            return runner.process_is_running(pid, start_ticks) and _signal_target_os(pid, sig)
        return False
    try:
        if not runner.process_is_running(pid, start_ticks):
            return False
        return _send_pidfd_signal(fd, pid, sig)
    except OSError, ProcessLookupError, PermissionError:
        return False
    finally:
        os.close(fd)


def terminate_process_group(
    pid: int,
    sig: int = signal.SIGTERM,
    os_module: Any = os,
    *,
    start_ticks: int | None = None,
) -> bool:
    """Safely signal `pid`: its process group if it leads its group, else `pid` alone.

    Refuses PID <= 1, self PID, and the caller's process group before signaling (libc killpg(1)
    is kill(-1), and killpg(0) signals the caller's group). Group signaling requires the group
    leader to stay alive or unreaped.
    """
    if os_module is not os:
        return _signal_target_os(pid, sig, os_module)
    return get_process_runner().terminate_process_group(pid, sig, start_ticks=start_ticks)
