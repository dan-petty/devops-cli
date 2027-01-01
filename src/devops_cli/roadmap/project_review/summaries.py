"""Executive summary highlights and 1-3 sentence per-section summaries for Project Reviews (#10101)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final

from devops_cli.roadmap.job_grade import JobGrade
from devops_cli.roadmap.project_review.data import (
    Fact,
    FactStatus,
    ReviewData,
    ReviewHistory,
    SelfImprovementReview,
)
from devops_cli.roadmap.project_review.figures import has_no_result
from devops_cli.roadmap.project_review.presentation import (
    NOT_KNOWN,
    count_phrase,
    float_fact,
    format_duration,
    format_number,
    format_ratio_pct,
    human_label,
    int_fact,
    ok_fact,
    ok_only_if_read,
    slos_mark,
    slos_met_phrase,
    with_slo_notes,
)


def _as_int(val: Any) -> int:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return round(val)
    return 0


def _as_float(val: Any) -> float | None:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    return None


def _vector_entries(facts: Mapping[str, Fact], fact_id: str) -> list[Mapping[str, Any]]:
    fact = ok_fact(facts, fact_id)
    if fact is None or not isinstance(fact.value, list):
        return []
    return [row for row in fact.value if isinstance(row, Mapping)]


def _sum_vector_values(entries: Sequence[Mapping[str, Any]]) -> float:
    total = 0.0
    for row in entries:
        val = row.get("value")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            total += float(val)
    return total


def _delta_by_id(history: ReviewHistory | None) -> dict[str, Any]:
    if history is None:
        return {}
    return {item.fact_id: item for item in history.metric_deltas}


def _pct_shift(current: float, baseline: float | None) -> str | None:
    if baseline is None or baseline == 0:
        return None
    pct = ((current - baseline) / abs(baseline)) * 100.0
    sign = "+" if pct > 0 else ""
    return f"{sign}{pct:.1f}%"


# The readings of the state of the cluster, with the name that a sentence gives them.
_CLUSTER_READINGS: Final[dict[str, str]] = {
    "prometheus.node_oom_kills": "the OOM kills",
    "prometheus.working_set_over_limit": "the memory use",
    "prometheus.cpu_throttling": "the CPU throttling",
    "prometheus.restarting_containers": "the container restarts",
    "prometheus.alerts_firing_hours": "the firing alerts",
}


def _unread_sentence(facts: Mapping[str, Fact], *fact_ids: str) -> str:
    """Name the readings of the cluster that are missing, or give an empty text."""
    unread = [_CLUSTER_READINGS[one] for one in fact_ids if ok_fact(facts, one) is None]
    if not unread:
        return ""
    *first, last = unread
    return f"There is no reading of {f'{", ".join(first)} and {last}' if first else last}."


def _statuses(slo_rows: Sequence[Mapping[str, Any]]) -> list[str]:
    return [str(row.get("status")) for row in slo_rows]


def _worst(breached: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    """The breached SLO with the least error budget. A breached SLO has events, so it has a budget."""
    return min(breached, key=lambda row: row["budget_left_ratio"])


def _slo_outage_sentence(sre_ctx: Mapping[str, Any]) -> tuple[str, str]:
    """Give the sentence and the state mark of the SLOs and the incident."""
    slo_rows = sre_ctx.get("slo_rows") or []
    breached = [r for r in slo_rows if r.get("status") == "breached"]
    at_risk = [r for r in slo_rows if r.get("status") == "at risk"]
    incident = sre_ctx.get("incident")
    mark = "Fail" if incident is not None else slos_mark(_statuses(slo_rows))

    if not (incident is not None or breached or at_risk):
        if not slo_rows:
            return "No SLO was read in this window, so it is not known if an outage occurred.", mark
        if mark == "OK":
            return (
                f"No incidents triggered and all {len(slo_rows)} tracked SLOs met objective.",
                mark,
            )
        return f"No incidents triggered. {slos_met_phrase(_statuses(slo_rows))}.", mark

    parts: list[str] = []
    if breached:
        worst = _worst(breached)
        parts.append(
            with_slo_notes(
                f"{len(breached)} of {len(slo_rows)} SLOs breached",
                _statuses(slo_rows),
                f"worst: {worst['slo']} at {worst['budget_left']} error budget left",
            )
        )
    elif at_risk:
        parts.append(
            with_slo_notes(
                f"{len(at_risk)} of {len(slo_rows)} SLOs are at risk", _statuses(slo_rows)
            )
        )
    elif incident is not None:
        parts.append("an incident postmortem triggered")
    if sre_ctx.get("incident_root_cause"):
        cause = str(sre_ctx["incident_root_cause"]).strip().rstrip(".")
        parts.append(f"primary cause: {cause}")
    return "; ".join(parts) + ".", mark


def _build_outages_highlight(
    facts: Mapping[str, Fact],
    sre_ctx: Mapping[str, Any],
    alerts_ctx: Mapping[str, Any],
) -> dict[str, str]:
    lead, status = _slo_outage_sentence(sre_ctx)
    sentences = [lead]

    firing_rows = alerts_ctx.get("firing_rows") or []
    oom_kills = int_fact(facts, "prometheus.node_oom_kills") or 0
    restarts = _vector_entries(facts, "prometheus.restarting_containers")

    ops_parts: list[str] = []
    if firing_rows:
        ops_parts.append(
            f"{len(firing_rows)} alert rules fired (top: {firing_rows[0]['name']} at {firing_rows[0]['hours']})"
        )
    if oom_kills > 0:
        ops_parts.append(f"{oom_kills:,} node OOM kills")
    if restarts:
        ops_parts.append(f"{len(restarts)} restarting containers")
    if ops_parts:
        sentences.append("Cluster telemetry flagged " + ", ".join(ops_parts) + ".")
    sentences.append(
        _unread_sentence(
            facts,
            "prometheus.alerts_firing_hours",
            "prometheus.node_oom_kills",
            "prometheus.restarting_containers",
        )
    )

    if oom_kills > 0 and status != "Fail":
        status = "Warn"
    status = ok_only_if_read(status, ok_fact(facts, "prometheus.node_oom_kills") is not None)
    text = " ".join(filter(None, sentences))
    return {"label": "Outages & reliability", "status": status, "text": text}


def _build_direction_highlight(
    facts: Mapping[str, Fact],
    work_ctx: Mapping[str, Any],
    history: ReviewHistory | None,
) -> dict[str, str]:
    commits = int_fact(facts, "git.commits")
    prs = int_fact(facts, "listing.pulls_merged")
    closed = int_fact(facts, "listing.issues_closed")
    opened = int_fact(facts, "listing.issues_opened")

    if closed is None or opened is None:
        status = NOT_KNOWN
        backlog_phrase = "with no reading of the change of the backlog"
    elif (net := closed - opened) > 0:
        status = "OK"
        backlog_phrase = f"burning down the backlog by {net:,} net issues ({closed:,} closed versus {opened:,} opened)"
    elif net < 0:
        status = "Warn"
        backlog_phrase = f"growing the backlog by {abs(net):,} net issues ({closed:,} closed versus {opened:,} opened)"
    else:
        status = "OK"
        backlog_phrase = (
            f"keeping issue intake balanced ({closed:,} closed versus {opened:,} opened)"
        )

    deltas = _delta_by_id(history)
    commit_delta = deltas.get("git.commits")
    trend_tag = ""
    if commit_delta is not None and commit_delta.hist_avg:
        shift = _pct_shift(commit_delta.current, commit_delta.hist_avg)
        if shift:
            trend_tag = f" ({shift} versus historical avg)"

    sentences = [
        f"Delivery recorded {count_phrase(commits, 'commits')}{trend_tag} and "
        f"{count_phrase(prs, 'merged PRs')}, {backlog_phrase}."
    ]

    extras: list[str] = []
    release_summary = work_ctx.get("release_summary")
    if isinstance(release_summary, Mapping) and release_summary.get("count"):
        extras.append(
            f"{release_summary['count']} releases ({release_summary['first_tag']} \u2192 {release_summary['latest_tag']})"
        )
    req_fact = ok_fact(facts, "openspec.requirements")
    if req_fact is not None and isinstance(req_fact.value, Mapping):
        base_r = req_fact.value.get("base")
        head_r = req_fact.value.get("head")
        if isinstance(base_r, int) and isinstance(head_r, int):
            diff = head_r - base_r
            sign = "+" if diff >= 0 else ""
            extras.append(
                f"OpenSpec requirements moved {base_r:,} \u2192 {head_r:,} ({sign}{diff:,})"
            )
    if extras:
        sentences.append("Scope progressed through " + " and ".join(extras) + ".")

    return {"label": "Project direction", "status": status, "text": " ".join(sentences[:2])}


def _ci_perf_sentence(ci_ctx: Mapping[str, Any]) -> tuple[str, str]:
    if not (ci_ctx.get("has_data") and ci_ctx.get("total_runs", 0) > 0):
        return "No CI/CD workflow runs were recorded for baseline comparison.", NOT_KNOWN

    ignored = {"", "-", "No baseline", "No runs"}
    ci_text = f"CI/CD ran {ci_ctx['total_runs']:,} jobs at {ci_ctx['success_rate_text']} success"
    rate_txt = str((ci_ctx.get("rate_delta") or {}).get("text", ""))
    if rate_txt not in ignored:
        ci_text += f" ({rate_txt})"
    avg_dur = str(ci_ctx.get("avg_duration_text") or "-")
    if avg_dur != "-":
        ci_text += f" with {avg_dur} mean duration"
        dur_txt = str((ci_ctx.get("duration_delta") or {}).get("text", ""))
        if dur_txt not in ignored:
            ci_text += f" ({dur_txt})"
    return ci_text + ".", str(ci_ctx["status_mark"])


def _build_performance_highlight(
    facts: Mapping[str, Fact],
    ci_ctx: Mapping[str, Any],
) -> dict[str, str]:
    ci_sentence, status = _ci_perf_sentence(ci_ctx)
    sentences = [ci_sentence]

    perf_bits: list[str] = []
    pr_lead = float_fact(facts, "listing.lead_time_median")
    if pr_lead is not None:
        perf_bits.append(f"median PR lead time {format_number(pr_lead, decimals=0)} min")
    svc_slo = float_fact(facts, "prometheus.service_slo1")
    if svc_slo is not None:
        perf_bits.append(f"service SLI {format_ratio_pct(svc_slo)}")
    throttled = _vector_entries(facts, "prometheus.cpu_throttling")
    if throttled:
        perf_bits.append(f"{len(throttled)} CPU-throttled containers or pods")
        status = "Fail" if status == "Fail" else "Warn"
    mem_hot = _vector_entries(facts, "prometheus.working_set_over_limit")
    if mem_hot:
        perf_bits.append(f"{len(mem_hot)} containers over 80% memory limit")
        status = "Fail" if status == "Fail" else "Warn"
    if perf_bits:
        sentences.append("Runtime & delivery efficiency: " + ", ".join(perf_bits) + ".")
    unread = _unread_sentence(
        facts, "prometheus.working_set_over_limit", "prometheus.cpu_throttling"
    )
    sentences.append(unread)

    status = ok_only_if_read(status, not unread)
    return {"label": "Performance", "status": status, "text": " ".join(filter(None, sentences))}


def _below_lowest_band(row: Mapping[str, Any]) -> bool:
    """Tell if a job is graded below the lowest band. This grade has no number."""
    return row.get("verdict") == JobGrade.COIN_FLIP


def _format_grade_changes(si: SelfImprovementReview) -> str | None:
    prev_map = {
        str(r.get("job", "")): r.get("grade") for r in si.previous_grades if isinstance(r, Mapping)
    }
    grade_bits: list[str] = []
    graded = [
        (row, grade)
        for row in si.grades
        if (grade := _as_float(row.get("grade"))) is not None or _below_lowest_band(row)
    ]
    # The jobs below the lowest band come first, because the line has room for 3 jobs.
    graded.sort(key=lambda item: item[1] is not None)
    for row, grade in graded[:3]:
        job = str(row.get("job") or "-")
        prev = _as_float(prev_map.get(job))
        if grade is None:
            grade_bits.append(f"{job} {JobGrade.COIN_FLIP}")
        elif prev is not None:
            delta = grade - prev
            sign = "+" if delta >= 0 else ""
            grade_bits.append(f"{job} {grade:.1f} ({sign}{delta:.1f})")
        else:
            grade_bits.append(f"{job} {grade:.1f}")
    return ("Workflow eval grades: " + ", ".join(grade_bits)) if grade_bits else None


def _count_effects(effects: Sequence[Mapping[str, Any]]) -> tuple[int, int, int]:
    """Count the effects that are better, that are worse and that have no result."""
    verdicts = [
        str(effect.get("verdict", "")).lower().removeprefix("associated ") for effect in effects
    ]
    return verdicts.count("better"), verdicts.count("worse"), sum(map(has_no_result, verdicts))


def _evals_from_self_improvement(si: SelfImprovementReview) -> dict[str, str]:
    grade_text = _format_grade_changes(si)
    no_grade = (
        "No job had enough attempts for a grade"
        if si.grades
        else "There is no reading of the job grades"
    )
    parts = [grade_text or no_grade]
    if si.interventions_not_read:
        parts.append("interventions were not read")
    worse = no_result = 0
    if si.effects:
        better, worse, no_result = _count_effects(si.effects)
        rest = f", {no_result} with no result" if no_result else ""
        parts.append(
            f"evaluated interventions: {better} better, {worse} worse{rest} "
            f"({len(si.effects)} total)"
        )
    if si.loop_coverage is not None:
        parts.append(f"signal-loop coverage {format_ratio_pct(si.loop_coverage)}")
    warns = worse > 0 or any(map(_below_lowest_band, si.grades))
    status = (
        "Warn"
        if warns
        else ok_only_if_read(
            "OK",
            grade_text is not None and not no_result and not si.interventions_not_read,
        )
    )
    return {"label": "Evals & quality", "status": status, "text": "; ".join(parts) + "."}


def _readiness_phrase(rows: Sequence[Mapping[str, Any]]) -> str:
    """Give `17 of 728 checks (696 not known)`: a check with no reading is not a failed one."""
    met, partly, unread, total = (
        sum(r[key] for r in rows) for key in ("met", "partly_met", "not_readable", "total")
    )
    rest = [f"{n:,} {word}" for n, word in ((partly, "partly met"), (unread, "not known")) if n]
    phrase = f"{met:,} of {total:,} checks"
    return f"{phrase} ({', '.join(rest)})" if rest else phrase


def _build_evals_highlight(
    data: ReviewData,
    facts: Mapping[str, Fact],
    sre_ctx: Mapping[str, Any],
) -> dict[str, str]:
    si = data.self_improvement
    if (
        si is not None
        and not si.expired
        and (si.grades or si.effects or si.loop_coverage is not None)
    ):
        return _evals_from_self_improvement(si)

    tool_rows = _vector_entries(facts, "prometheus.tool_calls")
    ok_calls = sum(
        float(r["value"])
        for r in tool_rows
        if isinstance(r.get("value"), (int, float))
        and str((r.get("labels") or {}).get("outcome", "")).lower() == "ok"
    )
    total_calls = _sum_vector_values(tool_rows)
    limit_hits = _sum_vector_values(_vector_entries(facts, "prometheus.tool_limit_hits"))
    readiness_rows = sre_ctx.get("readiness_rows") or []

    bits: list[str] = []
    # No reading of this path replaces the grades of the jobs, so none gives "OK".
    status = NOT_KNOWN
    if total_calls > 0:
        rate = ok_calls / total_calls
        bits.append(
            f"agentic tool calls of all repositories succeeded {format_ratio_pct(rate)} "
            f"across {round(total_calls):,} calls"
        )
        if rate < 0.9:
            status = "Warn"
    if limit_hits > 0:
        bits.append(f"{round(limit_hits):,} tool-cap limit hits")
    if readiness_rows:
        bits.append(f"repository readiness passed {_readiness_phrase(readiness_rows)}")
    if bits:
        text = (
            "Agentic quality telemetry: "
            + ", ".join(bits)
            + ". Workflow eval grade history was not attached for this window."
        )
    else:
        text = "No self-improvement eval grades or agentic tool telemetry were attached for this window."
    if si is not None and not si.expired and si.interventions_not_read:
        text += " The interventions were not read."
    return {"label": "Evals & quality", "status": status, "text": text}


def build_executive_highlights(
    data: ReviewData,
    facts: Mapping[str, Fact],
    ci_ctx: Mapping[str, Any],
    sre_ctx: Mapping[str, Any],
    alerts_ctx: Mapping[str, Any],
    work_ctx: Mapping[str, Any],
    history: ReviewHistory | None,
) -> list[dict[str, str]]:
    """Build structured Executive Summary bullet highlights covering outages, direction, performance, and evals."""
    return [
        _build_outages_highlight(facts, sre_ctx, alerts_ctx),
        _build_direction_highlight(facts, work_ctx, history),
        _build_performance_highlight(facts, ci_ctx),
        _build_evals_highlight(data, facts, sre_ctx),
    ]


def build_overview_section_summaries(
    data: ReviewData,
    facts: Mapping[str, Fact],
    sre_ctx: Mapping[str, Any],
    alerts_ctx: Mapping[str, Any],
    ci_ctx: Mapping[str, Any],
    work_ctx: Mapping[str, Any],
    metric_delta_rows: Sequence[Mapping[str, Any]],
    history: ReviewHistory | None,
) -> dict[str, str]:
    """Generate 1-3 sentence summaries for the four top-level executive overview sections."""
    return {
        "sre": _summarize_sre_section(sre_ctx, alerts_ctx),
        "ci_cd": _summarize_ci_section(data, ci_ctx),
        "work_breakdown": _summarize_work_section(facts, work_ctx),
        "metrics": _summarize_metrics_section(metric_delta_rows, history),
    }


def _summarize_sre_section(sre_ctx: Mapping[str, Any], alerts_ctx: Mapping[str, Any]) -> str:
    slo_rows = sre_ctx.get("slo_rows") or []
    firing_rows = alerts_ctx.get("firing_rows") or []
    readiness_rows = sre_ctx.get("readiness_rows") or []
    sentences: list[str] = []

    if slo_rows:
        breached = [r for r in slo_rows if r.get("status") == "breached"]
        if breached:
            worst = _worst(breached)
            sentences.append(
                f"{slos_met_phrase(_statuses(slo_rows))} and {len(breached)} breached error budget, "
                f"led by {worst['slo']} ({worst['budget_left']} budget left)."
            )
        elif slos_mark(_statuses(slo_rows)) == "OK":
            sentences.append(
                f"All {len(slo_rows)} tracked SLOs met objective with healthy error budget remaining."
            )
        else:
            sentences.append(f"{slos_met_phrase(_statuses(slo_rows))}.")
    else:
        sentences.append("No Sloth SLO evaluations were recorded for this review window.")

    if firing_rows:
        sentences.append(
            f"Cluster alerting recorded {len(firing_rows)} firing alert rules, led by "
            f"{firing_rows[0]['name']} ({firing_rows[0]['hours']})."
        )
    elif alerts_ctx.get("total_rules") and alerts_ctx.get("firing_read"):
        sentences.append(
            f"None of the {alerts_ctx['total_rules']:,} configured cluster alert rules fired during this window."
        )

    if readiness_rows:
        sentences.append(
            f"Repository operational readiness passed {_readiness_phrase(readiness_rows)} "
            f"across {len(readiness_rows)} repositories."
        )
    return " ".join(sentences[:3])


def _summarize_ci_section(data: ReviewData, ci_ctx: Mapping[str, Any]) -> str:
    if not ci_ctx.get("has_data") or ci_ctx.get("total_runs", 0) == 0:
        return (
            "No completed GitHub Actions workflow runs were captured in this window. "
            "Future windows with workflow telemetry automatically compare success rate and runtime against the trailing baseline."
        )
    sentences = [
        f"Workflows completed {ci_ctx['total_runs']:,} runs at {ci_ctx['success_rate_text']} success "
        f"({ci_ctx['succeeded']:,} passed, {ci_ctx['failed']:,} failed)."
    ]
    if ci_ctx.get("avg_duration_text") and ci_ctx["avg_duration_text"] != "-":
        dur_delta = (ci_ctx.get("duration_delta") or {}).get("text", "")
        delta_note = (
            f" ({dur_delta})"
            if dur_delta and dur_delta not in {"-", "No baseline", "No runs"}
            else ""
        )
        sentences.append(
            f"Mean workflow duration averaged {ci_ctx['avg_duration_text']}{delta_note}."
        )
    if data.ci_cd and data.ci_cd.workflows:
        with_dur = [
            wf for wf in data.ci_cd.workflows if wf.avg_duration_s is not None and wf.runs > 0
        ]
        if with_dur:
            slowest = max(with_dur, key=lambda wf: wf.avg_duration_s or 0.0)
            sentences.append(
                f"The longest-running workflow was {slowest.name} at "
                f"{format_duration(slowest.avg_duration_s)} across {slowest.runs:,} runs."
            )
    return " ".join(sentences[:3])


def _summarize_work_section(facts: Mapping[str, Fact], work_ctx: Mapping[str, Any]) -> str:
    commits = int_fact(facts, "git.commits")
    prs = int_fact(facts, "listing.pulls_merged")
    closed = int_fact(facts, "listing.issues_closed")
    opened = int_fact(facts, "listing.issues_opened")
    net_text = ""
    if closed is not None and opened is not None:
        net = closed - opened
        net_text = f" ({abs(net):,} net backlog {'reduction' if net >= 0 else 'growth'})"

    sentences = [
        f"Engineering shipped {count_phrase(commits, 'commits')} and "
        f"{count_phrase(prs, 'merged pull requests')}, closing {count_phrase(closed, 'issues')} "
        f"and opening {count_phrase(opened, 'issues')}{net_text}."
    ]
    release_summary = work_ctx.get("release_summary")
    if isinstance(release_summary, Mapping) and release_summary.get("count"):
        sentences.append(
            f"{release_summary['count']} releases were published from {release_summary['first_tag']} "
            f"to {release_summary['latest_tag']}."
        )
    label_rows = work_ctx.get("label_rows") or []
    if label_rows:
        top = label_rows[0]
        sentences.append(
            f"The highest-volume work label was {top['label']} with {top['total']:,} tagged items."
        )
    return " ".join(sentences[:3])


def _summarize_metrics_section(
    metric_delta_rows: Sequence[Mapping[str, Any]],
    history: ReviewHistory | None,
) -> str:
    if not metric_delta_rows or history is None or not history.prior_windows:
        return (
            "This window establishes the local baseline because no prior review windows are stored yet. "
            "Subsequent weekly reviews automatically compare up to 8 trailing windows for directional shifts."
        )
    up = sum(1 for r in metric_delta_rows if (r.get("pct_change") or 0) > 0)
    down = sum(1 for r in metric_delta_rows if (r.get("pct_change") or 0) < 0)
    sentences = [
        f"Compared {len(metric_delta_rows)} numeric metrics against {len(history.prior_windows)} prior "
        f"review windows ({up} rose, {down} declined)."
    ]
    with_delta = [r for r in metric_delta_rows if isinstance(r.get("pct_change"), (int, float))]
    if with_delta:
        biggest = max(with_delta, key=lambda r: abs(float(r["pct_change"])))
        sentences.append(
            f"The largest shift was {biggest['label']} at {biggest['delta']['text']} "
            f"({biggest['current']} versus {biggest['hist_avg']} historical avg)."
        )
    return " ".join(sentences[:3])


def _summarize_changes(facts: Mapping[str, Fact]) -> str:
    commits = count_phrase(int_fact(facts, "git.commits"), "commits")
    sentences: list[str] = []
    ct_fact = ok_fact(facts, "git.commit_types")
    if ct_fact is not None and isinstance(ct_fact.value, Mapping) and ct_fact.value:
        top_types = sorted(
            ((str(k), int(v)) for k, v in ct_fact.value.items() if isinstance(v, (int, float))),
            key=lambda kv: -kv[1],
        )[:3]
        mix = ", ".join(f"{k} ({v:,})" for k, v in top_types)
        sentences.append(f"Recorded {commits} led by {mix}.")
    else:
        sentences.append(f"Recorded {commits} in the repository during this window.")
    nc_fact = ok_fact(facts, "git.net_change")
    if nc_fact is not None and isinstance(nc_fact.value, Mapping):
        all_nc = nc_fact.value.get("all")
        if isinstance(all_nc, Mapping):
            added = _as_int(all_nc.get("added", 0))
            deleted = _as_int(all_nc.get("deleted", 0))
            files = _as_int(all_nc.get("files", 0))
            sentences.append(
                f"Net codebase diff touched {files:,} files (+{added:,} / -{deleted:,} lines)."
            )
    hotspots = ok_fact(facts, "git.hotspots")
    if hotspots is not None and isinstance(hotspots.value, list) and hotspots.value:
        first = hotspots.value[0]
        if isinstance(first, Mapping) and first.get("path"):
            sentences.append(
                f"The most frequently changed file was {first['path']} ({first.get('commits', 0)} commits)."
            )
    return " ".join(sentences[:3])


def _summarize_activity(facts: Mapping[str, Fact]) -> str:
    closed = int_fact(facts, "listing.issues_closed")
    opened = int_fact(facts, "listing.issues_opened")
    prs = int_fact(facts, "listing.pulls_merged")
    lead = float_fact(facts, "listing.lead_time_median")
    sentences = [
        f"GitHub activity logged {count_phrase(prs, 'merged pull requests')}, "
        f"{count_phrase(closed, 'closed issues')}, and {count_phrase(opened, 'opened issues')}."
    ]
    if lead is not None:
        sentences.append(
            f"Median pull request lead time was {format_number(lead, decimals=1)} minutes."
        )
    return " ".join(sentences[:3])


def _summarize_openspec(facts: Mapping[str, Fact]) -> str:
    req_fact = ok_fact(facts, "openspec.requirements")
    delta_fact = ok_fact(facts, "openspec.deltas")
    sentences: list[str] = []
    if req_fact is not None and isinstance(req_fact.value, Mapping):
        base_r = req_fact.value.get("base")
        head_r = req_fact.value.get("head")
        if isinstance(base_r, int) and isinstance(head_r, int):
            diff = head_r - base_r
            sign = "+" if diff >= 0 else ""
            sentences.append(
                f"OpenSpec requirements moved from {base_r:,} to {head_r:,} ({sign}{diff:,} net)."
            )
    if delta_fact is not None and isinstance(delta_fact.value, Mapping):
        added = _as_int(delta_fact.value.get("ADDED", 0))
        modified = _as_int(delta_fact.value.get("MODIFIED", 0))
        removed = _as_int(delta_fact.value.get("REMOVED", 0))
        sentences.append(
            f"Spec deltas applied {added:,} additions, {modified:,} modifications, and {removed:,} removals."
        )
    unread = ok_fact(facts, "openspec.unread_changes")
    if unread is not None and isinstance(unread.value, list):
        sentences.append(f"{len(unread.value)} OpenSpec changes remained unread.")
    return (
        " ".join(sentences[:3])
        or "OpenSpec specification tracking recorded changes in this window."
    )


def _summarize_service(facts: Mapping[str, Fact]) -> str:
    slo1 = float_fact(facts, "prometheus.service_slo1")
    stage_sli = float_fact(facts, "prometheus.stage_sli")
    ok_runs = float_fact(facts, "prometheus.stage_successes")
    err_runs = float_fact(facts, "prometheus.stage_errors")
    sentences: list[str] = []
    if slo1 is not None or stage_sli is not None:
        slo1_text, stage_text = (
            format_ratio_pct(ratio) if ratio is not None else "an unknown value"
            for ratio in (slo1, stage_sli)
        )
        sentences.append(
            f"Roadmap service availability measured service SLO1 at {slo1_text} and stage SLI at "
            f"{stage_text}."
        )
    if ok_runs is not None or err_runs is not None:
        ok_text, err_text = (
            count_phrase(round(runs) if runs is not None else None, noun)
            for runs, noun in ((ok_runs, "successful runs"), (err_runs, "errors"))
        )
        sentences.append(f"Pipeline stages completed {ok_text} against {err_text}.")
    return (
        " ".join(sentences[:3])
        or "Service telemetry metrics were collected from Prometheus for this window."
    )


def _summarize_alerts(facts: Mapping[str, Fact]) -> str:
    firing = _vector_entries(facts, "prometheus.alerts_firing_hours")
    notifs = float_fact(facts, "prometheus.notifications")
    failed = float_fact(facts, "prometheus.notifications_failed")
    sentences: list[str] = []
    if firing:
        total_h = _sum_vector_values(firing)
        top = max(firing, key=lambda r: float(r.get("value") or 0.0))
        top_name = str((top.get("labels") or {}).get("alertname") or "alert")
        sentences.append(
            f"{len(firing)} alert series fired for {format_number(total_h, decimals=1)} cumulative hours, "
            f"led by {top_name}."
        )
    elif ok_fact(facts, "prometheus.alerts_firing_hours") is None:
        sentences.append("The firing hours of the alerts are not known.")
    else:
        sentences.append("No firing alert hours were recorded in Prometheus during this window.")
    if notifs is not None:
        if failed is None:
            fail_note = ", and the delivery failures are not known"
        elif failed == 0.0:
            fail_note = " with zero delivery failures"
        else:
            fail_note = f" with {round(failed):,} delivery failures"
        sentences.append(f"Alertmanager dispatched {round(notifs):,} notifications{fail_note}.")
    return " ".join(sentences[:3])


def _summarize_kubernetes(facts: Mapping[str, Fact]) -> str:
    oom = int_fact(facts, "prometheus.node_oom_kills")
    throttled = _vector_entries(facts, "prometheus.cpu_throttling")
    mem_hot = _vector_entries(facts, "prometheus.working_set_over_limit")
    restarts = _vector_entries(facts, "prometheus.restarting_containers")
    pending = int_fact(facts, "prometheus.pending_pods")

    pressure: list[str] = []
    if oom is not None and oom > 0:
        pressure.append(f"{oom:,} node OOM kills")
    if mem_hot:
        pressure.append(f"{len(mem_hot)} containers over 80% memory limit")
    if throttled:
        pressure.append(f"{len(throttled)} CPU-throttled containers or pods")
    if restarts:
        pressure.append(f"{len(restarts)} restarting containers")

    unread = _unread_sentence(
        facts,
        "prometheus.node_oom_kills",
        "prometheus.working_set_over_limit",
        "prometheus.cpu_throttling",
        "prometheus.restarting_containers",
    )

    sentences: list[str] = []
    if pressure:
        sentences.append("Cluster health telemetry flagged " + ", ".join(pressure) + ".")
    elif not unread:
        sentences.append(
            "Cluster workloads ran with no OOM kills, restarts, or CPU/memory pressure alerts."
        )
    if unread:
        sentences.append(unread)
    if pending is not None and pending > 0:
        sentences.append(
            f"Scheduling recorded {pending:,} pending pod events across project namespaces."
        )
    return " ".join(sentences[:3])


def _summarize_agentic_jobs(facts: Mapping[str, Fact]) -> str:
    tool_rows = _vector_entries(facts, "prometheus.tool_calls")
    spend_rows = _vector_entries(facts, "prometheus.spend_by_row")
    limit_rows = _vector_entries(facts, "prometheus.tool_limit_hits")
    sentences: list[str] = []
    total_calls = _sum_vector_values(tool_rows)
    if total_calls > 0:
        ok_calls = sum(
            float(r["value"])
            for r in tool_rows
            if isinstance(r.get("value"), (int, float))
            and str((r.get("labels") or {}).get("outcome", "")).lower() == "ok"
        )
        sentences.append(
            f"Agentic workflows of all repositories executed {round(total_calls):,} tool calls at "
            f"{format_ratio_pct(ok_calls / total_calls)} success."
        )
    total_spend = _sum_vector_values(spend_rows)
    if total_spend > 0:
        sentences.append(f"Job-level model spend of all repositories totaled ${total_spend:,.2f}.")
    total_limits = _sum_vector_values(limit_rows)
    if total_limits > 0:
        sentences.append(f"Guardrails recorded {round(total_limits):,} tool limit hits.")
    return " ".join(sentences[:3]) or "Agentic workflow telemetry was collected for this window."


def _summarize_self_improvement(data: ReviewData) -> str:
    si = data.self_improvement
    if si is None or si.expired:
        return "Self-improvement evaluation history was unavailable or expired for this window."
    sentences: list[str] = []
    if si.grades:
        numeric_grades = [g for r in si.grades if (g := _as_float(r.get("grade"))) is not None]
        low = sum(map(_below_lowest_band, si.grades))
        avg_grade = sum(numeric_grades) / len(numeric_grades) if numeric_grades else 0.0
        if low:
            rest = f", and the others average {avg_grade:.1f}" if numeric_grades else ""
            sentences.append(
                f"Evaluated {len(numeric_grades) + low} workflow grades: {low} below 60{rest}."
            )
        elif numeric_grades:
            sentences.append(
                f"Evaluated {len(numeric_grades)} workflow grades averaging {avg_grade:.1f}."
            )
    if si.effects:
        better, worse, no_result = _count_effects(si.effects)
        rest = f", {no_result} with no result" if no_result else ""
        sentences.append(
            f"Tracked {len(si.effects)} intervention outcomes "
            f"({better} better, {worse} worse{rest})."
        )
    if si.loop_coverage is not None:
        sentences.append(
            f"Signal-to-fix loop coverage stood at {format_ratio_pct(si.loop_coverage)}."
        )
    return " ".join(sentences[:3]) or "Self-improvement diagnostics were recorded for this window."


def _summarize_dependencies(facts: Mapping[str, Fact]) -> str:
    opened = int_fact(facts, "listing.renovate_opened")
    merged = int_fact(facts, "listing.renovate_merged")
    oldest_s = float_fact(facts, "prometheus.oldest_pending_update")
    sentences: list[str] = []
    if opened is not None or merged is not None:
        sentences.append(
            f"Renovate opened {count_phrase(opened, 'dependency updates')} and merged "
            f"{count_phrase(merged, 'dependency updates')} in this window."
        )
    if oldest_s is not None and oldest_s > 0:
        days = oldest_s / 86400.0
        sentences.append(f"The oldest pending dependency update has waited {days:.1f} days.")
    return " ".join(sentences[:3]) or "Dependency automation metrics were measured for this window."


def _summarize_spend(facts: Mapping[str, Fact]) -> str:
    gw = float_fact(facts, "prometheus.gateway_spend")
    cli = float_fact(facts, "prometheus.cli_spend")
    if gw is None and cli is None:
        return "Spend telemetry was collected from Prometheus for this window."
    gw_text, cli_text = (
        f"${usd:,.2f}" if usd is not None else "an unknown amount" for usd in (gw, cli)
    )
    return (
        f"Recorded LLM gateway spend of the repository of {gw_text} and CLI spend of all "
        f"repositories of {cli_text} across the review window."
    )


def build_section_summary(
    sec_id: str,
    sec_title: str,
    sec_facts: Sequence[Fact],
    data: ReviewData,
    history: ReviewHistory | None = None,
) -> str:
    """Generate a concise 1-3 sentence summary for a measured catalog section."""
    del history
    facts_map = {f.id: f for f in sec_facts}
    builders = {
        "changes": lambda: _summarize_changes(facts_map),
        "activity": lambda: _summarize_activity(facts_map),
        "openspec": lambda: _summarize_openspec(facts_map),
        "service": lambda: _summarize_service(facts_map),
        "alerts": lambda: _summarize_alerts(facts_map),
        "kubernetes": lambda: _summarize_kubernetes(facts_map),
        "agentic_jobs": lambda: _summarize_agentic_jobs(facts_map),
        "self_improvement": lambda: _summarize_self_improvement(data),
        "dependencies": lambda: _summarize_dependencies(facts_map),
        "spend": lambda: _summarize_spend(facts_map),
    }
    builder = builders.get(sec_id)
    if builder is not None:
        return builder()

    ok_facts = [f for f in sec_facts if f.status is FactStatus.OK]
    if not ok_facts:
        return f"{sec_title} had no measured metrics in this review window."
    sample = ", ".join(human_label(f.id) for f in ok_facts[:3])
    return f"{sec_title} measured {len(ok_facts)} metrics, including {sample}."
