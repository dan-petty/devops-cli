"""Playwright layout, font-size, and theme-switch checks for the review page (#4720)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, Page, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from devops_cli.roadmap.project_review.data import (
    Collection,
    Fact,
    FactStatus,
    ReviewData,
    ReviewWindow,
    WindowKind,
)
from devops_cli.roadmap.project_review.page import render_review_page

pytestmark = pytest.mark.live("google-chrome", "node")


def _sample_page(tmp_path: Path) -> str:
    pytest.importorskip("vl_convert")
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
            Fact(
                id="git.commit_types",
                section="changes",
                value={"feat": 5, "fix": 4, "docs": 3, "refactor": 2, "test": 1},
                unit="commits",
                n=15,
                source="git",
                query="git log",
                definition="Commits by type in the window.",
                read_at=end,
                status=FactStatus.OK,
            )
        ],
        disagreements=[],
        collection=Collection(reads={}, seconds=0.1),
    )
    html_path = tmp_path / "review.html"
    html_path.write_text(render_review_page(data), encoding="utf-8")
    return html_path.resolve().as_uri()


@pytest.fixture(scope="module")
def chrome_browser() -> Iterator[Browser]:
    """Launch Chrome via the `chrome` channel, skipping when Chrome is unavailable."""
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="chrome")
        except PlaywrightError as exc:
            pytest.skip(f"Chrome browser unavailable in this environment: {exc}")
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def browser_page(chrome_browser: Browser, tmp_path: Path) -> Iterator[tuple[Page, str]]:
    """Open a fresh page context for the built review HTML page."""
    page_url = _sample_page(tmp_path)
    context = chrome_browser.new_context()
    try:
        yield context.new_page(), page_url
    finally:
        context.close()


@pytest.mark.parametrize("width", [400, 1280])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_no_horizontal_scroll(browser_page: tuple[Page, str], width: int, scheme: str) -> None:
    """The review page never overflows horizontally at 400 px or 1280 px in light or dark mode."""
    page, page_url = browser_page
    page.set_viewport_size({"width": width, "height": 900})
    page.emulate_media(color_scheme=scheme)  # type: ignore[arg-type]
    page.goto(page_url)

    metrics: dict[str, int] = page.evaluate(
        "() => ({scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth})"
    )
    assert metrics["scrollWidth"] <= metrics["clientWidth"]


@pytest.mark.parametrize("width", [400, 1280])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_chart_text_at_least_12_px(browser_page: tuple[Page, str], width: int, scheme: str) -> None:
    """Every visible SVG `<text>` element renders at 12 px or more."""
    page, page_url = browser_page
    page.set_viewport_size({"width": width, "height": 900})
    page.emulate_media(color_scheme=scheme)  # type: ignore[arg-type]
    page.goto(page_url)

    sizes: list[float] = page.evaluate(
        """() => {
            const out = [];
            for (const el of document.querySelectorAll('.chart-variant svg text')) {
                const wrapper = el.closest('.chart-variant');
                if (wrapper && getComputedStyle(wrapper).display !== 'none') {
                    out.push(parseFloat(getComputedStyle(el).fontSize));
                }
            }
            return out;
        }"""
    )
    assert sizes
    assert all(size >= 12.0 for size in sizes)


@pytest.mark.parametrize("width", [400, 1280])
def test_mode_switch(browser_page: tuple[Page, str], width: int) -> None:
    """`prefers-color-scheme` and `data-theme` switch between light and dark SVGs."""
    page, page_url = browser_page
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(page_url)

    def _visible_modes() -> list[str]:
        result: Any = page.evaluate(
            """() => {
                const modes = [];
                for (const el of document.querySelectorAll('.chart-variant')) {
                    if (getComputedStyle(el).display !== 'none') {
                        modes.push(el.classList.contains('chart-dark') ? 'dark' : 'light');
                    }
                }
                return modes;
            }"""
        )
        return list(result)

    page.emulate_media(color_scheme="light")
    assert _visible_modes() == ["light"]
    page.emulate_media(color_scheme="dark")
    assert _visible_modes() == ["dark"]

    page.evaluate("() => document.documentElement.setAttribute('data-theme', 'light')")
    assert _visible_modes() == ["light"]
    page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
    assert _visible_modes() == ["dark"]
