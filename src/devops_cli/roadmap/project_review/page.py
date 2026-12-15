"""Offline static HTML page builder for project review data with Chart.js visualizations."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from devops_cli.design import ThemeMode
from devops_cli.design.report import report_environment
from devops_cli.roadmap.project_review.assets import (
    CHART_JS_REL_PATH,
    UI_CSS_REL_PATH,
    UI_JS_REL_PATH,
    asset_href,
)
from devops_cli.roadmap.project_review.catalog import Catalog, load_catalog
from devops_cli.roadmap.project_review.data import (
    Fact,
    FactStatus,
    ReviewData,
    ReviewHistory,
)
from devops_cli.roadmap.project_review.figures import (
    WIDE_CHART_TYPES,
    FigureKind,
    ReviewFigure,
    figure_kind,
)
from devops_cli.roadmap.project_review.presentation import (
    build_alerts_context,
    build_ci_cd_context,
    build_executive_summary,
    build_kpi_strip,
    build_metrics_charts,
    build_sre_context,
    build_work_breakdown_context,
    format_bytes,
    format_date_range_human,
    format_delta_pct,
    format_duration,
    format_fact_display,
    format_number,
    format_ratio_pct,
    group_unavailable_facts,
    human_label,
    is_detail_only_fact,
    status_mark_key,
)
from devops_cli.roadmap.project_review.summaries import (
    build_executive_highlights,
    build_overview_section_summaries,
    build_section_summary,
)

_TEMPLATES_DIR: Final[Path] = Path(__file__).with_name("templates")
_TEMPLATE_NAME: Final[str] = "review.html.j2"
_SOURCE_TO_ENTITY: Final[dict[str, str]] = {
    "github": "github",
    "github_runs": "github",
    "listing": "github",
    "prometheus": "prometheus",
    "loki": "prometheus",
    "git": "roadmap-service",
    "lizard": "roadmap-service",
    "openspec": "roadmap-service",
    "functional": "roadmap-service",
    "changelog": "roadmap-service",
    "subjects": "roadmap-service",
    "pull_requests": "roadmap-service",
}
_BUILTIN_SECTION_TITLES: Final[dict[str, str]] = {
    "changes": "Changes",
    "complexity": "Complexity",
}
_DEDICATED_FIGURE_IDS: Final[frozenset[str]] = frozenset(
    {
        "git.commits",
        "git.commit_types",
        "git.net_change",
        "git.churn",
        "git.releases",
        "git.release_tags",
        "github_runs.main_push_runs",
        "listing.issues_work",
        "listing.pulls_work",
        "listing.work_by_label",
        "listing.merged_titles",
        "github.release_list",
    }
)
_SUMMARIZED_LIST_FIGURE_IDS: Final[frozenset[str]] = frozenset(
    {
        "prometheus.alerts_firing_hours",
        "prometheus.alert_rules",
        "git.net_change",
        "git.churn",
        "git.releases",
        "git.hotspots",
        "openspec.deltas",
    }
)
_MAX_FIGURE_TABLE_ROWS: Final[int] = 25


def _fact_entity(fact: Fact, catalog: Catalog) -> str:
    if fact.source in catalog.colors:
        return fact.source
    mapped = _SOURCE_TO_ENTITY.get(fact.source)
    if mapped and mapped in catalog.colors:
        return mapped
    return next(iter(catalog.colors), fact.source)


def _numeric_from_mapping(value: Mapping[str, Any]) -> float | int:
    head = value.get("head")
    if isinstance(head, Mapping):
        for key in ("ccn_max", "ccn_sum", "functions"):
            candidate = head.get(key)
            if isinstance(candidate, (int, float)) and not isinstance(candidate, bool):
                return candidate
    for key in ("added", "commits", "files", "value", "count", "total"):
        candidate = value.get(key)
        if isinstance(candidate, (int, float)) and not isinstance(candidate, bool):
            return candidate
    for candidate in value.values():
        if isinstance(candidate, (int, float)) and not isinstance(candidate, bool):
            return candidate
    return len(value)


def _format_label_mapping(labels: Mapping[str, Any]) -> str:
    clean = {str(k): str(v) for k, v in labels.items() if v not in (None, "")}
    if not clean:
        return "item"
    if len(clean) == 1:
        return next(iter(clean.values()))
    if "gpu" in clean and "modelName" in clean:
        return f"GPU {clean['gpu']} · {clean['modelName']}"
    if "sync_status" in clean and "health_status" in clean:
        return f"{clean['sync_status']} / {clean['health_status']}"
    ns = clean.get("namespace")
    pod = clean.get("pod")
    container = clean.get("container")
    reason = clean.get("reason")
    if ns and (pod or container):
        target = f"{ns}/{pod} ({container})" if (pod and container) else f"{ns}/{pod or container}"
        return f"{target} · {reason}" if reason else target
    if "row" in clean:
        extras = [v for k, v in sorted(clean.items()) if k != "row"]
        return " · ".join([clean["row"], *extras])
    return " · ".join(f"{k}={v}" for k, v in sorted(clean.items()))


def _row_from_mapping(item: Mapping[str, Any], entity: str) -> dict[str, Any]:
    label = item.get("label") or item.get("name") or item.get("path") or item.get("key")
    if label is None:
        raw_labels = item.get("labels") if isinstance(item.get("labels"), Mapping) else None
        if raw_labels is None and isinstance(item.get("metric"), Mapping):
            raw_labels = item["metric"]
        if raw_labels is not None:
            label = _format_label_mapping(raw_labels)
    raw_value = item.get("value")
    if isinstance(raw_value, (int, float)) and not isinstance(raw_value, bool):
        numeric: int | float = raw_value
    else:
        numeric = _numeric_from_mapping(item)
    row: dict[str, Any] = {
        "label": str(label if label is not None else "item"),
        "value": numeric,
        "entity": str(item.get("entity", entity)),
    }
    if "time" in item:
        row["time"] = item["time"]
    return row


def _rows_for_fact(fact: Fact, entity: str) -> tuple[dict[str, Any], ...]:
    val = fact.value
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return ({"label": fact.id, "value": val, "entity": entity},)
    if isinstance(val, Mapping):
        rows: list[dict[str, Any]] = []
        for key, item in val.items():
            if isinstance(item, (int, float)) and not isinstance(item, bool):
                rows.append({"label": str(key), "value": item, "entity": entity})
            elif isinstance(item, Mapping):
                rows.append(
                    {"label": str(key), "value": _numeric_from_mapping(item), "entity": entity}
                )
            else:
                rows.append({"label": str(key), "value": 1, "detail": str(item), "entity": entity})
        return tuple(rows)
    if isinstance(val, list):
        list_rows: list[dict[str, Any]] = []
        for entry in val:
            if isinstance(entry, Mapping):
                list_rows.append(_row_from_mapping(entry, entity))
            else:
                list_rows.append({"label": str(entry), "value": 1, "entity": entity})
        return tuple(list_rows)
    return ({"label": str(val), "value": 1, "entity": entity},)


def _chart_type(rows: tuple[dict[str, Any], ...]) -> str:
    if rows and "time" in rows[0]:
        return "time-series"
    return "auto"


def _grade_figure_rows(si: Any) -> list[dict[str, Any]]:
    grade_rows: list[dict[str, Any]] = []
    for source, suffix, entity in (
        (si.grades, "", "roadmap-service"),
        (si.previous_grades, " (prev)", "github"),
    ):
        for g in source:
            val = g.get("ratio")
            if isinstance(val, (int, float)):
                grade_rows.append(
                    {
                        "label": f"{g.get('job', '')}{suffix}",
                        "value": val,
                        "ci_low": g.get("ci_low"),
                        "ci_high": g.get("ci_high"),
                        "verdict": "previous" if suffix else str(g.get("verdict", "")),
                        "entity": entity,
                    }
                )
    return grade_rows


def _effect_figure_rows(effects: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    eff_rows: list[dict[str, Any]] = []
    for row in effects:
        after_v = row.get("after_value")
        half_w = row.get("ci95_half_width")
        has_ci = (
            isinstance(after_v, (int, float))
            and not isinstance(after_v, bool)
            and isinstance(half_w, (int, float))
            and not isinstance(half_w, bool)
        )
        eff_rows.append(
            {
                "label": f"#{row.get('item', '')} {row.get('label', '')}".strip(),
                "value": after_v if after_v is not None else "-",
                "before": row.get("before_value") if row.get("before_value") is not None else "-",
                "ci_low": float(after_v) - float(half_w) if has_ci else None,  # type: ignore[arg-type]
                "ci_high": float(after_v) + float(half_w) if has_ci else None,  # type: ignore[arg-type]
                "verdict": str(row.get("verdict", "")),
                "p_value": row.get("p_value") if row.get("p_value") is not None else "-",
                "q_value": row.get("q_value") if row.get("q_value") is not None else "-",
                "flags": ", ".join(str(f) for f in (row.get("flags") or ())) or "-",
                "entity": "roadmap-service",
            }
        )
    return eff_rows


def _self_improvement_figures(data: ReviewData) -> list[ReviewFigure]:
    """Build Figure N-1 (grades), N-2 (`dot_interval` effects), and N-3 (rate series) (#5219)."""
    si = data.self_improvement
    if si is None:
        return []
    figs: list[ReviewFigure] = []
    grade_rows = _grade_figure_rows(si)
    if grade_rows:
        figs.append(
            ReviewFigure(
                fact_id="grades.workflows",
                section="self_improvement",
                title="Workflow grades and previous window",
                caption="Workflow success ratios with 95% intervals.",
                n=len(grade_rows),
                window=data.window,
                unit="ratio",
                rows=tuple(grade_rows),
                chart_type="dot_interval",
            )
        )
    if si.effects:
        eff_rows = _effect_figure_rows(si.effects)
        figs.append(
            ReviewFigure(
                fact_id="loop.effects",
                section="self_improvement",
                title="Fix effects with 95% intervals",
                caption="Before/after effects; rows without intervals keep table rows only.",
                n=len(eff_rows),
                window=data.window,
                unit="effect",
                rows=tuple(eff_rows),
                chart_type="dot_interval",
            )
        )
    if si.usage_rate_series:
        figs.append(
            ReviewFigure(
                fact_id="usage_errors.rate",
                section="self_improvement",
                title="Daily CLI usage errors and tool error ratio",
                caption="Daily friction series.",
                n=len(si.usage_rate_series),
                window=data.window,
                unit="rate",
                rows=tuple(dict(row) for row in si.usage_rate_series),
                chart_type="time-series",
            )
        )
    return figs


def page_figures(data: ReviewData, *, catalog: Catalog | None = None) -> list[ReviewFigure]:
    """Return one `ReviewFigure` per OK fact with `n` in `data` plus `self_improvement` figures."""
    active_catalog = catalog or load_catalog()
    figures: list[ReviewFigure] = []
    for fact in data.facts:
        if fact.status is not FactStatus.OK or fact.n is None:
            continue
        entity = _fact_entity(fact, active_catalog)
        rows = _rows_for_fact(fact, entity)
        if not rows:
            continue
        summary = fact.definition.rstrip(".")
        figures.append(
            ReviewFigure(
                fact_id=fact.id,
                section=fact.section,
                title=human_label(fact.id),
                caption=f"{summary} (n={fact.n}).",
                n=fact.n,
                window=data.window,
                unit=fact.unit,
                rows=rows,
                chart_type=_chart_type(rows),
            )
        )
    figures.extend(_self_improvement_figures(data))
    return figures


def _format_cell_number(raw: int | float, *, col: str, unit: str) -> str:
    if col == "value":
        if unit == "ratio":
            return format_ratio_pct(float(raw))
        if unit == "bytes":
            return format_bytes(float(raw))
        if unit == "USD":
            return f"${format_number(float(raw), decimals=2)}"
        if unit == "s":
            return format_duration(float(raw))
    return format_number(raw)


def _clean_table_columns_and_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    unit: str = "",
) -> tuple[list[dict[str, Any]], list[list[dict[str, Any]]]]:
    raw_cols: list[str] = []
    for row in rows:
        for key in row:
            if key == "entity":
                continue
            if key not in raw_cols:
                raw_cols.append(key)
    numeric_flags: list[bool] = []
    for col in raw_cols:
        vals = [row.get(col) for row in rows if row.get(col) not in (None, "-")]
        is_num = bool(vals) and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals
        )
        numeric_flags.append(is_num)
    columns = [
        {"key": col, "label": human_label(col), "is_num": is_num}
        for col, is_num in zip(raw_cols, numeric_flags, strict=True)
    ]
    formatted_rows: list[list[dict[str, Any]]] = []
    for row in rows:
        cells: list[dict[str, Any]] = []
        for col, is_num in zip(raw_cols, numeric_flags, strict=True):
            raw = row.get(col, "-")
            if raw is None or raw == "":
                text = "-"
            elif isinstance(raw, (int, float)) and not isinstance(raw, bool):
                text = _format_cell_number(raw, col=col, unit=unit)
            else:
                text = str(raw)
            cells.append({"text": text, "is_num": is_num})
        formatted_rows.append(cells)
    return columns, formatted_rows


