"""Tests for roles.ini parity, grafana_color, and token-driven Textual themes (#4748)."""

from __future__ import annotations

import configparser
from importlib.resources import files

import pytest

from devops_cli import design


def test_roles_ini_status_keys_equal_design_tokens() -> None:
    """Status keys in roles.ini [styles] and [grafana] match token status roles 1:1."""
    parser = configparser.ConfigParser()
    parser.read_string(files("devops_cli.design").joinpath("roles.ini").read_text(encoding="utf-8"))

    token_status_roles = {
        key.removeprefix("color-status-")
        for key in design.tokens("dark")
        if key.startswith("color-status-") and not key.endswith("-bg")
    }
    style_status_roles = {
        key.removeprefix("status.") for key in parser["styles"] if key.startswith("status.")
    }
    grafana_roles = set(parser["grafana"].keys())

    assert style_status_roles == token_status_roles
    assert grafana_roles == token_status_roles


def test_grafana_color_returns_expected_names() -> None:
    """grafana_color maps status roles to the Grafana theme color names."""
    assert (
        design.grafana_color("ok"),
        design.grafana_color("warn"),
        design.grafana_color("error"),
        design.grafana_color("info"),
    ) == ("text", "semi-dark-orange", "red", "text")

    with pytest.raises(KeyError, match="unknown"):
        design.grafana_color("unknown")


def test_textual_theme_maps_dark_and_light_tokens() -> None:
    """textual_theme('dark'|'light') maps design tokens onto Textual Theme fields."""
    dark_theme = design.textual_theme("dark")
    light_theme = design.textual_theme("light")
    dark_tokens = design.tokens("dark")
    light_tokens = design.tokens("light")

    assert (dark_theme.name, dark_theme.dark, light_theme.name, light_theme.dark) == (
        "devops-dark",
        True,
        "devops-light",
        False,
    )
    for theme_obj, tok in ((dark_theme, dark_tokens), (light_theme, light_tokens)):
        assert theme_obj.primary == tok["color-accent"]
        assert theme_obj.warning == tok["color-status-warn"]
        assert theme_obj.error == tok["color-status-error"]
        assert theme_obj.success == tok["color-status-ok"]
        assert theme_obj.foreground == tok["color-fg"]
        assert theme_obj.background == tok["color-bg"]
        assert theme_obj.surface == tok["color-surface"]
        assert theme_obj.panel == tok["color-surface"]
