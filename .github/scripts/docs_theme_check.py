"""Check the layout, the contrast and the page frame of the built docs site in a headless Google
Chrome (#4745, #10918).

Usage: `python .github/scripts/docs_theme_check.py [--vue] <built site folder>`

The script serves the folder on a loopback port and opens 4 pages at 2 widths with the light and
the dark color scheme of the browser. That gives 16 views. A view fails when:

- the page scrolls sideways,
- a text pair is under 4.5:1, or axe-core gives no text pair at all,
- the body element does not carry `data-md-color-scheme` `default` (light) or `slate` (dark),
- the reading text (`.md-typeset`) is not 16 px at 400 px wide and 18 px at 1280 px wide,
- a part of the phosphor page frame is missing: the brand with its cursor in the mono face, the
  section rule with the kicker `$ cat <path>.md`, the 88x31 button of the footer, or a code
  block that is not a screen panel,
- the open page of the navigation is not in `color.phosphor` on no background,
- the token `space.6` is not 24 px in the page.

The script then opens each page with a Mermaid diagram in the two schemes, and the browser refuses
each request to another host. A page fails when a diagram is not drawn. A script that any opened
page requests from another host is a failure too (#11763).

The script reads the HTML of each page of the site, and a script element with an address on another
host is a failure. The 404 page loads its files from the path of the published site, so the script
reads its HTML and does not open it.

With `--vue` the folder is a site of the Vue renderer, as the workflow Pages publishes it. The script
then opens only the pages with a Mermaid diagram, first in the light scheme and then after a change
to the dark scheme. A page fails when a diagram is not drawn in the colors of the scheme (#11807).
The browser refuses each request to another host, and a script of another host is a failure here too.

axe-core computes each text pair (rule `color-contrast`), so this script holds no contrast code. An
element that the rule cannot compute is printed and does not fail the view. The script starts the
Google Chrome of the runner image (Playwright channel `chrome`) and installs no browser.
"""

from __future__ import annotations

import functools
import http.server
import re
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from playwright.sync_api import Browser, BrowserContext, Page, Playwright, Route

VUE_OPTION: Final[str] = "--vue"

