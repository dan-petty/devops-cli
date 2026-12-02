"""App webhook failed delivery redelivery via `GitHubSession.rest` and App JWT (#4560)."""

from __future__ import annotations

import logging
import os
import tempfile
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Final, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_WEBHOOK_UNRESOLVED_DELIVERIES,
)
from devops_cli.config.defaults import (
    DEFAULT_SERVICE_HOOK_DELIVERY_MAX_AGE_DAYS,
    DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE,
    DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS,
    DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS_PER_GUID,
    DEFAULT_SERVICE_HOOK_REDELIVER_MAX_PAGES,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import (
    GitHubNotFoundError,
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnauthenticatedError,
)
from devops_cli.github.app_installation import GitHubApp, app_jwt
from devops_cli.github.onboard.service_rows import configured_service_app
from devops_cli.github.session import GitHubSession, get_github_session
from devops_cli.telemetry.metrics import GLOBAL_METRICS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

logger = logging.getLogger(__name__)


class AppDelivery(BaseModel):
    """One App webhook delivery entry returned by `GET /app/hook/deliveries`."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    id: int
    guid: str
    delivered_at: datetime
    status_code: int

    @property
    def succeeded(self) -> bool:
        """Whether GitHub recorded a 2xx acceptance status code for this delivery."""
        return 200 <= self.status_code < 300


class PendingDelivery(BaseModel):
    """Newest failed delivery attempt kept per `guid` across cursor advances.

    `last_attempt_at` is when the row last asked for a redelivery. `accepted` is true after a 2xx
    answer, until GitHub lists a newer delivery of the guid, which replaces the entry (#7920).
    `attempts` counts the redelivery requests of the guid, across the newer failed deliveries of
    that guid, and `first_failed_at` is the time of its first failed delivery, which the 3-day age
    limit counts from (#8033).
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    id: int
    delivered_at: datetime
    status_code: int
    last_attempt_at: datetime | None = None
    accepted: bool = False
    attempts: int = 0
    first_failed_at: datetime | None = None


class RedeliverLedger(BaseModel):
    """Persisted `redeliver.json` ledger storing the newest seen delivery id and pending guids.

    A backlog scan that the page cap stops leaves `page_cursor` (the URL of the next page),
    `scan_newest` (the newest delivery id on the first page of the scan) and `resolved` (the newest
    success time of each guid that the scan read). The next round continues from `page_cursor`,
    and the scan sets `cursor` to `scan_newest` only when it ends (#7920).
    """

    model_config = ConfigDict(extra="ignore")

    cursor: int | None = None
    pending: dict[str, PendingDelivery] = Field(default_factory=dict)
    page_cursor: str | None = None
    scan_newest: int | None = None
    resolved: dict[str, datetime] = Field(default_factory=dict)


class _Backlog(NamedTuple):
    """What one round read of the delivery list."""

    deliveries: list[AppDelivery]
    next_url: str | None
    newest_id: int | None


_DELIVERY_LIST_ADAPTER: Final[TypeAdapter[list[AppDelivery]]] = TypeAdapter(list[AppDelivery])


def _is_not_found(error: GitHubOperationError) -> bool:
    return isinstance(error, GitHubNotFoundError) or error.details.get("status") == 404


def _set_unresolved_gauge(count: int) -> None:
    GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_WEBHOOK_UNRESOLVED_DELIVERIES, float(count))


def _load_ledger(path: Path) -> RedeliverLedger:
    if not path.is_file():
        return RedeliverLedger()
    try:
        return RedeliverLedger.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError, ValueError) as exc:
        logger.warning("Resetting unreadable redeliver ledger %s: %s", path, exc)
        return RedeliverLedger()


def _save_ledger(path: Path, ledger: RedeliverLedger) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = ledger.model_dump_json(indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _unseen_before_cursor(
    deliveries: Iterable[AppDelivery], cursor: int | None, cutoff: datetime
) -> list[AppDelivery]:
    """Return the deliveries of GitHub's newest-first page that come before the scan ends: it
    ends at an entry at or below `cursor` and at an entry older than `cutoff`."""
    unseen: list[AppDelivery] = []
    for entry in deliveries:
        if (cursor is not None and entry.id <= cursor) or entry.delivered_at < cutoff:
            break
        unseen.append(entry)
    return unseen


def _newest_per_guid(entries: Iterable[AppDelivery]) -> dict[str, AppDelivery]:
    """Group unseen deliveries by `guid`, keeping each identity's newest attempt."""
    newest: dict[str, AppDelivery] = {}
    for entry in entries:
        current = newest.get(entry.guid)
        if current is None or (entry.delivered_at, entry.id) > (current.delivered_at, current.id):
            newest[entry.guid] = entry
    return newest


def _first_failed_at(entry: PendingDelivery) -> datetime:
    """The time of the first failed delivery of the entry's guid: the entry's own first failed
    time, or its delivery time when a ledger of an earlier release holds none (#8033)."""
    return entry.first_failed_at or entry.delivered_at


def _merge_pending(
    existing: dict[str, PendingDelivery],
    updates: dict[str, AppDelivery],
    *,
    cutoff: datetime,
    resolved: dict[str, datetime],
) -> dict[str, PendingDelivery]:
    """Apply the per-guid outcomes of a scan to pending state and prune entries whose first failed
    delivery is past the 3-day age limit. `resolved` holds the newest success time of each guid
    that the scan read, and this function updates it. A success clears a pending entry only when it
    is newer than the entry. A failure that is not later than the success of its guid stays out, so
    an older failure on a deeper page does not revive a guid that a newer success resolved (#7920).
    A newer failed delivery of a guid keeps its attempt count and its first failed time (#8033)."""
    merged = {guid: entry for guid, entry in existing.items() if _first_failed_at(entry) >= cutoff}
    for guid, delivery in updates.items():
        if delivery.succeeded:
            resolved[guid] = max(resolved.get(guid, delivery.delivered_at), delivery.delivered_at)
            prior = merged.get(guid)
            if prior is not None and delivery.delivered_at > prior.delivered_at:
                del merged[guid]
            continue
        prior = merged.get(guid)
        first_failed_at = delivery.delivered_at if prior is None else _first_failed_at(prior)
        if first_failed_at < cutoff:
            merged.pop(guid, None)
            continue
        if guid in resolved and delivery.delivered_at <= resolved[guid]:
            continue
        if prior is None or (delivery.delivered_at, delivery.id) > (prior.delivered_at, prior.id):
            merged[guid] = PendingDelivery(
                id=delivery.id,
                delivered_at=delivery.delivered_at,
                status_code=delivery.status_code,
                attempts=0 if prior is None else prior.attempts,
                first_failed_at=first_failed_at,
            )
    for guid in [guid for guid, seen_at in resolved.items() if seen_at < cutoff]:
        del resolved[guid]
    return merged


def _read_backlog(
    session: GitHubSession,
    start_url: str,
    *,
    cursor: int | None,
    cutoff: datetime,
    token: Callable[[], str],
) -> _Backlog:
    """Read the delivery list page by page from `start_url`, at most
    `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_PAGES` pages. The scan ends at an entry at or below
    `cursor`, at an entry older than `cutoff`, or at the last page. When the page cap stops it,
    the result holds the URL of the next page. `newest_id` is the newest id of the first page
    that this call read (#7920)."""
    url = start_url
    unseen: list[AppDelivery] = []
    newest_id: int | None = None
    for number in range(1, DEFAULT_SERVICE_HOOK_REDELIVER_MAX_PAGES + 1):
        raw, next_url = session.listing_page(url, token=token)
        page = _DELIVERY_LIST_ADAPTER.validate_python(raw or [])
        if number == 1:
            newest_id = max((entry.id for entry in page), default=None)
        recent = _unseen_before_cursor(page, cursor, cutoff)
        unseen.extend(recent)
        if len(recent) < len(page) or next_url is None:
            return _Backlog(unseen, None, newest_id)
        url = next_url
    return _Backlog(unseen, url, newest_id)


def _read_backlog_or_reset_cursor(
    session: GitHubSession,
    ledger: RedeliverLedger,
    ledger_path: Path,
    *,
    list_path: str,
    cutoff: datetime,
    token: Callable[[], str],
) -> _Backlog:
    """Read the delivery list from the stored page cursor of the ledger, or from `list_path` when
    the ledger holds none. When GitHub answers 404 for the stored cursor, clear `page_cursor` and
    `scan_newest`, save the ledger, and read the list again from the delivery cursor, so the next
    round sends its first list request with no cursor. A 404 that comes with no stored page cursor
    is raised (#8033)."""
    try:
        return _read_backlog(
            session,
            ledger.page_cursor or list_path,
            cursor=ledger.cursor,
            cutoff=cutoff,
            token=token,
        )
    except GitHubOperationError as error:
        if ledger.page_cursor is None or not _is_not_found(error):
            raise
        logger.warning("Resetting refused redeliver page cursor %s: %s", ledger.page_cursor, error)
        ledger.page_cursor = None
        ledger.scan_newest = None
        _save_ledger(ledger_path, ledger)
        return _read_backlog(session, list_path, cursor=ledger.cursor, cutoff=cutoff, token=token)


def _next_ledger(
    ledger: RedeliverLedger,
    pending: dict[str, PendingDelivery],
    resolved: dict[str, datetime],
    backlog: _Backlog,
) -> RedeliverLedger:
    """The ledger after a round: a scan that the page cap stopped keeps its page cursor, its
    newest id and its success record, and keeps the delivery cursor. A scan that ended moves the
    delivery cursor to the newest id of its first page and clears the others (#7920)."""
    scan_newest = ledger.scan_newest if ledger.page_cursor else backlog.newest_id
    if backlog.next_url is not None:
        return RedeliverLedger(
            cursor=ledger.cursor,
            pending=pending,
            page_cursor=backlog.next_url,
            scan_newest=scan_newest,
            resolved=resolved,
        )
    cursor = ledger.cursor
    if scan_newest is not None:
        cursor = scan_newest if cursor is None else max(cursor, scan_newest)
    return RedeliverLedger(cursor=cursor, pending=pending)


def _attempt_order(
    pending: dict[str, PendingDelivery], *, now: datetime
) -> list[tuple[str, PendingDelivery]]:
    """Return the entries that need an attempt: no accepted ones and none at
    `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS_PER_GUID` attempts, the least recently attempted
    first (never attempted ones before all), then the oldest delivery id (#7920, #8033)."""
    waiting = [
        (guid, entry)
        for guid, entry in pending.items()
        if not entry.accepted
        and entry.attempts < DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS_PER_GUID
    ]
    return sorted(
        waiting,
        key=lambda item: (
            (item[1].last_attempt_at is not None, item[1].last_attempt_at or now) + (item[1].id,)
        ),
    )


def _request_attempts(
    session: GitHubSession,
    ledger: RedeliverLedger,
    ledger_path: Path,
    *,
    now: datetime,
    token: Callable[[], str],
) -> None:
    """Ask for one redelivery of at most `DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS` entries of
    the ledger, in the order of `_attempt_order`. The ledger is saved after each answered attempt,
    so a later rate limit repeats none of them. A refused identity or a rate limit ends the round
    at once. Another refused attempt does not end the others: each one is logged, and the first is
    raised after the last attempt. Each answered attempt counts one attempt of its guid, and the
    count goes on across the newer failed deliveries of that guid (#7925, #7920, #8033)."""
    refused: list[GitHubOperationError] = []
    order = _attempt_order(ledger.pending, now=now)
    for guid, entry in order[:DEFAULT_SERVICE_HOOK_REDELIVER_MAX_ATTEMPTS]:
        path = f"/app/hook/deliveries/{entry.id}/attempts"
        accepted = False
        try:
            session.rest("POST", path, token=token)
            accepted = True
        except GitHubUnauthenticatedError, GitHubRateLimitError:
            raise
        except GitHubOperationError as error:
            logger.warning("No redelivery of App delivery %d: %s", entry.id, error)
            refused.append(error)
        ledger.pending[guid] = entry.model_copy(
            update={
                "last_attempt_at": now,
                "accepted": accepted,
                "attempts": entry.attempts + 1,
            }
        )
        _save_ledger(ledger_path, ledger)
    if refused:
        raise refused[0]


def redeliver_failed_deliveries(
    *,
    ledger_path: Path,
    now: datetime,
    session: GitHubSession | None = None,
    app: GitHubApp | None = None,
) -> int:
    """List recent App hook deliveries since cursor, redeliver unresolved guids within 3 days,
    persist `redeliver.json`, and update `devops_cli_service_webhook_unresolved_deliveries` (#4560).
    """
    resolved_app = app or configured_service_app(load_settings())
    if resolved_app is None:
        _set_unresolved_gauge(0)
        return 0

    # A wait for the request budget or a rate limit can outlast a JWT, so each attempt signs one.
    jwt = partial(app_jwt, resolved_app)
    gh_session = session or get_github_session()
    ledger = _load_ledger(ledger_path)
    cutoff = now - timedelta(days=DEFAULT_SERVICE_HOOK_DELIVERY_MAX_AGE_DAYS)
    list_path = f"/app/hook/deliveries?per_page={DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE}"
    try:
        backlog = _read_backlog_or_reset_cursor(
            gh_session,
            ledger,
            ledger_path,
            list_path=list_path,
            cutoff=cutoff,
            token=jwt,
        )
    except GitHubOperationError as error:
        if _is_not_found(error):
            _set_unresolved_gauge(0)
            return 0
        raise

    resolved = dict(ledger.resolved)
    updates = _newest_per_guid(backlog.deliveries)
    pending = _merge_pending(ledger.pending, updates, cutoff=cutoff, resolved=resolved)
    ledger = _next_ledger(ledger, pending, resolved, backlog)
    _save_ledger(ledger_path, ledger)
    _set_unresolved_gauge(len(pending))

    _request_attempts(gh_session, ledger, ledger_path, now=now, token=jwt)
    return len(pending)


__all__ = [
    "AppDelivery",
    "PendingDelivery",
    "RedeliverLedger",
    "redeliver_failed_deliveries",
]
