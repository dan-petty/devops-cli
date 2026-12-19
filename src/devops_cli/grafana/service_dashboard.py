"""The SRE template of the service dashboards (#5184, docs/DESIGN.md "Grafana layout", C12, C14).

`service_dashboard` builds the classic dashboard JSON of one Kubernetes service from a
`ServiceSpec` with the Grafana Foundation SDK: the row of the four SLO tiles, the burn rate and
the error budget, the golden signals in the order of the SRE book (latency when `latency_panel` is
true, as quantiles or with `latency_mean` as the mean, traffic, errors, saturation), then the collapsed rows of capacity, logs and profiles. `make dashboards` runs this
module on `k8s/monitoring/dashboards/services.toml`, which writes `<uid>.json` for each spec next
to that file, and the dashboard sidecar provisions the files.

The SDK is a runtime dependency (`grafana-foundation-sdk==0.0.22`) so `devops grafana dashboards
generate` runs in any installed environment without dev extras. Release 0.0.22 writes schema
version 42 of the classic dashboard, which Grafana 13.3.1 reads and the dashboard sidecar
provisions. The SDK marks its classic builder deprecated in favor of its v2 builder, which the
sidecar does not provision, so the import keeps that one warning out.

Each query uses the Grafana variables `$namespace` and `$workload`. A spec with `variables` keeps
them as dashboard variables; another spec puts its namespace and workload in their place.

The burn rate and the budget charts read the recording rules of `<uid>-rules.yaml`, which the
Prometheus of the environment loads. A rule cannot read a Grafana variable: a spec with variables
records the requests summed by the labels that its variable matchers name, and each chart filters
the records by the selected values (#7977).

The colors come from the token build (`devops_cli.design`): series 1 and 2 take the hex values of
`color.data.cat.1` and `color.data.cat.2`, which pass 3:1 on the four Grafana backgrounds. Each
other color is a Grafana color name that changes with the theme. This module holds no color
literal.
"""

from __future__ import annotations

import argparse
import json
import re
import warnings
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from string import Template
from typing import Any, Final

import yaml

from devops_cli.design import grafana_color, tokens
from devops_cli.grafana.service_specs import (
    ServiceSpec,
    load_specs,
)
from devops_cli.k8s.cluster_job import (
    BRANCH_ANNOTATION,
    COMPONENT_LABEL,
    ITEM_LABEL,
    JOB_NAMESPACE,
    OWNER_LABEL,
    REPO_LABEL,
    WORKTREE_ANNOTATION,
)
from devops_cli.prometheus.slo_burn_rates import SLO_BURN_RATE_ROWS, SLO_MIN_EVENTS

with warnings.catch_warnings():
    # The classic builder is the one whose JSON the dashboard sidecar provisions.
    warnings.filterwarnings(
        "ignore", message="Prefer using dashboardv2", category=DeprecationWarning
    )
    from grafana_foundation_sdk.builders import common as common_builders
    from grafana_foundation_sdk.builders import dashboard as dashboard_builders
    from grafana_foundation_sdk.builders import grafanapyroscope, logs, loki, prometheus, stat
    from grafana_foundation_sdk.builders import table as table_builders
    from grafana_foundation_sdk.builders import timeseries as timeseries_builders
    from grafana_foundation_sdk.cog.builder import Builder
    from grafana_foundation_sdk.cog.encoder import JSONEncoder
    from grafana_foundation_sdk.models import common
    from grafana_foundation_sdk.models import dashboard as dashboard_models
    from grafana_foundation_sdk.models import prometheus as prometheus_models

# The file that `make dashboards` writes for each spec next to the spec file.
DASHBOARD_SUFFIX: Final = ".json"
RULES_SUFFIX: Final = "-rules.yaml"
_NO_VALUE: Final = "No data in the selected range."

# The Grafana color names that change with the theme (docs/DESIGN.md, "Grafana"): `text` for a
# single series, a third entity and the 1x pace; `semi-dark-orange` for warn; `red` for fail.
GRAFANA_TEXT: Final = grafana_color("ok")
GRAFANA_WARN: Final = grafana_color("warn")
GRAFANA_FAIL: Final = grafana_color("error")
GRAFANA_COLOR_NAMES: Final = frozenset({GRAFANA_TEXT, GRAFANA_WARN, GRAFANA_FAIL})

# The data sources that k8s/monitoring/grafana-values.yaml provisions, by their fixed uid.
_PROMETHEUS: Final = common.DataSourceRef(type_val="prometheus", uid="prometheus")
_LOKI: Final = common.DataSourceRef(type_val="loki", uid="loki")
_PYROSCOPE: Final = common.DataSourceRef(type_val="grafana-pyroscope-datasource", uid="pyroscope")

# The Grafana dash arrays of series 2 and 3 (the presets `[10, 10]` and `[30, 3, 3]`), and the
# style `dots` of a reference line (C14).
_SERIES_DASHES: Final[tuple[tuple[int, ...], ...]] = ((), (10, 10), (30, 3, 3))
_REFERENCE_DASH: Final[tuple[int, ...]] = (0, 10)

# The grid of the layout (docs/DESIGN.md, "Grafana layout"): 24 columns, the SLO tiles `w6 h4`,
# the charts `w12 h8`, a full-width row and the log and profile panels.
_GRID_WIDTH: Final = 24
_TILE: Final = (6, 4)
_CHART: Final = (12, 8)
_HALF_TILE: Final = (12, 4)
_WARN_LOGS: Final = (24, 8)
_ALL_LOGS: Final = (24, 12)
_PROFILE: Final = (24, 12)
_JOBS_TABLE: Final = (24, 10)
_WORK_LOG: Final = (24, 12)

# The size of a stat number (C12 a: a 36 px number).
_TILE_VALUE_SIZE: Final = 36
# The burn rates of the page lines of the multiwindow alerts (SRE workbook, Table 5-8): the
# window, its hours, and the share of the budget that it spends at the line.
_PAGE_WINDOWS: Final[tuple[tuple[str, int, Decimal], ...]] = (
    ("1h", 1, Decimal("0.02")),
    ("6h", 6, Decimal("0.05")),
)
# The share of the budget left under which a tile shows warn (C12 a).
_BUDGET_WARN: Final = Decimal("0.25")
# The pace of an even burn: the budget is spent at the end of the window.
_EVEN_BURN: Final = Decimal(1)
# The latency quantiles of the golden signals (C12 d).
_QUANTILES: Final[tuple[tuple[str, str], ...]] = (("0.5", "p50"), ("0.95", "p95"), ("0.99", "p99"))
# The Loki levels of the warnings panel: `detected_level` of `discover_log_levels`.
_WARN_LEVELS: Final = "(?i)(warn|warning|error|err|critical|fatal|panic)"
# The characters of the suffix that Kubernetes generates for a name: no vowel and no 0, 1 or 3
# (`alphanums` of k8s.io/apimachinery/pkg/util/rand).
_SUFFIX_CHAR: Final = "[bcdfghjklmnpqrstvwxz2456789]"
_POD_SUFFIX: Final = f"{_SUFFIX_CHAR}{{5}}"
# The names of the pods of a workload of each kind: a Deployment adds the hash of its ReplicaSet,
# a StatefulSet and a CloudNativePG Cluster add a number, and a CronJob adds the time of its Job.
_PODS: Final[dict[str, str]] = {
    "Deployment": f"$workload-{_SUFFIX_CHAR}+-{_POD_SUFFIX}",
    "StatefulSet": "$workload-[0-9]+",
    "DaemonSet": f"$workload-{_POD_SUFFIX}",
    "Job": f"$workload-{_POD_SUFFIX}",
    "CronJob": f"$workload-[0-9]+-{_POD_SUFFIX}",
    "Cluster": "$workload-[0-9]+",
}


