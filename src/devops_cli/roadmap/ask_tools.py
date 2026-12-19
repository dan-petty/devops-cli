"""Ask-mode research tools backed by the Qdrant research index (#3915, #4015, ADR 0066)."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Sequence
from typing import Any, Final

from pydantic_ai.messages import ToolReturn

from devops_cli.ai.page_text import PageText
from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.qdrant import QdrantClientError
from devops_cli.ai.research.store import ResearchHit, ResearchStore, build_research_store
from devops_cli.ai.web_search import SearchHit, _guard, web_search
from devops_cli.config.constants import CONST_ROADMAP_PAGE_FETCH_MAX
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import ConfigurationError
from devops_cli.exceptions.ai import SearchFailed, SearchQueryRefused
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.agent_run import (
    SEARCH_LINE_CHARS,
    ToolErrorClass,
    cut_answer,
    cut_with_cap,
    empty_answer,
    error_answer,
    ok_answer,
)
from devops_cli.roadmap.fence import code_fence
from devops_cli.roadmap.page_fetch import PageFetch

logger = logging.getLogger(__name__)

# The most pages that one `grep` returns, so a store that grows across items stays one small answer
# (#9211).
GREP_PAGE_LIMIT: Final[int] = 5
_LOOKUP_CANDIDATE_LIMIT: Final[int] = 5
_DEFAULT_LOOKUP_SCORE_THRESHOLD: Final[float] = 0.85
_INDEX_UNAVAILABLE_MESSAGE: Final[str] = "The research index is not available."
_INDEX_UNAVAILABLE_NOTE: Final[str] = (
    "\n\nNote: The research index is not available; this page was not stored."
)
_DEGRADABLE_ERRORS = (QdrantClientError, EmbeddingsError, ConfigurationError)


def line_matches(text: str, term: str, compiled: re.Pattern[str] | None) -> bool:
    """Whether one line of a page holds the term (case-insensitive) and matches the pattern."""
    if term and term.casefold() not in text.casefold():
        return False
    return compiled is None or compiled.search(text) is not None


def _frame_page(url: str, fetch_date: str, text: str, *, note: str = "") -> str:
    """Render one fetched or stored page using the standard untrusted-data page frame."""
    framed = MESSAGES.roadmap.page_fetch_frame.format(
        url=url,
        date=fetch_date,
        cut="",
        fence=code_fence(text),
        text=text,
    )
    return f"{framed}{note}"


class ResearchAsk:
    """Ask-mode research coordinator reading the Qdrant index before web search."""

    def __init__(
        self,
        store: ResearchStore | None,
        pages: PageFetch,
        max_calls: int | None = None,
        search_fn: Callable[..., Any] | None = None,
        *,
        score_threshold: float = _DEFAULT_LOOKUP_SCORE_THRESHOLD,
    ) -> None:
        self.store = store
        self.pages = pages
        if max_calls is None:
            max_calls = load_settings().roadmap.research.max_calls_per_run
        self.max_calls = max_calls
        self.calls = 0
        self._search_fn = search_fn
        self.score_threshold = score_threshold
        self._warned_unavailable = False

    @property
    def search_fn(self) -> Callable[..., Any] | None:
        return self._search_fn

    @search_fn.setter
    def search_fn(self, value: Callable[..., Any] | None) -> None:
        self._search_fn = value

    def _warn_unavailable_once(self, reason: str) -> None:
        if not self._warned_unavailable:
            self._warned_unavailable = True
            logger.warning("Research index unavailable, degrading without storage: %s", reason)

    def _lookup_stored(self, question: str) -> tuple[ResearchHit | None, bool]:
        """Return `(hit, index_unavailable)` from the Qdrant research index."""
        if self.store is None:
            return None, True
        try:
            if not self.store.collection_available():
                self._warn_unavailable_once(f"collection {self.store.collection_name} absent")
                return None, True
            hits = self.store.search_pages(question, limit=_LOOKUP_CANDIDATE_LIMIT)
        except _DEGRADABLE_ERRORS as exc:
            self._warn_unavailable_once(str(exc))
            return None, True

        for hit in hits:
            if hit.question == question:
                return hit, False
        if hits and hits[0].score >= self.score_threshold:
            return hits[0], False
        return None, False

    def _store_fetched(self, page: PageText, question: str) -> bool:
        """Persist `page` in `ResearchStore`; return True when the index was unavailable."""
        if self.store is None:
            return True
        try:
            self.store.upsert(page, question)
        except _DEGRADABLE_ERRORS as exc:
            self._warn_unavailable_once(str(exc))
            return True
        return False

    def lookup(self, question: str = "") -> ToolReturn:
        """Answer a question from the research index first, or search and fetch if missing or stale."""
        if self.calls >= self.max_calls:
            return error_answer(
                f"The research call limit for this run is reached ({self.max_calls})."
            )

        try:
            _guard(question)
        except SearchQueryRefused as exc:
            return error_answer(str(exc))

        self.calls += 1

        stored_hit, unavailable = self._lookup_stored(question)
        if stored_hit is not None:
            self.pages.offer([stored_hit.source_url])
            return ok_answer(
                _frame_page(
                    stored_hit.source_url,
                    stored_hit.fetch_date.date().isoformat(),
                    stored_hit.text,
                )
            )

        try:
            search_fn = self._search_fn or web_search
            hits = search_fn(question)
        except (SearchQueryRefused, SearchFailed) as exc:
            return error_answer(str(exc))

        if not hits:
            return empty_answer("No search results found.")

        self.pages.offer(hit.url for hit in hits)
        outcome = self._first_page(hits)
        if not isinstance(outcome, PageText):
            return outcome

        if not unavailable:
            unavailable = self._store_fetched(outcome, question)

        note = _INDEX_UNAVAILABLE_NOTE if unavailable else ""
        return ok_answer(
            _frame_page(
                outcome.source_url,
                outcome.fetched_at.date().isoformat(),
                outcome.text,
                note=note,
            )
        )

    def _first_page(self, hits: Sequence[SearchHit]) -> PageText | ToolReturn:
        """The page of the first hit that gives one, else the answer of the last try. The tries end
        at the page fetch limit of the run, so the answer is the failure of a real load and not the
        refusal of the limit (#10170)."""
        outcome = self.pages.page_of(hits[0].url)
        for hit in hits[1:]:
            if isinstance(outcome, PageText) or self.pages.fetches >= CONST_ROADMAP_PAGE_FETCH_MAX:
                break
            outcome = self.pages.page_of(hit.url)
        return outcome

    def _collect_grep_lines(
        self, term: str, compiled: re.Pattern[str] | None
    ) -> tuple[list[str], list[str]] | None:
        """Scroll live pages and return `(lines, urls)`, or None when the index is unavailable."""
        if self.store is None:
            return None
        try:
            if not self.store.collection_available():
                self._warn_unavailable_once(f"collection {self.store.collection_name} absent")
                return None
            return _match_live_pages(self.store.live_pages(), term, compiled)
        except _DEGRADABLE_ERRORS as exc:
            self._warn_unavailable_once(str(exc))
            return None

    def grep(self, term: str = "", pattern: str = "") -> ToolReturn:
        """Search stored page text in the research index by exact term or regular expression.

        The answer holds matching lines as `url:line:content`, cut to the cap of the other tools,
        and not the text of each page (#9211)."""
        if not term and not pattern:
            return error_answer("Give a term or a pattern to search the research index for.")

        if self.calls >= self.max_calls:
            return error_answer(
                f"The research call limit for this run is reached ({self.max_calls})."
            )

        if term:
            try:
                _guard(term)
            except SearchQueryRefused as exc:
                return error_answer(str(exc))

        try:
            compiled = re.compile(pattern) if pattern else None
        except re.error as exc:
            return error_answer(f"The pattern is no regular expression: {exc}.")

        self.calls += 1

        collected = self._collect_grep_lines(term, compiled)
        if collected is None:
            return error_answer(_INDEX_UNAVAILABLE_MESSAGE, ToolErrorClass.INDEX_UNAVAILABLE)
        lines, urls = collected
        if not lines:
            return empty_answer("No matching pages found in the research index.")

        answer, cap = cut_with_cap(lines)
        self.pages.offer(urls)
        return cut_answer(answer, cap)


def _match_live_pages(
    pages: Any,
    term: str,
    compiled: re.Pattern[str] | None,
) -> tuple[list[str], list[str]]:
    """Collect matching `url:line:content` lines across up to `GREP_PAGE_LIMIT` unique pages."""
    lines: list[str] = []
    urls: list[str] = []
    seen: set[str] = set()
    for page in pages:
        if page.source_url in seen:
            continue
        page_lines = [
            _match_line(page.source_url, number, text, term, compiled)
            for number, text in enumerate(page.text.splitlines(), start=1)
            if line_matches(text, term, compiled)
        ]
        if not page_lines:
            continue
        seen.add(page.source_url)
        urls.append(page.source_url)
        lines.extend(page_lines)
        if len(urls) >= GREP_PAGE_LIMIT:
            break
    return lines, urls


def _match_line(
    url: str, number: int, text: str, term: str, compiled: re.Pattern[str] | None
) -> str:
    """One `url:line:content` line. A long line is cut around the first match, so the match stays
    in the answer, and the line holds at most `SEARCH_LINE_CHARS` characters, or its prefix and 20
    characters of content when the URL is long."""
    prefix = f"{url}:{number}:"
    text = text.strip()
    room = max(SEARCH_LINE_CHARS - len(prefix), 20)
    if len(text) <= room:
        return f"{prefix}{text}"
    found = compiled.search(text) if compiled is not None else None
    start = found.start() if found else max(text.casefold().find(term.casefold()), 0)
    begin = max(0, min(start - room // 4, len(text) - room))
    return f"{prefix}{text[begin : begin + room]}"


class ResearchToolset:
    """Mixin for toolsets that offer ask-mode research tools."""

    research: ResearchAsk | None = None

    def research_lookup(self, question: str = "") -> ToolReturn:
        """Answer a question from the research index first, or search and fetch if missing or stale.

        Args:
            question: The question to answer.
        """
        if self.research is None:
            return error_answer("The research index is off for this run.")
        return self.research.lookup(question)

    def research_grep(self, term: str = "", pattern: str = "") -> ToolReturn:
        """Search stored page text in the research index by exact term or regular expression.

        Gives matching lines as `url:line:content`. Give a term or a pattern.

        Args:
            term: Exact substring to match in stored text.
            pattern: Regular expression pattern to match in stored text.
        """
        if self.research is None:
            return error_answer("The research index is off for this run.")
        return self.research.grep(term=term, pattern=pattern)


def _try_build_store() -> ResearchStore | None:
    """Build a non-creating `ResearchStore`, returning None when Qdrant is unconfigured or has no key."""
    try:
        return build_research_store(create_collection=False)
    except _DEGRADABLE_ERRORS as exc:
        logger.warning("Research index unavailable at startup, degrading: %s", exc)
        return None


def research_ask(
    pages: PageFetch | None,
    toolset: str | None = None,
    store: ResearchStore | None = None,
    max_calls: int | None = None,
    search_fn: Callable[..., Any] | None = None,
) -> ResearchAsk | None:
    """Build a ResearchAsk instance if page fetching is active and the research store exists, else
    None, so a run with no store offers no research tool (#10634)."""
    if pages is None:
        return None
    resolved_store = store if store is not None else _try_build_store()
    if resolved_store is None:
        return None
    return ResearchAsk(store=resolved_store, pages=pages, max_calls=max_calls, search_fn=search_fn)


__all__ = [
    "GREP_PAGE_LIMIT",
    "ResearchAsk",
    "ResearchToolset",
    "line_matches",
    "research_ask",
]
