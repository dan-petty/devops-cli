"""The page frame of a site of the Vue renderer: its stylesheet and its layout in Google Chrome
(#10937).

The first tests read `src/devops_cli/design/css/docs-site.css`. The tests with the mark `browser`
build a site with four pages, a site with one page, a site with diagrams and a site with a picture
pair, serve them on the loopback interface, and open them at 400 px and 1280 px in the light and the
dark scheme. `chrome_page` (`tests/support/chrome.py`) opens a page in the Google Chrome of the runner image; the test skips
where Chrome is absent.
"""

from __future__ import annotations

import base64
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import TYPE_CHECKING, Any, Final

import pytest
from coloraide import Color
from playwright.sync_api import Browser, Page, Route

from devops_cli.design import THEME_MODES, ThemeMode, tokens
from devops_cli.docs.vue_pages import build_vue_docs_site
from tests.support.design_tokens import package_css, style_rules
from tests.support.docs_site import SITE_SHA, picture_pair, pin_mermaid, write_files
from tests.support.fakes.process import ProcessAnswer
from tests.support.waits import POLL_INTERVAL_SECONDS

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessFake

_BUILT_AT: Final[datetime] = datetime(2026, 12, 15, 1, 0, tzinfo=UTC)
_BREAKPOINT_MD: Final[str] = "@media (min-width: 40rem)"
_BREAKPOINT_LG: Final[str] = "@media (min-width: 75rem)"
_DARK_SCHEME: Final[str] = "@media (prefers-color-scheme: dark)"
_VAR = re.compile(r"var\(--([a-z0-9-]+)")
_CLASS = re.compile(r"\.([a-z][a-z0-9_-]*)")
# A number with a length unit or a time unit. A percentage, a fraction (`1fr`) and a number with
# no unit are not sizes of the design.
_SIZE_LITERAL = re.compile(
    r"(?<![a-z0-9_-])\d*\.?\d+(?:px|rem|em|ch|ex|vw|vh|vmin|vmax|pt|pc|cm|mm|in|ms|s)\b"
)
# The sizes that no token holds: inline code is 0.875 em (docs/DESIGN.md, "Type"), and the two
# other values are the height and the width of the window.
_ALLOWED_LITERALS: Final[set[str]] = {"0.875em", "100vh", "100vw"}
# `card` is the class that the search widget of the UI bundle gives its result list.
_BUNDLE_CLASSES: Final[set[str]] = {"card"}
# The classes that markdown-it-py gives a GitHub alert and its title (#11280).
_MARKDOWN_CLASSES: Final[set[str]] = {"markdown-alert", "markdown-alert-title"}

# The page loads Google Fonts. The test answers that request with an empty stylesheet, so no
# console message depends on the network of the host.
_GOOGLE_FONTS_URL: Final[str] = "https://fonts.googleapis.com/**"
# A built site holds no icon file, and Chrome asks the server for one. The test answers that request
# with no content, so the console errors that the test reads come from the page only.
_FAVICON_URL: Final[str] = "**/favicon.ico"
# The home page holds two badges and an image that is wider than the text. The test answers their
# requests, so the size of each image is known.
_IMAGES_URL: Final[str] = "https://example.com/images/**"
_BADGE_SIZE: Final[tuple[int, int]] = (90, 20)
_WIDE_IMAGE_SIZE: Final[tuple[int, int]] = (1600, 400)
_VIEWPORT_HEIGHT: Final[int] = 900
_MIN_TEXT_CONTRAST: Final[float] = 4.5
# The layout engine rounds a box edge to a fraction of a pixel, so a check of an edge allows 0.5 px.
_EDGE_TOLERANCE_PX: Final[float] = 0.5
# A screen panel has five background layers, and the theme switch has the keys System, Light and
# Dark.
_SCREEN_LAYERS: Final[int] = 5
_THEME_KEYS: Final[int] = 3
_NARROW: Final[int] = 400
# The first width with a menu bar that stays at the top. The bar has two rows at this width.
_MEDIUM: Final[int] = 640
_WIDE: Final[int] = 1280
# A window lower than the text after the heading `Install`, so a jump to the heading scrolls.
_LOW_VIEWPORT_HEIGHT: Final[int] = 240
_LONG_LINE: Final[str] = "sample --version  # " + "a long line of a code block " * 8

