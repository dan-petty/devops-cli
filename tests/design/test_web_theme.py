"""The theme of the reports and of the web UI reads the design variables (docs/DESIGN.md, rows
"Reports", "Content-store indexes" and "HTML artifacts of agents", #10919).

`web/src/styles.css` is the source of the bundle `assets/ui/devops-ui.css` (`make web-ui`). It
imports the four token CSS files and maps the theme variables of Tailwind CSS v4 and of
Hummingbird to the token variables. `src/devops_cli/design/css/report.css` holds the same report
components in plain CSS. The ast-grep rules `css-color-literal` and `css-font-literal` hold the
two stylesheets free of a color literal and of a font name.

The tests with the mark `browser` write a project review and a content-store index to a folder
with the packaged bundle, and open them at 400 px and 1280 px in the light and the dark scheme.
The contrast check is the check of the docs site: `contrast_pairs` and `contrast_failures` of
`.github/scripts/docs_theme_check.py`, which run the axe rule `color-contrast`. `chrome_page`
(`tests/support/chrome.py`) opens a page in the Google Chrome of the runner image; the test skips
where Chrome is absent.
"""

from __future__ import annotations

import importlib.util
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from itertools import product
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import pytest
from coloraide import Color
from playwright.sync_api import Page

from devops_cli.design import THEME_MODES, ThemeMode, tokens
from devops_cli.roadmap.project_review.assets import (
    ASSETS_DIR,
    UI_CSS_REL_PATH,
    stage_local_assets,
)
from devops_cli.roadmap.project_review.data import (
    Collection,
    Fact,
    FactStatus,
    ReviewData,
    ReviewWindow,
    WindowKind,
)
from devops_cli.roadmap.project_review.page import render_review_page
from devops_cli.store.indexes import IndexObjectEntry, render_index_html
from devops_cli.store.kinds import index_keys, resolve_content_kind
from tests.support.design_tokens import CSS_FILES, DESIGN_SPEC, PACKAGE_DESIGN_DIR, package_css
from tests.support.markdown_tables import tables
from tests.support.paths import REPO_ROOT

