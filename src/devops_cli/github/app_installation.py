"""The GitHub App that the roadmap Service and the cluster jobs act as (ADR 0015).

A process acts as the App when its environment holds the App's private key,
`DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, as Secret `devops/devops-cli` gives it to the
cluster's pods. The App's ID, its installation's ID and its slug come from `service.github_app`.
gidgethub signs a JWT with the key, and the process exchanges it for an installation token at
`POST /app/installations/<id>/access_tokens`, over the session's client, so the request goes to
GitHub's API origin only. The request asks for `CONST_GITHUB_APP_TOKEN_PERMISSIONS`, the
permissions the roadmap jobs use, so the token carries no other permission that the installation
grants (#2473). A runner Job also sets `service.github_app.token_repository`, and then the request
names that one repository, so a step cannot push to another one (#2667). The implement job runs
no step without it. A request that names no repository, as the Service sends, also asks for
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
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from http import HTTPStatus
from types import MappingProxyType
from typing import Any, Final
from urllib.parse import urlsplit

from devops_cli.config.constants import (
    CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_LEDGER_KEY,
    CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_GITHUB_APP_TOKEN_PERMISSIONS,
    CONST_GITHUB_USER_AGENT,
    CONST_MAX_ERROR_DETAIL_LENGTH,
    CONST_URL_GITHUB_API_BASE,
)
from devops_cli.exceptions import ConfigurationError
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.lang import ERRORS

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
                "repository_hooks": "read",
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
        ServiceRow.FIX_PLAN: MappingProxyType(
            {
                "checks": "read",
                "contents": "write",
                "issues": "read",
                "metadata": "read",
                "pull_requests": "write",
            }
        ),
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


def configured_app(permissions: Mapping[str, str] | None = None) -> GitHubApp:
    """The App the process acts as: `service.github_app` and the private key of the environment.

    When `service.github_app.drift_check` is true, `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`
    overrides any explicit `permissions` map, so the drift check always asks for its own set.

    Raises ConfigurationError naming each setting that is not set.
    """
    from devops_cli.config.settings import load_settings

    config = load_settings().service.github_app
    wanted = (
        ("service.github_app.app_id", config.app_id),
        ("service.github_app.installation_id", config.installation_id),
        ("service.github_app.slug", config.slug),
    )
    missing = [option for option, value in wanted if not value]
    if config.app_id is None or config.installation_id is None or config.slug is None:
        raise ConfigurationError(
            ERRORS.git.github_app_settings_missing.format(
                key_env=CONST_GITHUB_APP_PRIVATE_KEY_ENV, settings=", ".join(missing)
            ),
            key=missing[0],
        )
    effective_permissions = (
        CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS if config.drift_check else permissions
    )
    return GitHubApp(
        app_id=config.app_id,
        installation_id=config.installation_id,
        slug=config.slug,
        private_key=os.environ.get(CONST_GITHUB_APP_PRIVATE_KEY_ENV, ""),
        token_repository=config.token_repository,
        permissions=effective_permissions,
    )


def mint_installation_token(
    app: GitHubApp | None = None, *, permissions: Mapping[str, str] | None = None
) -> tuple[str, str, datetime | None]:
    """A new installation token of `app`, else of the App the process acts as, and when it
    expires, or "" and why GitHub gave none.

    The token carries only the permissions of `_token_permissions`, and the log names the
    permissions of GitHub's reply, without their levels. A reply that grants more is no error.
    The reason names the request and GitHub's status, or says that the key could not sign a JWT;
    it never holds the key or a token. GitHub refuses with HTTP 422 a permission that the
    installation does not grant, and its reply does not say which, so the reason then names each
    permission that the token asks for. GitHub also refuses with HTTP 401, and the error message
    includes GitHub's reason. An exchange that GitHub does not answer (a 5xx or no connection),
    or that it rate-limits, is no refusal of the App: it raises `GitHubUnreadError` or
    `GitHubRateLimitError`, and the next call mints again (#6671).
    """
    import httpx2
    from gidgethub import HTTPException

    from devops_cli.exceptions.base import DevOpsCLIError
    from devops_cli.exceptions.git import GitHubRateLimitError, GitHubUnreadError
    from devops_cli.github.error_classifier import classify_http_error

    app = app or configured_app(permissions=permissions)
    if not _is_rsa_private_key(app.private_key):
        return "", _token_failed(app, ERRORS.git.github_app_key_unreadable), None
    try:
        answer = _exchange(app)
    except DevOpsCLIError as refusal:
        return "", _token_failed(app, refusal.message), None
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
        return "", _token_failed(app, reason), None
    try:
        token, expires_at = str(answer["token"]), datetime.fromisoformat(answer["expires_at"])
    except KeyError, TypeError, ValueError:
        return "", _token_failed(app, ERRORS.git.github_app_answer_unreadable), None
    granted = answer.get("permissions")
    logger.info(
        "GitHub App %s has a new installation token with these permissions: %s",
        app.bot_login,
        ", ".join(sorted(granted)) if isinstance(granted, dict) else "",
    )
    return token, "", expires_at


def mint_row_installation_token(
    row: ServiceRow,
    *,
    app: GitHubApp | None = None,
    repository: str | None = None,
) -> tuple[str, str, datetime | None]:
    """Mint a GitHub App installation token scoped to the permissions and repository of `row` (#5498)."""
    perms = row_token_permissions(row)
    base = app or configured_app(permissions=perms)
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
    """The permissions that a token of `app` asks for (ADR 0015).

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