# The library of the site with diagrams. It has the two functions of Mermaid that the bundle calls,
# and it draws one node of 900 px in the fill of the theme variables. The source `broken` is a
# syntax error. `.github/scripts/docs_theme_check.py` opens the real pages with the real library.
_LIBRARY: Final[str] = """window.mermaid = {
    configs: [],
    initialize(config) { this.configs.push(config); },
    async render(id, source) {
        if (source.includes('broken')) throw new Error('Parse error');
        const fill = this.configs.at(-1).themeVariables.primaryColor;
        return {svg: `<svg id="${id}" width="100%" viewBox="0 0 900 200" style="max-width: 900px">` +
            `<rect width="900" height="200" fill="${fill}"></rect></svg>`};
    },
};
"""
_DIAGRAM_WIDTH: Final[int] = 900
_DIAGRAM_PAGE: Final[str] = (
    "# Diagrams\n\n```mermaid\nflowchart LR\n    a --> b\n```\n\n"
    "```mermaid\nbroken\n```\n\n## The `second` part\n\n```mermaid\nflowchart TD\n    c --> d\n```\n"
)
_DIAGRAMS_JS: Final[str] = """() => {
    const root = document.documentElement;
    return {
        sideways: root.scrollWidth - root.clientWidth,
        views: [...document.querySelectorAll('.docs-site__diagram [role="region"][tabindex="0"] > svg')]
            .map((svg) => ({
                name: svg.parentElement.getAttribute('aria-label'),
                width: svg.getBoundingClientRect().width,
                scrolls: svg.parentElement.scrollWidth > svg.parentElement.clientWidth,
                fill: svg.querySelector('rect').getAttribute('fill'),
            })),
        sources: [...document.querySelectorAll('code.language-mermaid')].map((code) => ({
            text: code.textContent,
            summary: code.closest('details')?.querySelector('summary').textContent ?? null,
            shown: code.checkVisibility(),
        })),
        configs: window.mermaid?.configs ?? [],
    };
}"""

# A PNG file of one pixel.
_PICTURE: Final[bytes] = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAAAgABSK+kcQAAAABJRU5ErkJggg=="
)
_PICTURE_PAGE: Final[str] = (
    f"# Pictures\n\n{picture_pair('docs/assets/light.png', 'docs/assets/dark.png')}"
)
# The names of the pictures that the page shows and that the browser has loaded.
_PICTURES_JS: Final[str] = """() => [...document.querySelectorAll('.docs-site__prose img')]
    .filter((img) => img.checkVisibility() && img.complete && img.naturalWidth > 0)
    .map((img) => img.src.split('/').at(-1))"""
# The green-bar bands of a code block: the height of one band, the distance from one band to the
# next, the line height of the code, and the distance from the first band to the first line.
_BANDS_JS: Final[str] = """() => {
    const code = document.querySelector('.docs-site__code code');
    const panel = getComputedStyle(code.parentElement);
    const edge = code.parentElement.getBoundingClientRect().top;
    const pixels = (value) => parseFloat(value.match(/([\\d.]+)px/)[1]);
    return {
        band: pixels(panel.backgroundImage.split('linear-gradient').at(-1)),
        period: pixels(panel.backgroundSize.split(',').at(-1)),
        line: parseFloat(getComputedStyle(code).lineHeight),
        offset: code.getBoundingClientRect().top - edge
            - parseFloat(panel.borderTopWidth) - parseFloat(panel.paddingTop),
        origin: panel.backgroundOrigin.split(', ').at(-1),
    };
}"""