_WEB_STYLESHEET: Final[str] = "web/src/styles.css"
_REPORT_STYLESHEET: Final[str] = "src/devops_cli/design/css/report.css"
_TOKEN_SOURCE: Final[str] = "design/tokens/"
# The report components that the two stylesheets hold.
_COMPONENTS: Final[tuple[str, ...]] = (
    ".report-topbar",
    ".section-nav",
    ".kpi-grid",
    ".kpi-card",
    ".slo-band",
    ".slo-tile",
    ".chart-card",
    ".status-mark",
    ".label-pill",
    ".empty-state",
    ".coverage-details",
)
# A grid of tiles: it sets a layout and reads no color, no font and no radius.
_GRIDS: Final[frozenset[str]] = frozenset({".kpi-grid", ".slo-band"})
# The token groups that the issue names: colors, font families and radii.
_DESIGN_GROUPS: Final[tuple[str, ...]] = ("color-", "font-family-", "radius-")
_STEPS: Final[tuple[str, ...]] = ("subtle", "muted", "default", "highlight", "emphasis")
_SHADES: Final[tuple[str, ...]] = ("-lighter", "-light", "", "-dark", "-darker")
_ROLES: Final[tuple[str, ...]] = ("primary", "secondary", "danger", "warning", "success", "info")
# The color variables of the theme of Hummingbird 1.4 (`themes/default.css`), the font families
# and the radii of the theme of Tailwind CSS 4.3, and its font weights.
_THEME_VARIABLES: Final[frozenset[str]] = frozenset(
    [f"{group}-color-{step}" for group, step in product(("background", "text", "border"), _STEPS)]
    + [f"color-{role}{shade}" for role, shade in product(_ROLES, _SHADES)]
    + ["color-neutral", "color-inverse", "font-sans", "font-serif", "font-mono"]
    + [f"radius-{size}" for size in ("xs", "sm", "md", "lg", "xl", "2xl", "3xl", "4xl")]
    + [
        f"font-weight-{weight}"
        for weight in (
            "thin",
            "extralight",
            "light",
            "normal",
            "medium",
            "semibold",
            "bold",
            "extrabold",
            "black",
        )
    ]
)
# Theme variables that each page of the bundle reads, so the bundle declares them.
_BUILT_THEME_VARIABLES: Final[tuple[str, ...]] = (
    "background-color-default",
    "text-color-default",
    "border-color-default",
    "color-primary",
    "font-sans",
)
_TARGETS: Final[tuple[str, ...]] = ("Reports", "Content-store indexes", "HTML artifacts of agents")
_THEME_CHECK: Final[str] = ".github/scripts/docs_theme_check.py"
_WIDTHS: Final[tuple[int, ...]] = (400, 1280)
_VIEWPORT_HEIGHT: Final[int] = 900
_FIRST_FONT: Final[str] = "Source Sans 3"
# The key of the theme switch that is in use: the script of the bundle draws it, so the page is
# complete when it shows.
_MOUNTED: Final[str] = "button[data-theme-choice][aria-pressed='true']"
# The theme variables of the root element with a value that differs from the value of their token
# variable, the sideways scroll, and the colors, the font and the radius that the page draws. The
# bundle declares only the theme variables that a rule reads, so a variable with no value is not
# a fault.
_MEASURE_JS: Final[str] = """(themeMap) => {
  const root = document.documentElement;
  const rootStyle = getComputedStyle(root);
  const value = (name) => rootStyle.getPropertyValue('--' + name).trim();
  const body = getComputedStyle(document.body);
  const key = getComputedStyle(document.querySelector('button[data-theme-choice]'));
  return {
    unmapped: Object.entries(themeMap)
      .filter(([theme, token]) => value(theme) !== '' && value(theme) !== value(token))
      .map(([theme]) => theme),
    sideways: root.scrollWidth > root.clientWidth,
    background: body.backgroundColor,
    text: body.color,
    font: body.fontFamily,
    radius: key.borderTopLeftRadius,
  };
}"""
_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_VAR = re.compile(r"var\(--([a-z0-9-]+)")
_ONE_VAR = re.compile(r"var\(--([a-z0-9-]+)\)")
# A rule with no rule inside it: its selector list and its declarations.
_RULE = re.compile(r"([^{};]+)\{([^{}]*)\}")
_CUSTOM_PROPERTY = re.compile(r"(?<![\w-])--([a-z0-9-]+)\s*:\s*([^;{}]+)")


def _web_css() -> str:
    text = (REPO_ROOT / _WEB_STYLESHEET).read_text(encoding="utf-8")
    return _COMMENT.sub("", text)


def _bundle() -> str:
    return (ASSETS_DIR / UI_CSS_REL_PATH).read_text(encoding="utf-8")


def _theme_map(text: str) -> dict[str, str]:
    """Each custom property that a stylesheet text sets, with its last value."""
    return {name: " ".join(value.split()) for name, value in _CUSTOM_PROPERTY.findall(text)}


def _component_variables(text: str, component: str) -> set[str]:
    """The color, font family and radius variables that the rules of one component read. A rule is
    a rule of the component when a selector of its list holds the class of the component."""
    member = re.compile(re.escape(component) + r"(?![\w-])")
    return {
        name
        for selectors, declarations in _RULE.findall(text)
        if member.search(selectors)
        for name in _VAR.findall(declarations)
        if name.startswith(_DESIGN_GROUPS)
    }


def test_each_variable_that_the_web_stylesheet_reads_is_a_design_variable() -> None:
    """Each `var()` of `web/src/styles.css` reads a variable that the token CSS declares, and no
    `color-mix()` call makes a color."""
    text = _web_css()

    assert (sorted(set(_VAR.findall(text)) - set(tokens("light"))), "color-mix(" in text) == (
        [],
        False,
    )


