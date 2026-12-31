"""The phosphor layer of the design base: its tokens in both themes and the component stylesheet
`css/phosphor.css`, which reads only token variables (docs/DESIGN.md, "Phosphor layer", #10917)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Final

import pytest
from coloraide import Color
from playwright.sync_api import Page

from devops_cli.design import THEME_MODES, ThemeMode, phosphor_css, tokens
from devops_cli.design.export import EXPORT_FILES, export_text
from tests.support.design_tokens import (
    CSS_FILES,
    DESIGN_SPEC,
    PACKAGE_DESIGN_DIR,
    StyleRule,
    contrast_rules,
    css_name,
    css_variables,
    package_css,
    source_tokens,
    split_block,
    style_rules,
)
from tests.support.markdown_tables import tables
from tests.support.paths import REPO_ROOT

_COMPONENT_HEADER: Final[list[str]] = ["Component", "Class", "Use"]
# The frame of the first screen of a home page. It holds the display heading and the one-time
# intro, and it is not one of the 15 components.
_HERO: Final[str] = "phosphor-hero"
_REDUCED_MOTION: Final[str] = "@media (prefers-reduced-motion: no-preference)"
_FORCED_COLORS: Final[str] = "@media (forced-colors: active)"
# The system colors of CSS Color 4. A name in a variable, such as `--color-mark`, is not one.
_SYSTEM_COLOR: Final[re.Pattern[str]] = re.compile(
    r"(?<![\w-])(?:AccentColor(?:Text)?|ActiveText|Button(?:Border|Face|Text)|Canvas(?:Text)?"
    r"|Field(?:Text)?|GrayText|Highlight(?:Text)?|LinkText|Mark(?:Text)?|SelectedItem(?:Text)?"
    r"|VisitedText)(?![\w-])",
    re.IGNORECASE,
)
_BREAKPOINT_MD: Final[str] = "@media (min-width: 40rem)"
_BREAKPOINT_LG: Final[str] = "@media (min-width: 75rem)"
_GLOW_NAMES: Final[tuple[str, ...]] = ("text", "art", "screen")
_BLUR_NAMES: Final[tuple[str, ...]] = ("text", "art")
# A custom property that a page sets on an element: the place of the element in the intro, and
# the number of steps that the counter of a steps list shows.
_PAGE_VARIABLES: Final[frozenset[str]] = frozenset({"phosphor-step", "phosphor-steps-total"})
# 28 px: the icon of a card head, the logo mark of the brand and the mark of an 88x31 button.
_ICON_SIZE: Final[str] = "calc(var(--space-6) + var(--space-1))"
_PART = re.compile(r"\.(phosphor-[a-z0-9-]+?)((?:__|--)[a-z0-9_-]+)")
# A menu item with a hot key, the hero with a typed command, and a screen panel with steps.
_SAMPLE: Final[str] = (
    '<nav class="phosphor-menu"><a class="phosphor-menu__item" href="#services">'
    '<span class="phosphor-menu__key">S</span>ervices</a></nav>'
    '<header class="phosphor-hero"><p class="phosphor-hero__tty" aria-hidden="true">'
    '<span class="phosphor-hero__typed">uptime</span></p><h1>The title of the page</h1></header>'
    '<div class="phosphor-screen"><ol class="phosphor-steps">'
    "<li><h3>Assess</h3><p>A short review.</p></li></ol></div>"
)
_COMPUTED: Final[str] = """() => {
  const style = (selector) => getComputedStyle(document.querySelector(selector));
  const root = document.documentElement;
  return {
    screen: style('.phosphor-screen').backgroundColor,
    padding: style('.phosphor-screen').paddingLeft,
    holes: style('.phosphor-screen').backgroundSize.split(',')[0].trim(),
    hole: style('.phosphor-screen').backgroundImage.match(/(rgba?[(][^)]*[)]) 35%/)[1],
    layers: style('.phosphor-screen').backgroundImage.split('gradient(').length - 1,
    glow: style('.phosphor-menu__key').textShadow,
    typed: style('.phosphor-hero__typed').animationName,
    sideways: root.scrollWidth > root.clientWidth,
  };
}"""
_CLASS = re.compile(r"\.(phosphor-[a-z0-9_-]+)")
_VAR = re.compile(r"var\(--([a-z0-9-]+)")
# A number with a length unit or a time unit. A percentage, a fraction (`1fr`) and a number with
# no unit are not sizes of the design. The line height (`1lh`) follows the text, so it is allowed.
_SIZE_LITERAL = re.compile(
    r"(?<![a-z0-9_-])\d*\.?\d+(?:px|rem|em|ch|ex|vw|vh|vmin|vmax|pt|pc|cm|mm|in|ms|s)\b"
)


def _rules() -> list[StyleRule]:
    return style_rules(package_css("phosphor"))


def _blocks() -> set[str]:
    """The block of each class of the stylesheet: the class name before `__` or `--`."""
    return {
        re.split(r"__|--", name)[0] for rule in _rules() for name in _CLASS.findall(rule.selector)
    }


def _declaration(selector: str, name: str, media: str = "") -> str | None:
    return next(
        (
            value
            for rule in _rules()
            if (rule.media, rule.selector) == (media, selector)
            for declared, value in rule.declarations
            if declared == name
        ),
        None,
    )


def test_the_four_phosphor_colors_hold_the_issue_values_in_both_themes() -> None:
    names = ("color-phosphor", "color-amber", "color-screen", "color-band")
    light, dark = tokens("light"), tokens("dark")
    declared = {
        file: [name for name in names if name not in css_variables(PACKAGE_DESIGN_DIR, file)]
        for file in CSS_FILES[1:]
    }

    assert (
        [light[name] for name in names],
        [dark[name] for name in names],
        declared,
    ) == (
        ["#1d6a3a", "#875300", "#ffffff", "#e8f1e8"],
        ["#7ed99b", "#eeb057", "#0f1310", "#090b0a"],
        {"light": [], "dark": [], "dark-explicit": []},
    )


def test_the_phosphor_text_colors_declare_4_5_to_1_on_the_page_the_surface_and_the_screen() -> None:
    """`color.screen` and `color.band` are backgrounds, and `color.strip` and `color.hole` are
    decoration, so they declare no rule."""
    for theme in THEME_MODES:
        rules = contrast_rules(theme)
        on = {
            token: sorted((rule.on, rule.minimum) for rule in rules if rule.token == token)
            for token in (
                "color-phosphor",
                "color-amber",
                "color-screen",
                "color-band",
                "color-strip",
                "color-hole",
            )
        }
        text_rule = [("color-bg", 4.5), ("color-screen", 4.5), ("color-surface", 4.5)]

        assert on == {
            "color-phosphor": text_rule,
            "color-amber": text_rule,
            "color-screen": [],
            "color-band": [],
            "color-strip": [],
            "color-hole": [],
        }


def test_the_feed_width_has_one_value_and_the_band_sizes_a_value_for_each_theme() -> None:
    """A screen panel keeps the width of its feed strips in both themes, so the text has the
    same place on paper and on glass: the base file holds `size.feed`. The light theme draws
    green-bar bands and the dark theme draws scan lines, so the two band sizes have a value of
    their own in each theme."""
    names = ("size-feed", "size-band", "size-band-period")

    assert (
        [tokens("light")[name] for name in names],
        [tokens("dark")[name] for name in names],
        {file: "size.feed" in source_tokens(file) for file in ("base", "light", "dark")},
    ) == (
        ["1.5rem", "2.4rem", "4.8rem"],
        ["1.5rem", "1px", "3px"],
        {"base": True, "light": False, "dark": False},
    )


def test_the_feed_strips_have_paint_on_paper_and_none_on_glass() -> None:
    """The light theme paints a feed strip with the paper color, and its holes and perforation
    line with the border color. In the dark theme the alpha of both colors is zero, so glass
    shows no strip and its scan lines go across the full width."""
    light, dark = source_tokens("light"), source_tokens("dark")
    names = ("color.strip", "color.hole")

    assert (
        [light[name]["$value"]["components"] for name in names],
        [light[name]["$value"].get("alpha", 1) for name in names],
        [dark[name]["$value"]["alpha"] for name in names],
        [tokens("light")[css_name(name)] for name in names],
        [tokens("dark")[css_name(name)] for name in names],
    ) == (
        [
            light["color.screen"]["$value"]["components"],
            light["color.border"]["$value"]["components"],
        ],
        [1, 1],
        [0, 0],
        ["#ffffff", "#dcdcd6"],
        ["rgba(15, 19, 16, 0)", "rgba(59, 59, 55, 0)"],
    )


def test_the_screen_panel_draws_its_feed_strips_with_the_strip_and_hole_colors() -> None:
    """The padding of the panel holds the feed width in both themes. The strip fill, the holes
    and the perforation line read the two feed colors, which the dark theme makes clear."""
    image = _declaration(".phosphor-screen", "background-image") or ""
    strips = image.partition("linear-gradient(")[2].partition("radial-gradient(")[0]

    assert (
        _declaration(".phosphor-screen", "padding"),
        image.count("var(--color-hole)"),
        strips.count("var(--color-strip)"),
        strips.count("var(--color-hole)"),
        [name for name in ("var(--color-border)", "var(--color-screen)") if name in image],
    ) == ("var(--space-6) calc(var(--size-feed) + var(--space-4))", 4, 2, 2, [])


def test_each_glow_color_holds_its_alpha_and_the_light_glow_has_no_effect() -> None:
    """A glow color is the phosphor color of its theme with an alpha in the token, so no
    stylesheet calls a color function. In the light theme the alpha and the blur are zero."""
    light, dark = source_tokens("light"), source_tokens("dark")
    glows = [f"color.glow.{name}" for name in _GLOW_NAMES]
    blurs = [f"glow.blur.{name}" for name in _BLUR_NAMES]

    assert (
        [light[name]["$value"]["alpha"] for name in glows],
        [light[name]["$value"]["value"] for name in blurs],
        [dark[name]["$value"]["alpha"] for name in glows],
        [tokens("dark")[css_name(name)] for name in blurs],
        {
            (theme, name)
            for theme, source in (("light", light), ("dark", dark))
            for name in glows
            if source[name]["$value"]["components"]
            != source["color.phosphor"]["$value"]["components"]
        },
    ) == ([0, 0, 0], [0, 0], [0.35, 0.45, 0.07], ["0.5rem", "2px"], set())


def test_the_stylesheet_holds_one_class_for_each_of_the_15_components() -> None:
    """The table "Components" of the spec names the class of each component. The stylesheet
    holds those classes and the hero frame, and each selector starts at a class of the layer."""
    rows = next(rows for header, *rows in tables(DESIGN_SPEC) if header == _COMPONENT_HEADER)
    components = {row[1].strip("`") for row in rows}
    outside = [
        selector
        for rule in _rules()
        for selector in rule.selector.split(", ")
        if not re.match(r"(?:a)?\.phosphor-", selector)
    ]

    assert (len(rows), len(components), _blocks() - components, components - _blocks()) == (
        15,
        15,
        {_HERO},
        set(),
    )
    assert outside == []


def test_the_spec_names_each_part_and_each_variant_of_the_stylesheet() -> None:
    """The row of a component in the table "Components" names each part (`__part`) and each
    variant (`--variant`) that the stylesheet holds for the component. The paragraph of the hero
    frame names each part of the hero."""
    rows = next(rows for header, *rows in tables(DESIGN_SPEC) if header == _COMPONENT_HEADER)
    use = {row[1].strip("`"): row[2] for row in rows}
    use[_HERO] = next(
        line
        for line in DESIGN_SPEC.read_text(encoding="utf-8").splitlines()
        if line.startswith("The hero frame `phosphor-hero`")
    )
    parts = {
        (block, name)
        for rule in _rules()
        for block, suffix in _PART.findall(rule.selector)
        for name in re.findall(r"(?:__|--)[a-z0-9]+(?:-[a-z0-9]+)*", suffix)
    }

    assert sorted((block, name) for block, name in parts if f"{name}`" not in use[block]) == []


def test_a_card_has_a_head_with_an_icon_and_a_section_rule_has_a_centered_variant() -> None:
    """The head of a card puts an icon of 28 px in the accent color at the side of the title, and
    the title has no margin there. The centered variant of a section rule centers its kicker."""
    assert (
        _declaration(".phosphor-card__head", "display"),
        _declaration(".phosphor-card__head", "gap"),
        _declaration(".phosphor-card__head", "margin-bottom"),
        _declaration(".phosphor-card .phosphor-card__head h3", "margin"),
        _declaration(".phosphor-card__icon", "width"),
        _declaration(".phosphor-card__icon", "height"),
        _declaration(".phosphor-card__icon", "stroke"),
        _declaration(".phosphor-card__icon", "filter"),
        _declaration(".phosphor-rule--center", "text-align"),
        _declaration(".phosphor-rule--center .phosphor-rule__kicker", "left"),
        _declaration(".phosphor-rule--center .phosphor-rule__kicker", "transform"),
    ) == (
        "flex",
        "var(--space-3)",
        "var(--space-3)",
        "0",
        _ICON_SIZE,
        _ICON_SIZE,
        "var(--color-accent)",
        "drop-shadow(0 0 var(--glow-blur-art) var(--color-glow-art))",
        "center",
        "50%",
        "translate(-50%, -50%)",
    )


def test_the_brand_has_a_logo_slot_and_an_accent_part() -> None:
    assert (
        _declaration(".phosphor-menu__logo", "width"),
        _declaration(".phosphor-menu__logo", "height"),
        _declaration(".phosphor-menu__logo", "filter"),
        _declaration(".phosphor-menu__accent", "color"),
    ) == (
        _ICON_SIZE,
        _ICON_SIZE,
        "drop-shadow(0 0 var(--glow-blur-art) var(--color-glow-art))",
        "var(--color-accent)",
    )


def test_the_total_variant_of_the_steps_shows_the_number_of_steps() -> None:
    """The variant `--total` reads the number of steps from `--phosphor-steps-total`, which the
    page sets. A steps list with no variant keeps the counter `[01]`, so a page that sets no
    total does not lose its counter. The second `content` gives the empty text alternative."""
    counter = '"[" counter(phosphor-step, decimal-leading-zero) '
    total = counter + '"/" var(--phosphor-steps-total) "]"'
    contents = {
        selector: [
            value
            for rule in _rules()
            if rule.selector == selector
            for name, value in rule.declarations
            if name == "content"
        ]
        for selector in (".phosphor-steps > li::before", ".phosphor-steps--total > li::before")
    }

    assert contents == {
        ".phosphor-steps > li::before": [counter + '"]"', counter + '"]" / ""'],
        ".phosphor-steps--total > li::before": [total, total + ' / ""'],
    }


def test_the_88x31_button_the_hero_heading_and_the_404_panel_have_the_concept_sizes() -> None:
    """The mark of an 88x31 button is 28 px wide and its text is 68 px wide at most. A long word
    breaks, and the button cuts the text that goes past its box. The heading of a hero is 18
    characters wide at most: 9 times its font size at each width. The panel of the 404 page has
    `space.12` above and below its text."""
    assert (
        _declaration(".phosphor-button-88x31__mark", "min-width"),
        _declaration(".phosphor-button-88x31__text", "max-width"),
        _declaration(".phosphor-button-88x31__text", "overflow-wrap"),
        _declaration(".phosphor-button-88x31", "overflow"),
        _declaration(".phosphor-hero h1", "max-width"),
        _declaration(".phosphor-hero h1", "max-width", _BREAKPOINT_LG),
        _declaration(".phosphor-not-found .phosphor-screen", "padding-block"),
    ) == (
        _ICON_SIZE,
        "calc(var(--space-16) + var(--space-1))",
        "anywhere",
        "hidden",
        "calc(var(--font-size-3xl) * 9)",
        "calc(var(--font-size-3xl) * 1.6 * 9)",
        "var(--space-12)",
    )


def test_the_line_art_has_parts_for_its_colors_and_its_filled_shapes() -> None:
    """The line art draws in the phosphor color. Its parts give the other colors of the concept:
    the grid in the border color, a line in the accent color or the muted color, a face with the
    screen color, a dot in the phosphor color and a LED in the amber color."""
    assert (
        _declaration(".phosphor-hero__grid", "stroke"),
        _declaration(".phosphor-hero__grid", "stroke-width"),
        _declaration(".phosphor-hero__accent", "stroke"),
        _declaration(".phosphor-hero__muted", "stroke"),
        _declaration(".phosphor-hero__face", "fill"),
        _declaration(".phosphor-hero__dot", "fill"),
        _declaration(".phosphor-hero__led", "fill"),
        _declaration(".phosphor-hero__face, .phosphor-hero__dot, .phosphor-hero__led", "stroke"),
    ) == (
        "var(--color-border)",
        "var(--chart-stroke-grid)",
        "var(--color-accent)",
        "var(--color-fg-muted)",
        "var(--color-screen)",
        "var(--color-phosphor)",
        "var(--color-amber)",
        "none",
    )


def test_the_stylesheet_reads_only_token_variables() -> None:
    """No declaration holds a length or a time with a literal value, no `color-mix()` call makes a
    color, and each `var()` reads a variable that the token CSS declares."""
    declared = set(tokens("light")) | _PAGE_VARIABLES
    text = package_css("phosphor")
    literals = [
        (rule.selector, name, value)
        for rule in _rules()
        for name, value in rule.declarations
        if _SIZE_LITERAL.search(value)
    ]

    assert (literals, sorted(set(_VAR.findall(text)) - declared), "color-mix(" in text) == (
        [],
        [],
        False,
    )


def test_only_the_forced_colors_block_names_a_system_color() -> None:
    assert {
        rule.media
        for rule in _rules()
        for _name, value in rule.declarations
        if _SYSTEM_COLOR.search(value)
    } == {_FORCED_COLORS}


def test_each_media_rule_is_a_breakpoint_or_a_query_of_the_reader() -> None:
    """The two queries of the reader are reduced motion and forced colors."""
    assert {rule.media for rule in _rules()} == {
        "",
        _FORCED_COLORS,
        _BREAKPOINT_MD,
        _BREAKPOINT_LG,
        _REDUCED_MOTION,
    }


def test_the_one_time_intro_runs_only_when_the_reader_allows_motion() -> None:
    """Each animation, each transition and each `@keyframes` block is inside the query
    `prefers-reduced-motion: no-preference`, so a reader who asks for reduced motion gets no
    intro. The stylesheet needs no script."""
    text = package_css("phosphor")
    inside, outside = split_block(text, _REDUCED_MOTION)
    moving = {
        rule.selector
        for rule in _rules()
        if rule.media == _REDUCED_MOTION
        for name, _value in rule.declarations
        if name == "animation"
    }

    assert (
        [word for word in ("animation", "transition", "@keyframes") if word in outside],
        text.count(_REDUCED_MOTION),
        inside.count("@keyframes"),
        moving,
    ) == (
        [],
        1,
        4,
        {
            ".phosphor-menu__cursor",
            ".phosphor-hero__typed",
            ".phosphor-hero__cursor",
            ".phosphor-hero__output",
            ".phosphor-hero__draw",
        },
    )


def test_the_hero_heading_has_the_display_size_and_cards_and_panels_the_small_radius() -> None:
    assert (
        _declaration(".phosphor-hero h1", "font-size"),
        _declaration(".phosphor-hero h1", "font-size", _BREAKPOINT_LG),
        _declaration(".phosphor-card", "border-radius"),
        _declaration(".phosphor-screen", "border-radius"),
        _declaration(".phosphor-facts > div", "border-radius"),
    ) == (
        "var(--font-size-3xl)",
        "calc(var(--font-size-3xl) * 1.6)",
        "var(--radius-sm)",
        "var(--radius-sm)",
        "var(--radius-sm)",
    )


def test_the_glow_reads_the_glow_tokens() -> None:
    """A text glow is a `text-shadow` and a line-art glow is a `drop-shadow` filter. Each one
    reads the blur and the color of its glow tokens."""
    text_glow = "0 0 var(--glow-blur-text) var(--color-glow-text)"
    shadows = {
        value
        for rule in _rules()
        for name, value in rule.declarations
        if name == "text-shadow" and value != "none"
    }

    assert (shadows, _declaration(".phosphor-hero__art", "filter")) == (
        {text_glow},
        "drop-shadow(0 0 var(--glow-blur-art) var(--color-glow-art))",
    )


def test_the_bundle_holds_the_token_layers_in_cascade_order_then_the_components() -> None:
    """The order is written here, not read from the package: a dark value must come after the
    light value, and a component after each variable that it reads."""
    order = [
        "tokens-base.css",
        "tokens-light.css",
        "tokens-dark.css",
        "tokens-dark-explicit.css",
        "phosphor.css",
    ]

    assert (list(EXPORT_FILES), phosphor_css()) == (
        order,
        "\n".join(export_text(name) for name in order),
    )


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_the_layer_draws_paper_in_the_light_theme_and_glass_in_the_dark_theme(
    chrome_page: Page,
) -> None:
    """Google Chrome computes the layer at 400 px. A screen panel has the feed width in its padding
    in both themes. The light theme paints the feed holes and has no glow. The dark theme gives
    the holes a clear color and has a glow with a blur of 8 px. The five layers of a screen panel
    parse in both themes, the page does not scroll to the side, and the intro runs only when the
    reader allows motion."""
    page = chrome_page
    page.set_viewport_size({"width": 400, "height": 800})
    document = (
        f"<!doctype html><html><head><style>{phosphor_css()}</style></head>"
        f"<body>{_SAMPLE}</body></html>"
    )
    seen: dict[str, dict[str, Any]] = {}
    for theme in THEME_MODES:
        page.emulate_media(color_scheme=theme, reduced_motion="reduce")
        page.set_content(document)
        seen[theme] = page.evaluate(_COMPUTED)
    page.emulate_media(color_scheme="dark", reduced_motion="no-preference")
    page.set_content(document)
    moving: dict[str, Any] = page.evaluate(_COMPUTED)

    assert {
        theme: (found["screen"], found["padding"], found["holes"], found["hole"])
        for theme, found in seen.items()
    } == {
        "light": ("rgb(255, 255, 255)", "40px", "24px 24px", "rgb(220, 220, 214)"),
        "dark": ("rgb(15, 19, 16)", "40px", "24px 24px", "rgba(59, 59, 55, 0)"),
    }
    assert [(found["layers"], found["typed"], found["sideways"]) for found in seen.values()] == [
        (5, "none", False)
    ] * 2
    assert seen["light"]["glow"].endswith(" 0px 0px 0px")
    assert "0.35" in seen["dark"]["glow"]
    assert seen["dark"]["glow"].endswith(" 0px 0px 8px")
    assert moving["typed"] == "phosphor-type"


def test_the_card_titles_and_the_mode_of_a_path_have_the_gaps_of_the_concept() -> None:
    """The title of a link card and of a step has `space.4` below it, and the title of a card
    keeps `space.3`. The mode of a path has `space.1` after it: a larger gap puts a long path of a
    link card onto two lines."""
    assert (
        _declaration(".phosphor-card h3", "margin"),
        _declaration(".phosphor-link-card h3", "margin-bottom"),
        _declaration(".phosphor-steps h3", "margin"),
        _declaration(".phosphor-link-card__mode", "margin-right"),
    ) == (
        "0 0 var(--space-3)",
        "var(--space-4)",
        "0 0 var(--space-4)",
        "var(--space-1)",
    )


# The hero prompt with each part of the intro: the typed command, the cursor and the output line.
_PROMPT: Final[str] = (
    '<header class="phosphor-hero"><div class="phosphor-hero__tty" aria-hidden="true">'
    '<p><span class="phosphor-hero__typed">uptime</span>'
    '<span class="phosphor-hero__cursor"></span></p>'
    '<p class="phosphor-hero__output">up 365 days</p></div><h1>The title of the page</h1></header>'
)
_AFTER_THE_INTRO: Final[str] = """async () => {
  await Promise.all(document.getAnimations().map((animation) => animation.finished));
  const style = (selector) => getComputedStyle(document.querySelector(selector));
  return {
    typed: style('.phosphor-hero__typed').clipPath,
    cursor: style('.phosphor-hero__cursor').opacity,
    output: style('.phosphor-hero__output').opacity,
  };
}"""


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_each_part_of_the_hero_prompt_shows_after_the_intro(chrome_page: Page) -> None:
    """Google Chrome runs the intro with motion allowed. When each animation has ended, the typed
    command has no clip, and the cursor and the output line are opaque. A reader who allows
    motion thus sees the same prompt as a reader who asks for reduced motion."""
    page = chrome_page
    document = (
        f"<!doctype html><html><head><style>{phosphor_css()}</style></head>"
        f"<body>{_PROMPT}</body></html>"
    )
    page.emulate_media(reduced_motion="reduce")
    page.set_content(document)
    still: dict[str, str] = page.evaluate(_AFTER_THE_INTRO)
    page.emulate_media(reduced_motion="no-preference")
    page.set_content(document)
    moving: dict[str, str] = page.evaluate(_AFTER_THE_INTRO)

    assert (still, moving) == (
        {"typed": "none", "cursor": "1", "output": "1"},
        {"typed": "inset(0px 0% 0px 0px)", "cursor": "1", "output": "1"},
    )


# A link card whose path box has the width that the concept gives it at 1280 px: 36 characters
# and 0.58 of a character. The width is in `ch`, so each monospace font of the stack (8.4 px for
# a character at 14 px) gives the same number of lines. The gap and the title margin do not
# depend on the font.
_LINK_CARD: Final[str] = (
    '<a class="phosphor-card phosphor-link-card" href="#">'
    '<p class="phosphor-link-card__path" style="width: 36.58ch">'
    '<span class="phosphor-link-card__mode">drwxr-xr-x</span> retric-ai/github-actions/</p>'
    "<h3>github-actions</h3><p>Reusable workflows.</p></a>"
)
_PATH_LINES: Final[str] = """() => {
  const path = document.querySelector('.phosphor-link-card__path');
  const style = getComputedStyle(path);
  return {
    lines: Math.round(path.getBoundingClientRect().height / parseFloat(style.lineHeight)),
    gap: getComputedStyle(path.querySelector('.phosphor-link-card__mode')).marginRight,
    title: getComputedStyle(document.querySelector('h3')).marginBottom,
  };
}"""


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_a_long_path_of_a_link_card_stays_on_one_line(chrome_page: Page) -> None:
    """Google Chrome puts the path `drwxr-xr-x retric-ai/github-actions/` on one line in a path
    box of the concept width. The gap after the mode is 4 px and the title has 16 px below it."""
    page = chrome_page
    page.emulate_media(reduced_motion="reduce")
    page.set_content(
        f"<!doctype html><html><head><style>{phosphor_css()}</style></head>"
        f"<body>{_LINK_CARD}</body></html>"
    )

    assert page.evaluate(_PATH_LINES) == {"lines": 1, "gap": "4px", "title": "16px"}


_CONCEPT_PARTS: Final[str] = (
    '<a class="phosphor-menu__brand" href="#">'
    '<svg class="phosphor-menu__logo" viewBox="0 0 28 28"><rect width="28" height="28"/></svg>'
    '<span>example<span class="phosphor-menu__accent">.com</span></span></a>'
    '<div class="phosphor-rule phosphor-rule--center" style="width: 600px">'
    '<p class="phosphor-rule__kicker">services</p><h2>Services</h2></div>'
    '<div class="phosphor-card" style="width: 300px"><div class="phosphor-card__head">'
    '<svg class="phosphor-card__icon" viewBox="0 0 28 28"><path d="M4 4h20v20H4z"/></svg>'
    "<h3>A title of a card that goes to a second line</h3></div><p>Text.</p></div>"
    '<ol class="phosphor-steps phosphor-steps--total" style="--phosphor-steps-total: &quot;03&quot;">'
    "<li><h3>Assess</h3></li></ol>"
    '<ol class="phosphor-steps" id="plain"><li><h3>Assess</h3></li></ol>'
    '<a class="phosphor-button-88x31" href="#"><span class="phosphor-button-88x31__mark">K8</span>'
    '<span class="phosphor-button-88x31__text">platform team</span></a>'
    '<a class="phosphor-button-88x31" id="long" href="#">'
    '<span class="phosphor-button-88x31__mark">ok</span>'
    '<span class="phosphor-button-88x31__text">observability</span></a>'
    '<div class="phosphor-hero"><h1>Platforms that stay up</h1>'
    '<p class="phosphor-hero__modem">CONNECT</p>'
    '<svg class="phosphor-hero__art" viewBox="0 0 10 10"><path class="phosphor-hero__grid" d="M0 0h9"/>'
    '<path class="phosphor-hero__face" d="M0 0h9v9z"/><circle class="phosphor-hero__led" r="1"/>'
    "</svg></div>"
    '<div class="phosphor-not-found"><div class="phosphor-screen"><h1>404</h1></div></div>'
)
_CONCEPT_MEASURES: Final[str] = """() => {
  const box = (selector) => document.querySelector(selector).getBoundingClientRect();
  const style = (selector, pseudo) => getComputedStyle(document.querySelector(selector), pseudo);
  const middle = (selector) => Math.round(box(selector).left + box(selector).width / 2);
  const text = box('.phosphor-button-88x31__text');
  const ink = (selector) => {
    const range = document.createRange();
    range.selectNodeContents(document.querySelector(selector));
    return [...range.getClientRects()];
  };
  const name = ink('.phosphor-menu__brand > span')[0];
  return {
    logo: [box('.phosphor-menu__logo').width, box('.phosphor-menu__logo').height],
    accent: style('.phosphor-menu__accent').color === style('.phosphor-card__icon').stroke,
    name: Math.round(box('.phosphor-menu__accent').left - name.right),
    kicker: middle('.phosphor-rule__kicker') - middle('.phosphor-rule'),
    icon: [box('.phosphor-card__icon').width, box('.phosphor-card__icon').height],
    title: [
      box('.phosphor-card__head h3').top - box('.phosphor-card__icon').top,
      box('.phosphor-card__head h3').left - box('.phosphor-card__icon').right,
      style('.phosphor-card__head h3').marginBottom,
    ],
    total: style('.phosphor-steps--total > li', '::before').content.includes('"/03]"'),
    plain: style('#plain > li', '::before').content.includes('decimal-leading-zero) "]"'),
    button: [box('.phosphor-button-88x31').height, box('.phosphor-button-88x31__mark').width],
    text: [text.width, Math.round(text.height) <= 31],
    long: [Math.max(...ink('#long .phosphor-button-88x31__text').map((line) => line.right))
             <= box('#long').right, style('#long').overflow],
    heading: style('.phosphor-hero h1').maxWidth,
    panel: [style('.phosphor-not-found .phosphor-screen').paddingTop,
            style('.phosphor-not-found .phosphor-screen').paddingBottom],
    art: [style('.phosphor-hero__grid').strokeWidth, style('.phosphor-hero__face').stroke,
          style('.phosphor-hero__led').fill === style('.phosphor-hero__modem').color],
  };
}"""


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_the_concept_parts_have_the_sizes_and_the_places_of_the_concept(chrome_page: Page) -> None:
    """Google Chrome draws the logo mark and the card icon at 28 px, the kicker of a centered rule
    in the middle of the rule, and the title of a card head at the side of its icon with no margin.
    The accent part of the brand name has no gap before it. The steps show `/03` only in the
    variant `--total`. An 88x31 button with two lines of text is 31 px high, with a mark of 28 px
    and a text of 68 px, and a word that is longer than a line stays in the button. The hero
    heading is 518.4 px wide at most from 75rem, and the panel of the 404 page has 48 px above and
    below its text."""
    page = chrome_page
    page.set_viewport_size({"width": 1280, "height": 900})
    page.emulate_media(reduced_motion="reduce")
    page.set_content(
        f"<!doctype html><html><head><style>{phosphor_css()}</style></head>"
        f"<body>{_CONCEPT_PARTS}</body></html>"
    )

    assert page.evaluate(_CONCEPT_MEASURES) == {
        "logo": [28, 28],
        "accent": True,
        "name": 0,
        "kicker": 0,
        "icon": [28, 28],
        "title": [0, 12, "0px"],
        "total": True,
        "plain": True,
        "button": [31, 28],
        "text": [68, True],
        "long": [True, "hidden"],
        "heading": "518.4px",
        "panel": ["48px", "48px"],
        "art": ["1px", "none", True],
    }


# ---------- The parts of a page with service status and metrics (#11040) ----------

# The five states of a status mark: the variant, which the layer and the reports share, and the word.
_STATES: Final[tuple[tuple[str, str], ...]] = (
    ("ok", "OK"),
    ("warn", "Warn"),
    ("fail", "Fail"),
    ("info", "Info"),
    ("unknown", "Not known"),
)
# The color token of a state whose variant has another name. "Not known" is neutral, as "Info" is.
_STATE_COLORS: Final[dict[str, str]] = {"fail": "error", "unknown": "info"}
_REPORT_TEMPLATE: Final[Path] = REPO_ROOT / "src/devops_cli/templates/report.html.j2"


def _merged(css: str, selector: str) -> dict[str, str]:
    """The declarations of each rule outside `@media` whose selector list names `selector`."""
    return {
        name: value
        for rule in style_rules(package_css(css))
        if not rule.media and selector in rule.selector.split(", ")
        for name, value in rule.declarations
    }


def test_the_status_mark_has_the_form_and_the_shapes_of_a_report() -> None:
    """A status mark of the layer and a status mark of a report have the same box, the same text
    and the same colors. `docs/DESIGN.md` gives the five shapes of the report template (T6)."""
    form = ("display", "align-items", "gap", "font-family", "font-size", "line-height")
    layer, report = _merged("phosphor", ".phosphor-status"), _merged("report", ".status-mark")
    shapes = re.findall(
        r'class="status-mark status-([a-z]+)">(<svg.*?</svg>)',
        _REPORT_TEMPLATE.read_text(encoding="utf-8"),
    )
    spec = DESIGN_SPEC.read_text(encoding="utf-8")

    assert {name: layer.get(name) for name in form} == {name: report[name] for name in form}
    assert {
        state: _merged("phosphor", f".phosphor-status.phosphor-status--{state}").get("color")
        for state, _word in _STATES
    } == {
        state: _merged("report", f".status-mark.status-{state}")["color"]
        for state, _word in _STATES
    }
    assert [state for state, _svg in shapes] == [state for state, _word in _STATES]
    assert [state for state, svg in shapes if svg not in spec] == []


def test_a_meter_has_the_status_colors_in_each_browser_engine() -> None:
    """Chromium and Safari draw the value of a `<meter>` with one pseudo-element for each region.
    Firefox draws one pseudo-element and gives the region as a pseudo-class. A selector list with
    an unknown pseudo-element is not valid, so each engine has rules of its own. With forced colors,
    each value has the text color of the system."""
    fills: dict[str, dict[str, str]] = {"": {}, _FORCED_COLORS: {}}
    for rule in _rules():
        if re.search(r"-value$|moz-meter-bar$", rule.selector):
            fills[rule.media][rule.selector] = dict(rule.declarations)["background"]

    assert fills[_FORCED_COLORS] == dict.fromkeys(fills[""], "CanvasText")
    assert fills[""] == {
        ".phosphor-meter::-webkit-meter-optimum-value": "var(--color-status-ok)",
        ".phosphor-meter::-webkit-meter-suboptimum-value": "var(--color-status-warn)",
        ".phosphor-meter::-webkit-meter-even-less-good-value": "var(--color-status-error)",
        ".phosphor-meter::-moz-meter-bar": "var(--color-status-ok)",
        ".phosphor-meter:-moz-meter-sub-optimum::-moz-meter-bar": "var(--color-status-warn)",
        ".phosphor-meter:-moz-meter-sub-sub-optimum::-moz-meter-bar": "var(--color-status-error)",
    }


def _status(state: str, text: str, tag: str = "span", role: str = "") -> str:
    return (
        f'<{tag} class="phosphor-status phosphor-status--{state}" data-state="{state}"{role}>'
        '<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">'
        '<circle cx="8" cy="8" r="7" fill="none" stroke="currentColor"/></svg>'
        f"<span>{text}</span></{tag}>"
    )


def _meter(value: int) -> str:
    return (
        f'<meter class="phosphor-meter" id="meter-{value}" min="0" low="70" high="85" max="100" '
        f'optimum="0" value="{value}" aria-label="Memory used, percent"></meter>'
    )


_LONG: Final[str] = "AWordThatIsLongerThanTheCardOfTheServiceAndHasNoPlaceToBreakAtAll"
# A status of three lines in each fallback font: a short line and one word wider than the card. The
# status is on the border, so a status of four lines covers the title.
_LONG_STATUS: Final[str] = f"Warn (0/3): {_LONG[:45]}"
# The form of a page error: a paragraph with a role.
_ALERTS: Final[str] = "".join(
    _status(state, word, tag="p", role=' role="alert"') for state, word in _STATES
)
_SERVICE_PARTS: Final[str] = (
    '<header class="phosphor-menu"><div class="phosphor-menu__list">'
    '<input class="phosphor-field" id="field" type="search" placeholder="Filter services" '
    'aria-label="Filter services">'
    '<button type="button" class="phosphor-menu__item" id="plain">'
    '<span class="phosphor-menu__bracket">[</span><span class="phosphor-menu__key">R</span>'
    '<span class="phosphor-menu__bracket">]</span>efresh</button>'
    '<button type="button" class="phosphor-menu__item" id="not" aria-pressed="false">Light</button>'
    '<button type="button" class="phosphor-menu__item" id="pressed" aria-pressed="true">'
    '<span class="phosphor-menu__key">D</span>ark</button>'
    '<a class="phosphor-menu__item" id="link" href="#a" aria-current="false">Docs</a>'
    '<a class="phosphor-menu__item" id="current" href="#b" aria-current="page">'
    '<span class="phosphor-menu__key">H</span>ome</a></div>'
    '<ul class="phosphor-menu__list">'
    '<li><a class="phosphor-menu__item" id="listed-link" href="#d">Docs</a></li>'
    '<li><button type="button" class="phosphor-menu__item" id="listed-button">Light</button></li>'
    "</ul></header>"
    '<a class="phosphor-card phosphor-link-card" id="card" href="#c">'
    f'<p class="phosphor-card__status">{_status("ok", "OK (1/1)")}</p>'
    "<h3>Argo CD</h3><p>Applies the manifests.</p>"
    '<dl class="phosphor-card__metrics"><div><dt>Apps</dt><dd>67</dd></div>'
    f"<div><dt>Out of sync</dt><dd>-</dd></div><div><dt>{_LONG}</dt><dd>{_LONG}</dd></div></dl></a>"
    '<div class="phosphor-card" id="long" style="width: 280px"><p class="phosphor-card__status">'
    f"{_status('warn', _LONG_STATUS)}</p><h3>Files</h3></div>"
    f'<div class="phosphor-card" id="card-alerts">{_ALERTS}</div>'
    f'<ol class="phosphor-steps" id="steps-alerts"><li>{_ALERTS}</li></ol>'
    + "".join(_status(state, word) for state, word in _STATES)
    + '<div class="phosphor-table__box" tabindex="0" role="region" aria-label="Nodes">'
    '<table class="phosphor-table"><thead><tr><th scope="col">Node</th><th scope="col">Status</th>'
    '<th scope="col" class="phosphor-table__number">CPU, cores</th>'
    '<th scope="col" class="phosphor-table__number">Memory, GiB</th></tr></thead><tbody>'
    '<tr><th scope="row" class="phosphor-table__name">worker-1.cluster.example.com</th>'
    f"<td>{_status('ok', 'OK')}</td>"
    '<td class="phosphor-table__number">1.25 / 16.00</td>'
    '<td class="phosphor-table__number">12.5 / 64.0</td></tr>'
    '<tr><td class="phosphor-table__number">-</td>'
    f"<td id='state' style='white-space: nowrap'>{_status('warn', 'Warn')}<span id='beside'>x</span></td></tr></tbody></table></div>"
    + "".join(_meter(value) for value in (38, 75, 93))
)
_SERVICE_MEASURES: Final[str] = """() => {
  const find = (selector) => document.querySelector(selector);
  const box = (selector) => find(selector).getBoundingClientRect();
  const style = (selector, pseudo) => getComputedStyle(find(selector), pseudo);
  const ink = (selector) => {
    const range = document.createRange();
    range.selectNodeContents(find(selector));
    return [...range.getClientRects()];
  };
  const inside = (selector, outer) => ink(selector).every((line) =>
    line.right <= box(outer).right && line.left >= box(outer).left);
  const line = (selector, side) => [
    style(selector)[`border${side}Width`], style(selector)[`border${side}Style`],
  ];
  const item = (selector) => ({
    text: style(selector).color, ground: style(selector).backgroundColor,
    border: style(selector).borderTopWidth, size: style(selector).fontSize,
    family: style(selector).fontFamily === style('.phosphor-menu').fontFamily,
    height: box(selector).height >= 24,
  });
  const marks = (selector) => Object.fromEntries([...document.querySelectorAll(selector)].map(
    (mark) => [mark.dataset.state, [getComputedStyle(mark).color,
                                    getComputedStyle(mark.querySelector('circle')).stroke]]));
  const middle = (box('.phosphor-card__status').top + box('.phosphor-card__status').bottom) / 2;
  const root = document.documentElement;
  return {
    page: style('body').backgroundColor,
    sideways: root.scrollWidth > root.clientWidth,
    slot: {
      onBorder: Math.abs(middle - box('#card').top) <= 1,
      left: box('.phosphor-card__status').left - box('#card').left,
      ground: style('.phosphor-card__status').backgroundColor,
      long: [inside('#long .phosphor-card__status', '#long'),
             box('#long .phosphor-card__status').bottom <= box('#long h3').top],
      right: box('#long').right - box('#long .phosphor-card__status').right,
      shape: box('#long .phosphor-status svg').width,
    },
    status: marks('body > .phosphor-status'),
    alerts: [marks('#card-alerts > [role="alert"]'), marks('#steps-alerts [role="alert"]')],
    metrics: {
      label: [style('.phosphor-card__metrics dt').color, style('.phosphor-card__metrics dt').fontSize],
      value: style('.phosphor-card__metrics dd').color,
      figures: style('.phosphor-card__metrics dd').fontVariantNumeric,
      margin: style('.phosphor-card__metrics dd').marginLeft,
      inside: inside('.phosphor-card__metrics', '#card'),
      columns: style('.phosphor-card__metrics').gridTemplateColumns.split(' ').length,
    },
    table: {
      head: [...line('.phosphor-table thead th', 'Bottom'), style('.phosphor-table thead th').borderBottomColor],
      row: [...line('.phosphor-table tbody td', 'Bottom'), style('.phosphor-table tbody td').borderBottomColor],
      sides: [style('.phosphor-table td').borderLeftWidth, style('.phosphor-table').borderCollapse],
      align: ['thead th', 'thead th.phosphor-table__number', 'tbody th', 'tbody td.phosphor-table__number']
        .map((cell) => style(`.phosphor-table ${cell}`).textAlign),
      weight: [style('.phosphor-table thead th').fontWeight, style('.phosphor-table tbody th').fontWeight],
      figures: style('.phosphor-table tbody td.phosphor-table__number').fontVariantNumeric,
      wrap: style('.phosphor-table tbody td.phosphor-table__number').whiteSpace,
      name: [style('.phosphor-table__name').fontFamily === style('.phosphor-menu').fontFamily,
             style('.phosphor-table__name').whiteSpace],
      size: style('.phosphor-table').fontSize,
      scroll: [style('.phosphor-table__box').overflowX,
               find('.phosphor-table__box').scrollWidth > find('.phosphor-table__box').clientWidth],
    },
    mark: {
      lines: ink('#state .phosphor-status > span').length,
      drop: Math.round(ink('#state .phosphor-status > span')[0].bottom - ink('#beside')[0].bottom),
    },
    field: {
      ...item('#field'), edge: style('#field').borderTopColor,
      hint: style('#field', '::placeholder').color, fits: box('#field').right <= root.clientWidth,
    },
    meter: [box('#meter-38').width - find('#meter-38').parentElement.clientWidth,
            box('#meter-38').height],
    listed: ['#listed-link', '#listed-button'].map((id) => box(id).height),
    items: Object.fromEntries(['plain', 'not', 'pressed', 'link', 'current'].map(
      (id) => [id, item(`#${id}`)])),
    keys: ['pressed', 'current'].map((id) => style(`#${id} .phosphor-menu__key`).color),
  };
}"""


def _hex(value: str) -> str:
    return Color(value).to_string(hex=True)


def _ratio(front: str, back: str) -> float:
    return Color(front).contrast(back, method="wcag21")


def _service_page(page: Page, width: int, manual: ThemeMode | None = None, **media: Any) -> None:
    """Open the page with no reset of a box model. `manual` is the theme that the page sets."""
    root = f' data-theme="{manual}"' if manual else ""
    page.set_viewport_size({"width": width, "height": 900})
    page.emulate_media(reduced_motion="reduce", **media)
    page.set_content(
        f"<!doctype html><html{root}><head><style>"
        f"{phosphor_css()}body {{ background-color: var(--color-bg); color: var(--color-fg) }}"
        f"</style></head><body>{_SERVICE_PARTS}</body></html>"
    )


def _meter_paint(page: Page, value: int) -> dict[str, tuple[str, float, float]]:
    """The background, the top and the width of the track and of the value of a meter. The two are
    in the shadow tree of the browser, which only the DevTools protocol reads."""
    session = page.context.new_cdp_session(page)
    session.send("DOM.enable")
    session.send("CSS.enable")
    document = session.send("DOM.getDocument", {"depth": -1, "pierce": True})
    nodes = [document["root"]]
    found: dict[str, tuple[str, float, float]] = {}
    inside: set[int] = set()
    while nodes:
        node = nodes.pop()
        children = [*node.get("shadowRoots", []), *node.get("children", [])]
        attributes = node.get("attributes", [])
        pairs = dict(zip(attributes[::2], attributes[1::2], strict=True))
        if pairs.get("id") == f"meter-{value}" or node["nodeId"] in inside:
            inside |= {child["nodeId"] for child in children}
            name = str(pairs.get("pseudo", pairs.get("id", "")))
            if name.endswith(("-meter-bar", "-value", f"meter-{value}")):
                computed = session.send("CSS.getComputedStyleForNode", {"nodeId": node["nodeId"]})[
                    "computedStyle"
                ]
                quad = session.send("DOM.getBoxModel", {"nodeId": node["nodeId"]})["model"]
                ground = next(e["value"] for e in computed if e["name"] == "background-color")
                found[name] = (ground, quad["border"][1], quad["width"])
        nodes.extend(children)
    session.detach()
    return found


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("theme", THEME_MODES)
def test_the_parts_of_a_service_page_have_their_form_in_each_theme(
    chrome_page: Page, theme: ThemeMode
) -> None:
    """Google Chrome draws the parts at 1280 px and at 400 px. The status is on the top border of its
    card. A status of three lines stays in the card, above the title, and ends one side space before the edge.
    A status that is a paragraph keeps its color in a card and in a step. Each text has 4.5:1 or
    more and the border of a field has 3:1 or more. The table has the rules T2 to T4 and T7. The
    page does not scroll to the side."""
    page, values = chrome_page, {name: str(value) for name, value in tokens(theme).items()}
    seen: dict[int, dict[str, Any]] = {}
    for width in (1280, 400):
        _service_page(page, width, color_scheme=theme)
        seen[width] = page.evaluate(_SERVICE_MEASURES)

    for width, found in seen.items():
        ground = found["page"]
        assert (_hex(ground), found["sideways"]) == (values["color-bg"], False)
        assert found["slot"] == {
            "onBorder": True,
            "left": 17,
            "right": 17,
            "ground": ground,
            "long": [True] * 2,
            "shape": 14,
        }
        assert [
            {state: [_hex(value) for value in pair] for state, pair in marks.items()}
            for marks in (found["status"], *found["alerts"])
        ] == [
            {
                state: [values[f"color-status-{_STATE_COLORS.get(state, state)}"]] * 2
                for state, _word in _STATES
            }
        ] * 3
        assert min(_ratio(pair[0], ground) for pair in found["status"].values()) >= 4.5
        metrics = found["metrics"]
        assert (_hex(metrics["label"][0]), metrics["label"][1]) == (
            values["color-fg-muted"],
            "14px",
        )
        assert (_hex(metrics["value"]), metrics["figures"]) == (
            values["color-fg"],
            "lining-nums tabular-nums",
        )
        assert (metrics["margin"], metrics["inside"], metrics["columns"]) == ("0px", True, 2)
        table = found["table"]
        assert (*table["head"][:2], _hex(table["head"][2])) == ("2px", "solid", values["color-fg"])
        assert (*table["row"][:2], _hex(table["row"][2])) == (
            "1px",
            "solid",
            values["color-border"],
        )
        assert table["sides"] == ["0px", "collapse"]
        assert (table["align"], table["weight"]) == (["left", "right"] * 2, ["600", "400"])
        assert (table["figures"], table["wrap"], table["size"]) == (
            "lining-nums tabular-nums",
            "nowrap",
            "14px",
        )
        assert table["name"] == [True, "nowrap"]
        assert table["scroll"] == ["auto", width == 400]
        assert found["mark"] == {"lines": 1, "drop": 0}
        field = found["field"]
        assert (field["border"], field["height"], field["family"], field["fits"]) == (
            "1px",
            True,
            True,
            True,
        )
        assert _ratio(field["edge"], ground) >= 3
        assert min(_ratio(field["hint"], ground), _ratio(field["text"], ground)) >= 4.5


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("theme", THEME_MODES)
def test_a_menu_item_reads_its_state_from_the_aria_attribute(
    chrome_page: Page, theme: ThemeMode
) -> None:
    """A menu item that is a button shows no style of a browser button. `aria-pressed="true"` and
    `aria-current="page"` show inverse video, and the value `false` does not. The keyboard focus
    shows an outline. A link and a button have the same height in a list."""
    page, values = chrome_page, {name: str(value) for name, value in tokens(theme).items()}
    _service_page(page, 1280, color_scheme=theme)
    found = page.evaluate(_SERVICE_MEASURES)
    clear, inverse = "rgba(0, 0, 0, 0)", (values["color-bg"], values["color-fg"])
    items = found["items"]

    assert {
        name: (_hex(item["text"]), item["ground"])
        for name, item in items.items()
        if name in ("plain", "not", "link")
    } == {
        "plain": (values["color-fg"], clear),
        "not": (values["color-fg"], clear),
        "link": (values["color-fg"], clear),
    }
    assert [
        (_hex(items[name]["text"]), _hex(items[name]["ground"])) for name in ("pressed", "current")
    ] == [inverse] * 2
    assert [_hex(color) for color in found["keys"]] == [values["color-bg"]] * 2
    assert {
        (item["border"], item["size"], item["family"], item["height"]) for item in items.values()
    } == {("0px", "14px", True, True)}
    assert found["listed"][0] == found["listed"][1] >= 24

    under_the_pointer = {}
    for name in ("plain", "field"):
        page.locator(f"#{name}").hover(force=True)
        under_the_pointer[name] = page.evaluate(
            "(id) => { const s = getComputedStyle(document.getElementById(id));"
            " return [s.color, s.backgroundColor, s.borderTopColor]; }",
            name,
        )
    assert [_hex(value) for value in under_the_pointer["plain"][:2]] == list(inverse)
    assert _hex(under_the_pointer["field"][2]) == values["color-accent"]

    outlines = set()
    for selector in ("#plain", "#pressed", "#current", "#field", ".phosphor-table__box"):
        page.locator(selector).focus()
        outlines.add(
            page.evaluate(
                "() => { const s = getComputedStyle(document.activeElement);"
                " return `${s.outlineWidth} ${s.outlineStyle} ${s.outlineColor}`; }"
            )
        )
    assert [(line[:9], _hex(line[10:])) for line in outlines] == [
        ("2px solid", values["color-focus"])
    ]


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("theme", THEME_MODES)
def test_a_meter_shows_its_value_and_its_region(chrome_page: Page, theme: ThemeMode) -> None:
    """The browser takes the length and the region of a `<meter>` from its attributes, so the page
    needs no style attribute. The value has the color of its region and 3:1 or more on the page and
    on the track, and it is on the track. The meter is as wide as its container and 4 px high."""
    page, values = chrome_page, {name: str(value) for name, value in tokens(theme).items()}
    _service_page(page, 400, color_scheme=theme)
    assert page.evaluate(_SERVICE_MEASURES)["meter"] == [0, 4]
    regions = {
        38: ("optimum", "ok"),
        75: ("suboptimum", "warn"),
        93: ("even-less-good", "error"),
    }

    for value, (region, status) in regions.items():
        paint = _meter_paint(page, value)
        track, bar = paint["-webkit-meter-bar"], paint[f"-webkit-meter-{region}-value"]
        assert (_hex(track[0]), _hex(bar[0])) == (
            values["color-border"],
            values[f"color-status-{status}"],
        )
        assert (track[1], bar[1]) == (paint[f"meter-{value}"][1],) * 2
        assert bar[2] / track[2] == pytest.approx(value / 100, abs=0.01)
        assert min(_ratio(bar[0], values["color-bg"]), _ratio(bar[0], track[0])) >= 3


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("theme", THEME_MODES)
@pytest.mark.parametrize("manual", THEME_MODES)
def test_the_parts_stay_readable_in_forced_colors(
    chrome_page: Page, theme: ThemeMode, manual: ThemeMode
) -> None:
    """With forced colors, the browser removes each background. A selected menu item keeps a ground
    and a text of the system, and its focus outline has a color of the system. A meter keeps its value
    and gets a line around its track. A status keeps its shape and its word. The theme that the page
    sets does not change this."""
    page = chrome_page
    _service_page(page, 1280, manual, color_scheme=theme, forced_colors="active")
    found = page.evaluate(_SERVICE_MEASURES)
    ground, items = found["page"], found["items"]
    paint = _meter_paint(page, 75)
    outline = page.evaluate(
        "() => { const s = getComputedStyle(document.querySelector('.phosphor-meter'));"
        " return [s.outlineStyle, s.outlineColor]; }"
    )

    for name in ("pressed", "current"):
        assert _ratio(items[name]["text"], items[name]["ground"]) >= 4.5
        assert _ratio(items[name]["ground"], ground) >= 3
        page.locator(f"#{name}").focus()
        ring = page.evaluate("getComputedStyle(document.activeElement).outlineColor")
        assert _hex(ring) == _hex(items["not"]["text"])
    assert _ratio(items["not"]["text"], ground) >= 4.5
    assert _ratio(paint["-webkit-meter-suboptimum-value"][0], ground) >= 3
    assert _hex(paint["-webkit-meter-bar"][0]) == _hex(ground)
    assert (outline[0], _ratio(outline[1], ground) >= 3) == ("solid", True)
    assert min(_ratio(color, ground) for pair in found["status"].values() for color in pair) >= 4.5
