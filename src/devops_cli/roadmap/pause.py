"""Maintenance window pause/resume state stored in `valkey-roadmap` (#7454)."""

from __future__ import annotations

import math
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from devops_cli.config.constants import CONST_ROADMAP_PAUSE_KEY
from devops_cli.exceptions import RoadmapRunError, SharedStateUnavailableError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import MESSAGES
from devops_cli.valkey.cache import roadmap_state_tier

if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier

_SERVICE_POLL_STATE = threading.local()


def format_utc_iso(at: datetime) -> str:
    """Format an aware timestamp in canonical UTC ISO-8601 (`Z`) form."""
    return at.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_pause_until(raw: str, *, now: datetime | None = None) -> tuple[datetime, int]:
    """Parse an ISO-8601 `--until` timestamp in UTC and compute positive TTL seconds."""
    text = raw.strip()
    if not text:
        raise ValidationError("--until must be a non-empty ISO-8601 UTC timestamp.")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(
            f"Invalid --until timestamp {raw!r}. Use ISO-8601 UTC, e.g. '2026-11-27T18:00:00Z'."
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    else:
        parsed = parsed.astimezone(UTC)

    current = (now or datetime.now(UTC)).astimezone(UTC)
    remaining = (parsed - current).total_seconds()
    if remaining <= 0:
        raise ValidationError("--until must name a time in the future.")
    return parsed, max(1, math.ceil(remaining))


def _require_tier(tier: ValkeyCacheTier | None) -> ValkeyCacheTier:
    active = tier if tier is not None else roadmap_state_tier()
    if active is None:
        raise RoadmapRunError(
            "Shared Valkey state (`roadmap.state`) is not configured or unreachable."
        )
    return active


def pause_service(
    until_raw: str,
    *,
    now: datetime | None = None,
    tier: ValkeyCacheTier | None = None,
) -> datetime:
    """Write `roadmap:pause` with the UTC end time and a TTL expiring at `--until`."""
    until, ttl_seconds = parse_pause_until(until_raw, now=now)
    active = _require_tier(tier)
    if not active.set(CONST_ROADMAP_PAUSE_KEY, format_utc_iso(until), ex=ttl_seconds):
        raise RoadmapRunError("Failed to write maintenance pause state to Valkey.")
    return until


def resume_service(*, tier: ValkeyCacheTier | None = None) -> bool:
    """Delete `roadmap:pause` from the shared Valkey state; return True if a pause existed."""
    active = _require_tier(tier)
    removed = active.unlink(CONST_ROADMAP_PAUSE_KEY)
    if removed is None:
        raise RoadmapRunError("Failed to clear maintenance pause state in Valkey.")
    return removed > 0


def _pause_end_time(raw: str | None, *, now: datetime | None) -> datetime | None:
    """The UTC end time of the pause value `raw`, or None when it is absent, unreadable or past."""
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.strip())
    except ValueError:
        return None
    until = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    current = (now or datetime.now(UTC)).astimezone(UTC)
    if until <= current:
        return None
    return until


def read_maintenance_pause(
    *,
    now: datetime | None = None,
    tier: ValkeyCacheTier | None = None,
) -> datetime | None:
    """Return the active maintenance pause UTC end time, or None when unset or expired."""
    active = tier if tier is not None else roadmap_state_tier()
    if active is None:
        return None
    return _pause_end_time(active.get(CONST_ROADMAP_PAUSE_KEY), now=now)


def read_pause_for_scheduled_run(
    *,
    now: datetime | None = None,
    tier: ValkeyCacheTier | None = None,
) -> datetime | None:
    """The maintenance pause UTC end time for a run that a schedule starts, or None when the key
    is absent or its end time has passed (#8979).

    The pause is a coordination key, so a process with no `roadmap.state` tier or a store that
    gives no reply raises `SharedStateUnavailableError` (exit 75) instead of running the work
    (ADR 0047). `get_with_ttl()` tells a missing key, which gives `(None, -2)`, from a failed read.
    """
    active = tier if tier is not None else roadmap_state_tier()
    if active is None:
        raise SharedStateUnavailableError(MESSAGES.serve.shared_state_unconfigured)
    held = active.get_with_ttl(CONST_ROADMAP_PAUSE_KEY)
    if held is None:
        raise SharedStateUnavailableError(MESSAGES.serve.pause_unread)
    raw, _ttl_millis = held
    return _pause_end_time(raw, now=now)


@contextmanager
def service_poll_context(
    *,
    active: bool = True,
    now_fn: Callable[[], datetime] | None = None,
) -> Iterator[None]:
    """Mark the current worker thread as executing a Service poll round."""
    prev_active = getattr(_SERVICE_POLL_STATE, "active", False)
    prev_now = getattr(_SERVICE_POLL_STATE, "now_fn", None)
    _SERVICE_POLL_STATE.active = active
    _SERVICE_POLL_STATE.now_fn = now_fn
    try:
        yield
    finally:
        _SERVICE_POLL_STATE.active = prev_active
        _SERVICE_POLL_STATE.now_fn = prev_now


def is_service_poll_paused(*, tier: ValkeyCacheTier | None = None) -> bool:
    """Whether the current thread is in a Service poll round while a maintenance pause is active."""
    if not getattr(_SERVICE_POLL_STATE, "active", False):
        return False
    now_fn: Callable[[], datetime] | None = getattr(_SERVICE_POLL_STATE, "now_fn", None)
    current = now_fn() if now_fn is not None else datetime.now(UTC)
    return read_maintenance_pause(now=current, tier=tier) is not None


__all__ = [
    "format_utc_iso",
    "is_service_poll_paused",
    "parse_pause_until",
    "pause_service",
    "read_maintenance_pause",
    "read_pause_for_scheduled_run",
    "resume_service",
    "service_poll_context",
]