def _pods(spec: ServiceSpec) -> str:
    """The pattern of the names of the pods of the workload."""
    return spec.pods or _PODS[spec.kind]


# What divides a latency of each unit into seconds.
_PER_SECOND: Final[dict[str, str]] = {"s": "", "ms": " / 1000", "us": " / 1000000"}
_STEP: Final = "$__rate_interval"
# The Min step of the budget chart: each point reads the whole window.
_BUDGET_STEP: Final = "15m"
_HOURS_PER_DAY: Final = 24
_PERCENT: Final = Decimal(100)
_NBSP: Final = "\u00a0"
_TIMES: Final = "\u00d7"
_GENERATED_TAG: Final = "generated"
_TAGS: Final[tuple[str, ...]] = ("sre", "service", _GENERATED_TAG)
_PROFILE_TITLES: Final[dict[str, str]] = {
    "process_cpu:cpu:nanoseconds:cpu:nanoseconds": "Profiles: CPU time",
    "memory:inuse_space:bytes:space:bytes": "Profiles: memory in use",
}


# kube-state-metrics names a Job label `label_<key>` and a Job annotation `annotation_<key>`,
# each key with an underscore in place of each character that is no letter, digit or underscore.
_KSM_UNSAFE: Final = re.compile(r"[^A-Za-z0-9_]")


def _ksm(prefix: str, key: str) -> str:
    """The name that kube-state-metrics gives the Job label or annotation `key`."""
    return prefix + _KSM_UNSAFE.sub("_", key)


_ROW_LABEL: Final = _ksm("label_", COMPONENT_LABEL)
_OWNER_LABEL: Final = _ksm("label_", OWNER_LABEL)
_REPO_LABEL: Final = _ksm("label_", REPO_LABEL)
_ITEM_LABEL: Final = _ksm("label_", ITEM_LABEL)
_BRANCH_ANNOTATION: Final = _ksm("annotation_", BRANCH_ANNOTATION)
_WORKTREE_ANNOTATION: Final = _ksm("annotation_", WORKTREE_ANNOTATION)
# The Jobs of the Service, the Jobs of the selected repository and item (the option All matches
# a Job with no such label), and the Jobs that those two select by name.
_JOB_SERIES: Final = f'namespace="{JOB_NAMESPACE}", job_name=~"$job"'
_JOB_OF_ITEM: Final = f'namespace="{JOB_NAMESPACE}", {_REPO_LABEL}=~"$repo", {_ITEM_LABEL}=~"$item"'
_JOB_SELECTION: Final = f"and on (job_name) kube_job_labels{{{_JOB_OF_ITEM}}}"
# The source field of each column of the Service jobs table, in the order of the columns, and the
# pattern that keeps only those fields of the joined frames.
_JOB_COLUMNS: Final = (
    ("job_name", "job"),
    (_ROW_LABEL, "row"),
    (_OWNER_LABEL, "owner"),
    (_REPO_LABEL, "repo"),
    (_ITEM_LABEL, "item"),
    (_BRANCH_ANNOTATION, "branch"),
    (_WORKTREE_ANNOTATION, "worktree"),
    ("Value #C", "state"),
    ("Value #D", "start time"),
    ("Value #E", "duration"),
)
_JOB_FIELDS: Final = "^(" + "|".join(source for source, _ in _JOB_COLUMNS) + ")$"
_JOBS_TITLE: Final = "Service jobs: branch, worktree and state"
_WORK_LOG_TITLE: Final = "Work log: lines of the selected job"
# The state of a Job as a number, and its word and its Grafana color name.
_JOB_STATES: Final[tuple[tuple[str, str, str], ...]] = (
    ("0", "waiting", GRAFANA_WARN),
    ("1", "succeeded", GRAFANA_TEXT),
    ("2", "failed", GRAFANA_FAIL),
    ("3", "running", GRAFANA_TEXT),
)


@dataclass(frozen=True)
class _Annotation:
    """One Prometheus annotation query: a vertical line on each chart (C8)."""

    name: str
    expr: str
    title_format: str
    step: str = ""


# The syncs of the Applications that this project deploys, and the critical alerts that fire
# (#5261). `argocd_app_sync_total` counts a self-heal sync too.
_ANNOTATIONS: Final = (
    _Annotation(
        "Deploys",
        'sum by (name) (increase(argocd_app_sync_total{phase="Succeeded", name=~"devops|llm"}[2m]))'
        " > 0",
        "{{name}} sync",
        "60s",
    ),
    _Annotation(
        "Incidents",
        'ALERTS{alertstate="firing", severity="critical"}',
        "{{alertname}}",
    ),
)


@dataclass(frozen=True)
class _Line:
    """One line of a time series: its legend name, its query, its color and its dash. A
    reference line is a constant or a limit, drawn 1 px in the style `dots`."""

    name: str
    expr: str
    color: str
    dash: tuple[int, ...] = ()
    reference: bool = False


@dataclass(frozen=True)
class _Resource:
    """The names, the query of the use and the axis of one resource of the containers of the
    workload: `title` starts a title, and `name` goes in a sentence."""

    title: str
    name: str
    use: str
    unit: str
    axis: str


_RESOURCES: Final[dict[str, _Resource]] = {
    "memory": _Resource(
        title="Memory",
        name="memory",
        use="container_memory_working_set_bytes{$containers}",
        unit="bytes",
        axis="Memory (bytes)",
    ),
    "cpu": _Resource(
        title="CPU",
        name="CPU",
        use=f"rate(container_cpu_usage_seconds_total{{$containers}}[{_STEP}])",
        unit="short",
        axis="CPU (cores)",
    ),
}
_CONTAINERS: Final = 'namespace="$namespace", pod=~"$pods", container!=""'
# kube-state-metrics gives the limits and the requests of a regular container and of an init
# container in two families, and the running state of a container in its own family (#10493).
_RESOURCE_SERIES: Final = (
    'kube_pod_{family}container_resource_{kind}{{namespace="$namespace", pod=~"{pods}", '
    'resource="{resource}"}}'
)
_FAMILIES: Final[tuple[str, ...]] = ("", "init_")
_RUNNING: Final = "kube_pod_{family}container_status_running == 1"
_CONTAINER_LABELS: Final = "namespace, pod, container"


def _number(value: Decimal) -> str:
    """A number as PromQL and a legend write it: no exponent and no trailing zero."""
    return format(value.normalize(), "f")


def _px(token: str) -> float:
    """The width in px of a chart stroke token, such as `1.5px`."""
    return float(str(tokens("light")[token]).removesuffix("px"))


def _series_colors() -> tuple[str, str, str]:
    """The colors of series 1, 2 and 3: the token hex of `color.data.cat.1` and `cat.2`, which
    are the same in both themes, and the Grafana color `text`."""
    values = tokens("light")
    return str(values["color-data-cat-1"]), str(values["color-data-cat-2"]), GRAFANA_TEXT


def _series(index: int, name: str, expr: str) -> _Line:
    """Series `index` (0, 1 or 2) of a chart with its color and its dash."""
    return _Line(name, expr, _series_colors()[index], _SERIES_DASHES[index])


def _single(name: str, expr: str) -> _Line:
    """The one series of a chart, in `text` (a single series uses `color.fg`)."""
    return _Line(name, expr, GRAFANA_TEXT)


