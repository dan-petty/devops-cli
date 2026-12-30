"""docs/DESIGN.md states the values that no token type holds as the package and the tokens hold
them: the dash pattern of each chart line, and the widths of the `@media` rules, which cannot read
a custom property. It also states the token counts of the sources and the tokens and rules of the
phosphor layer as the sources hold them."""

from __future__ import annotations

import re
from typing import Final

import pytest
from coloraide import Color

from devops_cli.design import REFERENCE_DASH, SERIES_DASHES, THEME_MODES, ThemeMode, tokens
from tests.support.design_tokens import (
    DESIGN_SPEC,
    DOCS_THEME_CSS_DIR,
    MEDIA_RULE,
    PACKAGE_DESIGN_DIR,
    SOURCE_FILES,
    contrast_rules,
    css_name,
    css_variables,
    docs_theme_css,
    docs_theme_rules,
    source_tokens,
    var_reference,
)
from tests.support.markdown_tables import tables

_DASH_HEADER: Final[list[str]] = ["Line", "Dash array (px)", "Use"]
_MEDIA_WIDTH = re.compile(r"@media[^{`]*\((?:min|max)-width:\s*([0-9.]+[a-z]+)\)")
_COUNT_HEADER: Final[list[str]] = ["File", "Tokens", "Holds"]
_PHOSPHOR_HEADER: Final[list[str]] = ["Token", "Light", "Dark", "Use"]
_PHOSPHOR_TOKENS: Final[tuple[str, ...]] = (
    "color.phosphor",
    "color.amber",
    "color.screen",
    "color.band",
    "color.strip",
    "color.hole",
    "color.glow.text",
    "color.glow.art",
    "color.glow.screen",
    "size.feed",
    "size.band",
    "size.band-period",
    "glow.blur.text",
    "glow.blur.art",
)
# The words of each rule that the phosphor layer changes: the glow, the one-time intro, terminal
# text as decoration, the display size of a hero heading and the radius of cards and panels.
_PHOSPHOR_RULES: Final[tuple[str, ...]] = (
    "`text-shadow`",
    "`drop-shadow`",
    "`prefers-reduced-motion: no-preference`",
    '`aria-hidden="true"`',
    "`calc(var(--font-size-3xl) * 1.6)`",
    "`radius.sm`",
)
_COLOR_SCHEMES: Final[str] = '[data-md-color-scheme="default"], [data-md-color-scheme="slate"]'
_TARGET_HEADER: Final[list[str]] = ["Target", "Rules", "Item"]
# The words of the row "Start page" that name the start page of dan-petty/homelab and its route
# for the design base (#11017).
_VUE_START_PAGE: Final[tuple[str, ...]] = (
    "Vue start page",
    "dan-petty/homelab#1491",
    "Homelab does not use Homepage",
    "`devops design export`",
)


# The header of each table of numbered rules.
_RULE_HEADER: Final[list[str]] = ["Rule", "Name", "Rule text"]
# The largest OKLCh chroma of a ground behind text (rule D11).
_GROUND_CHROMA: Final[float] = 0.02


def _dash(cell: str) -> tuple[int, ...]:
    """The dash array of a cell such as "`6 3`"; "`solid`" is no dash."""
    text = cell.strip("`")
    return () if text == "solid" else tuple(int(length) for length in text.split())


def test_the_spec_names_the_dash_pattern_of_each_series_and_of_a_reference_line() -> None:
    rows = next(rows for header, *rows in tables(DESIGN_SPEC) if header == _DASH_HEADER)

    assert {line: _dash(dash) for line, dash, _use in rows} == {
        "Series 1": SERIES_DASHES[0],
        "Series 2": SERIES_DASHES[1],
        "Series 3": SERIES_DASHES[2],
        "Reference": REFERENCE_DASH,
    }


def test_the_spec_states_the_token_counts_of_the_sources() -> None:
    """The table of the sources, the count of the built CSS variables and the count of the
    contrast rules are the counts of `design/tokens/`."""
    text = DESIGN_SPEC.read_text(encoding="utf-8")
    rows = next(rows for header, *rows in tables(DESIGN_SPEC) if header == _COUNT_HEADER)
    counts = {file: len(source_tokens(file)) for file in SOURCE_FILES}
    built = re.search(
        r"The build gives (\d+) CSS variables: (\d+) base and (\d+) for each theme", text
    )
    checked = re.search(r"(\d+) rules for each theme, (\d+) in total", text)
    rules = len(contrast_rules("light"))

    assert built is not None
    assert checked is not None
    assert (
        {name.strip("`").removesuffix(".tokens.json"): int(count) for name, count, _holds in rows},
        [int(number) for number in built.groups()],
        [int(number) for number in checked.groups()],
        len(contrast_rules("dark")),
    ) == (
        counts,
        [counts["base"] + counts["light"], counts["base"], counts["light"]],
        [rules, 2 * rules],
        rules,
    )


