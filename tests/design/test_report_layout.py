"""Playwright layout checks of the shared report template in Google Chrome (#7616).

`render_report` writes the sample report of `tests/design/sample_report.py` to a file in the
`light` and in the `dark` theme. The tests open each file at 400 px and 1280 px, and check the
sideways scroll, the chart text size, the place of the margin notes, the console errors and the
body background. `chrome_page` (`tests/support/chrome.py`) starts the Google Chrome of the runner
image with the Playwright channel `chrome`; the test skips where Chrome is absent.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import pytest
from playwright.sync_api import Page, Route

from devops_cli.design import THEME_MODES, ThemeMode
from devops_cli.design.report import render_report
from tests.design.sample_report import chart_svg, sample_context

pytestmark = [pytest.mark.browser, pytest.mark.live("google-chrome", "node")]

# The report template links Google Fonts (`report.html.j2`). The test answers that request with an
# empty stylesheet, so no console message depends on the network of the host.
_GOOGLE_FONTS_URL: Final[str] = "https://fonts.googleapis.com/**"
_VIEWPORT_HEIGHT: Final[int] = 900
_MIN_CHART_TEXT_PX: Final[float] = 12.0
# The layout engine rounds a box edge to a fraction of a pixel, so a check of an edge allows 0.5 px.
_EDGE_TOLERANCE_PX: Final[float] = 0.5
# 400 px is a phone: the margin note is a block in the text column, above the paragraphs. 1280 px is
# wider than 75rem: the note floats into the margin, right of the text column.
_NOTE_ABOVE: Final[str] = "above the paragraphs"
_NOTE_BESIDE: Final[str] = "right of the text column"

# The boxes and sizes that the checks read, measured in the page, in pixels of the viewport.
_MEASURE_JS: Final[str] = """() => {
    const box = (el) => {
        const r = el.getBoundingClientRect();
        return {left: r.left, right: r.right, top: r.top, bottom: r.bottom};
    };
    const root = document.documentElement;
    const chartBoxes = [...document.querySelectorAll('.chart-scroll')];
    return {
        scrollWidth: root.scrollWidth,
        clientWidth: root.clientWidth,
        chartBoxes: chartBoxes.map(box),
        chartTextSizes: chartBoxes.flatMap((el) =>
            [...el.querySelectorAll('svg text')].map((text) =>
                parseFloat(getComputedStyle(text).fontSize)
            )
        ),
        notes: [...document.querySelectorAll('.margin-note')].map((note) => {
            const paragraph = note.closest('section').querySelector(':scope > p:not(.table-caption)');
            return {note: box(note), paragraph: paragraph === null ? null : box(paragraph)};
        }),
    };
}"""
_BACKGROUND_JS: Final[str] = "() => getComputedStyle(document.body).backgroundColor"


def _write_report(directory: Path, theme: ThemeMode) -> Path:
    """Render the sample report in `theme` with its chart to a file of `directory`."""
    html = render_report(**sample_context(theme=theme, figure_svg=chart_svg(theme)))
    path = directory / f"report-{theme}.html"
    path.write_text(html, encoding="utf-8")
    return path


@pytest.fixture
def report_urls(tmp_path: Path) -> dict[ThemeMode, str]:
    """The `file:` URL of the sample report for each theme."""
    return {theme: _write_report(tmp_path, theme).resolve().as_uri() for theme in THEME_MODES}


def _watch(page: Page) -> list[str]:
    """Collect the console errors and the page errors of `page`, and answer its request for Google
    Fonts with an empty stylesheet."""
    errors: list[str] = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route(_GOOGLE_FONTS_URL, _empty_stylesheet)
    return errors


def _empty_stylesheet(route: Route) -> None:
    route.fulfill(status=200, content_type="text/css", body="")


def _open(page: Page, url: str, width: int) -> None:
    page.set_viewport_size({"width": width, "height": _VIEWPORT_HEIGHT})
    page.goto(url)


def _intersect(first: dict[str, float], second: dict[str, float]) -> bool:
    return (
        first["left"] < second["right"]
        and second["left"] < first["right"]
        and first["top"] < second["bottom"]
        and second["top"] < first["bottom"]
    )


def _page_problems(measured: dict[str, Any]) -> list[str]:
    """The sideways scroll and the chart text of one view."""
    problems: list[str] = []
    if measured["scrollWidth"] > measured["clientWidth"]:
        problems.append(
            f"sideways scroll: scrollWidth {measured['scrollWidth']} > "
            f"clientWidth {measured['clientWidth']}"
        )
    sizes: list[float] = measured["chartTextSizes"]
    if not sizes:
        problems.append("no SVG <text> element in a .chart-scroll box")
    small = [size for size in sizes if size < _MIN_CHART_TEXT_PX]
    if small:
        problems.append(
            f"{len(small)} of {len(sizes)} chart text elements are under {_MIN_CHART_TEXT_PX}px, "
            f"the smallest {min(small)}px"
        )
    return problems


def _note_problems(
    index: int,
    note: dict[str, float],
    paragraph: dict[str, float] | None,
    placement: str,
) -> list[str]:
    """Where margin note `index` stands against the first paragraph of its section."""
    if paragraph is None:
        return [f"margin note {index} has no paragraph in its section"]
    if placement == _NOTE_BESIDE:
        beside = note["left"] >= paragraph["right"] - _EDGE_TOLERANCE_PX
        return [] if beside else [f"margin note {index} is not {placement}: {note} and {paragraph}"]
    above = (
        note["left"] >= paragraph["left"] - _EDGE_TOLERANCE_PX
        and note["right"] <= paragraph["right"] + _EDGE_TOLERANCE_PX
        and note["bottom"] <= paragraph["top"] + _EDGE_TOLERANCE_PX
    )
    return [] if above else [f"margin note {index} is not {placement}: {note} and {paragraph}"]


def _layout_problems(measured: dict[str, Any], placement: str) -> list[str]:
    """What is wrong with one view of the report: one message for each broken check."""
    problems = _page_problems(measured)
    notes: list[dict[str, Any]] = measured["notes"]
    if not notes:
        problems.append("no .margin-note box")
    for index, pair in enumerate(notes, start=1):
        if any(_intersect(pair["note"], chart) for chart in measured["chartBoxes"]):
            problems.append(f"margin note {index} intersects a .chart-scroll box")
        problems.extend(_note_problems(index, pair["note"], pair["paragraph"], placement))
    return problems


@pytest.mark.parametrize("theme", THEME_MODES)
def test_renders_sample_report_to_a_file(tmp_path: Path, theme: ThemeMode) -> None:
    """`render_report` gives a report for the sample data: a file with the theme, a margin note and
    the chart text."""
    path = _write_report(tmp_path, theme)

    html = path.read_text(encoding="utf-8")
    assert f'data-theme="{theme}"' in html
    assert '<aside class="margin-note">' in html
    assert "<text " in html


@pytest.mark.parametrize(
    ("width", "placement"), [(400, _NOTE_ABOVE), (1280, _NOTE_BESIDE)], ids=["400px", "1280px"]
)
@pytest.mark.parametrize("theme", THEME_MODES)
def test_report_layout_in_chrome(
    chrome_page: Page,
    report_urls: dict[ThemeMode, str],
    theme: ThemeMode,
    width: int,
    placement: str,
) -> None:
    """At each width in each theme, the report has no sideways scroll and no console error, its chart
    text is 12 px or more, and each margin note is clear of the charts and in its place: above the
    paragraphs at 400 px, right of the text column at 1280 px."""
    errors = _watch(chrome_page)
    _open(chrome_page, report_urls[theme], width)

    measured: dict[str, Any] = chrome_page.evaluate(_MEASURE_JS)

    problems = [f"console error: {error}" for error in errors]
    problems.extend(_layout_problems(measured, placement))
    assert problems == []


def test_report_themes_give_different_body_backgrounds(
    chrome_page: Page, report_urls: dict[ThemeMode, str]
) -> None:
    """The `light` and the `dark` theme set different computed background colors on the body."""
    _watch(chrome_page)
    backgrounds: dict[ThemeMode, str] = {}
    for theme in THEME_MODES:
        _open(chrome_page, report_urls[theme], 1280)
        backgrounds[theme] = str(chrome_page.evaluate(_BACKGROUND_JS))

    assert backgrounds["light"] != backgrounds["dark"]
