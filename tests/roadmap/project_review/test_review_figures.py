"""Vega-Lite spec building, axis validation, and SVG rendering for project review figures (#4720)."""

from __future__ import annotations

import json
import re
import xml.parsers.expat
from datetime import UTC, datetime
from typing import Any

import pytest

from devops_cli.design.charts import vega_config
from devops_cli.roadmap.project_review.data import ReviewWindow, WindowKind
from devops_cli.roadmap.project_review.figures import (
    VEGA_LITE_V6_SCHEMA,
    FigureKind,
    ReviewFigure,
    figure_kind,
    figure_spec,
    render_spec,
    spec_problems,
    svg_markup,
)

_HEX_COLOR_RE = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b")

_WINDOW = ReviewWindow(
    kind=WindowKind.PERIOD,
    id="last-7d",
    base_sha="a" * 40,
    head_sha="b" * 40,
    start=datetime(2026, 11, 1, 0, 0, tzinfo=UTC),
    end=datetime(2026, 11, 8, 0, 0, tzinfo=UTC),
    previous_id=None,
)


def _figure(
    *,
    fact_id: str = "listing.pulls_merged",
    n: int = 12,
    chart_type: str = "bar",
    rows: tuple[dict[str, Any], ...] = (
        {"label": "merged", "value": 12, "entity": "github"},
        {"label": "queued", "value": 5, "entity": "roadmap-service"},
    ),
) -> ReviewFigure:
    return ReviewFigure(
        fact_id=fact_id,
        section="activity",
        title="Merged pull requests",
        caption=f"Merged pull requests (n={n}, {_WINDOW.id}).",
        n=n,
        window=_WINDOW,
        unit="pull requests",
        rows=rows,
        chart_type=chart_type,
    )


def test_figure_spec_holds_the_fact_data_and_no_color() -> None:
    """`figure_spec` emits a Vega-Lite v6 spec at 360 px with fact data, no config, and no hex."""
    fig = _figure(fact_id="listing.pulls_merged", n=12)

    spec = figure_spec(fig, width=360, roles={"github": "cat.2", "roadmap-service": "cat.1"})

    assert spec is not None
    assert spec["$schema"] == VEGA_LITE_V6_SCHEMA
    assert spec["width"] == 360
    assert spec["data"]["values"] == list(fig.rows)
    assert "config" not in spec
    color_scale = spec["encoding"]["color"]["scale"]
    assert color_scale["domain"] == ["roadmap-service", "github"]
    assert "range" not in color_scale
    assert _HEX_COLOR_RE.findall(json.dumps(spec)) == []


@pytest.mark.parametrize(
    ("n", "expected"),
    [
        (201, FigureKind.HISTOGRAM),
        (200, FigureKind.STRIP),
        (5, FigureKind.STRIP),
        (4, FigureKind.TABLE),
    ],
)
def test_figure_kind_thresholds(n: int, expected: FigureKind) -> None:
    """`figure_kind` maps sample counts at 201, 200, 5, and 4 to histogram, strip, and table."""
    assert figure_kind(n) is expected


def test_table_figure_returns_no_spec_and_keeps_rows() -> None:
    """A figure with fewer than 5 samples is a table view and produces no Vega-Lite spec."""
    fig = _figure(n=4)

    assert figure_kind(fig.n) is FigureKind.TABLE
    assert figure_spec(fig) is None
    assert len(fig.rows) == 2


@pytest.mark.parametrize(
    ("chart_type", "expected_width"),
    [
        ("bar", 360),
        ("time-series", 720),
        ("scatter", 720),
        ("burn-rate", 720),
    ],
)
def test_figure_width_by_chart_type(chart_type: str, expected_width: int) -> None:
    """Narrow charts default to 360 px while time-series, scatter, and burn-rate use 720 px."""
    fig = _figure(n=12, chart_type=chart_type)

    spec = figure_spec(fig)

    assert spec is not None
    assert spec["width"] == expected_width


def test_spec_problems_refuses_zero_false_bar_and_unitless_axis() -> None:
    """`spec_problems` flags bar/area with `scale.zero` false and unitless quantitative axes."""
    bad_bar: dict[str, Any] = {
        "mark": "bar",
        "encoding": {
            "x": {"field": "label", "type": "nominal"},
            "y": {
                "field": "value",
                "type": "quantitative",
                "title": "Latency",
                "scale": {"zero": False},
            },
        },
    }

    problems = spec_problems(bad_bar)

    assert any("bar" in item and "zero" in item for item in problems)
    assert any("Latency" in item for item in problems)


