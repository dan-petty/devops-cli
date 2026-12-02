"""The page text that the Playwright browser server gives (#8050).

`fetch_page_text` loads a page in a browser of the server and returns the text of its body.
`BrowserFake` stands in for the Playwright driver, and `DnsFake` for the resolver that vets the
address of the server.

The page URL comes from a model, so the client refuses it before it connects, and it refuses the
text of a page that ends on another kind of address. The guard is `is_loopback_or_private_host` of
`devops_cli.core.validation`, which holds `is_non_public_ip` and `is_cloud_metadata_name`: the
test owns no IP or name list of its own.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
import time_machine
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from devops_cli.ai.page_text import PageText, fetch_page_text
from devops_cli.config.defaults import DEFAULT_BROWSER_TIMEOUT_SECONDS
from devops_cli.exceptions.ai import PageTextError
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.security import SSRFBlockedError
from devops_cli.exceptions.validation import InvalidURLError
from devops_cli.telemetry.instruments import PAGE_TEXT_FETCHES_TOTAL
from tests.support.fakes.browser import BrowserFake
from tests.support.fakes.dns import DnsFake
from tests.support.fakes.otlp import FakeCollector

_SERVER_HOST = "browser.research.svc.cluster.local"
_SERVER = f"ws://{_SERVER_HOST}:3000/"
_SERVER_ADDRESS = "10.0.0.7"
_PAGE = "https://example.com/docs/page"
_PAGE_WITH_QUERY = "https://example.com/docs/page?session=private-query-value"
_TEXT = "Install\n\n    uv add example"
_NOW = datetime(2026, 11, 7, 12, 30, tzinfo=UTC)
_NOT_PUBLIC = "the page ended on an address that is not a public web page"


@pytest.fixture
def server(config: Callable[..., Path], dns: DnsFake, browser_server: BrowserFake) -> BrowserFake:
    """The browser server as the cluster addresses it, at a private address, with the fake
    browser behind it."""
    config(browser={"url": _SERVER})
    dns.add(_SERVER_HOST, _SERVER_ADDRESS)
    return browser_server


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "devops_cli.ai.page_text" and record.levelno == logging.WARNING
    ]


@time_machine.travel(_NOW, tick=False)
def test_a_fetch_loads_the_page_in_a_fresh_context_and_returns_the_text_of_its_body(
    server: BrowserFake,
) -> None:
    server.serve(_PAGE, _TEXT)

    page = fetch_page_text(_PAGE)

    assert (page, server.connects, server.visits, server.contexts, server.closed) == (
        PageText(source_url=_PAGE, text=_TEXT, fetched_at=_NOW, truncated=False),
        [f"ws://{_SERVER_ADDRESS}:3000/"],
        [_PAGE],
        [
            {
                "accept_downloads": False,
                "bypass_csp": True,
                "ignore_https_errors": False,
                "service_workers": "block",
            }
        ],
        1,
    )


def test_a_fetch_waits_for_the_browser_as_long_as_the_default_timeout(server: BrowserFake) -> None:
    server.serve(_PAGE, _TEXT)

    fetch_page_text(_PAGE)

    assert server.timeouts == [DEFAULT_BROWSER_TIMEOUT_SECONDS * 1000] * 2


def test_the_source_url_is_the_url_that_the_caller_asked_for_when_the_page_redirects(
    server: BrowserFake,
) -> None:
    server.redirect(_PAGE, "https://www.example.com/new", _TEXT)

    page = fetch_page_text(_PAGE)

    assert (page.source_url, page.text) == (_PAGE, _TEXT)


def test_a_page_that_never_stops_loading_is_read_as_it_is(server: BrowserFake) -> None:
    server.serve(_PAGE, _TEXT, idle=False)

    assert fetch_page_text(_PAGE).text == _TEXT


@pytest.mark.parametrize(
    ("text", "max_chars", "expected", "truncated"),
    [
        ("0123456789", 4, "0123", True),
        ("0123456789", 10, "0123456789", False),
        ("0123456789", 11, "0123456789", False),
        ("", 4, "", False),
        # A browser counts each of these characters as two.
        ("\U0001f6000123456789", 4, "\U0001f600012", True),
        ("\U0001f600" * 6, 4, "\U0001f600" * 4, True),
        ("a" + "\U0001f600" * 6, 4, "a" + "\U0001f600" * 3, True),
        ("\U0001f600" * 4, 4, "\U0001f600" * 4, False),
    ],
    ids=[
        "over-the-cap",
        "at-the-cap",
        "under-the-cap",
        "no-text",
        "wide-character-over-the-cap",
        "only-wide-characters-over-the-cap",
        "wide-character-at-the-cut-of-the-browser",
        "only-wide-characters-at-the-cap",
    ],
)
def test_the_text_is_cut_at_the_cap_and_says_so(
    server: BrowserFake, text: str, max_chars: int, expected: str, truncated: bool
) -> None:
    server.serve(_PAGE, text)

    page = fetch_page_text(_PAGE, max_chars=max_chars)

    assert (page.text, page.truncated) == (expected, truncated)


@pytest.mark.parametrize(
    ("page_url", "error"),
    [
        ("file:///etc/passwd", InvalidURLError),
        ("ftp://example.com/archive", InvalidURLError),
        ("javascript:alert(1)", InvalidURLError),
        ("raw:<html></html>", InvalidURLError),
        ("example.com/no-scheme", InvalidURLError),
        ("http://192.0.2.5/admin", SSRFBlockedError),
        ("http://100.64.0.1/", SSRFBlockedError),
        ("http://127.0.0.1:8080/", SSRFBlockedError),
        ("http://[::1]/", SSRFBlockedError),
        ("http://2130706433/", SSRFBlockedError),
        ("http://localhost/", SSRFBlockedError),
        ("http://169.254.169.254/latest/meta-data", SSRFBlockedError),
        ("http://metadata.google.internal/", SSRFBlockedError),
        ("http://kubernetes.default.svc/", SSRFBlockedError),
        (f"http://{_SERVER_HOST}:3000/json", SSRFBlockedError),
    ],
    ids=lambda value: value if isinstance(value, str) else value.__name__,
)
def test_a_page_url_that_is_not_a_public_web_page_is_refused_before_any_connect(
    server: BrowserFake, otlp: FakeCollector, page_url: str, error: type[Exception]
) -> None:
    with pytest.raises(error) as raised:
        fetch_page_text(page_url)

    assert (raised.type, server.started, otlp.points(PAGE_TEXT_FETCHES_TOTAL.name)) == (
        error,
        0,
        [],
    )


@pytest.mark.parametrize(
    "final_url",
    [
        "http://localhost:3000/json",
        "http://127.0.0.1:3000/json",
        "http://169.254.169.254/latest/meta-data",
        "chrome-error://chromewebdata/",
        "about:blank",
    ],
)
def test_the_text_of_a_page_that_ends_on_another_kind_of_address_is_refused(
    server: BrowserFake, otlp: FakeCollector, final_url: str
) -> None:
    server.redirect(_PAGE, final_url, "inside-text")

    with pytest.raises(PageTextError) as raised:
        fetch_page_text(_PAGE)

    assert (
        raised.value.reason,
        "inside-text" in str(raised.value),
        otlp.points(PAGE_TEXT_FETCHES_TOTAL.name),
    ) == (_NOT_PUBLIC, False, [({"result": "error"}, 1.0)])


def test_an_unset_server_url_raises_an_error_that_names_the_setting(
    config: Callable[..., Path], browser_server: BrowserFake
) -> None:
    config(browser={"url": None})

    with pytest.raises(ConfigurationError) as raised:
        fetch_page_text(_PAGE)

    assert (raised.value.key, "browser.url" in str(raised.value), browser_server.started) == (
        "browser.url",
        True,
        0,
    )


@pytest.mark.parametrize(
    "url", ["http://browser.example.com:3000/", "wss://browser.example.com/", "browser:3000"]
)
def test_a_server_url_that_is_not_a_ws_url_is_refused_when_the_settings_load(
    config: Callable[..., Path], browser_server: BrowserFake, url: str
) -> None:
    config(browser={"url": url})

    with pytest.raises(ConfigurationError) as raised:
        fetch_page_text(_PAGE)

    assert ("browser.url" in str(raised.value), browser_server.started) == (True, 0)


def test_a_server_name_that_gives_a_metadata_address_is_refused_before_any_connect(
    config: Callable[..., Path], dns: DnsFake, browser_server: BrowserFake
) -> None:
    config(browser={"url": _SERVER})
    dns.add(_SERVER_HOST, "169.254.169.254")

    with pytest.raises(SSRFBlockedError) as raised:
        fetch_page_text(_PAGE)

    assert (raised.type, browser_server.started) == (SSRFBlockedError, 0)


def test_a_server_name_that_does_not_resolve_fails_the_fetch(
    config: Callable[..., Path], dns: DnsFake, browser_server: BrowserFake
) -> None:
    config(browser={"url": _SERVER})

    with pytest.raises(PageTextError) as raised:
        fetch_page_text(_PAGE)

    assert (raised.value.reason, browser_server.started) == (
        "the name of the browser server does not resolve",
        0,
    )


def test_a_fetch_counts_ok_and_logs_nothing(
    server: BrowserFake, otlp: FakeCollector, caplog: pytest.LogCaptureFixture
) -> None:
    server.serve(_PAGE, _TEXT)

    fetch_page_text(_PAGE)

    assert (otlp.points(PAGE_TEXT_FETCHES_TOTAL.name), _warnings(caplog)) == (
        [({"result": "ok"}, 1.0)],
        [],
    )


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500])
def test_a_page_that_answers_an_error_status_gives_no_text_and_counts_the_status(
    server: BrowserFake,
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
    status: int,
) -> None:
    server.serve(_PAGE_WITH_QUERY, "error page text", status=status)

    with pytest.raises(PageTextError) as raised:
        fetch_page_text(_PAGE_WITH_QUERY)

    logged = _warnings(caplog)
    leaks = [
        text
        for text in (*logged, str(raised.value), json.dumps(raised.value.details))
        if "private-query-value" in text or "error page text" in text
    ]
    assert (raised.value.status, otlp.points(PAGE_TEXT_FETCHES_TOTAL.name), logged, leaks) == (
        status,
        [({"result": str(status)}, 1.0)],
        [f"A page fetch failed: the page answered with HTTP {status}."],
        [],
    )


def _connect_error(message: str) -> Callable[[BrowserFake], None]:
    def script(server: BrowserFake) -> None:
        server.connect_error = PlaywrightError(message)

    return script


def _page_error(error: Exception) -> Callable[[BrowserFake], None]:
    return lambda server: server.fail(_PAGE_WITH_QUERY, error)


@pytest.mark.parametrize(
    ("script", "reason"),
    [
        (
            _connect_error("BrowserType.connect: WebSocket error: connect ECONNREFUSED"),
            "no browser from the server",
        ),
        (
            _connect_error(
                "BrowserType.connect: WebSocket error: ws://10.0.0.7:3000/ 428 Precondition "
                "Required\nPlaywright version mismatch:"
            ),
            "no browser from the server: the client and the server have different Playwright "
            "releases (HTTP 428)",
        ),
        (
            _page_error(
                PlaywrightError(
                    f"Page.goto: net::ERR_NAME_NOT_RESOLVED at {_PAGE_WITH_QUERY}\nCall log:"
                )
            ),
            "net::ERR_NAME_NOT_RESOLVED",
        ),
        (
            _page_error(PlaywrightTimeoutError("Page.goto: Timeout 60000ms exceeded.")),
            "TimeoutError",
        ),
        (
            _page_error(PlaywrightError(f"Page.goto: Download is starting {_PAGE_WITH_QUERY}")),
            "the browser failed",
        ),
    ],
    ids=["refused", "other-release", "no-name", "timeout", "other"],
)
def test_a_browser_failure_counts_error_and_logs_a_reason_without_the_url(
    server: BrowserFake,
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
    script: Callable[[BrowserFake], None],
    reason: str,
) -> None:
    script(server)

    with pytest.raises(PageTextError) as raised:
        fetch_page_text(_PAGE_WITH_QUERY)

    assert (
        raised.value.status,
        otlp.points(PAGE_TEXT_FETCHES_TOTAL.name),
        _warnings(caplog),
        server.closed,
    ) == (
        None,
        [({"result": "error"}, 1.0)],
        [f"A page fetch failed: {reason}."],
        0 if server.connect_error else 1,
    )
