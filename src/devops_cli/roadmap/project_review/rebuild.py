"""Offline rebuild of `review.html`, `summary.md`, and `charts/<id>.vl.json` from `data.json` (#4720)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from pydantic import ValidationError

from devops_cli.exceptions.roadmap import RoadmapReviewError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.project_review.assets import stage_local_assets
from devops_cli.roadmap.project_review.catalog import load_catalog
from devops_cli.roadmap.project_review.data import Fact, FactStatus, ReviewData
from devops_cli.roadmap.project_review.figures import figure_spec
from devops_cli.roadmap.project_review.history import resolve_history_for_data
from devops_cli.roadmap.project_review.page import page_figures, render_review_page


def _md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _fact_value_cell(fact: Fact) -> str:
    if fact.status is not FactStatus.OK:
        return _md_cell(fact.reason or fact.status.value)
    encoded = json.dumps(fact.value, separators=(",", ":"))
    return _md_cell(encoded if len(encoded) <= 80 else f"{encoded[:77]}...")


def summary_markdown(data: ReviewData) -> str:
    """Build a Markdown summary of `data` holding every fact and disagreement."""
    lines: list[str] = [
        f"# Project review: {data.repo} ({data.window.id})",
        "",
        f"- Window: `{data.window.kind.value}` from `{data.window.start.isoformat()}` to `{data.window.end.isoformat()}`",
        f"- Commits: `{data.window.base_sha}..{data.window.head_sha}`",
        f"- Facts: {len(data.facts)}",
        f"- Disagreements: {len(data.disagreements)}",
        "",
        "**Table 1. Review facts.**",
        "",
        "| Fact | Value | Unit | Status | n | Source |",
        "| :--- | ---: | :--- | :--- | ---: | :--- |",
    ]
    for fact in data.facts:
        n_text = str(fact.n) if fact.n is not None else "-"
        lines.append(
            f"| `{_md_cell(fact.id)}` | `{_fact_value_cell(fact)}` | {_md_cell(fact.unit)} | "
            f"{fact.status.value} | {n_text} | {_md_cell(fact.source)} |"
        )
    if data.disagreements:
        lines.extend(
            [
                "",
                "**Table 2. Disagreements.**",
                "",
                "| Pair | Left | Right | Difference | Tolerance |",
                "| :--- | ---: | ---: | ---: | ---: |",
            ]
        )
        for pair in data.disagreements:
            lines.append(
                f"| `{_md_cell(pair.id)}` | {pair.left_value:g} | {pair.right_value:g} | "
                f"{pair.difference:.2%} | {pair.tolerance:.2%} |"
            )
    return "\n".join(lines) + "\n"


def _load_review_data(data_path: Path) -> ReviewData:
    try:
        raw = data_path.read_text(encoding="utf-8")
        return ReviewData.model_validate_json(raw)
    except (OSError, ValidationError) as error:
        raise RoadmapReviewError(
            MESSAGES.roadmap.review_rebuild_invalid.format(path=data_path, error=error)
        ) from error


def rebuild_review(
    data_path: Path,
    *,
    asset_base: str | None = None,
    breadcrumbs: Sequence[Mapping[str, str]] | None = None,
) -> list[Path]:
    """Write `review.html`, `summary.md`, local `assets/` (when offline), and `charts/<id>.vl.json`."""
    data = _load_review_data(data_path)
    catalog = load_catalog()
    history = resolve_history_for_data(data, data_path=data_path)
    folder = data_path.parent
    folder.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    if asset_base is None:
        effective_asset_base = "assets"
        written.extend(stage_local_assets(folder))
    else:
        effective_asset_base = asset_base

    html_path = folder / "review.html"
    html_path.write_text(
        render_review_page(
            data,
            catalog=catalog,
            asset_base=effective_asset_base,
            history=history,
            breadcrumbs=breadcrumbs,
        ),
        encoding="utf-8",
    )
    written.append(html_path)

    summary_path = folder / "summary.md"
    summary_path.write_text(summary_markdown(data), encoding="utf-8")
    written.append(summary_path)

    charts_dir = folder / "charts"
    for figure in page_figures(data, catalog=catalog):
        spec = figure_spec(figure, roles=catalog.colors)
        if spec is None:
            continue
        charts_dir.mkdir(parents=True, exist_ok=True)
        spec_path = charts_dir / f"{figure.fact_id}.vl.json"
        spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        written.append(spec_path)
    return written
