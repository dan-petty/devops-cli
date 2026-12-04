"""Token-driven Altair / Vega-Lite configuration, SRE charts, and SVG pair rendering (#4758).

Implements C4–C12 from `docs/DESIGN.md` using `devops_cli.design.tokens`, `SERIES_DASHES`, and
`REFERENCE_DASH`. Kept separate from `devops_cli.design.__init__` so the base package imports
without the optional `report` extra (`altair` and `vl-convert-python`).
"""

from __future__ import annotations

import copy
import importlib.util
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Final, Literal, cast

if TYPE_CHECKING:
    import altair as alt

from devops_cli.design import REFERENCE_DASH, SERIES_DASHES, ThemeMode, tokens
from devops_cli.exceptions.validation import ValidationError


def _altair() -> Any:
    import altair as alt

    return alt


def _vl_convert() -> Any:
    import vl_convert

    return vl_convert


GOLDEN_SIGNAL_ORDER: Final[tuple[str, ...]] = ("latency", "traffic", "errors", "saturation")

_HALO_STROKE_WIDTH: Final[int] = 3
_PX_PER_REM: Final[float] = 16.0
_MIN_FONT_SIZE: Final[float] = 12.0
_P95_MIN_N: Final[int] = 20
_P99_MIN_N: Final[int] = 100
_LOW_SAMPLE_N: Final[int] = 30
_WINDOW_THRESHOLDS: Final[dict[int, tuple[float, float]]] = {
    28: (13.44, 5.6),
    30: (14.4, 6.0),
}


def _token_px(value: str | int | float) -> float:
    """Convert a rem or px CSS token value into a Vega-Lite numeric px size."""
    if isinstance(value, (int, float)):
        return float(value)
    if value.endswith("rem"):
        return float(value[:-3]) * _PX_PER_REM
    if value.endswith("px"):
        return float(value[:-2])
    raise ValidationError(f"Unsupported length token: {value!r}")


def _color_str(mode_tokens: Mapping[str, str | int | float], key: str) -> str:
    return str(mode_tokens[key])


def vega_config(mode: ThemeMode = "light") -> dict[str, Any]:
    """Build a Vega-Lite config object solely from `tokens(mode)` with no literals."""
    t = tokens(mode)
    tick_size = max(_token_px(t["chart-font-size-tick"]), _MIN_FONT_SIZE)
    label_size = max(_token_px(t["chart-font-size-label"]), _MIN_FONT_SIZE)
    title_size = max(_token_px(t["chart-font-size-title"]), _MIN_FONT_SIZE)
    stroke_data = _token_px(t["chart-stroke-data"])
    stroke_grid = _token_px(t["chart-stroke-grid"])
    stroke_ref = _token_px(t["chart-stroke-reference"])

    bg = _color_str(t, "color-bg")
    fg = _color_str(t, "color-fg")
    fg_muted = _color_str(t, "color-fg-muted")
    border = _color_str(t, "color-border")
    border_strong = _color_str(t, "color-border-strong")
    accent = _color_str(t, "color-accent")
    seq_ramp = [_color_str(t, f"color-data-seq-{i}") for i in range(1, 10)]
    div_ramp = [_color_str(t, f"color-data-div-{i}") for i in range(1, 10)]
    cat_ramp = [_color_str(t, f"color-data-cat-{i}") for i in range(1, 4)]

    return {
        "background": bg,
        "font": str(t["font-family-sans"]),
        "fontSize": tick_size,
        "view": {"stroke": None},
        "title": {
            "anchor": "start",
            "color": fg,
            "fontSize": title_size,
            "fontWeight": int(t["font-weight-semibold"]),
            "subtitleColor": fg_muted,
            "subtitleFontSize": label_size,
        },
        "axis": {
            "domain": True,
            "domainColor": border_strong,
            "domainWidth": stroke_grid,
            "grid": True,
            "gridColor": border,
            "gridWidth": stroke_grid,
            "labelColor": fg_muted,
            "labelFontSize": tick_size,
            "tickColor": border_strong,
            "ticks": True,
            "titleColor": fg,
            "titleFontSize": tick_size,
            "titleFontWeight": int(t["font-weight-semibold"]),
        },
        "axisX": {"grid": False},
        "axisY": {"grid": True, "tickCount": 4},
        "legend": {
            "labelColor": fg,
            "labelFontSize": tick_size,
            "titleColor": fg,
            "titleFontSize": label_size,
        },
        "mark": {"color": fg},
        "bar": {"fill": cat_ramp[0]},
        "line": {"color": accent, "strokeWidth": stroke_data},
        "rule": {
            "color": border_strong,
            "strokeWidth": stroke_ref,
            "strokeDash": list(REFERENCE_DASH),
        },
        "text": {"fill": fg, "fontSize": label_size},
        "area": {"opacity": float(t["chart-band-opacity"])},
        "range": {
            "category": cat_ramp,
            "ordinal": seq_ramp,
            "ramp": seq_ramp,
            "heatmap": seq_ramp,
            "diverging": div_ramp,
        },
    }


