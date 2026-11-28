"""Tests for token-driven Vega-Lite configuration, SRE charts, and SVG pairs (#4758)."""

from __future__ import annotations

import ast
import importlib
import importlib.abc
import re
import subprocess
import sys
import xml.parsers.expat
from collections.abc import Sequence
from typing import Any, cast

import pytest

from devops_cli.design import REFERENCE_DASH, SERIES_DASHES, ThemeMode, tokens
from tests.support.design_tokens import DESIGN_SPEC
from tests.support.markdown_tables import tables
from tests.support.paths import REPO_ROOT

_HEX_RE = re.compile(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b")
_RGB_RE = re.compile(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)")
_FONT_SIZE_RE = re.compile(r"font-size:\s*([0-9.]+)")


def _token_px(value: str | int | float) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if value.endswith("rem"):
        return float(value[:-3]) * 16.0
    if value.endswith("px"):
        return float(value[:-2])
    raise AssertionError(f"Unsupported length token: {value!r}")


def _normalize_hex(raw: str) -> str:
    body = raw.lstrip("#").lower()
    if len(body) == 3:
        body = "".join(ch * 2 for ch in body)
    return f"#{body}"


def _theme_hex_colors(mode: ThemeMode) -> set[str]:
    return {
        _normalize_hex(str(val))
        for key, val in tokens(mode).items()
        if key.startswith("color-") and isinstance(val, str) and val.startswith("#")
    }


def _collect_config_values(node: Any, path: str = "") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    if isinstance(node, dict):
        for k, v in node.items():
            sub = f"{path}.{k}" if path else str(k)
            items.extend(_collect_config_values(v, sub))
    elif isinstance(node, list):
        for idx, v in enumerate(node):
            items.extend(_collect_config_values(v, f"{path}[{idx}]"))
    else:
        items.append((path, node))
    return items


def _layer_texts(spec: dict[str, Any]) -> list[dict[str, Any]]:
    layers: list[dict[str, Any]] = []
    for layer in spec.get("layer", []):
        if isinstance(layer, dict):
            if "layer" in layer:
                layers.extend(_layer_texts(layer))
            else:
                layers.append(layer)
    if not layers and "mark" in spec:
        layers.append(spec)
    return layers


def _layer_rows(spec: dict[str, Any], layer: dict[str, Any]) -> list[dict[str, Any]]:
    data = layer.get("data", {})
    if "values" in data:
        return list(data["values"])
    name = data.get("name")
    if isinstance(name, str):
        return list(spec.get("datasets", {}).get(name, []))
    return []


class _BlockChartLibs(importlib.abc.MetaPathFinder):
    """MetaPathFinder blocking optional `altair` and `vl_convert` imports."""

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,
        target: Any = None,
    ) -> None:
        root = fullname.split(".")[0]
        if root in {"altair", "vl_convert"}:
            raise ModuleNotFoundError(f"Blocked optional package: {root}")
        return None


