"""Sloth SLO tables, 7-day stage SLI, incident triggers, and T10 postmortems (#4714)."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from devops_cli.config.settings import RoadmapIncidentTriggersConfig
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.http.egress import EgressLevel
from devops_cli.k8s.logql import execute_loki_query, parse_logql_query
from devops_cli.models.prometheus import PrometheusQueryResult, PrometheusSeries
from devops_cli.prometheus.client import PrometheusClient
from devops_cli.prometheus.slo_specs import SloSpec, event_count_query, load_slo_specs
from devops_cli.roadmap.incident import (
    _silence_matches_alert,
    fetch_alertmanager_silences,
    silence_time_span,
)
from devops_cli.roadmap.project_review.catalog import namespaces_value, utc_text
from devops_cli.roadmap.project_review.data import (
    STAGE_SLO,
    AlertSilenceFact,
    CapacityFact,
    FactStatus,
    GoldenSignalFact,
    IncidentActionItem,
    IncidentImpact,
    IncidentSection,
    IncidentTimelineEntry,
    ProjectNamespaces,
    QueriedNumber,
    ReviewWindow,
    SilenceReadFact,
    SloRow,
    SloStatus,
    SreReview,
)
from devops_cli.roadmap.project_review.git_read import Commit
from devops_cli.roadmap.project_review.sre_signals import (
    collect_capacity_facts,
    collect_golden_signals,
    evaluate_toil,
)
from devops_cli.roadmap.project_review.window import Tag, tags_in

DEFAULT_SLOS_SUBPATH: Final = ("k8s", "devops", "monitoring", "slos")
_REVERT_RE: Final = re.compile(r"^revert\b", re.IGNORECASE)
_ISSUE_REF_RE: Final = re.compile(r"#(\d+)\b")
_STAGE_GOOD_TEMPLATE: Final = 'sum(increase(devops_cli_roadmap_stage_total{{repo="{repo}", result=~"staged|needs_split"}}[{window}])) or vector(0)'
_STAGE_TOTAL_TEMPLATE: Final = (
    'sum(increase(devops_cli_roadmap_stage_total{{repo="{repo}", result!="skipped"}}[{window}]))'
)
# The namespaces of a caller that gives none, such as the error budget job: no namespace is read.
_NO_NAMESPACE: Final = ProjectNamespaces()
_ALERTS_QUERY: Final = 'ALERTS{alertstate="firing"}'
# Prometheus and kube-prometheus-stack fire `Watchdog` on purpose as a dead man's switch, so the
# review leaves it out of the incident timeline, the incident triggers and the firing series-hours.
_SKIPPED_ALERT_NAMES: Final[frozenset[str]] = frozenset({"Watchdog"})
_ONE_HOUR: Final = "1h"
_FIVE_MINUTES: Final = "5m"
_SECONDS_PER_HOUR: Final = 3600.0
_SECONDS_PER_MINUTE: Final = 60.0
_AT_RISK_LEFT_RATIO: Final = 0.25


def _collapse(expr: str) -> str:
    """Collapse internal whitespace in a rendered PromQL template."""
    return " ".join(expr.split())


def _render_sloth_query(template: str, span: str, repo: str) -> str:
    """The event count of a Sloth SLI query template over `span`, with `{repo}` filled by the
    `repo` label."""
    return _collapse(event_count_query(template, span).replace("{repo}", repo))


def _window_span(window: ReviewWindow) -> str:
    """Prometheus duration string covering the exact review window."""
    seconds = max(1, int((window.end - window.start).total_seconds()))
    return f"{seconds}s"


def _matching_series(result: PrometheusQueryResult, repo: str) -> list[PrometheusSeries]:
    """Keep series scoped to `repo` when a `repo` label is present; keep cluster series too."""
    if any("repo" in series.labels for series in result.series):
        return [series for series in result.series if series.labels.get("repo") == repo]
    return list(result.series)


def _float_sample(raw: str) -> float:
    parsed = float(raw)
    return parsed if math.isfinite(parsed) else 0.0


def _end_value(result: PrometheusQueryResult, repo: str) -> float | None:
    """Sum the latest sample across matching series for a full-window `query_range` answer."""
    series = _matching_series(result, repo)
    values = [_float_sample(item.values[-1][1]) for item in series if item.values]
    if not values:
        return None
    return sum(values)


def _series_by_timestamp(result: PrometheusQueryResult, repo: str) -> dict[float, float]:
    """Sum per-timestamp values across matching series."""
    totals: dict[float, float] = {}
    for series in _matching_series(result, repo):
        for ts, raw in series.values:
            totals[ts] = totals.get(ts, 0.0) + _float_sample(raw)
    return totals


def _slo_status(events: float, budget_left: float, min_events: int) -> SloStatus:
    """Classify SLO health against low-sample and C12(a) budget thresholds."""
    if events < min_events:
        return "low sample"
    if budget_left < 0.0:
        return "breached"
    if budget_left <= _AT_RISK_LEFT_RATIO:
        return "at risk"
    return "met"


def _step_seconds(timestamps: list[float], default_step: float) -> float:
    deltas = [
        timestamps[i + 1] - timestamps[i]
        for i in range(len(timestamps) - 1)
        if timestamps[i + 1] > timestamps[i]
    ]
    return min(deltas) if deltas else default_step


def _sustained_burn(
    bad_series: PrometheusQueryResult,
    total_series: PrometheusQueryResult,
    *,
    repo: str,
    error_budget: Decimal,
    threshold: float,
    required_hours: float,
) -> tuple[float | None, bool]:
    """Return `(max_1h_burn_rate, sustained_trigger_met)` from 1 h sub-window series."""
    bad_by_ts = _series_by_timestamp(bad_series, repo)
    total_by_ts = _series_by_timestamp(total_series, repo)
    timestamps = sorted(set(bad_by_ts) & set(total_by_ts))
    budget_float = float(error_budget)
    if not timestamps or budget_float <= 0:
        return None, False

    rates: list[tuple[float, float]] = []
    for ts in timestamps:
        tot = total_by_ts[ts]
        if tot <= 0:
            continue
        rates.append((ts, float(Decimal(str(bad_by_ts[ts])) / Decimal(str(tot)) / error_budget)))

    if not rates:
        return None, False

    max_burn = max(rate for _, rate in rates)
    step = _step_seconds([ts for ts, _ in rates], _SECONDS_PER_HOUR)
    required_seconds = required_hours * _SECONDS_PER_HOUR

    run_start: float | None = None
    max_run_seconds = 0.0
    for ts, rate in rates:
        if rate >= threshold:
            if run_start is None:
                run_start = ts
            max_run_seconds = max(max_run_seconds, (ts - run_start) + step)
        else:
            run_start = None

    return max_burn, max_run_seconds >= required_seconds


def _build_slo_row(
    *,
    slo: str,
    service: str,
    name: str,
    sli_definition: str,
    objective: Decimal,
    total: float,
    bad: float,
    total_query: str,
    error_query: str,
    burn_rate_1h_max: float | None,
    burn_rate_1h_query: str,
    triggers: RoadmapIncidentTriggersConfig,
) -> SloRow:
    """Compute SLO table metrics using exact Decimal budget ratios and PromQL attribution."""
    error_budget_dec = Decimal("1") - objective
    total_dec = Decimal(str(total))
    bad_dec = Decimal(str(bad))
    budget_dec = error_budget_dec * total_dec
    if total > 0:
        error_ratio_dec = bad_dec / total_dec
        sli_value: float | None = float((total_dec - bad_dec) / total_dec)
        burn_value: float | None = (
            float(error_ratio_dec / error_budget_dec) if error_budget_dec > 0 else None
        )
    else:
        sli_value = None
        burn_value = None

    budget_used_dec = bad_dec / budget_dec if budget_dec > 0 else Decimal("1" if bad > 0 else "0")
    budget_left_dec = Decimal("1") - budget_used_dec
    budget_used_ratio = float(budget_used_dec)
    budget_left_ratio = float(budget_left_dec)
    status = _slo_status(total, budget_left_ratio, triggers.min_events)

    budget_str = format(error_budget_dec.normalize(), "f")
    sli_query = f"1 - ({error_query}) / ({total_query})"
    budget_query = f"{budget_str} * ({total_query})"
    budget_used_query = f"({error_query}) / ({budget_query})"
    budget_left_query = f"1 - ({budget_used_query})"
    burn_query = f"(({error_query}) / ({total_query})) / {budget_str}"

    return SloRow(
        slo=slo,
        service=service,
        name=name,
        sli_definition=sli_definition,
        objective=float(objective),
        events=QueriedNumber(value=total, query=total_query),
        bad_events=QueriedNumber(value=bad, query=error_query),
        sli=QueriedNumber(value=sli_value, query=sli_query) if sli_value is not None else None,
        budget=QueriedNumber(value=float(budget_dec), query=budget_query),
        budget_used=QueriedNumber(value=budget_used_ratio, query=budget_used_query),
        budget_left=QueriedNumber(value=budget_left_ratio, query=budget_left_query),
        burn_rate=QueriedNumber(value=burn_value, query=burn_query)
        if burn_value is not None
        else None,
        max_1h_burn_rate=(
            QueriedNumber(value=burn_rate_1h_max, query=burn_rate_1h_query)
            if burn_rate_1h_max is not None
            else None
        ),
        status=status,
    )


def _merged_span_seconds(intervals: Sequence[tuple[float, float]]) -> float:
    """Return total duration in seconds of the union of `[start, end]` intervals."""
    valid = sorted((a, b) for a, b in intervals if b > a)
    if not valid:
        return 0.0
    total = 0.0
    cur_start, cur_end = valid[0]
    for start, end in valid[1:]:
        if start <= cur_end:
            cur_end = max(cur_end, end)
        else:
            total += cur_end - cur_start
            cur_start, cur_end = start, end
    return total + (cur_end - cur_start)


def _trace_alert_runs(
    series: PrometheusSeries,
) -> tuple[list[tuple[float, float]], list[IncidentTimelineEntry]]:
    """Return `(firing_runs, timeline_entries)` for one alert matrix series."""
    alertname = series.labels.get("alertname", "alert")
    severity = series.labels.get("severity", "")
    timestamps = [ts for ts, _ in series.values]
    inferred_step = _step_seconds(timestamps, 300.0)
    pad_step = 300.0 if inferred_step <= 300.0 else 0.0

    timeline: list[IncidentTimelineEntry] = []
    runs: list[tuple[float, float]] = []
    firing_start: float | None = None
    last_firing: float | None = None
    was_firing = False

    for ts, raw in series.values:
        firing = _float_sample(raw) >= 1.0
        if firing and not was_firing:
            firing_start = ts
            last_firing = ts
            timeline.append(
                IncidentTimelineEntry(
                    time_utc=utc_text(datetime.fromtimestamp(ts, UTC)),
                    event=f"ALERTS firing: {alertname} (severity={severity or 'unknown'})",
                    source="alert",
                )
            )
        elif firing and firing_start is not None:
            last_firing = ts
        elif not firing and was_firing and firing_start is not None and last_firing is not None:
            runs.append((firing_start, last_firing + pad_step))
            timeline.append(
                IncidentTimelineEntry(
                    time_utc=utc_text(datetime.fromtimestamp(ts, UTC)),
                    event=f"ALERTS resolved: {alertname}",
                    source="alert",
                )
            )
            firing_start = None
            last_firing = None
        was_firing = firing

    if was_firing and firing_start is not None and last_firing is not None:
        runs.append((firing_start, last_firing + pad_step))

    return runs, timeline


def _trace_alert_series(
    series: PrometheusSeries,
) -> tuple[float, list[IncidentTimelineEntry]]:
    """Return `(max_firing_seconds, timeline_entries)` for one alert matrix series."""
    runs, timeline = _trace_alert_runs(series)
    max_run_seconds = max((end - start for start, end in runs), default=0.0)
    return max_run_seconds, timeline


def _uncovered_run_seconds(
    run: tuple[float, float],
    labels: Mapping[str, str],
    silences: Sequence[Mapping[str, Any]],
) -> tuple[float, list[str]]:
    """Return `(uncovered_seconds, matching_silence_ids)` for one firing run against silences (#7350)."""
    run_start, run_end = run
    covered: list[tuple[float, float]] = []
    matched_ids: list[str] = []
    for silence in silences:
        if not _silence_matches_alert(silence, labels, allow_expired=True):
            continue
        span = silence_time_span(silence)
        if span is None:
            continue
        s_start, s_end = span[0].timestamp(), span[1].timestamp()
        ov_start, ov_end = max(run_start, s_start), min(run_end, s_end)
        if ov_end <= ov_start:
            continue
        covered.append((ov_start, ov_end))
        sid = str(silence.get("id") or "")
        if sid and sid not in matched_ids:
            matched_ids.append(sid)
    uncovered = max(0.0, (run_end - run_start) - _merged_span_seconds(covered))
    return uncovered, matched_ids


def _evaluate_alert_series_with_silences(
    alerts_result: PrometheusQueryResult,
    critical_minutes_threshold: float,
    silences: Sequence[Mapping[str, Any]] = (),
) -> tuple[list[str], list[IncidentTimelineEntry], list[AlertSilenceFact]]:
    """Detect critical / NodeNotReady firing durations subtracting matching silences (#7350)."""
    triggered_alerts: list[str] = []
    timeline: list[IncidentTimelineEntry] = []
    alert_facts: list[AlertSilenceFact] = []
    required_seconds = critical_minutes_threshold * _SECONDS_PER_MINUTE

    for series in alerts_result.series:
        if not series.values:
            continue
        alertname = series.labels.get("alertname", "alert")
        if alertname in _SKIPPED_ALERT_NAMES:
            continue
        severity = series.labels.get("severity", "")
        is_critical = severity == "critical" or alertname == "NodeNotReady"
        runs, events = _trace_alert_runs(series)
        max_run_seconds = 0.0
        max_uncovered_seconds = 0.0
        matched_ids: list[str] = []
        for run in runs:
            max_run_seconds = max(max_run_seconds, run[1] - run[0])
            uncovered, run_ids = _uncovered_run_seconds(run, series.labels, silences)
            max_uncovered_seconds = max(max_uncovered_seconds, uncovered)
            for sid in run_ids:
                if sid not in matched_ids:
                    matched_ids.append(sid)
        triggered = is_critical and max_uncovered_seconds >= required_seconds
        if max_uncovered_seconds > 0.0 or not matched_ids:
            timeline.extend(events)
        if triggered:
            minutes = round(max_uncovered_seconds / _SECONDS_PER_MINUTE)
            triggered_alerts.append(
                f"Alert {alertname} fired for {minutes} min (>= {critical_minutes_threshold:g} min)"
            )
        if runs:
            alert_facts.append(
                AlertSilenceFact(
                    alertname=alertname,
                    severity=severity,
                    firing_minutes=round(max_run_seconds / _SECONDS_PER_MINUTE, 2),
                    uncovered_minutes=round(max_uncovered_seconds / _SECONDS_PER_MINUTE, 2),
                    silence_ids=matched_ids,
                    triggered=triggered,
                )
            )

    return triggered_alerts, timeline, alert_facts


def _evaluate_alert_series(
    alerts_result: PrometheusQueryResult,
    critical_minutes_threshold: float,
    silences: Sequence[Mapping[str, Any]] = (),
) -> tuple[list[str], list[IncidentTimelineEntry]]:
    """Detect critical / NodeNotReady firing durations and emit UTC alert state changes."""
    triggered_alerts, timeline, _ = _evaluate_alert_series_with_silences(
        alerts_result, critical_minutes_threshold, silences
    )
    return triggered_alerts, timeline


def _read_alertmanager_silences(
    alertmanager_url: str | None,
) -> tuple[list[dict[str, Any]], SilenceReadFact]:
    """Read Alertmanager silences (`GET /api/v2/silences`) or report why they were skipped (#7350)."""
    if not alertmanager_url:
        return [], SilenceReadFact(
            status=FactStatus.SKIPPED,
            reason="roadmap.incident.alertmanager_url is not set.",
        )
    try:
        silences = fetch_alertmanager_silences(alertmanager_url)
    except DevOpsCLIError as exc:
        return [], SilenceReadFact(
            status=FactStatus.ERROR,
            reason=str(exc).splitlines()[0] if str(exc) else type(exc).__name__,
        )
    return silences, SilenceReadFact(status=FactStatus.OK, count=len(silences))


def _is_revert_commit(commit: Commit) -> bool:
    return bool(_REVERT_RE.match(commit.subject.strip()))


def _is_k8s_commit(commit: Commit) -> bool:
    return any(
        change.path.startswith("k8s/") or (change.old_path or "").startswith("k8s/")
        for change in commit.changes
    )


def _issue_link_or_candidate(commits: Sequence[Commit], default_slug: str) -> str:
    for commit in commits:
        match = _ISSUE_REF_RE.search(commit.subject)
        if match:
            return f"#{match.group(1)}"
    return f"candidate:{default_slug}"


def _read_loki_errors(
    loki_url: str, window: ReviewWindow, names: Sequence[str]
) -> list[IncidentTimelineEntry]:
    """Read `ERROR` log lines from Loki inside `[window.start, window.end]` in UTC, in the
    namespaces `names` of the review only (#10852). `names` is not empty: the caller sends no
    read when the review has no namespace, and no read takes all namespaces."""
    query = parse_logql_query(f'{{namespace=~"{namespaces_value(names)}"}} |~ "(?i)error"')
    result = execute_loki_query(
        query,
        loki_url=loki_url,
        start=str(int(window.start.timestamp() * 1_000_000_000)),
        end=str(int(window.end.timestamp() * 1_000_000_000)),
    )
    entries: list[IncidentTimelineEntry] = []
    for item in result.entries:
        ts_ns = int(item.timestamp)
        ts_dt = datetime.fromtimestamp(ts_ns / 1_000_000_000, UTC)
        entries.append(
            IncidentTimelineEntry(
                time_utc=utc_text(ts_dt),
                event=f"ERROR line: {item.line[:160]}",
                source="error_log",
            )
        )
    return entries


def _query_stage_row(
    client: PrometheusClient,
    *,
    repo: str,
    span: str,
    window: ReviewWindow,
    triggers: RoadmapIncidentTriggersConfig,
) -> tuple[SloRow | None, QueriedNumber | None, bool, str | None]:
    """Evaluate 7-day stage SLI from `query_range` good and total counters. The fourth value is
    the name of the stage SLO when a query gives no series (#12259)."""
    good_q = _collapse(_STAGE_GOOD_TEMPLATE.format(repo=repo, window=span))
    total_q = _collapse(_STAGE_TOTAL_TEMPLATE.format(repo=repo, window=span))
    error_q = f"({total_q}) - ({good_q})"

    start_utc, end_utc = utc_text(window.start), utc_text(window.end)
    good_res = PrometheusQueryResult.from_range_response(
        client.query_range(good_q, start=start_utc, end=end_utc, step=span)
    )
    total_res = PrometheusQueryResult.from_range_response(
        client.query_range(total_q, start=start_utc, end=end_utc, step=span)
    )
    good = _end_value(good_res, repo)
    total = _end_value(total_res, repo)
    if good is None or total is None:
        return None, None, False, STAGE_SLO

    bad = max(0.0, total - good)
    row = _build_slo_row(
        slo=STAGE_SLO,
        service="roadmap-service",
        name="stage",
        sli_definition="Stage items ending staged or needs_split over valid outcomes.",
        objective=Decimal("0.99"),
        total=total,
        bad=bad,
        total_query=total_q,
        error_query=error_q,
        burn_rate_1h_max=None,
        burn_rate_1h_query="",
        triggers=triggers,
    )
    stage_sli = (
        QueriedNumber(value=good / total, query=f"({good_q}) / ({total_q})") if total > 0 else None
    )
    budget_triggered = (
        total >= triggers.min_events
        and row.budget_used.value * 100.0 >= triggers.budget_used_percent
    )
    return row, stage_sli, budget_triggered, None


def _evaluate_sloth_spec(
    client: PrometheusClient,
    spec: SloSpec,
    *,
    repo: str,
    span: str,
    window: ReviewWindow,
    triggers: RoadmapIncidentTriggersConfig,
) -> tuple[SloRow | None, list[str], str | None]:
    """Evaluate one Sloth spec across `window` and its 1 h sub-windows. The third value is the
    name of the SLO when an error query or a total query gives no series (#12259)."""
    start_utc, end_utc = utc_text(window.start), utc_text(window.end)
    error_q = _render_sloth_query(spec.error_query, span, repo)
    total_q = _render_sloth_query(spec.total_query, span, repo)
    error_1h_q = _render_sloth_query(spec.error_query, _ONE_HOUR, repo)
    total_1h_q = _render_sloth_query(spec.total_query, _ONE_HOUR, repo)

    bad_res = PrometheusQueryResult.from_range_response(
        client.query_range(error_q, start=start_utc, end=end_utc, step=span)
    )
    total_res = PrometheusQueryResult.from_range_response(
        client.query_range(total_q, start=start_utc, end=end_utc, step=span)
    )
    bad = _end_value(bad_res, repo)
    total = _end_value(total_res, repo)
    if bad is None or total is None:
        return None, [], f"{spec.service}/{spec.name}"

    bad_1h_res = PrometheusQueryResult.from_range_response(
        client.query_range(error_1h_q, start=start_utc, end=end_utc, step=_ONE_HOUR)
    )
    total_1h_res = PrometheusQueryResult.from_range_response(
        client.query_range(total_1h_q, start=start_utc, end=end_utc, step=_ONE_HOUR)
    )
    budget_str = format(spec.error_budget.normalize(), "f")
    max_1h_burn, sustained_1h = _sustained_burn(
        bad_1h_res,
        total_1h_res,
        repo=repo,
        error_budget=spec.error_budget,
        threshold=triggers.burn_rate,
        required_hours=triggers.burn_rate_hours,
    )
    burn_1h_query = f"(({error_1h_q}) / ({total_1h_q})) / {budget_str}"
    row = _build_slo_row(
        slo=f"{spec.service}/{spec.name}",
        service=spec.service,
        name=spec.name,
        sli_definition=spec.description,
        objective=spec.objective / Decimal("100"),
        total=total,
        bad=bad,
        total_query=total_q,
        error_query=error_q,
        burn_rate_1h_max=max_1h_burn,
        burn_rate_1h_query=burn_1h_query,
        triggers=triggers,
    )
    reasons: list[str] = []
    if row.events.value >= triggers.min_events:
        if sustained_1h:
            reasons.append(
                f"{row.slo} 1 h burn rate >= {triggers.burn_rate:g}x "
                f"for >= {triggers.burn_rate_hours:g} h"
            )
        if row.budget_used.value * 100.0 >= triggers.budget_used_percent:
            reasons.append(
                f"{row.slo} used {row.budget_used.value * 100.0:.1f}% of error budget "
                f"(>= {triggers.budget_used_percent:g}%)"
            )
    return row, reasons, None


def _collect_prometheus_sre(
    *,
    prometheus_url: str,
    specs: Sequence[SloSpec],
    repo: str,
    span: str,
    window: ReviewWindow,
    triggers: RoadmapIncidentTriggersConfig,
    silences: Sequence[Mapping[str, Any]] = (),
    namespaces: ProjectNamespaces,
) -> tuple[
    list[SloRow],
    list[str],
    QueriedNumber | None,
    list[GoldenSignalFact],
    list[CapacityFact],
    list[str],
    list[IncidentTimelineEntry],
    list[AlertSilenceFact],
]:
    """Query Prometheus for Sloth SLOs, 7-day stage SLI, golden signals, capacity, and firing `ALERTS` series."""
    label = RepoRef(repo).key
    slo_rows: list[SloRow] = []
    unmeasured_slos: list[str] = []
    fired_reasons: list[str] = []
    start_utc, end_utc = utc_text(window.start), utc_text(window.end)

    with PrometheusClient(prometheus_url, EgressLevel.PRIVATE) as client:
        for spec in specs:
            row, reasons, unmeasured = _evaluate_sloth_spec(
                client,
                spec,
                repo=label,
                span=span,
                window=window,
                triggers=triggers,
            )
            if row is not None:
                slo_rows.append(row)
                fired_reasons.extend(reasons)
            if unmeasured is not None:
                unmeasured_slos.append(unmeasured)

        stage_row, stage_sli, stage_budget_trigger, unmeasured_stage = _query_stage_row(
            client,
            repo=label,
            span=span,
            window=window,
            triggers=triggers,
        )
        if stage_row is not None:
            slo_rows.append(stage_row)
            if stage_budget_trigger:
                fired_reasons.append(
                    f"{stage_row.slo} used {stage_row.budget_used.value * 100.0:.1f}% of error budget"
                )
        if unmeasured_stage is not None:
            unmeasured_slos.append(unmeasured_stage)

        golden_signals = collect_golden_signals(
            client, repo=repo, span=span, window=window, namespaces=namespaces
        )
        capacity = collect_capacity_facts(client, span=span, window=window, namespaces=namespaces)

        alerts_res = PrometheusQueryResult.from_range_response(
            client.query_range(_ALERTS_QUERY, start=start_utc, end=end_utc, step=_FIVE_MINUTES)
        )
        alert_triggers, alert_events, alert_facts = _evaluate_alert_series_with_silences(
            alerts_res, triggers.critical_alert_minutes, silences
        )
        fired_reasons.extend(alert_triggers)

    return (
        slo_rows,
        unmeasured_slos,
        stage_sli,
        golden_signals,
        capacity,
        fired_reasons,
        alert_events,
        alert_facts,
    )


def _build_incident_section(
    *,
    window: ReviewWindow,
    fired_reasons: list[str],
    timeline: list[IncidentTimelineEntry],
    slo_rows: Sequence[SloRow],
    stage_sli: QueriedNumber | None,
    commits: Sequence[Commit],
    revert_commits: Sequence[Commit],
    tags: Sequence[Tag],
    loki_url: str | None,
    repo: str,
    namespaces: ProjectNamespaces,
) -> IncidentSection:
    """Assemble T10 postmortem summary, impact, chronological UTC timeline, and action items.
    The error lines come from the namespaces of the review; with no namespace there is no read,
    and `error_log_reason` tells why (#10852)."""
    for tag in tags_in(tags, window.start, window.end):
        timeline.append(
            IncidentTimelineEntry(
                time_utc=utc_text(tag.created),
                event=f"Release {tag.name}",
                source="release",
            )
        )
    for commit in commits:
        if _is_revert_commit(commit):
            timeline.append(
                IncidentTimelineEntry(
                    time_utc=utc_text(commit.time),
                    event=f"Revert commit {commit.sha[:7]}: {commit.subject}",
                    source="revert",
                )
            )
        if _is_k8s_commit(commit):
            timeline.append(
                IncidentTimelineEntry(
                    time_utc=utc_text(commit.time),
                    event=f"k8s/ commit {commit.sha[:7]}: {commit.subject}",
                    source="k8s_commit",
                )
            )
    error_log_reason: str | None = None
    if loki_url and namespaces.names:
        timeline.extend(_read_loki_errors(loki_url, window, namespaces.names))
    elif loki_url:
        error_log_reason = namespaces.missing(repo)

    timeline.sort(key=lambda item: item.time_utc)

    impacted_row = max(slo_rows, key=lambda item: item.budget_used.value, default=None)
    impact = IncidentImpact(
        slo=impacted_row.slo if impacted_row is not None else None,
        sli=(
            impacted_row.sli
            if impacted_row is not None and impacted_row.sli is not None
            else stage_sli
        ),
        budget_used=impacted_row.budget_used if impacted_row is not None else None,
    )
    issue_ref = _issue_link_or_candidate([*revert_commits, *commits], "sre-incident-followup")
    action_items = [
        IncidentActionItem(
            item=f"Review and resolve incident trigger: {fired_reasons[0]}",
            type="mitigate",
            owner_role="owner",
            issue=issue_ref,
            state="open",
        )
    ]
    slo_count = sum(1 for r in fired_reasons if "error budget" in r)
    alert_count = sum(1 for r in fired_reasons if r.startswith("Alert "))
    summary_bits: list[str] = []
    if slo_count:
        summary_bits.append(f"{slo_count} SLO budget threshold{'s' if slo_count != 1 else ''}")
    if alert_count:
        summary_bits.append(
            f"{alert_count} sustained alert episode{'s' if alert_count != 1 else ''}"
        )
    summary_text = (
        f"Reliability thresholds breached: {' and '.join(summary_bits)}."
        if summary_bits
        else f"Reliability threshold breached: {fired_reasons[0]}."
    )
    return IncidentSection(
        summary=summary_text,
        triggers=fired_reasons,
        impact=impact,
        timeline=timeline,
        root_cause=fired_reasons[0],
        action_items=action_items,
        error_log_reason=error_log_reason,
    )


def evaluate_sre(
    *,
    checkout: Path,
    repo: str,
    window: ReviewWindow,
    prometheus_url: str | None = None,
    loki_url: str | None = None,
    alertmanager_url: str | None = None,
    namespaces: ProjectNamespaces = _NO_NAMESPACE,
    slo_dir: Path | None = None,
    triggers: RoadmapIncidentTriggersConfig | None = None,
    commits: Sequence[Commit] = (),
    tags: Sequence[Tag] = (),
    toil_minutes: float | None = None,
    inbox_waiting_count: int | None = None,
    inbox_missing_reason: str = "",
    listing_items: Sequence[Mapping[str, Any]] | None = None,
    listing_missing_reason: str = "",
    retry_comment_times: Sequence[datetime] | None = None,
    retry_missing_reason: str = "",
    now: datetime | None = None,
) -> SreReview:
    """Compute Sloth SLO rows, stage SLI, golden signals, capacity, toil, silence-aware alert triggers, and T10 postmortem section."""
    del now
    active_triggers = triggers or RoadmapIncidentTriggersConfig()
    specs_path = slo_dir if slo_dir is not None else checkout.joinpath(*DEFAULT_SLOS_SUBPATH)
    specs: list[SloSpec] = load_slo_specs(specs_path) if specs_path.is_dir() else []

    slo_rows: list[SloRow] = []
    unmeasured_slos: list[str] = []
    stage_sli: QueriedNumber | None = None
    golden_signals: list[GoldenSignalFact] = []
    capacity: list[CapacityFact] = []
    fired_reasons: list[str] = []
    timeline: list[IncidentTimelineEntry] = []
    alert_facts: list[AlertSilenceFact] = []
    silences_fact: SilenceReadFact | None = None

    if prometheus_url:
        raw_silences, silences_fact = _read_alertmanager_silences(alertmanager_url)
        (
            slo_rows,
            unmeasured_slos,
            stage_sli,
            golden_signals,
            capacity,
            fired_reasons,
            timeline,
            alert_facts,
        ) = _collect_prometheus_sre(
            prometheus_url=prometheus_url,
            specs=specs,
            repo=repo,
            span=_window_span(window),
            window=window,
            triggers=active_triggers,
            silences=raw_silences,
            namespaces=namespaces,
        )

    toil = evaluate_toil(
        window=window,
        toil_minutes=toil_minutes,
        inbox_waiting_count=inbox_waiting_count,
        inbox_missing_reason=inbox_missing_reason,
        listing_items=listing_items,
        listing_missing_reason=listing_missing_reason,
        retry_comment_times=retry_comment_times,
        retry_missing_reason=retry_missing_reason,
    )

    revert_commits = [commit for commit in commits if _is_revert_commit(commit)]
    if active_triggers.revert_on_main:
        for commit in revert_commits:
            fired_reasons.append(f"Revert commit on main: {commit.subject}")

    incident = (
        _build_incident_section(
            window=window,
            fired_reasons=fired_reasons,
            timeline=timeline,
            slo_rows=slo_rows,
            stage_sli=stage_sli,
            commits=commits,
            revert_commits=revert_commits,
            tags=tags,
            loki_url=loki_url,
            repo=repo,
            namespaces=namespaces,
        )
        if fired_reasons
        else None
    )
    return SreReview(
        slos=slo_rows,
        unmeasured_slos=unmeasured_slos,
        stage_sli=stage_sli,
        golden_signals=golden_signals,
        capacity=capacity,
        toil=toil,
        silences=silences_fact,
        alerts=alert_facts,
        incident=incident,
    )
