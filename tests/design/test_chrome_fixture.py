"""The Chrome launch of the opt-in `browser` suite skips where Chrome is absent (#7616)."""

from __future__ import annotations

from pathlib import Path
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
    """The `chromium` of a Playwright driver: it records the channel and the environment of each
    launch, and it either answers with a browser or raises `error`."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.browser = object()
        self.channels: list[str] = []
        self.environments: list[dict[str, str]] = []

    def launch(self, *, channel: str, env: dict[str, str]) -> object:
        self.channels.append(channel)
        self.environments.append(env)
        if self.error is not None:
            raise self.error
        return self.browser


def _driver(chromium: _Chromium) -> Any:
    return SimpleNamespace(chromium=chromium)


def test_chrome_launch_starts_the_chrome_channel(tmp_path: Path) -> None:
    """`launch_chrome` starts the Google Chrome of the host with the channel `chrome`: it asks for
    no Chromium build of Playwright, which an install would give."""
    chromium = _Chromium()

    assert launch_chrome(_driver(chromium), tmp_path) is chromium.browser
    assert chromium.channels == ["chrome"]


def test_chrome_keeps_its_socket_in_the_given_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Chrome puts a Unix socket below `TMPDIR`, and a socket path has a limit of 107 characters.
    The `tmp_path` of a test in an xdist worker is too long for it, so Chrome gets a different
    `TMPDIR`. The other variables stay (#11122)."""
    monkeypatch.setenv("LANG", "C.UTF-8")
    chromium = _Chromium()

    launch_chrome(_driver(chromium), tmp_path / "short")

    [environment] = chromium.environments
    assert environment["TMPDIR"] == str(tmp_path / "short")
    assert environment["LANG"] == "C.UTF-8"


def test_chrome_launch_skips_where_playwright_finds_no_chrome(tmp_path: Path) -> None:
    """The error of Playwright for a host with no Google Chrome skips the test, with a reason that
    names Chrome."""
    with pytest.raises(pytest.skip.Exception, match="Google Chrome"):
        launch_chrome(_driver(_Chromium(PlaywrightError(_NOT_FOUND))), tmp_path)


def test_chrome_launch_error_of_another_kind_fails_the_test(tmp_path: Path) -> None:
    """A launch error that does not say Chrome is missing, such as a crash at start, is not a skip:
    the test sees the error."""
    crash = PlaywrightError("BrowserType.launch: Target page, context or browser has been closed")

    with pytest.raises(PlaywrightError, match="has been closed"):
        launch_chrome(_driver(_Chromium(crash)), tmp_path)