PAGES: Final[tuple[str, ...]] = ("", "docs/", "docs/DESIGN/", "docs/CLI_REFERENCE/")
WIDTHS: Final[tuple[int, ...]] = (400, 1280)
HEIGHT: Final[int] = 900
# The color scheme of the browser, and the scheme that the body element then carries.
SCHEMES: Final[dict[str, str]] = {"light": "default", "dark": "slate"}
MIN_RATIO: Final[float] = 4.5
# The reading text size in px at each width: 16 px under 40rem (640 px) and 18 px from it.
READING_SIZE_PX: Final[dict[int, str]] = {400: "16px", 1280: "18px"}
READING_TEXT: Final[str] = ".md-content .md-typeset"
# The parts of the phosphor page frame that each page holds, as CSS selectors.
FRAME_PARTS: Final[tuple[str, ...]] = (
    ".md-header .phosphor-menu__brand .phosphor-menu__cursor",
    ".md-content .phosphor-rule .phosphor-rule__kicker",
    ".md-footer .phosphor-button-88x31",
)
BRAND_FONT: Final[str] = "Source Code Pro"
# The theme has a root font size of 125 %. `space.6` is 1.5rem, and the page must show it as 24 px.
SPACE_PX: Final[str] = "24px"
NOT_FOUND_PAGE: Final[str] = "404.html"
NOT_FOUND_PARTS: Final[tuple[str, ...]] = ("phosphor-not-found", "phosphor-screen")
_KICKER_RE: Final[re.Pattern[str]] = re.compile(r"\$ cat \S+\.md")
_CLASS_RE: Final[re.Pattern[str]] = re.compile(r'class="([^"]*)"')
_OUTSIDE_SCRIPT_RE: Final[re.Pattern[str]] = re.compile(
    r"""<script\b[^>]*?\ssrc\s*=\s*["']?((?:https?:)?//[^"'\s>]+)""", re.IGNORECASE
)
_FRAME_SCRIPT: Final[str] = """parts => {
  const style = (selector, property) => {
    const element = document.querySelector(selector);
    return element ? getComputedStyle(element)[property] : null;
  };
  const kicker = document.querySelector('.md-content .phosphor-rule__kicker');
  const probe = document.createElement('div');
  probe.style.width = 'var(--space-6)';
  document.querySelector('.md-content').appendChild(probe);
  const space = getComputedStyle(probe).width;
  probe.style.color = 'var(--color-phosphor)';
  const phosphor = getComputedStyle(probe).color;
  probe.remove();
  const open = document.querySelector('.md-nav--primary a.md-nav__link--active');
  const openStyle = open ? getComputedStyle(open) : null;
  return {
    missing: parts.filter(selector => !document.querySelector(selector)),
    kicker: kicker ? kicker.textContent.replace(/\\s+/g, ' ').trim() : null,
    brandFont: style('.md-header .phosphor-menu__brand', 'fontFamily'),
    barePanels: [...document.querySelectorAll('.md-typeset pre:not(.mermaid)')]
      .filter(pre => !pre.closest('.phosphor-screen')).length,
    space,
    openPage: openStyle
      ? { color: openStyle.color, phosphor, background: openStyle.backgroundColor }
      : null,
  };
}"""
TIMEOUT_MS: Final[int] = 20_000
# The site loads its three text faces from Google Fonts. The layout views need the real faces.
FONT_RESOURCES: Final[frozenset[str]] = frozenset({"stylesheet", "font"})
MERMAID_TIMEOUT_MS: Final[int] = 45_000
# The theme script sets the scheme from the system preference after the page loads.
SCHEME_WAIT_MS: Final[int] = 5_000
_WAIT_FOR_SCHEME: Final[str] = """([expected, limit]) => new Promise(resolve => {
  const start = Date.now();
  const poll = () => {
    const scheme = document.body.dataset.mdColorScheme;
    if (scheme === expected || Date.now() - start > limit) resolve(scheme);
    else setTimeout(poll, 50);
  };
  poll();
})"""
_AXE_OPTIONS: Final[dict[str, Any]] = {
    "runOnly": ["color-contrast"],
    "resultTypes": ["passes", "violations", "incomplete"],
}
_PRE_MERMAID_RE: Final[re.Pattern[str]] = re.compile(r'<pre\s+class="mermaid"')
_VUE_MERMAID_RE: Final[re.Pattern[str]] = re.compile(r'<code class="language-mermaid"')
_NODE_SHAPES: Final[str] = (
    ".node rect, .node polygon, .node circle:not(.state-start):not(.state-end), .node ellipse, "
    "g.stateGroup rect, g.classGroup rect, rect.actor"
)
_SHADOW_CAPTURE_SCRIPT: Final[str] = """(() => {
  const attach = Element.prototype.attachShadow;
  const roots = new WeakMap();
  window.__testShadowRoot = (element) => roots.get(element) || element.shadowRoot;
  Element.prototype.attachShadow = function (init) {
    const root = attach.call(this, init);
    roots.set(this, root);
    return root;
  };
})();"""
_MERMAID_WAIT_SCRIPT: Final[str] = """(expectedCount) => {
  if (document.querySelectorAll('pre.mermaid').length > 0) return false;
  const hosts = Array.from(document.querySelectorAll('div.mermaid'));
  const getter = window.__testShadowRoot || ((el) => el.shadowRoot);
  return (
    hosts.length >= expectedCount &&
    hosts.every((el) => Boolean(getter(el)?.querySelector('svg')))
  );
}"""
_MERMAID_STATE_SCRIPT: Final[str] = """(selector) => {
  const probe = document.createElement('div');
  probe.style.color = 'var(--color-surface)';
  probe.style.display = 'none';
  document.body.appendChild(probe);
  const surface = getComputedStyle(probe).color;
  probe.remove();

  const hosts = Array.from(document.querySelectorAll('div.mermaid'));
  const getter = window.__testShadowRoot || ((el) => el.shadowRoot);
  const svgs = hosts.map((el) => getter(el)?.querySelector('svg')).filter(Boolean);
  const nodeFills = [];
  for (const svg of svgs) {
    for (const shape of svg.querySelectorAll(selector)) {
      nodeFills.push(getComputedStyle(shape).fill);
    }
  }
  return {
    scheme: document.body.dataset.mdColorScheme || '',
    remainingPre: document.querySelectorAll('pre.mermaid').length,
    divCount: hosts.length,
    svgCount: svgs.length,
    hasMermaidGlobal: typeof window.mermaid,
    hasShadowHelper: typeof window.__testShadowRoot,
    surface,
    nodeFills,
  };
}"""
# The bundle of the Vue site puts each drawing in the place of its code block, and the code block in
# a closed box after it. A code block outside such a box is a diagram that is not drawn.
_VUE_STATE_SCRIPT: Final[str] = """(selector) => {
  const probe = document.createElement('div');
  probe.style.color = 'var(--color-surface)';
  document.body.appendChild(probe);
  const surface = getComputedStyle(probe).color;
  probe.remove();
  const svgs = [...document.querySelectorAll('.docs-site__diagram > [role="region"] > svg')];
  const nodes = svgs.flatMap((svg) => [...svg.querySelectorAll(selector)]);
  return {
    remainingPre: document.querySelectorAll('pre:not(details > pre) > code.language-mermaid').length,
    svgCount: svgs.length,
    surface,
    nodeFills: nodes.map((node) => getComputedStyle(node).fill),
  };
}"""
_VUE_WAIT_SCRIPT: Final[str] = f"""([selector, expectedCount]) => {{
  const state = ({_VUE_STATE_SCRIPT})(selector);
  return state.svgCount === expectedCount && state.nodeFills.every((fill) => fill === state.surface);
}}"""
_MERMAID_SWITCH_DARK_SCRIPT: Final[str] = """() => {
  const radio = document.querySelector('input[name="__palette"][data-md-color-scheme="slate"]');
  if (!radio) return false;
  radio.click();
  return true;
}"""


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        """Write no request line."""


