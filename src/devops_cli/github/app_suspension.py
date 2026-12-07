"""Suspend and unsuspend the Service GitHub App's installations (#9004)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

from devops_cli.core.process import GitHubIdentity
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.git import GitHubNotFoundError
from devops_cli.github.app_installation import GitHubApp, app_jwt, configured_app
from devops_cli.github.hook_deliveries import service_app
from devops_cli.github.session import GitHubSession
from devops_cli.lang import MESSAGES


@dataclass(frozen=True)
class AppSuspensionResult:
    """One suspended or unsuspended Service GitHub App installation."""

    owner: str
    installation_id: int
    login: str
    suspended: bool


def _suspension_path(installation_id: int) -> str:
    return f"/app/installations/{installation_id}/suspended"


def _target_apps(owner: str | None = None, *, with_key: bool) -> list[tuple[str, GitHubApp]]:
    from devops_cli.config.settings import load_settings

    resolver = service_app if with_key else configured_app
    if owner is not None and owner.strip():
        target = owner.strip()
        return [(target, resolver(owner=target))]

    config = load_settings().service.github_app
    if config.app_id is None or not config.installation_ids or config.slug is None:
        resolver(owner=None)
    return [
        (entry_owner, resolver(owner=entry_owner))
        for entry_owner in sorted(config.installation_ids)
    ]


def app_suspension_plan(
    owner: str | None = None, *, suspend: bool
) -> tuple[str, list[PlannedRequest], list[str]]:
    """Return heading, HTTP requests, and notes for suspending or unsuspending without credentials."""
    targets = _target_apps(owner=owner, with_key=False)
    method = "PUT" if suspend else "DELETE"
    texts = MESSAGES.gh_app_suspension
    first_app = targets[0][1]
    heading = (texts.plan_suspend_title if suspend else texts.plan_unsuspend_title).format(
        login=first_app.bot_login
    )
    requests = [PlannedRequest(method, _suspension_path(app.installation_id)) for _, app in targets]
    notes = [
        texts.plan_signed.format(app_id=first_app.app_id, key="service.github_app.private_key")
    ]
    return heading, requests, notes


def suspend_service_app(
    owner: str | None = None, *, suspend: bool = True
) -> list[AppSuspensionResult]:
    """Suspend (`PUT`) or unsuspend (`DELETE`) configured Service App installations via App JWT."""
    targets = _target_apps(owner=owner, with_key=True)
    method = "PUT" if suspend else "DELETE"
    action = "suspend" if suspend else "unsuspend"
    results: list[AppSuspensionResult] = []
    for target_owner, app in targets:
        session = GitHubSession(
            GitHubIdentity(
                key=app.ledger_key,
                login=app.bot_login,
                renews=False,
                installation_id=app.installation_id,
            )
        )
        try:
            session.rest(method, _suspension_path(app.installation_id), token=partial(app_jwt, app))
        except GitHubNotFoundError as exc:
            raise GitHubNotFoundError(
                MESSAGES.gh_app_suspension.not_found.format(
                    action=action,
                    login=app.bot_login,
                    owner=target_owner,
                    installation_id=app.installation_id,
                ),
                details={"owner": target_owner, "installation_id": app.installation_id},
            ) from exc
        finally:
            session.close()
        results.append(
            AppSuspensionResult(
                owner=target_owner,
                installation_id=app.installation_id,
                login=app.bot_login,
                suspended=suspend,
            )
        )
    return results
