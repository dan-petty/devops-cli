"""App webhook deliveries that got no 2xx answer, as GitHub records them (#5017, #4417)."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Iterator
from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Any

import httpx2
from pydantic import BaseModel, Field, TypeAdapter

from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES,
    CONST_URL_GITHUB_API_BASE,
)
from devops_cli.config.defaults import (
    DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES,
    DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE,
    DEFAULT_SERVICE_HOOK_DELIVERY_WINDOW_MINUTES,
)
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.app_installation import GitHubApp, app_get_page, configured_app
from devops_cli.github.repo_ref import RepoRef
from devops_cli.telemetry.metrics import GLOBAL_METRICS

logger = logging.getLogger(__name__)

_API_ORIGIN = httpx2.URL(CONST_URL_GITHUB_API_BASE).origin


class HookDelivery(BaseModel):
    """One delivery of the App webhook, as `GET /app/hook/deliveries` lists it."""

    id: int
    delivered_at: datetime
    status_code: int


class _DeliveryRepository(BaseModel):
    full_name: str | None = None


class _DeliveryPayload(BaseModel):
    repository: _DeliveryRepository | None = None


class _DeliveryRequest(BaseModel):
    payload: _DeliveryPayload = Field(default_factory=_DeliveryPayload)


class _DeliveryDetail(BaseModel):
    request: _DeliveryRequest = Field(default_factory=_DeliveryRequest)


_DELIVERIES: TypeAdapter[list[HookDelivery]] = TypeAdapter(list[HookDelivery])

_set_codes: dict[str, set[str]] = {}
_read_at: dict[str, datetime] = {}


def reset_set_codes() -> None:
    """Forget the codes set and the time of each read, as a new process has made no read."""
    _set_codes.clear()
    _read_at.clear()


def _next_endpoint(next_url: str | None, repo: RepoRef) -> str | None:
    """Relative endpoint of `next_url`, or None on the last page; rejects other origins."""
    if next_url is None:
        return None
    url = httpx2.URL(next_url)
    if url.origin != _API_ORIGIN:
        raise GitHubOperationError(
            f"GitHub linked the next page of the deliveries of {repo.display} to another origin.",
            operation="gh_api",
            details={"repo": repo.display, "origin": str(url.origin)},
        )
    return url.raw_path.decode().lstrip("/")


def _service_app(owner: str | None = None) -> GitHubApp:
    """Configured Service App with private key from environment or keyring."""
    from dataclasses import replace

    from devops_cli.config.settings import get_service_github_app_private_key, load_settings

    app = configured_app(owner=owner)
    if app.private_key:
        return app
    return replace(app, private_key=get_service_github_app_private_key(load_settings()) or "")


def _pages(app: GitHubApp, repo: RepoRef) -> Iterator[list[HookDelivery]]:
    """Pages of App webhook deliveries, newest first, up to the configured page cap."""
    endpoint: str | None = f"app/hook/deliveries?per_page={DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE}"
    for _ in range(DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES):
        if endpoint is None:
            return
        data, next_url = app_get_page(app, f"/{endpoint}")
        yield _DELIVERIES.validate_python(data)
        endpoint = _next_endpoint(next_url, repo)
    if endpoint is not None:
        logger.warning(
            "The read of the failed deliveries of %s stopped after %d pages: older "
            "failed deliveries are not counted.",
            repo.display,
            DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES,
        )


def _delivery_belongs_to(app: GitHubApp, delivery_id: int, repo: RepoRef) -> bool:
    """Whether `GET /app/hook/deliveries/{delivery_id}` belongs to `repo`."""
    raw: Any
    raw, _ = app_get_page(app, f"/app/hook/deliveries/{delivery_id}")
    detail = _DeliveryDetail.model_validate(raw)
    owner_repo = detail.request.payload.repository
    return owner_repo is not None and owner_repo.full_name == repo.display


def read_delivery_failures(repo: RepoRef, since: datetime) -> Counter[str]:
    """Failed App deliveries belonging to `repo` at `since` or later, keyed by HTTP status."""
    app = _service_app(repo.display.partition("/")[0])
    failed: Counter[str] = Counter()
    for page in _pages(app, repo):
        for delivery in page:
            if delivery.delivered_at < since:
                return failed
            if not HTTPStatus.OK <= delivery.status_code < HTTPStatus.MULTIPLE_CHOICES:
                if _delivery_belongs_to(app, delivery.id, repo):
                    failed[str(delivery.status_code)] += 1
    return failed


def report_delivery_failures(repo: str, now: datetime) -> Counter[str]:
    """Read failed App deliveries of `repo` since the last good read (or window), update gauges."""
    ref = RepoRef(repo)
    since = now - timedelta(minutes=DEFAULT_SERVICE_HOOK_DELIVERY_WINDOW_MINUTES)
    last = _read_at.get(ref.key)
    failed = read_delivery_failures(ref, since if last is None else min(since, last))
    gone = _set_codes.get(ref.key, set()) - failed.keys()
    for code in sorted(gone):
        _set_gauge(ref, code, 0.0)
    for code, count in sorted(failed.items()):
        _set_gauge(ref, code, float(count))
    _set_codes[ref.key] = set(failed)
    _read_at[ref.key] = now
    return failed


def _set_gauge(repo: RepoRef, code: str, value: float) -> None:
    GLOBAL_METRICS.set_gauge(
        CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES,
        value,
        labels={"repo": repo.key, "code": code},
    )


__all__ = [
    "HookDelivery",
    "read_delivery_failures",
    "report_delivery_failures",
    "reset_set_codes",
]
