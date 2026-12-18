"""App webhook deliveries that got no 2xx answer, as GitHub records them (#5017, #4417, #4118)."""

from __future__ import annotations

import logging
import threading
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from http import HTTPStatus

import httpx2
from cachetools import TTLCache
from pydantic import BaseModel, TypeAdapter

from devops_cli.config.constants import (
    CONST_SERVICE_HOOK_DELIVERY_CACHE_SIZE,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES,
    CONST_URL_GITHUB_API_BASE,
)
from devops_cli.config.defaults import (
    DEFAULT_SERVICE_HOOK_DELIVERY_CACHE_MINUTES,
    DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES,
    DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE,
    DEFAULT_SERVICE_HOOK_DELIVERY_WINDOW_MINUTES,
)
from devops_cli.core import clock
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.app_installation import GitHubApp, app_get_page, configured_app
from devops_cli.github.repo_ref import RepoRef
from devops_cli.telemetry.metrics import GLOBAL_METRICS

logger = logging.getLogger(__name__)

_API_ORIGIN = httpx2.URL(CONST_URL_GITHUB_API_BASE).origin


class HookDelivery(BaseModel):
    """One delivery of the App webhook, as `GET /app/hook/deliveries` lists it. `repository_id` is
    the id of the repository of the event, or None for an event that has none, such as `ping`."""

    id: int
    guid: str
    delivered_at: datetime
    status_code: int
    repository_id: int | None = None


_DELIVERIES: TypeAdapter[list[HookDelivery]] = TypeAdapter(list[HookDelivery])


@dataclass(frozen=True)
class _Listing:
    """The deliveries that one read of the App-wide list got, newest first. The list holds each
    delivery from `since` on, so it serves any repository that asks from `since` or later."""

    deliveries: tuple[HookDelivery, ...]
    since: datetime
    read_at: datetime


_set_codes: dict[str, set[str]] = {}
_read_at: dict[str, datetime] = {}
_listings: TTLCache[str, _Listing] = TTLCache(
    maxsize=CONST_SERVICE_HOOK_DELIVERY_CACHE_SIZE,
    ttl=DEFAULT_SERVICE_HOOK_DELIVERY_CACHE_MINUTES * 60,
    timer=lambda: clock.monotonic(),
)
"""The last read of the App-wide delivery list, by the App. The list is the same for each watched
repository, so the repositories of a round share one read (#4118)."""
_listings_lock = threading.Lock()


def reset_set_codes() -> None:
    """Forget the codes set, the time of each read and the held list, as a new process has made no
    read."""
    _set_codes.clear()
    _read_at.clear()
    with _listings_lock:
        _listings.clear()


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


def service_app(owner: str | None = None) -> GitHubApp:
    """Configured Service App with private key from environment or keyring."""
    from dataclasses import replace

    from devops_cli.config.settings import get_service_github_app_private_key, load_settings

    app = configured_app(owner=owner)
    if app.private_key:
        return app
    return replace(app, private_key=get_service_github_app_private_key(load_settings()) or "")


_service_app = service_app


def _read_listing(app: GitHubApp, repo: RepoRef, since: datetime, now: datetime) -> _Listing:
    """Read the pages of the list, newest first, until a delivery precedes `since`, the list ends
    or the configured page cap stops the read. A cut read holds each delivery from its oldest one
    on, so the list serves only a repository that asks from that time on."""
    kept: list[HookDelivery] = []
    endpoint: str | None = f"app/hook/deliveries?per_page={DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE}"
    for _ in range(DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES):
        if endpoint is None:
            break
        data, next_url = app_get_page(app, f"/{endpoint}")
        for delivery in _DELIVERIES.validate_python(data):
            if delivery.delivered_at < since:
                return _Listing(tuple(kept), since, now)
            kept.append(delivery)
        endpoint = _next_endpoint(next_url, repo)
    if endpoint is None:
        return _Listing(tuple(kept), since, now)
    logger.warning(
        "The read of the failed deliveries of %s stopped after %d pages: older "
        "failed deliveries are not counted.",
        repo.display,
        DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES,
    )
    return _Listing(tuple(kept), kept[-1].delivered_at if kept else since, now)


def _listing(app: GitHubApp, repo: RepoRef, since: datetime, now: datetime) -> _Listing:
    """The App-wide list from `since` on: the held read when it reaches back to `since`, else a
    new read (#4118)."""
    key = str(app.app_id)
    with _listings_lock:
        held = _listings.get(key)
    if held is not None and held.since <= since:
        return held
    read = _read_listing(app, repo, since, now)
    with _listings_lock:
        _listings[key] = read
    return read


def _failures_of(listing: _Listing, repo_id: int, since: datetime) -> Counter[str]:
    """Unresolved failed deliveries of the repository `repo_id` at `since` or later, keyed by HTTP
    status. A failure is resolved when a delivery of the same `guid` at a newer position of the
    list got a 2xx answer, as a redelivery does."""
    failed: Counter[str] = Counter()
    resolved: set[str] = set()
    for delivery in listing.deliveries:
        if delivery.delivered_at < since:
            break
        if HTTPStatus.OK <= delivery.status_code < HTTPStatus.MULTIPLE_CHOICES:
            resolved.add(delivery.guid)
        elif delivery.repository_id == repo_id and delivery.guid not in resolved:
            failed[str(delivery.status_code)] += 1
    return failed


def report_delivery_failures(repo: str, now: datetime, repo_id: int) -> Counter[str]:
    """Read failed App deliveries of `repo` since the last good read (or window), update gauges.

    `repo_id` is the id that GitHub gives `repo`: the list names the repository of a delivery by
    that id, so the read sends no request for the detail of a delivery (#4118). The rounds of the
    repositories of one Service share one read of the list for the interval of the row, and a
    repository counts from the time of the read that served it, so a delivery that the shared read
    did not see is counted by the next read.
    """
    ref = RepoRef(repo)
    if repo_id <= 0:
        raise GitHubOperationError(
            f"GitHub gave no id for {ref.display}, so its failed deliveries cannot be told "
            "from those of another repository.",
            operation="gh_api",
            details={"repo": ref.display},
        )
    since = now - timedelta(minutes=DEFAULT_SERVICE_HOOK_DELIVERY_WINDOW_MINUTES)
    last = _read_at.get(ref.key)
    start = since if last is None else min(since, last)
    app = _service_app(ref.display.partition("/")[0])
    listing = _listing(app, ref, start, now)
    failed = _failures_of(listing, repo_id, start)
    gone = _set_codes.get(ref.key, set()) - failed.keys()
    for code in sorted(gone):
        _set_gauge(ref, code, 0.0)
    for code, count in sorted(failed.items()):
        _set_gauge(ref, code, float(count))
    _set_codes[ref.key] = set(failed)
    _read_at[ref.key] = listing.read_at
    return failed


def _set_gauge(repo: RepoRef, code: str, value: float) -> None:
    GLOBAL_METRICS.set_gauge(
        CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES,
        value,
        labels={"repo": repo.key, "code": code},
    )


__all__ = [
    "HookDelivery",
    "report_delivery_failures",
    "reset_set_codes",
]
