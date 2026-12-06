"""Tests for `parse_retry_after` in `devops_cli.core.retry_after`."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from devops_cli.core.retry_after import parse_retry_after
from tests.support.fakes.clock import ClockFake


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("not-a-number", None),
        ("0", 0.0),
        ("15", 15.0),
        (" 15 ", 15.0),
        ("86400", 21600.0),
        ("1.5", None),
        ("-1", None),
        ("inf", None),
        ("nan", None),
        ("1e400", None),
        ("9" * 5000, None),
        ("Wed, 21 Oct 2015 07:28:00 GMT", 0.0),
        ("Wed, 21 Oct 99999 07:28:00 GMT", None),
    ],
)
def test_parse_retry_after(header: str | None, expected: float | None) -> None:
    """`parse_retry_after` accepts RFC 9110 delay-seconds and HTTP-dates, and ignores noise."""
    assert parse_retry_after(header) == expected


def test_parse_retry_after_future_http_date(clock: ClockFake) -> None:
    """A future HTTP-date returns the seconds until that time on the clock seam."""
    clock.move_to(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))

    assert parse_retry_after("Mon, 01 Jun 2026 12:00:30 GMT") == 30.0