def _reference(name: str, value: Decimal, color: str) -> _Line:
    """A constant reference line, such as a page line or a limit (C14)."""
    return _Line(name, f"vector({_number(value)})", color, _REFERENCE_DASH, reference=True)


def _limit(name: str, expr: str) -> _Line:
    """A reference line that a query gives, such as a resource limit."""
    return _Line(name, expr, GRAFANA_FAIL, _REFERENCE_DASH, reference=True)


def _counter_increase(selector: str, window: str) -> str:
    """The increase of a counter over `window` that counts the first value of a series that starts
    in `window` (#10421). `increase` gives 0 for the first sample of a new series, so a series
    absent from the preceding window adds its `first_over_time`. The `or` arms keep a series that
    has one sample, which `increase` does not give."""
    increase = f"increase({selector}[{window}])"
    first = f"first_over_time({selector}[{window}])"
    new = f"{first} unless last_over_time({selector}[{window}] offset {window})"
    return f"({increase} + ({new})) or ({new}) or {increase} or {first} * 0"


def _share(failed: str, total: str) -> str:
    """The share of `failed` in `total`. With requests and no failed request, the failed count is
    the zero of the requests, not a constant."""
    return f"({failed} or {total} * 0) / {total}"


class _Queries:
    """The PromQL of the SLO and the golden signals of one spec."""

    def __init__(self, spec: ServiceSpec) -> None:
        self._spec = spec
        self._failed = f"{spec.requests[:-1]}, {spec.errors}}}"

    def _sum(self, function: str, selector: str, window: str) -> str:
        if function == "increase":
            return f"sum({_counter_increase(selector, window)})"
        return f"sum({function}({selector}[{window}]))"

    @staticmethod
    def _with_window(expr: str, window: str) -> str:
        """Substitute any Sloth window placeholder in `expr` with `window`."""
        return expr.replace("{{.window}}", window)

    def error_ratio(self, window: str, function: str = "increase") -> str:
        """The share of the requests that failed in `window`."""
        if self._spec.good_events is not None and self._spec.valid_events is not None:
            good = self._with_window(self._spec.good_events, window)
            valid = self._with_window(self._spec.valid_events, window)
            return f"(1 - ({good}) / ({valid}))"
        total = self._sum(function, self._spec.requests, window)
        failed = self._sum(function, self._failed, window)
        return _share(failed, total)

    def sli(self) -> str:
        """The share of the requests that succeeded over the SLO window."""
        return f"1 - {self.error_ratio(self._spec.window)}"

    def budget_left(self) -> str:
        """The share of the error budget that is left over the SLO window."""
        return f"1 - {self.error_ratio(self._spec.window)} / {_number(self._spec.budget)}"

    def burn_rate(self, window: str) -> str:
        """How fast the requests of `window` spend the budget: 1 spends it in the SLO window."""
        return f"{self.error_ratio(window)} / {_number(self._spec.budget)}"

    def total_events(self, window: str) -> str:
        """Total valid events in `window`, used for the low-sample alert guard."""
        if self._spec.valid_events is not None:
            return self._with_window(self._spec.valid_events, window)
        return self._sum("increase", self._spec.requests, window)

    def recorded_burn_rate(self, window: str) -> str:
        """The query of the burn rate chart over `window`, which reads the recording rules."""
        if not self._spec.variables:
            return _record(self._spec, "burn_rate", window)
        return f"{self._recorded_error_ratio(window)} / {_number(self._spec.budget)}"

    def recorded_budget_left(self) -> str:
        """The query of the budget chart, which reads the recording rules."""
        if not self._spec.variables:
            return _record(self._spec, "budget_left", self._spec.window)
        ratio = self._recorded_error_ratio(self._spec.window)
        return f"1 - {ratio} / {_number(self._spec.budget)}"

    def _recorded_error_ratio(self, window: str) -> str:
        """The share of the failed requests in the records of `window` that the variables
        select."""
        sums: dict[str, str] = {}
        for kind, (_, matchers) in self._spec.selectors().items():
            selected = ", ".join(matcher.text for matcher in matchers if matcher.variable)
            sums[kind] = f"sum({_record(self._spec, kind, window)}{{{selected}}})"
        return _share(sums["failed_requests"], sums["requests"])

    def latency(self, quantile: str) -> str:
        buckets = f"sum by (le) (rate({self._spec.latency}[{_STEP}]))"
        return f"histogram_quantile({quantile}, {buckets}){_PER_SECOND[self._spec.latency_unit]}"

    def mean_latency(self) -> str:
        """The sum of the latencies over their count, from the `_sum` and the `_count` of the
        histogram that `latency` names."""
        name, brace, matchers = self._spec.latency.partition("{")
        base = name.removesuffix("_bucket")
        total, count = (
            self._sum("rate", f"{base}{suffix}{brace}{matchers}", _STEP)
            for suffix in ("_sum", "_count")
        )
        return f"{total} / {count}{_PER_SECOND[self._spec.latency_unit]}"

    def traffic(self) -> str:
        if self._spec.valid_events is not None and "requests" not in self._spec.model_fields_set:
            return self._with_window(self._spec.valid_events, _STEP)
        return self._sum("rate", self._spec.requests, _STEP)

    def _running_series(self, kind: str, resource: str) -> str:
        """The requests or the limits of `resource` of the containers that run, regular and init."""
        pods = _pods(self._spec)
        return " or ".join(
            f"{_RESOURCE_SERIES.format(family=family, kind=kind, pods=pods, resource=resource)}"
            f" and on ({_CONTAINER_LABELS}) ({_RUNNING.format(family=family)})"
            for family in _FAMILIES
        )

    def resource_series(self, kind: str, resource: str) -> str:
        """The sum of the requests or the limits of `resource` of the containers that run."""
        return f"sum({self._running_series(kind, resource)})"

    def _use(self, resource: str) -> str:
        """The series of the use of `resource` by each container of the workload."""
        containers = Template(_CONTAINERS).safe_substitute(pods=_pods(self._spec))
        return Template(_RESOURCES[resource].use).safe_substitute(containers=containers)

    def use(self, resource: str) -> str:
        """The use of `resource` by the workload's containers."""
        return f"sum({self._use(resource)})"

    def saturation(self, resource: str) -> str:
        """The highest share of its limit of `resource` that a container of the workload uses."""
        limits = self._running_series("limits", resource)
        return (
            f"max(sum by (pod, container) ({self._use(resource)}) "
            f"/ sum by (pod, container) ({limits}))"
        )


class _Ids:
    """The panel ids of one dashboard, in the order of the panels."""

    def __init__(self) -> None:
        self._last = 0

    def next(self) -> int:
        self._last += 1
        return self._last


def _grid(size: tuple[int, int]) -> dashboard_models.GridPos:
    """A grid size; the dashboard builder puts the panel in the next free place."""
    width, height = size
    return dashboard_models.GridPos(w=width, h=height)


def _override(line: _Line, stroke: float) -> list[dashboard_models.DynamicConfigValue]:
    """The color, dash and width of one line (C14)."""
    style: dict[str, Any] = {"fill": "solid"}
    if line.dash:
        style = {"fill": "dot" if line.reference else "dash", "dash": list(line.dash)}
    return [
        dashboard_models.DynamicConfigValue(
            id_val="color", value={"mode": "fixed", "fixedColor": line.color}
        ),
        dashboard_models.DynamicConfigValue(id_val="custom.lineStyle", value=style),
        dashboard_models.DynamicConfigValue(id_val="custom.lineWidth", value=stroke),
    ]


def _fixed(color: str) -> dashboard_builders.FieldColor:
    return (
        dashboard_builders.FieldColor()
        .mode(dashboard_models.FieldColorModeId.FIXED)
        .fixed_color(color)
    )


