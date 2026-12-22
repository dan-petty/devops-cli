"""Tests for hosted service UI stylesheets and token-only CSS maps (#5186, #10920)."""

from __future__ import annotations

import re
from typing import Any, Final

import pytest
from coloraide import Color
from playwright.sync_api import Page

from devops_cli.design import HOSTED_UIS, THEME_MODES, HostedService, hosted_css, tokens
from devops_cli.exceptions.validation import ValidationError
from tests.support.design_tokens import DESIGN_SPEC, PACKAGE_DESIGN_DIR, css_name
from tests.support.markdown_tables import tables

_VAR_NAME = re.compile(r"var\(--([a-z0-9-]+)\)")
_LAYER_HEADER: Final[list[str]] = ["Token", "Light", "Dark", "Use"]
_HOSTED_PHOSPHOR_HEADER: Final[list[str]] = ["Token", "Argo CD", "Gitea", "Homepage"]
# The option of each UI that takes the bundle, as the section "Hosted service UIs" names it.
_UPSTREAM_OPTIONS: Final[tuple[str, ...]] = ("`ui.cssurl`", "`header.tmpl`", "`custom.css`")
# The code view variable and the nine console variables of Gitea 1.25 to 28
# (`web_src/css/themes/theme-gitea-light.css`), each with the token that the map gives it.
_GITEA_SCREEN: Final[dict[str, str]] = {
    "--color-code-bg": "color-screen",
    "--color-console-bg": "color-screen",
    "--color-console-fg": "color-fg",
    "--color-console-fg-subtle": "color-fg-muted",
    "--color-console-link": "color-accent",
    "--color-console-border": "color-border",
    "--color-console-hover-bg": "color-surface",
    "--color-console-active-bg": "color-border",
    "--color-console-menu-bg": "color-surface",
    "--color-console-menu-border": "color-border-strong",
}
# For each UI: the attribute of the root element that selects the theme (`{theme}` is `light` or
# `dark`), the element that shows the selected state, the rule of the upstream stylesheet that
# sets its color, the token of the background that the map gives the element, and the token of
# its left border. The sources are Argo CD v3.6.7 (`ui/src/app/sidebar/sidebar.scss`), Gitea
# v28.5.0 (`web_src/css/modules/menu.css`) and Homepage v2.9.1 (`src/components/tab.jsx`). The
# upstream rule comes after the bundle, so the rule of the map wins by its selector and not by
# its place.
_SELECTED_STATES: Final[dict[HostedService, tuple[str, str, str, str, str]]] = {
    "argocd": (
        "",
        '<div class="sidebar"><a class="sidebar__nav-item sidebar__nav-item--active" href="#">'
        "Applications</a></div>",
        ".sidebar__nav-item--active { color: white; }"
        " .sidebar__nav-item--active:hover, .sidebar__nav-item--active:focus { color: white; }",
        "color-bg",
        "color-phosphor",
    ),
    "gitea": (
        'data-theme="gitea-auto"',
        '<div class="ui secondary pointing menu"><a class="active item" href="#">Code</a></div>',
        ".ui.secondary.pointing.menu .active.item, .ui.secondary.pointing.menu .active.item:hover"
        " { color: var(--color-text-dark); }",
        "",
        "",
    ),
    "homepage": (
        'class="{theme}"',
        '<ul><li role="presentation" class="text-theme-700"><button id="one-tab" type="button"'
        ' role="tab" aria-selected="true" class="bg-theme-300/20">One</button></li></ul>',
        ".text-theme-700 { color: rgb(68 64 60); }"
        " .bg-theme-300\\/20 { background-color: rgb(214 211 209 / 0.2); }",
        "color-surface",
        "",
    ),
}


def _phosphor_colors() -> list[str]:
    """The CSS name of each color token of the phosphor layer (docs/DESIGN.md, "Tokens of the
    layer")."""
    rows = next(rows for header, *rows in tables(DESIGN_SPEC) if header == _LAYER_HEADER)
    return [
        css_name(name.strip("`")) for name, *_cells in rows if name.strip("`").startswith("color.")
    ]


def _hosted_section() -> str:
    """The text of the section "Hosted service UIs" of the design spec."""
    text = DESIGN_SPEC.read_text(encoding="utf-8")
    return text.partition("\n## Hosted service UIs\n")[2].partition("\n## ")[0]


def _map_text(service: HostedService) -> str:
    """The hand-written map of a hosted UI, with no comments."""
    text = (PACKAGE_DESIGN_DIR / "css" / "hosted" / f"{service}.css").read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)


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


def test_each_hosted_bundle_holds_each_phosphor_color_of_each_theme() -> None:
    """Each bundle declares the nine color variables of the phosphor layer with the built value
    of each theme that it serves (#10920)."""
    colors = _phosphor_colors()
    bundles: dict[str, tuple[str, ...]] = {
        hosted_css("argocd", "auto"): THEME_MODES,
        hosted_css("argocd", "light"): ("light",),
        hosted_css("argocd", "dark"): ("dark",),
        hosted_css("gitea"): THEME_MODES,
        hosted_css("homepage"): THEME_MODES,
    }
    absent = [
        (theme, name)
        for css, themes in bundles.items()
        for theme in themes
        for name in colors
        if f"--{name}: {tokens(theme)[name]};" not in css
    ]

    assert (len(colors), len(bundles), absent) == (9, 5, [])


