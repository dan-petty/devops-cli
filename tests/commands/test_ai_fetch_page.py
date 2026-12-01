"""`devops ai fetch-page` reads the text of one page through the browser server (#3892, #8050).

`BrowserFake` stands in for the Playwright driver. The client has its own tests in
`tests/ai/test_page_text.py`: these tests cover what the command prints and how it exits.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.defaults import DEFAULT_PAGE_TEXT_MAX_CHARS
from tests.support.fakes.browser import BrowserFake

_SERVER = "ws://127.0.0.1:13000/"
_PAGE = "https://example.com/docs/page"
_TEXT = "Page title\n\nThe body of the page."


@pytest.fixture
def server(config: Callable[..., Path], browser_server: BrowserFake) -> BrowserFake:
    """The browser server behind a port-forward, with the fake browser behind it."""
    config(browser={"url": _SERVER})
    return browser_server


def test_the_output_holds_the_source_line_and_the_page_text(
    cli: Callable[..., Any], server: BrowserFake
) -> None:
    server.serve(_PAGE, _TEXT)

    result = cli("ai", "fetch-page", _PAGE)

    assert result.exit_code == 0
    assert f"Source: {_PAGE}" in result.output
    assert _TEXT in result.output
    assert result.output.index("Source:") < result.output.index("Page title")
    assert "truncated" not in result.output


def test_a_cut_text_says_so(cli: Callable[..., Any], server: BrowserFake) -> None:
    server.serve(_PAGE, "x" * (DEFAULT_PAGE_TEXT_MAX_CHARS + 10))

    result = cli("ai", "fetch-page", _PAGE)

    assert (result.exit_code, "truncated" in result.output) == (0, True)


@pytest.mark.parametrize(
    ("page", "reason"),
    [
        ("file:///etc/passwd", "Only http and https"),
        ("http://192.0.2.5/admin", "public web host"),
    ],
)
def test_a_refused_page_url_exits_non_zero_with_the_reason_and_connects_to_nothing(
    cli: Callable[..., Any], server: BrowserFake, page: str, reason: str
) -> None:
    result = cli("ai", "fetch-page", page)

    assert result.exit_code != 0
    assert reason in result.output
    assert server.started == 0


def test_an_unset_server_setting_is_named(
    cli: Callable[..., Any], config: Callable[..., Path], browser_server: BrowserFake
) -> None:
    config()

    result = cli("ai", "fetch-page", _PAGE)

    assert result.exit_code != 0
    assert "browser.url" in result.output
    assert browser_server.started == 0


def test_a_failed_fetch_exits_non_zero_with_the_status(
    cli: Callable[..., Any], server: BrowserFake
) -> None:
    server.serve(_PAGE, "busy", status=503)

    result = cli("ai", "fetch-page", _PAGE)

    assert result.exit_code != 0
    assert "HTTP 503" in result.output


def test_a_dry_run_connects_to_nothing_and_shows_the_calls(
    cli: Callable[..., Any], server: BrowserFake
) -> None:
    result = cli("ai", "fetch-page", _PAGE, "--dry-run")

    assert result.exit_code == 0
    assert server.started == 0
    assert f"WebSocket {_SERVER}" in result.output
    assert f"load {_PAGE}" in result.output


def test_a_dry_run_still_refuses_a_page_url_and_an_unset_setting(
    cli: Callable[..., Any], config: Callable[..., Path], browser_server: BrowserFake
) -> None:
    config()

    unset = cli("ai", "fetch-page", _PAGE, "--dry-run")
    refused = cli("ai", "fetch-page", "http://192.0.2.5/", "--dry-run")

    assert (unset.exit_code != 0, "browser.url" in unset.output) == (True, True)
    assert refused.exit_code != 0
    assert browser_server.started == 0
