"""Check the layout and the contrast of the built docs site in a headless Google Chrome (#4745).

Usage: `python .github/scripts/docs_theme_check.py <built site folder>`

The script serves the folder on a loopback port and opens 3 pages at 2 widths with the light and
the dark color scheme of the browser. That gives 12 views. A view fails when:

- the page scrolls sideways,
- a text pair is under 4.5:1, or axe-core gives no text pair at all,
- the body element does not carry `data-md-color-scheme` `default` (light) or `slate` (dark),
- the reading text (`.md-typeset`) is not 16 px at 400 px wide and 18 px at 1280 px wide.

axe-core computes each text pair (rule `color-contrast`), so this script holds no contrast code. An
element that the rule cannot compute is printed and does not fail the view. The script starts the
Google Chrome of the runner image (Playwright channel `chrome`) and installs no browser.
"""

from __future__ import annotations

import functools
import http.server
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final

from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Browser, Page, Playwright, sync_playwright
from playwright.sync_api import Error as PlaywrightError

PAGES: Final[tuple[str, ...]] = ("", "docs/DESIGN/", "docs/CLI_REFERENCE/")
WIDTHS: Final[tuple[int, ...]] = (400, 1280)
HEIGHT: Final[int] = 900
# The color scheme of the browser, and the scheme that the body element then carries.
SCHEMES: Final[dict[str, str]] = {"light": "default", "dark": "slate"}
MIN_RATIO: Final[float] = 4.5
# The reading text size in px at each width: 16 px under 40rem (640 px) and 18 px from it.
READING_SIZE_PX: Final[dict[int, str]] = {400: "16px", 1280: "18px"}
READING_TEXT: Final[str] = ".md-content .md-typeset"
TIMEOUT_MS: Final[int] = 20_000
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


def launch_chrome(playwright: Playwright) -> Browser:
    """Start the Google Chrome of the runner image, or stop with a message that names it."""
    try:
        return playwright.chromium.launch(channel="chrome")
    except PlaywrightError as error:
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
    results = Axe().run(page, options=_AXE_OPTIONS).response
    pairs = _pairs(results)
    if not pairs:
        failures.append(f"{label}: the axe rule color-contrast gave no text pair")
    failures.extend(
        f"{label}: {target} has a contrast of {ratio}:1, under {MIN_RATIO}:1"
        for target, ratio in pairs
        if ratio < MIN_RATIO
    )
    for rule in results.get("incomplete", []):
        for node in rule["nodes"]:
            print(f"not computed by axe: {label}: {node['target'][0]!s}")
    print(f"{label}: {len(pairs)} text pairs, {len(failures)} failures")
    return failures


def check_scheme(browser: Browser, base: str, scheme: str) -> list[str]:
    """Check each page at each width with the browser color scheme `scheme`."""
    context = browser.new_context(color_scheme=scheme)  # type: ignore[arg-type]
    page = context.new_page()
    try:
        return [
            failure
            for width in WIDTHS
            for path in PAGES
            for failure in check_view(page, base + path, width, scheme)
        ]
    finally:
        context.close()


def main(argv: list[str]) -> int:
    """Check each view of the built site and give the exit code."""
    if len(argv) != 2:
        print(f"usage: {Path(argv[0]).name} <built site folder>", file=sys.stderr)
        return 2
    failures: list[str] = []
    with serve(Path(argv[1])) as base, sync_playwright() as playwright:
        browser = launch_chrome(playwright)
        try:
            for scheme in SCHEMES:
                failures.extend(check_scheme(browser, base, scheme))
        finally:
            browser.close()
    for failure in failures:
        print(f"FAIL {failure}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
