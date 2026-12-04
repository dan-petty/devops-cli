"""Tests for Mermaid discovery and headless assertions in `.github/scripts/docs_theme_check.py` (#4755)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

from tests.support.paths import REPO_ROOT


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
