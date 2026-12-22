"""Static linting of Grafana dashboards before they reach a server.

A dashboard with overlapping panels, a duplicate panel id, an unbound datasource, or a
malformed PromQL target renders blank or wrong, and the only signal is a human noticing.
Every one of these is detectable from the JSON alone.

PromQL targets are checked with the same validator the Prometheus commands use, so a
query that would be rejected at the command line is rejected here too.
"""

from __future__ import annotations

import itertools
import re
import string
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

from devops_cli.config.constants import (
    CONST_GRAFANA_DASHBOARD_GRID_WIDTH,
    CONST_GRAFANA_DEFAULT_DATASOURCE_TYPE,
    CONST_GRAFANA_EXPRESSION_DATASOURCE_TYPE,
    CONST_GRAFANA_GITHUB_DATASOURCE_TYPE,
    CONST_GRAFANA_UNBOUNDED_LABELS,
    CONST_GRAFANA_UNIT_IDS,
)
from devops_cli.design import grafana_color, tokens
from devops_cli.grafana.schema import Dashboard, Datasource, Panel, Target
from devops_cli.models.grafana import DashboardLintIssue, DashboardLintReport

_GRAPH_PANEL_TYPES: Final[frozenset[str]] = frozenset({"timeseries", "graph", "barchart"})
_MAX_GITHUB_WORKFLOW_RUNS_WINDOW_SECONDS: Final[float] = 7 * 86400.0
_UNIT_REQUIRED_PANEL_TYPES: Final[frozenset[str]] = frozenset({"timeseries", "stat"})
_AXIS_LABEL_PANEL_TYPES: Final[frozenset[str]] = frozenset({"timeseries", "barchart"})
_AXIS_UNIT_SUFFIX_RE: Final[re.Pattern[str]] = re.compile(r"\([^()]+\)\s*$")
_TIME_SERIES_PANEL_TYPES: Final[frozenset[str]] = frozenset({"timeseries", "graph"})
_COUNTER_NO_VALUE_PANEL_TYPES: Final[frozenset[str]] = frozenset({"stat", "barchart", "bargauge"})
_TABLE_NO_EVENTS_TEXT: Final[str] = "No events in range"
_JOB_GRADE_BLOCKING_ISSUE: Final[str] = "dan-petty/homelab#293"
_BLOCKED_PANEL_ISSUES: Final[dict[str, str]] = dict.fromkeys(
    (
        "devops_cli:job_point_grade:grade7d",
        "devops_cli:job_success_ratio:ratio7d",
        "devops_cli:job_attempts:sum7d",
        "devops_cli:job_first_pass_ratio:ratio7d",
        "devops_cli:job_infra_share:ratio7d",
        "devops_cli:job_tokens_per_success:ratio7d",
    ),
    _JOB_GRADE_BLOCKING_ISSUE,
)
_DURATION_UNITS: Final[frozenset[str]] = frozenset({"s", "ms"})
_RATE_WINDOW_FUNCTIONS: Final[frozenset[str]] = frozenset({"rate", "irate", "increase", "delta"})
_VALID_RATE_WINDOWS: Final[frozenset[str]] = frozenset(
    {"$__rate_interval", "$__interval", "${__rate_interval}", "${__interval}"}
)
_LEGEND_LABEL_RE: Final = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")
# The metrics of the product carry this prefix, so a label that one of them lacks is a defect
# of this project (#9228).
_PRODUCT_METRIC_PREFIX: Final[str] = "devops_cli_"
# The label names of one metric, read from Prometheus, or None when the metric is not checked.
LabelNames = Callable[[str], frozenset[str] | None]
ALLOWED_SERIES_HEX_COLORS: Final[tuple[str, ...]] = (
    str(tokens("light")["color-data-cat-1"]).lower(),
    str(tokens("light")["color-data-cat-2"]).lower(),
)
_ALLOWED_HEX_SET: Final[frozenset[str]] = frozenset(ALLOWED_SERIES_HEX_COLORS)
ALLOWED_GRAFANA_COLOR_NAMES: Final[frozenset[str]] = frozenset(
    {
        grafana_color("ok"),
        grafana_color("warn"),
        grafana_color("error"),
    }
)
# The Grafana default palette, and the legend that Grafana writes from the labels of a series.
_PALETTE_MODE: Final = "palette-classic"
_AUTO_LEGEND: Final = "__auto"
# A query of one line for each label value shows one of the 2 largest entities (#8692): topk of
# 1 or 2 over a window that the `@` modifier pins to one end of the range, so that the rank is
# the same at each step.
_RANKED_QUERY_RE: Final = re.compile(r"\btopk\s*\(\s*[12]\s*,")
_PINNED_RE: Final = re.compile(r"@\s*(?:end|start)\s*\(\s*\)")
# The matchers of an override that give one query its color.
_QUERY_MATCHERS: Final = frozenset({"byFrameRefID", "byName"})
ALLOWED_COLOR_MODES: Final[frozenset[str]] = frozenset(
    {"fixed", "thresholds", "shades", "continuous-cividis"}
)
_ALL_CAPS_TOKEN_RE: Final = re.compile(r"^[A-Z0-9]{2,}s?$")
_TITLE_EDGE_PUNCT: Final = "()[]{}:,;\"'"
# Proper names and mixed-case unit symbols permitted after the first word of a panel title
# (docs/DESIGN.md sentence-case rule, #7358).
_ALLOWED_TITLE_CAPITALS: Final[frozenset[str]] = frozenset(
    {
        "App",
        "Argo",
        "B",
        "Cloudflare",
        "CodeQL",
        "ConfigMap",
        "CronJob",
        "CronWorkflow",
        "Docker",
        "G",
        "GiB",
        "Git",
        "GitHub",
        "Grafana",
        "GraphQL",
        "Hz",
        "Job",
        "Jobs",
        "K",
        "KiB",
        "Kubernetes",
        "LiteLLM",
        "Loki",
        "M",
        "Mattermost",
        "MiB",
        "NetworkPolicy",
        "Ollama",
        "OpenRouter",
        "PCIe",
        "OpenSpec",
        "Pod",
        "Pods",
        "Prometheus",
        "Qdrant",
        "Renovate",
        "SearXNG",
        "Service",
        "ServiceAccount",
        "Steward",
        "T",
        "TiB",
        "Traefik",
        "Trivy",
        "Valkey",
        "Vault",
        "WorkflowTemplate",
        "dB",
    }
)


