"""Tests for Mermaid discovery and headless assertions in `.github/scripts/docs_theme_check.py` (#4755)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

from tests.support.docs_site import write_files
from tests.support.paths import REPO_ROOT

SITE = "http://127.0.0.1:8080/"


def _load_theme_check() -> ModuleType:
    script = REPO_ROOT / ".github/scripts/docs_theme_check.py"
    spec = importlib.util.spec_from_file_location("docs_theme_check", script)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeMermaidPage:
    """Minimal Playwright Page double for offline Mermaid check tests."""

    def __init__(self, eval_result: dict[str, Any], switched_result: dict[str, Any] | None = None):
        self._results = [eval_result, switched_result or eval_result]
        self._idx = 0
        self.gotos: list[str] = []

    def set_viewport_size(self, _size: dict[str, int]) -> None:
        return None

    def goto(self, url: str, **_kwargs: Any) -> None:
        self.gotos.append(url)

    def wait_for_function(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    def evaluate(self, _script: str, arg: Any = None) -> Any:
        if isinstance(arg, list):
            return arg[0]
        if self._idx < len(self._results):
            res = self._results[self._idx]
            self._idx += 1
            return res
        return self._results[-1]


def test_discover_mermaid_pages_finds_index_and_nested_pages(tmp_path: Path) -> None:
    module = _load_theme_check()
    (tmp_path / "index.html").write_text("<html><body>No diagrams</body></html>", encoding="utf-8")
    (tmp_path / "ARCHITECTURE").mkdir()
    (tmp_path / "ARCHITECTURE/index.html").write_text(
        '<pre class="mermaid"><code>flowchart TD</code></pre>'
        '<pre class="mermaid"><code>sequenceDiagram</code></pre>',
        encoding="utf-8",
    )
    (tmp_path / "docs/SDLC").mkdir(parents=True)
    (tmp_path / "docs/SDLC/index.html").write_text(
        '<pre class="mermaid"><code>flowchart LR</code></pre>',
        encoding="utf-8",
    )

    assert module.discover_mermaid_pages(tmp_path) == [
        ("ARCHITECTURE/", 2),
        ("docs/SDLC/", 1),
    ]


def test_check_mermaid_page_reports_unrendered_or_wrong_fill() -> None:
    module = _load_theme_check()
    bad = _FakeMermaidPage(
        {
            "remainingPre": 1,
            "svgCount": 1,
            "surface": "rgb(246, 246, 243)",
            "nodeFills": ["rgb(11, 110, 138)"],
        }
    )
    failures = module.check_mermaid_page(bad, "http://127.0.0.1/", "ARCHITECTURE/", 2, "light")
    assert len(failures) == 3

    good = _FakeMermaidPage(
        {
            "remainingPre": 0,
            "svgCount": 2,
            "surface": "rgb(246, 246, 243)",
            "nodeFills": ["rgb(246, 246, 243)", "rgb(246, 246, 243)"],
        }
    )
    assert module.check_mermaid_page(good, "http://127.0.0.1/", "ARCHITECTURE/", 2, "light") == []


def test_check_mermaid_theme_switch_verifies_dark_fill() -> None:
    module = _load_theme_check()
    page = _FakeMermaidPage(
        {
            "remainingPre": 0,
            "svgCount": 1,
            "surface": "rgb(246, 246, 243)",
            "nodeFills": ["rgb(246, 246, 243)"],
        },
        {
            "scheme": "slate",
            "remainingPre": 0,
            "svgCount": 1,
            "surface": "rgb(31, 31, 29)",
            "nodeFills": ["rgb(31, 31, 29)"],
        },
    )
    assert module.check_mermaid_theme_switch(page, "http://127.0.0.1/", "ARCHITECTURE/", 1) == []


_DRAWN = {
    "remainingPre": 0,
    "svgCount": 1,
    "surface": "rgb(246, 246, 243)",
    "nodeFills": ["rgb(246, 246, 243)"],
}


class _FakeVuePage(_FakeMermaidPage):
    """A page of the Vue site whose diagrams give one state for each color scheme."""

    def __init__(self, eval_result: dict[str, Any], switched_result: dict[str, Any] | None = None):
        super().__init__(eval_result, switched_result)
        self.schemes: list[str] = []

    def emulate_media(self, *, color_scheme: str) -> None:
        self.schemes.append(color_scheme)

    def evaluate(self, _script: str, _arg: Any = None) -> Any:
        return self._results[self.schemes[-1] == "dark"]


class _FakeVueBrowser:
    """A browser with one context, which holds `page`."""

    def __init__(self, page: _FakeVuePage) -> None:
        self._page = page
        self.closed = False

    def new_context(self) -> _FakeVueBrowser:
        return self

    def new_page(self) -> _FakeVuePage:
        return self._page

    def route(self, _pattern: str, _handler: Any) -> None:
        return None

    def close(self) -> None:
        self.closed = True


def test_the_vue_check_opens_each_diagram_page_in_the_two_schemes() -> None:
    """Each page is drawn in the light scheme, and again after a change to the dark one (#11807)."""
    module = _load_theme_check()
    page = _FakeVuePage(_DRAWN)
    browser = _FakeVueBrowser(page)

    failures = module.check_vue_diagrams(browser, SITE, [("", 1), ("docs/SDLC/", 1)])

    assert failures == []
    assert page.gotos == [SITE, f"{SITE}docs/SDLC/"]
    assert page.schemes == ["light", "dark", "light", "dark"]
    assert browser.closed


def test_the_vue_check_fails_for_a_diagram_that_is_not_drawn_or_keeps_the_old_colors() -> None:
    """A code block that stays, and a diagram in the light colors after the change to the dark
    scheme, each fail the page. The check opens no page after it, because a fault of the library
    fails each page (#11807)."""
    module = _load_theme_check()
    old_colors = {**_DRAWN, "surface": "rgb(31, 31, 29)"}
    page = _FakeVuePage({**_DRAWN, "remainingPre": 1}, old_colors)

    failures = module.check_vue_diagrams(
        _FakeVueBrowser(page), SITE, [("ARCHITECTURE/", 2), ("docs/SDLC/", 1)]
    )

    assert failures == [
        "ARCHITECTURE/ light: 1 Mermaid block(s) remained as <pre> text",
        "ARCHITECTURE/ light: found 1 Mermaid SVG(s), expected 2",
        "ARCHITECTURE/ change to dark: found 1 Mermaid SVG(s), expected 2",
        "ARCHITECTURE/ change to dark: node fill(s) ['rgb(246, 246, 243)'] do not match "
        "--color-surface rgb(31, 31, 29)",
    ]
    assert page.gotos == [f"{SITE}ARCHITECTURE/"]


def test_the_vue_check_fails_for_a_site_with_no_mermaid_fence(tmp_path: Path, capsys: Any) -> None:
    """The option `--vue` finds the fences of the Vue renderer. A site with none of them fails, so a
    change of the markup cannot make the check pass with nothing to check (#11807)."""
    module = _load_theme_check()
    write_files(tmp_path, {"index.html": '<pre class="mermaid"><code>flowchart TD</code></pre>'})

    assert module.main(["docs_theme_check.py", "--vue", str(tmp_path)]) == 1
    assert "no Mermaid pages found" in capsys.readouterr().err
    assert module.main(["docs_theme_check.py", "--vue"]) == 2

    fence = '<pre><code class="language-mermaid" tabindex="0">flowchart LR</code></pre>'
    write_files(tmp_path, {"docs/SDLC/index.html": f"{fence}{fence}"})
    assert module.discover_mermaid_pages(tmp_path, module._VUE_MERMAID_RE) == [("docs/SDLC/", 2)]


def test_theme_check_imports_without_playwright_and_reports_timeout(
    monkeypatch: Any,
) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "axe_playwright_python", None)
    monkeypatch.setitem(sys.modules, "playwright", None)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    module = _load_theme_check()

    class _TimingOutPage(_FakeMermaidPage):
        def wait_for_function(self, *_args: Any, **_kwargs: Any) -> None:
            raise TimeoutError("timed out")

    page = _TimingOutPage(
        {
            "hasMermaidGlobal": "undefined",
            "hasShadowHelper": "function",
            "remainingPre": 0,
            "divCount": 0,
            "svgCount": 0,
        }
    )
    failures = module.check_mermaid_page(page, "http://127.0.0.1/", "ARCHITECTURE/", 4, "light")
    assert len(failures) == 1
    assert "timed out waiting for Mermaid SVG" in failures[0]
    assert "mermaid=undefined" in failures[0]