def register_themes() -> None:
    """Register `devops-light` and `devops-dark` Altair themes from `vega_config`."""
    alt = _altair()
    alt.theme.register("devops-light", enable=False)(
        lambda: alt.theme.ThemeConfig({"config": cast(Any, vega_config("light"))})
    )
    alt.theme.register("devops-dark", enable=False)(
        lambda: alt.theme.ThemeConfig({"config": cast(Any, vega_config("dark"))})
    )


if importlib.util.find_spec("altair") is not None:
    register_themes()


def _theme_hex_swap(from_mode: ThemeMode, to_mode: ThemeMode) -> dict[str, str]:
    src = tokens(from_mode)
    dst = tokens(to_mode)
    return {
        str(src[k]).lower(): str(dst[k])
        for k in src
        if k.startswith("color-") and isinstance(src[k], str) and str(src[k]).startswith("#")
    }


def _retheme_node(node: Any, swap: Mapping[str, str]) -> Any:
    if isinstance(node, dict):
        return {k: _retheme_node(v, swap) for k, v in node.items()}
    if isinstance(node, list):
        return [_retheme_node(item, swap) for item in node]
    if isinstance(node, str) and node.lower() in swap:
        return swap[node.lower()]
    return node


def render_svg_pair(chart: alt.TopLevelMixin) -> tuple[str, str]:
    """Render `(light_svg, dark_svg)` through `vl_convert.vegalite_to_svg` with embedded text."""
    vl_convert = _vl_convert()
    base_spec = chart.to_dict(validate=False)
    svgs: list[str] = []
    for mode in ("light", "dark"):
        target_mode: ThemeMode = mode
        spec = copy.deepcopy(base_spec)
        if target_mode != "light":
            spec = _retheme_node(spec, _theme_hex_swap("light", target_mode))
        spec["config"] = vega_config(target_mode)
        svgs.append(vl_convert.vegalite_to_svg(spec))
    return svgs[0], svgs[1]


def _chart_title(title: str, subtitle: str | None) -> alt.TitleParams | str:
    if subtitle:
        return cast("alt.TitleParams", _altair().TitleParams(text=title, subtitle=subtitle))
    return title


def _horizontal_threshold_layers(
    thresholds: Sequence[tuple[float, str]],
    *,
    mode: ThemeMode = "light",
    x_left: Any | None = None,
) -> list[alt.Chart]:
    """Build C8 reference rules with left-end direct labels and 3 px `color-bg` halo."""
    alt = _altair()
    t = tokens(mode)
    bg = _color_str(t, "color-bg")
    fg_muted = _color_str(t, "color-fg-muted")
    ref_width = _token_px(t["chart-stroke-reference"])
    rows: list[dict[str, Any]] = [{"value": val, "label": label} for val, label in thresholds]
    rule_layer = (
        alt.Chart(alt.InlineData(values=rows))
        .mark_rule(
            strokeDash=list(REFERENCE_DASH),
            strokeWidth=ref_width,
            color=_color_str(t, "color-border-strong"),
        )
        .encode(y="value:Q")
    )
    text_enc: dict[str, Any] = {
        "y": "value:Q",
        "text": "label:N",
        "x": alt.value(4),
    }
    label_layer = (
        alt.Chart(alt.InlineData(values=rows))
        .mark_text(
            align="left",
            baseline="bottom",
            dx=2,
            dy=-3,
            color=fg_muted,
            fill=fg_muted,
            stroke=bg,
            strokeWidth=_HALO_STROKE_WIDTH,
        )
        .encode(**text_enc)
    )
    return [rule_layer, label_layer]


def _layer(layers: Sequence[alt.Chart], title: str, subtitle: str | None) -> alt.LayerChart:
    return cast("alt.LayerChart", _altair().layer(*layers, title=_chart_title(title, subtitle)))


