"""Tests for `devops-study` parsing and formatting in `devops_cli.roadmap.signal_link` (#5222)."""

from __future__ import annotations

import pytest

from devops_cli.roadmap.signal_link import (
    StudyLine,
    StudyLineError,
    format_study_link,
    parse_study_links,
)


def test_valid_study_line_gives_four_fields() -> None:
    """Line 3 with a valid `devops-study` comment yields its four typed fields."""
    body = (
        "Summary paragraph.\n"
        "\n"
        '<!-- devops-study: {"v":1,"date":"2026-11-12","topic":"snapshot reader",'
        '"decision":"hidden line"} -->\n'
    )

    assert parse_study_links(body) == (
        StudyLine(
            v=1,
            date="2026-11-12",
            topic="snapshot reader",
            decision="hidden line",
        ),
    )


@pytest.mark.parametrize(
    "bad_line",
    [
        '<!-- devops-study: {"v":1,"date":"2026-11-12","topic":"a","decision":"b","owner":"x"} -->',
        '<!-- devops-study: {"v":1,"date":"2026-11-12","topic":123,"decision":"b"} -->',
        '<!-- devops-study: {"v":1,"date":"12-11-2026","topic":"a","decision":"b"} -->',
        '<!-- devops-study: {"v":true,"date":"2026-11-12","topic":"a","decision":"b"} -->',
        '<!-- devops-study: {"v":2,"date":"2026-11-12","topic":"a","decision":"b"} -->',
        '<!-- devops-study: {"v":1,"date":"2026-02-30","topic":"a","decision":"b"} -->',
        '<!-- devops-study: {"v":1,"date":"2026-11-12","topic":"  ","decision":"b"} -->',
        '<!-- devops-study: {"v":1,"date":"2026-11-12","topic":"a"} -->',
        "<!-- devops-study: {not json} -->",
        '<!-- devops-study: ["not-an-object"] -->',
    ],
    ids=[
        "unknown-field",
        "integer-topic",
        "bad-date-order",
        "bool-version",
        "unsupported-version",
        "invalid-calendar-date",
        "blank-topic",
        "missing-decision",
        "malformed-json",
        "non-object-json",
    ],
)
def test_invalid_study_line_refused_with_line_number(bad_line: str) -> None:
    """Any invalid `devops-study` comment on line 7 raises `StudyLineError` naming line 7."""
    prefix = "Heading\n\nBody text.\n\nMore.\n\n"
    assert prefix.count("\n") == 6
    body = f"{prefix}{bad_line}\n"

    with pytest.raises(StudyLineError, match=r"(?i)line 7"):
        parse_study_links(body)


def test_study_line_over_line_limit_is_refused_with_line_number() -> None:
    """A `devops-study` block exceeding the max line count fails with its starting line."""
    block = "<!-- devops-study: {\n" + "\n".join(f'  "k{i}": {i},' for i in range(21)) + "\n} -->"
    body = f"Line 1\nLine 2\n{block}\n"

    with pytest.raises(StudyLineError, match=r"(?i)line 3"):
        parse_study_links(body)


def test_study_line_round_trip_and_ignores_fenced_blocks() -> None:
    """Formatting and parsing a `StudyLine` round-trips cleanly and skips fenced code."""
    study = StudyLine(
        v=1,
        date="2026-11-12",
        topic="snapshot reader",
        decision="hidden line",
    )
    rendered = format_study_link(study)
    fenced = '```markdown\n<!-- devops-study: {"v":1,"date":"12-11-2026"} -->\n```\n'
    body = f"{fenced}\n{rendered}\n"

    assert rendered == (
        '<!-- devops-study: {"v":1,"date":"2026-11-12","topic":"snapshot reader",'
        '"decision":"hidden line"} -->'
    )
    assert parse_study_links(body) == (study,)
