"""Vega-Lite v6 spec builder, axis validator, and SVG renderer for project review figures (#4720)."""

from __future__ import annotations

import copy
import html
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final

from devops_cli.design import ThemeMode
from devops_cli.design.charts import vega_config
from devops_cli.roadmap.project_review.catalog import COLOR_ROLES
from devops_cli.roadmap.project_review.data import ReviewWindow

VEGA_LITE_V6_SCHEMA: Final[str] = "https://vega.github.io/schema/vega-lite/v6.json"
NARROW_WIDTH: Final[int] = 360
WIDE_WIDTH: Final[int] = 720
DEFAULT_HEIGHT: Final[int] = 220
HISTOGRAM_MIN_N: Final[int] = 201
STRIP_MIN_N: Final[int] = 5
WIDE_CHART_TYPES: Final[frozenset[str]] = frozenset(
    {"time-series", "scatter", "burn-rate", "dot_interval"}
)
_NO_RESULT_VERDICTS: Final[frozenset[str]] = frozenset(
    {"too few", "check the measure", "expired", "measure changed"}
)

_ZERO_REQUIRED_MARKS: Final[frozenset[str]] = frozenset({"bar", "area"})
_COMPOSITE_KEYS: Final[tuple[str, ...]] = ("layer", "hconcat", "vconcat", "concat")
_UNIT_IN_PARENS_RE: Final[re.Pattern[str]] = re.compile(r"\([^()]+\)")
_SVG_OPEN_RE: Final[re.Pattern[str]] = re.compile(r"<svg\b([^>]*)>")


class FigureKind(StrEnum):
    """Display kind chosen from a fact's sample count."""

    HISTOGRAM = "histogram"
    STRIP = "strip"
    TABLE = "table"


@dataclass(frozen=True)
class ReviewFigure:
    """One review figure with a recorded sample count `n` and tabular rows."""

    fact_id: str
    section: str
    title: str
    caption: str
    n: int
    window: ReviewWindow
    unit: str
    rows: tuple[dict[str, Any], ...]
    chart_type: str = "auto"


def figure_kind(n: int) -> FigureKind:
    """Return `histogram` above 200, `strip` for 5..200, and `table` below 5."""
    if n >= HISTOGRAM_MIN_N:
        return FigureKind.HISTOGRAM
    if n >= STRIP_MIN_N:
        return FigureKind.STRIP
    return FigureKind.TABLE


def _role_rank(role: str) -> tuple[int, str]:
    try:
        return (COLOR_ROLES.index(role), role)
    except ValueError:
        return (len(COLOR_ROLES), role)


def _figure_width(figure: ReviewFigure, width: int | None) -> int:
    if width is not None:
        return width
    return WIDE_WIDTH if figure.chart_type in WIDE_CHART_TYPES else NARROW_WIDTH


def _axis_unit(unit: str) -> str:
    return unit.strip() or "items"


def _build_mark_and_encoding(
    figure: ReviewFigure,
    kind: FigureKind,
) -> tuple[str, dict[str, Any]]:
    unit = _axis_unit(figure.unit)
    if figure.chart_type in {"time-series", "burn-rate"}:
        has_time = bool(figure.rows and "time" in figure.rows[0])
        x_field = "time" if has_time else "label"
        x_type = "temporal" if has_time else "nominal"
        return "line", {
            "x": {
                "field": x_field,
                "type": x_type,
                "title": "Time (UTC)" if has_time else "Period",
            },
            "y": {
                "field": "value",
                "type": "quantitative",
                "title": f"Value ({unit})",
                "scale": {"zero": True},
            },
        }
    if figure.chart_type == "scatter":
        return "point", {
            "x": {"field": "x", "type": "quantitative", "title": f"X ({unit})"},
            "y": {"field": "value", "type": "quantitative", "title": f"Value ({unit})"},
        }
    if figure.chart_type == "bar":
        return "bar", {
            "x": {"field": "label", "type": "nominal", "title": "Category"},
            "y": {
                "field": "value",
                "type": "quantitative",
                "title": f"Value ({unit})",
                "scale": {"zero": True},
            },
        }
    if kind is FigureKind.HISTOGRAM:
        return "bar", {
            "x": {
                "field": "value",
                "type": "quantitative",
                "bin": True,
                "title": f"Value ({unit})",
            },
            "y": {
                "aggregate": "count",
                "type": "quantitative",
                "title": "Count (samples)",
                "scale": {"zero": True},
            },
        }
    return "tick", {
        "x": {"field": "value", "type": "quantitative", "title": f"Value ({unit})"},
        "y": {"field": "label", "type": "nominal", "title": "Item"},
    }


