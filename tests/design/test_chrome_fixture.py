"""The Chrome launch of the opt-in `browser` suite skips where Chrome is absent (#7616)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError

from tests.support.chrome import launch_chrome

_NOT_FOUND = (
    "BrowserType.launch: Chromium distribution 'chrome' is not found at /opt/google/chrome/chrome\n"
    'Run "playwright install chrome"'
)


class _Chromium:
    """The `chromium` of a Playwright driver: it records the channel of each launch, and it either
    answers with a browser or raises `error`."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.browser = object()
        self.channels: list[str] = []

    def launch(self, *, channel: str) -> object:
        self.channels.append(channel)
        if self.error is not None:
            raise self.error
        return self.browser


def _driver(chromium: _Chromium) -> Any:
    return SimpleNamespace(chromium=chromium)


def test_chrome_launch_starts_the_chrome_channel() -> None:
    """`launch_chrome` starts the Google Chrome of the host with the channel `chrome`: it asks for
    no Chromium build of Playwright, which an install would give."""
    chromium = _Chromium()

    assert launch_chrome(_driver(chromium)) is chromium.browser
    assert chromium.channels == ["chrome"]


def test_chrome_launch_skips_where_playwright_finds_no_chrome() -> None:
    """The error of Playwright for a host with no Google Chrome skips the test, with a reason that
    names Chrome."""
    with pytest.raises(pytest.skip.Exception, match="Google Chrome"):
        launch_chrome(_driver(_Chromium(PlaywrightError(_NOT_FOUND))))


def test_chrome_launch_error_of_another_kind_fails_the_test() -> None:
    """A launch error that does not say Chrome is missing, such as a crash at start, is not a skip:
    the test sees the error."""
    crash = PlaywrightError("BrowserType.launch: Target page, context or browser has been closed")

    with pytest.raises(PlaywrightError, match="has been closed"):
        launch_chrome(_driver(_Chromium(crash)))