def _thresholds(steps: Sequence[tuple[Decimal | None, str]]) -> dashboard_builders.ThresholdsConfig:
    """Absolute thresholds: the color of the lowest step, then each value and its color."""
    return (
        dashboard_builders.ThresholdsConfig()
        .mode(dashboard_models.ThresholdsMode.ABSOLUTE)
        .steps(
            [
                dashboard_models.Threshold(
                    value=None if value is None else float(value), color=color
                )
                for value, color in steps
            ]
        )
    )


@dataclass(frozen=True)
class _Chart:
    """A time series: its title, description, unit, axis title and lines."""

    title: str
    description: str
    unit: str
    axis: str
    lines: tuple[_Line, ...]
    soft_min: bool = False
    maximum: Decimal | None = None
    interval: str | None = None


def _query(line: _Line, ref_id: str) -> prometheus.Dataquery:
    return prometheus.Dataquery().expr(line.expr).legend_format(line.name).ref_id(ref_id)


def _chart(chart: _Chart, ids: _Ids, size: tuple[int, int] = _CHART) -> Builder[Any]:
    """A time series in the form of the chart rules: lines of 1.5 px with no fill, y from 0
    (or a soft 0 for a level that can fall under it), a list legend and one unit (C4 to C8)."""
    data_stroke = _px("chart-stroke-data")
    reference_stroke = _px("chart-stroke-reference")
    panel = (
        timeseries_builders.Panel()
        .id(ids.next())
        .title(chart.title)
        .description(chart.description)
        .datasource(_PROMETHEUS)
        .grid_pos(_grid(size))
        .unit(chart.unit)
        .no_value(_NO_VALUE)
        .axis_label(chart.axis)
        .color_scheme(_fixed(GRAFANA_TEXT))
        .draw_style(common.GraphDrawStyle.LINE)
        .line_width(data_stroke)
        .fill_opacity(0)
        .show_points(common.VisibilityMode.NEVER)
        .legend(
            common_builders.VizLegendOptions()
            .display_mode(common.LegendDisplayMode.LIST)
            .placement(common.LegendPlacement.BOTTOM)
            .show_legend(True)
        )
        .tooltip(
            common_builders.VizTooltipOptions()
            .mode(common.TooltipDisplayMode.MULTI)
            .sort(common.SortOrder.NONE)
        )
    )
    panel = panel.axis_soft_min(0) if chart.soft_min else panel.min(0)
    if chart.maximum is not None:
        panel = panel.max(float(chart.maximum))
    if chart.interval is not None:
        panel = panel.interval(chart.interval)
    for index, line in enumerate(chart.lines):
        stroke = reference_stroke if line.reference else data_stroke
        panel = panel.with_target(_query(line, chr(ord("A") + index)))
        panel = panel.override_by_name(line.name, _override(line, stroke))
    return panel


@dataclass(frozen=True)
class _Tile:
    """A stat: its title, description, query, unit, decimals and threshold steps."""

    title: str
    description: str
    expr: str
    unit: str
    decimals: int
    steps: tuple[tuple[Decimal | None, str], ...] = ((None, GRAFANA_TEXT),)
    no_value: str = ""


def _tile(tile: _Tile, ids: _Ids, size: tuple[int, int] = _TILE) -> Builder[Any]:
    """A stat with a 36 px number in the color of its state (C12 a)."""
    panel = (
        stat.Panel()
        .id(ids.next())
        .title(tile.title)
        .description(tile.description)
        .datasource(_PROMETHEUS)
        .grid_pos(_grid(size))
        .unit(tile.unit)
        .decimals(tile.decimals)
        .color_scheme(
            dashboard_builders.FieldColor().mode(dashboard_models.FieldColorModeId.THRESHOLDS)
        )
        .thresholds(_thresholds(tile.steps))
        .color_mode(common.BigValueColorMode.VALUE)
        .graph_mode(common.BigValueGraphMode.NONE)
        .text_mode(common.BigValueTextMode.VALUE)
        .justify_mode(common.BigValueJustifyMode.CENTER)
        .text(common_builders.VizTextDisplayOptions().value_size(_TILE_VALUE_SIZE))
        .reduce_options(common_builders.ReduceDataOptions().calcs(["lastNotNull"]))
        .with_target(prometheus.Dataquery().expr(tile.expr).instant().ref_id("A"))
        .no_value(tile.no_value or _NO_VALUE)
    )
    return panel


def _percent(value: Decimal) -> str:
    """A share as text: `99.9 %`, with a no-break space before the sign."""
    return f"{_number(value * _PERCENT)}{_NBSP}%"


def _times(value: Decimal) -> str:
    """A multiplier as text: `14.4×`."""
    return f"{_number(value)}{_TIMES}"


def _page_rate(spec: ServiceSpec, hours: int, share: Decimal) -> Decimal:
    """The burn rate at which a window of `hours` spends `share` of the budget."""
    return share * spec.slo_window_days * _HOURS_PER_DAY / hours


def _slo_tiles(spec: ServiceSpec, queries: _Queries, ids: _Ids) -> Iterator[Builder[Any]]:
    """The four SLO tiles: the target, the SLI, the budget left and the burn rate now."""
    days = spec.slo_window_days
    budget_warn_sli = 1 - (1 - _BUDGET_WARN) * spec.budget
    page = _page_rate(spec, *_PAGE_WINDOWS[0][1:])
    slo_source = (
        str(spec.sloth_spec)
        if spec.sloth_spec is not None
        else "k8s/monitoring/dashboards/services.toml"
    )
    failure_rule = (
        "Good events and valid events define the failing share."
        if spec.good_events is not None
        else f"A failed request has a code that matches {spec.errors}."
    )
    yield _tile(
        _Tile(
            title=f"SLO: target over {days} days",
            description=(
                f"The share of the requests that must succeed over the last {days} days. "
                f"The owner of the service sets it in {slo_source}."
            ),
            expr=f"vector({_number(spec.slo_target)})",
            unit="percentunit",
            decimals=1,
        ),
        ids,
    )
    yield _tile(
        _Tile(
            title="SLI: successful requests",
            description=(
                f"The share of the requests of the last {days} days that did not fail. "
                f"{failure_rule} Red: under the SLO. "
                f"Orange: less than {_percent(_BUDGET_WARN)} of the error budget is left."
            ),
            expr=queries.sli(),
            unit="percentunit",
            decimals=3,
            steps=(
                (None, GRAFANA_FAIL),
                (spec.slo_target, GRAFANA_WARN),
                (budget_warn_sli, GRAFANA_TEXT),
            ),
            no_value="No requests in range",
        ),
        ids,
    )
    yield _tile(
        _Tile(
            title=f"Error budget: left over {days} days",
            description=(
                f"The share of the error budget of the last {days} days that the failed "
                f"requests did not spend. The budget is {_percent(spec.budget)} of the requests. "
                f"Orange: less than {_percent(_BUDGET_WARN)} is left. Red: the budget is spent."
            ),
            expr=queries.budget_left(),
            unit="percentunit",
            decimals=1,
            steps=((None, GRAFANA_FAIL), (Decimal(0), GRAFANA_WARN), (_BUDGET_WARN, GRAFANA_TEXT)),
            no_value="No requests in range",
        ),
        ids,
    )
    yield _tile(
        _Tile(
            title="Burn rate: last hour",
            description=(
                "How fast the requests of the last hour spend the error budget. At 1x the "
                f"budget lasts {days} days. Orange: faster than 1x. Red: at the page line "
                f"{_times(page)}, which spends 2 % of the budget in one hour."
            ),
            expr=queries.burn_rate(_PAGE_WINDOWS[0][0]),
            unit="x",
            decimals=1,
            steps=((None, GRAFANA_TEXT), (_EVEN_BURN, GRAFANA_WARN), (page, GRAFANA_FAIL)),
            no_value="No requests in range",
        ),
        ids,
    )


