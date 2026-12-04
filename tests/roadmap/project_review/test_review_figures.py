"""Vega-Lite spec building, axis validation, and SVG rendering for project review figures (#4720)."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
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
    root = ET.fromstring(markup)
    assert root.attrib.get("role") == "img"
    titles = root.findall("{http://www.w3.org/2000/svg}title")
    descs = root.findall("{http://www.w3.org/2000/svg}desc")
    texts = root.findall(".//{http://www.w3.org/2000/svg}text")
    images = root.findall(".//{http://www.w3.org/2000/svg}image")
    assert len(titles) == 1
    assert titles[0].text == "Merged pull requests"
    assert len(descs) == 1
    assert descs[0].text == "12 pull requests merged in the 7-day window."
    assert any(t.text == "Merged pull requests" for t in texts)
    assert images == []
    assert float(root.attrib["width"]) <= 360.0
