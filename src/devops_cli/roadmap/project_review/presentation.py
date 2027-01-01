"""Human-ready presentation formatting and Chart.js view models for project reviews."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Final

from devops_cli.design import SERIES_DASHES
from devops_cli.roadmap.project_review.data import (
    STAGE_SLO,
    CiCdReview,
    Fact,
    FactStatus,
    IncidentSection,
    MetricHistoryDelta,
    RepoReadiness,
    ReviewData,
    ReviewHistory,
    SloHistoryDelta,
    SreReview,
)

# The state of a value with no reading (DESIGN.md F2). A number with no reading is "-".
NOT_KNOWN: Final[str] = "Not known"

_MINUS: Final[str] = "\u2212"
_NBSP: Final[str] = "\u00a0"
_ACRONYMS: Final[dict[str, str]] = {
    "slo": "SLO",
    "slo1": "SLO 1",
    "slo2": "SLO 2",
    "sli": "SLI",
    "pr": "PR",
    "prs": "PRs",
    "ci": "CI",
    "cd": "CD",
    "cpu": "CPU",
    "io": "I/O",
    "dns": "DNS",
    "gpu": "GPU",
    "usd": "USD",
    "cli": "CLI",
    "llm": "LLM",
    "p50": "p50",
    "p85": "p85",
    "p90": "p90",
    "p95": "p95",
    "p99": "p99",
    "5xx": "5xx",
    "argocd": "Argo CD",
    "openspec": "OpenSpec",
    "renovate": "Renovate",
    "valkey": "Valkey",
    "maxmemory": "maxmemory",
    "oom": "OOM",
}

_FACT_LABELS: Final[dict[str, str]] = {
    # Beside "After value", this width reads as its interval, but it is of the change (#12279).
    "ci95_half_width": "95% interval of the change, half width",
    "git.commits": "Commits",
    "git.commit_types": "Commits by type",
    "git.net_change": "Net code change",
    "git.churn": "Total code churn",
    "git.releases": "Release tags by bump",
    "git.release_tags": "Release tags",
    "git.hotspots": "Most changed files",
    "lizard.complexity": "Cyclomatic complexity",
    "functional.change": "Functional changes",
    "listing.issues_opened": "Issues opened",
    "listing.issues_closed": "Issues closed",
    "listing.pulls_merged": "Pull requests merged",
    "listing.merged_titles": "Merged pull request titles",
    "listing.issues_work": "Issues active in window",
    "listing.pulls_work": "Pull requests merged in window",
    "listing.work_by_label": "Work by label value",
    "listing.lead_time_median": "PR merge lead time (median)",
    "listing.issue_lead_time_p50": "Issue lead time (p50)",
    "listing.issue_lead_time_p85": "Issue lead time (p85)",
    "listing.alternatives_last_checked": "Issues checked for alternatives",
    "github.releases": "GitHub releases published",
    "github.release_list": "GitHub release details",
    "github_runs.main_push_runs": "Main-branch CI runs",
    "github.code_scanning_opened": "Code-scanning alerts opened",
    "github.code_scanning_fixed": "Code-scanning alerts fixed",
    "openspec.deltas": "OpenSpec requirement deltas",
    "openspec.unread_changes": "Unread OpenSpec changes",
    "openspec.requirements": "OpenSpec total requirements",
    "listing.renovate_opened": "Renovate PRs opened",
    "listing.renovate_merged": "Renovate PRs merged",
    "prometheus.oldest_pending_update": "Oldest pending dependency update",
    "prometheus.gateway_spend": "LLM gateway spend",
    "prometheus.cli_spend": "CLI model spend (all repositories)",
}

_DETAIL_ONLY_FACTS: Final[frozenset[str]] = frozenset(
    {
        "listing.merged_titles",
        "listing.issues_work",
        "listing.pulls_work",
        "listing.work_by_label",
        "github.release_list",
        "git.release_tags",
    }
)


def human_label(raw_id: str) -> str:
    """Convert a dotted metric identifier or snake_case header into readable sentence case."""
    if raw_id in _FACT_LABELS:
        return _FACT_LABELS[raw_id]
    tail = raw_id.split(".", 1)[-1]
    parts = [p for p in tail.replace("-", "_").split("_") if p]
    if not parts:
        return raw_id
    words: list[str] = []
    for idx, part in enumerate(parts):
        lower = part.lower()
        if lower in _ACRONYMS:
            words.append(_ACRONYMS[lower])
        elif idx == 0:
            words.append(lower.capitalize())
        else:
            words.append(lower)
    return " ".join(words)


def format_number(value: float | int | None, *, decimals: int | None = None) -> str:
    """Format a number with thousands separators and true minus sign (DESIGN.md T4)."""
    if value is None:
        return "-"
    sign = _MINUS if value < 0 else ""
    mag = abs(float(value))
    if decimals is not None:
        return f"{sign}{mag:,.{decimals}f}"
    if mag == int(mag):
        return f"{sign}{int(mag):,}"
    if mag >= 100:
        return f"{sign}{mag:,.1f}"
    return f"{sign}{mag:,.2f}"


def count_phrase(value: int | None, noun: str) -> str:
    """Give `12 commits` for a sentence, and never a zero for a count with no reading."""
    return f"{value:,} {noun}" if value is not None else f"an unknown number of {noun}"


def format_duration(seconds: float | None) -> str:
    """Format a duration in seconds as a concise human string (`42 s`, `3m 12s`, `1.4 h`)."""
    if seconds is None:
        return "-"
    if seconds < 60:
        return f"{format_number(seconds, decimals=0 if seconds >= 10 else 1)}{_NBSP}s"
    if seconds < 3600:
        mins = int(seconds // 60)
        rem = round(seconds % 60)
        if rem == 60:
            mins += 1
            rem = 0
        return f"{mins}m{_NBSP}{rem:02d}s"
    hours = seconds / 3600.0
    return f"{format_number(hours, decimals=1)}{_NBSP}h"


def format_bytes(num_bytes: float) -> str:
    """Format bytes using IEC binary prefixes (KiB, MiB, GiB)."""
    mag = abs(num_bytes)
    sign = _MINUS if num_bytes < 0 else ""
    for unit, step in (("GiB", 1024**3), ("MiB", 1024**2), ("KiB", 1024)):
        if mag >= step:
            return f"{sign}{mag / step:,.1f}{_NBSP}{unit}"
    return f"{sign}{int(mag):,}{_NBSP}B"


_MONTHS: Final[tuple[str, ...]] = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def _parse_iso_dt(raw: str | datetime | None) -> datetime | None:
    if isinstance(raw, datetime):
        return raw.replace(tzinfo=UTC) if raw.tzinfo is None else raw.astimezone(UTC)
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def format_date_human(raw: str | datetime | None) -> str:
    """Format a date/timestamp as readable prose (e.g. `Dec 7, 2026`)."""
    dt = _parse_iso_dt(raw)
    if dt is None:
        return str(raw).strip() if isinstance(raw, str) and raw.strip() else "-"
    return f"{_MONTHS[dt.month - 1]} {dt.day}, {dt.year}"


def format_short_day(raw: str | datetime | None) -> str:
    """Format a date as a compact chart tick label (e.g. `Dec 7`)."""
    dt = _parse_iso_dt(raw)
    if dt is None:
        return str(raw).strip() if isinstance(raw, str) and raw.strip() else "-"
    return f"{_MONTHS[dt.month - 1]} {dt.day}"


def format_datetime_human(raw: str | datetime | None) -> str:
    """Format an aware UTC timestamp as readable prose (e.g. `Dec 13, 2026, 23:59 UTC`)."""
    dt = _parse_iso_dt(raw)
    if dt is None:
        return str(raw).strip() if isinstance(raw, str) and raw.strip() else "-"
    return f"{_MONTHS[dt.month - 1]} {dt.day}, {dt.year}, {dt.strftime('%H:%M')} UTC"


def format_date_range_human(start: str | datetime | None, end: str | datetime | None) -> str:
    """Format a UTC start/end pair as a readable range (e.g. `Dec 7 – Dec 14, 2026 (UTC)`)."""
    s_dt = _parse_iso_dt(start)
    e_dt = _parse_iso_dt(end)
    if s_dt is None or e_dt is None:
        return "-"
    same_year = s_dt.year == e_dt.year
    midnight = (s_dt.hour, s_dt.minute, e_dt.hour, e_dt.minute) == (0, 0, 0, 0)
    if midnight:
        if s_dt.date() == e_dt.date():
            return f"{format_date_human(s_dt)} (UTC)"
        if same_year:
            return (
                f"{_MONTHS[s_dt.month - 1]} {s_dt.day} \u2013 "
                f"{_MONTHS[e_dt.month - 1]} {e_dt.day}, {e_dt.year} (UTC)"
            )
        return f"{format_date_human(s_dt)} \u2013 {format_date_human(e_dt)} (UTC)"
    return f"{format_datetime_human(s_dt)} \u2013 {format_datetime_human(e_dt)}"


def format_ratio_pct(ratio: float | None, *, decimals: int = 1) -> str:
    """Format a 0..1 ratio as a percentage string (`99.4 %`)."""
    if ratio is None:
        return "-"
    return f"{format_number(ratio * 100.0, decimals=decimals)}%"


def format_delta_pp(current: float | None, baseline: float | None) -> dict[str, str]:
    """Return display text and tone (`ok`, `warn`, `fail`, `neutral`) for a ratio delta in pp."""
    if current is None or baseline is None:
        return {"text": "No baseline", "tone": "neutral"}
    diff_pp = (current - baseline) * 100.0
    if abs(diff_pp) < 0.05:
        return {"text": "0.0 pp vs avg", "tone": "neutral"}
    prefix = "+" if diff_pp > 0 else _MINUS
    tone = "ok" if diff_pp > 0 else ("fail" if diff_pp <= -5.0 else "warn")
    return {"text": f"{prefix}{abs(diff_pp):.1f} pp vs avg", "tone": tone}


def format_delta_pct(
    current: float | None, baseline: float | None, *, lower_is_better: bool = False
) -> dict[str, str]:
    """Return display text and tone for a relative % delta against a historical average."""
    if current is None or baseline is None or baseline == 0:
        return {"text": "No baseline", "tone": "neutral"}
    pct = ((current - baseline) / abs(baseline)) * 100.0
    if abs(pct) < 0.5:
        return {"text": "0% vs avg", "tone": "neutral"}
    prefix = "+" if pct > 0 else _MINUS
    improved = pct < 0 if lower_is_better else pct > 0
    if improved:
        tone = "ok"
    elif abs(pct) >= 20.0:
        tone = "fail"
    else:
        tone = "warn"
    return {"text": f"{prefix}{abs(pct):.0f}% vs avg", "tone": tone}


def _format_code_lines_mapping(val: Mapping[str, Any]) -> str:
    all_b = val.get("all")
    if not isinstance(all_b, Mapping):
        return "-"
    files = int(all_b.get("files", 0))
    added = int(all_b.get("added", 0))
    deleted = int(all_b.get("deleted", 0))
    if files == 0 and added == 0 and deleted == 0:
        return "0 lines"
    base = f"+{added:,} / {_MINUS}{deleted:,} ({files:,} files)"
    gen_b = val.get("generated")
    if isinstance(gen_b, Mapping) and int(gen_b.get("files", 0)) > 0:
        return f"{base}, {int(gen_b['files']):,} generated"
    return base


def _format_count_mapping(val: Mapping[str, Any]) -> str:
    if not val:
        return "None"
    parts: list[str] = []
    for key, item in val.items():
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            parts.append(f"{key}: {format_number(item)}")
        elif isinstance(item, Mapping):
            nested = ", ".join(
                f"{nk}={format_number(nv) if isinstance(nv, (int, float)) else nv}"
                for nk, nv in item.items()
            )
            parts.append(f"{key} ({nested})")
        else:
            parts.append(f"{key}: {item}")
    if len(parts) > 4:
        return ", ".join(parts[:4]) + f" (+{len(parts) - 4} more)"
    return ", ".join(parts)


def format_fact_display(fact: Fact) -> tuple[str, bool]:
    """Return `(human_text, is_numeric)` for an OK fact (never raw truncated JSON)."""
    val = fact.value
    unit = fact.unit.strip()
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        if unit == "ratio":
            return format_ratio_pct(float(val)), True
        if unit == "bytes":
            return format_bytes(float(val)), True
        if unit == "USD":
            return f"${format_number(val, decimals=2)}", True
        if unit == "s":
            return format_duration(float(val)), True
        return format_number(val), True
    if isinstance(val, Mapping):
        if fact.id in {"git.net_change", "git.churn"}:
            return _format_code_lines_mapping(val), False
        return _format_count_mapping(val), False
    if isinstance(val, list):
        if not val:
            return "None", False
        return f"{len(val):,} {unit or 'items'}", True
    return str(val), False


def status_mark_key(raw: str) -> str:
    """Map review/SLO/fact status words into the DESIGN.md T6 mark keys. A word with no key, such as
    `low sample`, has no known state."""
    lower = raw.strip().lower()
    if lower in {"ok", "met", "pass", "passed", "success", "completed", "merged"}:
        return "OK"
    if lower in {"warn", "at risk", "skipped", "expired", "cancelled", "opened"}:
        return "Warn"
    if lower in {"fail", "failed", "error", "breached", "not met", "worse"}:
        return "Fail"
    return NOT_KNOWN


def _success_mark(rate: float | None) -> str:
    """Give the state of a CI success rate in [0, 1]."""
    if rate is None:
        return NOT_KNOWN
    if rate >= 0.95:
        return "OK"
    return "Warn" if rate >= 0.80 else "Fail"


def _mark_unread_tiles(tiles: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Give the state "Not known" to each tile with no number."""
    return [{**tile, "status": NOT_KNOWN} if tile["value"] == "-" else tile for tile in tiles]


