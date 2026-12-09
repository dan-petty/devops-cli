"""Tests of `devops_cli.core.timestamps`, the one parse of an ISO-8601 text into a UTC datetime."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from devops_cli.core.timestamps import parse_iso_utc


@pytest.mark.parametrize(
    "text",
    [
        "2026-12-09T10:00:00",
        "2026-12-09T10:00:00Z",
        "2026-12-09T10:00:00+00:00",
        "2026-12-09T12:00:00+02:00",
    ],
)
def test_parse_iso_utc_gives_the_same_aware_utc_instant_for_each_form(text: str) -> None:
    parsed = parse_iso_utc(text)
    assert (parsed, parsed.utcoffset()) == (datetime(2026, 12, 9, 10, tzinfo=UTC), timedelta(0))


def test_parse_iso_utc_subtracts_a_naive_and_an_aware_text_without_a_type_error() -> None:
    delta = parse_iso_utc("2026-12-09T10:00:30") - parse_iso_utc("2026-12-09T12:00:00+02:00")
    assert delta.total_seconds() == 30.0


def test_parse_iso_utc_converts_an_offset_to_utc() -> None:
    parsed = parse_iso_utc("2026-12-09T10:00:00-05:00")
    assert parsed == datetime(2026, 12, 9, 15, tzinfo=UTC)


def test_parse_iso_utc_raises_value_error_for_a_text_that_is_no_timestamp() -> None:
    with pytest.raises(ValueError, match="Invalid isoformat string"):
        parse_iso_utc("not a time")
