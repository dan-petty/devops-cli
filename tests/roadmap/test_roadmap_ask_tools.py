"""Tests for roadmap research ask tools (#3915)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import time_machine
from pydantic_ai.messages import ToolReturn

from devops_cli.ai.page_text import PageText
from devops_cli.ai.web_search import SearchHit
from devops_cli.config.constants import CONST_ROADMAP_REFINE_TOOL_MAX_CHARS
from devops_cli.roadmap.agent_run import CUT_NOTICE, SEARCH_LINE_CHARS, ToolOutcome
from devops_cli.roadmap.ask_index import ResearchIndex
from devops_cli.roadmap.ask_tools import ResearchAsk, ResearchToolset, research_ask
from devops_cli.roadmap.page_fetch import PageFetch

_NOW = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)


@pytest.fixture
def fake_pages() -> PageFetch:
    return PageFetch("refine")


@time_machine.travel(_NOW, tick=False)
def test_a_fresh_record_answers_the_lookup_with_zero_web_calls(
    tmp_path: Path, fake_pages: PageFetch
) -> None:
    index = ResearchIndex(tmp_path / "index.sqlite3")
    page = PageText(
        text="Cached answer text",
        source_url="https://example.com/cached",
        fetched_at=_NOW,
        truncated=False,
    )
    index.store("What is caching?", page, expiry_days=30)

    ask = ResearchAsk(index=index, pages=fake_pages, max_calls=20)

    with patch("devops_cli.roadmap.ask_tools.web_search") as mock_search:
        result = ask.lookup("What is caching?")
        assert isinstance(result, ToolReturn)
        assert "Cached answer text" in str(result.return_value)
        assert "https://example.com/cached" in str(result.return_value)
        mock_search.assert_not_called()


@time_machine.travel(_NOW, tick=False)
def test_an_expired_record_causes_one_web_call_and_updates_store(
    tmp_path: Path, fake_pages: PageFetch
) -> None:
    index = ResearchIndex(tmp_path / "index.sqlite3")
    old_time = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
    old_page = PageText(
        text="Old stale text",
        source_url="https://example.com/stale",
        fetched_at=old_time,
        truncated=False,
    )
    # Stored with 1 day expiry, so it is expired today
    index.store("What is stale?", old_page, expiry_days=1)

    new_page = PageText(
        text="Refreshed fresh text",
        source_url="https://example.com/fresh",
        fetched_at=_NOW,
        truncated=False,
    )

    setattr(fake_pages, "page_of", MagicMock(return_value=new_page))
    ask = ResearchAsk(index=index, pages=fake_pages, max_calls=20)

    with patch(
        "devops_cli.roadmap.ask_tools.web_search",
        return_value=[
            SearchHit(
                url="https://example.com/fresh",
                title="Fresh",
                snippet="snippet",
                provider="searxng",
            )
        ],
    ) as mock_search:
        result = ask.lookup("What is stale?")
        mock_search.assert_called_once_with("What is stale?")
        fake_pages.page_of.assert_called_once_with("https://example.com/fresh")
        assert "Refreshed fresh text" in str(result.return_value)
        assert "https://example.com/fresh" in str(result.return_value)

    # Check that store was updated
    updated = index.lookup("What is stale?")
    assert updated is not None
    assert updated.text == "Refreshed fresh text"


def test_a_query_with_a_private_address_is_refused(tmp_path: Path, fake_pages: PageFetch) -> None:
    index = ResearchIndex(tmp_path / "index.sqlite3")
    ask = ResearchAsk(index=index, pages=fake_pages, max_calls=20)

    with patch("devops_cli.roadmap.ask_tools.web_search") as mock_search:
        result = ask.lookup("Check host at 192.168.1.100")
        assert isinstance(result, ToolReturn)
        assert "The search was refused: the query holds a private address." in str(
            result.return_value
        )
        mock_search.assert_not_called()


@time_machine.travel(_NOW, tick=False)
def test_research_grep_regular_expression_over_stored_text(
    tmp_path: Path, fake_pages: PageFetch
) -> None:
    index = ResearchIndex(tmp_path / "index.sqlite3")
    page1 = PageText(
        text="Package foo version 1.2.3 released",
        source_url="https://example.com/pkg-foo",
        fetched_at=_NOW,
        truncated=False,
    )
    page2 = PageText(
        text="Package bar version 2.0.0 released",
        source_url="https://example.com/pkg-bar",
        fetched_at=_NOW,
        truncated=False,
    )
    index.store("q1", page1)
    index.store("q2", page2)

    ask = ResearchAsk(index=index, pages=fake_pages, max_calls=20)
    result = ask.grep(pattern=r"foo version \d+\.\d+\.\d+")
    assert isinstance(result, ToolReturn)
    text = str(result.return_value)
    assert "https://example.com/pkg-foo" in text
    assert "https://example.com/pkg-bar" not in text


@time_machine.travel(_NOW, tick=False)
def test_the_limit_stops_a_run(tmp_path: Path, fake_pages: PageFetch) -> None:
    index = ResearchIndex(tmp_path / "index.sqlite3")
    page = PageText(
        text="Some text",
        source_url="https://example.com/page",
        fetched_at=_NOW,
        truncated=False,
    )
    index.store("q", page)

    ask = ResearchAsk(index=index, pages=fake_pages, max_calls=1)
    res1 = ask.lookup("q")
    assert "Some text" in str(res1.return_value)

    res2 = ask.lookup("q")
    assert "limit for this run is reached" in str(res2.return_value)


def test_research_toolset_and_research_ask(tmp_path: Path, fake_pages: PageFetch) -> None:
    assert research_ask(None) is None

    class MyTools(ResearchToolset):
        pass

    tools = MyTools()
    assert "off" in str(tools.research_lookup("hi").return_value)
    assert "off" in str(tools.research_grep("hi").return_value)

    tools.research = research_ask(fake_pages, index=ResearchIndex(tmp_path / "index.sqlite3"))
    assert tools.research is not None


@time_machine.travel(_NOW, tick=False)
def test_research_grep_returns_capped_match_lines_not_whole_pages(
    tmp_path: Path, fake_pages: PageFetch
) -> None:
    """One answer once held 629,000 characters, the whole text of each page that matched (#9211).
    An answer now holds `url:line:content` lines and stops at the cap of the other tools."""
    index = ResearchIndex(tmp_path / "index.sqlite3")
    body = "\n".join(f"line {n}: needle {'x' * 300}" for n in range(400))
    index.store(
        "q",
        PageText(text=body, source_url="https://example.com/big", fetched_at=_NOW, truncated=False),
    )

    result = ask_of(index, fake_pages).grep(term="needle")

    text = str(result.return_value)
    assert len(text) <= CONST_ROADMAP_REFINE_TOOL_MAX_CHARS + len(CUT_NOTICE) + 1
    assert text.splitlines()[0].startswith("https://example.com/big:1:line 0: needle")
    assert all(len(line) <= SEARCH_LINE_CHARS for line in text.splitlines()[:-1])
    assert text.endswith(CUT_NOTICE)
    assert result.metadata == {"outcome": ToolOutcome.OK, "cut": "chars"}


@time_machine.travel(_NOW, tick=False)
def test_research_grep_keeps_the_match_in_a_long_line(
    tmp_path: Path, fake_pages: PageFetch
) -> None:
    index = ResearchIndex(tmp_path / "index.sqlite3")
    page = PageText(
        text=f"{'a' * 500} needle {'b' * 500}",
        source_url="https://example.com/long",
        fetched_at=_NOW,
        truncated=False,
    )
    index.store("q", page)

    line = str(ask_of(index, fake_pages).grep(term="NEEDLE").return_value)

    assert line.startswith("https://example.com/long:1:")
    assert "needle" in line
    assert len(line) <= SEARCH_LINE_CHARS


@time_machine.travel(_NOW, tick=False)
def test_research_grep_with_no_term_and_no_pattern_is_an_error(
    tmp_path: Path, fake_pages: PageFetch
) -> None:
    ask = ask_of(ResearchIndex(tmp_path / "index.sqlite3"), fake_pages)

    result = ask.grep()

    assert result.metadata == ToolOutcome.ERROR
    assert "term or a pattern" in str(result.return_value)
    assert ask.calls == 0


@time_machine.travel(_NOW, tick=False)
def test_research_grep_with_a_bad_pattern_is_an_error_answer(
    tmp_path: Path, fake_pages: PageFetch
) -> None:
    ask = ask_of(ResearchIndex(tmp_path / "index.sqlite3"), fake_pages)
    ask.index.store(
        "q",
        PageText(text="x", source_url="https://example.com/x", fetched_at=_NOW, truncated=False),
    )

    result = ask.grep(pattern="(unclosed")

    assert result.metadata == ToolOutcome.ERROR
    assert "pattern" in str(result.return_value)


def ask_of(index: ResearchIndex, pages: PageFetch) -> ResearchAsk:
    return ResearchAsk(index=index, pages=pages, max_calls=20)


@time_machine.travel(_NOW, tick=False)
def test_research_grep_keeps_a_long_url_and_twenty_characters_of_content(
    tmp_path: Path, fake_pages: PageFetch
) -> None:
    """A URL is never cut, because a later `fetch_page` needs it whole, so a line with a URL of
    more than 180 characters holds its prefix and 20 characters of content (#9211)."""
    url = f"https://example.com/{'p' * 270}"
    index = ResearchIndex(tmp_path / "index.sqlite3")
    index.store(
        "q",
        PageText(
            text=f"{'a' * 100} needle {'b' * 100}", source_url=url, fetched_at=_NOW, truncated=False
        ),
    )

    line = str(ask_of(index, fake_pages).grep(term="needle").return_value)

    assert line.startswith(f"{url}:1:")
    assert len(line) == len(f"{url}:1:") + 20


@time_machine.travel(_NOW, tick=False)
def test_a_fresh_lookup_and_a_grep_offer_their_urls_to_fetch_page(
    tmp_path: Path, fake_pages: PageFetch
) -> None:
    """A URL that a trusted research tool gave is one the model may fetch (#9212)."""
    index = ResearchIndex(tmp_path / "index.sqlite3")
    index.store(
        "q",
        PageText(
            text="Cached needle",
            source_url="https://example.com/cached",
            fetched_at=_NOW,
            truncated=False,
        ),
        30,
    )
    index.store(
        "r",
        PageText(
            text="Other needle",
            source_url="https://example.com/other",
            fetched_at=_NOW,
            truncated=False,
        ),
        30,
    )
    ask = ResearchAsk(index=index, pages=fake_pages, max_calls=20)

    ask.lookup("q")
    after_lookup = set(fake_pages.found)
    ask.grep(term="needle")

    assert (after_lookup, fake_pages.found) == (
        {"https://example.com/cached"},
        {"https://example.com/cached", "https://example.com/other"},
    )