# Each text of the frame, with the box it stands in. `ground` goes up from the element to the
# first box that has a background color.
_MEASURE_JS: Final[str] = """() => {
    const box = (el) => {
        if (el === null) return null;
        const r = el.getBoundingClientRect();
        return {left: r.left, right: r.right, top: r.top, bottom: r.bottom};
    };
    const clear = (color) => color === 'transparent' || /, 0\\)$/.test(color) || / \\/ 0\\)$/.test(color);
    const ground = (el) => {
        for (let node = el; node !== null; node = node.parentElement) {
            const color = getComputedStyle(node).backgroundColor;
            if (!clear(color)) return color;
        }
        return getComputedStyle(document.documentElement).backgroundColor;
    };
    const texts = {
        'paragraph': '.docs-site__prose p',
        'heading': '.docs-site__prose h1',
        'heading 2': '.docs-site__prose h2',
        'heading 3': '.docs-site__prose h3',
        'heading 4': '.docs-site__prose h4',
        'kicker': '.docs-site__kicker',
        'list item': '.docs-site__prose li',
        'hotkey': 'kbd',
        'search result': '.docs-site__search .card a',
        'link': '.docs-site__prose a',
        'inline code': '.docs-site__prose p code',
        'code block': '.docs-site__code code',
        'table header': '.docs-site__table th',
        'table cell': '.docs-site__table td',
        'quotation': '.docs-site__prose blockquote p',
        'alert title': '.markdown-alert-title',
        'alert text': '.markdown-alert-title + p',
        'alert code': '.markdown-alert code',
        'navigation group': '.docs-site__nav-group',
        'navigation link': '.docs-site__nav-link:not([aria-current])',
        'navigation link of this page': '.docs-site__nav-link[aria-current="page"]',
        'brand': '.phosphor-menu__brand',
        'repository link': '.phosphor-menu__item--cta',
        'search field': '.docs-site__search input',
        'theme key in use': '.docs-site__theme button[aria-pressed="true"]',
        'theme key': '.docs-site__theme button[aria-pressed="false"]',
        'footer': '.docs-site__footer p',
        'footer link': '.docs-site__footer p a',
        'source button': '.phosphor-button-88x31__text',
    };
    const pairs = {};
    for (const [name, selector] of Object.entries(texts)) {
        const el = document.querySelector(selector);
        if (el !== null) pairs[name] = [getComputedStyle(el).color, ground(el)];
    }
    const field = document.querySelector('.docs-site__search input');
    if (field !== null) {
        pairs['search placeholder'] = [getComputedStyle(field, '::placeholder').color, ground(field)];
    }
    const listItem = document.querySelector('.docs-site__prose li');
    if (listItem !== null) {
        pairs['list marker'] = [getComputedStyle(listItem, '::marker').color, ground(listItem)];
    }
    const root = document.documentElement;
    const body = getComputedStyle(document.body);
    const pre = document.querySelector('.docs-site__code');
    const code = document.querySelector('.docs-site__code code');
    const table = document.querySelector('.docs-site__table');
    const pressed = document.querySelector('.docs-site__theme button[aria-pressed="true"]');
    return {
        scrollWidth: root.scrollWidth,
        clientWidth: root.clientWidth,
        background: body.backgroundColor,
        bodyFont: body.fontFamily,
        menuPosition: getComputedStyle(document.querySelector('.phosphor-menu')).position,
        menu: box(document.querySelector('.phosphor-menu')),
        nav: box(document.querySelector('.docs-site__nav')),
        main: box(document.querySelector('.docs-site__main')),
        prose: box(document.querySelector('.docs-site__prose')),
        pre: box(pre),
        codeScrolls: code === null ? null : (
            getComputedStyle(code).overflowX === 'auto' &&
            code.scrollWidth > code.clientWidth &&
            pre.scrollWidth <= pre.clientWidth
        ),
        screenLayers: pre === null ? null : getComputedStyle(pre).backgroundImage.split('gradient(').length - 1,
        table: box(table),
        tableFocus: table === null ? null : table.tabIndex,
        tableScrolls: table === null ? null : (
            getComputedStyle(table).overflowX === 'auto' && table.scrollWidth > table.clientWidth
        ),
        pressedFont: pressed === null ? null : getComputedStyle(pressed).fontFamily,
        themeKeys: document.querySelectorAll('.docs-site__theme button').length,
        pairs: pairs,
    };
}"""
_IMAGES_JS: Final[str] = """() => {
    const box = (el) => {
        const r = el.getBoundingClientRect();
        return {left: r.left, right: r.right, top: r.top, bottom: r.bottom};
    };
    const wide = document.querySelector('.docs-site__prose img[alt="Wide"]');
    return {
        badges: [...document.querySelectorAll('.docs-site__prose a > img')].map(box),
        wide: box(wide),
        text: box(wide.parentElement),
    };
}"""
_JUMP_JS: Final[str] = """() => {
    const menu = document.querySelector('.phosphor-menu').getBoundingClientRect();
    const heading = document.getElementById('install').getBoundingClientRect();
    return {scrolled: window.scrollY, menuBottom: menu.bottom, headingTop: heading.top};
}"""
_RESULTS_JS: Final[str] = """() => {
    const card = document.querySelector('.docs-site__search .card');
    const link = card.querySelector('a');
    const title = link.querySelector('div');
    return {
        href: link.getAttribute('href'),
        card: getComputedStyle(card).backgroundColor,
        shadow: getComputedStyle(card).boxShadow,
        title: getComputedStyle(title).color,
    };
}"""


def _rules() -> list[Any]:
    return style_rules(package_css("docs-site"))


def test_the_frame_stylesheet_reads_only_token_variables() -> None:
    """Each `var()` reads a variable that the token CSS declares, no `color-mix()` call makes a
    color, and the only literal sizes are the size of inline code and the size of the window."""
    text = package_css("docs-site")
    literals = {
        literal
        for rule in _rules()
        for _name, value in rule.declarations
        for literal in _SIZE_LITERAL.findall(value)
    }

    assert (
        sorted(set(_VAR.findall(text)) - set(tokens("light"))),
        "color-mix(" in text,
        sorted(literals - _ALLOWED_LITERALS),
    ) == ([], False, [])


def test_each_media_rule_of_the_frame_stylesheet_is_a_breakpoint_or_the_dark_scheme() -> None:
    assert {rule.media for rule in _rules()} == {"", _BREAKPOINT_MD, _BREAKPOINT_LG, _DARK_SCHEME}


