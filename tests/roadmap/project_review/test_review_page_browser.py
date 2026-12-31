"""Playwright layout, font-size, and theme-switch checks for the review page (#4720)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

from devops_cli.roadmap.project_review.assets import stage_local_assets
from devops_cli.roadmap.project_review.data import (
    Collection,
    Fact,
    FactStatus,
    ReviewData,
    ReviewWindow,
    SelfImprovementReview,
    WindowKind,
)
from devops_cli.roadmap.project_review.page import render_review_page

pytestmark = [pytest.mark.browser, pytest.mark.live("google-chrome", "node")]


def _sample_page(tmp_path: Path, self_improvement: SelfImprovementReview | None = None) -> str:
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
        self_improvement=self_improvement,
        collection=Collection(reads={}, seconds=0.1),
    )
    stage_local_assets(tmp_path)
    html_path = tmp_path / "review.html"
    html_path.write_text(render_review_page(data), encoding="utf-8")
    return html_path.resolve().as_uri()


@pytest.fixture
def browser_page(chrome_page: Page, tmp_path: Path) -> tuple[Page, str]:
    """The Chrome page of `tests/support/chrome.py` and the URL of the sample review page."""
    return chrome_page, _sample_page(tmp_path)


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


# The place of each point and interval that Chart.js drew: the job of its row, then its value. `null` is a mark outside the chart area.
_MARKS_BY_JOB = """(title) => {
    const chart = Chart.getChart(document.querySelector(`canvas[aria-label="${title}"]`));
    const {chartArea: area, scales: {x, y}} = chart;
    const inside = (px, py) => px >= area.left - 1 && px <= area.right + 1 && py >= area.top && py <= area.bottom;
    const value = (px, py) => inside(px, py) ? Number(x.getValueForPixel(px).toFixed(2)) : null;
    const marks = {};
    for (const meta of chart.getSortedVisibleDatasetMetas()) {
        for (const mark of meta.data) {
            const row = marks[chart.data.labels[y.getValueForPixel(mark.y)]] ??= {};
            if (meta.type === 'bar') row.interval = [value(mark.base, mark.y), value(mark.x, mark.y)];
            else row.point = value(mark.x, mark.y);
        }
    }
    return marks;
}"""


_GRADE_CHART = "Workflow grades and previous window"


def test_each_grade_has_a_point_and_an_interval(chrome_page: Page, tmp_path: Path) -> None:
    """The grade chart draws one point and one 95% interval in the row of each graded job, and the
    table view also has the job with too few attempts (#12275)."""
    grades: list[dict[str, Any]] = [
        {"job": "stage", "ratio": 0.96, "ci_low": 0.86, "ci_high": 0.99, "verdict": "90"},
        {"job": "refine", "ratio": 0.65, "ci_low": 0.5, "ci_high": 0.78, "verdict": "60"},
        {"job": "docs_audit", "ratio": 1.0, "ci_low": 0.95, "ci_high": 1.0, "verdict": "90"},
        {"job": "intake", "ratio": 1.0, "ci_low": 0.57, "ci_high": 1.0, "verdict": "too few"},
    ]
    chrome_page.goto(_sample_page(tmp_path, SelfImprovementReview(grades=grades)))

    marks = chrome_page.evaluate(_MARKS_BY_JOB, _GRADE_CHART)
    table_rows = chrome_page.locator("figure", has_text=_GRADE_CHART).locator("tbody tr")

    assert marks == {
        "stage": {"point": 0.96, "interval": [0.86, 0.99]},
        "refine": {"point": 0.65, "interval": [0.5, 0.78]},
        "docs_audit": {"point": 1.0, "interval": [0.95, 1.0]},
    }
    assert table_rows.count() == 4


def test_the_tooltip_is_of_the_job_under_the_pointer(chrome_page: Page, tmp_path: Path) -> None:
    """Of two jobs with the same ratio, the tooltip names the one in the row of the pointer."""
    grades: list[dict[str, Any]] = [
        {"job": "retitle", "ratio": 1.0, "ci_low": 0.99, "ci_high": 1.0, "verdict": "90"},
        {"job": "docs_audit", "ratio": 1.0, "ci_low": 0.95, "ci_high": 1.0, "verdict": "90"},
    ]
    chrome_page.goto(_sample_page(tmp_path, SelfImprovementReview(grades=grades)))
    canvas = chrome_page.locator(f'canvas[aria-label="{_GRADE_CHART}"]')
    canvas.hover(
        position=canvas.evaluate(
            "(el) => { const {x, y} = Chart.getChart(el).scales;"
            " return {x: x.getPixelForValue(1), y: y.getPixelForValue(1)}; }"
        )
    )
    chrome_page.wait_for_function(
        "(el) => Chart.getChart(el).tooltip.opacity > 0", arg=canvas.element_handle()
    )

    tooltip = canvas.evaluate(
        "(el) => { const {title, body} = Chart.getChart(el).tooltip;"
        " return [...title, ...body.flatMap((part) => part.lines)]; }"
    )

    assert tooltip == [
        "docs_audit",
        f"{_GRADE_CHART}: 100.0%",
        "95% interval: 95.0% to 100.0%",
    ]
