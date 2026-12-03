"""The contrast rules that the color tokens declare in `$extensions.devops-cli.contrast` hold on
the built values of each theme (WCAG 2.x, docs/DESIGN.md, "Palette")."""

from __future__ import annotations

import re
from collections.abc import Mapping

from coloraide import Color

from devops_cli.design import HOSTED_UIS, THEME_MODES, ThemeMode, TokenValue, tokens
from tests.support.design_tokens import (
    GRAFANA_BACKGROUNDS,
    PACKAGE_DESIGN_DIR,
    contrast_rules,
    docs_theme_rules,
    var_reference,
)

_VAR_REF_RE = re.compile(r"var\(--([a-z0-9-]+)\)")


def _failures(
    theme: ThemeMode, values: Mapping[str, TokenValue]
) -> list[tuple[str, str, str, float]]:
    """Each rule of `theme` whose token, at `values`, is under its minimum ratio on its
    background: the theme, the token, the background and the ratio to two places."""
    backgrounds = {**values, **GRAFANA_BACKGROUNDS}
    found: list[tuple[str, str, str, float]] = []
    for rule in contrast_rules(theme):
        ratio = Color(str(values[rule.token])).contrast(str(backgrounds[rule.on]), method="wcag21")
        if ratio < rule.minimum:
            found.append((theme, rule.token, rule.on, round(ratio, 2)))
    return found


def test_every_declared_contrast_rule_passes_in_both_themes() -> None:
    """37 rules in each theme: text 4.5:1, marks and lines 3:1, and the two fixed series colors
    of Grafana 3:1 on its four backgrounds too."""
    assert (
        {theme: len(contrast_rules(theme)) for theme in THEME_MODES},
        [failure for theme in THEME_MODES for failure in _failures(theme, tokens(theme))],
    ) == ({"light": 37, "dark": 37}, [])


def test_a_token_under_its_declared_minimum_fails_its_rule() -> None:
    """A light `color.fg` of #aaaaaa is 2.32:1 on white and 2.15:1 on the surface, under the 4.5:1 of its rule."""
    faded = {**tokens("light"), "color-fg": "#aaaaaa"}

    assert _failures("light", faded) == [
        ("light", "color-fg", "color-bg", 2.32),
        ("light", "color-fg", "color-surface", 2.15),
    ]


def test_hosted_ui_mapped_pairs_pass_wcag_aa_in_both_themes() -> None:
    """Every color token referenced by a hosted-UI map passes WCAG 2.2 AA contrast in both themes."""
    hosted_dir = PACKAGE_DESIGN_DIR / "css" / "hosted"
    for service in HOSTED_UIS:
        css_text = (hosted_dir / f"{service}.css").read_text(encoding="utf-8")
        referenced = set(_VAR_REF_RE.findall(css_text))
        assert {"color-bg", "color-surface", "color-fg", "color-accent"} <= referenced

        text_pairs = [
            ("color-fg", "color-bg", 4.5),
            ("color-fg", "color-surface", 4.5),
            ("color-fg-muted", "color-bg", 4.5),
            ("color-fg-muted", "color-surface", 4.5),
            ("color-accent", "color-bg", 4.5),
            ("color-accent", "color-surface", 4.5),
            ("color-bg", "color-accent", 4.5),
            ("color-status-ok", "color-status-ok-bg", 4.5),
            ("color-status-warn", "color-status-warn-bg", 4.5),
            ("color-status-error", "color-status-error-bg", 4.5),
            ("color-border-strong", "color-bg", 3.0),
            ("color-border-strong", "color-surface", 3.0),
            ("color-focus", "color-bg", 3.0),
        ]
        for theme in THEME_MODES:
            values = tokens(theme)
            for fg, bg, minimum in text_pairs:
                if fg not in referenced or bg not in referenced:
                    continue
                ratio = Color(str(values[fg])).contrast(str(values[bg]), method="wcag21")
                assert ratio >= minimum, (
                    f"{service} {theme}: {fg} on {bg} is {ratio:.2f} < {minimum}"
                )


def test_each_text_pair_of_the_docs_theme_passes_wcag_aa_in_both_themes() -> None:
    """The docs theme maps the text variables of Zensical to tokens: body, muted and link text
    sit on the page background, and code, comment, string and keyword on the code background. The
    check resolves each mapped variable to its token and holds each pair to 4.5:1."""
    mapped = docs_theme_rules()['[data-md-color-scheme="default"], [data-md-color-scheme="slate"]']

    def token(variable: str) -> str:
        return str(var_reference(mapped[variable])).removeprefix("--")

    pairs = [
        (token("--md-typeset-color"), token("--md-default-bg-color")),
        (token("--md-default-fg-color--light"), token("--md-default-bg-color")),
        (token("--md-typeset-a-color"), token("--md-default-bg-color")),
        (token("--md-code-fg-color"), token("--md-code-bg-color")),
        (token("--md-code-hl-comment-color"), token("--md-code-bg-color")),
        (token("--md-code-hl-string-color"), token("--md-code-bg-color")),
        (token("--md-code-hl-keyword-color"), token("--md-code-bg-color")),
    ]
    ratios = {
        (theme, fg, bg): Color(str(tokens(theme)[fg])).contrast(
            str(tokens(theme)[bg]), method="wcag21"
        )
        for theme in THEME_MODES
        for fg, bg in pairs
    }

    assert (
        len(ratios),
        {key: round(ratio, 2) for key, ratio in ratios.items() if ratio < 4.5},
    ) == (
        14,
        {},
    )
