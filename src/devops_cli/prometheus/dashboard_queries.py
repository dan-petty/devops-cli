"""Grafana dashboard PromQL case generation and variable interpolation (#4680, #7387)."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from typing import Any, Final

from devops_cli.exceptions.validation import ValidationError
from devops_cli.prometheus.client import parse_duration

SHAPES: Final[frozenset[str]] = frozenset(
    {"sparse_counter", "zero_start", "counter_reset", "snapshot_gauge"}
)
GROUP_KEYS: Final[frozenset[str]] = frozenset({"shape"})
FILE_KEYS: Final[frozenset[str]] = frozenset({"spec"})
CASE_KEYS: Final[frozenset[str]] = frozenset({"panel", "ref_id", "variables", "bars", "total"})
BARS_TOLERANCE: Final[float] = 0.01

VARIABLE: Final[re.Pattern[str]] = re.compile(
    r"\$(\w+)|\[\[(\w+?)(?::(\w+))?\]\]|\$\{(\w+)(?:\.([^:^}]+))?(?::([^}]+))?\}"
)
CAPTURE_REFERENCE: Final[re.Pattern[str]] = re.compile(r"\$\d+")
DERIVED: Final[frozenset[str]] = frozenset(
    {"__range_s", "__range_ms", "__interval_ms", "__rate_interval"}
)
DEFAULT_SCRAPE_INTERVAL: Final[str] = "15s"
SCRAPE_INTERVALS: Final[dict[str, str]] = {
    "prometheus": "60s",
    "loki": DEFAULT_SCRAPE_INTERVAL,
}


def duration_seconds(duration: object) -> int:
    """Return whole seconds of a positive Prometheus duration string."""
    seconds = int(parse_duration(str(duration)))
    if seconds <= 0:
        raise ValidationError(f"{duration!r} is not a positive duration")
    return seconds


def rate_interval(interval_s: int, scrape_s: int) -> int:
    """Return `$__rate_interval` seconds: max($__interval + scrape, 4 x scrape)."""
    return max(interval_s + scrape_s, 4 * scrape_s)


def _scrape_s(target: Mapping[str, Any]) -> int:
    """Return target Min step seconds, falling back to its datasource scrape interval."""
    return duration_seconds(target.get("interval") or SCRAPE_INTERVALS[target["datasource"]["uid"]])


def grafana_values(given: Mapping[str, object], target: Mapping[str, Any]) -> dict[str, str]:
    """Expand dashboard variables and derived Grafana range/interval variables."""
    derived_given = sorted(DERIVED & given.keys())
    if derived_given:
        raise ValidationError(f"give __range and __interval, not {derived_given}")
    values = {name: str(value) for name, value in given.items()}
    if "__range" in given:
        range_s = duration_seconds(given["__range"])
        values |= {
            "__range": f"{range_s}s",
            "__range_s": str(range_s),
            "__range_ms": str(range_s * 1000),
        }
    if "__interval" in given:
        interval_s = duration_seconds(given["__interval"])
        values |= {
            "__interval": f"{interval_s}s",
            "__interval_ms": str(interval_s * 1000),
            "__rate_interval": f"{rate_interval(interval_s, _scrape_s(target))}s",
        }
    return values


def summed_bars(query: str, bars: object, values: Mapping[str, str]) -> str:
    """Wrap `query` as the subquery sum of bars across the `bars` window."""
    if "__interval" not in values:
        raise ValidationError("a case with bars gives __interval")
    return f"sum_over_time(({query})[{duration_seconds(bars)}s:{values['__interval']}])"


def interpolate(expr: str, values: Mapping[str, str]) -> str:
    """Substitute known Grafana variables in `expr`, keeping capture references intact."""

    def replace(match: re.Match[str]) -> str:
        name = match[1] or match[2] or match[4]
        style = match[3] or match[6]
        if name not in values or match[5] or style not in {None, "raw"}:
            return match[0]
        return values[name]

    return VARIABLE.sub(replace, expr)


def iter_panels(panels: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """Yield every panel, including panels nested inside collapsed rows."""
    for panel in panels:
        yield panel
        yield from iter_panels(panel.get("panels", []))


def dashboard_targets(dashboard: Mapping[str, Any]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Index dashboard targets by `(panel title, refId)` with panel datasource fallback."""
    found: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for panel in iter_panels(dashboard.get("panels", [])):
        for target in panel.get("targets", []):
            target.setdefault("datasource", panel.get("datasource"))
            found.setdefault((panel.get("title", ""), target.get("refId", "")), []).append(target)
    return found


