"""Tests for roadmap research ask index (#3915)."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import time_machine

from devops_cli.ai.page_text import PageText
from devops_cli.roadmap.ask_index import GREP_PAGE_LIMIT, IndexedAnswer, ResearchIndex
from devops_cli.roadmap.body_hash import hash_text


def test_a_new_answer_writes_page_fields_only(tmp_path: Path) -> None:
    db_path = tmp_path / "research" / "index.sqlite3"
    index = ResearchIndex(db_path)

    now = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)
    page = PageText(
        text="# Python Guide\nDetails about python.",
        source_url="https://example.com/python",
        fetched_at=now,
        truncated=False,
    )
    answer = index.store(
        question="How does Python work?",
        page=page,
        expiry_days=30,
    )

    assert answer.question == "How does Python work?"
    assert answer.text == page.text
    assert answer.source_url == "https://example.com/python"
    assert answer.fetched_at == now
    assert answer.content_hash == hash_text(f"How does Python work?\n{page.text}")
    assert answer.expiry == now + timedelta(days=30)
    assert answer.is_fresh(now)

    # Verify SQLite schema has only the expected columns and no search result fields
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(research_index)")
    columns = {row[1] for row in cursor.fetchall()}
    conn.close()

    expected_cols = {"question", "text", "source_url", "fetched_at", "content_hash", "expiry"}
    assert columns == expected_cols
    for forbidden in ("title", "snippet", "rank", "age"):
        assert forbidden not in columns


def test_freshness_rules(tmp_path: Path) -> None:
    now = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)
    q = "What is Foo?"
    text = "Foo is a bar."
    h = hash_text(f"{q}\n{text}")

    fresh = IndexedAnswer(
        question=q,
        text=text,
        source_url="https://example.com/foo",
        fetched_at=now,
        content_hash=h,
        expiry=now + timedelta(days=1),
    )
    assert fresh.is_fresh(now)

    expired = IndexedAnswer(
        question=q,
        text=text,
        source_url="https://example.com/foo",
        fetched_at=now - timedelta(days=35),
        content_hash=h,
        expiry=now - timedelta(days=5),
    )
    assert not expired.is_fresh(now)

    bad_hash = IndexedAnswer(
        question=q,
        text=text,
        source_url="https://example.com/foo",
        fetched_at=now,
        content_hash="tampered-hash",
        expiry=now + timedelta(days=1),
    )
    assert not bad_hash.is_fresh(now)


@time_machine.travel(datetime(2026, 11, 7, 12, 0, tzinfo=UTC), tick=False)
def test_read_back_by_question_and_grep_match(tmp_path: Path) -> None:
    db_path = tmp_path / "research" / "index.sqlite3"
    index = ResearchIndex(db_path)

    now = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)
    page1 = PageText(
        text="Alpha beta gamma 100% complete.",
        source_url="https://example.com/alpha",
        fetched_at=now,
        truncated=False,
    )
    page2 = PageText(
        text="Delta epsilon zeta_func() test.",
        source_url="https://example.com/delta",
        fetched_at=now,
        truncated=False,
    )

    index.store(question="alpha question", page=page1)
    index.store(question="delta question", page=page2)

    # Read back by question
    read1 = index.lookup("alpha question")
    assert read1 is not None
    assert read1.source_url == "https://example.com/alpha"
    assert read1.text == page1.text

    # Exact term match (LIKE with ESCAPE)
    matches_exact = index.grep(term="100%")
    assert len(matches_exact) == 1
    assert matches_exact[0].source_url == "https://example.com/alpha"

    # Regex pattern match
    matches_regex = index.grep(pattern=r"zeta_\w+\(\)")
    assert len(matches_regex) == 1
    assert matches_regex[0].source_url == "https://example.com/delta"


def _page(url: str, text: str, fetched_at: datetime) -> PageText:
    return PageText(text=text, source_url=url, fetched_at=fetched_at, truncated=False)


def test_grep_skips_an_expired_row(tmp_path: Path) -> None:
    """A row that has expired is no answer, so `grep` leaves it out as `lookup` does (#9211)."""
    index = ResearchIndex(tmp_path / "index.sqlite3")
    now = datetime.now(UTC)
    index.store("old", _page("https://example.com/old", "needle old", now - timedelta(days=40)), 30)
    index.store("new", _page("https://example.com/new", "needle new", now), 30)

    urls = [m.source_url for m in index.grep(term="needle")]

    assert urls == ["https://example.com/new"]


def test_grep_returns_one_row_for_each_source_url(tmp_path: Path) -> None:
    """The key is (question, source_url), so a page that two questions stored comes back once, as
    the newest row (#9211)."""
    index = ResearchIndex(tmp_path / "index.sqlite3")
    now = datetime.now(UTC)
    index.store("first", _page("https://example.com/p", "needle one", now - timedelta(days=1)))
    index.store("second", _page("https://example.com/p", "needle two", now))

    matches = index.grep(term="needle")

    assert [(m.source_url, m.text) for m in matches] == [("https://example.com/p", "needle two")]


def test_grep_stops_at_the_page_limit_after_the_pattern_filter(tmp_path: Path) -> None:
    """A pattern that matches 3 of 12 pages still gives 3 pages: the limit counts matches (#9211)."""
    index = ResearchIndex(tmp_path / "index.sqlite3")
    now = datetime.now(UTC)
    for number in range(12):
        text = "hit here" if number % 4 == 0 else "no match"
        index.store(f"q{number}", _page(f"https://example.com/{number}", text, now))

    assert len(index.grep(pattern="hit")) == 3
    assert len(index.grep(pattern="match|hit")) == GREP_PAGE_LIMIT


def test_grep_counts_a_page_only_when_one_line_matches(tmp_path: Path) -> None:
    """A pattern that matches across a line break is no line match, so five newer pages of that
    kind do not push out an older page with a matching line (#9211)."""
    index = ResearchIndex(tmp_path / "index.sqlite3")
    now = datetime.now(UTC)
    index.store("old", _page("https://example.com/real", "foo bar", now - timedelta(days=1)))
    for number in range(GREP_PAGE_LIMIT):
        index.store(f"q{number}", _page(f"https://example.com/{number}", "foo\nbar", now))

    urls = [m.source_url for m in index.grep(pattern=r"foo\sbar")]

    assert urls == ["https://example.com/real"]


def test_grep_needs_the_term_and_the_pattern_on_one_line(tmp_path: Path) -> None:
    index = ResearchIndex(tmp_path / "index.sqlite3")
    now = datetime.now(UTC)
    index.store("split", _page("https://example.com/split", "foo\nbar", now))
    index.store("same", _page("https://example.com/same", "foo bar", now))

    urls = [m.source_url for m in index.grep(term="foo", pattern="bar")]

    assert urls == ["https://example.com/same"]
