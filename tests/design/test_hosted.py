"""Tests for hosted service UI stylesheets and token-only CSS maps (#5186)."""

from __future__ import annotations

import json
import subprocess
from typing import Any

import pytest

from devops_cli.design import HOSTED_UIS, THEME_MODES, hosted_css
from tests.support.design_tokens import PACKAGE_DESIGN_DIR
from tests.support.paths import REPO_ROOT


@pytest.mark.live("ast-grep")
def test_hosted_css_maps_have_no_color_literals() -> None:
    """Running `css-color-literal` over `css/hosted/` reports zero color-literal findings."""
    hosted_css_dir = PACKAGE_DESIGN_DIR / "css" / "hosted"
    css_files = sorted(hosted_css_dir.glob("*.css"))
    assert css_files, f"Missing hosted CSS maps under {hosted_css_dir}"
    rule_path = REPO_ROOT / ".ast-grep" / "rules" / "css-color-literal.yml"

    proc = subprocess.run(
        ["ast-grep", "scan", "--rule", str(rule_path), "--json=compact", str(hosted_css_dir)],
        capture_output=True,
        text=True,
        check=True,
    )
    findings = json.loads(proc.stdout or "[]")
    assert findings == []


def test_hosted_css_bundles_tokens_and_service_maps() -> None:
    """`hosted_css()` returns light, dark, and auto stylesheets for Argo CD and Gitea."""
    assert HOSTED_UIS == ("argocd", "gitea")

    for service in HOSTED_UIS:
        auto_css = hosted_css(service, "auto")
        light_css = hosted_css(service, "light")
        dark_css = hosted_css(service, "dark")

        for css in (auto_css, light_css, dark_css):
            assert "--color-bg:" in css
            assert "--color-fg:" in css
            assert "--color-accent:" in css
            assert "--font-family-sans:" in css

        assert "@media (prefers-color-scheme: dark)" in auto_css
        assert "@media (prefers-color-scheme: dark)" not in light_css
        assert "#ffffff" in light_css
        assert "#151514" in dark_css

    assert ".sidebar" in hosted_css("argocd", "auto")
    assert ".page__content-wrapper" in hosted_css("argocd", "auto")
    gitea_auto = hosted_css("gitea", "auto")
    assert "--color-body:" in gitea_auto
    assert "--is-dark-theme: true" in gitea_auto
    assert "--is-dark-theme: true" in hosted_css("gitea", "dark")
    assert "--is-dark-theme: true" not in hosted_css("gitea", "light")


def test_hosted_css_rejects_unknown_service_or_mode() -> None:
    """Unsupported hosted UI service names or modes raise `ValueError`."""
    assert set(THEME_MODES) == {"light", "dark"}
    bad_service: Any = "prometheus"
    bad_mode: Any = "sepia"
    with pytest.raises(ValueError, match="Unsupported hosted UI service"):
        hosted_css(bad_service, "auto")
    with pytest.raises(ValueError, match="Unsupported hosted UI theme mode"):
        hosted_css("argocd", bad_mode)
