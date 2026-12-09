"""One parse of an ISO-8601 text into a UTC datetime (#9233)."""

from __future__ import annotations

from datetime import UTC, datetime


def parse_iso_utc(text: str) -> datetime:
    """Parse `text` as an ISO-8601 timestamp and return it as an aware UTC datetime.

    A text with no offset counts as UTC. The result has a `tzinfo`, so two results subtract
    without a `TypeError` for a mix of naive and aware texts. `datetime.fromisoformat` raises
    `ValueError` for a text that is no timestamp.
    """
    parsed = datetime.fromisoformat(text)
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