def _record(spec: ServiceSpec, name: str, window: str) -> str:
    """The Prometheus recorded metric `name` of `spec` over `window`."""
    safe_uid = re.sub(r"[^a-zA-Z0-9_]", "_", spec.uid)
    return f"slo:{safe_uid}_{name}:{window}"


def _fixed_rules(spec: ServiceSpec) -> list[dict[str, str]]:
    """The burn rate of each page window and the budget left, of the service of `spec`."""
    queries = _Queries(spec)
    rules = [
        {"record": queries.recorded_burn_rate(window), "expr": queries.burn_rate(window)}
        for window, _hours, _share_of_budget in _PAGE_WINDOWS
    ]
    rules.append({"record": queries.recorded_budget_left(), "expr": queries.budget_left()})
    return rules


def _variable_rules(spec: ServiceSpec) -> list[dict[str, str]]:
    """The requests and the failed requests of each window, summed by the labels of the variable
    matchers. A chart filters them by the selected values, because a rule cannot read a Grafana
    variable (#7977)."""
    rules: list[dict[str, str]] = []
    for window in (*(window for window, _, _ in _PAGE_WINDOWS), spec.window):
        for kind, (metric, matchers) in spec.selectors().items():
            labels = ", ".join(dict.fromkeys(m.label for m in matchers if m.variable))
            fixed = ", ".join(m.text for m in matchers if not m.variable)
            expr = f"sum by ({labels}) ({_counter_increase(f'{metric}{{{fixed}}}', window)})"
            rules.append({"record": _record(spec, kind, window), "expr": expr})
    return rules


def _alert_prefix(uid: str) -> str:
    """CamelCase alert prefix derived from a service dashboard UID."""
    return "".join(part.capitalize() for part in re.split(r"[^a-zA-Z0-9]+", uid) if part)


def _burn_rate_alert_rules(spec: ServiceSpec) -> list[dict[str, Any]]:
    """Multiwindow google-28d burn-rate alert rules for `spec` (#9141)."""
    queries = _Queries(spec)
    prefix = _alert_prefix(spec.uid)
    alerts: list[dict[str, Any]] = []
    for row in SLO_BURN_RATE_ROWS:
        threshold = _number(row.burn_rate)
        long_expr = f"{queries.burn_rate(row.long_window)} > {threshold}"
        short_expr = f"{queries.burn_rate(row.short_window)} > {threshold}"
        guard = f"({queries.total_events(row.long_window)} >= {SLO_MIN_EVENTS})"
        annotations: dict[str, str] = {
            "summary": (
                f"{spec.title} burn rate above {threshold}x ({row.long_window}/{row.short_window})"
            ),
            "description": (
                f"{spec.uid} is burning its {spec.slo_window_days}d error budget faster than "
                f"{threshold}x over both {row.long_window} and {row.short_window} windows."
            ),
        }
        if spec.runbook_url:
            annotations["runbook_url"] = spec.runbook_url
        alerts.append(
            {
                "alert": f"{prefix}BurnRate{row.alert_suffix}",
                "expr": f"({long_expr} and {short_expr}) and {guard}",
                "labels": {"severity": row.severity, "service": spec.uid},
                "annotations": annotations,
            }
        )
    return alerts


def burn_rate_rules(spec: ServiceSpec) -> dict[str, Any]:
    """The Prometheus recording (and optional burn-rate alert) rules backing `spec`."""
    safe_uid = re.sub(r"[^a-zA-Z0-9_]", "_", spec.uid)
    rules = _variable_rules(spec) if spec.variables else _fixed_rules(spec)
    groups: list[dict[str, Any]] = [{"name": f"{safe_uid}_burn_rate", "rules": rules}]
    if spec.burn_rate_alerts:
        groups.append(
            {"name": f"{safe_uid}_burn_rate_alerts", "rules": _burn_rate_alert_rules(spec)}
        )
    rules_doc: dict[str, Any] = {"groups": groups}
    if spec.variables:
        return rules_doc
    filled: dict[str, Any] = _fill_in(rules_doc, spec)
    return filled


def burn_rate_rules_yaml(spec: ServiceSpec) -> str:
    """The YAML rendering of `burn_rate_rules(spec)` with a trailing newline."""
    return yaml.safe_dump(burn_rate_rules(spec), sort_keys=False)


def _burn_chart(spec: ServiceSpec, queries: _Queries) -> _Chart:
    """The 1 h and 6 h burn rates against their page lines, and the 1x pace (C12 c)."""
    lines: list[_Line] = []
    pages: list[_Line] = []
    for index, (window, hours, share) in enumerate(_PAGE_WINDOWS):
        rate = _page_rate(spec, hours, share)
        lines.append(_series(index, f"{hours} h burn rate", queries.recorded_burn_rate(window)))
        pages.append(
            _reference(f"Page line of the {hours} h burn: {_times(rate)}", rate, GRAFANA_FAIL)
        )
    pace = _reference(f"Budget pace: {_times(_EVEN_BURN)}", _EVEN_BURN, GRAFANA_TEXT)
    return _Chart(
        title="Burn rate: 1 h and 6 h windows",
        description=(
            "How fast the failed requests spend the error budget. Compare the 1 h line only with "
            "its page line, and the 6 h line only with its page line. At the 1x pace the budget "
            f"lasts {spec.slo_window_days} days."
        ),
        unit="x",
        axis=f"Burn rate ({_TIMES})",
        lines=(*lines, *pages, pace),
    )


def _budget_chart(spec: ServiceSpec, queries: _Queries) -> _Chart:
    """The budget left of the rolling window, with its warn line and its end (C12 b)."""
    days = spec.slo_window_days
    return _Chart(
        title=f"Error budget: left over the rolling {days} days",
        description=(
            f"Each point is the share of the error budget left of the {days} days before it. A "
            "steady burn at 1x keeps the line at 0 %. Under 0 % the failed requests spent more "
            "than the budget."
        ),
        unit="percentunit",
        axis="Budget left (%)",
        lines=(
            _single("Budget left", queries.recorded_budget_left()),
            _reference(f"Warn: {_percent(_BUDGET_WARN)} left", _BUDGET_WARN, GRAFANA_WARN),
            _reference("Budget spent", Decimal(0), GRAFANA_FAIL),
        ),
        soft_min=True,
        maximum=Decimal(1),
        interval=_BUDGET_STEP,
    )


def _latency(spec: ServiceSpec, queries: _Queries) -> _Chart:
    """The Latency chart: the three quantiles, or with `latency_mean` the mean."""
    # `latency` can hold failed requests, and then neither text may say "successful" (#10500).
    successful = "" if spec.latency_holds_failed else "successful "
    failed = ", failed requests included" if spec.latency_holds_failed else ""
    if spec.latency_mean:
        return _Chart(
            title=f"Latency: mean of {successful}requests",
            description=(
                f"The mean time to answer a request{failed}, from the sum and the count of the "
                "latency histogram. A mean does not show the slowest requests."
            ),
            unit="s",
            axis="Latency (s)",
            lines=(_single("Mean", queries.mean_latency()),),
        )
    answered = failed or " that did not fail"
    return _Chart(
        title=f"Latency: p50, p95 and p99 of {successful}requests",
        description=(
            f"The quantiles of the time to answer a request{answered}, from the "
            "buckets of the latency histogram. A quantile is in its bucket, so it is "
            "only as exact as the bucket bounds."
        ),
        unit="s",
        axis="Latency (s)",
        lines=tuple(
            _series(index, name, queries.latency(quantile))
            for index, (quantile, name) in enumerate(_QUANTILES)
        ),
    )