def test_the_spec_lists_each_token_of_the_phosphor_layer_with_its_built_values() -> None:
    light, dark = tokens("light"), tokens("dark")
    rows = next(rows for header, *rows in tables(DESIGN_SPEC) if header == _PHOSPHOR_HEADER)

    assert {
        name.strip("`"): (in_light.strip("`"), in_dark.strip("`"))
        for name, in_light, in_dark, _use in rows
    } == {
        name: (str(light[css_name(name)]), str(dark[css_name(name)])) for name in _PHOSPHOR_TOKENS
    }


def test_the_spec_states_each_rule_that_the_phosphor_layer_changes() -> None:
    text = DESIGN_SPEC.read_text(encoding="utf-8")
    section = text.partition("\n## Phosphor layer\n")[2].partition("\n## ")[0]

    assert [words for words in _PHOSPHOR_RULES if words not in section] == []


def test_the_rules_of_each_family_have_consecutive_numbers() -> None:
    """The tables of the chart, table, drawing, fact and page rules number each rule one time, in
    order, so that a text can name a rule such as D4."""
    numbers: dict[str, list[int]] = {}
    for header, *rows in tables(DESIGN_SPEC):
        if header == _RULE_HEADER:
            for name, *_cells in rows:
                numbers.setdefault(name[0], []).append(int(name[1:]))

    assert numbers == {
        family: list(range(1, count + 1))
        for family, count in {"C": 15, "T": 10, "D": 13, "F": 8, "P": 7}.items()
    }


def test_each_table_row_has_the_cells_of_its_header() -> None:
    """A `|` with no backslash ends a cell, also in a code span, and GitHub drops each cell after
    the last column. Then a rule ends in the middle of its text."""
    cells = 0
    cut: list[str] = []
    for line in DESIGN_SPEC.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            cells = 0
            continue
        found = len(re.findall(r"(?<!\\)\|", line)) - 1
        cells = cells or found
        if found != cells:
            cut.append(line[:40])

    assert cut == []


@pytest.mark.parametrize("mode", THEME_MODES)
def test_each_ground_behind_text_is_quiet(mode: ThemeMode) -> None:
    """Rule D11: the strong color belongs to the drawing and not behind the text."""
    colors = tokens(mode)
    grounds = ("color-bg", "color-surface", "color-screen", "color-band")

    assert {
        name: chroma
        for name in grounds
        if (chroma := Color(str(colors[name])).convert("oklch")["chroma"]) > _GROUND_CHROMA
    } == {}


def test_each_media_width_is_a_breakpoint_token() -> None:
    """The spec, the hand-written CSS of the design package and the docs theme CSS write each
    breakpoint as a literal in `@media`, and each literal is the value of `breakpoint.md` or `breakpoint.lg`."""
    texts = [DESIGN_SPEC.read_text(encoding="utf-8")] + [
        path.read_text(encoding="utf-8")
        for folder in (PACKAGE_DESIGN_DIR / "css", DOCS_THEME_CSS_DIR)
        for path in sorted(folder.rglob("*.css"))
    ]
    widths = {width for text in texts for width in _MEDIA_WIDTH.findall(text)}
    breakpoints = {tokens("light")["breakpoint-md"], tokens("light")["breakpoint-lg"]}

    assert (sorted(widths), sorted(widths - breakpoints)) == (["40rem", "75rem"], [])


def test_the_design_spec_names_the_vue_start_page_and_no_homepage_stylesheet() -> None:
    """Homelab runs a Vue start page and no Homepage workload, so the design spec names the start
    page and no stylesheet that has no user (#11017)."""
    text = DESIGN_SPEC.read_text(encoding="utf-8")
    target_rows = next(rows for header, *rows in tables(DESIGN_SPEC) if header == _TARGET_HEADER)
    rows = {row[0]: row for row in target_rows}
    start_page, hosted_uis = rows["Start page"][1], rows["Hosted service UIs"][1]

    assert (
        sorted(word for word in _VUE_START_PAGE if word not in start_page),
        "argocd.css" in hosted_uis,
        "gitea.css" in hosted_uis,
        "homepage" in hosted_uis.lower(),
        "homepage.css" in text.lower(),
    ) == ([], True, True, False, False)