def test_each_class_of_the_frame_stylesheet_is_a_frame_class_or_a_phosphor_class() -> None:
    """The stylesheet adds no rule for a class of the old page shell. It names a class of the UI
    bundle only for the result list of the search widget, and a class of markdown-it-py only for a
    GitHub alert."""
    classes = {name for rule in _rules() for name in _CLASS.findall(rule.selector)}

    assert (
        sorted(
            name
            for name in classes - _BUNDLE_CLASSES - _MARKDOWN_CLASSES
            if not name.startswith(("docs-site", "phosphor-"))
        )
        == []
    )


def _declared(selector: str, media: str = "") -> dict[str, str]:
    return next(
        dict(rule.declarations)
        for rule in _rules()
        if (rule.media, rule.selector) == (media, selector)
    )


def test_a_section_and_a_table_have_the_spacing_of_the_design_spec() -> None:
    """docs/DESIGN.md, "Spacing and layout": an `h2` has `space.16` above it, a 1 px rule and
    `space.6` padding. A table has a `space.8` margin, and a cell has `space.2` above and below
    and `space.4` on the right. A jump to a heading stops under the two rows of the menu bar."""
    section = _declared(".docs-site__prose h2, .docs-site__prose h1 ~ h1")
    glow = "0 0 var(--glow-blur-text) var(--color-glow-text)"
    # A document that starts with an `h2` has the rule of the kicker above it, and no second rule.
    first = _declared(".docs-site__prose > h2:first-child")

    assert (first["margin-top"], first["padding-top"], first["border-top"]) == ("0", "0", "0")

    assert (
        section["margin-top"],
        section["padding-top"],
        section["border-top"],
        section["text-shadow"],
        _declared(".docs-site__prose h1")["text-shadow"],
        _declared(".docs-site__table")["margin"],
        _declared(".docs-site__table th, .docs-site__table td")["padding"],
        _declared("html:has(> body.docs-site)", _BREAKPOINT_MD)["scroll-padding-top"],
    ) == (
        "var(--space-16)",
        "var(--space-6)",
        "var(--border-width-hairline) solid var(--color-border-strong)",
        glow,
        glow,
        "0 0 var(--space-8)",
        "var(--space-2) var(--space-4) var(--space-2) 0",
        "calc(var(--space-16) + var(--space-8))",
    )


def _write_repository(root: Path, *, pages: bool) -> Path:
    """A repository whose home document holds each text element of a page. With `pages` it has two
    more root documents and one page of `docs/`, so the site has a navigation and a search."""
    root.mkdir(parents=True)
    (root / "README.md").write_text(
        "# Frame Demo\n\n"
        "The first paragraph has `inline code` and [a link](https://example.com/).\n\n"
        "## Install\n\n"
        f"```bash\n{_LONG_LINE}\n```\n\n"
        "| Option | Default | Rows | Environment variable | Description |\n"
        "| :--- | :--- | ---: | :--- | :--- |\n"
        "| `--root-of-the-repository` | `.` | 12 | `SAMPLE_ROOT_OF_THE_REPOSITORY` "
        "| The repository root that holds the documents |\n"
        "| `--output-directory` | `site` | 340 | `SAMPLE_OUTPUT_DIRECTORY` "
        "| The directory of the built site |\n\n"
        "> A quotation.\n\n"
        "> [!WARNING]\n> An alert with `code`.\n\n"
        "[![One](https://example.com/images/badge.svg)](https://example.com/one)\n"
        "[![Two](https://example.com/images/badge.svg)](https://example.com/two)\n\n"
        "![Wide](https://example.com/images/wide.svg)\n\n"
        "- One\n    - Two\n\n"
        "A_word_with_no_break_" + "x" * 80 + "\n",
        encoding="utf-8",
    )
    if pages:
        (root / "docs").mkdir()
        (root / "CONTEXT.md").write_text("# Project terms\n\nTerms.\n", encoding="utf-8")
        (root / "CHANGELOG.md").write_text("# Changelog\n\nChanges.\n", encoding="utf-8")
        (root / "docs" / "guide.md").write_text(
            "# Install guide\n\nThe steps to install the tool.\n", encoding="utf-8"
        )
    return root


