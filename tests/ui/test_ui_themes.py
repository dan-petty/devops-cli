"""Tests for Textual dashboard dark/light token themes and status dot words (#4748)."""

from __future__ import annotations

import pytest

from devops_cli.config.settings import Settings
from devops_cli.ui.dashboard import DashboardApp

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