@contextmanager
def serve(site: Path) -> Iterator[str]:
    """Serve `site` on a free loopback port and give its base URL."""
    handler = functools.partial(_QuietHandler, directory=str(site))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()


def _playwright_error() -> type[Exception]:
    """Return Playwright's error class when Playwright is installed."""
    try:
        from playwright.sync_api import Error
    except ModuleNotFoundError:
        return TimeoutError
    return Error


def launch_chrome(playwright: Playwright) -> Browser:
    """Start the Google Chrome of the runner image, or stop with a message that names it."""
    playwright_error = _playwright_error()
    try:
        return playwright.chromium.launch(channel="chrome")
    except playwright_error as error:
        sys.exit(
            "Google Chrome did not start with the Playwright channel chrome. "
            f"The runner image must hold it: {str(error).splitlines()[0]}"
        )


def _ratios(node: dict[str, Any]) -> list[float]:
    """The contrast ratios that the checks of one axe node give."""
    data = [check.get("data", {}) for check in node.get("any", [])]
    return [float(item["contrastRatio"]) for item in data if "contrastRatio" in item]


def _pairs(results: dict[str, Any]) -> list[tuple[str, float]]:
    """Each text pair of the axe result: the element and its contrast ratio."""
    nodes = [
        node
        for kind in ("passes", "violations")
        for rule in results.get(kind, [])
        for node in rule["nodes"]
    ]
    return [(str(node["target"][0]), ratio) for node in nodes for ratio in _ratios(node)]


