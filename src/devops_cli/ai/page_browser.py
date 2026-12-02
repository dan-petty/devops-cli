"""The client of the Playwright browser server that loads a page (#8050).

The server (`playwright run-server`) runs the browsers. This client connects over a WebSocket, gets
a browser of its own, gives each page a fresh context and closes the browser after it. The client
and the server must have the same major and minor release of Playwright.

- The Playwright driver, a child process, dials the server, so the egress transport of the HTTP
  clients does not see the connection. The client vets the address of the server itself, at the
  private egress level, and dials the address that passed.
- The server has no login. The network controls who connects.
- A page and its text are untrusted data. The caller checks the URL before the load and the final
  URL after it.
- A failure raises `PageTextError` with a reason that holds no URL.

`install_browser_driver` replaces the driver for a test.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

import httpcore2
import httpx2

from devops_cli.config.defaults import DEFAULT_BROWSER_IDLE_SECONDS
from devops_cli.exceptions.ai import PageTextError
from devops_cli.http.egress import EgressLevel, vet_addresses

if TYPE_CHECKING:
    from playwright.sync_api import Page, Playwright

logger = logging.getLogger(__name__)

DriverFactory = Callable[[], "AbstractContextManager[Playwright]"]

_WS_PORT: Final[int] = 80
_NET_ERROR: Final[re.Pattern[str]] = re.compile(r"net::ERR_[A-Z0-9_]+")
_OTHER_RELEASE_STATUS: Final[str] = "428 Precondition Required"
_OTHER_RELEASE: Final[str] = (
    "the client and the server have different Playwright releases (HTTP 428)"
)
_NO_BROWSER: Final[str] = "no browser from the server"
_BROWSER_FAILED: Final[str] = "the browser failed"
_NO_NAME: Final[str] = "the name of the browser server does not resolve"

# The text of the body, cut in the browser, so a huge page does not reach this process. A document
# with no body, such as XML, gives its text content. The script starts the text with a mark, because
# `wait_for_function` waits until its result is not empty; it is the one call that runs a script
# with a timeout.
_BODY_TEXT: Final[str] = (
    "(max) => '=' + String(document.body?.innerText"
    " ?? document.documentElement?.textContent ?? '').slice(0, max)"
)
_SOCKET_OPENS: Final[str] = (
    "([url, limit]) => new Promise((done) => {"
    " const socket = new WebSocket(url);"
    " socket.onopen = () => { done(true); socket.close(); };"
    " socket.onerror = () => done(false);"
    " setTimeout(() => done(false), limit);"
    " })"
)

_DRIVER: DriverFactory | None = None


@dataclass(frozen=True)
class LoadedPage:
    """A page that the browser loaded: the URL that it ended on, the HTTP status of its answer
    (None when the browser got none) and the text of its body."""

    url: str
    status: int | None
    text: str


def install_browser_driver(factory: DriverFactory) -> None:
    """Start Playwright through `factory` instead of `sync_playwright`."""
    global _DRIVER
    _DRIVER = factory


def reset_browser_driver() -> None:
    """Restore `sync_playwright` as the driver."""
    global _DRIVER
    _DRIVER = None


def load_page(
    server: str, url: str, *, max_chars: int, timeout: float, verify_tls: bool = True
) -> LoadedPage:
    """Load `url` in a browser of `server` and return at most `max_chars` of its text.

    The load waits for the `load` event, then at most `DEFAULT_BROWSER_IDLE_SECONDS` for the
    network to become idle. `timeout` limits each step, in seconds.

    Raises `PageTextError` for a failed load, and `SSRFBlockedError` for a server address that no
    client may dial.
    """
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

    with _page(server, timeout, verify_tls) as page:
        response = page.goto(url, wait_until="load")
        try:
            page.wait_for_load_state("networkidle", timeout=DEFAULT_BROWSER_IDLE_SECONDS * 1000)
        except PlaywrightTimeoutError:
            # A page that polls never becomes idle. Its text is there after the load.
            logger.debug("The page did not become idle: its text is read as it is")
        # The `slice` of the browser counts UTF-16 code units, and a character outside the Basic
        # Multilingual Plane has two. Twice the cap holds at least `max_chars` characters, and a
        # half character at that end falls after the cut here.
        marked = str(page.wait_for_function(_BODY_TEXT, arg=2 * max_chars).json_value())
        return LoadedPage(
            url=page.url,
            status=None if response is None else response.status,
            text=marked[1:][:max_chars],
        )


def socket_opens(server: str, page_url: str, socket_url: str, *, timeout: float) -> bool:
    """Whether a script of the page at `page_url`, in a browser of `server`, can open a WebSocket
    to `socket_url` within `timeout` seconds.

    Raises `PageTextError` when the page does not load.
    """
    with _page(server, timeout, verify_tls=True) as page:
        page.goto(page_url, wait_until="load")
        return bool(page.evaluate(_SOCKET_OPENS, [socket_url, int(timeout * 1000)]))


@contextmanager
def _page(server: str, timeout: float, verify_tls: bool) -> Iterator[Page]:
    """A page of a fresh context in a browser of its own, which is closed at the end."""
    from playwright.sync_api import Error as PlaywrightError

    endpoint = _vetted_endpoint(server)
    with _driver()() as playwright:
        try:
            browser = playwright.chromium.connect(endpoint, timeout=timeout * 1000)
        except PlaywrightError as exc:
            detail = _reason(exc)
            reason = _NO_BROWSER if detail == _BROWSER_FAILED else f"{_NO_BROWSER}: {detail}"
            raise PageTextError(reason) from exc
        try:
            # `bypass_csp`: the policy of a page must not stop the script that reads its text.
            context = browser.new_context(
                accept_downloads=False,
                bypass_csp=True,
                ignore_https_errors=not verify_tls,
                service_workers="block",
            )
            page = context.new_page()
            page.set_default_timeout(timeout * 1000)
            yield page
        except PlaywrightError as exc:
            raise PageTextError(_reason(exc)) from exc
        finally:
            browser.close()


def _driver() -> DriverFactory:
    if _DRIVER is not None:
        return _DRIVER
    from playwright.sync_api import sync_playwright

    return sync_playwright


def _vetted_endpoint(server: str) -> str:
    """`server` with the address that passed the egress check in place of its host name."""
    url = httpx2.URL(server)
    try:
        addresses = vet_addresses(url.host, url.port or _WS_PORT, EgressLevel.PRIVATE)
    except httpcore2.ConnectError as exc:
        raise PageTextError(_NO_NAME) from exc
    return str(url.copy_with(host=addresses[0]))


def _reason(exc: Any) -> str:
    """Why a call of Playwright failed, with no URL: a timeout, the network error of Chromium, a
    server of another release, or else only that the browser failed."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

    if isinstance(exc, PlaywrightTimeoutError):
        return "TimeoutError"
    if found := _NET_ERROR.search(exc.message):
        return found.group()
    if _OTHER_RELEASE_STATUS in exc.message:
        return _OTHER_RELEASE
    return _BROWSER_FAILED


__all__ = [
    "LoadedPage",
    "install_browser_driver",
    "load_page",
    "reset_browser_driver",
    "socket_opens",
]