class _SvgAccumulator:
    def __init__(self) -> None:
        self.root_attrs: dict[str, str] = {}
        self.collected: dict[str, list[str]] = {"title": [], "desc": [], "text": []}
        self.images = 0
        self.stack: list[str] = []
        self.buf: list[str] = []

    def start(self, name: str, attrs: dict[str, str]) -> None:
        local = name.rsplit(":", 1)[-1].rsplit("}", 1)[-1]
        if not self.root_attrs and local == "svg":
            self.root_attrs.update(attrs)
        if local == "image":
            self.images += 1
        self.stack.append(local)
        if local in self.collected:
            self.buf.clear()

    def end(self, name: str) -> None:
        local = name.rsplit(":", 1)[-1].rsplit("}", 1)[-1]
        if self.stack:
            self.stack.pop()
        if local in self.collected:
            self.collected[local].append("".join(self.buf))

    def char(self, data: str) -> None:
        if self.stack and self.stack[-1] in self.collected:
            self.buf.append(data)


def _parse_svg(svg_text: str) -> tuple[dict[str, str], list[str], list[str], list[str], int]:
    acc = _SvgAccumulator()
    parser = xml.parsers.expat.ParserCreate()
    parser.StartElementHandler = acc.start
    parser.EndElementHandler = acc.end
    parser.CharacterDataHandler = acc.char
    parser.Parse(svg_text, True)
    return (
        acc.root_attrs,
        acc.collected["title"],
        acc.collected["desc"],
        acc.collected["text"],
        acc.images,
    )


def test_render_spec_and_svg_markup_keep_text_and_accessible_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`render_spec` merges `vega_config(mode)` and `svg_markup` renders accessible `<text>` SVG."""
    vl_convert = pytest.importorskip("vl_convert")
    fig = _figure(n=12, chart_type="bar")
    spec = figure_spec(fig, roles={"roadmap-service": "cat.1", "github": "cat.2"})
    assert spec is not None

    light_spec = render_spec(spec, mode="light")
    dark_spec = render_spec(spec, mode="dark")
    assert "config" not in spec
    assert light_spec["config"] == vega_config("light")
    assert dark_spec["config"] == vega_config("dark")

    seen: list[dict[str, Any]] = []
    real_to_svg = vl_convert.vegalite_to_svg

    def spy_to_svg(payload: dict[str, Any], *args: Any, **kwargs: Any) -> str:
        seen.append(payload)
        return str(real_to_svg(payload, *args, **kwargs))

    monkeypatch.setattr(vl_convert, "vegalite_to_svg", spy_to_svg)

    markup = svg_markup(
        spec,
        mode="light",
        title="Merged pull requests",
        description="12 pull requests merged in the 7-day window.",
    )

    assert len(seen) == 1
    assert seen[0]["config"] == vega_config("light")
    root_attrs, titles, descs, texts, images = _parse_svg(markup)
    assert root_attrs.get("role") == "img"
    assert titles == ["Merged pull requests"]
    assert descs == ["12 pull requests merged in the 7-day window."]
    assert any(text == "Merged pull requests" for text in texts)
    assert images == 0
    assert float(root_attrs["width"]) <= 360.0


def test_figure_spec_covers_histogram_strip_and_unknown_role() -> None:
    """Histogram, strip, and unknown entity roles produce valid specs with zero `spec_problems`."""
    hist = _figure(n=201, chart_type="auto")
    strip = _figure(n=10, chart_type="auto")

    hist_spec = figure_spec(hist, roles={"custom": "cat.9", "roadmap-service": "cat.1"})
    strip_spec = figure_spec(strip)

    assert hist_spec is not None
    assert hist_spec["mark"] == "bar"
    assert hist_spec["encoding"]["color"]["scale"]["domain"] == ["roadmap-service", "custom"]
    assert strip_spec is not None
    assert strip_spec["mark"] == "tick"
    assert spec_problems(hist_spec) == []
    assert spec_problems(strip_spec) == []


def test_spec_problems_checks_composite_specs_and_axis_dicts() -> None:
    """`spec_problems` inspects layered/nested specs, dict marks, and `axis.title` strings."""
    composite: dict[str, Any] = {
        "layer": [
            {
                "mark": {"type": "area"},
                "encoding": {
                    "x": {"field": "x:Q", "axis": {"title": "Duration"}},
                    "y": {"field": "y", "type": "quantitative", "scale": {"zero": False}},
                },
            },
            {"spec": {"mark": "point", "encoding": {"x": "invalid"}}},
        ]
    }

    problems = spec_problems(composite)

    assert any("area" in item and "zero" in item for item in problems)
    assert any("Duration" in item for item in problems)
    assert any("no title with a unit" in item for item in problems)
    assert spec_problems({"mark": "point"}) == []