def _golden_signals(spec: ServiceSpec, queries: _Queries) -> tuple[_Chart, ...]:
    """Latency (when `latency_panel` is true), traffic, errors and saturation (C12 d)."""
    saturation = tuple(
        _series(index, _RESOURCES[resource].title, queries.saturation(resource))
        for index, resource in enumerate(spec.saturation)
    )
    charts: list[_Chart] = [_latency(spec, queries)] if spec.latency_panel else []
    charts.extend(
        (
            _Chart(
                title="Traffic: requests per second",
                description="The requests to the service each second, from the request counter.",
                unit="reqps",
                axis="Traffic (requests/s)",
                lines=(_single("Requests", queries.traffic()),),
            ),
            _Chart(
                title="Errors: share of failed requests",
                description=(
                    "The share of the requests that failed: "
                    f"{'good events and valid events define the failing share' if spec.good_events is not None else f'a code that matches {spec.errors}'}. "
                    f"Over the SLO line the service spends its budget faster than 1x."
                ),
                unit="percentunit",
                axis="Errors (% of requests)",
                lines=(
                    _single("Failed requests", queries.error_ratio(_STEP, "rate")),
                    _reference(f"SLO: {_percent(spec.budget)} can fail", spec.budget, GRAFANA_TEXT),
                ),
            ),
            _Chart(
                title="Saturation: highest share of a container limit",
                description=(
                    "For each resource, the highest share of its limit that one container of the "
                    "workload uses. At the limit, the kernel kills the container for memory and "
                    "throttles it for CPU."
                ),
                unit="percentunit",
                axis="Saturation (% of the limit)",
                lines=(*saturation, _reference("Limit", Decimal(1), GRAFANA_FAIL)),
            ),
        )
    )
    return tuple(charts)


def _capacity(spec: ServiceSpec, queries: _Queries, ids: _Ids) -> Iterator[Builder[Any]]:
    """The use, request and limit of each resource, and its headroom as a number (C12 f)."""
    for resource in spec.saturation:
        found = _RESOURCES[resource]
        use = queries.use(resource)
        limit = queries.resource_series("limits", resource)
        yield _chart(
            _Chart(
                title=f"{found.title}: use, request and limit",
                description=(
                    f"The {found.name} that the containers of the workload use and request, "
                    "and their limit, summed over the pods."
                ),
                unit=found.unit,
                axis=found.axis,
                lines=(
                    _series(0, "Use", use),
                    _series(1, "Request", queries.resource_series("requests", resource)),
                    _limit("Limit", limit),
                ),
            ),
            ids,
        )
    for resource in spec.saturation:
        found = _RESOURCES[resource]
        yield _tile(
            _Tile(
                title=f"Headroom: {found.name} under the limit",
                description=(
                    f"The {found.name} that the containers of the workload can use before they reach "
                    "their limits, summed over the pods."
                ),
                expr=f"{queries.resource_series('limits', resource)} - {queries.use(resource)}",
                unit=found.unit,
                decimals=1,
                no_value=f"No {found.name} usage in range" if resource == "cpu" else "",
            ),
            ids,
            _HALF_TILE,
        )


def _log_panel(
    ids: _Ids, title: str, description: str, expr: str, size: tuple[int, int]
) -> Builder[Any]:
    """A panel of the lines of the query `expr` of Loki, newest first."""
    return (
        logs.Panel()
        .id(ids.next())
        .title(title)
        .description(description)
        .datasource(_LOKI)
        .grid_pos(_grid(size))
        .no_value(_NO_VALUE)
        .show_time(True)
        .wrap_log_message(True)
        .enable_log_details(True)
        .sort_order(common.LogsSortOrder.DESCENDING)
        .dedup_strategy(common.LogsDedupStrategy.NONE)
        .with_target(loki.Dataquery().expr(expr).ref_id("A"))
    )


def _logs(spec: ServiceSpec, ids: _Ids) -> Iterator[Builder[Any]]:
    """The warnings and errors above all lines of the workload's pods (Loki)."""
    stream = f'{{namespace="$namespace"}} | pod=~"{_pods(spec)}"'
    panels = (
        (
            "Logs: warnings and errors",
            "The lines of the pods of the workload that Loki gives the level warn, error, "
            "critical, fatal or panic.",
            f'{stream} | detected_level=~"{_WARN_LEVELS}"',
            _WARN_LOGS,
        ),
        ("Logs: all lines", "All lines of the pods of the workload.", stream, _ALL_LOGS),
    )
    for title, description, expr, size in panels:
        yield _log_panel(ids, title, description, expr, size)


def _profiles(spec: ServiceSpec, ids: _Ids) -> Iterator[Builder[Any]]:
    """One flame graph for each profile type of the spec (Pyroscope)."""
    selector = '{service_namespace="$namespace", service_name="$workload"}'
    for profile in spec.profiles:
        yield (
            dashboard_builders.Panel()
            .type("flamegraph")
            .id(ids.next())
            .title(_PROFILE_TITLES[profile])
            .description(
                "Where the processes of the workload spend this resource over the time range, "
                "from the continuous profiles that Alloy sends to Pyroscope."
            )
            .datasource(_PYROSCOPE)
            .grid_pos(_grid(_PROFILE))
            .no_value(_NO_VALUE)
            .with_target(
                grafanapyroscope.Dataquery()
                .label_selector(selector)
                .profile_type_id(profile)
                .query_type("profile")
                .group_by([])
                .ref_id("A")
            )
        )


def _job_variables() -> list[Builder[Any]]:
    """The variables of the Job panels: the repository, the item and the Job, each read from the
    Jobs of the Service, each with the option All, which matches any value."""
    found: list[Builder[Any]] = []
    for name, label, key in (
        ("repo", "Repository", _REPO_LABEL),
        ("item", "Item", _ITEM_LABEL),
        ("job", "Job", "job_name"),
    ):
        found.append(
            dashboard_builders.QueryVariable(name)
            .label(label)
            .datasource(_PROMETHEUS)
            .query(f'label_values(kube_job_labels{{namespace="{JOB_NAMESPACE}"}}, {key})')
            .current(dashboard_models.VariableOption(selected=True, text="All", value="$__all"))
            .include_all(True)
            .all_value(".*")
            .refresh(dashboard_models.VariableRefresh.ON_DASHBOARD_LOAD)
            .sort(dashboard_models.VariableSort.ALPHABETICAL_ASC)
        )
    return found


def _job_state() -> str:
    """The state of each selected Job as a number: 3 while a pod runs, else 1 after a success,
    else 2 after a failure, else 0."""
    states = [
        f"(max by (job_name) ({family}{{{_JOB_SERIES}}} > 0) * 0 + {number})"
        for family, number in (
            ("kube_job_status_active", 3),
            ("kube_job_status_succeeded", 1),
            ("kube_job_status_failed", 2),
        )
    ]
    states.append(f"(max by (job_name) (kube_job_status_active{{{_JOB_SERIES}}}) * 0)")
    return f"({' or '.join(states)}) {_JOB_SELECTION}"


