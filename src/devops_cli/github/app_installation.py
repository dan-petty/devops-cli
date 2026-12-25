"""The GitHub App that the roadmap Service and the cluster jobs act as (ADR 0059).

A process acts as the App when its environment holds the App's private key,
`DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, as Secret `devops/devops-cli` gives it to the
cluster's pods. The App's ID, its installation's ID and its slug come from `service.github_app`.
gidgethub signs a JWT with the key, and the process exchanges it for an installation token at
`POST /app/installations/<id>/access_tokens`, over the session's client, so the request goes to
GitHub's API origin only. The request asks for `CONST_GITHUB_APP_TOKEN_PERMISSIONS`, the
permissions the roadmap jobs use, so the token carries no other permission that the installation
grants (#2473). A runner Job also sets `service.github_app.token_repository`, and then the request
names that one repository, so a step cannot push to another one (#2667). The implement job runs
no step without it. `core.process.token_repository_scope` names another repository for the calls
of its context: refine files a deferred part there, with the permissions of its row (#11230). A
request that names no repository, as the Service sends, also asks for
`CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS`, which the metrics row needs to read the hooks and
the traffic (#5017, #4757). A runner Job reads neither, so its token cannot read them (#5058).
A process that sets `service.github_app.drift_check`, as the nightly drift Job does, asks for
`CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` only: the reads of its rows, and Contents write and
Administration write, without which GitHub gives no merge settings and no bypass actors (#6783,
#6888).
`gidgethub.apps.get_installation_access_token` sends no body, so the process posts the request
through gidgethub's `GitHubAPI`. `core.process` keeps the token, gives it to
every gh and git child and mints a new one before it expires. The App's login is its bot's,
`<slug>[bot]`: an installation token cannot read `GET /user`.

`mint_installation_token` also mints the token of another App, such as the Renovate App of
`devops gh app-token` (#4897): that `GitHubApp` names the permissions its token asks for, and
where its key comes from.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from http import HTTPStatus
from types import MappingProxyType
from typing import Any, Final
from urllib.parse import urlsplit

from devops_cli.config.constants import (
    CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_LEDGER_KEY,
    CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_TOKEN_PERMISSIONS,
    CONST_GITHUB_REQUEST_SCOPE_OTHER,
    CONST_GITHUB_USER_AGENT,
    CONST_MAX_ERROR_DETAIL_LENGTH,
    CONST_URL_GITHUB_API_BASE,
)
from devops_cli.exceptions import ConfigurationError
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.lang import ERRORS, MESSAGES

logger = logging.getLogger(__name__)

_READ_ONLY_PERMISSIONS: Mapping[str, str] = MappingProxyType(
    {
        "actions": "read",
        "checks": "read",
        "contents": "read",
        "issues": "write",
        "metadata": "read",
        "pull_requests": "read",
    }
)
_CODE_WRITE_PERMISSIONS: Mapping[str, str] = MappingProxyType(
    {
        "actions": "read",
        "checks": "read",
        "contents": "write",
        "issues": "write",
        "metadata": "read",
        "pull_requests": "write",
    }
)

ROW_TOKEN_PERMISSIONS: Final[Mapping[ServiceRow, Mapping[str, str]]] = MappingProxyType(
    {
        ServiceRow.IMPLEMENT: MappingProxyType({**_CODE_WRITE_PERMISSIONS, "workflows": "write"}),
        ServiceRow.STAGE: _CODE_WRITE_PERMISSIONS,
        ServiceRow.REFINE: _READ_ONLY_PERMISSIONS,
        ServiceRow.ALTERNATIVES: _READ_ONLY_PERMISSIONS,
        ServiceRow.INTAKE: _READ_ONLY_PERMISSIONS,
        ServiceRow.SWEEP: _READ_ONLY_PERMISSIONS,
        ServiceRow.METRICS: MappingProxyType(
            {
                "actions": "read",
                "administration": "read",
                "checks": "read",
                "contents": "read",
                "issues": "read",
                "metadata": "read",
                "pull_requests": "read",
            }
        ),
        ServiceRow.BRAIN: _READ_ONLY_PERMISSIONS,
        ServiceRow.RESOLVE: _READ_ONLY_PERMISSIONS,
        ServiceRow.GROUP: _READ_ONLY_PERMISSIONS,
        ServiceRow.SPLIT: _READ_ONLY_PERMISSIONS,
        ServiceRow.WATCH: MappingProxyType(
            {
                "actions": "read",
                "checks": "read",
                "contents": "read",
                "issues": "write",
                "metadata": "read",
                "pull_requests": "write",
            }
        ),
        ServiceRow.FIX_CHECKS: _CODE_WRITE_PERMISSIONS,
        ServiceRow.FIX_CONFLICT: _CODE_WRITE_PERMISSIONS,
        ServiceRow.REVIEW: _CODE_WRITE_PERMISSIONS,
        ServiceRow.INFRA_PLAN: MappingProxyType(
            {
                "contents": "read",
                "issues": "read",
                "metadata": "read",
                "pull_requests": "write",
            }
        ),
        ServiceRow.INFRA_APPLY: MappingProxyType(
            {
                "actions": "read",
                "contents": "read",
                "issues": "write",
                "metadata": "read",
                "pull_requests": "write",
            }
        ),
        ServiceRow.TASK: _READ_ONLY_PERMISSIONS,
        ServiceRow.DOCS_AUDIT: MappingProxyType({**_READ_ONLY_PERMISSIONS, "issues": "write"}),
    }
)


def row_token_permissions(row: ServiceRow) -> dict[str, str]:
    """Return the GitHub App token permission mapping defined for `row` (#5498)."""
    perms = ROW_TOKEN_PERMISSIONS.get(row)
    if perms is None:
        raise ConfigurationError(
            ERRORS.git.github_app_row_permissions_missing.format(row=row),
            key="service.github_app",
        )
    return dict(perms)


@dataclass(frozen=True)
class GitHubApp:
    """One installation of a GitHub App, and the private key that signs its JWTs.

    `app_id` is the App ID or the App's Client ID: GitHub takes either one as the issuer of the
    JWT. `permissions` are what its token asks for, when they are not the roadmap's
    (`_token_permissions`), and `key_source` names where the key comes from, as an error names it.
    """

    app_id: int | str
    installation_id: int
    slug: str
    private_key: str = field(repr=False)
    token_repository: str | None = None
    permissions: Mapping[str, str] | None = None
    key_source: str = CONST_GITHUB_APP_PRIVATE_KEY_ENV

    @property
    def bot_login(self) -> str:
        """The login of the App's bot, which GitHub shows as the author of its writes."""
        return f"{self.slug}[bot]"

    @property
    def ledger_key(self) -> str:
        """What names the installation's quota ledger and session: each of its tokens shares it."""
        return CONST_GITHUB_APP_LEDGER_KEY.format(installation_id=self.installation_id)


def _scoped_owner(
    *,
    owner: str | None = None,
    repository: str | None = None,
    token_repository: str | None = None,
) -> str | None:
    """Resolve the target GitHub owner from explicit arguments, `token_repository`, or active
    repository/request scopes."""
    if owner is not None and owner.strip():
        return owner.strip()
    if repository is not None and "/" in repository:
        return repository.partition("/")[0].strip()
    if token_repository is not None and "/" in token_repository:
        return token_repository.partition("/")[0].strip()

    from devops_cli.github.request_scope import request_labels
    from devops_cli.telemetry.repo_context import current_repo

    scoped_ref = current_repo()
    if scoped_ref is not None:
        return scoped_ref.display.partition("/")[0]
    scoped_repo = request_labels().get("repo", "")
    if scoped_repo and scoped_repo != CONST_GITHUB_REQUEST_SCOPE_OTHER and "/" in scoped_repo:
        return scoped_repo.partition("/")[0].strip()
    return None


def configured_app(
    permissions: Mapping[str, str] | None = None,
    *,
    owner: str | None = None,
    repository: str | None = None,
    installation_id: int | None = None,
) -> GitHubApp:
    """The App the process acts as: `service.github_app` and the private key of the environment.

    When `service.github_app.drift_check` is true, `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`
    overrides any explicit `permissions` map, so the drift check always asks for its own set.
    Selects the installation ID for `owner`/`repository`/scoped repo from
    `service.github_app.installation_ids`. The token names `repository` when it is given, else
    `service.github_app.token_repository` (#11230).

    Raises ConfigurationError naming each missing setting or unconfigured owner.
    """
    from devops_cli.config.settings import load_settings

    config = load_settings().service.github_app
    wanted = (
        ("service.github_app.app_id", config.app_id),
        ("service.github_app.installation_ids", config.installation_ids),
        ("service.github_app.slug", config.slug),
    )
    missing = [option for option, value in wanted if not value]
    if config.app_id is None or not config.installation_ids or config.slug is None:
        if missing == ["service.github_app.installation_ids"]:
            raise ConfigurationError(
                ERRORS.git.github_app_installation_ids_empty.format(
                    key_env=CONST_GITHUB_APP_PRIVATE_KEY_ENV
                ),
                key=missing[0],
            )
        raise ConfigurationError(
            ERRORS.git.github_app_settings_missing.format(
                key_env=CONST_GITHUB_APP_PRIVATE_KEY_ENV, settings=", ".join(missing)
            ),
            key=missing[0],
        )

    bot_login = f"{config.slug}[bot]"
    resolved_id = installation_id
    if resolved_id is None:
        target_owner = _scoped_owner(
            owner=owner,
            repository=repository,
            token_repository=config.token_repository,
        )
        if target_owner is not None:
            resolved_id = config.installation_id_for(target_owner)
            if resolved_id is None:
                raise ConfigurationError(
                    ERRORS.git.github_app_owner_missing.format(login=bot_login, owner=target_owner),
                    key="service.github_app.installation_ids",
                )
        elif len(config.installation_ids) == 1:
            resolved_id = next(iter(config.installation_ids.values()))
        else:
            raise ConfigurationError(
                ERRORS.git.github_app_owner_ambiguous.format(
                    login=bot_login,
                    owners=", ".join(sorted(config.installation_ids)),
                ),
                key="service.github_app.installation_ids",
            )

    effective_permissions = (
        CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS if config.drift_check else permissions
    )
    return GitHubApp(
        app_id=config.app_id,
        installation_id=resolved_id,
        slug=config.slug,
        private_key=os.environ.get(CONST_GITHUB_APP_PRIVATE_KEY_ENV, ""),
        token_repository=repository if repository is not None else config.token_repository,
        permissions=effective_permissions,
    )


def mint_installation_token(
    app: GitHubApp | None = None, *, permissions: Mapping[str, str] | None = None
) -> tuple[str, datetime]:
    """A new installation token of `app`, else of the App the process acts as, and when it
    expires; raises `GitHubUnauthenticatedError` when GitHub refuses or the key is invalid (#8729).

    The token carries only the permissions of `_token_permissions`, and the log names the
    permissions of GitHub's reply, without their levels. A reply that grants more is no error.
    The reason names the request and GitHub's status, or says that the key could not sign a JWT;
    it never holds the key or a token. GitHub refuses with HTTP 422 a permission that the
    installation does not grant, and its reply does not say which, so the reason then names each
    permission that the token asks for. GitHub also refuses with HTTP 401, and the error message
    includes GitHub's reason. An exchange that GitHub does not answer (a 5xx or no connection),
    or that it rate-limits, is no refusal of the App: it raises `GitHubUnreadError` or
    `GitHubRateLimitError` (carrying the wait in `retry_after` when GitHub names it), records the
    hold on the installation's ledger so the next exchange waits, and the next call mints again
    (#6671, #7934).
    """
    import httpx2
    from gidgethub import HTTPException

    from devops_cli.exceptions.base import DevOpsCLIError
    from devops_cli.exceptions.git import (
        GitHubRateLimitError,
        GitHubUnauthenticatedError,
        GitHubUnreadError,
    )
    from devops_cli.github.error_classifier import classify_http_error

    app = app or configured_app(permissions=permissions)
    if not _is_rsa_private_key(app.private_key):
        raise GitHubUnauthenticatedError(_token_failed(app, ERRORS.git.github_app_key_unreadable))
    try:
        answer = _exchange(app)
    except DevOpsCLIError as refusal:
        raise GitHubUnauthenticatedError(_token_failed(app, refusal.message)) from refusal
    except (HTTPException, httpx2.HTTPError, ValueError, LookupError) as error:
        failure = classify_http_error(error, method="POST", path=_token_path(app))
        if isinstance(failure, GitHubUnreadError | GitHubRateLimitError):
            message = ERRORS.git.github_app_token_unavailable.format(
                login=app.bot_login, reason=failure.message
            )
            raise type(failure)(message, details=failure.details) from error
        reason = failure.message
        if failure.details.get("status") == HTTPStatus.UNPROCESSABLE_ENTITY:
            reason = _not_granted(app, reason)
        elif failure.details.get("status") == HTTPStatus.UNAUTHORIZED:
            # Replace the generic 401 message with one that includes GitHub's reason and App-specific context
            reason = ERRORS.git.github_app_jwt_refused.format(
                request=f"POST {_token_path(app)}",
                reason=str(error)[:CONST_MAX_ERROR_DETAIL_LENGTH],
            )
        raise GitHubUnauthenticatedError(_token_failed(app, reason)) from error
    try:
        token, expires_at = str(answer["token"]), datetime.fromisoformat(answer["expires_at"])
    except (KeyError, TypeError, ValueError) as err:
        raise GitHubUnauthenticatedError(
            _token_failed(app, ERRORS.git.github_app_answer_unreadable)
        ) from err
    granted = answer.get("permissions")
    logger.info(
        "GitHub App %s has a new installation token with these permissions: %s",
        app.bot_login,
        ", ".join(sorted(granted)) if isinstance(granted, dict) else "",
    )
    return token, expires_at


def mint_row_installation_token(
    row: ServiceRow,
    *,
    app: GitHubApp | None = None,
    repository: str | None = None,
) -> tuple[str, datetime]:
    """Mint a GitHub App installation token scoped to the permissions and repository of `row` (#5498)."""
    perms = row_token_permissions(row)
    base = app or configured_app(permissions=perms, repository=repository)
    scoped = replace(
        base,
        permissions=perms,
        token_repository=repository if repository is not None else base.token_repository,
    )
    return mint_installation_token(scoped)


def app_jwt(app: GitHubApp) -> str:
    """Sign one GitHub App JWT for `app`, raising `ConfigurationError` if the key is invalid."""
    from gidgethub import apps

    if not _is_rsa_private_key(app.private_key):
        raise ConfigurationError(
            _token_failed(app, ERRORS.git.github_app_key_unreadable), key=app.key_source
        )
    return str(apps.get_jwt(app_id=str(app.app_id), private_key=app.private_key))


def app_get_page(app: GitHubApp, path: str) -> tuple[Any, str | None]:
    """Send one App-JWT-authenticated GET request to `path` and return `(decoded_json, next_url)`.

    Raises `ConfigurationError` if the App key is invalid and no HTTP request is sent, or
    `classify_http_error` on HTTP / transport failure (#4417, #6773).
    """
    import httpx2
    from anyio.from_thread import start_blocking_portal
    from gidgethub import HTTPException, sansio

    from devops_cli.github.error_classifier import classify_http_error
    from devops_cli.github.session_transport import session_client

    token = app_jwt(app)
    url = (
        path
        if urlsplit(path).scheme
        else f"{CONST_URL_GITHUB_API_BASE.rstrip('/')}/{path.lstrip('/')}"
    )

    async def read() -> tuple[Any, str | None]:
        async with session_client() as client:
            response = await client.get(
                url,
                headers={
                    "Accept": "application/vnd.github+json",
                    "Authorization": f"Bearer {token}",
                    "User-Agent": CONST_GITHUB_USER_AGENT,
                },
            )
            data, _, next_url = sansio.decipher_response(
                response.status_code, response.headers, response.content
            )
            return data, next_url

    try:
        with start_blocking_portal() as portal:
            page: tuple[Any, str | None] = portal.call(read)
            return page
    except (HTTPException, httpx2.HTTPError, ValueError, LookupError) as error:
        raise classify_http_error(error, method="GET", path=path) from error


def app_webhook_config(app: GitHubApp) -> dict[str, Any]:
    """Read the GitHub App webhook configuration via `GET /app/hook/config` (#4417)."""
    data, _ = app_get_page(app, "/app/hook/config")
    return dict(data) if isinstance(data, Mapping) else {}


def app_webhook_events(app: GitHubApp) -> frozenset[str]:
    """Read the GitHub App subscribed webhook events via `GET /app` (#7274)."""
    data, _ = app_get_page(app, "/app")
    if not isinstance(data, Mapping):
        return frozenset()
    raw = data.get("events")
    if not isinstance(raw, list):
        return frozenset()
    return frozenset(event for event in raw if isinstance(event, str))


def repository_installed(app: GitHubApp, repo: str) -> bool:
    """Whether `app` is installed on `repo`: one `GET /repos/<repo>/installation` that the JWT of
    the App signs, so a person whose gh token cannot list installations can still read it (#6773).

    200 gives True and 404 gives False. A key that is no RSA key raises `ConfigurationError` and
    sends no request; any other failure raises the error that `classify_http_error` gives.
    """
    from devops_cli.exceptions.git import GitHubNotFoundError

    try:
        app_get_page(app, f"/repos/{repo}/installation")
    except GitHubNotFoundError:
        return False
    return True


def installation_token_path(installation_id: int) -> str:
    """Where an App exchanges its JWT for an installation token of installation `installation_id`."""
    return f"/app/installations/{installation_id}/access_tokens"


_PERMISSION_LEVEL_RANKS: Final[Mapping[str, int]] = MappingProxyType(
    {"read": 1, "write": 2, "admin": 3}
)

# All token permission mappings that the Service App mints for Service components and cluster
# jobs. Excludes CONST_RENOVATE_GITHUB_APP_TOKEN_PERMISSIONS (separate Renovate App).
SERVICE_PERMISSION_SETS: Final[tuple[tuple[str, Mapping[Any, Any]], ...]] = (
    ("ROW_TOKEN_PERMISSIONS", ROW_TOKEN_PERMISSIONS),
    ("CONST_GITHUB_APP_TOKEN_PERMISSIONS", CONST_GITHUB_APP_TOKEN_PERMISSIONS),
    ("CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS", CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS),
    # The read-only token of the init container of the roadmap-resolve pod (#8884).
    ("CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS", CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS),
    ("CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS", CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS),
    ("CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS", CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS),
    ("CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS", CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS),
    ("CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS", CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS),
    # The token of the pages-health step, which reads the Pages site of a private repository (#8889).
    (
        "CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS",
        CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS,
    ),
    # The token of the incident step (`devops roadmap step incident`, #9554).
    (
        "CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS",
        CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS,
    ),
    # The token of a `task` run: read the repository, write issues and pull requests (#10723).
    ("CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS", CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS),
)


def _level_rank(level: str) -> int:
    """Order GitHub permission levels from lowest to highest."""
    return _PERMISSION_LEVEL_RANKS.get(level, 0)


def _iter_flat_permissions(mapping: Mapping[Any, Any]) -> Iterator[tuple[str, str]]:
    """Yield `(permission, level)` pairs from a flat mapping or a `ROW_TOKEN_PERMISSIONS` table."""
    for key, value in mapping.items():
        if isinstance(value, Mapping):
            for nested_key, nested_level in value.items():
                yield str(nested_key), str(nested_level)
        else:
            yield str(key), str(value)


def required_installation_permissions(
    permission_sets: Iterable[Mapping[Any, Any]] | None = None,
) -> dict[str, str]:
    """Return the highest-level union across `permission_sets` (defaulting to Service sets)."""
    sets = (
        [mapping for _, mapping in SERVICE_PERMISSION_SETS]
        if permission_sets is None
        else permission_sets
    )
    merged: dict[str, str] = {}
    for mapping in sets:
        for perm, level in _iter_flat_permissions(mapping):
            existing = merged.get(perm)
            if existing is None or _level_rank(level) > _level_rank(existing):
                merged[perm] = level
    return merged


def _permission_sources(
    named_sets: tuple[tuple[str, Mapping[Any, Any]], ...],
) -> tuple[dict[str, str], dict[str, list[tuple[str, str]]]]:
    """Return `(required_union, {permission: [(set_name, level), ...]})` across `named_sets`."""
    sources: dict[str, list[tuple[str, str]]] = {}
    for set_name, mapping in named_sets:
        for perm, level in _iter_flat_permissions(mapping):
            sources.setdefault(perm, []).append((set_name, level))
    return required_installation_permissions(mapping for _, mapping in named_sets), sources


def _format_grant_deficits(
    granted: Mapping[str, str],
    required: Mapping[str, str],
    sources: Mapping[str, list[tuple[str, str]]],
) -> list[str]:
    """Format missing or lower-level permission deficits with affected permission set names."""
    deficits: list[str] = []
    for perm in sorted(required):
        asked = required[perm]
        have = granted.get(perm)
        if have is None:
            names = ", ".join(sorted({name for name, _ in sources[perm]}))
            deficits.append(f"{perm} (missing, asked {asked} by {names})")
        elif _level_rank(have) < _level_rank(asked):
            need_names = ", ".join(
                sorted(
                    {name for name, lvl in sources[perm] if _level_rank(lvl) > _level_rank(have)}
                )
            )
            deficits.append(f"{perm} (granted {have}, asked {asked} by {need_names})")
    return deficits


def _scrub_private_key(text: str, private_key: str) -> str:
    """Remove private key text from error details before raising."""
    cleaned = text.replace(private_key, "<redacted>") if private_key else text
    return cleaned[:CONST_MAX_ERROR_DETAIL_LENGTH]


def _check_one_installation_grant(
    target: GitHubApp,
    *,
    named_sets: tuple[tuple[str, Mapping[Any, Any]], ...] = SERVICE_PERMISSION_SETS,
) -> dict[str, str]:
    """Verify a single `GitHubApp` installation grants every permission in `named_sets`."""
    path = f"/app/installations/{target.installation_id}"
    try:
        data, _ = app_get_page(target, path)
    except DevOpsCLIError as error:
        status = error.details.get("status")
        status_label = f"HTTP {status}" if status is not None else error.error_code
        reason = _scrub_private_key(error.message, target.private_key)
        raise ConfigurationError(
            ERRORS.git.github_app_grant_read_failed.format(
                login=target.bot_login,
                path=path,
                status=status_label,
                reason=reason,
            ),
            key="service.github_app",
        ) from error

    raw_perms = data.get("permissions") if isinstance(data, Mapping) else {}
    granted = (
        {str(name): str(level) for name, level in raw_perms.items()}
        if isinstance(raw_perms, Mapping)
        else {}
    )
    required, sources = _permission_sources(named_sets)
    deficits = _format_grant_deficits(granted, required, sources)
    if deficits:
        raise ConfigurationError(
            ERRORS.git.github_app_grant_insufficient.format(
                login=target.bot_login,
                path=path,
                details="; ".join(deficits),
            ),
            key="service.github_app",
        )

    extra = [f"{perm}: {granted[perm]}" for perm in sorted(granted) if perm not in required]
    if extra:
        logger.warning(
            MESSAGES.serve.github_app_extra_grants.format(
                installation_id=target.installation_id,
                grants=", ".join(extra),
            )
        )
    return granted


def check_installation_grant(
    app: GitHubApp | None = None,
    *,
    named_sets: tuple[tuple[str, Mapping[Any, Any]], ...] = SERVICE_PERMISSION_SETS,
) -> dict[str, str]:
    """Verify the App installation(s) grant every permission asked by `named_sets`.

    When `app` is None, checks every configured owner installation in
    `service.github_app.installation_ids` via `GET /app/installations/{installation_id}` before
    starting Service workers. Raises `ConfigurationError` on read failure, missing permission, or
    lower grant level, and logs one sorted warning for granted permissions outside the union.
    """
    if app is not None:
        return _check_one_installation_grant(app, named_sets=named_sets)

    from devops_cli.config.settings import load_settings

    # Ensure required App settings exist first, without requiring a repo scope when multiple
    # owners are configured.
    config = load_settings().service.github_app
    first_owner = next(iter(sorted(config.installation_ids)), None)
    configured_app(owner=first_owner)

    seen_ids: set[int] = set()
    last_granted: dict[str, str] = {}
    for owner in sorted(config.installation_ids):
        target = configured_app(owner=owner)
        if target.installation_id in seen_ids:
            continue
        seen_ids.add(target.installation_id)
        last_granted = _check_one_installation_grant(target, named_sets=named_sets)
    return last_granted


def _token_path(app: GitHubApp) -> str:
    """Where the App exchanges its JWT for an installation token."""
    return installation_token_path(app.installation_id)


def _not_granted(app: GitHubApp, reason: str) -> str:
    """`reason` with what the installation must grant. A token for one repository (#2667, #2913)
    also needs the installation to include that repository, and GitHub's HTTP 422 does not say
    which of the two is missing."""
    if app.token_repository:
        return ERRORS.git.github_app_repository_not_granted.format(
            reason=reason, repository=app.token_repository, permissions=_asked_permissions(app)
        )
    return ERRORS.git.github_app_permissions_not_granted.format(
        reason=reason, permissions=_asked_permissions(app)
    )


def _token_permissions(app: GitHubApp) -> dict[str, str]:
    """The permissions that a token of `app` asks for (ADR 0059).

    A token that names one repository, a runner Job's, asks for the roadmap jobs' permissions
    only. A token that names no repository, the Service's, also asks for the permissions of the
    metrics row, which reads the hooks and the traffic (#5017, #4757). No step of a runner Job
    reads them, so a step cannot read a hook URL, a delivery or the settings of the repository
    (#5058). An App that names its own permissions, such as the Renovate App, asks for those.
    """
    if app.permissions is not None:
        return dict(app.permissions)
    if app.token_repository:
        return dict(CONST_GITHUB_APP_TOKEN_PERMISSIONS)
    return {**CONST_GITHUB_APP_TOKEN_PERMISSIONS, **CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS}


def _asked_permissions(app: GitHubApp) -> str:
    """Each permission that the token of `app` asks for, with its level, as an error names them."""
    return ", ".join(f"{name} ({level})" for name, level in sorted(_token_permissions(app).items()))


def _is_rsa_private_key(pem: str) -> bool:
    """Whether `pem` is an RSA private key in PEM form, the only key GitHub gives an App, so
    gidgethub can sign the App's RS256 JWT with it."""
    from cryptography.exceptions import UnsupportedAlgorithm
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    try:
        key = load_pem_private_key(pem.encode("utf-8"), password=None)
    except ValueError, TypeError, UnsupportedAlgorithm:
        return False
    return isinstance(key, RSAPrivateKey)


def _token_failed(app: GitHubApp, reason: str) -> str:
    """Why the App has no installation token."""
    return ERRORS.git.github_app_token_failed.format(
        login=app.bot_login, reason=reason, key_env=app.key_source
    )


def _exchange(app: GitHubApp) -> dict[str, Any]:
    """GitHub's answer to the exchange of the App's JWT for an installation token that carries
    only the permissions of `_token_permissions` and, when `service.github_app.token_repository`
    is set, names only that repository (#2667).

    gidgethub signs the JWT with the App's ID and key. The exchange runs on a loop of its own, so
    a caller on any thread, an event loop's included, can wait for it.
    """
    from anyio.from_thread import start_blocking_portal
    from gidgethub.httpx import GitHubAPI

    from devops_cli.github.session_transport import session_client

    body: dict[str, Any] = {"permissions": _token_permissions(app)}
    if app.token_repository:
        body["repositories"] = [app.token_repository.partition("/")[2]]

    async def exchange() -> dict[str, Any]:
        async with session_client() as client:
            api = GitHubAPI(
                client,
                CONST_GITHUB_USER_AGENT,
                base_url=CONST_URL_GITHUB_API_BASE,
                app_id=str(app.app_id),
                private_key=app.private_key,
            )
            answer: dict[str, Any] = await api.post(_token_path(app), data=body)
            return answer

    with start_blocking_portal() as portal:
        return portal.call(exchange)