def ok_only_if_read(mark: str, read: bool) -> str:
    """Refuse the state "OK" while a reading that can change it is missing."""
    return NOT_KNOWN if mark == "OK" and not read else mark


def ok_fact(facts: Mapping[str, Fact], fact_id: str) -> Fact | None:
    """Give a fact whose source answered. An answer with no row or 0 is a reading also."""
    fact = facts.get(fact_id)
    return fact if fact is not None and fact.status is FactStatus.OK else None


def _fact_map(data: ReviewData) -> dict[str, Fact]:
    return {fact.id: fact for fact in data.facts}


def int_fact(facts: Mapping[str, Fact], fact_id: str) -> int | None:
    """Give the count of a fact. A fact with a row for each group has its count in `n`."""
    fact = ok_fact(facts, fact_id)
    if fact is None:
        return None
    if isinstance(fact.value, (int, float)) and not isinstance(fact.value, bool):
        return round(fact.value)
    return fact.n


def float_fact(facts: Mapping[str, Fact], fact_id: str) -> float | None:
    """Give the number of a fact with one number."""
    fact = ok_fact(facts, fact_id)
    if fact is None:
        return None
    if isinstance(fact.value, (int, float)) and not isinstance(fact.value, bool):
        return float(fact.value)
    return None


def _delta_by_id(history: ReviewHistory | None) -> dict[str, MetricHistoryDelta]:
    if history is None:
        return {}
    return {item.fact_id: item for item in history.metric_deltas}