def _serve(directory: Path) -> ThreadingHTTPServer:
    handler = partial(_QuietHandler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    Thread(
        target=server.serve_forever, kwargs={"poll_interval": POLL_INTERVAL_SECONDS}, daemon=True
    ).start()
    return server


class _QuietHandler(SimpleHTTPRequestHandler):
    """The file server of the built sites. It writes no line for a request."""

    def log_message(self, format: str, *args: object) -> None:
        del format, args


@pytest.fixture
def site_url(tmp_path: Path, process_fake: ProcessFake) -> Iterator[str]:
    """The URL of a directory that holds the site `pages/` with four pages, the site `single/` with
    one page, the site `diagrams/` with one page of diagrams and the site `frame-demo/` with a
    picture pair. The last one has the path that GitHub Pages gives the repository."""
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "show" in call.argv,
        ProcessAnswer(stdout=f"{SITE_SHA}\n0123456\n2026-12-15\n"),
    )
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "get-url" in call.argv,
        ProcessAnswer(stdout="https://github.com/example/frame-demo.git\n"),
    )
    built = tmp_path / "built"
    for name, pages in (("pages", True), ("single", False)):
        repo = _write_repository(tmp_path / name / "frame-demo", pages=pages)
        build_vue_docs_site(repo, output_dir=built / name, strict=True, built_at=_BUILT_AT)
    repo = tmp_path / "diagrams" / "frame-demo"
    write_files(repo, {"README.md": _DIAGRAM_PAGE})
    pin_mermaid(process_fake, repo, _LIBRARY)
    build_vue_docs_site(repo, output_dir=built / "diagrams", strict=True, built_at=_BUILT_AT)
    repo = tmp_path / "pictures" / "frame-demo"
    write_files(repo, {"README.md": _PICTURE_PAGE, "docs/assets/.gitkeep": ""})
    for theme in THEME_MODES:
        (repo / f"docs/assets/{theme}.png").write_bytes(_PICTURE)
    build_vue_docs_site(repo, output_dir=built / "frame-demo", strict=True, built_at=_BUILT_AT)
    server = _serve(built)
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def _empty_stylesheet(route: Route) -> None:
    route.fulfill(status=200, content_type="text/css", body="")


def _no_content(route: Route) -> None:
    route.fulfill(status=204)


def _image(route: Route) -> None:
    width, height = _WIDE_IMAGE_SIZE if "wide" in route.request.url else _BADGE_SIZE
    route.fulfill(
        status=200,
        content_type="image/svg+xml",
        body=f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}"><rect width="100%" height="100%" fill="#5f5f59"/></svg>',
    )


def _watch(page: Page) -> list[str]:
    """Collect the console errors and the page errors of `page`. Answer its request for Google
    Fonts with an empty stylesheet, its request for an icon file with no content and its request
    for an image with an image of a known size."""
    errors: list[str] = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route(_GOOGLE_FONTS_URL, _empty_stylesheet)
    page.route(_FAVICON_URL, _no_content)
    page.route(_IMAGES_URL, _image)
    return errors


def _open(page: Page, url: str, *, width: int, theme: ThemeMode) -> dict[str, Any]:
    """Open `url` at `width` in the color scheme `theme`, wait for the theme switch of the UI bundle,
    and measure the page."""
    page.set_viewport_size({"width": width, "height": _VIEWPORT_HEIGHT})
    page.emulate_media(color_scheme=theme)
    page.goto(url)
    page.wait_for_selector(".docs-site__theme button[aria-pressed]")
    measured: dict[str, Any] = page.evaluate(_MEASURE_JS)
    return measured


def _contrast_problems(pairs: dict[str, list[str]]) -> list[str]:
    """Each text of the frame whose color has less than 4.5:1 on its background."""
    problems: list[str] = []
    for name, (text, ground) in sorted(pairs.items()):
        ratio = Color(text).contrast(ground, method="wcag21")
        if ratio < _MIN_TEXT_CONTRAST:
            problems.append(f"{name}: {text} on {ground} is {ratio:.2f}:1")
    return problems


def _inside(inner: dict[str, float], width: int) -> bool:
    return inner["left"] >= -_EDGE_TOLERANCE_PX and inner["right"] <= width + _EDGE_TOLERANCE_PX


def _place_problems(measured: dict[str, Any], width: int) -> list[str]:
    """Where the menu bar and the navigation stand: the menu bar stays at the top and the navigation
    is left of the text at 1280 px, and the navigation is under the text at 400 px."""
    nav, main = measured["nav"], measured["main"]
    if width == _NARROW:
        under = nav["top"] >= main["bottom"] - _EDGE_TOLERANCE_PX
        return [] if under else [f"the navigation is not under the text: {nav} and {main}"]
    checks = [
        (
            measured["menuPosition"] == "sticky",
            f"the menu bar is {measured['menuPosition']}, not sticky",
        ),
        (
            nav["right"] <= main["left"] + _EDGE_TOLERANCE_PX
            and nav["top"] >= measured["menu"]["bottom"],
            f"the navigation is not left of the text: {nav} and {main}",
        ),
    ]
    return [message for good, message in checks if not good]