def test_each_hosted_map_reads_the_phosphor_colors_that_the_spec_lists() -> None:
    """The table of the section "Hosted service UIs" has one row for each color of the phosphor
    layer. A cell names the part of the UI that shows the color, and `-` when the option of the
    UI cannot show it. Each map reads the colors of its column, and no other color of the layer."""
    colors = _phosphor_colors()
    section = _hosted_section()
    rows = next(rows for header, *rows in tables(DESIGN_SPEC) if header == _HOSTED_PHOSPHOR_HEADER)
    listed = {
        service: {
            css_name(row[0].strip("`")) for row in rows if row[column].strip() not in ("", "-")
        }
        for column, service in enumerate(HOSTED_UIS, start=1)
    }
    read = {
        service: set(_VAR_NAME.findall(_map_text(service))) & set(colors) for service in HOSTED_UIS
    }

    assert [css_name(row[0].strip("`")) for row in rows] == colors
    assert [option for option in _UPSTREAM_OPTIONS if option not in section] == []
    assert (listed, read) == (
        {
            "argocd": {"color-phosphor"},
            "gitea": {"color-phosphor", "color-screen"},
            "homepage": {"color-phosphor"},
        },
        listed,
    )


def test_the_gitea_map_puts_the_screen_behind_the_console_and_the_code_view_only() -> None:
    """Of the variables that the Gitea map sets, only `--color-console-bg` and `--color-code-bg`
    take `color.screen`. The map sets each of the nine console variables to its token, so no
    console text and no console border keeps a color that Gitea made for another background."""
    declared = dict(
        re.findall(
            r"^\s*(--[a-z0-9-]+):\s*var\(--([a-z0-9-]+)\);", _map_text("gitea"), re.MULTILINE
        )
    )

    assert (
        sorted(name for name, token in declared.items() if token == "color-screen"),
        {name: declared.get(name) for name in _GITEA_SCREEN},
    ) == (["--color-code-bg", "--color-console-bg"], _GITEA_SCREEN)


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


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_gitea_stylesheet_computes_properties_per_theme_and_preserves_tritanopia_focus(
    chrome_page: Page,
) -> None:
    """Gitea override defines every mapped property for base themes and leaves color-vision themes intact."""
    gitea_css = hosted_css("gitea")
    map_text = (PACKAGE_DESIGN_DIR / "css" / "hosted" / "gitea.css").read_text(encoding="utf-8")
    mapped_properties = re.findall(r"^\s*(--[a-z0-9-]+):", map_text, re.MULTILINE)
    assert mapped_properties

    page = chrome_page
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


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_selected_state_of_each_hosted_ui_shows_the_phosphor_color_in_both_themes(
    chrome_page: Page,
) -> None:
    """The open page of the Argo CD sidebar, the open tab of Gitea and the selected tab of
    Homepage have `color.phosphor`, also under the pointer and with the focus, and also when the
    rule of the upstream stylesheet comes after the bundle. The left border of the Argo CD item
    has the same color. The background that the map gives the element keeps the text at 4.5:1 or
    more."""
    page = chrome_page
    read = (
        "(selector) => { const style = getComputedStyle(document.querySelector(selector));"
        " return [style.color, style.backgroundColor, style.borderLeftColor]; }"
    )

    def as_hex(color: str) -> str:
        return Color(color).convert("srgb").to_string(hex=True)

    found: dict[tuple[str, str], dict[str, str]] = {}
    expected: dict[tuple[str, str], dict[str, str]] = {}
    ratios: dict[tuple[str, str], float] = {}
    for service, (root, markup, upstream, background, border) in _SELECTED_STATES.items():
        selector = "a" if service != "homepage" else "button"
        for theme in THEME_MODES:
            page.emulate_media(color_scheme=theme)
            page.mouse.move(0, 0)
            page.set_content(
                f"<!doctype html><html {root.format(theme=theme)}><head>"
                f"<style>{hosted_css(service)}</style><style>{upstream}</style></head>"
                f"<body>{markup}</body></html>"
            )
            color, fill, edge = page.evaluate(read, selector)
            page.hover(selector)
            under_pointer = page.evaluate(read, selector)[0]
            page.mouse.move(0, 0)
            page.focus(selector)
            with_focus = page.evaluate(read, selector)[0]
            values = tokens(theme)
            phosphor = str(values["color-phosphor"])
            found[service, theme] = {
                "color": as_hex(color),
                "hover": as_hex(under_pointer),
                "focus": as_hex(with_focus),
                "background": as_hex(fill) if background else "",
                "border": as_hex(edge) if border else "",
            }
            expected[service, theme] = {
                "color": phosphor,
                "hover": phosphor,
                "focus": phosphor,
                "background": str(values[background]) if background else "",
                "border": str(values[border]) if border else "",
            }
            if background:
                ratios[service, theme] = Color(color).contrast(fill, method="wcag21")

    assert (found, {key: ratio for key, ratio in ratios.items() if ratio < 4.5}) == (expected, {})
    assert len(ratios) == 4