def test_base_package_imports_without_chart_extras(monkeypatch: pytest.MonkeyPatch) -> None:
    """`devops_cli.design` imports and serves tokens without `altair` or `vl_convert`."""
    init_path = REPO_ROOT / "src" / "devops_cli" / "design" / "__init__.py"
    tree = ast.parse(init_path.read_text(encoding="utf-8"))
    imported = {
        node.names[0].name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
    } | {
        (node.module or "").split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert not (imported & {"altair", "vl_convert"})

    saved_altair = sys.modules.pop("altair", None)
    saved_vlc = sys.modules.pop("vl_convert", None)
    blocker = _BlockChartLibs()
    monkeypatch.setattr(sys, "meta_path", [blocker, *sys.meta_path])
    try:
        import devops_cli.design as base_design

        importlib.reload(base_design)
        assert base_design.tokens("light")["color-bg"] == "#ffffff"
        assert "altair" not in sys.modules
        assert "vl_convert" not in sys.modules
    finally:
        if saved_altair is not None:
            sys.modules["altair"] = saved_altair
        if saved_vlc is not None:
            sys.modules["vl_convert"] = saved_vlc


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_vega_config_uses_only_token_colors_and_sizes(mode: ThemeMode) -> None:
    """Every color and size in `vega_config(mode)` matches `tokens(mode)` and obeys 12 px floor."""
    from devops_cli.design.charts import vega_config

    t = tokens(mode)
    allowed_colors = _theme_hex_colors(mode)
    allowed_sizes = {
        _token_px(v)
        for k, v in t.items()
        if k.startswith(("font-size-", "chart-font-size-", "chart-stroke-"))
    }
    cfg = vega_config(mode)
    assert cfg["font"] == t["font-family-sans"]

    for path, val in _collect_config_values(cfg):
        if isinstance(val, str) and val.startswith("#"):
            assert _normalize_hex(val) in allowed_colors, f"{path}={val} not in tokens({mode})"
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            key = path.rsplit(".", 1)[-1].split("[", 1)[0]
            if "FontSize" in key or key == "fontSize":
                assert float(val) >= 12.0, f"{path}={val} below 12 px floor"
                assert float(val) in allowed_sizes, f"{path}={val} not from font tokens"
            elif "Width" in key or key == "strokeWidth":
                assert float(val) in allowed_sizes, f"{path}={val} not from stroke tokens"

    assert cfg["range"]["category"] == [
        t["color-data-cat-1"],
        t["color-data-cat-2"],
        t["color-data-cat-3"],
    ]
    assert cfg["range"]["ramp"] == [t[f"color-data-seq-{i}"] for i in range(1, 10)]
    assert cfg["range"]["diverging"] == [t[f"color-data-div-{i}"] for i in range(1, 10)]
    if mode == "dark":
        light_seq = [tokens("light")[f"color-data-seq-{i}"] for i in range(1, 10)]
        assert cfg["range"]["ramp"] == list(reversed(light_seq))


def test_registered_altair_themes_apply_to_specs() -> None:
    """`devops-light` and `devops-dark` register on Altair and apply token config."""
    alt = pytest.importorskip("altair")

    from devops_cli.design.charts import register_themes, vega_config

    register_themes()
    previous = alt.theme.active
    try:
        for mode, theme_name in (("light", "devops-light"), ("dark", "devops-dark")):
            alt.theme.enable(theme_name)
            chart = (
                alt.Chart(alt.InlineData(values=[{"x": "a", "y": 1}]))
                .mark_bar()
                .encode(x="x:N", y="y:Q")
            )
            spec = chart.to_dict()
            expected = vega_config(mode)
            assert spec["config"]["background"] == expected["background"]
            assert spec["config"]["font"] == expected["font"]
            assert spec["config"]["range"] == expected["range"]
    finally:
        alt.theme.enable(previous)


def test_burn_rate_and_error_budget_charts_obey_c8_and_c12() -> None:
    """Burn-rate and error-budget builders follow C8 left-end labels, C12 windows, and dashes."""
    pytest.importorskip("altair")
    from devops_cli.design.charts import burn_rate_chart, error_budget_chart

    rows = next(
        rows
        for header, *rows in tables(DESIGN_SPEC)
        if header == ["Line", "Dash array (px)", "Use"]
    )
    assert len(rows) == 4

    br_30 = burn_rate_chart(
        [
            {"time": "2026-11-01T00:00:00Z", "window": "1h", "burn_rate": 1.2},
            {"time": "2026-11-01T01:00:00Z", "window": "6h", "burn_rate": 0.9},
        ],
        window_days=30,
        title="Burn rate stayed below page thresholds",
        subtitle="30d window, n=1000",
    )
    spec_30 = br_30.to_dict()
    layers_30 = _layer_texts(spec_30)
    line_layers = [
        layer
        for layer in layers_30
        if (
            layer.get("mark", {})
            if isinstance(layer.get("mark"), dict)
            else {"type": layer.get("mark")}
        ).get("type")
        == "line"
    ]
    rule_layers = [
        layer
        for layer in layers_30
        if (
            layer.get("mark", {})
            if isinstance(layer.get("mark"), dict)
            else {"type": layer.get("mark")}
        ).get("type")
        == "rule"
    ]
    text_layers = [
        layer
        for layer in layers_30
        if (
            layer.get("mark", {})
            if isinstance(layer.get("mark"), dict)
            else {"type": layer.get("mark")}
        ).get("type")
        == "text"
    ]

    assert any(
        layer.get("encoding", {}).get("y", {}).get("title") == "Burn rate (x)"
        for layer in layers_30
    )
    assert any(
        layer.get("encoding", {}).get("y", {}).get("scale", {}).get("domainMin") == 0
        for layer in line_layers
    )
    dashes_in_lines = [
        layer["mark"].get("strokeDash")
        for layer in line_layers
        if isinstance(layer.get("mark"), dict)
    ]
    assert list(SERIES_DASHES[0]) in dashes_in_lines
    assert list(SERIES_DASHES[1]) in dashes_in_lines
    assert all(
        layer["mark"].get("strokeDash") == list(REFERENCE_DASH)
        for layer in rule_layers
        if isinstance(layer.get("mark"), dict)
    )
    rule_values = {
        val
        for layer in rule_layers
        for val in (d.get("value") for d in _layer_rows(spec_30, layer))
    }
    assert rule_values == {1.0, 6.0, 14.4}
    text_rows = [row for tl in text_layers for row in _layer_rows(spec_30, tl)]
    assert len(text_rows) >= 3
    for tl in text_layers:
        mark = tl["mark"]
        assert mark["align"] == "left"
        assert mark["stroke"] == tokens("light")["color-bg"]
        assert mark["strokeWidth"] == 3

    with pytest.raises(ValueError, match="Unsupported SLO window"):
        burn_rate_chart([], window_days=cast(Any, 7))

    br_28 = burn_rate_chart(
        [{"time": "2026-11-01T00:00:00Z", "window": "1h", "burn_rate": 1.0}],
        window_days=28,
        title="Burn rate 28d",
    )
    spec_28 = br_28.to_dict()
    rule_values_28 = {
        val
        for layer in _layer_texts(spec_28)
        if isinstance(layer.get("mark"), dict) and layer["mark"].get("type") == "rule"
        for val in (d.get("value") for d in _layer_rows(spec_28, layer))
    }
    assert rule_values_28 == {1.0, 5.6, 13.44}

    eb = error_budget_chart(
        [
            {"time": "2026-11-01T00:00:00Z", "budget_left": 100.0},
            {"time": "2026-11-30T00:00:00Z", "budget_left": 45.0},
        ],
        title="Error budget remained positive",
    )
    eb_spec = eb.to_dict()
    eb_layers = _layer_texts(eb_spec)
    assert any(
        layer.get("encoding", {}).get("y", {}).get("title") == "Error budget left (%)"
        for layer in eb_layers
    )
    assert any(
        layer.get("encoding", {}).get("y", {}).get("scale", {}).get("domain") == [0, 100]
        for layer in eb_layers
    )
    assert any(
        isinstance(layer.get("mark"), dict)
        and layer["mark"].get("type") == "line"
        and layer["mark"].get("strokeDash") == list(REFERENCE_DASH)
        and _layer_rows(eb_spec, layer)[0].get("even_burn") == 100.0
        and _layer_rows(eb_spec, layer)[-1].get("even_burn") == 0.0
        for layer in eb_layers
        if _layer_rows(eb_spec, layer)
    )


def test_golden_signals_order_units_sample_gate_and_toil() -> None:
    """Golden signal order, y units, latency sample-size gate, and toil stacks match C12."""
    pytest.importorskip("altair")
    from devops_cli.design.charts import (
        GOLDEN_SIGNAL_ORDER,
        errors_chart,
        golden_signal_charts,
        latency_chart,
        saturation_chart,
        toil_chart,
        traffic_chart,
    )

    assert GOLDEN_SIGNAL_ORDER == ("latency", "traffic", "errors", "saturation")
    sample_lat = [
        {"time": "2026-11-01T00:00:00Z", "p50": 0.05, "p95": 0.12, "p99": 0.25},
        {"time": "2026-11-01T01:00:00Z", "p50": 0.06, "p95": 0.14, "p99": 0.30},
    ]

    lat_10 = latency_chart(sample_lat, n=10, title="Latency p50").to_dict()
    lat_50 = latency_chart(sample_lat, n=50, title="Latency p50/p95").to_dict()
    lat_150 = latency_chart(sample_lat, n=150, title="Latency full").to_dict()

    def _percentiles(spec: dict[str, Any]) -> set[str]:
        return {
            row["percentile"]
            for layer in _layer_texts(spec)
            for row in _layer_rows(spec, layer)
            if "percentile" in row
        }

    def _low_sample_notes(spec: dict[str, Any]) -> list[str]:
        return [
            str(row.get("label", ""))
            for layer in _layer_texts(spec)
            for row in _layer_rows(spec, layer)
            if "low sample" in str(row.get("label", ""))
        ]

    assert _percentiles(lat_10) == {"p50"}
    assert any("10" in note for note in _low_sample_notes(lat_10))
    assert _percentiles(lat_50) == {"p50", "p95"}
    assert any("50" in note for note in _low_sample_notes(lat_50))
    assert _percentiles(lat_150) == {"p50", "p95", "p99"}
    assert _low_sample_notes(lat_150) == []

    t = tokens("light")
    lat_150_colors = {
        v
        for layer in _layer_texts(lat_150)
        for v in (layer.get("encoding", {}).get("color", {}).get("scale", {}).get("range") or [])
    }
    assert {t["color-data-seq-5"], t["color-data-seq-7"], t["color-data-seq-9"]}.issubset(
        lat_150_colors
    )

    traf = traffic_chart(
        [{"time": "2026-11-01T00:00:00Z", "reqps": 12.0}], title="Traffic"
    ).to_dict()
    err = errors_chart(
        [{"time": "2026-11-01T00:00:00Z", "error_ratio": 0.001}],
        slo_target=0.01,
        title="Errors",
    ).to_dict()
    sat = saturation_chart(
        [{"time": "2026-11-01T00:00:00Z", "saturation": 0.42}],
        limit=0.85,
        title="Saturation",
    ).to_dict()

    for spec, suffix in (
        (lat_150, "(s)"),
        (traf, "(reqps)"),
        (err, "(percentunit)"),
        (sat, "(percentunit)"),
    ):
        assert any(
            str(layer.get("encoding", {}).get("y", {}).get("title", "")).endswith(suffix)
            for layer in _layer_texts(spec)
        )

    bundle = golden_signal_charts(
        latency_data=sample_lat,
        latency_n=150,
        traffic_data=[{"time": "2026-11-01T00:00:00Z", "reqps": 12.0}],
        errors_data=[{"time": "2026-11-01T00:00:00Z", "error_ratio": 0.001}],
        slo_target=0.01,
        saturation_data=[{"time": "2026-11-01T00:00:00Z", "saturation": 0.42}],
        saturation_limit=0.85,
    )
    assert len(bundle) == 4

    toil_rows = [
        {"week": f"W{w}", "category": cat, "hours": float(w)}
        for w in range(1, 9)
        for cat in ("Alerts", "Triage", "Deploys", "Other")
    ]
    toil = toil_chart(toil_rows, categories=("Alerts", "Triage", "Deploys"), title="Toil").to_dict()
    toil_layers = _layer_texts(toil)
    assert any(
        layer.get("encoding", {}).get("y", {}).get("title") == "Toil (h)" for layer in toil_layers
    )
    assert any(
        layer.get("encoding", {}).get("y", {}).get("scale", {}).get("domainMin") == 0
        for layer in toil_layers
    )
    assert any(
        isinstance(layer.get("mark"), dict)
        and layer["mark"].get("type") == "text"
        and len(_layer_rows(toil, layer)) == 8
        for layer in toil_layers
    )


def _parse_svg_texts(svg_text: str) -> tuple[list[str], bool]:
    texts: list[str] = []
    text_depth = 0
    current: list[str] = []
    has_image = False

    def start_element(name: str, _attrs: dict[str, str]) -> None:
        nonlocal text_depth, has_image
        local = name.rsplit(":", 1)[-1].rsplit("}", 1)[-1]
        if local == "image":
            has_image = True
        elif local == "text":
            if text_depth == 0:
                current.clear()
            text_depth += 1

    def end_element(name: str) -> None:
        nonlocal text_depth
        local = name.rsplit(":", 1)[-1].rsplit("}", 1)[-1]
        if local == "text" and text_depth > 0:
            text_depth -= 1
            if text_depth == 0:
                texts.append("".join(current))

    def char_data(data: str) -> None:
        if text_depth > 0:
            current.append(data)

    parser = xml.parsers.expat.ParserCreate()
    parser.StartElementHandler = start_element
    parser.EndElementHandler = end_element
    parser.CharacterDataHandler = char_data
    parser.Parse(svg_text, True)
    return texts, has_image


def test_render_svg_pair_uses_vl_convert_without_subprocess_and_keeps_token_svg(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`render_svg_pair` calls `vl_convert.vegalite_to_svg`, outputs XML `<text>`, and keeps tokens."""
    pytest.importorskip("altair")
    vl_convert = pytest.importorskip("vl_convert")

    from devops_cli.design.charts import burn_rate_chart, render_svg_pair

    chart = burn_rate_chart(
        [
            {"time": "2026-11-01T00:00:00Z", "window": "1h", "burn_rate": 2.0},
            {"time": "2026-11-01T01:00:00Z", "window": "6h", "burn_rate": 1.2},
        ],
        window_days=30,
        title="Burn rate check",
        subtitle="30d window, n=200",
    )

    real_to_svg = vl_convert.vegalite_to_svg
    seen: list[dict[str, Any]] = []

    def spy_to_svg(spec: dict[str, Any], *args: Any, **kwargs: Any) -> str:
        seen.append(spec)
        return real_to_svg(spec, *args, **kwargs)

    def forbid_popen(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("render_svg_pair must not spawn subprocesses")

    monkeypatch.setattr(vl_convert, "vegalite_to_svg", spy_to_svg)
    monkeypatch.setattr(subprocess, "Popen", forbid_popen)
    monkeypatch.setattr(subprocess, "run", forbid_popen)

    light_svg, dark_svg = render_svg_pair(chart)
    assert len(seen) == 2

    for mode, svg_text in (("light", light_svg), ("dark", dark_svg)):
        texts, has_image = _parse_svg_texts(svg_text)
        assert any("Burn rate check" in txt for txt in texts)
        assert any("Burn rate (x)" in txt for txt in texts)
        assert not has_image

        allowed = _theme_hex_colors(mode)
        for raw_hex in _HEX_RE.findall(svg_text):
            assert _normalize_hex(f"#{raw_hex}") in allowed, f"Unexpected {raw_hex} in {mode} SVG"
        for r, g, b in _RGB_RE.findall(svg_text):
            as_hex = f"#{int(r):02x}{int(g):02x}{int(b):02x}"
            assert as_hex in allowed, f"Unexpected rgb({r},{g},{b}) in {mode} SVG"
        for size in _FONT_SIZE_RE.findall(svg_text):
            assert float(size) >= 12.0, f"Font size {size} < 12 in {mode} SVG"