def test_the_web_stylesheet_maps_each_theme_variable_to_one_design_variable() -> None:
    """The stylesheet sets each color, font family, font weight and radius variable of the theme of
    Tailwind CSS and of Hummingbird, and each custom property that it sets has the value of one
    token variable. The two breakpoint literals must match the token breakpoints because CSS media
    queries cannot use custom properties (#11011)."""
    declared = _theme_map(_web_css())
    design = tokens("light")
    allowed_breakpoints = {
        "breakpoint-md": str(design["breakpoint-md"]),
        "breakpoint-lg": str(design["breakpoint-lg"]),
    }
    literal = {
        name: value
        for name, value in declared.items()
        if not (
            ((match := _ONE_VAR.fullmatch(value)) and match[1] in design)
            or (name in allowed_breakpoints and value == allowed_breakpoints[name])
        )
    }

    assert (literal, sorted(_THEME_VARIABLES - set(declared))) == ({}, [])


def test_theme_ts_has_no_color_literal_and_reads_design_tokens() -> None:
    """`web/src/theme.ts` reads chart colors from design token variables with no literal color."""
    source = (REPO_ROOT / "web" / "src" / "theme.ts").read_text(encoding="utf-8")
    assert re.search(r"#[0-9a-fA-F]{3,8}\b", source) is None
    assert re.search(r"\b(?:rgba?|hsla?)\(", source) is None
    referenced = set(re.findall(r'read\("--([a-z0-9-]+)"\)', source))
    assert referenced
    assert sorted(referenced - set(tokens("light"))) == []


def test_tiles_and_status_mark_match_between_web_and_report_css() -> None:
    """`.kpi-card`, `.slo-tile`, and `.status-mark` match in both stylesheets, with no `::before`."""
    web = _web_css()
    report = package_css("report")
    assert ".status-mark::before" not in web

    def decls(text: str, selector: str) -> dict[str, str]:
        found: dict[str, str] = {}
        for selectors, body in _RULE.findall(text):
            if any(part.strip() == selector for part in selectors.split(",")):
                for line in body.split(";"):
                    if ":" in line:
                        prop, val = line.split(":", 1)
                        found[prop.strip()] = " ".join(val.split())
        return found

    for selector in (".kpi-card", ".slo-tile", ".status-mark"):
        assert decls(web, selector) == decls(report, selector), selector
    for state in ("ok", "warn", "fail", "info", "unknown"):
        selector = f".status-mark.status-{state}"
        assert decls(report, selector)["color"], selector
        assert decls(web, selector)["color"] == decls(report, selector)["color"], selector


def test_no_uppercase_text_transform_in_web_or_report_css() -> None:
    """Neither `web/src/styles.css` nor `report.css` sets `text-transform: uppercase`."""
    for name, text in ((_WEB_STYLESHEET, _web_css()), (_REPORT_STYLESHEET, package_css("report"))):
        assert re.search(r"text-transform\s*:\s*uppercase", text) is None, name


def test_web_stylesheet_source_paths_resolve() -> None:
    """Each `@source` directive in `web/src/styles.css` resolves to an existing directory."""
    css_path = REPO_ROOT / _WEB_STYLESHEET
    sources = re.findall(r'@source\s+"([^"]+)"', _web_css())
    assert sources
    for raw in sources:
        assert (css_path.parent / raw).resolve().is_dir(), raw


def test_web_media_queries_and_bundle_use_token_breakpoints() -> None:
    """`web/src/styles.css` media queries and built bundle use token breakpoints `40rem`/`75rem`."""
    web_widths = set(re.findall(r"@media\s*\([^)]*?(?:min|max)-width\s*:\s*([^)\s]+)", _web_css()))
    assert web_widths == {"40rem", "75rem"}
    bundle = _bundle()
    assert "40rem" in bundle
    assert "75rem" in bundle
    assert "width>=48rem" not in bundle
    assert "width>=64rem" not in bundle


def test_the_bundle_declares_each_design_variable_as_often_as_the_token_files() -> None:
    """The bundle holds one declaration of a base token and one declaration of a theme token for
    each of its three selectors, as the four token CSS files do. Tailwind CSS thus adds no second
    value for a name that it shares with a token, such as `--radius-sm`."""
    bundle = _bundle()
    token_css = "".join(
        (PACKAGE_DESIGN_DIR / f"tokens-{file}.css").read_text(encoding="utf-8")
        for file in CSS_FILES
    )

    def count(text: str, name: str) -> int:
        return len(re.findall(rf"(?<![\w-])--{re.escape(name)}\s*:", text))

    differing = {
        name: (count(bundle, name), count(token_css, name))
        for name in tokens("light")
        if name.startswith(("color-", "font-", "radius-"))
        and count(bundle, name) != count(token_css, name)
    }

    assert differing == {}


