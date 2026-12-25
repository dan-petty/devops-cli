"""Tests for `devops_cli.roadmap.signal_link` (#5175)."""

from __future__ import annotations

import pytest

from devops_cli.roadmap.signal_link import (
    SignalLink,
    SignallinkError,
    format_signal_link,
    parse_signal_links,
    scan_signal_links,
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
        trigger="drop",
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


def test_signal_link_widened_key_fields_without_value_and_tolerant_scan() -> None:
    """Signal links parse key fields without `value`, and invalid lines do not hide valid ones."""
    usage_line = '<!-- devops-signal {"kind":"usage_error","path":"gh issue view","name":"--json","error_kind":"unknown_flag","role":"fix","repo":"dan-petty/devops-cli"} -->'
    bad_line = '<!-- devops-signal {"kind":"config","setting":"roadmap.x","value":"high"} -->'
    config_line = '<!-- devops-signal {"kind":"config","setting":"roadmap.limit","fact":"loop.coverage","expect":"up","value":10,"role":"guard"} -->'
    grade_line = '<!-- devops-signal {"kind":"job_grade","job":"refine","class":"timeout"} -->'
    eff_line = '<!-- devops-signal {"kind":"job_efficiency","job":"stage","measure":"tokens"} -->'
    tool_line = '<!-- devops-signal {"kind":"tool_error","row":"implement","tool":"rg","error_class":"timeout"} -->'

    valid_only = "\n\n".join([usage_line, config_line, grade_line, eff_line, tool_line])
    parsed = parse_signal_links(valid_only)
    assert len(parsed) == 5
    assert parsed[0].value is None
    assert parsed[0].path == "gh issue view"
    assert parsed[0].name == "--json"
    assert parsed[0].error_kind == "unknown_flag"
    assert parsed[2].signal_class == "timeout"
    assert '"class":"timeout"' in format_signal_link(parsed[2])
    assert parsed[3].measure == "tokens"
    assert parsed[4].tool == "rg"

    mixed = "\n\n".join([usage_line, bad_line, tool_line])
    scanned = scan_signal_links(mixed)
    assert len(scanned.links) == 2
    assert len(scanned.invalid) == 1
    assert scanned.invalid[0].raw == bad_line
    assert scanned.invalid[0].line == 3