def _job_duration() -> str:
    """The seconds from the start of each selected Job to its completion, or to now while a pod
    of the Job runs."""
    ended = (
        f"kube_job_status_completion_time{{{_JOB_SERIES}}} "
        f"- on (job_name) kube_job_status_start_time{{{_JOB_SERIES}}}"
    )
    running = (
        f"(time() - kube_job_status_start_time{{{_JOB_SERIES}}}) "
        f"and on (job_name) (kube_job_status_active{{{_JOB_SERIES}}} > 0)"
    )
    return f"(max by (job_name) ({ended}) or max by (job_name) ({running})) {_JOB_SELECTION}"


def _job_queries() -> dict[str, str]:
    """The instant query of each source of the columns of the Service jobs table, by ref id: the
    labels of the Job, its annotations, its state, its start and its duration. Each query keeps
    the Jobs that `$repo`, `$item` and `$job` select."""
    labels = ", ".join(("job_name", _ROW_LABEL, _OWNER_LABEL, _REPO_LABEL, _ITEM_LABEL))
    annotations = ", ".join(("job_name", _BRANCH_ANNOTATION, _WORKTREE_ANNOTATION))
    start = f"max by (job_name) (kube_job_status_start_time{{{_JOB_SERIES}}} {_JOB_SELECTION})"
    return {
        "A": f'max by ({labels}) (kube_job_labels{{{_JOB_OF_ITEM}, job_name=~"$job"}})',
        "B": f"max by ({annotations}) (kube_job_annotations{{{_JOB_SERIES}}} {_JOB_SELECTION})",
        "C": _job_state(),
        # The table shows a time in milliseconds.
        "D": f"{start} * 1000",
        "E": _job_duration(),
    }


def _link(title: str, url: str, *, blank: bool = True) -> dashboard_models.DynamicConfigValue:
    """The data link of a column; a link to another site opens in a new tab."""
    return dashboard_models.DynamicConfigValue(
        id_val="links", value=[{"title": title, "url": url, "targetBlank": blank}]
    )


def _job_overrides(
    dashboard_uid: str, roadmap_api_url: str | None = None
) -> dict[str, list[dashboard_models.DynamicConfigValue]]:
    """The overrides of the columns of the Service jobs table, by column name: the links of the
    job, the item and the branch, the state words, the time and the duration. The job link sets
    `$job` to the job of the row, so the Work log shows its lines. The owner column holds the
    owner for the two GitHub links and is hidden."""
    repository = "https://github.com/${__data.fields.owner}/${__data.fields.repo}"
    mappings = [
        {
            "type": "value",
            "options": {
                number: {"text": word, "color": color, "index": index}
                for index, (number, word, color) in enumerate(_JOB_STATES)
            },
        }
    ]
    job_links = [
        {
            "title": "Show the work log of this job",
            "url": f"/d/{dashboard_uid}?${{__url_time_range}}&var-job=${{__value.raw}}",
            "targetBlank": False,
        }
    ]
    if roadmap_api_url:
        job_links.append(
            {
                "title": "Open the run record",
                "url": f"{roadmap_api_url}/api/v1/roadmap/runs/${{__value.raw}}"
                "?repo=${__data.fields.owner}/${__data.fields.repo}",
                "targetBlank": True,
            }
        )
    return {
        "job": [dashboard_models.DynamicConfigValue(id_val="links", value=job_links)],
        "item": [_link("Open the item", f"{repository}/issues/${{__value.raw}}")],
        "branch": [_link("Open the branch", f"{repository}/tree/${{__value.raw}}")],
        "owner": [dashboard_models.DynamicConfigValue(id_val="custom.hidden", value=True)],
        "state": [
            dashboard_models.DynamicConfigValue(id_val="mappings", value=mappings),
            dashboard_models.DynamicConfigValue(
                id_val="custom.cellOptions", value={"type": "color-text"}
            ),
        ],
        "start time": [dashboard_models.DynamicConfigValue(id_val="unit", value="dateTimeAsIso")],
        "duration": [dashboard_models.DynamicConfigValue(id_val="unit", value="s")],
    }


def _jobs_table(spec: ServiceSpec, ids: _Ids) -> Builder[Any]:
    """The table of the Jobs of the Service: one row for each Job, with the row of the Service,
    the repository, the item, the branch, the clone, the state, the start and the duration.
    The queries are instant and join on `job_name` (`_JOB_COLUMNS` names the source of each column)."""
    panel = (
        table_builders.Panel()
        .id(ids.next())
        .title(_JOBS_TITLE)
        .description(
            "The Service jobs table: each Job of the Service with its row, repository, item, "
            "branch, clone, state, start time and duration, from the series of kube-state-metrics. "
            "Select a job to show its lines in the Work log panel."
        )
        .datasource(_PROMETHEUS)
        .grid_pos(_grid(_JOBS_TABLE))
        .no_value(_NO_VALUE)
        .sort_by([common_builders.TableSortByFieldState().display_name("start time").desc(True)])
        .with_transformation(
            dashboard_models.DataTransformerConfig(
                id_val="joinByField", options={"byField": "job_name", "mode": "outer"}
            )
        )
        .with_transformation(
            dashboard_models.DataTransformerConfig(
                id_val="filterFieldsByName",
                options={"include": {"pattern": _JOB_FIELDS}},
            )
        )
        .with_transformation(
            dashboard_models.DataTransformerConfig(
                id_val="organize",
                options={
                    "renameByName": dict(_JOB_COLUMNS),
                    "indexByName": {
                        source: index for index, (source, _) in enumerate(_JOB_COLUMNS)
                    },
                },
            )
        )
    )
    for ref_id, expr in _job_queries().items():
        panel = panel.with_target(
            prometheus.Dataquery()
            .expr(expr)
            .ref_id(ref_id)
            .instant()
            .format(prometheus_models.PromQueryFormat.TABLE)
        )
    for name, properties in _job_overrides(spec.uid, spec.roadmap_api_url).items():
        panel = panel.override_by_name(name, properties)
    return panel


def _work_log(ids: _Ids) -> Builder[Any]:
    """The lines of the pods of the selected Job (Loki), in the namespace of the Jobs."""
    return _log_panel(
        ids,
        _WORK_LOG_TITLE,
        "The Work log panel: the lines that the pods of the job selected in the Service jobs "
        "table wrote. The option All shows the lines of every job.",
        f'{{namespace="{JOB_NAMESPACE}"}} | pod=~"$job.*"',
        _WORK_LOG,
    )


def _jobs_row(spec: ServiceSpec, ids: _Ids) -> Iterator[Builder[Any]]:
    """The row Service jobs: the table of the Jobs and the Work log of the selected Job."""
    yield dashboard_builders.Row("Service jobs").id(ids.next())
    yield _jobs_table(spec, ids)
    yield _work_log(ids)


def _collapsed(
    title: str, ids: _Ids, panels: Iterator[Builder[Any]], y: int | None
) -> dashboard_builders.Row:
    """A collapsed row with its panels. A row with no `y` goes under the panels above it; a
    collapsed row takes one grid line, so the next row has the `y` after it."""
    row = dashboard_builders.Row(title).id(ids.next())
    if y is not None:
        row = row.grid_pos(dashboard_models.GridPos(h=1, w=_GRID_WIDTH, x=0, y=y))
    for panel in panels:
        row = row.with_panel(panel)
    return row


