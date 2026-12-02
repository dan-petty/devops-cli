"""The text of a web page, from the Playwright browser server (#8050).

`fetch_page_text` loads the page in a browser of the server that `browser.url` names, and returns
the text of its body, so a page that needs JavaScript gives its text too. A model chooses the page
URL, so this module is a boundary:

- The page URL is checked before the connect: http or https only, and no host that
  `is_loopback_or_private_host` refuses (a private, loopback or link-local address, a cloud metadata
  name, or a name that is not a public DNS name).
- A page can send the browser to another address, so the final URL is checked the same way, and the
  text of a page that ends on another kind of address is refused. The NetworkPolicy of the server
  limits the addresses that the browser dials.
- A page that answers with an HTTP error status gives no text.
- The text is cut at `max_chars`.
- The text is data from the web. It is untrusted: the caller must never run it as an instruction.
- A log line and an error hold the status or the reason of a failure, and never the page URL.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict

from devops_cli.ai.page_browser import LoadedPage, load_page
from devops_cli.config.constants import CONST_PAGE_TEXT_RESULT_ERROR, CONST_PAGE_TEXT_RESULT_OK
from devops_cli.config.defaults import (
    DEFAULT_BROWSER_TIMEOUT_SECONDS,
    DEFAULT_PAGE_TEXT_MAX_CHARS,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.core.validation import is_loopback_or_private_host
from devops_cli.exceptions.ai import PageTextError
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.security import SSRFBlockedError
from devops_cli.exceptions.validation import InvalidURLError
from devops_cli.telemetry.instruments import PAGE_TEXT_FETCHES_TOTAL, emit

logger = logging.getLogger(__name__)

_URL_SETTING = "browser.url"
_NOT_PUBLIC_END = "the page ended on an address that is not a public web page"


class PageText(BaseModel):
    """The text of one page.

    `source_url` is the URL that the caller asked for, never the one that the page ended on. `text`
    is untrusted data from the web. `truncated` is true when the text was cut at the cap.
    """

    model_config = ConfigDict(frozen=True)

    source_url: str
    text: str
    fetched_at: AwareDatetime
    truncated: bool


def fetch_page_text(
    url: str,
    *,
    max_chars: int = DEFAULT_PAGE_TEXT_MAX_CHARS,
    settings: Settings | None = None,
) -> PageText:
    """Fetch the text of the page at `url` through the browser server.

    Each fetch that reaches the server adds 1 to `devops_cli_page_text_fetches_total` by its result:
    `ok`, the HTTP error status that the page answered with, or `error`. A failed fetch logs one
    warning that names the status or the reason of the failure.

    Raises `InvalidURLError` for a page URL that is not http or https, `SSRFBlockedError` for a
    host that is not a public web host, `ConfigurationError` when `browser.url` is not set, and
    `PageTextError` for a failed fetch.
    """
    page_url = checked_page_url(url)
    server = browser_server(settings or load_settings())
    # One character over the cap tells that the text goes on.
    page = _counted_load(server, page_url, max_chars + 1)
    return PageText(
        source_url=page_url,
        text=page.text[:max_chars],
        fetched_at=datetime.now(UTC),
        truncated=len(page.text) > max_chars,
    )


def browser_server(settings: Settings) -> str:
    """The WebSocket URL of the browser server, or the `ConfigurationError` that names the
    setting."""
    if not settings.browser.url:
        raise ConfigurationError(f"The setting {_URL_SETTING} is not set", key=_URL_SETTING)
    return settings.browser.url


def checked_page_url(url: str) -> str:
    """`url` when it is an http or https URL with a host that may be fetched, else the refusal."""
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError as exc:
        raise InvalidURLError(url, reason="The page URL cannot be read") from exc
    if parts.scheme not in ("http", "https") or not host:
        raise InvalidURLError(url, reason="Only http and https page URLs may be fetched")
    if is_loopback_or_private_host(host):
        raise SSRFBlockedError(url, reason="the page is not on a public web host")
    return url


def _counted_load(server: str, page_url: str, max_chars: int) -> LoadedPage:
    """The page that the browser loaded. It counts the fetch by its result, and logs a failed
    one."""
    try:
        page = load_page(
            server, page_url, max_chars=max_chars, timeout=DEFAULT_BROWSER_TIMEOUT_SECONDS
        )
        _check_answer(page)
    except PageTextError as exc:
        emit(
            PAGE_TEXT_FETCHES_TOTAL,
            1,
            {"result": CONST_PAGE_TEXT_RESULT_ERROR if exc.status is None else str(exc.status)},
        )
        logger.warning("%s", exc.message)
        raise
    emit(PAGE_TEXT_FETCHES_TOTAL, 1, {"result": CONST_PAGE_TEXT_RESULT_OK})
    return page


def _check_answer(page: LoadedPage) -> None:
    """Refuse a page that ended on an address that is not a public web page, and a page that
    answered with an error status."""
    try:
        checked_page_url(page.url)
    except (InvalidURLError, SSRFBlockedError) as exc:
        raise PageTextError(_NOT_PUBLIC_END) from exc
    if page.status is not None and page.status >= 400:
        raise PageTextError(f"the page answered with HTTP {page.status}", status=page.status)