# Product names whose later words are capitals only as part of the name (#10501).
_ALLOWED_TITLE_NAMES: Final[tuple[str, ...]] = ("Cloudflare Tunnel",)


def _issue(severity: str, message: str, panel: str = "") -> DashboardLintIssue:
    """Build a lint issue record."""
    return DashboardLintIssue(severity=severity, message=message, panel=panel)


def _check_identity(dashboard: Dashboard) -> list[DashboardLintIssue]:
    """Verify the dashboard carries the identity Grafana needs to store it."""
    issues: list[DashboardLintIssue] = []
    if not dashboard.uid.strip():
        issues.append(_issue("error", "Dashboard has no uid; Grafana cannot address it"))
    if not dashboard.title.strip():
        issues.append(_issue("warning", "Dashboard has no title"))
    return issues


def _check_panel_ids(panels: list[Panel]) -> list[DashboardLintIssue]:
    """Verify panel ids are present and unique.

    Grafana keys panel links and annotations by id, so a duplicate silently targets the
    wrong panel.
    """
    counts = Counter(panel.id for panel in panels)
    return [
        _issue("error", f"Panel id {panel_id} is used by {count} panels")
        for panel_id, count in sorted(counts.items())
        if count > 1
    ]


def _flatten_panels(panels: list[Panel]) -> list[Panel]:
    """Return top-level panels together with any panels nested inside collapsed rows."""
    flattened: list[Panel] = []
    for panel in panels:
        flattened.append(panel)
        if panel.panels:
            flattened.extend(_flatten_panels(panel.panels))
    return flattened


def _check_layout(panels: list[Panel]) -> list[DashboardLintIssue]:
    """Verify panels fit the grid and do not overlap one another within the same scope."""
    issues: list[DashboardLintIssue] = []

    for panel in panels:
        if panel.grid_pos.right > CONST_GRAFANA_DASHBOARD_GRID_WIDTH:
            issues.append(
                _issue(
                    "error",
                    f"Panel extends to column {panel.grid_pos.right}, past the "
                    f"{CONST_GRAFANA_DASHBOARD_GRID_WIDTH}-column grid",
                    panel.title,
                )
            )
        if panel.grid_pos.w <= 0 or panel.grid_pos.h <= 0:
            issues.append(_issue("error", "Panel has zero or negative size", panel.title))

    positioned = [panel for panel in panels if not panel.is_row]
    for index, panel in enumerate(positioned):
        for other in positioned[index + 1 :]:
            if panel.grid_pos.overlaps(other.grid_pos):
                issues.append(
                    _issue(
                        "error",
                        f"Panel overlaps {other.title!r}; one will be hidden",
                        panel.title,
                    )
                )
    for panel in panels:
        if panel.panels:
            issues.extend(_check_layout(panel.panels))
    return issues