_FRAME_STATE: dict[str, Any] = {
    "missing": [],
    "kicker": "$ cat docs/DESIGN.md",
    "brandFont": '"Source Code Pro", ui-monospace, monospace',
    "barePanels": 0,
    "space": "24px",
    "openPage": {
        "color": "rgb(29, 106, 58)",
        "phosphor": "rgb(29, 106, 58)",
        "background": "rgba(0, 0, 0, 0)",
    },
}


def test_frame_failures_is_empty_for_a_page_with_the_phosphor_frame() -> None:
    """A page with each part of the frame gives no failure (#10918)."""
    module = _load_theme_check()

    assert module.frame_failures("docs/DESIGN/ 1280px light", _FRAME_STATE) == []


def test_frame_failures_names_each_part_that_a_page_does_not_hold() -> None:
    """A missing part, a kicker that is not a `cat` line, a brand that is not in the mono face,
    a code block outside a screen panel, a token with the wrong size and an open page of the
    navigation that is not in `color.phosphor` on no background each fail the view."""
    module = _load_theme_check()
    state = {
        "missing": [".md-footer .phosphor-button-88x31"],
        "kicker": "Design spec",
        "brandFont": '"Source Sans 3", sans-serif',
        "barePanels": 2,
        "space": "30px",
        "openPage": {
            "color": "rgb(11, 110, 138)",
            "phosphor": "rgb(29, 106, 58)",
            "background": "rgba(82, 108, 254, 0.1)",
        },
    }

    assert module.frame_failures("/ 400px dark", state) == [
        "/ 400px dark: the page holds no element .md-footer .phosphor-button-88x31",
        "/ 400px dark: the kicker is 'Design spec', expected '$ cat <path>.md'",
        '/ 400px dark: the brand has the font "Source Sans 3", sans-serif, '
        "expected Source Code Pro",
        "/ 400px dark: 2 code block(s) are not in a screen panel",
        "/ 400px dark: the token space.6 is 30px in the page, expected 24px",
        "/ 400px dark: the open page of the navigation is rgb(11, 110, 138) on "
        "rgba(82, 108, 254, 0.1), expected color.phosphor rgb(29, 106, 58) on no background",
    ]


