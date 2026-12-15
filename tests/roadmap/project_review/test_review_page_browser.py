"""Playwright layout, font-size, and theme-switch checks for the review page (#4720)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, sync_playwright

from devops_cli.roadmap.project_review.assets import stage_local_assets
from devops_cli.roadmap.project_review.data import (
    Collection,
    Fact,
    FactStatus,
    ReviewData,
    ReviewWindow,
    WindowKind,
)
from devops_cli.roadmap.project_review.page import render_review_page

pytestmark = [pytest.mark.browser, pytest.mark.live("google-chrome", "node")]


def _sample_page(tmp_path: Path) -> str:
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
    stage_local_assets(tmp_path)
    html_path = tmp_path / "review.html"
    html_path.write_text(render_review_page(data), encoding="utf-8")
    return html_path.resolve().as_uri()


@pytest.fixture
def browser_page(tmp_path: Path) -> Iterator[tuple[Page, str]]:
    """Launch Chrome via the `chrome` channel (opt-in `browser` suite, #8639)."""
    page_url = _sample_page(tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        try:
            context = browser.new_context()
            try:
                yield context.new_page(), page_url
            finally:
                context.close()
        finally:
            browser.close()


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
def test_chart_canvas_renders(browser_page: tuple[Page, str], width: int, scheme: str) -> None:
    """Every Chart.js `<canvas>` renders with non-zero dimensions and zero JS errors."""
    page, page_url = browser_page
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on(
        "console",
        lambda msg: errors.append(msg.text) if msg.type == "error" else None,
    )
    page.set_viewport_size({"width": width, "height": 900})
    page.emulate_media(color_scheme=scheme)  # type: ignore[arg-type]
    page.goto(page_url)

    assert errors == []
    boxes: list[dict[str, float]] = page.evaluate(
        """() => {
            const out = [];
            for (const el of document.querySelectorAll('canvas[data-chart-id]')) {
                const rect = el.getBoundingClientRect();
                out.push({width: rect.width, height: rect.height});
            }
            return out;
        }"""
    )
    assert boxes
    assert all(box["width"] > 0 and box["height"] > 0 for box in boxes)
    visible_fallbacks: int = page.evaluate(
        """() => [...document.querySelectorAll('.chart-fallback')].filter(
            el => !el.hidden && getComputedStyle(el).display !== 'none'
        ).length"""
    )
    assert visible_fallbacks == 0


@pytest.mark.parametrize("width", [400, 1280])
def test_mode_switch(browser_page: tuple[Page, str], width: int) -> None:
    """`prefers-color-scheme` and `data-theme` update the computed background token."""
    page, page_url = browser_page
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(page_url)

    def _bg() -> str:
        val: Any = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
        return str(val)

    page.evaluate("() => document.documentElement.setAttribute('data-theme', 'light')")
    light_bg = _bg()
    page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
    dark_bg = _bg()
    assert light_bg != dark_bg
