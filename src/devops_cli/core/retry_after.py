"""Parse RFC 9110 Retry-After header values with urllib3."""

from __future__ import annotations

__all__ = ["parse_retry_after"]


def parse_retry_after(value: str | None) -> float | None:
    """Return the Retry-After delay in seconds, or ``None`` if absent or invalid."""
    if value is None:
        return None
    from urllib3.exceptions import InvalidHeader
    from urllib3.util import Retry

    try:
        seconds = Retry().parse_retry_after(value)
    except InvalidHeader, ValueError, OverflowError:
        return None
    return max(0.0, float(seconds))
