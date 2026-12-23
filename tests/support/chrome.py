"""Google Chrome for the Playwright layout tests of the opt-in `browser` suite (#7616, #8639).

The tests of the suite run in the job `Browser` of `ci.yml`, on a stock GitHub-hosted runner that
holds Google Chrome. No workflow step and no make target installs a browser, so Playwright
starts that Chrome with the channel `chrome`, and `playwright install` never runs. The
devcontainer and the runner Job pod hold no Chrome. A test that asks for `chrome_page` skips there,
and a skipped test never counts as a pass: the log of the job `Browser` shows the tests as passed.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from playwright.sync_api import Browser, Page, Playwright, sync_playwright
from playwright.sync_api import Error as PlaywrightError

CHROME_CHANNEL: Final[str] = "chrome"
# Playwright words the error of a channel with no installed browser as: Chromium distribution
# 'chrome' is not found at /opt/google/chrome/chrome. Any other launch error is a real fault.
_CHROME_ABSENT: Final[str] = "is not found"


def launch_chrome(playwright: Playwright, temp_dir: Path) -> Browser:
    """Start Google Chrome with the Playwright channel `chrome`, and skip the test when Playwright
    reports that Chrome is not found. A launch error of another kind goes up to the test.

    Chrome puts a Unix socket below `temp_dir`, so the path of that folder must be short (#11122)."""
    try:
        return playwright.chromium.launch(
            channel=CHROME_CHANNEL, env={**os.environ, "TMPDIR": str(temp_dir)}
        )
    except PlaywrightError as error:
        if _CHROME_ABSENT not in str(error):
            raise
        pytest.skip(f"Google Chrome (Playwright channel {CHROME_CHANNEL!r}) is not installed.")


@pytest.fixture
def chrome_page(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Page]:
    """A new page of a new context of Google Chrome, closed when the test ends."""
    with sync_playwright() as playwright:
        browser = launch_chrome(playwright, tmp_path_factory.getbasetemp())
        try:
            context = browser.new_context()
            try:
                yield context.new_page()
            finally:
                context.close()
        finally:
            browser.close()