def _ref_id(number: int) -> str:
    """The refId with index `number` in Grafana's order: A to Z, then AA, AB, and so on."""
    letters = string.ascii_uppercase
    if number < len(letters):
        return letters[number]
    return _ref_id(number // len(letters) - 1) + letters[number % len(letters)]


def grafana_ref_ids(stated: list[str]) -> list[str]:
    """The refId that Grafana uses for each target of a panel, from the refIds that the targets
    state ("" for none).

    When Grafana loads a panel, `PanelModel.ensureQueryIds` gives each target with no refId the
    first id that no target of the panel holds yet (`getNextRefId`). So a dashboard that states no
    refId, as the dashboards that Grafonnet renders do, drops no series (#7400).
    """
    taken = {ref_id for ref_id in stated if ref_id}
    ref_ids: list[str] = []
    for ref_id in stated:
        if not ref_id:
            ref_id = next(_ref_id(n) for n in itertools.count() if _ref_id(n) not in taken)
            taken.add(ref_id)
        ref_ids.append(ref_id)
    return ref_ids


def _effective_datasource(query: Target, panel: Panel) -> Datasource:
    """Resolve the datasource of a target, inheriting from the enclosing panel when omitted."""
    if "datasource" in query.model_fields_set:
        return query.datasource
    return panel.datasource if panel.datasource is not None else query.datasource


def _has_ref_unit_override(panel: Panel, ref_id: str) -> bool:
    """Whether `panel` sets a `unit` property via a `byFrameRefID` override matching `ref_id`."""
    if panel.field_config is None:
        return False
    for override in panel.field_config.overrides:
        if override.get("matcher") != {"id": "byFrameRefID", "options": ref_id}:
            continue
        if any(
            isinstance(prop, dict) and prop.get("id") == "unit"
            for prop in override.get("properties", [])
        ):
            return True
    return False


def _reads_a_count(expr: str) -> bool:
    """True when `expr` reads a number of observations: `histogram_count`, or a `_count` series
    whose `_sum` it does not read. A `_count` beside the `_sum` of the same metric is the divisor
    of a mean, and a mean of durations is a duration (#10457)."""
    from devops_cli.prometheus.promql import has_identifier, selectors

    metrics = {sel.metric for sel in selectors(expr) if sel.metric is not None}
    return has_identifier(expr, "histogram_count") or any(
        name.endswith("_count") and f"{name.removesuffix('_count')}_sum" not in metrics
        for name in metrics
    )


def _target_rule_issues(
    dashboard_uid: str, panel: Panel, query: Target, ref_id: str
) -> list[DashboardLintIssue]:
    """Check dashboard query hygiene rules against one Prometheus target (#4743)."""
    from devops_cli.prometheus.promql import (
        falls_back_to_constant,
        function_matrix_windows,
        grouping_labels,
        has_unpinned_variable,
        positive_matched_labels,
    )

    issues: list[DashboardLintIssue] = []
    prefix = f"Dashboard {dashboard_uid!r} panel {panel.title!r} target {ref_id!r}"

    if panel.type in _GRAPH_PANEL_TYPES:
        if has_unpinned_variable(query.expr, "__range") and not query.instant:
            issues.append(
                _issue(
                    "error",
                    f"{prefix}: uses $__range on a {panel.type} panel without instant=true",
                    panel.title,
                )
            )
        for fn_name, window in function_matrix_windows(query.expr, _RATE_WINDOW_FUNCTIONS):
            if window not in _VALID_RATE_WINDOWS:
                issues.append(
                    _issue(
                        "error",
                        f"{prefix}: {fn_name}(...[{window}]) uses fixed window [{window}]; "
                        "use [$__rate_interval] or [$__interval]",
                        panel.title,
                    )
                )
        if falls_back_to_constant(query.expr):
            issues.append(
                _issue(
                    "error",
                    f"{prefix}: falls back to a constant (`or vector(0)` / constant); "
                    "keep missing series empty or zero from the denominator",
                    panel.title,
                )
            )
        legend_labels = frozenset(_LEGEND_LABEL_RE.findall(query.legend_format))
        exposed_unbounded = (grouping_labels(query.expr) | legend_labels) & (
            CONST_GRAFANA_UNBOUNDED_LABELS
        )
        missing_filters = sorted(exposed_unbounded - positive_matched_labels(query.expr))
        if missing_filters:
            labels_str = ", ".join(missing_filters)
            issues.append(
                _issue(
                    "error",
                    f"{prefix}: exposes unbounded label(s) ({labels_str}) in grouping or "
                    "legend without a positive selector filter (`=` or `=~`)",
                    panel.title,
                )
            )

    panel_unit = (panel.field_config.defaults.unit if panel.field_config else "") or ""
    if (
        panel_unit in _DURATION_UNITS
        and _reads_a_count(query.expr)
        and not _has_ref_unit_override(panel, ref_id)
    ):
        issues.append(
            _issue(
                "error",
                f"{prefix}: queries histogram_count or _count on a {panel_unit!r} panel "
                f"without a byFrameRefID override for {ref_id!r} setting unit",
                panel.title,
            )
        )
    return issues


def _github_time_from_seconds(raw: str | None) -> float:
    """Parse Grafana relative `timeFrom` into seconds, returning 0 on missing or invalid input."""
    from devops_cli.prometheus.client import DurationTooLongError, parse_duration

    text = (raw or "").strip()
    if not text:
        return 0.0
    if text[-1].lower() == "w" and text[:-1].isdigit():
        return float(int(text[:-1]) * 7 * 86400)
    try:
        return parse_duration(text)
    except DurationTooLongError:
        return _MAX_GITHUB_WORKFLOW_RUNS_WINDOW_SECONDS + 1.0


_INFINITY_DATASOURCE_TYPE = "yesoreyeram-infinity-datasource"


def _check_infinity_target(panel: Panel, query: Target) -> list[DashboardLintIssue]:
    """Validate `url` and `root_selector` for a `yesoreyeram-infinity-datasource` target (#4597)."""
    issues: list[DashboardLintIssue] = []
    if not (query.url or "").strip():
        issues.append(
            _issue(
                "error",
                f"Panel {panel.title!r} Infinity target is missing url",
                panel.title,
            )
        )
    if not (query.root_selector or "").strip():
        issues.append(
            _issue(
                "error",
                f"Panel {panel.title!r} Infinity target is missing root_selector",
                panel.title,
            )
        )
    return issues


def _check_github_target(panel: Panel, query: Target) -> list[DashboardLintIssue]:
    """Validate `queryType` and cost bounds for a `grafana-github-datasource` target (#4747)."""
    query_type = (query.query_type or "").strip()
    if not query_type:
        return [
            _issue(
                "error",
                f"Panel {panel.title!r} target has missing queryType for {CONST_GRAFANA_GITHUB_DATASOURCE_TYPE}",
                panel.title,
            )
        ]
    if query_type == "Workflow_Runs":
        window_seconds = _github_time_from_seconds(panel.time_from)
        if window_seconds <= 0 or window_seconds > _MAX_GITHUB_WORKFLOW_RUNS_WINDOW_SECONDS:
            return [
                _issue(
                    "error",
                    f"Panel {panel.title!r} Workflow_Runs target exceeds 7d timeFrom bound (got {panel.time_from!r})",
                    panel.title,
                )
            ]
    return []


def _check_one_target(
    dashboard_uid: str, panel: Panel, query: Target, ref_id: str
) -> list[DashboardLintIssue]:
    """Validate a single query target of `panel` against datasource and PromQL rules."""
    from devops_cli.prometheus.promql import validate_promql

    datasource = _effective_datasource(query, panel)
    if "pyroscope" in datasource.type:
        if not (query.label_selector or "").strip() or not (query.profile_type_id or "").strip():
            return [_issue("error", "Panel target has an empty Pyroscope query", panel.title)]
        return []
    if datasource.type == CONST_GRAFANA_GITHUB_DATASOURCE_TYPE:
        return _check_github_target(panel, query)
    if datasource.type == _INFINITY_DATASOURCE_TYPE or datasource.uid == "infinity":
        return _check_infinity_target(panel, query)

    expression = datasource.type == CONST_GRAFANA_EXPRESSION_DATASOURCE_TYPE
    text = (query.expression or "") if expression else query.expr
    if not text.strip():
        return [_issue("error", "Panel target has an empty query", panel.title)]
    if datasource.type != CONST_GRAFANA_DEFAULT_DATASOURCE_TYPE:
        return []
    validation = validate_promql(query.expr)
    if not validation:
        return [_issue("error", f"Invalid PromQL: {validation.summary}", panel.title)]
    return _target_rule_issues(dashboard_uid, panel, query, ref_id)


def _check_targets(dashboard_uid: str, panels: list[Panel]) -> list[DashboardLintIssue]:
    """Verify every visualisation panel has usable, well-formed queries."""
    issues: list[DashboardLintIssue] = []
    for panel in panels:
        if panel.is_row:
            continue
        if not panel.targets:
            issues.append(_issue("warning", "Panel has no query targets", panel.title))
            continue

        seen_refs: set[str] = set()
        ref_ids = grafana_ref_ids([query.ref_id for query in panel.targets])
        for query, ref_id in zip(panel.targets, ref_ids, strict=True):
            if ref_id in seen_refs:
                issues.append(
                    _issue(
                        "error",
                        f"Duplicate target refId {ref_id!r}; a series will be dropped",
                        panel.title,
                    )
                )
            seen_refs.add(ref_id)
            issues.extend(_check_one_target(dashboard_uid, panel, query, ref_id))
    return issues


def _check_datasources(panels: list[Panel]) -> list[DashboardLintIssue]:
    """Verify visualisation panels declare a datasource binding."""
    return [
        _issue("warning", "Panel has no datasource binding", panel.title)
        for panel in panels
        if not panel.is_row and panel.datasource is None
    ]


def _check_color_value(raw_color: Any, panel_title: str) -> list[DashboardLintIssue]:
    """Check one color value against allowed series hex tokens and semantic Grafana names."""
    if not isinstance(raw_color, str) or not raw_color.strip():
        return []
    candidate = raw_color.strip()
    lowered = candidate.lower()
    if lowered.startswith("#") or lowered.startswith("rgb("):
        if lowered not in _ALLOWED_HEX_SET:
            return [
                _issue(
                    "error",
                    f"Panel {panel_title!r} uses disallowed color {candidate!r}; "
                    f"allowed series hexes: {', '.join(ALLOWED_SERIES_HEX_COLORS)}",
                    panel_title,
                )
            ]
        return []
    if candidate not in ALLOWED_GRAFANA_COLOR_NAMES:
        allowed = ", ".join(sorted(ALLOWED_GRAFANA_COLOR_NAMES))
        return [
            _issue(
                "error",
                f"Panel {panel_title!r} uses unknown Grafana color name {candidate!r}; "
                f"allowed: {allowed}",
                panel_title,
            )
        ]
    return []


def _check_color_mapping(
    color_cfg: Any, panel_title: str, modes: frozenset[str]
) -> list[DashboardLintIssue]:
    """Validate a Grafana field `color` object (`mode` and optional `fixedColor`)."""
    if not isinstance(color_cfg, dict):
        return []
    issues: list[DashboardLintIssue] = []
    mode = color_cfg.get("mode")
    if isinstance(mode, str) and mode not in modes:
        allowed = ", ".join(sorted(modes))
        issues.append(
            _issue(
                "error",
                f"Panel {panel_title!r} uses disallowed color mode {mode!r}; allowed: {allowed}",
                panel_title,
            )
        )
    if "fixedColor" in color_cfg:
        issues.extend(_check_color_value(color_cfg.get("fixedColor"), panel_title))
    return issues


def _check_thresholds_block(thresholds_cfg: Any, panel_title: str) -> list[DashboardLintIssue]:
    """Validate step colors inside a Grafana `thresholds` block."""
    if not isinstance(thresholds_cfg, dict):
        return []
    issues: list[DashboardLintIssue] = []
    for step in thresholds_cfg.get("steps", []):
        if isinstance(step, dict) and "color" in step:
            issues.extend(_check_color_value(step.get("color"), panel_title))
    return issues


def _check_fill_opacity(value: Any, panel_title: str) -> list[DashboardLintIssue]:
    """Reject non-zero `fillOpacity` values so chart ink follows the design spec."""
    if value is not None and value != 0:
        return [
            _issue(
                "error",
                f"Panel {panel_title!r} uses fillOpacity={value!r}; expected 0",
                panel_title,
            )
        ]
    return []


def _draws_lines(panel: Panel) -> bool:
    """Whether `panel` is a time series that draws lines, where a fill hides other series. The
    fill of a bar, a state timeline or a status history is its data (#7996)."""
    custom = panel.field_config.defaults.custom if panel.field_config else {}
    return panel.type in _TIME_SERIES_PANEL_TYPES and custom.get("drawStyle") != "bars"


def _color_modes(panel: Panel) -> frozenset[str]:
    """The color modes of `panel`. A time series with one series for each value of a label can
    use the default palette, which shades of one color cannot replace (#7996)."""
    per_label = panel.type in _TIME_SERIES_PANEL_TYPES and any(
        _per_label(target) for target in panel.targets
    )
    return ALLOWED_COLOR_MODES | {_PALETTE_MODE} if per_label else ALLOWED_COLOR_MODES


def _per_label(target: Target) -> bool:
    """Whether `target` draws one series for each value of a label: its legend names one."""
    return "{{" in target.legend_format or target.legend_format == _AUTO_LEGEND


def _colored_queries(panel: Panel) -> set[str]:
    """The refIds and legends that a color override of `panel` names."""
    names: set[str] = set()
    for override in panel.field_config.overrides if panel.field_config else []:
        matcher = override.get("matcher") or {}
        if matcher.get("id") in _QUERY_MATCHERS and any(
            isinstance(prop, dict) and prop.get("id") == "color"
            for prop in override.get("properties", [])
        ):
            names.add(str(matcher.get("options")))
    return names


def _check_series_colors(panel: Panel) -> list[DashboardLintIssue]:
    """A time series in one fixed color that draws 2 or more series gives each query its own
    color override, and a query of one line for each label value ranks its entities with topk
    (C7, #8692). Lines in the one color `text` cannot be told apart."""
    if panel.type not in _TIME_SERIES_PANEL_TYPES or panel.field_config is None:
        return []
    defaults = panel.field_config.defaults
    # Grafana draws a panel that states no color in its default palette, whatever the schema
    # default of `color` is.
    if "color" not in defaults.model_fields_set or defaults.color.get("mode") != "fixed":
        return []
    ref_ids = grafana_ref_ids([target.ref_id for target in panel.targets])
    shown = [
        (ref_id, target)
        for ref_id, target in zip(ref_ids, panel.targets, strict=True)
        if not target.hide
    ]
    if len(shown) < 2 and not any(_per_label(target) for _, target in shown):
        return []
    colored = _colored_queries(panel)
    issues: list[DashboardLintIssue] = []
    for ref_id, target in shown:
        if ref_id not in colored and target.legend_format not in colored:
            message = f"query {ref_id} has no color override of its own"
        elif _per_label(target) and not (
            _RANKED_QUERY_RE.search(target.expr) and _PINNED_RE.search(target.expr)
        ):
            message = (
                f"query {ref_id} draws a line for each label value and has no topk of 1 or 2 "
                "over the range pinned with @ end(); show the 2 largest entities and a query Other"
            )
        else:
            continue
        issues.append(
            _issue(
                "error",
                f"Panel {panel.title!r} draws its series in one color: {message} "
                "(docs/DESIGN.md C7)",
                panel.title,
            )
        )
    return issues


def _check_mappings_block(mappings: Any, panel_title: str) -> list[DashboardLintIssue]:
    """Validate colors inside Grafana value, range, regex, and special mappings."""
    if not isinstance(mappings, list):
        return []
    issues: list[DashboardLintIssue] = []
    for mapping in mappings:
        options = mapping.get("options") if isinstance(mapping, dict) else None
        if not isinstance(options, dict):
            continue
        if mapping.get("type") == "value":
            entries = [entry for entry in options.values() if isinstance(entry, dict)]
        else:
            result = options.get("result")
            entries = [result] if isinstance(result, dict) else []
        for entry in entries:
            issues.extend(_check_color_value(entry.get("color"), panel_title))
    return issues


def _check_unit_id(
    unit: Any, panel_title: str, *, where: str = "default"
) -> list[DashboardLintIssue]:
    """Reject a non-empty panel or override unit outside `CONST_GRAFANA_UNIT_IDS` (docs/DESIGN.md C4, #8879)."""
    if not isinstance(unit, str):
        return []
    cleaned = unit.strip()
    if cleaned and cleaned not in CONST_GRAFANA_UNIT_IDS:
        return [
            _issue(
                "error",
                f"Panel {panel_title!r} uses disallowed {where} unit {cleaned!r}; "
                "use a unit id from CONST_GRAFANA_UNIT_IDS (docs/DESIGN.md C4)",
                panel_title,
            )
        ]
    return []


def _check_axis_label(panel: Panel) -> list[DashboardLintIssue]:
    """Require a value axis title ending with a unit in parentheses on `timeseries` and `barchart`
    panels unless `axisPlacement` is `hidden` (docs/DESIGN.md C4, #8879)."""
    if panel.type not in _AXIS_LABEL_PANEL_TYPES:
        return []
    custom = panel.field_config.defaults.custom if panel.field_config else {}
    if custom.get("axisPlacement") == "hidden":
        return []
    label = str(custom.get("axisLabel") or "").strip()
    if not label:
        return [
            _issue(
                "error",
                f"Panel {panel.title!r} ({panel.type}) has no value axis title; "
                "set fieldConfig.defaults.custom.axisLabel ending with a unit in parentheses "
                "(docs/DESIGN.md C4)",
                panel.title,
            )
        ]
    if not _AXIS_UNIT_SUFFIX_RE.search(label):
        return [
            _issue(
                "error",
                f"Panel {panel.title!r} ({panel.type}) axis title {label!r} does not end with "
                "a unit in parentheses (docs/DESIGN.md C4)",
                panel.title,
            )
        ]
    return []


def _check_overrides_design(panel: Panel) -> list[DashboardLintIssue]:
    """Validate color, threshold, mapping, unit, and fillOpacity properties inside panel field overrides."""
    issues: list[DashboardLintIssue] = []
    overrides = panel.field_config.overrides if panel.field_config else []
    for override in overrides:
        for prop in override.get("properties", []):
            if not isinstance(prop, dict):
                continue
            prop_id = prop.get("id")
            if prop_id == "color":
                issues.extend(
                    _check_color_mapping(prop.get("value"), panel.title, _color_modes(panel))
                )
            elif prop_id == "thresholds":
                issues.extend(_check_thresholds_block(prop.get("value"), panel.title))
            elif prop_id == "mappings":
                issues.extend(_check_mappings_block(prop.get("value"), panel.title))
            elif prop_id == "unit":
                issues.extend(_check_unit_id(prop.get("value"), panel.title, where="override"))
            elif prop_id == "custom.fillOpacity" and _draws_lines(panel):
                issues.extend(_check_fill_opacity(prop.get("value"), panel.title))
    return issues


def _unexpected_title_capitals(title: str) -> list[str]:
    """Return non-initial words in `title` that start with an uppercase letter outside the
    acronym, unit-symbol, and proper-name allowlist (#7358)."""
    for name in _ALLOWED_TITLE_NAMES:
        title = re.sub(rf"\b{re.escape(name)}\b", name.split()[0], title)
    bad: list[str] = []
    for word_index, raw_word in enumerate(title.split()):
        cleaned = raw_word.strip(_TITLE_EDGE_PUNCT)
        if not cleaned:
            continue
        parts = re.split(r"[-/]", cleaned)
        for part_index, part in enumerate(parts):
            token = part.strip(_TITLE_EDGE_PUNCT)
            if not token or not token[0].isupper():
                continue
            if word_index == 0 and part_index == 0:
                continue
            if _ALL_CAPS_TOKEN_RE.match(token) or token in _ALLOWED_TITLE_CAPITALS:
                continue
            bad.append(token)
    return bad


def _check_panel_title(panel: Panel) -> list[DashboardLintIssue]:
    """Warn when a panel (visualisation or row) uses Title Case instead of sentence case (#7358)."""
    title = panel.title.strip()
    if not title:
        return []
    bad = _unexpected_title_capitals(title)
    if not bad:
        return []
    words = ", ".join(bad)
    return [
        _issue(
            "warning",
            f"Panel title {panel.title!r} uses Title Case ({words}); use sentence case (docs/DESIGN.md)",
            panel.title,
        )
    ]


def _check_panel_description(panel: Panel) -> list[DashboardLintIssue]:
    """Warn when a visualisation panel has no description (#7358)."""
    if panel.is_row or (panel.description or "").strip():
        return []
    return [
        _issue(
            "warning",
            f"Panel {panel.title!r} has no description (docs/DESIGN.md)",
            panel.title,
        )
    ]


def _panel_counter_metric(panel: Panel) -> str | None:
    """Return the first `_total` metric queried with `increase()` or `rate()` in `panel` (#9527)."""
    from devops_cli.prometheus.promql import has_identifier, selectors

    for target in panel.targets:
        expr = target.expr
        if not expr or not (has_identifier(expr, "increase") or has_identifier(expr, "rate")):
            continue
        for sel in selectors(expr):
            if sel.metric is not None and sel.metric.endswith("_total"):
                return sel.metric
    return None


def _check_counter_no_value(panel: Panel) -> list[DashboardLintIssue]:
    """Warn when a stat/bar or table panel counting a `_total` counter omits `noValue` (#9527)."""
    if _panel_counter_metric(panel) is None:
        return []
    no_value = panel.field_config.defaults.no_value if panel.field_config else None
    text = (no_value or "").strip()
    if panel.type in _COUNTER_NO_VALUE_PANEL_TYPES and not text:
        return [
            _issue(
                "warning",
                f"Panel {panel.title!r} ({panel.type}) counts a counter with no noValue; "
                "set fieldConfig.defaults.noValue to 0 or the text of the missing measurement (#9527)",
                panel.title,
            )
        ]
    if panel.type == "table" and text != _TABLE_NO_EVENTS_TEXT:
        return [
            _issue(
                "warning",
                f"Panel {panel.title!r} (table) counts a counter with no noValue; "
                "set fieldConfig.defaults.noValue to 'No events in range' (#9527)",
                panel.title,
            )
        ]
    return []


def _check_blocked_panel_issue(panel: Panel) -> list[DashboardLintIssue]:
    """Warn when a panel selects a metric blocked by an open issue without naming it in description (#9527)."""
    from devops_cli.prometheus.promql import selectors

    description = panel.description or ""
    seen: set[str] = set()
    issues: list[DashboardLintIssue] = []
    for target in panel.targets:
        if not target.expr:
            continue
        for sel in selectors(target.expr):
            metric = sel.metric
            if metric is None or metric not in _BLOCKED_PANEL_ISSUES or metric in seen:
                continue
            seen.add(metric)
            issue = _BLOCKED_PANEL_ISSUES[metric]
            if issue not in description:
                issues.append(
                    _issue(
                        "warning",
                        f"Panel {panel.title!r} reads {metric}, which {issue} blocks; "
                        f"name {issue} in the panel description (#9527)",
                        panel.title,
                    )
                )
    return issues


def _check_panel_no_value(panel: Panel) -> list[DashboardLintIssue]:
    """Warn when a non-row panel with a query target omits `fieldConfig.defaults.noValue` (#9727)."""
    if panel.is_row or not panel.targets:
        return []
    no_value = panel.field_config.defaults.no_value if panel.field_config else None
    if (no_value or "").strip():
        return []
    return [
        _issue(
            "warning",
            f"Panel {panel.title!r} has a query target and no noValue; "
            "set fieldConfig.defaults.noValue to the text of the empty case (#9727)",
            panel.title,
        )
    ]


def _check_panel_design(panel: Panel) -> list[DashboardLintIssue]:
    """Check title, description, unit, axis title, color, thresholds, mappings, and fillOpacity rules (#4762, #7358, #8879)."""
    issues: list[DashboardLintIssue] = _check_panel_title(panel)
    if panel.is_row:
        return issues
    issues.extend(_check_panel_description(panel))
    issues.extend(_check_counter_no_value(panel))
    issues.extend(_check_panel_no_value(panel))
    issues.extend(_check_blocked_panel_issue(panel))
    if panel.type in _UNIT_REQUIRED_PANEL_TYPES:
        unit = panel.field_config.defaults.unit if panel.field_config else None
        if not (unit or "").strip():
            issues.append(
                _issue("error", f"Panel {panel.title!r} ({panel.type}) has no unit", panel.title)
            )
    issues.extend(_check_axis_label(panel))
    if panel.field_config is None:
        return issues
    defaults = panel.field_config.defaults
    issues.extend(_check_unit_id(defaults.unit, panel.title))
    issues.extend(_check_color_mapping(defaults.color, panel.title, _color_modes(panel)))
    issues.extend(_check_thresholds_block(defaults.thresholds, panel.title))
    issues.extend(_check_mappings_block(defaults.mappings, panel.title))
    if _draws_lines(panel):
        issues.extend(_check_fill_opacity(defaults.custom.get("fillOpacity"), panel.title))
    issues.extend(_check_overrides_design(panel))
    issues.extend(_check_series_colors(panel))
    return issues


def _check_design(panels: list[Panel]) -> list[DashboardLintIssue]:
    """Run design token and unit checks across all non-row panels."""
    issues: list[DashboardLintIssue] = []
    for panel in panels:
        issues.extend(_check_panel_design(panel))
    return issues


# The shortest refresh of a dashboard of a repository folder, in seconds (#9524). A dashboard that
# refreshes faster sends each of its queries 6 or more times a minute to Prometheus.
_MIN_REFRESH_SECONDS: Final[int] = 60
_REFRESH_UNIT_SECONDS: Final[dict[str, int]] = {
    "s": 1,
    "m": 60,
    "h": 3600,
    "d": 86400,
    "w": 604800,
    "y": 31536000,
}
_REFRESH_PATTERN: Final[re.Pattern[str]] = re.compile(r"^(\d+)([smhdwy])$")


def _check_structure(dashboard: Dashboard) -> list[DashboardLintIssue]:
    """Verify the structure that each dashboard of a repository folder has (#9524): the
    repository as the first tag, one `dashboards` link by that tag, UTC, a refresh of 1 m or
    slower and a description. A hand-written link to one dashboard gives way to the link by tag."""
    issues: list[DashboardLintIssue] = []
    match = _REFRESH_PATTERN.match(dashboard.refresh)
    if match and int(match[1]) * _REFRESH_UNIT_SECONDS[match[2]] < _MIN_REFRESH_SECONDS:
        issues.append(
            _issue("warning", f"Dashboard refreshes each {dashboard.refresh}; use 1m or slower")
        )
    if dashboard.timezone != "utc":
        issues.append(_issue("warning", f"Dashboard timezone is {dashboard.timezone!r}; use 'utc'"))
    if not dashboard.description.strip():
        issues.append(_issue("warning", "Dashboard has no description"))
    if not dashboard.tags:
        issues.append(_issue("warning", "Dashboard has no tags; the first tag is the repository"))
    if not any(link.get("type") == "dashboards" and link.get("tags") for link in dashboard.links):
        issues.append(
            _issue("warning", "Dashboard has no `dashboards` link by the tag of its repository")
        )
    issues.extend(
        _issue(
            "warning",
            f"Dashboard link {link.get('title', '')!r} names one dashboard; use the link by tag",
        )
        for link in dashboard.links
        if link.get("type", "link") == "link" and str(link.get("url", "")).startswith("/d/")
    )
    return issues


def _memoized(label_names: LabelNames) -> LabelNames:
    """Read each metric once, so a metric that several panels select costs one read."""
    cache: dict[str, frozenset[str] | None] = {}

    def lookup(metric: str) -> frozenset[str] | None:
        if metric not in cache:
            cache[metric] = label_names(metric)
        return cache[metric]

    return lookup


def _live_label_issues(
    dashboard_uid: str, panel: Panel, label_names: LabelNames
) -> list[DashboardLintIssue]:
    """Report each `=` or `=~` matcher of `panel` on a label that its metric does not carry."""
    from devops_cli.prometheus.promql import selectors

    issues: list[DashboardLintIssue] = []
    for query in panel.targets:
        if _effective_datasource(query, panel).type != CONST_GRAFANA_DEFAULT_DATASOURCE_TYPE:
            continue
        for selector in selectors(query.expr):
            if selector.metric is None or not selector.metric.startswith(_PRODUCT_METRIC_PREFIX):
                continue
            names = label_names(selector.metric)
            if not names:
                continue
            issues.extend(
                _issue(
                    "error",
                    f"Dashboard {dashboard_uid!r} panel {panel.title!r}: metric "
                    f"{selector.metric} has no label {label!r}; the matcher selects no series",
                    panel.title,
                )
                for label in sorted(selector.positive_labels - names)
            )
    return issues


def _check_live_labels(
    dashboard_uid: str, panels: list[Panel], label_names: LabelNames
) -> list[DashboardLintIssue]:
    """Report each matcher on a label that Prometheus does not return for its metric (#9228)."""
    return [
        issue for panel in panels for issue in _live_label_issues(dashboard_uid, panel, label_names)
    ]


def lint_dashboard(
    dashboard: Dashboard, *, label_names: LabelNames | None = None
) -> DashboardLintReport:
    """Run the static checks of a dashboard. An upstream copy keeps its published style.

    With `label_names`, also report each matcher on a label that the metric does not carry.
    The caller reads the label names, so this function sends no request itself.
    """
    all_panels = _flatten_panels(dashboard.panels)
    issues: list[DashboardLintIssue] = []
    issues.extend(_check_identity(dashboard))
    issues.extend(_check_panel_ids(all_panels))
    issues.extend(_check_layout(dashboard.panels))
    issues.extend(_check_targets(dashboard.uid, all_panels))
    if not dashboard.is_upstream_copy:
        issues.extend(_check_structure(dashboard))
        issues.extend(_check_design(all_panels))
    issues.extend(_check_datasources(all_panels))
    if label_names is not None:
        issues.extend(_check_live_labels(dashboard.uid, all_panels, _memoized(label_names)))

    return DashboardLintReport(
        dashboard_uid=dashboard.uid,
        dashboard_title=dashboard.title,
        panel_count=len(all_panels),
        issues=issues,
    )


def load_dashboard(payload: dict[str, Any]) -> Dashboard:
    """Project a raw dashboard JSON payload into the typed schema.

    Grafana exports wrap the dashboard under a `dashboard` key; a file saved from the
    provisioning directory does not. Both are accepted.
    """
    body = payload.get("dashboard") if isinstance(payload.get("dashboard"), dict) else payload
    return Dashboard.model_validate(body)


def lint_dashboard_file(
    path: Path, *, label_names: LabelNames | None = None
) -> DashboardLintReport:
    """Load and lint a dashboard JSON file."""
    import json

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return DashboardLintReport(
            dashboard_title=path.name,
            issues=[_issue("error", f"Could not parse dashboard JSON: {exc}")],
        )

    if not isinstance(payload, dict):
        return DashboardLintReport(
            dashboard_title=path.name,
            issues=[_issue("error", "Dashboard JSON root is not an object")],
        )

    report = lint_dashboard(load_dashboard(payload), label_names=label_names)
    report.source_file = path.name
    return report


def _check_shared_uids(reports: list[DashboardLintReport]) -> None:
    """Report dashboards in one set that share a uid, each naming the other files.

    Grafana stores one dashboard per uid, so whichever file reaches it last overwrites the
    others without any warning.
    """
    by_uid: defaultdict[str, list[DashboardLintReport]] = defaultdict(list)
    for report in reports:
        by_uid[report.dashboard_uid.strip()].append(report)
    shared = [group for uid, group in by_uid.items() if uid and len(group) > 1]
    for group in shared:
        for report in group:
            others = ", ".join(other.source_file for other in group if other is not report)
            report.issues.append(
                _issue(
                    "error",
                    f"Dashboard uid {report.dashboard_uid!r} is also used by {others}; "
                    "Grafana keeps only one",
                )
            )


def lint_dashboard_files(
    paths: list[Path], *, label_names: LabelNames | None = None
) -> list[DashboardLintReport]:
    """Lint each dashboard file, then check the set for uids two files share.

    With `label_names`, one read answers for each distinct metric of the whole set.
    """
    lookup = _memoized(label_names) if label_names is not None else None
    reports = [lint_dashboard_file(path, label_names=lookup) for path in paths]
    _check_shared_uids(reports)
    return reports


__all__ = [
    "lint_dashboard",
    "lint_dashboard_file",
    "lint_dashboard_files",
    "load_dashboard",
]