def burn_rate_chart(
    data: Sequence[Mapping[str, Any]],
    *,
    window_days: Literal[28, 30] = 30,
    title: str = "SLO burn rate",
    subtitle: str | None = None,
    mode: ThemeMode = "light",
) -> alt.LayerChart:
    """Build a C12 burn-rate chart pairing 1h and 6h series with window page lines and 1x pace."""
    alt = _altair()
    if window_days not in _WINDOW_THRESHOLDS:
        raise ValidationError(f"Unsupported SLO window: {window_days}")
    page_1h, page_6h = _WINDOW_THRESHOLDS[window_days]
    t = tokens(mode)
    stroke_data = _token_px(t["chart-stroke-data"])
    rows: list[dict[str, Any]] = [dict(r) for r in data]
    cat_colors = [
        _color_str(t, "color-data-cat-1"),
        _color_str(t, "color-data-cat-2"),
    ]
    series_1h = (
        alt.Chart(alt.InlineData(values=[r for r in rows if r.get("window") == "1h"]))
        .mark_line(strokeDash=list(SERIES_DASHES[0]), strokeWidth=stroke_data, color=cat_colors[0])
        .encode(
            x=alt.X("time:T", title=None),
            y=alt.Y("burn_rate:Q", title="Burn rate (x)", scale=alt.Scale(domainMin=0)),
            color=alt.Color(
                "window:N",
                scale=alt.Scale(domain=["1h", "6h"], range=cat_colors),
                legend=alt.Legend(title="Window"),
            ),
        )
    )
    series_6h = (
        alt.Chart(alt.InlineData(values=[r for r in rows if r.get("window") == "6h"]))
        .mark_line(strokeDash=list(SERIES_DASHES[1]), strokeWidth=stroke_data, color=cat_colors[1])
        .encode(
            x=alt.X("time:T", title=None),
            y=alt.Y("burn_rate:Q", title="Burn rate (x)", scale=alt.Scale(domainMin=0)),
            color=alt.Color(
                "window:N",
                scale=alt.Scale(domain=["1h", "6h"], range=cat_colors),
                legend=alt.Legend(title="Window"),
            ),
        )
    )
    thresholds = (
        (page_1h, f"1 h page ({page_1h:g}x)"),
        (page_6h, f"6 h page ({page_6h:g}x)"),
        (1.0, "1x pace"),
    )
    layers = [
        series_1h,
        series_6h,
        *_horizontal_threshold_layers(thresholds, mode=mode),
    ]
    return _layer(layers, title, subtitle)


def error_budget_chart(
    data: Sequence[Mapping[str, Any]],
    *,
    title: str = "Error budget remaining",
    subtitle: str | None = None,
    mode: ThemeMode = "light",
) -> alt.LayerChart:
    """Build a C12 error-budget chart from 100 % to 0 % with an even-burn dashed line."""
    alt = _altair()
    t = tokens(mode)
    rows: list[dict[str, Any]] = [dict(r) for r in data]
    accent = _color_str(t, "color-accent")
    fg_muted = _color_str(t, "color-fg-muted")
    bg = _color_str(t, "color-bg")
    series = (
        alt.Chart(alt.InlineData(values=rows))
        .mark_line(
            strokeDash=list(SERIES_DASHES[0]),
            strokeWidth=_token_px(t["chart-stroke-highlight"]),
            color=accent,
        )
        .encode(
            x=alt.X("time:T", title=None),
            y=alt.Y(
                "budget_left:Q", title="Error budget left (%)", scale=alt.Scale(domain=[0, 100])
            ),
        )
    )
    first_time = rows[0]["time"] if rows else ""
    last_time = rows[-1]["time"] if rows else ""
    even_rows: list[dict[str, Any]] = [
        {"time": first_time, "even_burn": 100.0},
        {"time": last_time, "even_burn": 0.0},
    ]
    even_line = (
        alt.Chart(alt.InlineData(values=even_rows))
        .mark_line(
            strokeDash=list(REFERENCE_DASH),
            strokeWidth=_token_px(t["chart-stroke-reference"]),
            color=_color_str(t, "color-border-strong"),
        )
        .encode(
            x=alt.X("time:T", title=None),
            y=alt.Y("even_burn:Q", title="Error budget left (%)", scale=alt.Scale(domain=[0, 100])),
        )
    )
    even_label = (
        alt.Chart(alt.InlineData(values=[{"value": 100.0, "label": "even burn"}]))
        .mark_text(
            align="left",
            baseline="top",
            dx=2,
            dy=4,
            color=fg_muted,
            fill=fg_muted,
            stroke=bg,
            strokeWidth=_HALO_STROKE_WIDTH,
        )
        .encode(x=alt.value(4), y=alt.Y("value:Q"))
    )
    return _layer([series, even_line, even_label], title, subtitle)