def has_no_result(verdict: str) -> bool:
    """Tell if an effect has no result: its verdict names a reading that is missing or not usable.
    A usage error that is gone (`removed`) or still seen is a result with no interval."""
    return verdict in _NO_RESULT_VERDICTS or verdict.startswith("pending")


def dot_interval_rows(rows: tuple[dict[str, Any], ...]) -> list[dict[str, Any]]:
    """The rows that get a point: each has a result, a value and a 95% interval. A verdict with no
    result (`has_no_result`), `removed` and `still seen` give no point."""
    plotted: list[dict[str, Any]] = []
    for row in rows:
        verdict = str(row.get("verdict", ""))
        if has_no_result(verdict) or verdict == "removed" or verdict.startswith("still seen"):
            continue
        val = row.get("value")
        low = row.get("ci_low")
        high = row.get("ci_high")
        if (
            isinstance(val, (int, float))
            and not isinstance(val, bool)
            and isinstance(low, (int, float))
            and not isinstance(low, bool)
            and isinstance(high, (int, float))
            and not isinstance(high, bool)
        ):
            plotted.append(dict(row))
    return plotted


def _dot_interval_spec(
    figure: ReviewFigure,
    *,
    width: int | None,
    roles: Mapping[str, str] | None,
) -> dict[str, Any] | None:
    """Build layered Vega-Lite v6 `dot_interval` spec (rule 95% CI + filled point) (#5219)."""
    values = dot_interval_rows(figure.rows)
    if not values:
        return None
    unit = _axis_unit(figure.unit)
    point_encoding: dict[str, Any] = {
        "x": {"field": "value", "type": "quantitative", "title": f"Value ({unit})"},
        "y": {"field": "label", "type": "nominal", "title": "Item"},
    }
    if roles:
        domain = [
            entity for entity, _role in sorted(roles.items(), key=lambda item: _role_rank(item[1]))
        ]
        point_encoding["color"] = {
            "field": "entity",
            "type": "nominal",
            "scale": {"domain": domain},
        }
    rule_encoding: dict[str, Any] = {
        "x": {"field": "ci_low", "type": "quantitative", "title": f"Value ({unit})"},
        "x2": {"field": "ci_high"},
        "y": {"field": "label", "type": "nominal", "title": "Item"},
    }
    return {
        "$schema": VEGA_LITE_V6_SCHEMA,
        "title": figure.title,
        "width": _figure_width(figure, width),
        "height": DEFAULT_HEIGHT,
        "autosize": {"type": "fit", "contains": "padding"},
        "data": {"values": values},
        "layer": [
            {"mark": {"type": "rule"}, "encoding": rule_encoding},
            {"mark": {"type": "point", "filled": True, "size": 64}, "encoding": point_encoding},
        ],
    }


def figure_spec(
    figure: ReviewFigure,
    *,
    width: int | None = None,
    roles: Mapping[str, str] | None = None,
) -> dict[str, Any] | None:
    """Build the config-free Vega-Lite v6 spec for `figure`, or `None` for a table figure."""
    kind = figure_kind(figure.n)
    if figure.chart_type == "dot_interval":
        return _dot_interval_spec(figure, width=width, roles=roles)
    if kind is FigureKind.TABLE:
        return None
    mark, encoding = _build_mark_and_encoding(figure, kind)
    if roles:
        domain = [
            entity for entity, _role in sorted(roles.items(), key=lambda item: _role_rank(item[1]))
        ]
        encoding["color"] = {"field": "entity", "type": "nominal", "scale": {"domain": domain}}
    return {
        "$schema": VEGA_LITE_V6_SCHEMA,
        "title": figure.title,
        "width": _figure_width(figure, width),
        "height": DEFAULT_HEIGHT,
        "autosize": {"type": "fit", "contains": "padding"},
        "data": {"values": [dict(row) for row in figure.rows]},
        "mark": mark,
        "encoding": encoding,
    }