def contrast_pairs(page: Page, label: str) -> list[tuple[str, float]]:
    """Each text pair that the axe rule `color-contrast` computes in the open page: the element and
    its contrast ratio. An element that the rule cannot compute is printed with `label`."""
    from axe_playwright_python.sync_playwright import Axe

    results = Axe().run(page, options=_AXE_OPTIONS).response
    for rule in results.get("incomplete", []):
        for node in rule["nodes"]:
            print(f"not computed by axe: {label}: {node['target'][0]!s}")
    return _pairs(results)


def contrast_failures(label: str, pairs: list[tuple[str, float]]) -> list[str]:
    """Each contrast failure of a view: no text pair at all, and each pair under `MIN_RATIO`."""
    failures = [] if pairs else [f"{label}: the axe rule color-contrast gave no text pair"]
    failures.extend(
        f"{label}: {target} has a contrast of {ratio}:1, under {MIN_RATIO}:1"
        for target, ratio in pairs
        if ratio < MIN_RATIO
    )
    return failures


_NO_BACKGROUND: Final[str] = "rgba(0, 0, 0, 0)"


def frame_failures(label: str, state: dict[str, Any]) -> list[str]:
    """Each failure of the page frame in the state that `_FRAME_SCRIPT` gives."""
    failures = [f"{label}: the page holds no element {selector}" for selector in state["missing"]]
    kicker = state.get("kicker")
    if kicker is not None and not _KICKER_RE.fullmatch(kicker):
        failures.append(f"{label}: the kicker is {kicker!r}, expected '$ cat <path>.md'")
    brand_font = state.get("brandFont")
    if brand_font is not None and BRAND_FONT not in brand_font.split(",")[0]:
        failures.append(f"{label}: the brand has the font {brand_font}, expected {BRAND_FONT}")
    if state["barePanels"]:
        failures.append(f"{label}: {state['barePanels']} code block(s) are not in a screen panel")
    if state["space"] != SPACE_PX:
        failures.append(
            f"{label}: the token space.6 is {state['space']} in the page, expected {SPACE_PX}"
        )
    open_page = state.get("openPage")
    if open_page is not None and (
        open_page["color"] != open_page["phosphor"] or open_page["background"] != _NO_BACKGROUND
    ):
        failures.append(
            f"{label}: the open page of the navigation is {open_page['color']} on "
            f"{open_page['background']}, expected color.phosphor {open_page['phosphor']} "
            "on no background"
        )
    return failures


def not_found_failures(site: Path) -> list[str]:
    """Each part of the frame that the HTML of the 404 page does not hold."""
    text = (site / NOT_FOUND_PAGE).read_text(encoding="utf-8")
    classes = {name for value in _CLASS_RE.findall(text) for name in value.split()}
    return [
        f"{NOT_FOUND_PAGE}: the page holds no class {part}"
        for part in NOT_FOUND_PARTS
        if part not in classes
    ]


def check_view(page: Page, url: str, width: int, scheme: str) -> list[str]:
    """Open `url` at `width` with the browser color scheme `scheme` and list each failure."""
    label = f"{url} {width}px {scheme}"
    expected = SCHEMES[scheme]
    page.set_viewport_size({"width": width, "height": HEIGHT})
    page.goto(url, wait_until="load", timeout=TIMEOUT_MS)
    failures: list[str] = []
    carried = page.evaluate(_WAIT_FOR_SCHEME, [expected, SCHEME_WAIT_MS])
    if carried != expected:
        failures.append(f"{label}: body has data-md-color-scheme {carried}, expected {expected}")
    scroll_width = page.evaluate("document.documentElement.scrollWidth")
    if scroll_width > width:
        failures.append(f"{label}: the page scrolls sideways ({scroll_width}px > {width}px)")
    size = page.evaluate(
        "selector => getComputedStyle(document.querySelector(selector)).fontSize",
        READING_TEXT,
    )
    if size != READING_SIZE_PX[width]:
        failures.append(f"{label}: {READING_TEXT} is {size}, expected {READING_SIZE_PX[width]}")
    failures.extend(frame_failures(label, page.evaluate(_FRAME_SCRIPT, list(FRAME_PARTS))))
    pairs = contrast_pairs(page, label)
    failures.extend(contrast_failures(label, pairs))
    print(f"{label}: {len(pairs)} text pairs, {len(failures)} failures")
    return failures


