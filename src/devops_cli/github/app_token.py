"""An installation token of a named GitHub App, written to a file (#4897, #8884).

Self-hosted Renovate (#4893) acts as its own GitHub App, `dan-petty-renovate`, and takes only an
installation token, which GitHub ends after one hour. `devops gh app-token --app renovate --write
<path>` reads the App's ID or Client ID, its installation's ID and its private key from the
`renovate` settings, and `app_installation.mint_installation_token` mints a token that asks only
for `CONST_RENOVATE_GITHUB_APP_TOKEN_PERMISSIONS`. The init container of the Renovate CronJob runs
it, so only that container holds the App's key.

`--app service` reads the App of the Service from `service.github_app` through
`app_installation.configured_app`, with one owner in `service.github_app.installation_ids`, and
asks only for `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` (ADR 0059). The init container of the
`roadmap-resolve` pod runs it, so the main container, which runs the model, holds no App key.

The token goes to a temporary file with mode 0600 in the directory of `<path>`, which then
replaces `<path>`, so no reader sees a part of it or another mode. The command prints the path
and when GitHub ends the token, never the token.

A dry run reads the IDs from the settings and no credential: it shows the request with its
body, and the token that a run writes as a placeholder.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import assert_never

from devops_cli.config.constants import (
    CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS,
    CONST_PERM_TOKEN_FILE,
    CONST_RENOVATE_GITHUB_APP_SLUG,
    CONST_RENOVATE_GITHUB_APP_TOKEN_PERMISSIONS,
    CONST_URL_GITHUB_API_BASE,
)
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import ConfigurationError
from devops_cli.github.app_installation import (
    GitHubApp,
    installation_token_path,
    row_token_permissions,
)
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.lang import ERRORS, MESSAGES

_APP_ID_KEY = "renovate.github_app_id"
_INSTALLATION_ID_KEY = "renovate.github_app_installation_id"
_PRIVATE_KEY_KEY = "renovate.github_app_private_key"
_SERVICE_PRIVATE_KEY_KEY = "service.github_app.private_key"


class TokenApp(StrEnum):
    """The GitHub Apps whose installation token `devops gh app-token` writes."""

    RENOVATE = "renovate"
    SERVICE = "service"


@dataclass(frozen=True)
class WrittenToken:
    """Where the token of an App went, and when GitHub ends it. It never holds the token."""

    login: str
    path: Path
    expires_at: datetime


def token_app(
    app: TokenApp,
    *,
    with_key: bool = True,
    row: ServiceRow | None = None,
    repo: str | None = None,
) -> GitHubApp:
    """The installation of `app` from its settings, with its private key when `with_key`.

    Raises ConfigurationError naming each setting that is not set, and its variable. Without
    `with_key`, as a dry run asks, no credential is read and the key is empty. `row` and `repo`
    apply only with `--app service` (#4573).
    """
    match app:
        case TokenApp.RENOVATE:
            if row is not None or repo is not None:
                raise ConfigurationError(MESSAGES.gh_app_token.service_only_options)
            return _renovate_app(with_key=with_key)
        case TokenApp.SERVICE:
            return _service_app(with_key=with_key, row=row, repo=repo)
        case _:
            assert_never(app)


def _renovate_app(*, with_key: bool) -> GitHubApp:
    """The installation of the Renovate App from the `renovate` settings."""
    from devops_cli.config.env import env_var_for_option
    from devops_cli.config.settings import get_renovate_github_app_private_key, load_settings

    settings = load_settings()
    config = settings.renovate
    private_key = (get_renovate_github_app_private_key(settings) or "") if with_key else ""
    wanted = [
        (_APP_ID_KEY, config.github_app_id),
        (_INSTALLATION_ID_KEY, config.github_app_installation_id),
    ]
    if with_key:
        wanted.append((_PRIVATE_KEY_KEY, private_key.strip()))
    missing = [key for key, value in wanted if not value]
    if missing or config.github_app_id is None or config.github_app_installation_id is None:
        raise ConfigurationError(
            ERRORS.git.github_app_token_settings_missing.format(
                login=f"{CONST_RENOVATE_GITHUB_APP_SLUG}[bot]",
                settings=", ".join(missing),
                variables=", ".join(env_var_for_option(key) or key for key in missing),
            ),
            key=missing[0],
        )
    return GitHubApp(
        app_id=config.github_app_id,
        installation_id=config.github_app_installation_id,
        slug=CONST_RENOVATE_GITHUB_APP_SLUG,
        private_key=private_key,
        permissions=CONST_RENOVATE_GITHUB_APP_TOKEN_PERMISSIONS,
        key_source=_PRIVATE_KEY_KEY,
    )


def _service_app(
    *, with_key: bool, row: ServiceRow | None = None, repo: str | None = None
) -> GitHubApp:
    """The Service App installation, whose token asks for the read permissions or the permissions
    of `row` (#8884, #4573).

    `configured_app` names each missing setting and refuses several owners with no owner in
    scope. It swaps the permissions for the drift set when `service.github_app.drift_check` is
    true, so the requested permission set is set again here. When `repo` is given, the token is
    scoped to that repository and the owner resolves its installation ID.
    """
    from devops_cli.config.env import env_var_for_option
    from devops_cli.config.settings import get_service_github_app_private_key, load_settings
    from devops_cli.github.app_installation import configured_app

    permissions = (
        row_token_permissions(row) if row is not None else CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS
    )
    owner = RepoRef(repo).path_parts[0] if repo else None
    app = configured_app(permissions=permissions, owner=owner)
    private_key = ""
    if with_key:
        private_key = (get_service_github_app_private_key(load_settings()) or "").strip()
        if not private_key:
            raise ConfigurationError(
                ERRORS.git.github_app_token_settings_missing.format(
                    login=app.bot_login,
                    settings=_SERVICE_PRIVATE_KEY_KEY,
                    variables=env_var_for_option(_SERVICE_PRIVATE_KEY_KEY)
                    or _SERVICE_PRIVATE_KEY_KEY,
                ),
                key=_SERVICE_PRIVATE_KEY_KEY,
            )
    return replace(
        app,
        private_key=private_key,
        permissions=permissions,
        token_repository=repo,
        key_source=_SERVICE_PRIVATE_KEY_KEY,
    )


def app_token_plan(
    app: TokenApp,
    path: Path,
    *,
    row: ServiceRow | None = None,
    repo: str | None = None,
) -> tuple[str, list[PlannedRequest], list[str]]:
    """The heading, the request and the notes of a dry run that writes the token of `app` to
    `path`. It sends nothing and reads no credential."""
    github_app = token_app(app, with_key=False, row=row, repo=repo)
    texts = MESSAGES.gh_app_token
    payload: dict[str, object] = {"permissions": dict(github_app.permissions or {})}
    if github_app.token_repository:
        payload["repositories"] = [github_app.token_repository.rsplit("/", 1)[-1]]
    body = json.dumps(payload, indent=2)
    target = f"{CONST_URL_GITHUB_API_BASE}{installation_token_path(github_app.installation_id)}"
    request = PlannedRequest("POST", target, stdin=body)
    notes = [
        texts.plan_signed.format(app_id=github_app.app_id, key=github_app.key_source),
        texts.plan_written.format(path=path, mode=CONST_PERM_TOKEN_FILE),
    ]
    return texts.plan_title.format(login=github_app.bot_login), [request], notes


def write_app_token(
    app: TokenApp,
    path: Path,
    *,
    row: ServiceRow | None = None,
    repo: str | None = None,
) -> WrittenToken:
    """Mint an installation token of `app` and write it to `path` with mode 0600.

    Raises ConfigurationError for a setting that is not set, GitHubUnauthenticatedError with
    GitHub's reason when it refuses the token, GitHubUnreadError when GitHub does not answer, and
    GitHubRateLimitError when it rate-limits the exchange. Then `path` stays as it was.
    """
    from devops_cli.exceptions.git import GitHubUnauthenticatedError
    from devops_cli.github.app_installation import mint_installation_token
    from devops_cli.output.file_writer import write_text_file

    github_app = token_app(app, row=row, repo=repo)
    try:
        token, expires_at = mint_installation_token(github_app)
    except GitHubUnauthenticatedError as exc:
        raise GitHubUnauthenticatedError(exc.message, operation="gh_app_token") from exc
    write_text_file(path, token, mode=CONST_PERM_TOKEN_FILE)
    return WrittenToken(login=github_app.bot_login, path=path, expires_at=expires_at)