def render_spec(spec: Mapping[str, Any], *, mode: ThemeMode) -> dict[str, Any]:
    """Return a copy of `spec` with `vega_config(mode)` applied at render time."""
    rendered = copy.deepcopy(dict(spec))
    rendered["config"] = vega_config(mode)
    return rendered


def _unit_specs(spec: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    units: list[Mapping[str, Any]] = []
    if "mark" in spec or "encoding" in spec:
        units.append(spec)
    nested = spec.get("spec")
    if isinstance(nested, Mapping):
        units.extend(_unit_specs(nested))
    for key in _COMPOSITE_KEYS:
        children = spec.get(key)
        if isinstance(children, list):
            for child in children:
                if isinstance(child, Mapping):
                    units.extend(_unit_specs(child))
    return units


def _mark_name(mark: Any) -> str | None:
    if isinstance(mark, str):
        return mark
    if isinstance(mark, Mapping):
        kind = mark.get("type")
        return str(kind) if kind is not None else None
    return None


def _is_quantitative(channel_def: Mapping[str, Any]) -> bool:
    if channel_def.get("type") == "quantitative":
        return True
    field = channel_def.get("field")
    return isinstance(field, str) and field.endswith(":Q")


def _axis_title(channel_def: Mapping[str, Any]) -> str | None:
    title = channel_def.get("title")
    if isinstance(title, str):
        return title
    axis = channel_def.get("axis")
    if isinstance(axis, Mapping):
        axis_title = axis.get("title")
        if isinstance(axis_title, str):
            return axis_title
    return None


def spec_problems(spec: Mapping[str, Any]) -> list[str]:
    """Return axis and baseline violations found in `spec`."""
    problems: list[str] = []
    for unit in _unit_specs(spec):
        mark = _mark_name(unit.get("mark"))
        encoding = unit.get("encoding")
        if not isinstance(encoding, Mapping):
            continue
        for channel in ("x", "y"):
            channel_def = encoding.get(channel)
            if not isinstance(channel_def, Mapping):
                continue
            scale = channel_def.get("scale")
            if (
                mark in _ZERO_REQUIRED_MARKS
                and isinstance(scale, Mapping)
                and scale.get("zero") is False
            ):
                problems.append(f"mark {mark!r} sets scale.zero=False on {channel}")
            if _is_quantitative(channel_def) and channel_def.get("axis") is not False:
                title = _axis_title(channel_def)
                if title is None or not title.strip():
                    problems.append(f"quantitative {channel} axis has no title with a unit")
                elif not _UNIT_IN_PARENS_RE.search(title):
                    problems.append(
                        f"quantitative {channel} axis title {title!r} has no unit in parentheses"
                    )
    return problems


def svg_markup(
    spec: Mapping[str, Any],
    *,
    mode: ThemeMode,
    title: str,
    description: str,
) -> str:
    """Render `spec` via `vl_convert.vegalite_to_svg` with `role='img'`, `<title>`, and `<desc>`."""
    import vl_convert

    rendered = vl_convert.vegalite_to_svg(render_spec(spec, mode=mode))
    escaped_title = html.escape(title, quote=False)
    escaped_desc = html.escape(description, quote=False)
    accessible = f"<title>{escaped_title}</title><desc>{escaped_desc}</desc>"

    def _annotate(match: re.Match[str]) -> str:
        attrs = match.group(1)
        role_attr = "" if "role=" in attrs else ' role="img"'
        return f"<svg{attrs}{role_attr}>{accessible}"

    return _SVG_OPEN_RE.sub(_annotate, rendered, count=1)