def dashboard_constants(dashboard: Mapping[str, Any]) -> dict[str, str]:
    """Return constant templating variables `{name: query}` from `dashboard`."""
    variables: list[dict[str, Any]] = dashboard.get("templating", {}).get("list", [])
    return {
        variable["name"]: variable["query"]
        for variable in variables
        if variable.get("type") == "constant"
    }


def unfilled_variables(query: str) -> list[str]:
    """Return remaining Grafana variables in `query`, excluding `$1`-style captures."""
    return sorted(
        {
            match[0]
            for match in VARIABLE.finditer(query)
            if not CAPTURE_REFERENCE.fullmatch(match[0])
        }
    )


def _render_case(
    name: str,
    case: Mapping[str, Any],
    targets: Mapping[tuple[str, str], list[dict[str, Any]]],
    constants: Mapping[str, str],
) -> dict[str, Any]:
    """Render one `promql_expr_test` entry for `promtool test rules`.

    A case tests the query that its panel runs: a case whose `expr` is not the `expr` of its
    matched target is refused, so the case cannot pass after its panel query changed.
    """
    panel_key = (case["panel"], case["ref_id"])
    matched = targets.get(panel_key, [])
    if len(matched) != 1:
        raise ValidationError(
            f"{name}.json panel {case['panel']!r} refId {case['ref_id']}: expected 1 target, found {len(matched)}"
        )
    if case["expr"] != matched[0].get("expr"):
        raise ValidationError(
            f"{name}.json panel {case['panel']!r} refId {case['ref_id']}: "
            f"expr {case['expr']!r} is not the query of its target"
        )
    values = grafana_values(constants | case.get("variables", {}), matched[0])
    query = interpolate(case["expr"], values)
    if "bars" in case:
        query = summed_bars(query, case["bars"], values)
    left = unfilled_variables(query)
    if left:
        raise ValidationError(
            f"{name}.json panel {case['panel']!r} refId {case['ref_id']}: unfilled {left}"
        )
    return {k: v for k, v in case.items() if k not in CASE_KEYS} | {"expr": query}


def promtool_file_for_dashboard(
    name: str, case_file: Mapping[str, Any], dashboard: Mapping[str, Any]
) -> dict[str, Any]:
    """Build a `promtool test rules` document from `case_file` and loaded `dashboard`."""
    targets = dashboard_targets(dashboard)
    constants = dashboard_constants(dashboard)
    tests = []
    for group in case_file["tests"]:
        test = {k: v for k, v in group.items() if k not in GROUP_KEYS}
        test["promql_expr_test"] = [
            _render_case(name, case, targets, constants)
            for case in group.get("promql_expr_test", [])
        ]
        tests.append(test)
    kept = {k: v for k, v in case_file.items() if k not in FILE_KEYS | {"tests"}}
    return kept | {"tests": tests}


__all__ = [
    "BARS_TOLERANCE",
    "CAPTURE_REFERENCE",
    "CASE_KEYS",
    "DEFAULT_SCRAPE_INTERVAL",
    "DERIVED",
    "FILE_KEYS",
    "GROUP_KEYS",
    "SCRAPE_INTERVALS",
    "SHAPES",
    "VARIABLE",
    "dashboard_constants",
    "dashboard_targets",
    "duration_seconds",
    "grafana_values",
    "interpolate",
    "iter_panels",
    "promtool_file_for_dashboard",
    "rate_interval",
    "summed_bars",
    "unfilled_variables",
]
