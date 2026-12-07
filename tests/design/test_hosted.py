"""Tests for hosted service UI stylesheets and token-only CSS maps (#5186)."""

from __future__ import annotations

import json
import re
import subprocess
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from devops_cli.design import HOSTED_UIS, THEME_MODES, hosted_css
from devops_cli.exceptions.validation import ValidationError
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
    """`hosted_css()` returns light/dark/auto for Argo CD and auto-only bundles for Gitea and Homepage."""
    assert HOSTED_UIS == ("argocd", "gitea", "homepage")

    argocd_auto = hosted_css("argocd", "auto")
    argocd_light = hosted_css("argocd", "light")
    argocd_dark = hosted_css("argocd", "dark")
    for css in (argocd_auto, argocd_light, argocd_dark):
        assert "--color-bg:" in css
        assert "--color-fg:" in css
        assert "--color-accent:" in css
        assert "--font-family-sans:" in css

    assert "@media (prefers-color-scheme: dark)" in argocd_auto
    assert "@media (prefers-color-scheme: dark)" not in argocd_light
    assert "#ffffff" in argocd_light
    assert "#151514" in argocd_dark
    assert ".sidebar" in argocd_auto
    assert ".page__content-wrapper" in argocd_auto

    gitea_auto = hosted_css("gitea")
    assert gitea_auto == hosted_css("gitea", "auto")
    assert "--color-body:" in gitea_auto
    assert "--color-border: var(--color-border)" not in gitea_auto
    assert "--color-secondary: var(--color-border)" in gitea_auto
    assert "@import" not in gitea_auto
    assert "--is-dark-theme" not in gitea_auto
    assert 'html[data-theme="gitea-light"]' in gitea_auto
    assert 'html[data-theme="gitea-dark"]' in gitea_auto
    assert 'html[data-theme="gitea-auto"]' in gitea_auto
    assert "@media (prefers-color-scheme: dark)" in gitea_auto
    assert not (PACKAGE_DESIGN_DIR / "hosted" / "gitea-light.css").exists()
    assert not (PACKAGE_DESIGN_DIR / "hosted" / "gitea-dark.css").exists()

    homepage_auto = hosted_css("homepage")
    assert homepage_auto == hosted_css("homepage", "auto")
    assert "--color-bg:" in homepage_auto
    assert "--color-fg:" in homepage_auto
    assert "--color-accent:" in homepage_auto
    assert "--font-family-sans:" in homepage_auto
    assert "html.dark {" in homepage_auto
    assert "#ffffff" in homepage_auto
    assert "#151514" in homepage_auto
    assert ".service-card" in homepage_auto


def test_hosted_css_rejects_unknown_service_or_mode() -> None:
    """Unsupported hosted UI service names or modes raise `ValidationError`."""
    assert set(THEME_MODES) == {"light", "dark"}
    bad_service: Any = "prometheus"
    bad_mode: Any = "sepia"
    with pytest.raises(ValidationError, match="Unsupported hosted UI service"):
        hosted_css(bad_service, "auto")
    with pytest.raises(ValidationError, match="Unsupported hosted UI theme mode"):
        hosted_css("argocd", bad_mode)
    for service in ("gitea", "homepage"):
        for mode in ("light", "dark"):
            with pytest.raises(ValidationError, match="Unsupported hosted UI theme mode"):
                hosted_css(service, mode)  # type: ignore[arg-type]


@pytest.mark.live("google-chrome", "node")
def test_gitea_stylesheet_computes_properties_per_theme_and_preserves_tritanopia_focus() -> None:
    """Gitea override defines every mapped property for base themes and leaves color-vision themes intact."""
    gitea_css = hosted_css("gitea")
    map_text = (PACKAGE_DESIGN_DIR / "css" / "hosted" / "gitea.css").read_text(encoding="utf-8")
    mapped_properties = re.findall(r"^\s*(--[a-z0-9-]+):", map_text, re.MULTILINE)
    assert mapped_properties

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="chrome")
        except PlaywrightError as exc:
            pytest.skip(f"Chrome browser unavailable in this environment: {exc}")
        try:
            context = browser.new_context()
            try:
                page = context.new_page()
                for theme, scheme in (
                    ("gitea-light", "light"),
                    ("gitea-dark", "dark"),
                    ("gitea-auto", "light"),
                    ("gitea-auto", "dark"),
                ):
                    page.emulate_media(color_scheme=scheme)  # type: ignore[arg-type]
                    page.set_content(
                        f"<!doctype html><html data-theme='{theme}'><head><style>{gitea_css}</style></head><body><input type='text'></body></html>"
                    )
                    values: dict[str, str] = page.evaluate(
                        "(props) => Object.fromEntries(props.map((p) => [p, getComputedStyle(document.documentElement).getPropertyValue(p).trim()]))",
                        mapped_properties,
                    )
                    missing = [prop for prop, val in values.items() if not val]
                    assert missing == [], f"{theme} ({scheme}) missing properties: {missing}"

                page.emulate_media(color_scheme="light")
                page.set_content(
                    f"<!doctype html><html data-theme='gitea-light-tritanopia'><head><style>{gitea_css}</style></head><body><input type='text'></body></html>"
                )
                body_color = page.evaluate(
                    "() => getComputedStyle(document.documentElement).getPropertyValue('--color-body').trim()"
                )
                assert body_color == ""
                page.keyboard.press("Tab")
                outline_style = page.evaluate(
                    "() => getComputedStyle(document.querySelector('input')).outlineStyle"
                )
                assert outline_style != "none"
            finally:
                context.close()
        finally:
            browser.close()