def _variables(spec: ServiceSpec) -> list[Builder[Any]]:
    """The single-value variables of the namespace and the workload, on their spec values."""
    found: list[Builder[Any]] = []
    for name, label, query, value in (
        (
            "namespace",
            "Namespace",
            "label_values(kube_deployment_spec_replicas, namespace)",
            spec.namespace,
        ),
        (
            "workload",
            "Workload",
            'label_values(kube_deployment_spec_replicas{namespace="$namespace"}, deployment)',
            spec.workload,
        ),
    ):
        found.append(
            dashboard_builders.QueryVariable(name)
            .label(label)
            .datasource(_PROMETHEUS)
            .query(query)
            .current(dashboard_models.VariableOption(selected=True, text=value, value=value))
            .refresh(dashboard_models.VariableRefresh.ON_DASHBOARD_LOAD)
            .sort(dashboard_models.VariableSort.ALPHABETICAL_ASC)
        )
    return found


def _repo_tags(spec: ServiceSpec) -> tuple[str, ...]:
    """The tags that name the repository folder and the role of the dashboard (#9524)."""
    return (spec.repo, "slo") if spec.repo else ()


def _folder_link(repo: str) -> dashboard_builders.DashboardLink:
    """The one link to each dashboard of the repository folder, by the tag of the repository."""
    return (
        dashboard_builders.DashboardLink(f"{repo} dashboards")
        .type(dashboard_models.DashboardLinkType.DASHBOARDS)
        .tags([repo])
        .as_dropdown(True)
        .include_vars(True)
        .keep_time(True)
    )


def _builder(spec: ServiceSpec) -> dashboard_builders.Dashboard:
    """The SDK builder of the dashboard of `spec`, in the order of the layout."""
    queries = _Queries(spec)
    ids = _Ids()
    board = (
        dashboard_builders.Dashboard(spec.title)
        .uid(spec.uid)
        .description(spec.description)
        .tags([*_repo_tags(spec), *_TAGS])
        .time("now-24h", "now")
        .refresh("1m")
        .timezone("utc")
        .tooltip(dashboard_models.DashboardCursorSync.CROSSHAIR)
        .readonly()
    )
    if spec.repo:
        board = board.link(_folder_link(spec.repo))
    variables = [
        *(_variables(spec) if spec.variables else []),
        *(_job_variables() if spec.jobs else []),
    ]
    if variables:
        board = board.variables(variables)
    slo = f"Service level objective: {_percent(spec.slo_target)} over {spec.slo_window_days} days"
    board = board.with_row(dashboard_builders.Row(slo).id(ids.next()))
    for tile in _slo_tiles(spec, queries, ids):
        board = board.with_panel(tile)
    board = board.with_panel(_chart(_burn_chart(spec, queries), ids))
    board = board.with_panel(_chart(_budget_chart(spec, queries), ids))
    board = board.with_row(dashboard_builders.Row("Golden signals").id(ids.next()))
    for chart in _golden_signals(spec, queries):
        board = board.with_panel(_chart(chart, ids))
    if spec.jobs:
        for panel in _jobs_row(spec, ids):
            board = (
                board.with_row(panel)
                if isinstance(panel, dashboard_builders.Row)
                else board.with_panel(panel)
            )
    collapsed: list[tuple[str, Iterator[Builder[Any]]]] = [
        ("Capacity", _capacity(spec, queries, ids))
    ]
    if spec.logs:
        collapsed.append(("Logs", _logs(spec, ids)))
    if spec.profiles:
        collapsed.append(("Profiles", _profiles(spec, ids)))
    row_y: int | None = None
    for title, panels in collapsed:
        row = _collapsed(title, ids, panels, None if row_y is None else row_y + 1)
        board = board.with_row(row)
        # The dashboard builder gives each row a grid position.
        position = row.build().grid_pos
        row_y = position.y if position is not None else row_y
    return board


def _annotation(query: _Annotation) -> Any:
    """The classic JSON of the annotation `query`: a dotted line on every chart (C8)."""
    builder = (
        dashboard_builders.AnnotationQuery()
        .name(query.name)
        .datasource(_PROMETHEUS)
        .enable(True)
        .icon_color(GRAFANA_TEXT)
        .expr(query.expr)
        .title_format(query.title_format)
    )
    if query.step:
        builder = builder.step(query.step)
    return json.loads(JSONEncoder().encode(builder.build()))


def _fill_in(node: Any, spec: ServiceSpec) -> Any:
    """`node` with the namespace and the workload of `spec` in place of their variables."""
    if isinstance(node, str):
        return Template(node).safe_substitute(namespace=spec.namespace, workload=spec.workload)
    if isinstance(node, list):
        return [_fill_in(item, spec) for item in node]
    if isinstance(node, dict):
        return {key: _fill_in(value, spec) for key, value in node.items()}
    return node


def service_dashboard(spec: ServiceSpec) -> dict[str, Any]:
    """The classic dashboard JSON of `spec`, as the dashboard sidecar provisions it."""
    built: dict[str, Any] = json.loads(JSONEncoder().encode(_builder(spec).build()))
    built["annotations"] = {"list": [_annotation(query) for query in _ANNOTATIONS]}
    built["templating"] = {"list": built.get("templating", {}).get("list", [])}
    if spec.variables:
        return built
    filled: dict[str, Any] = _fill_in(built, spec)
    return filled


def dashboard_text(spec: ServiceSpec) -> str:
    """The text of the dashboard file of `spec`: sorted keys, two-space indent, a final newline."""
    return json.dumps(service_dashboard(spec), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def expected_outputs(spec_file: Path) -> list[tuple[Path, str]]:
    """Expected `(path, content)` pairs for every `[[service]]` spec in `spec_file`."""
    outputs: list[tuple[Path, str]] = []
    for spec in load_specs(spec_file):
        outputs.append((spec_file.with_name(f"{spec.uid}{DASHBOARD_SUFFIX}"), dashboard_text(spec)))
        outputs.append(
            (spec_file.with_name(f"{spec.uid}{RULES_SUFFIX}"), burn_rate_rules_yaml(spec))
        )
    return outputs


def write_dashboards(spec_file: Path) -> list[Path]:
    """Write `<uid>.json` and `<uid>-rules.yaml` next to `spec_file` for each of its specs."""
    written: list[Path] = []
    for path, content in expected_outputs(spec_file):
        path.write_text(content, encoding="utf-8")
        written.append(path)
    return written


def _has_generated_tag(path: Path) -> bool:
    """True when the dashboard JSON file at `path` has the `generated` tag."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError, UnicodeDecodeError, json.JSONDecodeError:
        return False
    if not isinstance(data, dict):
        return False
    tags = data.get("tags")
    return isinstance(tags, list) and _GENERATED_TAG in tags


def _is_generated_file(path: Path) -> bool:
    """True when `path` is a rule file or a dashboard JSON file with the `generated` tag."""
    if path.name.endswith(RULES_SUFFIX):
        return True
    return path.name.endswith(DASHBOARD_SUFFIX) and _has_generated_tag(path)


def check_dashboards(spec_file: Path) -> list[Path]:
    """Return drifted expected paths and orphan generated files in the spec folder.

    Orphan generated files are generated files in the folder of `spec_file` that no
    `[[service]]` table of `spec_file` produces, in sorted path order.
    """
    outputs = expected_outputs(spec_file)
    drifted: list[Path] = []
    for path, expected in outputs:
        if not path.is_file() or path.read_text(encoding="utf-8") != expected:
            drifted.append(path)
    expected_paths = {path for path, _ in outputs}
    orphans = [
        path
        for path in sorted(spec_file.parent.iterdir())
        if path.is_file() and path not in expected_paths and _is_generated_file(path)
    ]
    return drifted + orphans


def main(argv: Sequence[str] | None = None) -> None:
    """`make dashboards`: write the dashboard of each spec of the spec file."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("spec_file", type=Path)
    write_dashboards(parser.parse_args(argv).spec_file)


if __name__ == "__main__":
    main()
