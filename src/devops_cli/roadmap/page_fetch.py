"""The tool `fetch_page` of refine's investigation and of the alternatives check (#3890).

A job lets the model read the text of a page, not only its search snippet. The text comes from the
page text client (`fetch_page_text`, #8050). A model chooses the URL, so this module is a boundary:

- The tool is on only when the round has web search and `browser.url` is set
  (`page_fetch_configured`).
- It fetches an https URL only, and only a URL that a `search_web` result or a trusted tool of the
  same run returned (`github_repository`, `deps_dev_package`, `research_lookup`, `research_grep`) or
  that the item text names. Any other URL is refused with a message, and no request is sent.
- It fetches at most `max_fetches` times in a run, which `CONST_ROADMAP_PAGE_FETCH_MAX` bounds by
  default (#12081). A fetch that fails uses one.
- The answer frames the page text as data from an outside page, never an instruction, and names
  the source URL and the fetch date so that a comment can cite them. The text is not stored.
- Each call adds 1 to `devops_cli_roadmap_page_fetches_total` by its toolset and result, and a
  refused URL also by its source: a trusted comment of the item, or any other.

Every failure is an answer of the tool, so no URL that the model sends can stop the run.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Final
from urllib.parse import urlsplit

from pydantic_ai.messages import ToolReturn

from devops_cli.ai.page_text import PageText, fetch_page_text
from devops_cli.ai.web_search import normalize_url
from devops_cli.config.constants import (
    CONST_ROADMAP_PAGE_FETCH_MAX,
    CONST_ROADMAP_PAGE_FETCH_MAX_CHARS,
    CONST_ROADMAP_PAGE_FETCH_RESULT_ERROR,
    CONST_ROADMAP_PAGE_FETCH_RESULT_LIMIT,
    CONST_ROADMAP_PAGE_FETCH_RESULT_OK,
    CONST_ROADMAP_PAGE_FETCH_RESULT_REFUSED,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions.ai import PageTextError
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.security import SSRFBlockedError
from devops_cli.exceptions.validation import InvalidURLError
from devops_cli.http.urls import url_candidates
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.agent_run import (
    ToolErrorClass,
    empty_answer,
    error_answer,
    ok_answer,
    refused_answer,
)
from devops_cli.roadmap.fence import code_fence
from devops_cli.telemetry.instruments import ROADMAP_PAGE_FETCHES_TOTAL, emit

TOOLSET_REFINE: Final[str] = "refine"
TOOLSET_ALTERNATIVES: Final[str] = "alternatives"
# Where a refused URL came from, as the label `source` of the counter tells (#9212).
SOURCE_COMMENT: Final[str] = "comment"
SOURCE_OTHER: Final[str] = "other"


def page_fetch_configured() -> bool:
    """Whether `browser.url` is set. A round offers `fetch_page` when it has web search (a public
    repository and a search provider) and this is true."""
    return bool(load_settings().browser.url)


def _is_web_url(url: str) -> bool:
    """Whether `url` is an http or https URL that `urlsplit` reads. The parser refuses some texts
    with `ValueError`, such as a host in brackets that is no IPv6 address (`https://[name]:6443`)
    and a host with a full-width colon: such a text names no page (#4672)."""
    try:
        return urlsplit(url).scheme in ("http", "https")
    except ValueError:
        return False


def urls_in_order(text: str) -> list[str]:
    """The http and https URLs that `text` names, as `normalize_url` spells them, in their order.
    A URL ends at a quote, a backtick or an angle bracket, and prose punctuation after it is not a
    part of it. A candidate that the URL parser refuses is left out."""
    return [normalize_url(url) for url in url_candidates(text) if _is_web_url(url)]


def named_urls(*texts: str) -> frozenset[str]:
    """The http and https URLs that `texts` name, as `urls_in_order` reads them."""
    return frozenset(url for text in texts for url in urls_in_order(text))


@dataclass
class PageFetch:
    """The state of `fetch_page` for one run: the URLs a fetch may take, and the fetches made.

    `named` holds the URLs that the item text names. `offer` adds the URLs that a search or a
    trusted tool returned. `fetched` holds the URLs of the pages whose text a fetch returned: a
    source may cite them. `comment_urls` holds the URLs that the trusted comments of the item name.
    They allow no fetch: the counter only says that a refused URL came from a comment (#9212).
    """

    toolset: str
    named: frozenset[str] = frozenset()
    comment_urls: frozenset[str] = frozenset()
    found: set[str] = field(default_factory=set)
    fetches: int = 0
    fetched: set[str] = field(default_factory=set)
    max_fetches: int = CONST_ROADMAP_PAGE_FETCH_MAX

    def offer(self, urls: Iterable[str]) -> None:
        """Let the tool fetch each URL of `urls`, which a web search of this run or a trusted tool
        of this run (a repository read, a package read or the research index) returned."""
        self.found.update(normalize_url(url) for url in urls)

    def page_of(self, url: str) -> PageText | ToolReturn:
        """The `PageText` of the page at `url`, or the reason in plain text that it was not
        fetched. The URL is checked before any request, and the fetch is counted when it starts."""
        texts = MESSAGES.roadmap
        key = normalize_url(url.strip())
        if urlsplit(key).scheme != "https":
            return self._refused(texts.page_fetch_not_https, key)
        if key not in self.found and key not in self.named:
            return self._refused(texts.page_fetch_not_named, key)
        if self.fetches >= self.max_fetches:
            return self._answer(
                CONST_ROADMAP_PAGE_FETCH_RESULT_LIMIT,
                error_answer(texts.page_fetch_limit, ToolErrorClass.FETCH_LIMIT),
            )
        self.fetches += 1
        try:
            page = fetch_page_text(key, max_chars=CONST_ROADMAP_PAGE_FETCH_MAX_CHARS)
        except InvalidURLError, SSRFBlockedError:
            return self._refused(texts.page_fetch_not_public, key)
        except DevOpsCLIError as exc:
            # `fetch_page_text` logged the failure. The reason holds no URL.
            reason = exc.reason if isinstance(exc, PageTextError) else type(exc).__name__
            return self._answer(
                CONST_ROADMAP_PAGE_FETCH_RESULT_ERROR,
                error_answer(
                    texts.page_fetch_failed.format(reason=reason), ToolErrorClass.FETCH_FAILED
                ),
            )
        if not page.text.strip():
            return self._answer(
                CONST_ROADMAP_PAGE_FETCH_RESULT_OK, empty_answer(texts.page_fetch_empty)
            )
        self.fetched.add(page.source_url)
        emit(
            ROADMAP_PAGE_FETCHES_TOTAL,
            1,
            {"toolset": self.toolset, "result": CONST_ROADMAP_PAGE_FETCH_RESULT_OK},
        )
        return page

    def fetch(self, url: str) -> ToolReturn:
        """The framed text of the page at `url`, or the reason in plain text that it was not
        fetched. The URL is checked before any request, and the fetch is counted when it starts."""
        outcome = self.page_of(url)
        if not isinstance(outcome, PageText):
            return outcome
        texts = MESSAGES.roadmap
        framed = texts.page_fetch_frame.format(
            url=outcome.source_url,
            date=outcome.fetched_at.date().isoformat(),
            cut=texts.page_fetch_cut if outcome.truncated else "",
            fence=code_fence(outcome.text),
            text=outcome.text,
        )
        return ok_answer(framed)

    def _refused(self, message: str, key: str) -> ToolReturn:
        source = SOURCE_COMMENT if key in self.comment_urls else SOURCE_OTHER
        return self._answer(
            CONST_ROADMAP_PAGE_FETCH_RESULT_REFUSED, refused_answer(message), source=source
        )

    def _answer(self, result: str, answer: ToolReturn, *, source: str | None = None) -> ToolReturn:
        labels = {"toolset": self.toolset, "result": result}
        if source is not None:
            labels["source"] = source
        emit(ROADMAP_PAGE_FETCHES_TOTAL, 1, labels)
        return answer


__all__ = [
    "TOOLSET_ALTERNATIVES",
    "TOOLSET_REFINE",
    "PageFetch",
    "named_urls",
    "page_fetch_configured",
    "urls_in_order",
]
