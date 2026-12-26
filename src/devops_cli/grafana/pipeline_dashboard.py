"""Validation rules for the roadmap pipeline Grafana dashboard (#3655)."""

from __future__ import annotations

import re
from typing import Final

from devops_cli.config import constants
from devops_cli.grafana.schema import Dashboard, Panel, Target

_METRIC_NAME_RE: Final = re.compile(r"\bdevops_cli_[a-z0-9_]+")
_BY_REPO_RE: Final = re.compile(r"\bby\s*\([^)]*\brepo\b")
_MIN_GAUGE_WINDOW_SECONDS: Final = 3600

_REQUIRED_PIPELINE_PANELS: Final[tuple[tuple[str, str, str | None], ...]] = (
    ("Plans per day", "devops_cli_roadmap_stage_total", 'result="staged"'),
    ("Time in a phase", "devops_cli_roadmap_item_age_seconds", None),
    (
        "Implement success by class",
        constants.CONST_SERVICE_METRIC_IMPLEMENT_JOBS,
        None,
    ),
    (
        "Repair rounds by class",
        constants.CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS,
        None,
    ),
    (
        "Tokens per delivered item",
        constants.CONST_SERVICE_METRIC_IMPLEMENT_TOKENS,
        None,
    ),
    (
        "Gateway spend by repository",
        "litellm_spend_metric_total",
        None,
    ),
)

_REPO_SCOPED_METRICS: Final[frozenset[str]] = frozenset(
    {
        "devops_cli_roadmap_stage_total",
        "devops_cli_roadmap_item_age_seconds",
        constants.CONST_SERVICE_METRIC_IMPLEMENT_JOBS,
        constants.CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS,
        constants.CONST_SERVICE_METRIC_IMPLEMENT_TOKENS,
        constants.CONST_SERVICE_METRIC_IMPLEMENT_CONSECUTIVE_FAILURES,
    }
)

_SNAPSHOT_GAUGES: Final[frozenset[str]] = frozenset(
    {
        "devops_cli_roadmap_item_age_seconds",
        constants.CONST_SERVICE_METRIC_IMPLEMENT_CONSECUTIVE_FAILURES,
    }
)


def declared_metric_names() -> frozenset[str]:
    """Return every metric name declared in telemetry instruments or Service constants."""
    from devops_cli.telemetry.instruments import INSTRUMENTS

    instrument_names = {inst.name for inst in INSTRUMENTS}
    service_names = {
        value
        for name, value in vars(constants).items()
        if name.startswith("CONST_SERVICE_METRIC_") and isinstance(value, str)
    }
    return frozenset(instrument_names | service_names)


def _prometheus_targets(dashboard: Dashboard) -> list[tuple[Panel, Target]]:
    """Collect (panel, target) pairs whose query holds a Prometheus expression."""
    pairs: list[tuple[Panel, Target]] = []
    for panel in dashboard.panels:
        if panel.is_row:
            continue
        for target in panel.targets:
            if (
                target.datasource.type == constants.CONST_GRAFANA_DEFAULT_DATASOURCE_TYPE
                and target.expr.strip()
            ):
                pairs.append((panel, target))
    return pairs


def validate_declared_metrics(dashboard: Dashboard) -> list[str]:
    """Fail and name the query when any target reads an undeclared devops_cli_* metric."""
    declared = declared_metric_names()
    errors: list[str] = []
    for panel, target in _prometheus_targets(dashboard):
        for metric in sorted(set(_METRIC_NAME_RE.findall(target.expr))):
            if metric not in declared:
                errors.append(
                    f"{panel.title}: query {target.expr!r} reads undeclared metric {metric!r}"
                )
    return errors


def _is_one_hour_or_more(window: str) -> bool:
    """Return True when a `last_over_time` window reads as one hour or more."""
    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.prometheus.client import DurationTooLongError, parse_duration

    try:
        return parse_duration(window) >= _MIN_GAUGE_WINDOW_SECONDS
    except ValidationError:
        return False
    except DurationTooLongError:
        return True


def _window_at_least_one_hour(expr: str, gauge: str) -> bool:
    """Return True when every read of `gauge` in `expr` uses last_over_time >= 1h."""
    pattern = re.compile(rf"last_over_time\(\s*{re.escape(gauge)}\b[^[]*\[([^\]]+)\]")
    matches = pattern.findall(expr)
    if not matches:
        return False
    return all(window == "$__range" or _is_one_hour_or_more(window) for window in matches)


def _check_query_filters_and_gauges(panel: Panel, expr: str) -> list[str]:
    """Check job/repo variable filtering and last_over_time >= 1h for snapshot gauges."""
    errors: list[str] = []
    if _METRIC_NAME_RE.search(expr) and "$job" not in expr:
        errors.append(f"{panel.title}: missing job variable filter in query")
    needs_repo = bool(_BY_REPO_RE.search(expr)) or any(m in expr for m in _REPO_SCOPED_METRICS)
    if needs_repo and "$repo" not in expr:
        errors.append(f"{panel.title}: missing repo variable filter in query")
    for gauge in sorted(_SNAPSHOT_GAUGES):
        if gauge in expr and not _window_at_least_one_hour(expr, gauge):
            errors.append(
                f"{panel.title}: snapshot gauge must use last_over_time over at least 1h in query {expr!r}"
            )
    return errors


def validate_roadmap_pipeline_dashboard(dashboard: Dashboard) -> list[str]:
    """Validate required panels, declared metrics, variable filters, and gauge windows."""
    errors = validate_declared_metrics(dashboard)
    targets = _prometheus_targets(dashboard)
    for title, metric, matcher in _REQUIRED_PIPELINE_PANELS:
        found = any(
            metric in target.expr and (matcher is None or matcher in target.expr)
            for _panel, target in targets
        )
        if not found:
            errors.append(f"Missing required panel {title!r} reading {metric}")
    for panel, target in targets:
        errors.extend(_check_query_filters_and_gauges(panel, target.expr))
    return errors


__all__ = [
    "declared_metric_names",
    "validate_declared_metrics",
    "validate_roadmap_pipeline_dashboard",
]