def _frame_problems(measured: dict[str, Any], width: int) -> list[str]:
    """What is wrong with one view of a page with a navigation: one message for each broken check."""
    checks = [
        (
            width != _NARROW or measured["tableScrolls"] is True,
            "the wide table does not scroll in its box at 400 px",
        ),
        (
            measured["scrollWidth"] <= measured["clientWidth"],
            f"sideways scroll: scrollWidth {measured['scrollWidth']} > "
            f"clientWidth {measured['clientWidth']}",
        ),
        *(
            (_inside(measured[name], width), f"the box `{name}` goes out of the window")
            for name in ("pre", "table", "prose")
        ),
        (
            measured["codeScrolls"] is True,
            "the long line of the code block does not scroll in the panel",
        ),
        (
            measured["screenLayers"] == _SCREEN_LAYERS,
            f"the code block has {measured['screenLayers']} background layers",
        ),
        (measured["tableFocus"] == 0, "the scroll box of the table takes no keyboard focus"),
        (
            measured["themeKeys"] == _THEME_KEYS,
            f"the theme switch has {measured['themeKeys']} keys",
        ),
        (
            "Source Code Pro" in str(measured["pressedFont"]),
            f"the theme key has the font {measured['pressedFont']}",
        ),
        (
            "Source Serif 4" in measured["bodyFont"],
            f"the reading text has the font {measured['bodyFont']}",
        ),
    ]
    problems = [message for good, message in checks if not good]
    problems.extend(_place_problems(measured, width))
    problems.extend(_contrast_problems(measured["pairs"]))
    return problems


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("width", [_NARROW, _WIDE], ids=["400px", "1280px"])
@pytest.mark.parametrize("theme", THEME_MODES)
def test_the_frame_of_a_page_in_chrome(
    chrome_page: Page, site_url: str, theme: ThemeMode, width: int
) -> None:
    """At each width in each color scheme, the home page has no sideways scroll and no console
    error. The navigation is left of the text at 1280 px and under it at 400 px. A long line scrolls
    in the screen panel of its code block, the table is in a scroll box, and each text of the frame
    has 4.5:1 on its background. The colors of the page are the colors of the scheme."""
    errors = _watch(chrome_page)

    measured = _open(chrome_page, f"{site_url}/pages/", width=width, theme=theme)

    problems = [f"console error: {error}" for error in errors]
    problems.extend(_frame_problems(measured, width))
    assert problems == []
    assert (
        Color(measured["background"]).convert("srgb").to_string(hex=True)
        == tokens(theme)["color-bg"]
    )
    assert (
        Color(measured["pairs"]["theme key in use"][0]).convert("srgb").to_string(hex=True)
        == tokens(theme)["color-phosphor"]
    )


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("width", [_NARROW, _WIDE], ids=["400px", "1280px"])
def test_the_badges_of_a_paragraph_stand_in_a_row_and_a_wide_image_fills_the_text(
    chrome_page: Page, site_url: str, width: int
) -> None:
    """The stylesheet of the UI bundle makes each image a block, so the badges of a paragraph stood
    in a column (#11280). An image that is wider than the text has the width of the text."""
    errors = _watch(chrome_page)
    _open(chrome_page, f"{site_url}/pages/", width=width, theme="light")

    images: dict[str, Any] = chrome_page.evaluate(_IMAGES_JS)

    first, second = images["badges"]
    wide, text = images["wide"], images["text"]
    scale = _WIDE_IMAGE_SIZE[1] / _WIDE_IMAGE_SIZE[0]
    assert errors == []
    assert first["top"] == pytest.approx(second["top"], abs=_EDGE_TOLERANCE_PX)
    assert second["left"] > first["right"]
    assert (wide["left"], wide["right"]) == pytest.approx(
        (text["left"], text["right"]), abs=_EDGE_TOLERANCE_PX
    )
    assert wide["bottom"] - wide["top"] == pytest.approx(
        (wide["right"] - wide["left"]) * scale, abs=_EDGE_TOLERANCE_PX
    )


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("width", [_NARROW, _WIDE], ids=["400px", "1280px"])
def test_a_site_with_one_page_has_one_column_in_chrome(
    chrome_page: Page, site_url: str, width: int
) -> None:
    """A site with one page has no navigation and no search field. Its text column starts at the
    left edge of the menu bar, and the page does not scroll to the side."""
    errors = _watch(chrome_page)

    measured = _open(chrome_page, f"{site_url}/single/", width=width, theme="light")

    assert errors == []
    assert (measured["nav"], "search field" in measured["pairs"]) == (None, False)
    assert measured["scrollWidth"] <= measured["clientWidth"]
    assert abs(measured["main"]["left"] - measured["menu"]["left"]) <= _EDGE_TOLERANCE_PX
    assert _contrast_problems(measured["pairs"]) == []


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("theme", THEME_MODES)
def test_the_search_field_lists_a_page_in_the_colors_of_the_design(
    chrome_page: Page, site_url: str, theme: ThemeMode
) -> None:
    """The search widget of the UI bundle finds a page of the site. Its result list has the
    surface color and no shadow, and the title of a result has the accent color."""
    errors = _watch(chrome_page)
    _open(chrome_page, f"{site_url}/pages/", width=_WIDE, theme=theme)

    chrome_page.fill(".docs-site__search input", "Install guide")
    chrome_page.wait_for_selector(".docs-site__search .card a")
    found: dict[str, str] = chrome_page.evaluate(_RESULTS_JS)

    assert errors == []
    assert found["href"] == "docs/guide/"
    assert found["shadow"] == "none"
    assert {
        name: Color(found[name]).convert("srgb").to_string(hex=True) for name in ("card", "title")
    } == {"card": tokens(theme)["color-surface"], "title": tokens(theme)["color-accent"]}


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("width", [_MEDIUM, _WIDE], ids=["640px", "1280px"])
def test_a_jump_to_a_heading_puts_it_under_the_menu_bar(
    chrome_page: Page, site_url: str, width: int
) -> None:
    """From `breakpoint.md` the menu bar stays at the top of the window. A link to a heading
    scrolls the page, and the heading stops under the bar, at 640 px too, where the bar has two
    rows."""
    errors = _watch(chrome_page)
    chrome_page.set_viewport_size({"width": width, "height": _LOW_VIEWPORT_HEIGHT})

    chrome_page.goto(f"{site_url}/pages/#install")
    chrome_page.wait_for_selector(".docs-site__search input")
    jump: dict[str, float] = chrome_page.evaluate(_JUMP_JS)

    assert errors == []
    assert jump["scrolled"] > 0
    assert jump["headingTop"] >= jump["menuBottom"] - _EDGE_TOLERANCE_PX


