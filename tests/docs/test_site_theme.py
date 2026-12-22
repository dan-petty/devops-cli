"""The phosphor page frame of the Zensical docs site: the site settings, the theme stylesheet and
the override templates (#10918). The layout check of the built site is
`.github/scripts/docs_theme_check.py`."""

from __future__ import annotations

import re
import tomllib

import pytest

from devops_cli.design import ThemeMode, tokens
from tests.support.paths import REPO_ROOT

THEME_CSS = REPO_ROOT / "docs/assets/css/site/theme.css"
TOKEN_CSS = REPO_ROOT / "docs/assets/css"
OVERRIDES = REPO_ROOT / "overrides"
PHOSPHOR_CSS = "docs/assets/css/phosphor.css"

_DECLARATION = re.compile(r"^\s*(--[\w-]+):\s*([^;]+);", re.MULTILINE)
_REM = re.compile(r"-?[\d.]+rem")
_COLOR_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba|hsl|hsla|oklch|oklab)\(")
_MEDIA_WIDTH = re.compile(r"@media[^{]*?\(\s*(?:min|max)-width:\s*([^)]+)\)")


def _theme_css() -> str:
    return re.sub(r"/\*.*?\*/", "", THEME_CSS.read_text(encoding="utf-8"), flags=re.DOTALL)


def _rem_tokens(name: str) -> list[str]:
    """Each token of one token CSS file with a length in rem, without the breakpoints: a
    breakpoint is the width of an `@media` rule, and the root font size does not change it."""
    declared = dict(_DECLARATION.findall((TOKEN_CSS / name).read_text(encoding="utf-8")))
    sized = {token for token, value in declared.items() if _REM.fullmatch(value.strip())}
    refer = {
        token
        for token, value in declared.items()
        if (match := re.fullmatch(r"var\((--[\w-]+)\)", value.strip())) and match[1] in sized
    }
    return sorted(token for token in sized | refer if not token.startswith("--breakpoint-"))


def test_the_site_loads_the_phosphor_stylesheet_between_the_tokens_and_the_theme() -> None:
    """`phosphor.css` reads the tokens, and `theme.css` sets the frame with its classes."""
    settings = tomllib.loads((REPO_ROOT / "zensical.toml").read_text(encoding="utf-8"))

    assert settings["project"]["extra_css"] == [
        "docs/assets/css/tokens-base.css",
        "docs/assets/css/tokens-light.css",
        "docs/assets/css/tokens-dark-docs.css",
        PHOSPHOR_CSS,
        "docs/assets/css/site/theme.css",
    ]
    assert not (REPO_ROOT / PHOSPHOR_CSS).exists()


def test_the_theme_stylesheet_holds_no_color_literal() -> None:
    """Each color of the frame is a token."""
    assert _COLOR_LITERAL.findall(_theme_css()) == []


def test_the_theme_stylesheet_uses_only_the_two_breakpoints() -> None:
    """The `@media` widths are `breakpoint.md` (40rem) and `breakpoint.lg` (75rem)."""
    assert {width.strip() for width in _MEDIA_WIDTH.findall(_theme_css())} <= {"40rem", "75rem"}


@pytest.mark.parametrize("name", ["tokens-base.css", "tokens-light.css", "tokens-dark-docs.css"])
def test_the_theme_stylesheet_gives_each_rem_token_its_size_in_px(name: str) -> None:
    """The theme of the site sets the root font size to 125 %. The stylesheet divides each token
    with a length in rem by 1.25 for the elements of the page, so that a component of
    `phosphor.css` has the size that the token gives in px."""
    css = _theme_css()
    tokens = _rem_tokens(name)

    assert tokens
    missing = [
        token
        for token in tokens
        if f"--docs-{token[2:]}: calc(var({token}) / 1.25);" not in css
        or f"{token}: var(--docs-{token[2:]});" not in css
    ]
    assert missing == []


def test_the_theme_stylesheet_keeps_the_root_font_size_at_125_percent() -> None:
    """The theme has a larger root font size from 1600 px. One size keeps the division right."""
    assert re.search(r"\bhtml\s*\{\s*font-size:\s*125%;\s*\}", _theme_css())


@pytest.mark.parametrize(
    ("template", "parts"),
    [
        ("partials/logo.html", ("phosphor-menu__brand", "phosphor-menu__cursor")),
        ("main.html", ("phosphor-rule", "phosphor-rule__kicker", "phosphor-rule__prompt")),
        ("404.html", ("phosphor-not-found", "phosphor-screen")),
        ("partials/copyright.html", ("phosphor-button-88x31",)),
    ],
)
def test_an_override_template_holds_its_parts_of_the_frame(
    template: str, parts: tuple[str, ...]
) -> None:
    """The brand with its cursor, the section rule with its kicker, the 404 page and the 88x31
    button use the classes of `phosphor.css`."""
    text = (OVERRIDES / template).read_text(encoding="utf-8")

    assert [part for part in parts if part not in re.findall(r"[\w-]+", text)] == []


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_text_of_a_code_block_passes_the_contrast_on_a_screen_panel(mode: ThemeMode) -> None:
    """A code block is a screen panel, so its text is on `color.screen` and on `color.band`.
    axe-core cannot compute a text pair on the gradient of the panel, thus this test."""
    from coloraide import Color

    values = tokens(mode)
    pairs = {
        f"{text} on {ground}": Color(str(values[text])).contrast(
            str(values[ground]), method="wcag21"
        )
        for text in (
            "color-fg",
            "color-syntax-comment",
            "color-syntax-string",
            "color-syntax-keyword",
        )
        for ground in ("color-screen", "color-band")
    }

    assert {pair: ratio for pair, ratio in pairs.items() if ratio < 4.5} == {}


def _declarations(selector: str) -> dict[str, str]:
    """The declarations of the one rule of the theme stylesheet with the selector `selector`."""
    rules = [
        body
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", _theme_css())
        if " ".join(selectors.split()) == selector
    ]
    assert len(rules) == 1, selector
    return dict(re.findall(r"([a-z-]+):\s*([^;]+);", rules[0]))


def test_the_open_page_of_the_navigation_has_the_phosphor_color_on_no_background() -> None:
    """The theme gives the open page the link color on a background with a literal color, under
    the selector `.md-nav--primary .md-nav__item .md-nav__link--active`. The rule of the frame
    holds that selector, so it wins."""
    rule = _declarations(
        ".md-nav__item .md-nav__link--active, "
        ".md-nav--primary .md-nav__item .md-nav__link--active, "
        ".md-nav__item .md-nav__link--active code"
    )

    assert (rule["color"], rule["background-color"]) == ("var(--color-phosphor)", "transparent")


def test_the_search_button_keeps_its_text_on_the_surface_color_on_hover_and_with_focus() -> None:
    """The theme puts `color.fg` on a muted background there. `color.fg` on `color.surface` is a
    contrast rule of the tokens (tests/design/test_contrast.py)."""
    assert _declarations(".md-search__button:hover, .md-search__button:focus") == {
        "border-color": "var(--color-fg)",
        "background-color": "var(--color-surface)",
    }


def test_the_brand_stays_on_one_line() -> None:
    """At 320 px the name of the site and its cursor must not break into two lines."""
    assert _declarations(".md-header .phosphor-menu__brand") == {"white-space": "nowrap"}


def test_the_theme_stylesheet_changes_no_visual_order() -> None:
    """The keyboard focus follows the order of the markup, so no rule sets `order`."""
    assert re.findall(r"(?<![a-z-])order\s*:", _theme_css()) == []