def discover_mermaid_pages(
    site: Path, block: re.Pattern[str] = _PRE_MERMAID_RE
) -> list[tuple[str, int]]:
    """Return `(relative_url, block_count)` for each HTML page under `site` with Mermaid blocks,
    which `block` finds."""
    pages: list[tuple[str, int]] = []
    for html_path in sorted(site.rglob("*.html")):
        count = len(block.findall(html_path.read_text(encoding="utf-8", errors="ignore")))
        if count == 0:
            continue
        rel = html_path.relative_to(site)
        if rel.name == "index.html":
            url_path = "" if rel.parent == Path(".") else f"{rel.parent.as_posix()}/"
        else:
            url_path = rel.as_posix()
        pages.append((url_path, count))
    return pages


def _attach_error_listeners(page: Page) -> list[str]:
    """Record browser console errors, page errors, and failed requests when supported."""
    events: list[str] = []
    on = getattr(page, "on", None)
    if callable(on):
        on("pageerror", lambda err: events.append(f"pageerror: {err}"))
        on(
            "console",
            lambda msg: (
                events.append(f"console.{msg.type}: {msg.text}")
                if getattr(msg, "type", "") == "error"
                else None
            ),
        )
        on(
            "requestfailed",
            lambda req: events.append(f"requestfailed: {req.url} ({req.failure})"),
        )
    return events


def guard_requests(
    context: BrowserContext, base: str, allowed: frozenset[str] = frozenset()
) -> list[str]:
    """Refuse each request of `context` to another host than `base`, but keep the resource types
    of `allowed`. The returned list gets the address of each refused script."""
    outside: list[str] = []

    def decide(route: Route) -> None:
        request = route.request
        if request.url.startswith(base) or request.resource_type in allowed:
            route.continue_()
            return
        if request.resource_type == "script":
            outside.append(request.url)
        route.abort()

    context.route("**/*", decide)
    return outside


def outside_script_failures(label: str, outside: list[str]) -> list[str]:
    """One failure for each script address that `guard_requests` refused."""
    return [
        f"{label}: a page requests a script from another host: {url}"
        for url in sorted(set(outside))
    ]


def outside_script_elements(site: Path) -> list[str]:
    """One failure for each script element with an address on another host, on any page of
    `site`."""
    return [
        failure
        for html_path in sorted(site.rglob("*.html"))
        for failure in outside_script_failures(
            html_path.relative_to(site).as_posix(),
            _OUTSIDE_SCRIPT_RE.findall(html_path.read_text(encoding="utf-8")),
        )
    ]


def _evaluate_mermaid(page: Page, expected_count: int) -> dict[str, Any]:
    """Wait for Mermaid rendering on the active page and return rendered DOM state."""
    playwright_error = _playwright_error()
    try:
        page.wait_for_function(_MERMAID_WAIT_SCRIPT, arg=expected_count, timeout=MERMAID_TIMEOUT_MS)
    except playwright_error as error:
        state: dict[str, Any] = page.evaluate(_MERMAID_STATE_SCRIPT, _NODE_SHAPES)
        return {**state, "timedOut": str(error).splitlines()[0]}
    result: dict[str, Any] = page.evaluate(_MERMAID_STATE_SCRIPT, _NODE_SHAPES)
    return result


