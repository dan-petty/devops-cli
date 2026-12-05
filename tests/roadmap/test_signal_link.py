"""Tests for `devops_cli.roadmap.signal_link` (#5175)."""

from __future__ import annotations

import pytest

from devops_cli.roadmap.signal_link import (
    SignalLink,
    SignallinkError,
    format_signal_link,
    parse_signal_links,
)
from devops_cli.roadmap.steps.grade_check import (
    classes_digest,
    format_grade_marker,
    grade_issue_key,
)


def test_signal_link_round_trip_and_job_grade_marker() -> None:
    """Valid `devops-signal` blocks round-trip cleanly and `devops-job-grade` reads as `job_grade`."""
    link = SignalLink(
        kind="release_regression",
        value=0.6,
        job="stage",
        item=5175,
        version="0.295.0",
        at="2026-12-05T12:00:00Z",
        source="version_compare",
    )
    rendered = format_signal_link(link)
    parsed = parse_signal_links(f"Some summary text.\n\n{rendered}\n")
    assert parsed == (link,)

    grade_comment = format_grade_marker(
        job="stage",
        repo="octo/repo",
        key_hash=grade_issue_key("octo/repo", "stage"),
        grade="80",
        classes_hash=classes_digest(()),
    )
    parsed_grade = parse_signal_links(grade_comment)
    assert len(parsed_grade) == 1
    assert parsed_grade[0].kind == "job_grade"
    assert parsed_grade[0].job == "stage"
    assert parsed_grade[0].value == 80


@pytest.mark.parametrize(
    "bad_comment",
    [
        '<!-- devops-signal {"kind": "drop", "value": "0.60"} -->',
        '<!-- devops-signal {"kind": "drop", "value": true, "extra_field": 1} -->',
        "<!-- devops-signal {\n" + "\n".join(f'  "k{i}": {i},' for i in range(21)) + "\n} -->",
    ],
)
def test_signal_link_rejects_string_value_unknown_field_or_over_20_lines(bad_comment: str) -> None:
    """Invalid signal blocks raise `SignallinkError`."""
    with pytest.raises(SignallinkError, match="devops-signal"):
        parse_signal_links(bad_comment)


def test_signal_link_ignores_fenced_examples() -> None:
    """Fenced code examples containing `devops-signal` do not parse as real links."""
    body = '```markdown\n<!-- devops-signal {"kind": "drop", "value": "bad"} -->\n```\n'
    assert parse_signal_links(body) == ()
