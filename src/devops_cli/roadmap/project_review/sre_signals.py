"""Golden signals, capacity facts, and weekly toil aggregation for project reviews (#7350).

The saturation signal and the capacity facts of the Service read the namespaces of the review
(#10853), as the catalog copies of these facts do: only the review of the repository that owns
the namespace of the Service reads them. With no namespace, they send no read and give the reason.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from devops_cli.config.constants import CONST_ROADMAP_IMPLEMENT_RETRY_COMMENT
from devops_cli.github.repo_ref import RepoRef
from devops_cli.models.prometheus import PrometheusQueryResult
from devops_cli.prometheus.client import PrometheusClient
from devops_cli.roadmap.project_review.catalog import namespaces_value, utc_text
from devops_cli.roadmap.project_review.data import (
    CapacityFact,
    GoldenSignalFact,
    LatencyPercentiles,
    ProjectNamespaces,
    QueriedNumber,
    ReviewWindow,
    ToilCategoryCount,
    ToilCategoryKey,
    ToilReview,
    ToilWeek,
)

# DESIGN C9 sample-size thresholds for latency percentiles.
_P95_MIN_SAMPLES: Final[int] = 20
_P99_MIN_SAMPLES: Final[int] = 100
_SECONDS_PER_HOUR: Final[float] = 3600.0
_MINUTES_PER_HOUR: Final[float] = 60.0
_BYTES_PER_MIB: Final[float] = 1024.0 * 1024.0
_SERVICE_PODS: Final[str] = "roadmap-service-[a-z0-9]+-[a-z0-9]+"
# `{namespaces}` is the namespaces of the review. `str.format` fills it, as it fills `{repo}`.
_SERVICE_CONTAINERS: Final[str] = (
    f'namespace=~"{{namespaces}}", pod=~"{_SERVICE_PODS}", container!=""'
)

_LATENCY_COUNT_TEMPLATE: Final[str] = (
    'sum(increase(devops_cli_roadmap_row_seconds_count{{job="roadmap-service", '
    'container="service", repo="{repo}", result="success"}}[{window}]))'
)
_LATENCY_QUANTILE_TEMPLATE: Final[str] = (
    "histogram_quantile({quantile}, sum by (le) "
    '(rate(devops_cli_roadmap_row_seconds_bucket{{job="roadmap-service", '
    'container="service", repo="{repo}", result="success"}}[{window}])))'
)
_TRAFFIC_TEMPLATE: Final[str] = (
    'sum(rate(devops_cli_service_jobs_total{{job=~"roadmap-sweep|roadmap-metrics", '
    'repo="{repo}", result=~"success|error"}}[{window}] anchored))'
)
_ERRORS_TEMPLATE: Final[str] = (
    '(sum(increase(devops_cli_service_jobs_total{{job=~"roadmap-sweep|roadmap-metrics", '
    'repo="{repo}", result="error"}}[{window}] anchored)) '
    'or sum(increase(devops_cli_service_jobs_total{{job=~"roadmap-sweep|roadmap-metrics", '
    'repo="{repo}", result=~"success|error"}}[{window}] anchored)) * 0) '
    '/ sum(increase(devops_cli_service_jobs_total{{job=~"roadmap-sweep|roadmap-metrics", '
    'repo="{repo}", result=~"success|error"}}[{window}] anchored))'
)
# A container that restarts gets a second series with another `id`, so `max by (pod, container)`
# comes before each sum of the memory (#11793).
_SATURATION_TEMPLATE: Final[str] = (
    "max(max by (pod, container) (max_over_time(container_memory_working_set_bytes{{"
    f"{_SERVICE_CONTAINERS}}}}}[{{window}}])) / sum by (pod, container) "
    f'(kube_pod_container_resource_limits{{{{namespace=~"{{namespaces}}", pod=~"{_SERVICE_PODS}", '
    'resource="memory"}})) and on () '
    '(sum(increase(devops_cli_service_jobs_total{{job=~"roadmap-sweep|roadmap-metrics", '
    'repo="{repo}"}}[{window}] anchored)) >= 0)'
)

# A request or a limit of the Service containers. The first `str.format` fills the kind, the pods
# and the resource, and keeps `{namespaces}` for the read.
_SERVICE_RESOURCE: Final[str] = (
    'sum(kube_pod_container_resource_{kind}{{{{namespace=~"{{namespaces}}", pod=~"{pods}", '
    'resource="{resource}"}}}})'
)
_CAPACITY_QUERIES: Final[dict[str, tuple[str, str, str, str]]] = {
    "memory": (
        "bytes",
        "max_over_time(sum(max by (pod, container) (container_memory_working_set_bytes"
        f"{{{{{_SERVICE_CONTAINERS}}}}}))[{{window}}:5m])",
        _SERVICE_RESOURCE.format(kind="requests", pods=_SERVICE_PODS, resource="memory"),
        _SERVICE_RESOURCE.format(kind="limits", pods=_SERVICE_PODS, resource="memory"),
    ),
    "cpu": (
        "short",
        f"sum(rate(container_cpu_usage_seconds_total{{{{{_SERVICE_CONTAINERS}}}}}[{{window}}]))",
        _SERVICE_RESOURCE.format(kind="requests", pods=_SERVICE_PODS, resource="cpu"),
        _SERVICE_RESOURCE.format(kind="limits", pods=_SERVICE_PODS, resource="cpu"),
    ),
}

_WAITING_SOURCE: Final[str] = "devops roadmap inbox"
_HAND_STEPS_SOURCE: Final[str] = "listing.pending_person_count"
_RETRY_SOURCE: Final[str] = f"trusted `{CONST_ROADMAP_IMPLEMENT_RETRY_COMMENT}` comments"
_OTHER_SOURCE: Final[str] = "untracked manual work"
_OTHER_MISSING_REASON: Final[str] = "No automated source counts other manual owner work."
_INBOX_HISTORY_REASON: Final[str] = (
    "devops roadmap inbox keeps no history for weeks before the last week of the window."
)
_UNSET_MINUTES_REASON: Final[str] = (
    "roadmap.project_review.toil_minutes is not set; hours cannot be estimated."
)


def _float_sample(raw: str) -> float | None:
    try:
        parsed = float(raw)
    except ValueError:
        return None
    return parsed if math.isfinite(parsed) else None


def _latest_scalar(result: PrometheusQueryResult) -> float | None:
    values: list[float] = []
    for series in result.series:
        if not series.values:
            continue
        parsed = _float_sample(series.values[-1][1])
        if parsed is not None:
            values.append(parsed)
    return sum(values) if values else None


def _query_scalar(
    client: PrometheusClient,
    query: str,
    *,
    start_utc: str,
    end_utc: str,
    span: str,
) -> float | None:
    res = PrometheusQueryResult.from_range_response(
        client.query_range(query, start=start_utc, end=end_utc, step=span)
    )
    return _latest_scalar(res)


def build_latency_percentiles(
    *,
    sample_count: int,
    p50_value: float | None,
    p50_query: str,
    p95_value: float | None,
    p95_query: str,
    p99_value: float | None,
    p99_query: str,
) -> LatencyPercentiles:
    """Apply DESIGN C9 sample-size guards: omit p95 when n < 20 and p99 when n < 100 (#7350)."""
    p50 = QueriedNumber(value=p50_value, query=p50_query) if p50_value is not None else None
    if sample_count < _P95_MIN_SAMPLES:
        p95: QueriedNumber | None = None
        p95_reason = f"low sample (n={sample_count} < {_P95_MIN_SAMPLES})"
    elif p95_value is not None:
        p95 = QueriedNumber(value=p95_value, query=p95_query)
        p95_reason = ""
    else:
        p95 = None
        p95_reason = "no latency samples returned"

    if sample_count < _P99_MIN_SAMPLES:
        p99: QueriedNumber | None = None
        p99_reason = f"low sample (n={sample_count} < {_P99_MIN_SAMPLES})"
    elif p99_value is not None:
        p99 = QueriedNumber(value=p99_value, query=p99_query)
        p99_reason = ""
    else:
        p99 = None
        p99_reason = "no latency samples returned"

    return LatencyPercentiles(
        n=sample_count,
        p50=p50,
        p95=p95,
        p95_reason=p95_reason,
        p99=p99,
        p99_reason=p99_reason,
    )


def collect_golden_signals(
    client: PrometheusClient,
    *,
    repo: str,
    span: str,
    window: ReviewWindow,
    namespaces: ProjectNamespaces,
) -> list[GoldenSignalFact]:
    """Collect the four Service golden signals in DESIGN C12(d) order: latency, traffic, errors,
    saturation (#7350). The saturation reads the `namespaces` of the review, and with no
    namespace it sends no read and gives the reason (#10853). The `repo` label of a metric is the
    casefolded name of the repository."""
    start_utc, end_utc = utc_text(window.start), utc_text(window.end)

    label = RepoRef(repo).key
    count_q = _LATENCY_COUNT_TEMPLATE.format(repo=label, window=span)
    p50_q = _LATENCY_QUANTILE_TEMPLATE.format(quantile="0.5", repo=label, window=span)
    p95_q = _LATENCY_QUANTILE_TEMPLATE.format(quantile="0.95", repo=label, window=span)
    p99_q = _LATENCY_QUANTILE_TEMPLATE.format(quantile="0.99", repo=label, window=span)
    raw_count = _query_scalar(client, count_q, start_utc=start_utc, end_utc=end_utc, span=span)
    sample_count = max(0, round(raw_count)) if raw_count is not None else 0
    p50_val = _query_scalar(client, p50_q, start_utc=start_utc, end_utc=end_utc, span=span)
    p95_val = (
        _query_scalar(client, p95_q, start_utc=start_utc, end_utc=end_utc, span=span)
        if sample_count >= _P95_MIN_SAMPLES
        else None
    )
    p99_val = (
        _query_scalar(client, p99_q, start_utc=start_utc, end_utc=end_utc, span=span)
        if sample_count >= _P99_MIN_SAMPLES
        else None
    )
    latency_pct = build_latency_percentiles(
        sample_count=sample_count,
        p50_value=p50_val,
        p50_query=p50_q,
        p95_value=p95_val,
        p95_query=p95_q,
        p99_value=p99_val,
        p99_query=p99_q,
    )

    traffic_q = _TRAFFIC_TEMPLATE.format(repo=label, window=span)
    traffic_val = _query_scalar(client, traffic_q, start_utc=start_utc, end_utc=end_utc, span=span)

    errors_q = _ERRORS_TEMPLATE.format(repo=label, window=span)
    errors_val = _query_scalar(client, errors_q, start_utc=start_utc, end_utc=end_utc, span=span)

    saturation_q = _SATURATION_TEMPLATE.format(
        repo=label, window=span, namespaces=namespaces_value(namespaces.names)
    )
    saturation_val: float | None = None
    if namespaces.names:
        saturation_val = _query_scalar(
            client, saturation_q, start_utc=start_utc, end_utc=end_utc, span=span
        )
        saturation_reason = "" if saturation_val is not None else "no saturation series returned"
    else:
        saturation_reason = namespaces.missing(repo)

    return [
        GoldenSignalFact(
            signal="latency",
            unit="s",
            source="prometheus",
            query=p50_q,
            value=p50_val,
            latency=latency_pct,
            reason="" if p50_val is not None else "no latency series returned",
        ),
        GoldenSignalFact(
            signal="traffic",
            unit="reqps",
            source="prometheus",
            query=traffic_q,
            value=traffic_val,
            reason="" if traffic_val is not None else "no traffic series returned",
        ),
        GoldenSignalFact(
            signal="errors",
            unit="percentunit",
            source="prometheus",
            query=errors_q,
            value=errors_val,
            reason="" if errors_val is not None else "no error ratio series returned",
        ),
        GoldenSignalFact(
            signal="saturation",
            unit="percentunit",
            source="prometheus",
            query=saturation_q,
            value=saturation_val,
            reason=saturation_reason,
        ),
    ]


def _format_headroom(resource: str, use: float | None, limit: float | None) -> str:
    """Format headroom text as DESIGN C12(f) requires."""
    if use is None and limit is None:
        return f"No {resource} use or limit series returned."
    if limit is None or limit <= 0:
        return f"No {resource} limit set; headroom unavailable."
    if use is None:
        return f"No {resource} use series returned; headroom unavailable."
    remaining = limit - use
    pct = max(0.0, (remaining / limit) * 100.0) if remaining >= 0 else (remaining / limit) * 100.0
    if resource == "memory":
        rem_mib = remaining / _BYTES_PER_MIB
        lim_mib = limit / _BYTES_PER_MIB
        return f"{pct:.1f}% headroom ({rem_mib:.1f} MiB of {lim_mib:.1f} MiB limit)"
    return f"{pct:.1f}% headroom ({remaining:.3f} cores of {limit:.3f} cores limit)"


def collect_capacity_facts(
    client: PrometheusClient,
    *,
    span: str,
    window: ReviewWindow,
    namespaces: ProjectNamespaces,
) -> list[CapacityFact]:
    """Collect Service memory and CPU use, request, limit, and headroom text (DESIGN C12 f,
    #7350) in the `namespaces` of the review. With no namespace there is no fact and no read
    (#10853)."""
    if not namespaces.names:
        return []
    start_utc, end_utc = utc_text(window.start), utc_text(window.end)
    scope = namespaces_value(namespaces.names)
    facts: list[CapacityFact] = []
    for resource in ("memory", "cpu"):
        unit, use_tmpl, req_tmpl, lim_tmpl = _CAPACITY_QUERIES[resource]
        use_q = use_tmpl.format(window=span, namespaces=scope)
        req_q = req_tmpl.format(namespaces=scope)
        lim_q = lim_tmpl.format(namespaces=scope)
        use_val = _query_scalar(client, use_q, start_utc=start_utc, end_utc=end_utc, span=span)
        req_val = _query_scalar(client, req_q, start_utc=start_utc, end_utc=end_utc, span=span)
        lim_val = _query_scalar(client, lim_q, start_utc=start_utc, end_utc=end_utc, span=span)
        facts.append(
            CapacityFact(
                resource="memory" if resource == "memory" else "cpu",
                unit=unit,
                source="prometheus",
                use=QueriedNumber(value=use_val, query=use_q) if use_val is not None else None,
                request=QueriedNumber(value=req_val, query=req_q) if req_val is not None else None,
                limit=QueriedNumber(value=lim_val, query=lim_q) if lim_val is not None else None,
                headroom=_format_headroom(resource, use_val, lim_val),
            )
        )
    return facts


def _week_slices(window: ReviewWindow) -> list[tuple[str, datetime, datetime]]:
    """Split `[window.start, window.end]` into consecutive 7-day slices labeled by ISO week."""
    slices: list[tuple[str, datetime, datetime]] = []
    cursor = window.start
    while cursor < window.end:
        nxt = min(cursor + timedelta(days=7), window.end)
        iso_year, iso_week, _ = nxt.isocalendar()
        slices.append((f"{iso_year}-W{iso_week:02d}", cursor, nxt))
        cursor = nxt
    if not slices:
        iso_year, iso_week, _ = window.end.isocalendar()
        slices.append((f"{iso_year}-W{iso_week:02d}", window.start, window.end))
    return slices


def _parse_iso(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _count_in_slice(timestamps: Sequence[datetime], start: datetime, end: datetime) -> int:
    return sum(1 for ts in timestamps if start < ts <= end)


def _hand_steps_in_slice(
    listing_items: Sequence[Mapping[str, Any]], start: datetime, end: datetime
) -> int:
    total = 0
    for item in listing_items:
        if item.get("pull_request"):
            continue
        closed_at = _parse_iso(item.get("closed_at"))
        if closed_at is not None and start < closed_at <= end:
            raw = item.get("pending_person_count", 0)
            if isinstance(raw, int) and not isinstance(raw, bool):
                total += max(0, raw)
    return total


def _hours_of(count: int | None, toil_minutes: float | None) -> float | None:
    if count is None or toil_minutes is None:
        return None
    return round((count * toil_minutes) / _MINUTES_PER_HOUR, 2)


def _category_entry(
    *,
    category: ToilCategoryKey,
    label: str,
    source: str,
    count: int | None,
    toil_minutes: float | None,
    missing_count_reason: str,
) -> ToilCategoryCount:
    hours = _hours_of(count, toil_minutes)
    if count is None:
        reason = missing_count_reason
    elif toil_minutes is None:
        reason = _UNSET_MINUTES_REASON
    else:
        reason = ""
    return ToilCategoryCount(
        category=category,
        label=label,
        source=source,
        count=count,
        hours=hours,
        reason=reason,
    )


def evaluate_toil(
    *,
    window: ReviewWindow,
    toil_minutes: float | None = None,
    inbox_waiting_count: int | None = None,
    inbox_missing_reason: str = "",
    listing_items: Sequence[Mapping[str, Any]] | None = None,
    listing_missing_reason: str = "",
    retry_comment_times: Sequence[datetime] | None = None,
    retry_missing_reason: str = "",
) -> ToilReview:
    """Build weekly toil counts and estimated hours stacked from zero (DESIGN C12 e, #7350)."""
    slices = _week_slices(window)
    last_idx = len(slices) - 1
    hours_reason = "" if toil_minutes is not None else _UNSET_MINUTES_REASON
    estimate_label = (
        f"Estimate ({toil_minutes:g} min/step)"
        if toil_minutes is not None
        else "Estimate (unset toil_minutes)"
    )

    weeks: list[ToilWeek] = []
    for idx, (week_label, slice_start, slice_end) in enumerate(slices):
        if idx < last_idx:
            waiting_count: int | None = None
            waiting_reason = _INBOX_HISTORY_REASON
        else:
            waiting_count = inbox_waiting_count
            waiting_reason = (
                inbox_missing_reason or "devops roadmap inbox was not read for this review."
            )

        hand_count: int | None = (
            _hand_steps_in_slice(listing_items, slice_start, slice_end)
            if listing_items is not None
            else None
        )
        hand_reason = listing_missing_reason or "Issue listing was not read for this review."

        retry_count: int | None = (
            _count_in_slice(retry_comment_times, slice_start, slice_end)
            if retry_comment_times is not None
            else None
        )
        retry_reason = retry_missing_reason or "Issue comments were not read for this review."

        categories = [
            _category_entry(
                category="waiting_items",
                label="Waiting items",
                source=_WAITING_SOURCE,
                count=waiting_count,
                toil_minutes=toil_minutes,
                missing_count_reason=waiting_reason,
            ),
            _category_entry(
                category="hand_steps",
                label="Hand steps",
                source=_HAND_STEPS_SOURCE,
                count=hand_count,
                toil_minutes=toil_minutes,
                missing_count_reason=hand_reason,
            ),
            _category_entry(
                category="retry_commands",
                label="Retry commands",
                source=_RETRY_SOURCE,
                count=retry_count,
                toil_minutes=toil_minutes,
                missing_count_reason=retry_reason,
            ),
            ToilCategoryCount(
                category="other",
                label="Other",
                source=_OTHER_SOURCE,
                count=None,
                hours=None,
                reason=_OTHER_MISSING_REASON,
            ),
        ]

        known_hours = [entry.hours for entry in categories if entry.hours is not None]
        if toil_minutes is None:
            total_hours: float | None = None
            total_label = "unavailable"
            week_hours_reason = _UNSET_MINUTES_REASON
        elif known_hours:
            total_hours = round(sum(known_hours), 2)
            total_label = f"{total_hours:.2f} h (estimate)"
            week_hours_reason = ""
        else:
            total_hours = None
            total_label = "unavailable"
            week_hours_reason = "No toil category counts were available for this week."

        weeks.append(
            ToilWeek(
                week=week_label,
                start_utc=utc_text(slice_start),
                end_utc=utc_text(slice_end),
                baseline=0.0,
                categories=categories,
                total_hours=total_hours,
                total_label=total_label,
                estimate_label=estimate_label,
                hours_reason=week_hours_reason,
            )
        )

    return ToilReview(
        source=f"{_WAITING_SOURCE}; {_HAND_STEPS_SOURCE}; {_RETRY_SOURCE}",
        toil_minutes=toil_minutes,
        hours_reason=hours_reason,
        estimate_label=estimate_label,
        weeks=weeks,
    )