def _no_script(route: Route) -> None:
    route.abort()


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("width", [_NARROW, _WIDE], ids=["400px", "1280px"])
def test_the_menu_bar_keeps_its_height_when_the_script_mounts_the_search_field(
    chrome_page: Page, site_url: str, width: int
) -> None:
    """The page has a place for the search field before the script of the UI bundle runs, so the
    text under the menu bar does not move when the field shows."""
    _watch(chrome_page)
    chrome_page.route("**/devops-ui.iife.js", _no_script)
    before = _open(chrome_page, f"{site_url}/pages/", width=width, theme="light")
    chrome_page.unroute("**/devops-ui.iife.js", _no_script)

    after = _open(chrome_page, f"{site_url}/pages/", width=width, theme="light")
    chrome_page.wait_for_selector(".docs-site__search input")
    after = chrome_page.evaluate(_MEASURE_JS)

    assert ("search field" in before["pairs"], "search field" in after["pairs"]) == (False, True)
    assert (
        abs(
            (after["menu"]["bottom"] - after["menu"]["top"])
            - (before["menu"]["bottom"] - before["menu"]["top"])
        )
        <= _EDGE_TOLERANCE_PX
    )


def _wait_for_diagrams(page: Page, theme: ThemeMode) -> dict[str, Any]:
    """Wait until the two good diagrams of the page have the surface color of `theme`."""
    fill = tokens(theme)["color-surface"]
    page.wait_for_function(
        'fill => document.querySelectorAll(`.docs-site__diagram rect[fill="${fill}"]`).length === 2',
        arg=fill,
    )
    drawn: dict[str, Any] = page.evaluate(_DIAGRAMS_JS)
    return drawn


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("width", [_NARROW, _WIDE], ids=["400px", "1280px"])
@pytest.mark.parametrize("theme", THEME_MODES)
def test_a_diagram_is_drawn_in_its_own_scroll_box_with_its_source(
    chrome_page: Page, site_url: str, theme: ThemeMode, width: int
) -> None:
    """The bundle draws each Mermaid fence in the colors of the tokens (#11807). A diagram keeps its
    size, so its text does not shrink at 400 px: it scrolls in a box, and the page does not. The
    name of the box holds the nearest heading before the diagram (#12142). Its source is in a closed box after it. A diagram that Mermaid refuses stays a code block."""
    errors = _watch(chrome_page)
    _open(chrome_page, f"{site_url}/diagrams/", width=width, theme=theme)

    drawn = _wait_for_diagrams(chrome_page, theme)

    view = {
        "width": _DIAGRAM_WIDTH,
        "scrolls": width == _NARROW,
        "fill": tokens(theme)["color-surface"],
    }
    assert drawn["views"] == [
        {"name": "Diagram 1: Diagrams", **view},
        {"name": "Diagram 3: The second part", **view},
    ]
    assert drawn["sideways"] == 0
    assert drawn["sources"] == [
        {
            "text": "flowchart LR\n    a --> b\n",
            "summary": "Source of diagram 1",
            "shown": False,
        },
        {"text": "broken\n", "summary": None, "shown": True},
        {
            "text": "flowchart TD\n    c --> d\n",
            "summary": "Source of diagram 3",
            "shown": False,
        },
    ]
    assert [(config["securityLevel"], config["theme"]) for config in drawn["configs"]] == [
        ("strict", "base")
    ]
    assert len(errors) == 1
    assert "diagram 2" in errors[0]


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_a_change_of_the_theme_draws_each_diagram_again(chrome_page: Page, site_url: str) -> None:
    """The colors of a drawn diagram are fixed, so the bundle draws it again for the new theme
    (#11807). A key of the theme switch that keeps the colors draws nothing."""
    _watch(chrome_page)
    _open(chrome_page, f"{site_url}/diagrams/", width=_WIDE, theme="light")
    _wait_for_diagrams(chrome_page, "light")

    chrome_page.click('[data-theme-choice="light"]')
    chrome_page.click('[data-theme-choice="dark"]')

    drawn = _wait_for_diagrams(chrome_page, "dark")
    assert (len(drawn["views"]), len(drawn["configs"])) == (2, 2)
    assert [source["shown"] for source in drawn["sources"]] == [False, True, False]


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_a_reader_without_scripts_sees_the_source_of_each_diagram(
    chrome: Browser, site_url: str
) -> None:
    """With no script the code block of a diagram stays on the page (#11807)."""
    context = chrome.new_context(java_script_enabled=False)
    try:
        page = context.new_page()
        page.goto(f"{site_url}/diagrams/")
        blocks = page.locator("pre.docs-site__code > code.language-mermaid")
        shown = [blocks.nth(index).is_visible() for index in range(blocks.count())]
    finally:
        context.close()

    assert shown == [True, True, True]


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("theme", THEME_MODES)
def test_a_picture_pair_follows_the_theme_of_the_page_and_loads_one_picture(
    chrome_page: Page, site_url: str, theme: ThemeMode
) -> None:
    """The page shows the picture of the color scheme of the system, and a key of the theme switch
    selects the other picture (#12139). The browser loads that one only when the page shows it."""
    errors = _watch(chrome_page)
    loaded: list[str] = []
    chrome_page.on(
        "request",
        lambda request: (
            loaded.append(request.url.rsplit("/", 1)[-1])
            if request.resource_type == "image" and "/docs/assets/" in request.url
            else None
        ),
    )
    other = next(mode for mode in THEME_MODES if mode != theme)

    _open(chrome_page, f"{site_url}/frame-demo/", width=_WIDE, theme=theme)
    chrome_page.wait_for_function(f"({_PICTURES_JS})().length === 1")
    shown = [(chrome_page.evaluate(_PICTURES_JS), list(loaded))]
    for choice, mode in ((other, other), ("system", theme)):
        chrome_page.click(f'[data-theme-choice="{choice}"]')
        chrome_page.wait_for_function(f"({_PICTURES_JS})()[0] === '{mode}.png'")
        shown.append((chrome_page.evaluate(_PICTURES_JS), list(loaded)))

    first, second = f"{theme}.png", f"{other}.png"
    assert shown == [
        ([first], [first]),
        ([second], [first, second]),
        ([first], [first, second]),
    ]
    assert errors == []


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("path", ["none", "docs/guide/none/"], ids=["depth-1", "depth-3"])
def test_the_404_page_has_its_styles_and_its_home_link_at_each_depth(
    chrome_page: Page, site_url: str, path: str
) -> None:
    """GitHub Pages gives the file `404.html` at the address that the site does not hold, so the
    page cannot count on its own path (#12142)."""
    address = f"{site_url}/frame-demo/{path}"
    not_found = chrome_page.request.get(f"{site_url}/frame-demo/404.html").body()
    chrome_page.route(
        address, lambda route: route.fulfill(status=404, content_type="text/html", body=not_found)
    )
    failed: list[str] = []
    chrome_page.on(
        "response", lambda answer: failed.append(answer.url) if answer.status >= 400 else None
    )

    measured = _open(chrome_page, address, width=_WIDE, theme="dark")

    assert failed == [address]
    assert (
        Color(measured["background"]).convert("srgb").to_string(hex=True)
        == tokens("dark")["color-bg"]
    )
    chrome_page.click(".docs-site__main .phosphor-button")
    chrome_page.wait_for_url(f"{site_url}/frame-demo/")
    assert chrome_page.text_content("h1") == "Pictures"


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
@pytest.mark.parametrize("width", [_NARROW, _WIDE], ids=["400px", "1280px"])
def test_a_band_of_a_code_block_is_whole_lines_of_its_text(
    chrome_page: Page, site_url: str, width: int
) -> None:
    """Paper has a line on each edge of a band. A band of another height cuts the text (#12142)."""
    _watch(chrome_page)
    _open(chrome_page, f"{site_url}/pages/", width=width, theme="light")

    bands: dict[str, Any] = chrome_page.evaluate(_BANDS_JS)

    lines = bands["band"] / bands["line"]
    assert lines == pytest.approx(max(round(lines), 1))
    assert bands["period"] == pytest.approx(2 * bands["band"])
    assert (bands["origin"], bands["offset"]) == ("content-box", pytest.approx(0))