def _ci_tiles(ctx: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Give the headline tiles of the CI/CD section. Only the success rate has a verdict."""
    return _mark_unread_tiles(
        [
            {
                "label": "Completed runs",
                "value": format_number(ctx["total_runs"]),
                "status": "Info",
                "sub": f"{ctx['succeeded']} passed \u00b7 {ctx['failed']} failed \u00b7 "
                f"{ctx['cancelled']} cancelled",
            },
            {
                "label": "Success rate",
                "value": ctx["success_rate_text"],
                "status": ctx["status_mark"],
                "delta": ctx["rate_delta"],
                "sub": f"Historical avg: {ctx['hist_success_rate_text']}",
            },
            {
                "label": "Mean duration",
                "value": ctx["avg_duration_text"],
                "status": "Info",
                "delta": ctx["duration_delta"],
                "sub": f"Historical avg: {ctx['hist_avg_duration_text']}",
            },
            {
                "label": "Median / p95 duration",
                "value": ctx["median_duration_text"],
                "status": "Info",
                "sub": f"p95: {ctx['p95_duration_text']}",
            },
        ]
    )


def _fallback_ci_from_fact(facts: Mapping[str, Fact]) -> dict[str, Any]:
    fact = facts.get("github_runs.main_push_runs")
    if fact is None or fact.status is not FactStatus.OK or not isinstance(fact.value, Mapping):
        return {"has_data": False, "source_note": "No CI/CD workflow run data recorded."}
    statuses = {str(k): int(v) for k, v in fact.value.items() if isinstance(v, (int, float))}
    total = int(fact.n or sum(statuses.values()))
    succeeded = statuses.get("success", 0)
    failed = statuses.get("failure", 0)
    cancelled = statuses.get("cancelled", 0)
    rate = (succeeded / total) if total > 0 else None
    ctx: dict[str, Any] = {
        "has_data": True,
        "from_detail": False,
        "total_runs": total,
        "succeeded": succeeded,
        "failed": failed,
        "cancelled": cancelled,
        "success_rate": rate,
        "success_rate_text": format_ratio_pct(rate),
        "avg_duration_text": "-",
        "median_duration_text": "-",
        "p95_duration_text": "-",
        "hist_days": 0,
        "hist_total_runs": 0,
        "hist_success_rate": None,
        "hist_success_rate_text": "-",
        "hist_avg_duration_text": "-",
        "rate_delta": {"text": "No historical baseline", "tone": "neutral"},
        "duration_delta": {"text": "No historical baseline", "tone": "neutral"},
        "workflows": [],
        "top_workflows": [],
        "remaining_workflows": [],
        "daily": [],
        "statuses": statuses,
        "status_mark": _success_mark(rate),
        "source_note": "Main-branch push runs from GitHub Actions (run durations require a fresh review run).",
    }
    return ctx | {"tiles": _ci_tiles(ctx)}


def build_ci_cd_context(
    data: ReviewData, facts: Mapping[str, Fact]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build CI/CD presentation context and Chart.js specs."""
    ci: CiCdReview | None = data.ci_cd
    charts: list[dict[str, Any]] = []
    if ci is None:
        ctx = _fallback_ci_from_fact(facts)
        if ctx["has_data"] and ctx["total_runs"] > 0:
            statuses = ctx["statuses"]
            charts.append(
                {
                    "id": "chart-ci-status",
                    "kind": "bar",
                    "title": "Main-branch CI runs by status",
                    "caption": "Completed GitHub Actions runs on main.",
                    "unit": "runs",
                    "valueTitle": "Runs",
                    "labels": [human_label(k) for k in statuses],
                    "datasets": [
                        {
                            "label": "Runs",
                            "data": list(statuses.values()),
                        }
                    ],
                }
            )
        return ctx, charts

    if ci.status is not FactStatus.OK:
        return (
            {
                "has_data": False,
                "from_detail": True,
                "source_note": ci.reason or f"CI/CD collection {ci.status.value}.",
            },
            [],
        )

    rate_delta = format_delta_pp(ci.success_rate, ci.hist_success_rate)
    dur_delta = format_delta_pct(ci.avg_duration_s, ci.hist_avg_duration_s, lower_is_better=True)

    workflow_rows = [
        {
            "name": wf.name,
            "runs": format_number(wf.runs),
            "succeeded": format_number(wf.succeeded),
            "failed": format_number(wf.failed),
            "success_rate": format_ratio_pct(wf.success_rate),
            "hist_success_rate": format_ratio_pct(wf.hist_success_rate),
            "rate_delta": format_delta_pp(wf.success_rate, wf.hist_success_rate),
            "avg_duration": format_duration(wf.avg_duration_s),
            "hist_avg_duration": format_duration(wf.hist_avg_duration_s),
            "dur_delta": format_delta_pct(
                wf.avg_duration_s, wf.hist_avg_duration_s, lower_is_better=True
            ),
            "status_mark": _success_mark(wf.success_rate),
        }
        for wf in ci.workflows
    ]

    if ci.daily:
        rate_refs = (
            [
                {
                    "axis": "y",
                    "value": round(ci.hist_success_rate * 100.0, 1),
                    "label": f"Historical avg ({ci.hist_success_rate * 100:.1f}%)",
                    "color": "muted",
                }
            ]
            if ci.hist_success_rate is not None
            else []
        )
        charts.append(
            {
                "id": "chart-ci-daily-success",
                "kind": "line",
                "title": "Daily CI/CD success rate vs. historical average",
                "caption": (
                    f"Completed workflow run success rate per UTC day compared with the "
                    f"{ci.hist_days}-day average."
                ),
                "unit": "%",
                "valueTitle": "Success rate (%)",
                "suggestedMax": 100,
                "labels": [format_short_day(pt.date) for pt in ci.daily],
                "datasets": [
                    {
                        "label": "Daily success rate",
                        "data": [
                            round(pt.success_rate * 100.0, 1)
                            if pt.success_rate is not None
                            else None
                            for pt in ci.daily
                        ],
                        "fill": True,
                    }
                ],
                "referenceLines": rate_refs,
            }
        )
        dur_refs = (
            [
                {
                    "axis": "y",
                    "value": round(ci.hist_avg_duration_s, 1),
                    "label": f"Historical avg ({format_duration(ci.hist_avg_duration_s)})",
                    "color": "muted",
                }
            ]
            if ci.hist_avg_duration_s is not None
            else []
        )
        charts.append(
            {
                "id": "chart-ci-daily-duration",
                "kind": "bar",
                "title": "Daily CI/CD mean duration vs. historical average",
                "caption": (
                    f"Average completed workflow run duration per UTC day against the "
                    f"{ci.hist_days}-day average."
                ),
                "unit": "s",
                "valueTitle": "Duration",
                "labels": [format_short_day(pt.date) for pt in ci.daily],
                "datasets": [
                    {
                        "label": "Mean duration",
                        "data": [
                            round(pt.avg_duration_s, 1) if pt.avg_duration_s is not None else None
                            for pt in ci.daily
                        ],
                    }
                ],
                "referenceLines": dur_refs,
            }
        )

    active_wfs = [wf for wf in ci.workflows if wf.runs > 0 or wf.hist_runs > 0][:10]
    if active_wfs:
        charts.append(
            {
                "id": "chart-ci-workflows-duration",
                "kind": "horizontal-bar",
                "title": "Workflow duration: current window vs. historical average",
                "caption": f"Mean duration by workflow compared with the trailing {ci.hist_days}-day average.",
                "unit": "s",
                "valueTitle": "Mean duration",
                "labels": [wf.name for wf in active_wfs],
                "datasets": [
                    {
                        "label": "Current",
                        "data": [
                            round(wf.avg_duration_s, 1) if wf.avg_duration_s is not None else None
                            for wf in active_wfs
                        ],
                    },
                    {
                        "label": f"Historical avg ({ci.hist_days}d)",
                        "data": [
                            round(wf.hist_avg_duration_s, 1)
                            if wf.hist_avg_duration_s is not None
                            else None
                            for wf in active_wfs
                        ],
                        "color": "neutral",
                    },
                ],
            }
        )

    base_note = (
        f"Compared against {ci.hist_total_runs:,} completed runs over the prior {ci.hist_days} days."
        if ci.hist_total_runs > 0
        else "No completed runs in the trailing historical window for comparison."
    )
    source_note = f"{base_note} {ci.reason}" if ci.reason else base_note
    ctx = {
        "has_data": True,
        "from_detail": True,
        "total_runs": ci.total_runs,
        "succeeded": ci.succeeded,
        "failed": ci.failed,
        "cancelled": ci.cancelled,
        "success_rate": ci.success_rate,
        "success_rate_text": format_ratio_pct(ci.success_rate),
        "avg_duration_text": format_duration(ci.avg_duration_s),
        "median_duration_text": format_duration(ci.median_duration_s),
        "p95_duration_text": format_duration(ci.p95_duration_s),
        "hist_days": ci.hist_days,
        "hist_total_runs": ci.hist_total_runs,
        "hist_success_rate": ci.hist_success_rate,
        "hist_success_rate_text": format_ratio_pct(ci.hist_success_rate),
        "hist_avg_duration_text": format_duration(ci.hist_avg_duration_s),
        "rate_delta": rate_delta,
        "duration_delta": dur_delta,
        "workflows": workflow_rows,
        "top_workflows": workflow_rows[:12],
        "remaining_workflows": workflow_rows[12:],
        "daily": ci.daily,
        "status_mark": _success_mark(ci.success_rate),
        "source_note": source_note,
    }
    return ctx | {"tiles": _ci_tiles(ctx)}, charts


_SLO_TRIGGER_RE: Final[re.Pattern[str]] = re.compile(
    r"^(.+?)\s+used\s+([\d.]+)%\s+of\s+error\s+budget(?:\s*\(>=\s*([\d.]+)%\))?",
    re.IGNORECASE,
)
_ALERT_TRIGGER_RE: Final[re.Pattern[str]] = re.compile(
    r"^Alert\s+(.+?)\s+fired\s+for\s+([\d.]+)\s+min(?:\s*\(>=\s*([\d.]+)\s*min\))?",
    re.IGNORECASE,
)


def _extract_incident_trigger_clauses(incident: IncidentSection, window_id: str) -> list[str]:
    if incident.triggers:
        return [t.strip() for t in incident.triggers if t.strip()]
    raw = incident.summary.strip()
    for prefix in (
        f"Incident detected in {window_id}: ",
        "Reliability incident: ",
        "Incident triggered: ",
    ):
        if raw.startswith(prefix):
            raw = raw.removeprefix(prefix)
    return [part.strip() for part in raw.split(";") if part.strip()]


def _parse_incident_triggers(
    incident: IncidentSection, window_id: str
) -> tuple[list[tuple[str, tuple[float, float]]], list[tuple[str, list[float]]], float, list[str]]:
    clauses = _extract_incident_trigger_clauses(incident, window_id)
    slo_burns: dict[str, tuple[float, float]] = {}
    alert_totals: dict[str, list[float]] = defaultdict(list)
    alert_thresh_min = 30.0
    other_clauses: list[str] = []
    for clause in clauses:
        if m := _SLO_TRIGGER_RE.match(clause):
            slo_name = m.group(1).strip()
            used = float(m.group(2))
            thresh = float(m.group(3)) if m.group(3) else 50.0
            prev = slo_burns.get(slo_name)
            if prev is None or used > prev[0]:
                slo_burns[slo_name] = (used, thresh)
        elif m := _ALERT_TRIGGER_RE.match(clause):
            if m.group(3):
                alert_thresh_min = float(m.group(3))
            alert_totals[m.group(1).strip()].append(float(m.group(2)))
        else:
            other_clauses.append(clause)
    ordered_slos = sorted(slo_burns.items(), key=lambda pair: -pair[1][0])
    ordered_alerts = sorted(alert_totals.items(), key=lambda pair: -sum(pair[1]))
    return ordered_slos, ordered_alerts, alert_thresh_min, other_clauses


def _build_incident_trigger_charts(
    ordered_slos: Sequence[tuple[str, tuple[float, float]]],
    ordered_alerts: Sequence[tuple[str, list[float]]],
    alert_thresh_min: float,
) -> list[dict[str, Any]]:
    charts: list[dict[str, Any]] = []
    if ordered_slos:
        thresh_pct = ordered_slos[0][1][1]
        charts.append(
            {
                "id": "chart-sre-incident-budgets",
                "kind": "horizontal-bar",
                "title": "SLO error budget used vs. incident threshold",
                "caption": (
                    f"Error budget consumed (%) compared with the {thresh_pct:.0f}% incident "
                    "threshold and 100% exhaustion line."
                ),
                "unit": "%",
                "valueTitle": "Error budget used (%)",
                "labels": [name for name, _ in ordered_slos],
                "datasets": [
                    {
                        "label": "Budget used (%)",
                        "data": [round(vals[0], 1) for _, vals in ordered_slos],
                    }
                ],
                "referenceLines": [
                    {
                        "axis": "x",
                        "value": round(thresh_pct, 1),
                        "label": f"Incident threshold ({thresh_pct:.0f}%)",
                        "color": "warn",
                    },
                    {
                        "axis": "x",
                        "value": 100,
                        "label": "Budget exhausted (100%)",
                        "color": "error",
                    },
                ],
            }
        )
    if ordered_alerts:
        thresh_hours = round(alert_thresh_min / 60.0, 2)
        charts.append(
            {
                "id": "chart-sre-incident-alerts",
                "kind": "horizontal-bar",
                "title": "Incident-triggering alerts vs. duration threshold",
                "caption": (
                    f"Cumulative firing duration (hours) for alerts exceeding the "
                    f"{alert_thresh_min:.0f}-minute threshold (episode counts in parentheses)."
                ),
                "unit": "h",
                "valueTitle": "Cumulative firing hours",
                "labels": [
                    f"{name} ({len(mins)}\u00d7)" if len(mins) > 1 else name
                    for name, mins in ordered_alerts
                ],
                "datasets": [
                    {
                        "label": "Firing hours",
                        "data": [round(sum(mins) / 60.0, 1) for _, mins in ordered_alerts],
                    }
                ],
                "referenceLines": [
                    {
                        "axis": "x",
                        "value": thresh_hours,
                        "label": f"Threshold ({alert_thresh_min:.0f} min)",
                        "color": "warn",
                    }
                ],
            }
        )
    return charts


def _summarize_incident_triggers(
    incident: IncidentSection, window_id: str
) -> tuple[str, str, list[dict[str, Any]]]:
    """Turn raw SLO/alert trigger strings into threshold charts and a one-sentence summary."""
    ordered_slos, ordered_alerts, alert_thresh_min, other_clauses = _parse_incident_triggers(
        incident, window_id
    )
    charts = _build_incident_trigger_charts(ordered_slos, ordered_alerts, alert_thresh_min)

    summary_parts: list[str] = []
    if ordered_slos:
        top_slo, (top_pct, thresh_pct) = ordered_slos[0]
        noun = "SLO" if len(ordered_slos) == 1 else "SLOs"
        summary_parts.append(
            f"{len(ordered_slos)} {noun} exceeded the {thresh_pct:.0f}% error-budget threshold "
            f"(peak: {top_slo} at {top_pct:.1f}%)"
        )
    if ordered_alerts:
        episodes = sum(len(mins) for _, mins in ordered_alerts)
        alert_noun = "alert" if len(ordered_alerts) == 1 else "distinct alerts"
        ep_noun = "episode" if episodes == 1 else "episodes"
        summary_parts.append(
            f"{len(ordered_alerts)} {alert_noun} crossed the {alert_thresh_min:.0f}-minute "
            f"threshold across {episodes} {ep_noun}"
        )
    concise_summary = (
        " and ".join(summary_parts) + "."
        if summary_parts
        else (other_clauses[0] if other_clauses else incident.summary.strip())
    )

    if ordered_slos:
        top_slo, (top_pct, _) = ordered_slos[0]
        concise_root = f"{top_slo} ({top_pct:.1f}% of error budget used)"
    elif ordered_alerts:
        top_alert, mins = ordered_alerts[0]
        concise_root = f"{top_alert} ({sum(mins) / 60.0:.1f} h across {len(mins)} episodes)"
    else:
        concise_root = (incident.root_cause or "").strip()

    return concise_summary, concise_root, charts


def _readiness_summary(readiness: Sequence[RepoReadiness]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for entry in readiness:
        counts: Counter[str] = Counter()
        not_met: list[str] = []
        for fact in entry.facts:
            state = (
                str(fact.value.get("state", fact.status.value))
                if isinstance(fact.value, Mapping)
                else fact.status.value
            )
            counts[state] += 1
            if state == "not met":
                not_met.append(f"{fact.id}: {fact.definition}")
        met = counts.get("met", 0)
        unmet = counts.get("not met", 0)
        partly = counts.get("partly met", 0)
        unread = counts.get("not readable", 0)
        if unmet > 0:
            mark = "Fail"
        elif partly > 0:
            mark = "Warn"
        elif unread > 0:
            mark = NOT_KNOWN
        else:
            mark = "OK" if met > 0 else "Info"
        rows.append(
            {
                "repo": entry.repo,
                "met": met,
                "not_met": unmet,
                "partly_met": partly,
                "not_readable": unread,
                "total": len(entry.facts),
                "status_mark": mark,
                "not_met_items": not_met,
            }
        )
    return rows


def slos_mark(statuses: Sequence[str]) -> str:
    """Give the state of all SLOs: the worst known one, and "OK" only when each SLO is met."""
    if "breached" in statuses:
        return "Fail"
    if "at risk" in statuses:
        return "Warn"
    return "OK" if set(statuses) == {"met"} else NOT_KNOWN


def with_slo_notes(phrase: str, statuses: Sequence[str], *notes: str) -> str:
    """Add notes in brackets to a phrase that counts the SLOs. The notes after the caller notes
    count the SLOs that have too few events for a state and the SLOs with no reading."""
    low = statuses.count("low sample")
    unread = statuses.count(NOT_KNOWN)
    shown = [
        *notes,
        *([f"{low} had too few events"] if low else []),
        *([f"{unread} had no reading"] if unread else []),
    ]
    return f"{phrase} ({'; '.join(shown)})" if shown else phrase


def slos_met_phrase(statuses: Sequence[str]) -> str:
    """Give `2 of 5 SLOs met objective`, with the SLOs that have too few events for a state."""
    return with_slo_notes(
        f"{statuses.count('met')} of {len(statuses)} SLOs met objective", statuses
    )


def build_sre_context(
    data: ReviewData, history: ReviewHistory | None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build SRE & reliability changes context and Chart.js specs."""
    sre: SreReview | None = data.sre
    charts: list[dict[str, Any]] = []
    delta_map: dict[str, SloHistoryDelta] = (
        {item.slo: item for item in history.sre_deltas} if history is not None else {}
    )
    slo_rows: list[dict[str, Any]] = []
    slo_tiles: list[dict[str, Any]] = []

    if sre is not None and (sre.slos or sre.unmeasured_slos):
        met_count = sum(1 for r in sre.slos if r.status == "met")
        at_risk = sum(1 for r in sre.slos if r.status == "at risk")
        breached = sum(1 for r in sre.slos if r.status == "breached")
        # An SLO with too few events has no verdict (DESIGN.md C9), and an SLO with no series
        # has no reading at all (#12259).
        judged = [r for r in sre.slos if r.status != "low sample"]
        unmeasured = len(sre.unmeasured_slos)
        slo_total = len(sre.slos) + unmeasured
        statuses = [r.status for r in sre.slos] + [NOT_KNOWN] * unmeasured
        stage_mark = "OK" if sre.stage_sli is not None and sre.stage_sli.value >= 0.99 else "Warn"
        if any(r.slo == STAGE_SLO and r.status == "low sample" for r in sre.slos):
            stage_mark = NOT_KNOWN
        low_sample = len(sre.slos) - len(judged)
        budgets = [left for r in judged if (left := r.budget_reading) is not None]
        burns = [r.burn_rate.value for r in judged if r.burn_rate is not None]
        min_budget = min(budgets, default=None)
        max_burn = max(burns, default=None)

        slo_tiles = [
            {
                "label": "SLOs met",
                "value": f"{met_count} / {slo_total}",
                "status": slos_mark(statuses),
                "sub": ", ".join(
                    f"{count} {word}"
                    for count, word in (
                        (breached, "breached"),
                        (at_risk, "at risk"),
                        (low_sample, "not known (low sample)"),
                        (unmeasured, "not known (no reading)"),
                    )
                    if count
                )
                or "All targets healthy",
            },
            {
                "label": "Lowest error budget left",
                "value": format_ratio_pct(min_budget),
                "status": ok_only_if_read(
                    "Fail"
                    if (min_budget or 0) < 0
                    else ("Warn" if (min_budget or 0) <= 0.25 else "OK"),
                    len(budgets) == slo_total,
                ),
                "sub": f"Across {len(budgets)} of {slo_total} SLOs",
            },
            {
                "label": "Peak window burn rate",
                "value": f"{format_number(max_burn, decimals=2)}\u00d7"
                if max_burn is not None
                else "-",
                "status": ok_only_if_read(
                    "Fail" if (max_burn or 0) >= 6 else ("Warn" if (max_burn or 0) > 1 else "OK"),
                    len(burns) == slo_total,
                ),
                "sub": f"Across {len(burns)} of {slo_total} SLOs. 1.0\u00d7 is steady budget pace",
            },
            {
                "label": "Stage SLI",
                "value": format_ratio_pct(sre.stage_sli.value)
                if sre.stage_sli is not None
                else "-",
                "status": stage_mark,
                "sub": "7-day roadmap stage outcome ratio",
            },
        ]

        for row in sre.slos:
            delta = delta_map.get(row.slo)
            sli_val = row.sli.value if row.sli is not None else None
            slo_rows.append(
                {
                    "slo": row.slo,
                    "service": row.service,
                    "name": row.name,
                    "objective": format_ratio_pct(row.objective, decimals=2),
                    "sli": format_ratio_pct(sli_val, decimals=2),
                    "hist_sli": format_ratio_pct(delta.hist_avg_sli, decimals=2) if delta else "-",
                    "sli_delta": format_delta_pp(sli_val, delta.hist_avg_sli if delta else None),
                    "budget_left": format_ratio_pct(row.budget_reading),
                    "budget_left_ratio": row.budget_reading,
                    "budget_delta": format_delta_pp(
                        row.budget_reading, delta.hist_avg_budget_left if delta else None
                    ),
                    "burn_rate": (
                        f"{format_number(row.burn_rate.value, decimals=2)}\u00d7"
                        if row.burn_rate is not None
                        else "-"
                    ),
                    "status": row.status,
                    "status_mark": status_mark_key(row.status),
                    "events": format_number(row.events.value, decimals=0),
                }
            )

        for slo in sre.unmeasured_slos:
            service, _, name = slo.partition("/")
            slo_rows.append(
                {
                    "slo": slo,
                    "service": service,
                    "name": name,
                    "objective": "-",
                    "sli": "-",
                    "hist_sli": "-",
                    "sli_delta": {"text": "-", "tone": "neutral"},
                    "budget_left": "-",
                    "budget_left_ratio": None,
                    "budget_delta": {"text": "-", "tone": "neutral"},
                    "burn_rate": "-",
                    "status": NOT_KNOWN,
                    "status_mark": status_mark_key(NOT_KNOWN),
                    "events": "-",
                }
            )

        if sre.slos:
            hist_budget_series = [
                round(delta.hist_avg_budget_left * 100.0, 1)
                if (delta := delta_map.get(row.slo)) is not None
                and delta.hist_avg_budget_left is not None
                else None
                for row in sre.slos
            ]
            charts.append(
                {
                    "id": "chart-sre-budget",
                    "kind": "horizontal-bar",
                    "title": "Error budget remaining by SLO",
                    "caption": (
                        "Error budget remaining (%) per SLO"
                        + (" compared with historical average." if delta_map else ".")
                    ),
                    "unit": "%",
                    "valueTitle": "Error budget remaining (%)",
                    "suggestedMax": 100,
                    "labels": [row.slo for row in sre.slos],
                    "datasets": [
                        {
                            "label": "Current",
                            "data": [
                                round(left * 100.0, 1)
                                if (left := row.budget_reading) is not None
                                else None
                                for row in sre.slos
                            ],
                        },
                        *(
                            [
                                {
                                    "label": "Historical average",
                                    "data": hist_budget_series,
                                    "color": "neutral",
                                }
                            ]
                            if any(val is not None for val in hist_budget_series)
                            else []
                        ),
                    ],
                    "referenceLines": [
                        {
                            "axis": "x",
                            "value": 25,
                            "label": "At-risk threshold (25%)",
                            "color": "warn",
                        },
                        {"axis": "x", "value": 0, "label": "Exhausted (0%)", "color": "error"},
                    ],
                }
            )

    readiness_rows = _readiness_summary(data.readiness)
    readiness_chart: dict[str, Any] | None = None
    if readiness_rows:
        readiness_chart = {
            "id": "chart-sre-readiness",
            "kind": "stacked-horizontal",
            "title": "Production readiness checks by repository",
            "caption": (
                "Counts of met, not met, partly met, and not readable readiness checks per "
                "repository."
            ),
            "unit": "checks",
            "valueTitle": "Checks",
            "labels": [str(row["repo"]) for row in readiness_rows],
            "datasets": [
                {
                    "label": "Met",
                    "data": [row["met"] for row in readiness_rows],
                    "color": "cat1",
                },
                {
                    "label": "Not met",
                    "data": [row["not_met"] for row in readiness_rows],
                    "color": "cat2",
                },
                {
                    "label": "Partly met",
                    "data": [row["partly_met"] for row in readiness_rows],
                    "color": "cat3",
                },
                {
                    "label": "Not readable",
                    "data": [row["not_readable"] for row in readiness_rows],
                    "color": "neutral",
                },
            ],
        }
    incident = sre.incident if sre is not None else None
    incident_timeline_tallies: list[dict[str, Any]] = []
    incident_highlights: list[dict[str, str]] = []
    incident_timeline_total = 0
    if incident is not None and incident.timeline:
        incident_timeline_total = len(incident.timeline)
        src_counts: Counter[str] = Counter(entry.source for entry in incident.timeline)
        source_labels = {
            "alert": "Firing alerts",
            "k8s_commit": "Kubernetes commits",
            "release_tag": "Release tags",
            "error_log": "Error log entries",
        }
        incident_timeline_tallies = [
            {
                "source": src,
                "label": source_labels.get(src, human_label(src)),
                "count": cnt,
            }
            for src, cnt in src_counts.most_common()
        ]
        charts.append(
            {
                "id": "chart-sre-timeline-sources",
                "kind": "horizontal-bar",
                "title": "Incident signals tallied by source",
                "caption": (
                    f"Distribution of {incident_timeline_total:,} recorded incident timeline "
                    "events by signal source."
                ),
                "unit": "events",
                "valueTitle": "Events",
                "labels": [row["label"] for row in incident_timeline_tallies],
                "datasets": [
                    {
                        "label": "Events",
                        "data": [row["count"] for row in incident_timeline_tallies],
                    }
                ],
            }
        )
        priority_entries = [e for e in incident.timeline if e.source != "error_log"]
        sample_errors = [e for e in incident.timeline if e.source == "error_log"][:5]
        selected = [*priority_entries[:12], *sample_errors][:15]
        incident_highlights = [
            {
                "time": format_datetime_human(entry.time_utc),
                "source": source_labels.get(entry.source, human_label(entry.source)),
                "event": entry.event[:180] + ("…" if len(entry.event) > 180 else ""),
            }
            for entry in selected
        ]

    has_any = bool(slo_rows or incident or readiness_rows)
    incident_summary = ""
    incident_root_cause = ""
    if incident is not None:
        incident_summary, incident_root_cause, trigger_charts = _summarize_incident_triggers(
            incident, data.window.id
        )
        charts = [*trigger_charts, *charts]
    return (
        {
            "has_data": has_any,
            "slo_tiles": _mark_unread_tiles(slo_tiles),
            "slo_rows": slo_rows,
            "incident": incident,
            "incident_summary": incident_summary,
            "incident_root_cause": incident_root_cause,
            "incident_timeline_tallies": incident_timeline_tallies,
            "incident_timeline_total": incident_timeline_total,
            "incident_highlights": incident_highlights,
            "readiness_rows": readiness_rows,
            "readiness_chart": readiness_chart,
            "prior_count": len(history.prior_windows) if history else 0,
        },
        charts,
    )


def _extract_releases(facts: Mapping[str, Fact]) -> list[dict[str, Any]]:
    by_tag: dict[str, dict[str, Any]] = {}
    gh_rel = facts.get("github.release_list")
    if gh_rel is not None and gh_rel.status is FactStatus.OK and isinstance(gh_rel.value, list):
        for item in gh_rel.value:
            if not isinstance(item, Mapping):
                continue
            tag = str(item.get("tag_name") or "")
            if not tag:
                continue
            raw_date = str(item.get("published_at") or item.get("created_at") or "")[:10]
            by_tag[tag] = {
                "tag": tag,
                "name": str(item.get("name") or tag),
                "date": format_date_human(raw_date) if raw_date else "-",
                "date_iso": raw_date,
                "prerelease": bool(item.get("prerelease", False)),
                "source": "GitHub release",
            }
    git_tags = facts.get("git.release_tags")
    if (
        git_tags is not None
        and git_tags.status is FactStatus.OK
        and isinstance(git_tags.value, list)
    ):
        for item in git_tags.value:
            if not isinstance(item, Mapping):
                continue
            tag = str(item.get("tag") or "")
            if not tag or tag in by_tag:
                continue
            raw_date = str(item.get("created") or "")[:10]
            by_tag[tag] = {
                "tag": tag,
                "name": tag,
                "date": format_date_human(raw_date) if raw_date else "-",
                "date_iso": raw_date,
                "prerelease": False,
                "source": "Git tag",
            }
    return sorted(by_tag.values(), key=lambda r: (r["date_iso"], r["tag"]), reverse=True)


def _as_int(value: Any) -> int:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _as_str_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(lbl) for lbl in value]
    return []


def _extract_work_items(facts: Mapping[str, Fact]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    issues_fact = facts.get("listing.issues_work")
    if (
        issues_fact is not None
        and issues_fact.status is FactStatus.OK
        and isinstance(issues_fact.value, list)
    ):
        for row in issues_fact.value:
            if not isinstance(row, Mapping):
                continue
            action = str(row.get("action") or row.get("state") or "issue")
            reason = row.get("state_reason")
            outcome = (
                f"{action} ({reason})"
                if reason and "closed" in action
                else action.replace("_", " ")
            )
            labels = _as_str_list(row.get("labels"))
            items.append(
                {
                    "number": f"#{row.get('number', '')}",
                    "kind": "issue",
                    "kind_label": "Issue",
                    "title": str(row.get("title") or ""),
                    "outcome": outcome,
                    "status_mark": status_mark_key("completed" if "closed" in action else "opened"),
                    "labels": labels,
                    "milestone": str(row.get("milestone") or "-"),
                }
            )
    pulls_fact = facts.get("listing.pulls_work")
    if (
        pulls_fact is not None
        and pulls_fact.status is FactStatus.OK
        and isinstance(pulls_fact.value, list)
    ):
        for row in pulls_fact.value:
            if not isinstance(row, Mapping):
                continue
            labels = _as_str_list(row.get("labels"))
            items.append(
                {
                    "number": f"#{row.get('number', '')}",
                    "kind": "pull",
                    "kind_label": "Pull request",
                    "title": str(row.get("title") or ""),
                    "outcome": "merged",
                    "status_mark": "OK",
                    "labels": labels,
                    "milestone": str(row.get("milestone") or "-"),
                }
            )
    if not items:
        merged_titles = facts.get("listing.merged_titles")
        if (
            merged_titles is not None
            and merged_titles.status is FactStatus.OK
            and isinstance(merged_titles.value, list)
        ):
            for idx, title in enumerate(merged_titles.value, start=1):
                items.append(
                    {
                        "number": f"PR-{idx}",
                        "kind": "pull",
                        "kind_label": "Pull request",
                        "title": str(title),
                        "outcome": "merged",
                        "status_mark": "OK",
                        "labels": [],
                        "milestone": "-",
                    }
                )
    return items


def _extract_label_breakdown(facts: Mapping[str, Fact]) -> list[dict[str, Any]]:
    fact = facts.get("listing.work_by_label")
    if fact is None or fact.status is not FactStatus.OK or not isinstance(fact.value, list):
        return []
    rows: list[dict[str, Any]] = []
    for item in fact.value:
        if not isinstance(item, Mapping):
            continue
        rows.append(
            {
                "label": str(item.get("label") or "unlabeled"),
                "family": str(item.get("family") or "other"),
                "issues_opened": _as_int(item.get("issues_opened")),
                "issues_closed": _as_int(item.get("issues_closed")),
                "pulls_merged": _as_int(item.get("pulls_merged")),
                "total": _as_int(item.get("total")),
            }
        )
    return rows


def _role_churn_chart(facts: Mapping[str, Fact]) -> dict[str, Any] | None:
    churn_fact = facts.get("git.churn")
    if (
        churn_fact is None
        or churn_fact.status is not FactStatus.OK
        or not isinstance(churn_fact.value, Mapping)
    ):
        return None
    by_role = churn_fact.value.get("by_role")
    if not isinstance(by_role, Mapping):
        return None
    role_rows = [
        (str(role), entry)
        for role, entry in by_role.items()
        if isinstance(entry, Mapping)
        and (_as_int(entry.get("added")) or _as_int(entry.get("deleted")))
    ]
    if not role_rows:
        return None
    return {
        "id": "chart-codebase-churn",
        "kind": "horizontal-bar",
        "title": "Codebase line changes by contributor role and generated paths",
        "caption": (
            "Lines added and deleted broken down by human authors, GitHub App roles, "
            "and generated paths."
        ),
        "unit": "lines",
        "valueTitle": "Lines",
        "labels": [
            f"{role} ({_as_int(entry.get('commits')):,} commits)"
            if _as_int(entry.get("commits")) > 0
            else role
            for role, entry in role_rows
        ],
        "datasets": [
            {
                "label": "Lines added",
                "data": [_as_int(entry.get("added")) for _, entry in role_rows],
                "color": "cat1",
            },
            {
                "label": "Lines deleted",
                "data": [_as_int(entry.get("deleted")) for _, entry in role_rows],
                "color": "cat2",
            },
        ],
    }


def _codebase_churn_chart(facts: Mapping[str, Fact]) -> dict[str, Any] | None:
    if (role_chart := _role_churn_chart(facts)) is not None:
        return role_chart

    net_fact = facts.get("git.net_change")
    if (
        net_fact is None
        or net_fact.status is not FactStatus.OK
        or not isinstance(net_fact.value, Mapping)
    ):
        return None
    all_b = net_fact.value.get("all")
    gen_b = net_fact.value.get("generated")
    if not isinstance(all_b, Mapping):
        return None
    all_add = _as_int(all_b.get("added"))
    all_del = _as_int(all_b.get("deleted"))
    if not (all_add or all_del):
        return None
    gen_add = _as_int(gen_b.get("added")) if isinstance(gen_b, Mapping) else 0
    gen_del = _as_int(gen_b.get("deleted")) if isinstance(gen_b, Mapping) else 0
    return {
        "id": "chart-codebase-churn",
        "kind": "bar",
        "title": "Codebase line changes (hand-written vs. generated)",
        "caption": "Lines added and deleted across hand-written and generated paths.",
        "unit": "lines",
        "valueTitle": "Lines",
        "labels": ["Hand-written", "Generated"],
        "datasets": [
            {"label": "Lines added", "data": [max(0, all_add - gen_add), gen_add], "color": "cat1"},
            {
                "label": "Lines deleted",
                "data": [max(0, all_del - gen_del), gen_del],
                "color": "cat2",
            },
        ],
    }


def _codebase_hotspots_chart(facts: Mapping[str, Fact]) -> dict[str, Any] | None:
    hotspots_fact = facts.get("git.hotspots")
    if (
        hotspots_fact is None
        or hotspots_fact.status is not FactStatus.OK
        or not isinstance(hotspots_fact.value, list)
    ):
        return None
    top_hot = [
        row
        for row in hotspots_fact.value
        if isinstance(row, Mapping) and row.get("path") and _as_int(row.get("commits")) > 0
    ][:10]
    if not top_hot:
        return None
    return {
        "id": "chart-codebase-hotspots",
        "kind": "horizontal-bar",
        "title": "Most frequently modified files (top 10)",
        "caption": "Files touched by the most commits.",
        "unit": "commits",
        "valueTitle": "Commits",
        "labels": [str(row["path"]) for row in top_hot],
        "datasets": [
            {
                "label": "Commits",
                "data": [_as_int(row.get("commits")) for row in top_hot],
            }
        ],
    }


def _build_codebase_charts(
    facts: Mapping[str, Fact],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Build Chart.js graphics showing how the codebase is changing."""
    codebase_charts: list[dict[str, Any]] = []
    commit_types_fact = facts.get("git.commit_types")
    commit_types: dict[str, int] = (
        {
            str(k): int(v)
            for k, v in commit_types_fact.value.items()
            if isinstance(v, (int, float)) and int(v) > 0
        }
        if commit_types_fact is not None
        and commit_types_fact.status is FactStatus.OK
        and isinstance(commit_types_fact.value, Mapping)
        else {}
    )
    if commit_types:
        ordered_types = sorted(commit_types.items(), key=lambda pair: (-pair[1], pair[0]))
        codebase_charts.append(
            {
                "id": "chart-work-commit-types",
                "kind": "horizontal-bar",
                "title": "Commits by conventional type",
                "caption": "Distribution of commits across change categories.",
                "unit": "commits",
                "valueTitle": "Commits",
                "labels": [pair[0] for pair in ordered_types],
                "datasets": [
                    {
                        "label": "Commits",
                        "data": [pair[1] for pair in ordered_types],
                    }
                ],
            }
        )

    for optional_chart in (_codebase_churn_chart(facts), _codebase_hotspots_chart(facts)):
        if optional_chart is not None:
            codebase_charts.append(optional_chart)

    openspec_fact = facts.get("openspec.deltas")
    if (
        openspec_fact is not None
        and openspec_fact.status is FactStatus.OK
        and isinstance(openspec_fact.value, Mapping)
    ):
        delta_pairs = [
            (str(k).capitalize(), _as_int(v))
            for k, v in openspec_fact.value.items()
            if _as_int(v) > 0
        ]
        if delta_pairs:
            codebase_charts.append(
                {
                    "id": "chart-codebase-openspec",
                    "kind": "bar",
                    "title": "Specification requirement deltas",
                    "caption": "OpenSpec requirements added, modified, removed, or renamed.",
                    "unit": "requirements",
                    "valueTitle": "Requirements",
                    "labels": [pair[0] for pair in delta_pairs],
                    "datasets": [
                        {
                            "label": "Requirements",
                            "data": [pair[1] for pair in delta_pairs],
                        }
                    ],
                }
            )

    rel_bumps_fact = facts.get("git.releases")
    if (
        rel_bumps_fact is not None
        and rel_bumps_fact.status is FactStatus.OK
        and isinstance(rel_bumps_fact.value, Mapping)
    ):
        bump_pairs = [
            (str(k).capitalize(), _as_int(v))
            for k, v in rel_bumps_fact.value.items()
            if _as_int(v) > 0
        ]
        if bump_pairs:
            codebase_charts.append(
                {
                    "id": "chart-work-releases",
                    "kind": "horizontal-bar",
                    "title": "Releases by semver bump",
                    "caption": "Release tag counts by semantic version level.",
                    "unit": "releases",
                    "valueTitle": "Releases",
                    "labels": [pair[0] for pair in bump_pairs],
                    "datasets": [
                        {
                            "label": "Releases",
                            "data": [pair[1] for pair in bump_pairs],
                        }
                    ],
                }
            )

    return codebase_charts, commit_types


# An entity has one color in each chart (DESIGN.md C7). The commits are the context of the tickets.
_ENTITY_COLORS: Final[dict[str, str]] = {
    "listing.issues_closed": "cat1",
    "listing.pulls_merged": "cat2",
    "listing.issues_opened": "cat3",
    "git.commits": "neutral",
}
# A colored entity keeps the dash pattern of its series in each line chart (DESIGN.md C7). The
# neutral commits series has no pattern: its direct end label names it.
_ENTITY_DASHES: Final[dict[str, tuple[int, ...]]] = {
    "listing.issues_closed": SERIES_DASHES[0],
    "listing.pulls_merged": SERIES_DASHES[1],
    "listing.issues_opened": SERIES_DASHES[2],
}


def _trend_series_style(fact_id: str, colored: bool) -> dict[str, Any]:
    """The color and the dash pattern of a trend line, which a single series does not get
    (DESIGN.md C7)."""
    if not colored:
        return {}
    style: dict[str, Any] = {"color": _ENTITY_COLORS[fact_id]}
    dash = _ENTITY_DASHES.get(fact_id)
    if dash is not None:
        style["dash"] = list(dash)
    return style


def _ticket_datasets(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "label": human_label(fact_id),
            "data": [row[fact_id.removeprefix("listing.")] for row in rows],
            "color": _ENTITY_COLORS[fact_id],
        }
        for fact_id in ("listing.issues_closed", "listing.pulls_merged", "listing.issues_opened")
    ]


def _build_ticket_mix_charts(
    label_rows: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build graphics tallying tickets by type, priority, scope, and top label values."""
    ticket_charts: list[dict[str, Any]] = []
    by_family_rows: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in label_rows:
        by_family_rows[str(row["family"]).lower()].append(row)

    type_rows = sorted(by_family_rows.get("type", []), key=lambda r: -r["total"])[:10]
    if type_rows:
        ticket_charts.append(
            {
                "id": "chart-tickets-by-type",
                "kind": "stacked-horizontal",
                "title": "Tickets worked by type",
                "caption": "Closed issues, merged pull requests, and opened issues tallied by type label.",
                "unit": "items",
                "valueTitle": "Items",
                "labels": [str(r["label"]).removeprefix("type/") for r in type_rows],
                "datasets": _ticket_datasets(type_rows),
            }
        )

    prio_rows = sorted(by_family_rows.get("priority", []), key=lambda r: str(r["label"]))
    if prio_rows:
        ticket_charts.append(
            {
                "id": "chart-tickets-by-priority",
                "kind": "horizontal-bar",
                "title": "Tickets worked by priority",
                "caption": "Active issues and pull requests grouped by priority level.",
                "unit": "items",
                "valueTitle": "Items",
                "labels": [str(r["label"]).removeprefix("priority/") for r in prio_rows],
                "datasets": [
                    {
                        "label": "Items",
                        "data": [r["total"] for r in prio_rows],
                    }
                ],
            }
        )

    scope_rows = sorted(by_family_rows.get("scope", []), key=lambda r: -r["total"])[:10]
    if scope_rows:
        ticket_charts.append(
            {
                "id": "chart-tickets-by-scope",
                "kind": "stacked-horizontal",
                "title": "Tickets worked by area (top 10 scopes)",
                "caption": "Work concentration across repository areas and subsystems.",
                "unit": "items",
                "valueTitle": "Items",
                "labels": [str(r["label"]).removeprefix("scope/") for r in scope_rows],
                "datasets": _ticket_datasets(scope_rows),
            }
        )

    if label_rows:
        top_labels = list(label_rows[:12])
        ticket_charts.append(
            {
                "id": "chart-work-by-label",
                "kind": "stacked-horizontal",
                "title": "Work breakdown by top label values",
                "caption": "Issues closed, merged pull requests, and issues opened per label.",
                "unit": "items",
                "valueTitle": "Work items",
                "labels": [str(row["label"]) for row in top_labels],
                "datasets": _ticket_datasets(top_labels),
            }
        )

    family_cards: list[dict[str, Any]] = []
    for fam in ("effort", "value", "source", "status"):
        rows = sorted(by_family_rows.get(fam, []), key=lambda r: -r["total"])
        if rows:
            family_cards.append(
                {
                    "family": fam.capitalize(),
                    "entries": [
                        {
                            "name": str(r["label"]).removeprefix(f"{fam}/"),
                            "total": r["total"],
                            "closed": r["issues_closed"],
                            "prs": r["pulls_merged"],
                        }
                        for r in rows[:6]
                    ],
                }
            )
    return ticket_charts, family_cards


def build_work_breakdown_context(
    data: ReviewData, facts: Mapping[str, Fact]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build codebase change graphics, ticket mix tallies, and drill-down payloads."""
    releases = _extract_releases(facts)
    work_items = _extract_work_items(facts)
    label_rows = _extract_label_breakdown(facts)
    all_labels = sorted({lbl for item in work_items for lbl in item["labels"]})

    codebase_charts, commit_types = _build_codebase_charts(facts)
    ticket_charts, family_cards = _build_ticket_mix_charts(label_rows)
    charts = [*codebase_charts, *ticket_charts]

    by_family: dict[str, int] = defaultdict(int)
    for row in label_rows:
        by_family[row["family"]] += row["total"]
    family_summary = [
        {"family": fam, "total": count}
        for fam, count in sorted(by_family.items(), key=lambda p: (-p[1], p[0]))
    ]

    issues_list = [
        {
            "number": int(str(item["number"]).lstrip("#"))
            if str(item["number"]).lstrip("#").isdigit()
            else 0,
            "title": item["title"],
            "action": item["outcome"],
            "state": item["outcome"],
            "labels": item["labels"],
            "milestone": item["milestone"],
        }
        for item in work_items
        if item["kind"] == "issue"
    ]
    pulls_list = [
        {
            "number": int(str(item["number"]).lstrip("#"))
            if str(item["number"]).lstrip("#").isdigit()
            else 0,
            "title": item["title"],
            "labels": item["labels"],
            "milestone": item["milestone"],
        }
        for item in work_items
        if item["kind"] == "pull"
    ]

    release_summary: dict[str, Any] | None = None
    if releases:
        oldest = releases[-1]
        newest = releases[0]
        release_summary = {
            "count": len(releases),
            "first_tag": oldest["tag"],
            "latest_tag": newest["tag"],
            "date_span": (
                f"{oldest['date']} \u2013 {newest['date']}"
                if oldest["date"] != newest["date"]
                else newest["date"]
            ),
        }

    return (
        {
            "releases": releases,
            "release_summary": release_summary,
            "work_items": work_items,
            "issues": issues_list,
            "pulls": pulls_list,
            "label_rows": label_rows,
            "family_summary": family_summary,
            "family_cards": family_cards,
            "all_labels": all_labels,
            "commit_types": commit_types,
            "codebase_charts": codebase_charts,
            "ticket_charts": ticket_charts,
        },
        charts,
    )


def _extract_firing_alerts(facts: Mapping[str, Fact]) -> tuple[list[dict[str, Any]], float]:
    firing_rows: list[dict[str, Any]] = []
    total_hours = 0.0
    firing_fact = facts.get("prometheus.alerts_firing_hours")
    if (
        firing_fact is None
        or firing_fact.status is not FactStatus.OK
        or not isinstance(firing_fact.value, list)
    ):
        return firing_rows, total_hours
    for entry in firing_fact.value:
        if not isinstance(entry, Mapping):
            continue
        labels = entry.get("labels")
        name = (
            str(labels.get("alertname") or "Alert")
            if isinstance(labels, Mapping)
            else str(entry.get("alertname") or "Alert")
        )
        val = entry.get("value")
        if isinstance(val, (int, float)) and not isinstance(val, bool) and val > 0:
            total_hours += float(val)
            firing_rows.append({"name": name, "hours": float(val)})
    firing_rows.sort(key=lambda r: -r["hours"])
    return firing_rows, total_hours


def _extract_alert_rule_groups(facts: Mapping[str, Fact]) -> tuple[Counter[str], int]:
    rule_groups: Counter[str] = Counter()
    total_rules = 0
    rules_fact = facts.get("prometheus.alert_rules")
    if (
        rules_fact is None
        or rules_fact.status is not FactStatus.OK
        or not isinstance(rules_fact.value, list)
    ):
        return rule_groups, total_rules
    for entry in rules_fact.value:
        if not isinstance(entry, Mapping):
            continue
        labels = entry.get("labels")
        raw_group = (
            str(labels.get("rule_group") or "other") if isinstance(labels, Mapping) else "other"
        )
        group_name = raw_group.rsplit(";", 1)[-1].rsplit("/", 1)[-1]
        cnt = _as_int(entry.get("value")) or 1
        rule_groups[group_name] += cnt
        total_rules += cnt
    return rule_groups, total_rules


def build_alerts_context(
    facts: Mapping[str, Fact],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Summarize cluster firing alerts and alert rule counts into tallies and charts."""
    charts: list[dict[str, Any]] = []
    firing_rows, total_firing_hours = _extract_firing_alerts(facts)
    if firing_rows:
        top_firing = firing_rows[:10]
        charts.append(
            {
                "id": "chart-alerts-firing",
                "kind": "horizontal-bar",
                "title": "Top firing alerts (series-hours)",
                "caption": f"Top {len(top_firing)} of {len(firing_rows)} firing alerts by series-hours.",
                "unit": "h",
                "valueTitle": "Series-hours",
                "labels": [r["name"] for r in top_firing],
                "datasets": [
                    {
                        "label": "Series-hours",
                        "data": [round(r["hours"], 1) for r in top_firing],
                    }
                ],
            }
        )

    rule_groups, total_rules = _extract_alert_rule_groups(facts)
    top_groups = rule_groups.most_common(10)
    if top_groups:
        charts.append(
            {
                "id": "chart-alerts-rules-by-group",
                "kind": "horizontal-bar",
                "title": "Configured alert rules by group (top 10)",
                "caption": f"{total_rules:,} total alert rules across {len(rule_groups)} rule groups.",
                "unit": "rules",
                "valueTitle": "Rules",
                "labels": [g[0] for g in top_groups],
                "datasets": [
                    {
                        "label": "Rules",
                        "data": [g[1] for g in top_groups],
                    }
                ],
            }
        )

    firing_read = ok_fact(facts, "prometheus.alerts_firing_hours") is not None
    rules_read = ok_fact(facts, "prometheus.alert_rules") is not None
    tiles: list[dict[str, Any]] = []
    if firing_rows or total_rules:
        tiles = [
            {
                "label": "Distinct alerts fired",
                "value": format_number(len(firing_rows) if firing_read else None),
                "status": "Fail" if len(firing_rows) >= 20 else ("Warn" if firing_rows else "OK"),
                "sub": f"Top: {firing_rows[0]['name']}"
                if firing_rows
                else ("No alerts fired" if firing_read else "No reading of the firing hours"),
            },
            {
                "label": "Total firing duration",
                "value": f"{format_number(total_firing_hours, decimals=1)}\u00a0h"
                if firing_read
                else "-",
                "status": "Warn" if total_firing_hours > 0 else "OK",
                "sub": "Cumulative series-hours",
            },
            {
                "label": "Configured alert rules",
                "value": format_number(total_rules if rules_read else None),
                "status": "Info",
                "sub": f"Across {len(rule_groups)} rule groups"
                if rules_read
                else "No reading of the rules",
            },
        ]

    return (
        {
            "has_data": bool(firing_rows or total_rules),
            "tiles": _mark_unread_tiles(tiles),
            "firing_read": firing_read,
            "rules_read": rules_read,
            "firing_rows": [
                {"name": r["name"], "hours": f"{format_number(r['hours'], decimals=1)}\u00a0h"}
                for r in firing_rows
            ],
            "rule_groups": [{"group": g[0], "rules": g[1]} for g in rule_groups.most_common()],
            "total_rules": total_rules,
        },
        charts,
    )


def build_metrics_charts(
    data: ReviewData, history: ReviewHistory | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build historical metric delta table rows and Chart.js specs for key metric changes."""
    if history is None or not history.metric_deltas:
        return [], []
    comparable = [
        item
        for item in history.metric_deltas
        if item.hist_avg is not None and (item.current != 0 or item.hist_avg != 0)
    ]
    rows: list[dict[str, Any]] = []
    for item in comparable:
        lower_better = any(
            tok in item.fact_id
            for tok in ("latency", "lead_time", "error", "spend", "restarts", "pressure", "throttl")
        )
        delta = format_delta_pct(item.current, item.hist_avg, lower_is_better=lower_better)
        rows.append(
            {
                "fact_id": item.fact_id,
                "label": human_label(item.fact_id),
                "section": human_label(item.section),
                "unit": item.unit,
                "current": format_number(item.current),
                "previous": format_number(item.previous) if item.previous is not None else "-",
                "hist_avg": format_number(item.hist_avg) if item.hist_avg is not None else "-",
                "delta": delta,
                "pct_change": (
                    round(((item.current - item.hist_avg) / abs(item.hist_avg)) * 100.0, 1)
                    if item.hist_avg
                    else None
                ),
            }
        )

    charts: list[dict[str, Any]] = []
    pct_items = [r for r in rows if r["pct_change"] is not None][:12]
    if pct_items:
        charts.append(
            {
                "id": "chart-metrics-delta",
                "kind": "horizontal-bar",
                "title": "Key metrics change vs. historical average (%)",
                "caption": (
                    f"Percentage change relative to the average of "
                    f"{len(history.prior_windows)} prior window(s)."
                ),
                "unit": "%",
                "valueTitle": "Change vs. historical average (%)",
                "beginAtZero": False,
                "labels": [r["label"] for r in pct_items],
                "datasets": [
                    {
                        "label": "% vs historical average",
                        "data": [r["pct_change"] for r in pct_items],
                    }
                ],
                "referenceLines": [
                    {"axis": "x", "value": 0, "label": "Historical average (0%)", "color": "muted"}
                ],
            }
        )

    trend_candidates = [
        item
        for item in history.metric_deltas
        if item.fact_id in _ENTITY_COLORS and len(item.series) >= 2
    ]
    if trend_candidates:
        labels = [*history.prior_windows, data.window.id]
        charts.append(
            {
                "id": "chart-activity-trend",
                "kind": "line",
                "title": "Delivery volume trend across review windows",
                "caption": f"Commits, merged pull requests, and issues across {len(labels)} windows.",
                "unit": "items",
                "valueTitle": "Count",
                "labels": labels,
                "datasets": [
                    {
                        "label": human_label(item.fact_id),
                        "data": [
                            next((pt.value for pt in item.series if pt.window_id == label), None)
                            for label in labels
                        ],
                    }
                    # A single series has the text color, which the renderer gives (DESIGN.md C7).
                    | _trend_series_style(item.fact_id, len(trend_candidates) > 1)
                    for item in trend_candidates
                ],
            }
        )
    return rows, charts


def build_kpi_strip(
    data: ReviewData,
    facts: Mapping[str, Fact],
    ci_ctx: Mapping[str, Any],
    sre_ctx: Mapping[str, Any],
    history: ReviewHistory | None,
) -> list[dict[str, Any]]:
    """Build top-level executive KPI cards."""
    deltas = _delta_by_id(history)
    commits = int_fact(facts, "git.commits")
    prs = int_fact(facts, "listing.pulls_merged")
    issues_opened = int_fact(facts, "listing.issues_opened")
    issues_closed = int_fact(facts, "listing.issues_closed")
    releases = int_fact(facts, "github.releases")
    if releases is None:
        releases = int_fact(facts, "git.releases")

    commit_delta = deltas.get("git.commits")
    pr_delta = deltas.get("listing.pulls_merged")
    pr_lead = float_fact(facts, "listing.lead_time_median")

    kpis: list[dict[str, Any]] = [
        {
            "label": "Commits",
            "value": format_number(commits),
            "delta": format_delta_pct(
                float(commits) if commits is not None else None,
                commit_delta.hist_avg if commit_delta else None,
            ),
            "status": "OK" if commits else "Info",
        },
        {
            "label": "Pull requests merged",
            "value": format_number(prs),
            "delta": (
                {"text": f"Median {format_number(pr_lead, decimals=0)} min", "tone": "neutral"}
                if pr_lead is not None
                else format_delta_pct(
                    float(prs) if prs is not None else None,
                    pr_delta.hist_avg if pr_delta else None,
                )
            ),
            "status": "OK" if prs else "Info",
        },
        {
            "label": "Issues closed / opened",
            "value": (
                f"{format_number(issues_closed)} / {format_number(issues_opened)}"
                if (issues_closed is not None or issues_opened is not None)
                else "-"
            ),
            "delta": {
                "text": f"{format_number(releases)} releases shipped"
                if releases is not None
                else "Releases not known",
                "tone": "neutral",
            },
            "status": NOT_KNOWN
            if issues_closed is None or issues_opened is None
            else ("OK" if issues_closed else "Info"),
        },
        {
            "label": "CI/CD success rate",
            "value": ci_ctx.get("success_rate_text", "-") if ci_ctx.get("has_data") else "-",
            "delta": ci_ctx.get("rate_delta", {"text": "No runs", "tone": "neutral"}),
            "status": ci_ctx.get("status_mark", NOT_KNOWN),
        },
        {
            "label": "CI/CD avg duration",
            "value": ci_ctx.get("avg_duration_text", "-") if ci_ctx.get("has_data") else "-",
            "delta": ci_ctx.get("duration_delta", {"text": "No runs", "tone": "neutral"}),
            "status": "Info",
        },
    ]

    slo_rows = sre_ctx.get("slo_rows") or []
    if slo_rows:
        met = sum(1 for r in slo_rows if r["status"] == "met")
        kpis.append(
            {
                "label": "SLOs met",
                "value": f"{met} / {len(slo_rows)}",
                "delta": {
                    "text": f"vs {sre_ctx.get('prior_count', 0)} prior windows"
                    if sre_ctx.get("prior_count")
                    else "First SRE window",
                    "tone": "neutral",
                },
                "status": slos_mark([r["status"] for r in slo_rows]),
            }
        )
    else:
        ok_count = sum(1 for f in data.facts if f.status is FactStatus.OK)
        kpis.append(
            {
                "label": "Metric coverage",
                "value": f"{ok_count} / {len(data.facts)}" if data.facts else "-",
                "delta": {
                    "text": f"{format_ratio_pct(ok_count / len(data.facts) if data.facts else None)} measured",
                    "tone": "neutral",
                },
                "status": "OK" if ok_count == len(data.facts) else "Info",
            }
        )
    return _mark_unread_tiles(kpis)


def build_executive_summary(
    data: ReviewData,
    facts: Mapping[str, Fact],
    ci_ctx: Mapping[str, Any],
    sre_ctx: Mapping[str, Any],
) -> str:
    """Compose a concise, human-readable executive lead paragraph from `ReviewData`."""
    commits = int_fact(facts, "git.commits")
    prs = int_fact(facts, "listing.pulls_merged")
    issues_closed = int_fact(facts, "listing.issues_closed")
    issues_opened = int_fact(facts, "listing.issues_opened")
    releases = int_fact(facts, "github.releases")
    if releases is None:
        releases = int_fact(facts, "git.releases")

    parts: list[str] = [
        f"Recorded {count_phrase(commits, 'commits')}, {count_phrase(prs, 'merged pull requests')}, "
        f"{count_phrase(issues_closed, 'closed issues')}, {count_phrase(issues_opened, 'opened issues')} "
        f"and {count_phrase(releases, 'releases')}."
    ]
    if ci_ctx.get("has_data") and ci_ctx.get("total_runs", 0) > 0:
        ci_line = f"CI/CD completed {ci_ctx['total_runs']:,} runs at {ci_ctx['success_rate_text']} success"
        if ci_ctx.get("from_detail") and ci_ctx.get("avg_duration_text") != "-":
            ci_line += f" with a mean duration of {ci_ctx['avg_duration_text']}"
        parts.append(f"{ci_line}.")
    slo_rows = sre_ctx.get("slo_rows") or []
    if slo_rows:
        parts.append(f"In this window {slos_met_phrase([r['status'] for r in slo_rows])}.")
    ok_count = sum(1 for f in data.facts if f.status is FactStatus.OK)
    err_count = sum(1 for f in data.facts if f.status is FactStatus.ERROR)
    cov = f"{ok_count} of {len(data.facts)} catalog metrics were measured"
    if err_count:
        cov += f" ({err_count} source errors)"
    if data.disagreements:
        cov += f", with {len(data.disagreements)} cross-source disagreements"
    parts.append(f"{cov}.")
    return " ".join(parts)


def group_unavailable_facts(facts: Sequence[Fact]) -> list[dict[str, Any]]:
    """Group skipped, expired, and errored facts by `(status, reason)` so noise stays collapsed."""
    grouped: dict[tuple[str, str], list[Fact]] = defaultdict(list)
    for fact in facts:
        if fact.status is FactStatus.OK:
            continue
        reason = (fact.reason or fact.status.value).strip()
        grouped[(fact.status.value, reason)].append(fact)
    order = {"error": 0, "expired": 1, "skipped": 2}
    groups: list[dict[str, Any]] = []
    for (status, reason), members in sorted(
        grouped.items(), key=lambda item: (order.get(item[0][0], 9), -len(item[1]), item[0][1])
    ):
        groups.append(
            {
                "status": status,
                "status_mark": status_mark_key(status),
                "reason": reason,
                "count": len(members),
                "facts": [
                    {
                        "id": f.id,
                        "label": human_label(f.id),
                        "section": human_label(f.section),
                        "source": f.source,
                        "anchor": f"fact-{f.id.replace('.', '-')}",
                    }
                    for f in members
                ],
            }
        )
    return groups


def is_detail_only_fact(fact_id: str) -> bool:
    """Return True when a fact is rendered in a dedicated breakdown table instead of the summary table."""
    return fact_id in _DETAIL_ONLY_FACTS
