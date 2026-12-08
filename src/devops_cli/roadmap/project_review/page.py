"""Offline static HTML page builder for project review data (#4720)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from devops_cli.design import ThemeMode
from devops_cli.design.report import report_css, report_environment
from devops_cli.roadmap.project_review.catalog import Catalog, load_catalog
from devops_cli.roadmap.project_review.data import Fact, FactStatus, ReviewData
from devops_cli.roadmap.project_review.figures import (
    NARROW_WIDTH,
    WIDE_CHART_TYPES,
    WIDE_WIDTH,
    FigureKind,
    ReviewFigure,
    figure_kind,
    figure_spec,
    svg_markup,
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


def _fact_entity(fact: Fact, catalog: Catalog) -> str:
    if fact.source in catalog.colors:
        return fact.source
    mapped = _SOURCE_TO_ENTITY.get(fact.source)
    if mapped and mapped in catalog.colors:
        return mapped
    return next(iter(catalog.colors), fact.source)


def _numeric_from_mapping(value: Mapping[str, Any]) -> float | int:
    for key in ("added", "files", "value", "count", "total"):
        candidate = value.get(key)
        if isinstance(candidate, (int, float)) and not isinstance(candidate, bool):
            return candidate
    for candidate in value.values():
        if isinstance(candidate, (int, float)) and not isinstance(candidate, bool):
            return candidate
    return len(value)


def _row_from_mapping(item: Mapping[str, Any], entity: str) -> dict[str, Any]:
    label = item.get("label") or item.get("name") or item.get("path") or item.get("key")
    if label is None and isinstance(item.get("metric"), Mapping):
        label = ", ".join(f"{k}={v}" for k, v in sorted(item["metric"].items()))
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
                caption=f"Workflow success ratios with 95% intervals ({data.window.id}).",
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
                caption=f"Before/after effects; rows without intervals keep table rows only ({data.window.id}).",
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
                caption=f"Daily friction series ({data.window.id}).",
                n=len(si.usage_rate_series),
                window=data.window,
                unit="rate",
                rows=tuple(dict(row) for row in si.usage_rate_series),
                chart_type="time-series",
            )
        )
    return figs


def page_figures(data: ReviewData, *, catalog: Catalog | None = None) -> list[ReviewFigure]:
    """Return one `ReviewFigure` per OK fact in `data` plus `self_improvement` figures (#5219)."""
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
                title=fact.id,
                caption=f"{summary} (n={fact.n}, {data.window.id}).",
                n=fact.n,
                window=data.window,
                unit=fact.unit,
                rows=rows,
                chart_type=_chart_type(rows),
            )
        )
    figures.extend(_self_improvement_figures(data))
    return figures


def _format_fact_value(fact: Fact) -> str:
    if fact.status is not FactStatus.OK:
        return fact.reason or fact.status.value
    text = json.dumps(fact.value, separators=(",", ":"))
    return text if len(text) <= 80 else f"{text[:77]}..."


def _table_columns_and_rows(rows: tuple[dict[str, Any], ...]) -> tuple[list[str], list[list[str]]]:
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    table_rows = [[str(row.get(col, "-")) for col in columns] for row in rows]
    return columns, table_rows


def _render_figure_context(
    figure: ReviewFigure, index: int, colors: Mapping[str, str]
) -> dict[str, Any]:
    kind = figure_kind(figure.n)
    is_table = figure.chart_type != "dot_interval" and kind is FigureKind.TABLE
    has_wide = not is_table and figure.chart_type in WIDE_CHART_TYPES
    narrow_light_svg = ""
    narrow_dark_svg = ""
    wide_light_svg = ""
    wide_dark_svg = ""
    if not is_table:
        narrow_spec = figure_spec(figure, width=NARROW_WIDTH, roles=colors)
        if narrow_spec is None:
            is_table = True
            has_wide = False
        else:
            narrow_light_svg = svg_markup(
                narrow_spec, mode="light", title=figure.title, description=figure.caption
            )
            narrow_dark_svg = svg_markup(
                narrow_spec, mode="dark", title=figure.title, description=figure.caption
            )
            if has_wide:
                wide_spec = figure_spec(figure, width=WIDE_WIDTH, roles=colors)
                if wide_spec is not None:
                    wide_light_svg = svg_markup(
                        wide_spec, mode="light", title=figure.title, description=figure.caption
                    )
                    wide_dark_svg = svg_markup(
                        wide_spec, mode="dark", title=figure.title, description=figure.caption
                    )
    columns, table_rows = _table_columns_and_rows(figure.rows)
    return {
        "index": index,
        "fact_id": figure.fact_id,
        "caption": figure.caption,
        "n": figure.n,
        "is_table": is_table,
        "has_wide": has_wide,
        "narrow_light_svg": narrow_light_svg,
        "narrow_dark_svg": narrow_dark_svg,
        "wide_light_svg": wide_light_svg,
        "wide_dark_svg": wide_dark_svg,
        "columns": columns,
        "table_rows": table_rows,
    }


