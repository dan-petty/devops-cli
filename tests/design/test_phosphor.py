"""The phosphor layer of the design base: its tokens in both themes and the component stylesheet
`css/phosphor.css`, which reads only token variables (docs/DESIGN.md, "Phosphor layer", #10917)."""

from __future__ import annotations

import re
from typing import Any, Final

import pytest
from playwright.sync_api import Page

from devops_cli.design import THEME_MODES, phosphor_css, tokens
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

_COMPONENT_HEADER: Final[list[str]] = ["Component", "Class", "Use"]
# The frame of the first screen of a home page. It holds the display heading and the one-time
# intro, and it is not one of the 11 components.
_HERO: Final[str] = "phosphor-hero"
_REDUCED_MOTION: Final[str] = "@media (prefers-reduced-motion: no-preference)"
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
# no unit are not sizes of the design.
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


def test_the_stylesheet_holds_one_class_for_each_of_the_11_components() -> None:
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
        11,
        11,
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


def test_each_media_rule_is_a_breakpoint_or_the_reduced_motion_query() -> None:
    assert {rule.media for rule in _rules()} == {
        "",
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