def test_design_spec_lists_hosted_service_uis_and_their_upstream_options() -> None:
    """docs/DESIGN.md defines the Hosted service UIs target rule and all 9 hosted UIs (#5186)."""
    spec_tables = list(tables(DESIGN_SPEC))
    target_table = next(
        rows for header, *rows in spec_tables if header == ["Target", "Rules", "Item"]
    )
    targets = {row[0]: row for row in target_table}
    assert "Hosted service UIs" in targets
    assert "#5186" in targets["Hosted service UIs"][2]

    inventory_table = next(
        rows
        for header, *rows in spec_tables
        if header == ["Service", "Supported option", "Source", "Decision"]
    )
    by_service = {row[0]: row for row in inventory_table}
    expected = {
        "Argo CD",
        "Gitea",
        "Grafana",
        "Open WebUI",
        "LiteLLM",
        "Qdrant",
        "Mattermost",
        "Prometheus",
        "Traefik",
    }
    assert set(by_service) == expected
    for service in expected:
        _, option, source, decision = by_service[service]
        assert option.strip()
        assert "https://" in source
        assert decision.strip()


def test_each_theme_variable_takes_a_token_variable_under_the_scheme_selectors() -> None:
    """The theme declares its variables on the body element, so the map sits under both scheme
    selectors, and each value is a `var()` of a variable that a token CSS file declares. A size
    line (#10918) holds a token divided by 1.25 under a `--docs-` name, or gives that value back
    to the name of the token."""

    def token_of(name: str, value: str) -> str | None:
        if name.startswith("--docs-"):
            divided = re.fullmatch(r"calc\(var\((--[a-z0-9-]+)\) / 1\.25\)", value)
            return divided[1] if divided and divided[1] == f"--{name[7:]}" else None
        reference = var_reference(value)
        return name if reference == f"--docs-{name[2:]}" else reference

    rules = docs_theme_rules()
    declared = {
        f"--{name}"
        for file in ("tokens-base", "tokens-light", "tokens-dark-docs")
        for name in css_variables(DOCS_THEME_CSS_DIR.parent, file.removeprefix("tokens-"))
    }
    mapped = rules[_COLOR_SCHEMES]
    custom = {
        selector: {name: value for name, value in declarations.items() if name.startswith("--")}
        for selector, declarations in rules.items()
    }
    unknown = {
        (selector, name)
        for selector, declarations in custom.items()
        for name, value in declarations.items()
        if token_of(name, value) not in declared
    }

    assert (
        sorted(unknown),
        mapped["--md-default-bg-color"],
        mapped["--md-code-bg-color"],
        mapped["--md-typeset-a-color"],
        rules['[data-md-color-scheme="slate"][data-md-color-primary]'],
        rules[":root"],
    ) == (
        [],
        "var(--color-bg)",
        "var(--color-surface)",
        "var(--color-accent)",
        {"--md-typeset-a-color": "var(--color-accent)"},
        {"--md-text-font": "var(--font-family-sans)", "--md-code-font": "var(--font-family-mono)"},
    )


def test_the_code_highlight_roles_take_the_syntax_tokens() -> None:
    rules = docs_theme_rules()
    mapped = rules[_COLOR_SCHEMES]
    roles = {name: value for name, value in mapped.items() if name.startswith("--md-code-hl-")}
    own = {"--md-code-hl-comment-color", "--md-code-hl-string-color", "--md-code-hl-keyword-color"}
    other = {value for name, value in roles.items() if name not in own}

    assert (
        roles["--md-code-hl-comment-color"],
        roles["--md-code-hl-string-color"],
        roles["--md-code-hl-keyword-color"],
        other,
        len(roles),
        rules[
            ".highlight .c, .highlight .c1, .highlight .ch, .highlight .cm, .highlight .cs, "
            ".highlight .sd"
        ],
        rules[
            ".highlight .k, .highlight .kd, .highlight .kn, .highlight .kp, .highlight .kr, "
            ".highlight .kt"
        ],
    ) == (
        "var(--color-syntax-comment)",
        "var(--color-syntax-string)",
        "var(--color-syntax-keyword)",
        {"var(--color-fg)"},
        12,
        {"font-style": "italic"},
        {"font-weight": "var(--font-weight-semibold)"},
    )