def _rows_table(
    title: str, rows: Sequence[Mapping[str, Any]], *, link_fact_id: str | None = None
) -> dict[str, Any]:
    cols: list[str] = []
    for row in rows:
        for key in row:
            if key not in cols:
                cols.append(key)
    return {
        "title": title,
        "columns": cols,
        "rows": [[str(row.get(c, "-")) for c in cols] for row in rows],
        "link_fact_id": link_fact_id,
        "note": None,
    }


def _self_improvement_subsections(data: ReviewData, number: int) -> list[dict[str, Any]]:
    si = data.self_improvement
    if si is None:
        return []
    subs: list[dict[str, Any]] = []
    if si.expired:
        subs.append(
            {
                "title": f"{number}.1 Window expired",
                "note": si.expired_reason or "expired",
                "columns": [],
                "rows": [],
                "link_fact_id": None,
            }
        )
    effect_display = [*si.effects, *si.invalid_signal_lines]
    specs: tuple[tuple[str, Sequence[Mapping[str, Any]], str | None, str | None], ...] = (
        (f"{number}.1 Job grades", si.grades, None, None),
        (f"{number}.2 Leading failure modes and items", si.failure_modes, None, None),
        (
            f"{number}.3 Improvements and their effect",
            effect_display,
            f"loop.coverage={si.loop_coverage:.2f}" if si.loop_coverage is not None else None,
            None,
        ),
        (f"{number}.4 Tool friction", si.usage_ranked, None, None),
        (f"{number}.5 Efficiency at job grade 80 or better", si.efficiency_rows, None, None),
        (f"{number}.6 Model tier candidates", si.tier_candidates, None, None),
        (f"{number}.7 Configuration and ADR changes", si.config_changes, None, None),
        (f"{number}.8 Open owner decisions", si.owner_decisions, None, None),
        (
            f"{number}.9 Configuration in force and coverage",
            [*si.config_limits, *si.coverage_rows],
            None,
            "prometheus.runner_jobs_slo2",
        ),
    )
    for title, rows, note, link_id in specs:
        if rows or note is not None:
            sub = _rows_table(title, rows, link_fact_id=link_id)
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


def render_review_page(
    data: ReviewData,
    *,
    catalog: Catalog | None = None,
    title: str | None = None,
    theme: ThemeMode | None = None,
) -> str:
    """Render `data` into one static, self-contained HTML page."""
    active_catalog = catalog or load_catalog()
    figures = page_figures(data, catalog=active_catalog)
    figs_by_section: dict[str, list[ReviewFigure]] = {}
    for fig in figures:
        figs_by_section.setdefault(fig.section, []).append(fig)

    sections: list[dict[str, Any]] = []
    fig_counter = 0
    for number, (sec_id, sec_title) in enumerate(_section_order(data, active_catalog), start=1):
        sec_facts = [fact for fact in data.facts if fact.section == sec_id]
        summary_rows = [
            {
                "id": fact.id,
                "value": _format_fact_value(fact),
                "unit": fact.unit,
                "status": fact.status.value,
                "source": fact.source,
            }
            for fact in sec_facts
        ]
        rendered_figs: list[dict[str, Any]] = []
        for fig in figs_by_section.get(sec_id, ()):
            fig_counter += 1
            rendered_figs.append(_render_figure_context(fig, fig_counter, active_catalog.colors))
        subsections = (
            _self_improvement_subsections(data, number) if sec_id == "self_improvement" else []
        )
        sections.append(
            {
                "number": number,
                "id": sec_id,
                "title": sec_title,
                "summary_rows": summary_rows,
                "figures": rendered_figs,
                "subsections": subsections,
            }
        )

    ok_count = sum(1 for fact in data.facts if fact.status is FactStatus.OK)
    page_title = title if title is not None else f"Project review: {data.repo} ({data.window.id})"
    collection_summary = (
        ", ".join(f"{kind} {count}" for kind, count in sorted(data.collection.reads.items()))
        or "none"
    )
    window_ctx = {
        "id": data.window.id,
        "kind": data.window.kind.value,
        "start_utc": data.window.start.strftime("%Y-%m-%d %H:%M UTC"),
        "end_utc": data.window.end.strftime("%Y-%m-%d %H:%M UTC"),
    }
    summary = (
        f"Window {data.window.id} recorded {len(data.facts)} facts ({ok_count} ok), "
        f"{len(figures)} figures, and {len(data.disagreements)} disagreements."
    )
    narrative_paragraphs = (
        [para.text for para in data.narrative.paragraphs] if data.narrative is not None else []
    )
    return (
        report_environment(_TEMPLATES_DIR)
        .get_template(_TEMPLATE_NAME)
        .render(
            title=page_title,
            theme=theme,
            css=report_css(),
            window=window_ctx,
            summary=summary,
            narrative_paragraphs=narrative_paragraphs,
            sections=sections,
            collection_summary=collection_summary,
        )
    )
