"""App webhook failed delivery redelivery via `GitHubSession.rest` and App JWT (#4560)."""

from __future__ import annotations

import logging
import os
import tempfile
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_WEBHOOK_UNRESOLVED_DELIVERIES,
)
from devops_cli.config.defaults import (
    DEFAULT_SERVICE_HOOK_DELIVERY_MAX_AGE_DAYS,
    DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE,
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
    """Newest failed delivery attempt kept per `guid` across cursor advances."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    id: int
    delivered_at: datetime
    status_code: int


class RedeliverLedger(BaseModel):
    """Persisted `redeliver.json` ledger storing the newest seen delivery id and pending guids."""

    model_config = ConfigDict(extra="ignore")

    cursor: int | None = None
    pending: dict[str, PendingDelivery] = Field(default_factory=dict)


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
    deliveries: Iterable[AppDelivery], cursor: int | None
) -> list[AppDelivery]:
    """Return deliveries from GitHub's newest-first page that follow `cursor`."""
    unseen: list[AppDelivery] = []
    for entry in deliveries:
        if cursor is not None and entry.id == cursor:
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


def _merge_pending(
    existing: dict[str, PendingDelivery],
    updates: dict[str, AppDelivery],
    *,
    cutoff: datetime,
) -> dict[str, PendingDelivery]:
    """Apply unseen per-guid outcomes to pending state and prune entries past the 3-day age limit."""
    merged = {guid: entry for guid, entry in existing.items() if entry.delivered_at >= cutoff}
    for guid, delivery in updates.items():
        if delivery.succeeded:
            merged.pop(guid, None)
            continue
        if delivery.delivered_at < cutoff:
            merged.pop(guid, None)
            continue
        prior = merged.get(guid)
        if prior is None or (delivery.delivered_at, delivery.id) > (prior.delivered_at, prior.id):
            merged[guid] = PendingDelivery(
                id=delivery.id,
                delivered_at=delivery.delivered_at,
                status_code=delivery.status_code,
            )
    return merged


def _request_attempts(
    session: GitHubSession, pending: Iterable[PendingDelivery], *, token: Callable[[], str]
) -> None:
    """Ask for one redelivery of each entry of `pending`, oldest first. A refused identity or a
    rate limit ends the round at once. Another refused attempt does not end the others: each one
    is logged, and the first is raised after the last attempt (#7925)."""
    refused: list[GitHubOperationError] = []
    for entry in sorted(pending, key=lambda item: item.id):
        path = f"/app/hook/deliveries/{entry.id}/attempts"
        try:
            session.rest("POST", path, token=token)
        except GitHubUnauthenticatedError, GitHubRateLimitError:
            raise
        except GitHubOperationError as error:
            logger.warning("No redelivery of App delivery %d: %s", entry.id, error)
            refused.append(error)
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
    list_path = f"/app/hook/deliveries?per_page={DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE}"
    try:
        raw: Any = gh_session.rest("GET", list_path, token=jwt)
    except GitHubOperationError as error:
        if _is_not_found(error):
            _set_unresolved_gauge(0)
            return 0
        raise

    deliveries = _DELIVERY_LIST_ADAPTER.validate_python(raw or [])
    ledger = _load_ledger(ledger_path)
    cutoff = now - timedelta(days=DEFAULT_SERVICE_HOOK_DELIVERY_MAX_AGE_DAYS)
    unseen = _unseen_before_cursor(deliveries, ledger.cursor)
    updates = _newest_per_guid(unseen)
    pending = _merge_pending(ledger.pending, updates, cutoff=cutoff)
    next_cursor = max((d.id for d in deliveries), default=ledger.cursor)
    if ledger.cursor is not None and next_cursor is not None:
        next_cursor = max(ledger.cursor, next_cursor)

    _save_ledger(ledger_path, RedeliverLedger(cursor=next_cursor, pending=pending))
    _set_unresolved_gauge(len(pending))

    _request_attempts(gh_session, pending.values(), token=jwt)
    return len(pending)


__all__ = [
    "AppDelivery",
    "PendingDelivery",
    "RedeliverLedger",
    "redeliver_failed_deliveries",
]