def test_the_theme_loads_the_three_source_faces_in_one_request() -> None:
    text = docs_theme_css()
    imports = re.findall(r'@import url\("([^"]+)"\);', text)
    families = re.findall(r"family=([^:&]+)", imports[0])

    assert (len(imports), families, imports[0].endswith("&display=swap")) == (
        1,
        ["Source+Code+Pro", "Source+Sans+3", "Source+Serif+4"],
        True,
    )
    assert imports[0].startswith("https://fonts.googleapis.com/css2?")


def test_the_reading_text_is_serif_at_16_px_and_from_40rem_at_18_px() -> None:
    """16 px is `font.size.md` and 18 px is `font.size.lg`. The theme sets the root font size to
    125 %, and the size lines of the stylesheet give each element of the page the size tokens
    divided by 1.25 (tests/docs/test_site_theme.py), so each font size is a size token."""
    rules = docs_theme_rules()
    text = docs_theme_css()
    media = MEDIA_RULE.findall(text)
    sizes = re.findall(r"font-size:\s*([^;]+);", text)

    assert (
        rules[".md-typeset"]["font-family"],
        rules[".md-typeset"]["line-height"],
        rules[".md-typeset"]["font-size"],
        [(width, selector.strip(), " ".join(body.split())) for width, selector, body in media],
        [
            size
            for size in sizes
            if not re.fullmatch(r"var\(--font-size-[a-z0-9]+\)|inherit|125%", size)
        ],
    ) == (
        "var(--font-family-serif)",
        "var(--font-line-height-reading)",
        "var(--font-size-md)",
        [("40rem", ".md-typeset", "font-size: var(--font-size-lg);")],
        [],
    )
    assert rules[
        ".md-typeset h1, .md-typeset h2, .md-typeset h3, .md-typeset h4, .md-typeset h5, "
        ".md-typeset h6, .md-typeset table, .doc-caption, .doc-caption--table"
    ] == {"font-family": "var(--font-family-sans)"}


def test_the_focus_outline_is_the_focus_token_at_the_focus_width() -> None:
    assert docs_theme_rules()[":focus-visible"] == {
        "outline": "var(--border-width-focus) solid var(--color-focus)",
        "outline-offset": "var(--border-width-focus)",
    }
    assert tokens("light")["border-width-focus"] == "2px"


def test_the_caption_classes_take_the_small_muted_style() -> None:
    rules = docs_theme_rules()
    shared = rules[".doc-caption, .doc-caption--table"]

    assert (shared, rules[".doc-caption"], rules[".doc-caption--table"]) == (
        {
            "color": "var(--color-fg-muted)",
            "font-size": "var(--font-size-sm)",
            "line-height": "var(--font-line-height-ui)",
        },
        {"margin": "var(--space-2) 0 0"},
        {"margin": "var(--space-8) 0 var(--space-2)"},
    )


def test_the_theme_maps_mermaid_variables_to_design_tokens() -> None:
    """Zensical Mermaid diagrams take node surface, border, label, edge, and font tokens (#4755)."""
    mapped = docs_theme_rules()[_COLOR_SCHEMES]
    assert {
        "--md-mermaid-font-family": mapped.get("--md-mermaid-font-family"),
        "--md-mermaid-edge-color": mapped.get("--md-mermaid-edge-color"),
        "--md-mermaid-node-bg-color": mapped.get("--md-mermaid-node-bg-color"),
        "--md-mermaid-node-fg-color": mapped.get("--md-mermaid-node-fg-color"),
        "--md-mermaid-label-bg-color": mapped.get("--md-mermaid-label-bg-color"),
        "--md-mermaid-label-fg-color": mapped.get("--md-mermaid-label-fg-color"),
    } == {
        "--md-mermaid-font-family": "var(--font-family-sans)",
        "--md-mermaid-edge-color": "var(--color-fg-muted)",
        "--md-mermaid-node-bg-color": "var(--color-surface)",
        "--md-mermaid-node-fg-color": "var(--color-border-strong)",
        "--md-mermaid-label-bg-color": "var(--color-bg)",
        "--md-mermaid-label-fg-color": "var(--color-fg)",
    }