def test_the_last_value_of_each_theme_variable_in_the_bundle_is_its_design_variable() -> None:
    """The bundle is the build of the stylesheet: a theme variable that the bundle declares has
    the token variable of the stylesheet as its last value, after the values of Hummingbird for
    the light and the dark variant. A theme variable with the name of a token has no declaration
    of its own."""
    declared = _theme_map(_web_css())
    bundle = _bundle()
    built = _theme_map(bundle)
    own = {name: value for name, value in declared.items() if value != f"var(--{name})"}
    shared = sorted(set(declared) - set(own))

    assert {name: built[name] for name in own if built.get(name, own[name]) != own[name]} == {}
    assert [name for name in shared if f"--{name}:var(--{name})" in bundle] == []
    assert [name for name in _BUILT_THEME_VARIABLES if name not in built] == []


@pytest.mark.parametrize("component", _COMPONENTS)
def test_a_report_component_reads_the_same_design_variables_in_both_stylesheets(
    component: str,
) -> None:
    """The rules of a report component read the same color, font family and radius variables in
    `report.css`, in `web/src/styles.css` and in the bundle. Only a grid of tiles reads none."""
    web = _component_variables(_web_css(), component)

    assert _component_variables(package_css("report"), component) == web
    assert _component_variables(_bundle(), component) == web
    assert bool(web) == (component not in _GRIDS)


@pytest.mark.parametrize("component", _COMPONENTS)
def test_a_report_component_has_a_rule_in_each_stylesheet(component: str) -> None:
    """Each report component has a rule in `report.css`, in `web/src/styles.css` and in the
    bundle. Without this check, a grid of tiles that a stylesheet does not hold passes the
    comparison of the variables, because the two sets are empty."""
    member = re.compile(re.escape(component) + r"(?![\w-])")
    sheets = {
        _REPORT_STYLESHEET: package_css("report"),
        _WEB_STYLESHEET: _web_css(),
        "bundle": _bundle(),
    }

    assert [
        name
        for name, text in sheets.items()
        if not any(member.search(selectors) for selectors, _ in _RULE.findall(text))
    ] == []


def test_the_design_spec_rows_name_the_stylesheets_and_the_token_source() -> None:
    """The rows of the reports, of the content-store indexes and of the HTML artifacts of agents
    name the two stylesheets and the source of the token variables."""
    target_table = next(
        rows for header, *rows in tables(DESIGN_SPEC) if header == ["Target", "Rules", "Item"]
    )
    rules = {row[0]: row[1] for row in target_table}
    names = (_WEB_STYLESHEET, _REPORT_STYLESHEET, _TOKEN_SOURCE)

    assert {
        target: [name for name in names if name not in rules[target]] for target in _TARGETS
    } == {target: [] for target in _TARGETS}


def _theme_check() -> ModuleType:
    """The layout check of the docs site, loaded from its script file."""
    spec = importlib.util.spec_from_file_location("docs_theme_check", REPO_ROOT / _THEME_CHECK)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fact(fact_id: str, section: str, value: Any, n: int | None, read_at: datetime) -> Fact:
    return Fact(
        id=fact_id,
        section=section,
        value=value,
        unit="issues" if section == "activity" else "commits",
        n=n,
        source="listing" if section == "activity" else "git",
        query="repos/{repo}/issues?state=all" if section == "activity" else "git log",
        definition=f"The fact {fact_id} of the window.",
        read_at=read_at,
        status=FactStatus.OK,
    )