def _figure_chart_spec(figure: ReviewFigure, chart_id: str) -> dict[str, Any] | None:
    kind = figure_kind(figure.n)
    is_table = figure.chart_type != "dot_interval" and kind is FigureKind.TABLE
    if is_table:
        return None
    if figure.chart_type == "dot_interval":
        labels: list[str] = []
        points: list[dict[str, Any]] = []
        intervals: list[dict[str, Any]] = []
        for row in figure.rows:
            val = row.get("value")
            low = row.get("ci_low")
            high = row.get("ci_high")
            if not (isinstance(val, (int, float)) and not isinstance(val, bool)):
                continue
            if not (isinstance(low, (int, float)) and isinstance(high, (int, float))):
                continue
            lbl = str(row.get("label", ""))
            idx = len(labels)
            labels.append(lbl)
            points.append({"x": float(val), "y": lbl})
            intervals.append({"index": idx, "low": float(low), "high": float(high)})
        if not points:
            return None
        return {
            "id": chart_id,
            "kind": "dot-interval",
            "title": figure.title,
            "caption": figure.caption,
            "unit": figure.unit,
            "valueTitle": f"{human_label(figure.unit)} ({figure.unit})",
            "labels": labels,
            "datasets": [{"label": figure.title, "data": points, "color": "cat1"}],
            "intervals": intervals,
        }

    numeric_rows = [
        row
        for row in figure.rows
        if isinstance(row.get("value"), (int, float)) and not isinstance(row.get("value"), bool)
    ]
    if len(numeric_rows) < 2 and figure.chart_type != "time-series":
        return None
    if figure.chart_type == "time-series":
        labels = [str(row.get("time") or row.get("label", "")) for row in numeric_rows]
        return {
            "id": chart_id,
            "kind": "line",
            "title": figure.title,
            "caption": figure.caption,
            "unit": figure.unit,
            "valueTitle": f"{human_label(figure.unit)} ({figure.unit})",
            "labels": labels,
            "datasets": [
                {
                    "label": figure.title,
                    "data": [float(row["value"]) for row in numeric_rows],
                    "color": "cat1",
                    "fill": True,
                }
            ],
        }
    return {
        "id": chart_id,
        "kind": "horizontal-bar",
        "title": figure.title,
        "caption": figure.caption,
        "unit": figure.unit,
        "valueTitle": f"{human_label(figure.unit)} ({figure.unit})",
        "labels": [str(row.get("label", "")) for row in numeric_rows[:15]],
        "datasets": [
            {
                "label": figure.title,
                "data": [float(row["value"]) for row in numeric_rows[:15]],
                "color": "cat1",
            }
        ],
    }