def _mermaid_state_failures(label: str, state: dict[str, Any], expected_count: int) -> list[str]:
    """Return failures when SVG count, unrendered blocks, or node fills fail the token check."""
    if state.get("timedOut"):
        return [
            f"{label}: timed out waiting for Mermaid SVG ({state['timedOut']}; "
            f"mermaid={state.get('hasMermaidGlobal')}, shadow={state.get('hasShadowHelper')}, "
            f"remainingPre={state.get('remainingPre')}, divCount={state.get('divCount')}, "
            f"svgCount={state.get('svgCount')})"
        ]
    failures: list[str] = []
    remaining = int(state.get("remainingPre", 0))
    if remaining > 0:
        failures.append(f"{label}: {remaining} Mermaid block(s) remained as <pre> text")
    svg_count = int(state.get("svgCount", 0))
    if svg_count < expected_count:
        failures.append(f"{label}: found {svg_count} Mermaid SVG(s), expected {expected_count}")
    surface = str(state.get("surface", ""))
    node_fills = [str(fill) for fill in state.get("nodeFills", [])]
    if not node_fills:
        failures.append(f"{label}: found no Mermaid diagram node shape")
    mismatched = [fill for fill in node_fills if fill != surface]
    if mismatched:
        failures.append(
            f"{label}: node fill(s) {sorted(set(mismatched))} do not match --color-surface {surface}"
        )
    return failures


def check_mermaid_page(
    page: Page, base: str, path: str, expected_count: int, scheme: str
) -> list[str]:
    """Load `path` in `scheme` and verify rendered Mermaid SVGs and surface fills."""
    label = f"{path or '/'} {scheme} mermaid"
    events = _attach_error_listeners(page)
    page.set_viewport_size({"width": 1280, "height": HEIGHT})
    page.goto(base + path, wait_until="load", timeout=TIMEOUT_MS)
    carried = page.evaluate(_WAIT_FOR_SCHEME, [SCHEMES[scheme], SCHEME_WAIT_MS])
    if carried != SCHEMES[scheme]:
        return [f"{label}: body has data-md-color-scheme {carried}, expected {SCHEMES[scheme]}"]
    state = _evaluate_mermaid(page, expected_count)
    failures = _mermaid_state_failures(label, state, expected_count)
    if state.get("timedOut") and events:
        failures.append(f"{label}: browser events: {'; '.join(events[:10])}")
    return failures


def check_mermaid_theme_switch(page: Page, base: str, path: str, expected_count: int) -> list[str]:
    """Load `path` in light mode, switch palette to dark, and verify dark surface fills."""
    failures = check_mermaid_page(page, base, path, expected_count, "light")
    switched = page.evaluate(_MERMAID_SWITCH_DARK_SCRIPT)
    if not switched:
        return [*failures, f"{path or '/'} switch mermaid: dark palette toggle not found"]
    carried = page.evaluate(_WAIT_FOR_SCHEME, [SCHEMES["dark"], SCHEME_WAIT_MS])
    if carried != SCHEMES["dark"]:
        return [
            *failures,
            f"{path or '/'} switch mermaid: body scheme is {carried}, expected {SCHEMES['dark']}",
        ]
    state = _evaluate_mermaid(page, expected_count)
    return [
        *failures,
        *_mermaid_state_failures(f"{path or '/'} switch-dark mermaid", state, expected_count),
    ]


def check_views(browser: Browser, base: str, scheme: str) -> list[str]:
    """Check the layout of each page at each width with the browser color scheme `scheme`."""
    context = browser.new_context(color_scheme=scheme)  # type: ignore[arg-type]
    outside = guard_requests(context, base, allowed=FONT_RESOURCES)
    page = context.new_page()
    try:
        failures = [
            failure
            for width in WIDTHS
            for path in PAGES
            for failure in check_view(page, base + path, width, scheme)
        ]
        return [*failures, *outside_script_failures(f"{scheme} views", outside)]
    finally:
        context.close()


