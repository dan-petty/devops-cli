"""The Playwright driver faked for tests, and the `browser_server` fixture that installs it.

`BrowserFake` stands in for `sync_playwright` under `devops_cli.ai.page_browser`: it answers the
calls of the client that the product makes (connect, new context, new page, goto, wait for the page,
wait for a function, evaluate and close) and records them. It raises the error classes of
Playwright, with the message forms that a Playwright 1.65 client gives.

A test scripts what each URL gives with `serve`, `fail` and `redirect`, and what each other URL
gives with `serve_all`. Without that, a URL that the test did not script fails as a name that does
not resolve. A page opens a socket only when the test names the
pair of the page URL and the socket URL in `open_sockets`.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from devops_cli.ai.page_browser import install_browser_driver, reset_browser_driver


@dataclass(frozen=True)
class FakePage:
    """What the browser shows for one URL: the final URL, the status and the text of the body.
    `error` is the message of the navigation failure, and `idle` is false for a page that never
    stops loading."""

    final_url: str
    status: int | None = 200
    text: str = ""
    error: Exception | None = None
    idle: bool = True


@dataclass(frozen=True)
class _Response:
    status: int


@dataclass(frozen=True)
class _Handle:
    value: str

    def json_value(self) -> str:
        return self.value


@dataclass
class BrowserFake:
    """The browser server and its client. `connects` holds the endpoint of each connect, `visits`
    each URL that a page went to, `contexts` the options of each context, and `closed` counts the
    browsers that were closed."""

    pages: dict[str, FakePage] = field(default_factory=dict)
    # What each URL that `pages` does not hold gives, on that URL.
    other: FakePage | None = None
    open_sockets: set[tuple[str, str]] = field(default_factory=set)
    connect_error: Exception | None = None
    connects: list[str] = field(default_factory=list)
    visits: list[str] = field(default_factory=list)
    contexts: list[dict[str, Any]] = field(default_factory=list)
    timeouts: list[float] = field(default_factory=list)
    closed: int = 0
    started: int = 0

    def serve(self, url: str, text: str, *, status: int = 200, idle: bool = True) -> None:
        self.pages[url] = FakePage(url, status, text, idle=idle)

    def serve_all(self, text: str, *, status: int = 200) -> None:
        self.other = FakePage("", status, text)

    def redirect(self, url: str, final_url: str, text: str) -> None:
        self.pages[url] = FakePage(final_url, 200, text)

    def fail(self, url: str, error: Exception) -> None:
        self.pages[url] = FakePage(url, error=error)

    @contextmanager
    def driver(self) -> Iterator[_Playwright]:
        self.started += 1
        yield _Playwright(self)


@dataclass
class _Playwright:
    fake: BrowserFake

    @property
    def chromium(self) -> _BrowserType:
        return _BrowserType(self.fake)


@dataclass
class _BrowserType:
    fake: BrowserFake

    def connect(self, endpoint: str, *, timeout: float) -> _Browser:
        self.fake.connects.append(endpoint)
        self.fake.timeouts.append(timeout)
        if self.fake.connect_error is not None:
            raise self.fake.connect_error
        return _Browser(self.fake)


@dataclass
class _Browser:
    fake: BrowserFake

    def new_context(self, **options: Any) -> _Context:
        self.fake.contexts.append(options)
        return _Context(self.fake)

    def close(self) -> None:
        self.fake.closed += 1


@dataclass
class _Context:
    fake: BrowserFake

    def new_page(self) -> _Page:
        return _Page(self.fake)


@dataclass
class _Page:
    fake: BrowserFake
    url: str = "about:blank"
    _shown: FakePage | None = None

    def set_default_timeout(self, timeout: float) -> None:
        self.fake.timeouts.append(timeout)

    def goto(self, url: str, *, wait_until: str) -> _Response | None:
        assert wait_until == "load"
        self.fake.visits.append(url)
        shown = self.fake.pages.get(url)
        if shown is None and self.fake.other is not None:
            shown = replace(self.fake.other, final_url=url)
        if shown is None:
            raise PlaywrightError(f"Page.goto: net::ERR_NAME_NOT_RESOLVED at {url}")
        if shown.error is not None:
            raise shown.error
        self._shown, self.url = shown, shown.final_url
        return None if shown.status is None else _Response(shown.status)

    def wait_for_load_state(self, state: str, *, timeout: float) -> None:
        assert state == "networkidle"
        if self._shown is not None and not self._shown.idle:
            raise PlaywrightTimeoutError(f"Timeout {timeout:.0f}ms exceeded.")

    def wait_for_function(self, expression: str, *, arg: int) -> _Handle:
        """The text of the body, cut at `arg` UTF-16 code units as the `slice` of a browser cuts
        it, after the mark that the script puts first."""
        assert "innerText" in expression
        text = self._shown.text if self._shown is not None else ""
        units = text.encode("utf-16-le")[: 2 * arg]
        return _Handle("=" + units.decode("utf-16-le", "surrogatepass"))

    def evaluate(self, expression: str, arg: list[Any]) -> bool:
        assert "WebSocket" in expression
        return (self.url, arg[0]) in self.fake.open_sockets


@pytest.fixture
def browser_server() -> Iterator[BrowserFake]:
    """A `BrowserFake` installed as the Playwright driver of the page browser."""
    fake = BrowserFake()
    install_browser_driver(fake.driver)
    yield fake
    reset_browser_driver()