def _review_page(folder: Path) -> str:
    """Write a project review with three facts and the packaged bundle, and give its URL."""
    start = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    end = start + timedelta(days=7)
    data = ReviewData(
        repo="example/project",
        window=ReviewWindow(
            kind=WindowKind.PERIOD,
            id="last-7d",
            base_sha="a" * 40,
            head_sha="b" * 40,
            start=start,
            end=end,
            previous_id=None,
        ),
        facts=[
            _fact("listing.issues_opened", "activity", 9, None, end),
            _fact("listing.issues_closed", "activity", {"completed": 3, "not_planned": 1}, 4, end),
            _fact("git.commit_types", "changes", {"feat": 5, "fix": 4, "docs": 3}, 12, end),
        ],
        disagreements=[],
        collection=Collection(reads={"listing": 1}, seconds=0.5),
    )
    stage_local_assets(folder)
    page = folder / "review.html"
    page.write_text(render_review_page(data), encoding="utf-8")
    return page.resolve().as_uri()


def _index_page(folder: Path) -> str:
    """Write the content-store index of the project reviews with the packaged bundle, and give
    its URL. The index loads the bundle from the folder above it, as in a bucket."""
    spec = resolve_content_kind("project-review")
    stage_local_assets(folder)
    page = folder / index_keys(spec)[0]
    page.parent.mkdir(parents=True)
    page.write_bytes(
        render_index_html(
            spec,
            [
                IndexObjectEntry(key="project-review/example/project/index.html", size=500),
                IndexObjectEntry(
                    key="project-review/example/project/2026-W46/index.html", size=4096
                ),
                IndexObjectEntry(
                    key="project-review/example/project/2026-W46/data.json", size=12000
                ),
            ],
        )
    )
    return page.resolve().as_uri()


_PAGES: Final[dict[str, Callable[[Path], str]]] = {"report": _review_page, "index": _index_page}


def _hex(color: str) -> str:
    return str(Color(color).convert("srgb").to_string(hex=True))


def _view_faults(page: Page, check: ModuleType, label: str, theme: ThemeMode) -> list[str]:
    """Each fault of the open view: a theme variable with another value than its token variable, a
    sideways scroll, a page color, a text color, a first font or a key radius that is not the
    token of the theme, and each failure of the contrast check of the docs site."""
    own = {
        name: match[1]
        for name, value in _theme_map(_web_css()).items()
        if (match := _ONE_VAR.fullmatch(value)) and match[1] != name
    }
    palette = tokens(theme)
    measured: dict[str, Any] = page.evaluate(_MEASURE_JS, own)
    drawn = {
        "theme variables with another value": measured["unmapped"],
        "sideways scroll": measured["sideways"],
        "page color": _hex(measured["background"]),
        "text color": _hex(measured["text"]),
        "first font": measured["font"].split(",")[0].strip("\"' "),
        "radius of a theme key": measured["radius"],
    }
    expected = {
        "theme variables with another value": [],
        "sideways scroll": False,
        "page color": _hex(str(palette["color-bg"])),
        "text color": _hex(str(palette["color-fg"])),
        "first font": _FIRST_FONT,
        "radius of a theme key": str(palette["radius-sm"]),
    }
    faults = [
        f"{label}: {name} is {drawn[name]!r}, expected {expected[name]!r}"
        for name in expected
        if drawn[name] != expected[name]
    ]
    return faults + list(check.contrast_failures(label, check.contrast_pairs(page, label)))


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("kind", sorted(_PAGES))
def test_a_report_and_an_index_pass_the_contrast_check_of_the_docs_site_in_chrome(
    chrome_page: Page, tmp_path: Path, kind: str
) -> None:
    """Google Chrome draws a generated report and a generated content-store index at 400 px and
    1280 px in the light and the dark scheme. Each of the 4 views of a page has the page color,
    the text color and the first font of the tokens of its theme, and the keys of the theme
    switch have the small radius. Each theme variable of the stylesheet has the value of its
    token variable. The page does not scroll sideways, and the contrast check of the docs site
    finds a text pair and no pair under 4.5:1."""
    check = _theme_check()
    url = _PAGES[kind](tmp_path)
    page = chrome_page
    faults: list[str] = []

    for theme, width in product(THEME_MODES, _WIDTHS):
        page.set_viewport_size({"width": width, "height": _VIEWPORT_HEIGHT})
        page.emulate_media(color_scheme=theme)
        page.goto(url)
        page.wait_for_selector(_MOUNTED)
        faults.extend(_view_faults(page, check, f"{kind} {width}px {theme}", theme))

    assert faults == []
