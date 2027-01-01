"""Playwright layout, font-size, and theme-switch checks for the review page (#4720)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

from devops_cli.roadmap.project_review.assets import stage_local_assets
from devops_cli.roadmap.project_review.data import (
    Collection,
    Fact,
    FactStatus,
    MetricHistoryDelta,
    MetricTrendPoint,
    ReviewData,
    ReviewHistory,
    ReviewWindow,
    SelfImprovementReview,
    WindowKind,
)
from devops_cli.roadmap.project_review.page import render_review_page

pytestmark = [pytest.mark.browser, pytest.mark.live("google-chrome", "node")]


def _sample_page(
    tmp_path: Path,
    self_improvement: SelfImprovementReview | None = None,
    history: ReviewHistory | None = None,
) -> str:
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
        history=history,
        collection=Collection(reads={}, seconds=0.1),
    )
    stage_local_assets(tmp_path)
    html_path = tmp_path / "review.html"
    html_path.write_text(render_review_page(data), encoding="utf-8")
    return html_path.resolve().as_uri()


_TREND_WEEKS = ("2026-W48", "2026-W49", "last-7d")
_TREND_CHART = "Delivery volume trend across review windows"
# The 4 entities of the trend chart, with a rising value in each of the 3 windows.
_TREND_SERIES = {
    "listing.issues_closed": (1.0, 2.0, 3.0),
    "listing.pulls_merged": (2.0, 3.0, 4.0),
    "listing.issues_opened": (3.0, 4.0, 5.0),
    "git.commits": (10.0, 11.0, 12.0),
}


def _trend_history(series: dict[str, tuple[float, float, float]]) -> ReviewHistory:
    """The history of the trend chart over the 2 prior weeks and the current window."""
    return ReviewHistory(
        prior_windows=list(_TREND_WEEKS[:2]),
        metric_deltas=[
            MetricHistoryDelta(
                fact_id=fact_id,
                section="activity",
                unit="count",
                current=values[-1],
                series=[
                    MetricTrendPoint(window_id=week, value=value)
                    for week, value in zip(_TREND_WEEKS, values, strict=True)
                ],
            )
            for fact_id, values in series.items()
        ],
    )


# The dash and the legend of each line dataset, from the Chart.js instance of one chart.
_TREND_DASHES_AND_LEGEND = """(title) => {
    const chart = Chart.getChart(document.querySelector(`canvas[aria-label="${title}"]`));
    return {
        dashes: chart.data.datasets.map((ds) => ({label: ds.label, dash: ds.borderDash ?? null})),
        legend: (chart.legend.legendItems || []).map((item) => ({
            text: item.text,
            pointStyle: item.pointStyle,
            lineDash: item.lineDash ?? null,
        })),
    };
}"""

# The text that the canvas drew to the right of the last point of each line.
_END_LABELS = """(title) => {
    const canvas = document.querySelector(`canvas[aria-label="${title}"]`);
    const chart = Chart.getChart(canvas);
    const labels = [];
    for (const meta of chart.getSortedVisibleDatasetMetas()) {
        const dataset = chart.data.datasets[meta.index];
        const values = dataset.data || [];
        let last = values.length - 1;
        while (last >= 0 && (values[last] === null || values[last] === undefined)) last -= 1;
        const point = meta.data[last];
        const draws = (window.__textDraws || []).filter(
            (one) => one.canvas === canvas && one.text === dataset.label && one.x > point.x,
        );
        labels.push({
            label: dataset.label,
            draws: draws.map((one) => ({y: one.y, right: one.right, color: one.color})),
        });
    }
    const context = document.createElement("canvas").getContext("2d");
    context.fillStyle = chart.options.plugins.legend.labels.color;
    return {
        width: chart.width,
        rightPadding: chart.options.layout.padding.right,
        textColor: context.fillStyle,
        labels,
    };
}"""

_TEXT_DRAWS_INIT_SCRIPT = """
window.__textDraws = [];
const originalFillText = CanvasRenderingContext2D.prototype.fillText;
CanvasRenderingContext2D.prototype.fillText = function (text, x, y, ...rest) {
    window.__textDraws.push({
        canvas: this.canvas,
        text: String(text),
        x,
        y,
        color: this.fillStyle,
        right: x + this.measureText(String(text)).width,
    });
    return originalFillText.call(this, text, x, y, ...rest);
};
"""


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


def test_the_trend_lines_have_the_dash_of_their_series(chrome_page: Page, tmp_path: Path) -> None:
    """Each colored line has the dash pattern of SERIES_DASHES, and the neutral commits line is
    solid (DESIGN.md C7)."""
    chrome_page.goto(_sample_page(tmp_path, history=_trend_history(_TREND_SERIES)))

    state = chrome_page.evaluate(_TREND_DASHES_AND_LEGEND, _TREND_CHART)

    assert {one["label"]: one["dash"] for one in state["dashes"]} == {
        "Issues closed": [],
        "Pull requests merged": [6, 3],
        "Issues opened": [8, 3, 2, 3],
        "Commits": [],
    }


def test_the_legend_of_the_trend_chart_shows_the_line_of_each_series(
    chrome_page: Page, tmp_path: Path
) -> None:
    """The legend item of a line chart has the point style `line` and the dash of its dataset."""
    chrome_page.goto(_sample_page(tmp_path, history=_trend_history(_TREND_SERIES)))

    state = chrome_page.evaluate(_TREND_DASHES_AND_LEGEND, _TREND_CHART)

    dashes = {one["label"]: one["dash"] for one in state["dashes"]}
    assert {one["text"]: one["lineDash"] for one in state["legend"]} == dashes
    assert all(one["pointStyle"] == "line" for one in state["legend"])


def test_a_trend_chart_with_one_series_is_a_solid_line(chrome_page: Page, tmp_path: Path) -> None:
    """A chart with 1 series keeps the solid line (DESIGN.md C7)."""
    chrome_page.goto(
        _sample_page(tmp_path, history=_trend_history({"git.commits": (10.0, 11.0, 12.0)}))
    )

    state = chrome_page.evaluate(_TREND_DASHES_AND_LEGEND, _TREND_CHART)

    assert [one["dash"] for one in state["dashes"]] == [[]]


def test_each_trend_line_has_its_name_at_the_end(chrome_page: Page, tmp_path: Path) -> None:
    """The name of each line is drawn to the right of its last point, inside the canvas, in the
    color of the text (DESIGN.md C7)."""
    chrome_page.add_init_script(_TEXT_DRAWS_INIT_SCRIPT)
    chrome_page.goto(_sample_page(tmp_path, history=_trend_history(_TREND_SERIES)))

    state = chrome_page.evaluate(_END_LABELS, _TREND_CHART)

    assert len(state["labels"]) == 4
    for one in state["labels"]:
        assert one["draws"], one["label"]
        assert all(draw["right"] <= state["width"] for draw in one["draws"]), one["label"]
        assert {draw["color"] for draw in one["draws"]} == {state["textColor"]}, one["label"]


def test_a_trend_chart_with_one_series_has_no_name_at_the_end(
    chrome_page: Page, tmp_path: Path
) -> None:
    """The title and the axis name a single line, so its plot keeps the full width."""
    chrome_page.add_init_script(_TEXT_DRAWS_INIT_SCRIPT)
    chrome_page.goto(
        _sample_page(tmp_path, history=_trend_history({"git.commits": (10.0, 11.0, 12.0)}))
    )

    state = chrome_page.evaluate(_END_LABELS, _TREND_CHART)

    assert state["labels"] == [{"label": "Commits", "draws": []}]
    assert state["rightPadding"] == 8


def test_the_names_of_near_lines_keep_the_order_of_the_lines(
    chrome_page: Page, tmp_path: Path
) -> None:
    """The name of the highest of 3 near lines is at the top, and each next name is in the row
    below it."""
    chrome_page.add_init_script(_TEXT_DRAWS_INIT_SCRIPT)
    chrome_page.goto(
        _sample_page(
            tmp_path,
            history=_trend_history(
                {
                    "listing.issues_closed": (150.0, 160.0, 168.0),
                    "listing.pulls_merged": (162.0, 171.0, 174.0),
                    "listing.issues_opened": (141.0, 150.0, 171.0),
                }
            ),
        )
    )

    state = chrome_page.evaluate(_END_LABELS, _TREND_CHART)

    heights = {one["label"]: one["draws"][-1]["y"] for one in state["labels"]}
    assert sorted(heights, key=heights.__getitem__) == [
        "Pull requests merged",
        "Issues opened",
        "Issues closed",
    ]
    rows = sorted(heights.values())
    assert [round(low - high) for high, low in pairwise(rows)] == [13, 13]


def test_the_names_of_two_lines_that_end_at_the_same_value_do_not_overlap(
    chrome_page: Page, tmp_path: Path
) -> None:
    """2 lines whose last value is the same have their names at different heights."""
    chrome_page.add_init_script(_TEXT_DRAWS_INIT_SCRIPT)
    chrome_page.goto(
        _sample_page(
            tmp_path,
            history=_trend_history(
                {
                    "listing.pulls_merged": (2.0, 3.0, 5.0),
                    "listing.issues_opened": (3.0, 4.0, 5.0),
                }
            ),
        )
    )

    state = chrome_page.evaluate(_END_LABELS, _TREND_CHART)

    heights = [one["draws"][-1]["y"] for one in state["labels"]]
    assert len(heights) == 2
    assert heights[0] != heights[1]