def latency_chart(
    data: Sequence[Mapping[str, Any]],
    *,
    n: int,
    title: str = "Latency of successful requests",
    subtitle: str | None = None,
    mode: ThemeMode = "light",
) -> alt.LayerChart:
    """Build C12 latency chart enforcing C9 sample-size suppression for p95 (<20) and p99 (<100)."""
    alt = _altair()
    t = tokens(mode)
    visible: list[tuple[str, str, tuple[int, ...]]] = [
        ("p50", _color_str(t, "color-data-seq-5"), SERIES_DASHES[0]),
    ]
    if n >= _P95_MIN_N:
        visible.append(("p95", _color_str(t, "color-data-seq-7"), SERIES_DASHES[1]))
    if n >= _P99_MIN_N:
        visible.append(("p99", _color_str(t, "color-data-seq-9"), SERIES_DASHES[2]))

    melted: list[dict[str, Any]] = [
        {"time": row["time"], "percentile": pct, "seconds": row[pct]}
        for row in data
        for pct, _col, _dash in visible
        if pct in row
    ]
    domain = [pct for pct, _c, _d in visible]
    palette = [col for _p, col, _d in visible]
    stroke_data = _token_px(t["chart-stroke-data"])
    layers = [
        alt.Chart(alt.InlineData(values=[r for r in melted if r["percentile"] == pct]))
        .mark_line(strokeDash=list(dash), strokeWidth=stroke_data, color=col)
        .encode(
            x=alt.X("time:T", title=None),
            y=alt.Y("seconds:Q", title="Latency (s)", scale=alt.Scale(domainMin=0)),
            color=alt.Color(
                "percentile:N",
                scale=alt.Scale(domain=domain, range=palette),
                legend=alt.Legend(title="Percentile"),
            ),
        )
        for pct, col, dash in visible
    ]
    if n < _P99_MIN_N or n < _LOW_SAMPLE_N:
        note = f"low sample (n={n})"
        fg_muted = _color_str(t, "color-fg-muted")
        layers.append(
            alt.Chart(alt.InlineData(values=[{"label": note}]))
            .mark_text(
                align="left",
                baseline="top",
                color=fg_muted,
                fill=fg_muted,
                stroke=_color_str(t, "color-bg"),
                strokeWidth=_HALO_STROKE_WIDTH,
            )
            .encode(x=alt.value(6), y=alt.value(6), text="label:N")
        )
    return _layer(layers, title, subtitle)


def traffic_chart(
    data: Sequence[Mapping[str, Any]],
    *,
    title: str = "Request traffic",
    subtitle: str | None = None,
    mode: ThemeMode = "light",
) -> alt.LayerChart:
    """Build C12 traffic golden-signal chart with `(reqps)` y axis starting at 0."""
    alt = _altair()
    t = tokens(mode)
    layer = (
        alt.Chart(alt.InlineData(values=[dict(r) for r in data]))
        .mark_line(
            strokeDash=list(SERIES_DASHES[0]),
            strokeWidth=_token_px(t["chart-stroke-data"]),
            color=_color_str(t, "color-data-cat-1"),
        )
        .encode(
            x=alt.X("time:T", title=None),
            y=alt.Y("reqps:Q", title="Traffic (reqps)", scale=alt.Scale(domainMin=0)),
        )
    )
    return _layer([layer], title, subtitle)


def errors_chart(
    data: Sequence[Mapping[str, Any]],
    *,
    slo_target: float,
    title: str = "Error ratio",
    subtitle: str | None = None,
    mode: ThemeMode = "light",
) -> alt.LayerChart:
    """Build C12 errors golden-signal chart with SLO target line and `(percentunit)` y axis."""
    alt = _altair()
    t = tokens(mode)
    line = (
        alt.Chart(alt.InlineData(values=[dict(r) for r in data]))
        .mark_line(
            strokeDash=list(SERIES_DASHES[0]),
            strokeWidth=_token_px(t["chart-stroke-data"]),
            color=_color_str(t, "color-data-cat-2"),
        )
        .encode(
            x=alt.X("time:T", title=None),
            y=alt.Y("error_ratio:Q", title="Errors (percentunit)", scale=alt.Scale(domainMin=0)),
        )
    )
    return _layer(
        [line, *_horizontal_threshold_layers([(slo_target, f"SLO ({slo_target:g})")], mode=mode)],
        title,
        subtitle,
    )