def check_diagrams(
    browser: Browser, base: str, scheme: str, mermaid_pages: list[tuple[str, int]]
) -> list[str]:
    """Check the diagrams of each page with the browser color scheme `scheme`, and with a change
    from light to dark on the first page. The browser gets no answer from another host."""
    context = browser.new_context(color_scheme=scheme)  # type: ignore[arg-type]
    context.add_init_script(_SHADOW_CAPTURE_SCRIPT)
    outside = guard_requests(context, base)
    page = context.new_page()
    failures: list[str] = []
    try:
        for path, count in mermaid_pages:
            page_failures = check_mermaid_page(page, base, path, count, scheme)
            failures.extend(page_failures)
            if any("timed out" in item for item in page_failures):
                break
        if scheme == "light":
            first_path, first_count = mermaid_pages[0]
            failures.extend(check_mermaid_theme_switch(page, base, first_path, first_count))
        return [*failures, *outside_script_failures(f"{scheme} diagrams", outside)]
    finally:
        context.close()


def _vue_diagram_failures(page: Page, label: str, expected_count: int) -> list[str]:
    """Wait until the open page shows each diagram in the surface color of its scheme, and list what
    is wrong when it does not."""
    try:
        page.wait_for_function(
            _VUE_WAIT_SCRIPT, arg=[_NODE_SHAPES, expected_count], timeout=MERMAID_TIMEOUT_MS
        )
    except _playwright_error():
        print(f"{label}: the diagrams are not drawn after {MERMAID_TIMEOUT_MS} ms")
    state: dict[str, Any] = page.evaluate(_VUE_STATE_SCRIPT, _NODE_SHAPES)
    return _mermaid_state_failures(label, state, expected_count)


def check_vue_diagrams(
    browser: Browser, base: str, mermaid_pages: list[tuple[str, int]]
) -> list[str]:
    """Check the diagrams of each page of a site of the Vue renderer in the light scheme, and after
    a change to the dark scheme. The check stops at the first page with a failure, because a fault
    of the library or of the bundle takes the full wait on each page."""
    context = browser.new_context()
    outside = guard_requests(context, base)
    page = context.new_page()
    failures: list[str] = []
    try:
        for path, count in mermaid_pages:
            page.emulate_media(color_scheme="light")
            page.goto(base + path, wait_until="load", timeout=TIMEOUT_MS)
            failures = _vue_diagram_failures(page, f"{path or '/'} light", count)
            page.emulate_media(color_scheme="dark")
            failures += _vue_diagram_failures(page, f"{path or '/'} change to dark", count)
            print(f"{path or '/'}: {count} diagrams, {len(failures)} failures")
            if failures:
                break
        return [*failures, *outside_script_failures("diagrams", outside)]
    finally:
        context.close()


def main(argv: list[str]) -> int:
    """Check the built site and give the exit code."""
    vue = argv[1:2] == [VUE_OPTION]
    if len(argv) != (3 if vue else 2):
        print(f"usage: {Path(argv[0]).name} [{VUE_OPTION}] <built site folder>", file=sys.stderr)
        return 2
    site = Path(argv[-1])
    mermaid_pages = discover_mermaid_pages(site, _VUE_MERMAID_RE if vue else _PRE_MERMAID_RE)
    if not mermaid_pages:
        print("FAIL no Mermaid pages found in built site", file=sys.stderr)
        return 1
    failures = outside_script_elements(site)
    from playwright.sync_api import sync_playwright

    with serve(site) as base, sync_playwright() as playwright:
        browser = launch_chrome(playwright)
        try:
            if vue:
                failures.extend(check_vue_diagrams(browser, base, mermaid_pages))
            else:
                failures.extend(not_found_failures(site))
                for scheme in SCHEMES:
                    failures.extend(check_views(browser, base, scheme))
                    failures.extend(check_diagrams(browser, base, scheme, mermaid_pages))
        finally:
            browser.close()
    for failure in failures:
        print(f"FAIL {failure}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
