"""HTML page rendering tests for project review reports (#4720)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest

from devops_cli.roadmap.project_review.assets import (
    CHART_JS_REL_PATH,
    UI_CSS_REL_PATH,
    UI_JS_REL_PATH,
)
from devops_cli.roadmap.project_review.data import (
    Collection,
    Disagreement,
    Fact,
    FactStatus,
    ReviewData,
    ReviewWindow,
    WindowKind,
)
from devops_cli.roadmap.project_review.page import page_figures, render_review_page

_HEX_COLOR_RE = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b")
_ABS_URL_RE = re.compile(r"(?:https?:)?//", re.IGNORECASE)
_TEMPLATE_PATH = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "devops_cli"
    / "roadmap"
    / "project_review"
    / "templates"
    / "review.html.j2"
)


@dataclass
class _FigureStats:
    fact_id: str | None
    svgs: int = 0
    canvases: int = 0
    details: int = 0
    figcaption: str = ""


class _PageInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.viewport_metas: list[dict[str, str | None]] = []
        self.scripts: int = 0
        self.script_srcs: list[str] = []
        self.url_attrs: list[str] = []
        self.titles: list[str] = []
        self.styles: list[str] = []
        self.figures: list[_FigureStats] = []
        self._in_title = False
        self._in_style = False
        self._current_figure: _FigureStats | None = None
        self._in_figcaption = False
        self._figcaption_parts: list[str] = []

    def _record_url_attrs(self, attr_map: dict[str, str | None]) -> None:
        for key in ("href", "src", "action", "poster"):
            val = attr_map.get(key)
            if val is not None:
                self.url_attrs.append(val)

    def _handle_figure_child(self, tag: str) -> None:
        assert self._current_figure is not None
        if tag == "svg":
            self._current_figure.svgs += 1
        elif tag == "canvas":
            self._current_figure.canvases += 1
        elif tag == "details":
            self._current_figure.details += 1
        elif tag == "figcaption":
            self._in_figcaption = True
            self._figcaption_parts.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        self._record_url_attrs(attr_map)
        if tag == "meta" and attr_map.get("name") == "viewport":
            self.viewport_metas.append(attr_map)
        elif tag == "script":
            self.scripts += 1
            if attr_map.get("src"):
                self.script_srcs.append(str(attr_map["src"]))
        elif tag == "title" and self._current_figure is None:
            self._in_title = True
        elif tag == "style":
            self._in_style = True
        elif tag == "figure":
            self._current_figure = _FigureStats(fact_id=attr_map.get("data-fact-id"))
        elif self._current_figure is not None:
            self._handle_figure_child(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "style":
            self._in_style = False
        elif tag == "figcaption" and self._current_figure is not None:
            self._in_figcaption = False
            self._current_figure.figcaption = "".join(self._figcaption_parts).strip()
        elif tag == "figure" and self._current_figure is not None:
            self.figures.append(self._current_figure)
            self._current_figure = None

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.titles.append(data)
        elif self._in_style:
            self.styles.append(data)
        elif self._in_figcaption:
            self._figcaption_parts.append(data)


def _inspect(html_text: str) -> _PageInspector:
    parser = _PageInspector()
    parser.feed(html_text)
    parser.close()
    return parser


def _review_data(kind: WindowKind = WindowKind.PERIOD) -> ReviewData:
    start = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    end = start + timedelta(days=7)
    window = ReviewWindow(
        kind=kind,
        id=f"win-{kind.value}",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=start,
        end=end,
        previous_id=None,
    )
    facts = [
        Fact(
            id="listing.issues_opened",
            section="activity",
            value=9,
            unit="issues",
            n=None,
            source="listing",
            query="repos/{repo}/issues?state=all",
            definition="Issues opened in the window.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="listing.issues_closed",
            section="activity",
            value={"completed": 3, "not_planned": 1},
            unit="issues",
            n=4,
            source="listing",
            query="repos/{repo}/issues?state=all",
            definition="Issues closed in the window.",
            read_at=end,
            status=FactStatus.OK,
        ),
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
        ),
    ]
    return ReviewData(
        repo="example/project",
        window=window,
        facts=facts,
        disagreements=[],
        collection=Collection(reads={"listing": 1}, seconds=0.5),
    )


@pytest.mark.parametrize("kind", [WindowKind.VERSION, WindowKind.WEEK, WindowKind.PERIOD])
def test_page_holds_one_viewport_meta_and_hummingbird_vue_assets(kind: WindowKind) -> None:
    """Every window kind renders one viewport meta, relative Hummingbird/Vue/OpenUI assets, and escaped title."""
    pytest.importorskip("vl_convert")
    data = _review_data(kind)

    html_text = render_review_page(data, title="Review < v2")
    doc = _inspect(html_text)

    assert len(doc.viewport_metas) == 1
    styles_text = "".join(doc.styles)
    assert "padding-inline:" in styles_text
    assert UI_CSS_REL_PATH in html_text
    assert "<title>Review &lt; v2</title>" in html_text
    assert doc.scripts == 4
    assert any(CHART_JS_REL_PATH in src for src in doc.script_srcs)
    assert any(UI_JS_REL_PATH in src for src in doc.script_srcs)
    assert all(not _ABS_URL_RE.search(url) for url in doc.url_attrs)
    fact_figs = [fig for fig in doc.figures if fig.fact_id is not None]
    assert len(fact_figs) == 2
    for fig in fact_figs:
        assert fig.details == 1
        assert "n=" in fig.figcaption
        assert data.window.id not in fig.figcaption


def test_fact_with_no_sample_size_gets_no_figure() -> None:
    """A fact with `n=None` stays in its section summary table and gets no caption, SVG, or table view."""
    pytest.importorskip("vl_convert")
    data = _review_data(WindowKind.PERIOD)

    figures = page_figures(data)
    html_text = render_review_page(data)
    doc = _inspect(html_text)

    assert [f.fact_id for f in figures] == ["listing.issues_closed", "git.commit_types"]
    assert all(fig.fact_id != "listing.issues_opened" for fig in doc.figures)
    assert "listing.issues_opened" in html_text


def test_table_figure_holds_no_svg() -> None:
    """A figure with `n < 5` renders as a `<details>` table view with zero `<svg>` elements."""
    pytest.importorskip("vl_convert")
    data = _review_data(WindowKind.PERIOD)

    html_text = render_review_page(data)
    doc = _inspect(html_text)

    table_figs = [fig for fig in doc.figures if fig.fact_id == "listing.issues_closed"]
    assert len(table_figs) == 1
    assert table_figs[0].svgs == 0
    assert table_figs[0].details == 1


def test_template_has_no_hex_color_literal_and_seven_day_page_fits_budget() -> None:
    """The review Jinja2 template holds no hex color literals and a 7-day page is <= 1,200,000 bytes."""
    pytest.importorskip("vl_convert")
    template_text = _TEMPLATE_PATH.read_text(encoding="utf-8")
    assert _HEX_COLOR_RE.findall(template_text) == []

    data = _review_data(WindowKind.PERIOD)
    html_text = render_review_page(data)
    assert len(html_text.encode("utf-8")) <= 1_200_000


def test_page_renders_wide_time_series_nested_mappings_and_non_ok_facts() -> None:
    """Time-series, nested mappings, scalar facts, and skipped facts render cleanly."""
    pytest.importorskip("vl_convert")
    start = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    end = start + timedelta(days=7)
    window = ReviewWindow(
        kind=WindowKind.PERIOD,
        id="win-rich",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=start,
        end=end,
        previous_id=None,
    )
    data = ReviewData(
        repo="example/project",
        window=window,
        facts=[
            Fact(
                id="git.commits",
                section="changes",
                value=12,
                unit="commits",
                n=12,
                source="git",
                query="git log",
                definition="Total commits.",
                read_at=end,
                status=FactStatus.OK,
            ),
            Fact(
                id="git.net_change",
                section="changes",
                value={"all": {"files": 4, "added": 10}, "note": "ok"},
                unit="lines",
                n=6,
                source="git",
                query="git diff",
                definition="Net change.",
                read_at=end,
                status=FactStatus.OK,
            ),
            Fact(
                id="prometheus.latency_series",
                section="service",
                value=[
                    {"time": "2026-11-01T00:00:00Z", "value": 1.2, "label": "t1"},
                    {"metric": {"row": "stage"}, "value": 0.9, "time": "2026-11-02T00:00:00Z"},
                    {"label": "t3", "time": "2026-11-03T00:00:00Z", "count": 5},
                    {"label": "t4", "time": "2026-11-04T00:00:00Z", "value": 1.0},
                    {"label": "t5", "time": "2026-11-05T00:00:00Z", "value": 1.1},
                ],
                unit="s",
                n=5,
                source="prometheus",
                query="up",
                definition="Latency trend.",
                read_at=end,
                status=FactStatus.OK,
            ),
            Fact(
                id="listing.merged_titles",
                section="activity",
                value=["feat: a", "fix: b"],
                unit="pull requests",
                n=2,
                source="listing",
                query="pulls",
                definition="Merged titles.",
                read_at=end,
                status=FactStatus.OK,
            ),
            Fact(
                id="loki.errors",
                section="service",
                value=None,
                unit="logs",
                n=None,
                source="loki",
                query="errors",
                definition="Error logs.",
                read_at=end,
                status=FactStatus.SKIPPED,
                reason="loki.url is unset",
            ),
        ],
        disagreements=[
            Disagreement(
                id="d1",
                left="a",
                right="b",
                left_value=10.0,
                right_value=5.0,
                difference=0.5,
                tolerance=0.1,
                definition="Agreement check.",
            )
        ],
        collection=Collection(reads={}, seconds=0.1),
    )

    html_text = render_review_page(data)
    doc = _inspect(html_text)

    assert "loki.url is unset" in html_text
    assert 'data-wide="true"' in html_text
    wide_figs = [fig for fig in doc.figures if fig.fact_id == "prometheus.latency_series"]
    assert len(wide_figs) == 1
    assert wide_figs[0].canvases == 1