def _render_figure_context(
    figure: ReviewFigure, section_number: int, fig_index: int
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    chart_id = f"chart-fig-{figure.fact_id.replace('.', '-')}-{fig_index}"
    spec = _figure_chart_spec(figure, chart_id)
    columns, table_rows = _clean_table_columns_and_rows(figure.rows, unit=figure.unit)
    total_rows = len(table_rows)
    ctx = {
        "index": f"{section_number}-{fig_index}",
        "fact_id": figure.fact_id,
        "title": figure.title,
        "caption": figure.caption,
        "n": figure.n,
        "is_table": spec is None,
        "has_wide": spec is not None and figure.chart_type in WIDE_CHART_TYPES,
        "chart_id": chart_id if spec is not None else None,
        "columns": columns,
        "table_rows": table_rows[:_MAX_FIGURE_TABLE_ROWS],
        "total_rows": total_rows,
        "rows_truncated": total_rows > _MAX_FIGURE_TABLE_ROWS,
    }
    return ctx, spec


def _rows_table(
    title: str, rows: Sequence[Mapping[str, Any]], *, link_fact_id: str | None = None
) -> dict[str, Any]:
    columns, formatted_rows = _clean_table_columns_and_rows(rows)
    return {
        "title": title,
        "columns": columns,
        "rows": formatted_rows,
        "link_fact_id": link_fact_id,
        "note": None,
    }


def _self_improvement_subsections(data: ReviewData, number: int) -> list[dict[str, Any]]:
    si = data.self_improvement
    if si is None:
        return []
    subs: list[dict[str, Any]] = []
    sub_idx = 0
    if si.expired:
        sub_idx += 1
        subs.append(
            {
                "title": f"{number}.{sub_idx} Window expired",
                "note": si.expired_reason or "expired",
                "columns": [],
                "rows": [],
                "link_fact_id": None,
            }
        )
    effect_display = [*si.effects, *si.invalid_signal_lines]
    specs: tuple[tuple[str, Sequence[Mapping[str, Any]], str | None, str | None], ...] = (
        ("Job grades", si.grades, None, None),
        ("Leading failure modes and items", si.failure_modes, None, None),
        (
            "Improvements and their effect",
            effect_display,
            f"Loop coverage: {si.loop_coverage * 100:.1f}%"
            if si.loop_coverage is not None
            else None,
            None,
        ),
        ("Tool friction", si.usage_ranked, None, None),
        ("Efficiency at job grade 80 or better", si.efficiency_rows, None, None),
        ("Model tier candidates", si.tier_candidates, None, None),
        ("Configuration and ADR changes", si.config_changes, None, None),
        ("Open owner decisions", si.owner_decisions, None, None),
        (
            "Configuration in force and coverage",
            [*si.config_limits, *si.coverage_rows],
            None,
            "prometheus.runner_jobs_slo2",
        ),
    )
    for label, rows, note, link_id in specs:
        if rows or note is not None:
            sub_idx += 1
            sub = _rows_table(f"{number}.{sub_idx} {label}", rows, link_fact_id=link_id)
            if note is not None:
                sub["note"] = note
            subs.append(sub)
    return subs


def _section_order(data: ReviewData, catalog: Catalog) -> list[tuple[str, str]]:
    titles = {**_BUILTIN_SECTION_TITLES, **{sec.id: sec.title for sec in catalog.sections}}
    ordered: list[str] = []
    for fact in data.facts:
        if fact.section not in ordered:
            ordered.append(fact.section)
    if data.self_improvement is not None and "self_improvement" not in ordered:
        if "dependencies" in ordered:
            ordered.insert(ordered.index("dependencies"), "self_improvement")
        elif "agentic_jobs" in ordered:
            ordered.insert(ordered.index("agentic_jobs") + 1, "self_improvement")
        elif "spend" in ordered:
            ordered.insert(ordered.index("spend"), "self_improvement")
        else:
            ordered.append("self_improvement")
    return [(sec_id, titles.get(sec_id, sec_id.replace("_", " ").title())) for sec_id in ordered]


def _safe_json_for_script(payload: Any) -> str:
    """Serialize JSON safely for embedding inside `<script type="application/json">`."""
    return json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")


def _build_metric_sections(
    data: ReviewData,
    catalog: Catalog,
    figures: Sequence[ReviewFigure],
    history: ReviewHistory | None,
    *,
    start_number: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    figs_by_section: dict[str, list[ReviewFigure]] = {}
    for fig in figures:
        if is_detail_only_fact(fig.fact_id) or fig.fact_id in _SUMMARIZED_LIST_FIGURE_IDS:
            continue
        if fig.fact_id in _DEDICATED_FIGURE_IDS and fig.n < 5:
            continue
        figs_by_section.setdefault(fig.section, []).append(fig)

    delta_map = {item.fact_id: item for item in history.metric_deltas} if history else {}
    sections: list[dict[str, Any]] = []
    chart_specs: list[dict[str, Any]] = []

    visible_number = start_number
    for sec_id, sec_title in _section_order(data, catalog):
        sec_facts = [fact for fact in data.facts if fact.section == sec_id]
        ok_facts = [
            fact
            for fact in sec_facts
            if fact.status is FactStatus.OK and not is_detail_only_fact(fact.id)
        ]
        unavailable_count = sum(1 for f in sec_facts if f.status is not FactStatus.OK)
        summary_rows: list[dict[str, Any]] = []
        for fact in ok_facts:
            val_text, is_num = format_fact_display(fact)
            delta = delta_map.get(fact.id)
            delta_info = (
                format_delta_pct(delta.current, delta.hist_avg)
                if delta is not None and delta.hist_avg is not None
                else {"text": "-", "tone": "neutral"}
            )
            summary_rows.append(
                {
                    "id": fact.id,
                    "label": human_label(fact.id),
                    "definition": fact.definition,
                    "value": val_text,
                    "is_num": is_num,
                    "unit": fact.unit,
                    "delta": delta_info,
                    "status_mark": status_mark_key(fact.status.value),
                    "source": fact.source,
                }
            )
        sec_figs = figs_by_section.get(sec_id, ())
        has_measured = bool(
            summary_rows
            or sec_figs
            or (sec_id == "self_improvement" and data.self_improvement is not None)
        )
        number = visible_number if has_measured else 0
        rendered_figs: list[dict[str, Any]] = []
        for fig_idx, fig in enumerate(sec_figs, start=1):
            fig_ctx, spec = _render_figure_context(fig, number, fig_idx)
            rendered_figs.append(fig_ctx)
            if spec is not None:
                chart_specs.append(spec)
        subsections = (
            _self_improvement_subsections(data, number) if sec_id == "self_improvement" else []
        )
        has_measured = bool(summary_rows or rendered_figs or subsections)
        if has_measured:
            visible_number += 1
        sections.append(
            {
                "number": number,
                "id": sec_id,
                "title": sec_title,
                "summary": build_section_summary(sec_id, sec_title, sec_facts, data, history)
                if has_measured
                else "",
                "summary_rows": summary_rows,
                "unavailable_count": unavailable_count,
                "figures": rendered_figs,
                "subsections": subsections,
                "has_measured": has_measured,
            }
        )
    return sections, chart_specs


def render_review_page(
    data: ReviewData,
    *,
    catalog: Catalog | None = None,
    title: str | None = None,
    theme: ThemeMode | None = None,
    asset_base: str = "assets",
    history: ReviewHistory | None = None,
    breadcrumbs: Sequence[Mapping[str, str]] | None = None,
) -> str:
    """Render `data` into a presentation-ready static HTML page with Chart.js visualizations."""
    active_catalog = catalog or load_catalog()
    active_history = history or data.history
    facts_by_id = {fact.id: fact for fact in data.facts}
    figures = page_figures(data, catalog=active_catalog)

    sre_ctx, sre_charts = build_sre_context(data, active_history)
    alerts_ctx, alerts_charts = build_alerts_context(facts_by_id)
    ci_ctx, ci_charts = build_ci_cd_context(data, facts_by_id)
    work_ctx, work_charts = build_work_breakdown_context(data, facts_by_id)
    metric_delta_rows, metric_charts = build_metrics_charts(data, active_history)
    kpis = build_kpi_strip(data, facts_by_id, ci_ctx, sre_ctx, active_history)
    summary = build_executive_summary(data, facts_by_id, ci_ctx, sre_ctx)
    executive_highlights = build_executive_highlights(
        data, facts_by_id, ci_ctx, sre_ctx, alerts_ctx, work_ctx, active_history
    )
    overview_summaries = build_overview_section_summaries(
        data,
        facts_by_id,
        sre_ctx,
        alerts_ctx,
        ci_ctx,
        work_ctx,
        metric_delta_rows,
        active_history,
    )
    coverage_groups = group_unavailable_facts(data.facts)

    sections, section_charts = _build_metric_sections(
        data,
        active_catalog,
        figures,
        active_history,
        start_number=5,
    )
    all_charts = [
        *sre_charts,
        *alerts_charts,
        *ci_charts,
        *work_charts,
        *metric_charts,
        *section_charts,
    ]

    page_title = title if title is not None else f"{data.repo} — Project review ({data.window.id})"
    collection_summary = (
        ", ".join(f"{kind}: {count}" for kind, count in sorted(data.collection.reads.items()))
        or "none"
    )
    window_ctx = {
        "id": data.window.id,
        "kind": data.window.kind.value,
        "start_utc": data.window.start.strftime("%Y-%m-%d %H:%M UTC"),
        "end_utc": data.window.end.strftime("%Y-%m-%d %H:%M UTC"),
        "period_human": format_date_range_human(data.window.start, data.window.end),
        "base_short": data.window.base_sha[:10],
        "head_short": data.window.head_sha[:10],
        "previous_id": data.window.previous_id,
    }
    narrative_items: list[dict[str, Any]] = []
    if data.narrative is not None:
        win_prefix = f"Window {data.window.id} "
        inc_prefix = f"Incident triggered: Incident detected in {data.window.id}: "
        inc_prefix_short = f"Incident detected in {data.window.id}: "
        concise_incident = sre_ctx.get("incident_summary", "")
        for para in data.narrative.paragraphs:
            text = para.text.strip()
            if para.source == "fallback" and (
                text.startswith(f"{win_prefix}facts:")
                or (para.kind == "functional_change" and "0 functional change entries" in text)
            ):
                continue
            if para.kind == "incident" and para.source == "fallback" and concise_incident:
                text = concise_incident
            elif text.startswith(inc_prefix):
                text = concise_incident or text.removeprefix(inc_prefix)
            elif text.startswith(inc_prefix_short):
                text = concise_incident or text.removeprefix(inc_prefix_short)
            elif text.startswith(win_prefix):
                remainder = text.removeprefix(win_prefix)
                text = remainder[0].upper() + remainder[1:] if remainder else text
            narrative_items.append(
                {
                    "kind": para.kind,
                    "source": para.source,
                    "model_name": para.model_name,
                    "text": text,
                }
            )
    narrative_paragraphs = [item["text"] for item in narrative_items]
    page_data_payload = {
        "summary_text": summary,
        "narratives": narrative_items,
        "work_breakdown": {
            "issues": work_ctx.get("issues", []),
            "pulls": work_ctx.get("pulls", []),
            "releases": work_ctx.get("releases", []),
            "labels": work_ctx.get("label_rows", []),
        },
    }
    default_breadcrumbs = (
        list(breadcrumbs)
        if breadcrumbs is not None
        else [
            {"label": "Reports", "href": "../../../../index.html"},
            {"label": "Project reviews", "href": "../../../index.html"},
            {"label": data.repo, "href": "../index.html"},
            {"label": data.window.id, "href": ""},
        ]
    )

    return (
        report_environment(_TEMPLATES_DIR)
        .get_template(_TEMPLATE_NAME)
        .render(
            title=page_title,
            repo=data.repo,
            theme=theme,
            ui_css_src=asset_href(asset_base, UI_CSS_REL_PATH),
            chart_js_src=asset_href(asset_base, CHART_JS_REL_PATH),
            ui_js_src=asset_href(asset_base, UI_JS_REL_PATH),
            page_data_json=_safe_json_for_script(page_data_payload),
            charts_json=_safe_json_for_script(all_charts),
            breadcrumbs=default_breadcrumbs,
            window=window_ctx,
            summary=summary,
            executive_highlights=executive_highlights,
            overview_summaries=overview_summaries,
            kpis=kpis,
            narrative_paragraphs=narrative_paragraphs,
            sre=sre_ctx,
            sre_charts=sre_charts,
            alerts=alerts_ctx,
            alerts_charts=alerts_charts,
            ci_cd=ci_ctx,
            ci_charts=ci_charts,
            work=work_ctx,
            work_charts=work_charts,
            codebase_charts=work_ctx.get("codebase_charts", []),
            ticket_charts=work_ctx.get("ticket_charts", []),
            metric_delta_rows=metric_delta_rows,
            metric_charts=metric_charts,
            sections=sections,
            disagreements=data.disagreements,
            coverage_groups=coverage_groups,
            collection_summary=collection_summary,
            prior_windows=active_history.prior_windows if active_history else [],
        )
    )
