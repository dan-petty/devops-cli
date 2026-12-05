"""Tests for Textual dashboard dark/light token themes and status dot words (#4748)."""

from __future__ import annotations

import pytest
from textual.content import Content

from devops_cli.config.settings import Settings
from devops_cli.ui.dashboard import DashboardApp
from devops_cli.ui.projections import (
    CONST_STATUS_DOT_ERROR,
    CONST_STATUS_DOT_OK,
    CONST_STATUS_DOT_WARN,
)

pytestmark = pytest.mark.usefixtures("keyring_store")


@pytest.mark.usefixtures("empty_docker_engine")
async def test_dashboard_app_registers_devops_themes_and_honors_setting() -> None:
    """DashboardApp defaults to devops-dark and switches to devops-light via config."""
    assert Settings().ui.theme == "dark"
    dark_app = DashboardApp(refresh_interval=0)
    async with dark_app.run_test():
        assert dark_app.theme == "devops-dark"

    light_settings = Settings(ui={"theme": "light"})
    assert light_settings.ui.theme == "light"
    light_app = DashboardApp(refresh_interval=0, theme_mode=light_settings.ui.theme)
    async with light_app.run_test():
        assert light_app.theme == "devops-light"


def _words_of(dot: str) -> list[str]:
    """The words of a status dot outside its Textual markup, with the dot glyph left out."""
    return [token for token in Content.from_markup(dot).plain.split() if token.isalpha()]


def test_each_status_dot_carries_a_word_that_no_other_dot_has() -> None:
    """Color is never the only sign of a state: each Textual status dot has a word (#4748)."""
    words = [
        _words_of(dot)
        for dot in (CONST_STATUS_DOT_OK, CONST_STATUS_DOT_WARN, CONST_STATUS_DOT_ERROR)
    ]

    assert all(words)
    assert len({tuple(each) for each in words}) == len(words)
