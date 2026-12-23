"""Google Chrome for the Playwright layout tests of the opt-in `browser` suite (#7616, #8639).

The tests of the suite run in the job `Browser` of `ci.yml`, on a stock GitHub-hosted runner that
holds Google Chrome. No workflow step and no make target installs a browser, so Playwright
starts that Chrome with the channel `chrome`, and `playwright install` never runs. The
devcontainer and the runner Job pod hold no Chrome. A test that asks for `chrome_page` skips there,
and a skipped test never counts as a pass: the log of the job `Browser` shows the tests as passed.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Final

import pytest
from playwright.sync_api import Browser, Page, Playwright, sync_playwright
from playwright.sync_api import Error as PlaywrightError

CHROME_CHANNEL: Final[str] = "chrome"
# Playwright words the error of a channel with no installed browser as: Chromium distribution
# 'chrome' is not found at /opt/google/chrome/chrome. Any other launch error is a real fault.
_CHROME_ABSENT: Final[str] = "is not found"


def launch_chrome(playwright: Playwright) -> Browser:
    """Start Google Chrome with the Playwright channel `chrome`, and skip the test when Playwright
    reports that Chrome is not found. A launch error of another kind goes up to the test."""
    try:
        return playwright.chromium.launch(channel=CHROME_CHANNEL)
    except PlaywrightError as error:
        if _CHROME_ABSENT not in str(error):
            raise
        pytest.skip(f"Google Chrome (Playwright channel {CHROME_CHANNEL!r}) is not installed.")


@pytest.fixture(scope="session")
def chrome() -> Iterator[Browser]:
    """One Google Chrome for all browser tests of the process. The start of Playwright and Chrome
    takes most of the time of a short test (#11122)."""
    with sync_playwright() as playwright:
        browser = launch_chrome(playwright)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def chrome_page(chrome: Browser) -> Iterator[Page]:
    """A new page of a new context of Google Chrome, closed when the test ends. A context shares no
    cookie, no storage and no cache with a different context."""
    context = chrome.new_context()
    try:
        yield context.new_page()
    finally:
        context.close()