def test_frame_failures_takes_a_page_with_no_open_page_in_the_navigation() -> None:
    """A page that the navigation does not list has no open page, and that is no failure."""
    module = _load_theme_check()

    assert module.frame_failures("/ 1280px light", {**_FRAME_STATE, "openPage": None}) == []


def test_not_found_failures_needs_the_frame_of_the_404_page(tmp_path: Path) -> None:
    """The 404 page loads its files from the path of the published site, so the check reads its
    HTML and does not open it."""
    module = _load_theme_check()
    (tmp_path / "404.html").write_text("<h1>404 - Not found</h1>", encoding="utf-8")

    assert module.not_found_failures(tmp_path) == [
        "404.html: the page holds no class phosphor-not-found",
        "404.html: the page holds no class phosphor-screen",
    ]

    (tmp_path / "404.html").write_text(
        '<div class="phosphor-not-found"><div class="phosphor-screen"></div></div>',
        encoding="utf-8",
    )

    assert module.not_found_failures(tmp_path) == []


class _FakeRoute:
    """One request of a page, and what the check did with it."""

    def __init__(self, url: str, resource_type: str) -> None:
        self.request = SimpleNamespace(url=url, resource_type=resource_type)
        self.decision = ""

    def continue_(self) -> None:
        self.decision = "sent"

    def abort(self) -> None:
        self.decision = "refused"


class _FakeContext:
    """A browser context that sends each request to the handler of the check."""

    def __init__(self) -> None:
        self.handler: Any = None

    def route(self, pattern: str, handler: Any) -> None:
        assert pattern == "**/*"
        self.handler = handler

    def request(self, url: str, resource_type: str) -> str:
        route = _FakeRoute(url, resource_type)
        self.handler(route)
        return route.decision


def test_a_diagram_page_gets_no_answer_from_another_host() -> None:
    """The browser of the diagram pages sends a request to the served site only (#11763)."""
    context = _FakeContext()

    _load_theme_check().guard_requests(context, SITE)

    assert [
        context.request(f"{SITE}docs/assets/js/mermaid.min.js", "script"),
        context.request("https://cdn.example.com/mermaid.min.js", "script"),
        context.request("https://fonts.example.com/css", "stylesheet"),
        context.request("http://127.0.0.1:80801/x.js", "script"),
    ] == ["sent", "refused", "refused", "refused"]


def test_a_script_of_another_host_fails_the_check_of_each_page() -> None:
    """The layout views load the fonts of the site. A script of another host is refused there too,
    and it is a failure that names its address (#11763)."""
    context = _FakeContext()
    module = _load_theme_check()

    outside = module.guard_requests(context, SITE, allowed=module.FONT_RESOURCES)

    assert [
        context.request("https://fonts.example.com/css", "stylesheet"),
        context.request("https://fonts.example.com/a.woff2", "font"),
        context.request("https://cdn.example.com/mermaid.min.js", "script"),
        context.request("https://api.example.com/repo", "fetch"),
    ] == ["sent", "sent", "refused", "refused"]
    assert module.outside_script_failures("light", outside) == [
        "light: a page requests a script from another host: https://cdn.example.com/mermaid.min.js"
    ]


def test_the_check_reads_the_script_elements_of_each_page_of_the_site(tmp_path: Path) -> None:
    """The browser opens some pages only, so the check reads the HTML of all pages. A script element
    with an address on another host is a failure on any page (#11763)."""
    pages = {
        "index.html": '<script src="docs/assets/js/mermaid.min.js"></script>',
        "docs/a/index.html": "<script type=\"module\"\n src='https://cdn.example.com/a.js'></script>",
        "docs/b/index.html": "<SCRIPT async src=//cdn.example.com/b.js></SCRIPT>",
        "docs/c/index.html": (
            '<a href="https://example.com/c.js">c</a>'
            "<code>&lt;script src=&quot;https://cdn.example.com/c.js&quot;&gt;</code>"
            '<script data-src="https://cdn.example.com/c.js">run()</script>'
        ),
    }
    write_files(tmp_path, pages)

    assert _load_theme_check().outside_script_elements(tmp_path) == [
        "docs/a/index.html: a page requests a script from another host: https://cdn.example.com/a.js",
        "docs/b/index.html: a page requests a script from another host: //cdn.example.com/b.js",
    ]