def saturation_chart(
    data: Sequence[Mapping[str, Any]],
    *,
    limit: float = 1.0,
    title: str = "Resource saturation",
    subtitle: str | None = None,
    mode: ThemeMode = "light",
) -> alt.LayerChart:
    """Build C12 saturation golden-signal chart with limit reference line and `(percentunit)` y axis."""
    alt = _altair()
    t = tokens(mode)
    line = (
        alt.Chart(alt.InlineData(values=[dict(r) for r in data]))
        .mark_line(
            strokeDash=list(SERIES_DASHES[0]),
            strokeWidth=_token_px(t["chart-stroke-data"]),
            color=_color_str(t, "color-data-cat-3"),
        )
        .encode(
            x=alt.X("time:T", title=None),
            y=alt.Y("saturation:Q", title="Saturation (percentunit)", scale=alt.Scale(domainMin=0)),
        )
    )
    return _layer(
        [line, *_horizontal_threshold_layers([(limit, f"Limit ({limit:g})")], mode=mode)],
        title,
        subtitle,
    )


def golden_signal_charts(
    *,
    latency_data: Sequence[Mapping[str, Any]],
    latency_n: int,
    traffic_data: Sequence[Mapping[str, Any]],
    errors_data: Sequence[Mapping[str, Any]],
    slo_target: float,
    saturation_data: Sequence[Mapping[str, Any]],
    saturation_limit: float = 1.0,
    mode: ThemeMode = "light",
) -> tuple[alt.LayerChart, alt.LayerChart, alt.LayerChart, alt.LayerChart]:
    """Return the four golden-signal charts in book order: latency, traffic, errors, saturation."""
    return (
        latency_chart(latency_data, n=latency_n, mode=mode),
        traffic_chart(traffic_data, mode=mode),
        errors_chart(errors_data, slo_target=slo_target, mode=mode),
        saturation_chart(saturation_data, limit=saturation_limit, mode=mode),
    )


def toil_chart(
    data: Sequence[Mapping[str, Any]],
    *,
    categories: tuple[str, str, str],
    title: str = "Weekly toil hours",
    subtitle: str | None = None,
    mode: ThemeMode = "light",
) -> alt.LayerChart:
    """Build a C12 stacked toil column chart for 3 categories plus `Other` with column totals."""
    alt = _altair()
    t = tokens(mode)
    ordered = [*categories, "Other"]
    palette = [
        _color_str(t, "color-data-cat-1"),
        _color_str(t, "color-data-cat-2"),
        _color_str(t, "color-data-cat-3"),
        _color_str(t, "color-data-neutral"),
    ]
    rows: list[dict[str, Any]] = [dict(r) for r in data if r.get("category") in ordered]
    week_order: list[str] = list(dict.fromkeys(str(r["week"]) for r in rows))
    totals_by_week: dict[str, float] = dict.fromkeys(week_order, 0.0)
    for row in rows:
        totals_by_week[str(row["week"])] += float(row["hours"])
    total_rows: list[dict[str, Any]] = [
        {"week": wk, "total": tot, "label": f"{tot:g}"} for wk, tot in totals_by_week.items()
    ]
    bars = (
        alt.Chart(alt.InlineData(values=rows))
        .mark_bar(stroke=_color_str(t, "color-bg"), strokeWidth=2)
        .encode(
            x=alt.X("week:N", title=None, sort=week_order),
            y=alt.Y("hours:Q", title="Toil (h)", scale=alt.Scale(domainMin=0)),
            color=alt.Color(
                "category:N",
                scale=alt.Scale(domain=ordered, range=palette),
                legend=alt.Legend(title="Category"),
            ),
            order=alt.Order("category:N"),
        )
    )
    fg = _color_str(t, "color-fg")
    labels = (
        alt.Chart(alt.InlineData(values=total_rows))
        .mark_text(dy=-6, baseline="bottom", color=fg, fill=fg)
        .encode(
            x=alt.X("week:N", sort=week_order),
            y=alt.Y("total:Q", scale=alt.Scale(domainMin=0)),
            text="label:N",
        )
    )
    return _layer([bars, labels], title, subtitle)


__all__ = [
    "GOLDEN_SIGNAL_ORDER",
    "burn_rate_chart",
    "error_budget_chart",
    "errors_chart",
    "golden_signal_charts",
    "latency_chart",
    "register_themes",
    "render_svg_pair",
    "saturation_chart",
    "toil_chart",
    "traffic_chart",
    "vega_config",
]
