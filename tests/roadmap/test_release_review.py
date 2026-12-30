"""Tests for weekly project review links in GitHub release bodies (#4741)."""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime

import pytest

from devops_cli.roadmap.release_feed import _CLOSING, _PULL_LINK, closing_numbers, pull_numbers
from devops_cli.roadmap.release_review import (
    REVIEW_MARKER,
    main,
    render_review_line,
    update_release_body,
)

BASE_URL = "https://reviews.example.com"


def test_render_review_line_starts_with_the_link_and_ends_with_the_marker() -> None:
    """Markdown shows no link in a line that starts with an HTML comment."""
    line = render_review_line(f"{BASE_URL}/", "2026-11-16T10:00:00Z")

    assert line == f"[Project review for 2026-W47]({BASE_URL}/2026-W47/) {REVIEW_MARKER}"


def test_render_review_line_accepts_naive_datetime_and_rejects_empty_base() -> None:
    line = render_review_line(BASE_URL, datetime(2026, 11, 16, 10, 0, tzinfo=UTC))
    assert "2026-W47" in line

    naive = render_review_line(BASE_URL, datetime(2026, 11, 16, 10, 0))
    assert "2026-W47" in naive

    with pytest.raises(ValueError, match="PROJECT_REVIEW_URL"):
        render_review_line("   ", "2026-11-16T10:00:00Z")


def test_render_review_line_converts_offset_to_utc_week() -> None:
    # 2026-11-16T01:00:00+02:00 is 2026-11-15T23:00:00Z (2026-W46 in UTC).
    line = render_review_line(BASE_URL, "2026-11-16T01:00:00+02:00")
    assert "2026-W46" in line


def test_update_release_body_replaces_existing_marked_line_and_preserves_other_text() -> None:
    old_line = render_review_line(BASE_URL, "2026-11-09T10:00:00Z")
    new_line = render_review_line(BASE_URL, "2026-11-16T10:00:00Z")
    body = f"## 1.0.0\n\n* fix: keep notes\n\n{old_line}\n"

    updated = update_release_body(body, new_line)

    marked_lines = [entry for entry in updated.splitlines() if REVIEW_MARKER in entry]
    assert len(marked_lines) == 1
    assert "2026-W47" in marked_lines[0]
    assert "## 1.0.0\n\n* fix: keep notes" in updated


def test_update_release_body_handles_empty_body() -> None:
    line = render_review_line(BASE_URL, "2026-11-16T10:00:00Z")
    assert update_release_body("", line) == f"{line}\n"


def test_rendered_line_adds_no_pull_or_closing_numbers() -> None:
    line = render_review_line(BASE_URL, "2026-11-16T10:00:00Z")
    body = "## 1.0.0\n\n* feat: x ([#123](https://example.com/pull/123))\n"

    assert _PULL_LINK.search(line) is None
    assert _CLOSING.search(line) is None
    assert pull_numbers(body) == (123,)
    assert closing_numbers(body) == ()

    updated = update_release_body(body, line)
    assert pull_numbers(updated) == (123,)
    assert closing_numbers(updated) == ()


def test_cli_entry_point_writes_updated_body_to_stdout(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = json.dumps(
        {
            "body": "## 1.0.0\n\n* feat: notes",
            "publishedAt": "2026-11-16T10:00:00Z",
        }
    )
    monkeypatch.setenv("PROJECT_REVIEW_URL", BASE_URL)
    monkeypatch.setattr("sys.stdin", io.StringIO(payload))

    code = main()
    captured = capsys.readouterr()

    assert code == 0
    marked_lines = [entry for entry in captured.out.splitlines() if REVIEW_MARKER in entry]
    assert len(marked_lines) == 1
    assert f"[Project review for 2026-W47]({BASE_URL}/2026-W47/)" in marked_lines[0]


def test_cli_entry_point_exits_nonzero_with_empty_base_url(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = json.dumps({"body": "Release notes", "publishedAt": "2026-11-16T10:00:00Z"})
    monkeypatch.setenv("PROJECT_REVIEW_URL", "")
    monkeypatch.setattr("sys.stdin", io.StringIO(payload))

    code = main()
    captured = capsys.readouterr()

    assert code != 0
    assert captured.out == ""


@pytest.mark.parametrize(
    "raw",
    ["not-json", "[]", json.dumps({"body": "ok"}), json.dumps({"publishedAt": "bad"})],
)
def test_cli_entry_point_rejects_invalid_payloads(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], raw: str
) -> None:
    monkeypatch.setenv("PROJECT_REVIEW_URL", BASE_URL)
    monkeypatch.setattr("sys.stdin", io.StringIO(raw))

    code = main()
    captured = capsys.readouterr()

    assert code != 0
    assert captured.out == ""
