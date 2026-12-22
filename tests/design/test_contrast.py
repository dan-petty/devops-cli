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
    style_rules,
    var_reference,
)

_VAR_REF_RE = re.compile(r"var\(--([a-z0-9-]+)\)")
_CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
# The hosted UI maps that put `color.phosphor` on the selected item of a navigation. The Gitea map
# sets it on a tab, and its pairs come from the variables of the map below.
_PHOSPHOR_TEXT_SERVICES: tuple[str, ...] = ("argocd",)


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
    """43 rules in each theme: text 4.5:1, marks and lines 3:1, and the two fixed series colors
    of Grafana 3:1 on its four backgrounds too."""
    assert (
        {theme: len(contrast_rules(theme)) for theme in THEME_MODES},
        [failure for theme in THEME_MODES for failure in _failures(theme, tokens(theme))],
    ) == ({"light": 43, "dark": 43}, [])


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


def test_each_phosphor_pair_of_a_hosted_map_passes_wcag_aa_in_both_themes() -> None:
    """A hosted map puts `color.phosphor` on a selected element and `color.screen` behind the
    console and the code of Gitea (#10920). The check reads each pair from the map: the
    background of the rule that sets the phosphor text, and the Gitea variables that sit on each
    other in the Actions view, in the code view and in a tab row. Each pair has 4.5:1 or more."""
    hosted_dir = PACKAGE_DESIGN_DIR / "css" / "hosted"
    pairs: set[tuple[str, str, str]] = set()
    for service in _PHOSPHOR_TEXT_SERVICES:
        text = _CSS_COMMENT_RE.sub("", (hosted_dir / f"{service}.css").read_text(encoding="utf-8"))
        for rule in style_rules(text):
            declared = dict(rule.declarations)
            if declared.get("color") == "var(--color-phosphor)":
                pairs.add(
                    (
                        service,
                        "color-phosphor",
                        str(var_reference(declared["background-color"])).removeprefix("--"),
                    )
                )
    text = _CSS_COMMENT_RE.sub("", (hosted_dir / "gitea.css").read_text(encoding="utf-8"))
    gitea = {
        name: str(var_reference(value)).removeprefix("--")
        for rule in style_rules(text)
        for name, value in rule.declarations
        if name.startswith("--")
    }
    on_each_other = [
        *(
            (text_variable, background)
            for text_variable in (
                "--color-console-fg",
                "--color-console-fg-subtle",
                "--color-console-link",
            )
            for background in (
                "--color-console-bg",
                "--color-console-hover-bg",
                "--color-console-menu-bg",
            )
        ),
        ("--color-console-fg", "--color-console-active-bg"),
        ("--color-console-fg-subtle", "--color-console-active-bg"),
        ("--color-text", "--color-code-bg"),
        ("--color-text-light", "--color-code-bg"),
        ("--color-primary", "--color-code-bg"),
    ]
    pairs.update(("gitea", gitea[fg], gitea[bg]) for fg, bg in on_each_other)
    tab_rule = next(
        rule
        for rule in style_rules(text)
        if dict(rule.declarations).get("color") == "var(--color-phosphor)"
    )
    assert ".ui.secondary.pointing.menu .active.item" in tab_rule.selector
    pairs.update(
        ("gitea", "color-phosphor", gitea[bg])
        for bg in ("--color-body", "--color-secondary-nav-bg")
    )
    ratios = {
        (theme, *pair): Color(str(tokens(theme)[pair[1]])).contrast(
            str(tokens(theme)[pair[2]]), method="wcag21"
        )
        for theme in THEME_MODES
        for pair in pairs
    }

    assert (
        sorted(pairs),
        {key: round(ratio, 2) for key, ratio in ratios.items() if ratio < 4.5},
    ) == (
        [
            ("argocd", "color-phosphor", "color-bg"),
            ("gitea", "color-accent", "color-screen"),
            ("gitea", "color-accent", "color-surface"),
            ("gitea", "color-fg", "color-border"),
            ("gitea", "color-fg", "color-screen"),
            ("gitea", "color-fg", "color-surface"),
            ("gitea", "color-fg-muted", "color-border"),
            ("gitea", "color-fg-muted", "color-screen"),
            ("gitea", "color-fg-muted", "color-surface"),
            ("gitea", "color-phosphor", "color-bg"),
            ("gitea", "color-phosphor", "color-surface"),
        ],
        {},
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
