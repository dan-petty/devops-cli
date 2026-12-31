"""Historical comparison builder for SRE SLOs and key metrics across prior review windows."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Final

from pydantic import ValidationError

from devops_cli.roadmap.project_review.data import (
    DATA_FILENAME,
    Fact,
    FactStatus,
    MetricHistoryDelta,
    MetricTrendPoint,
    ReviewData,
    ReviewHistory,
    ReviewWindow,
    SloHistoryDelta,
    SloRow,
    SreReview,
)

_MAX_PRIOR_WINDOWS: Final[int] = 8


def _scalar_value(fact: Fact) -> float | None:
    """Extract a single comparable numeric value from an OK fact when well-defined."""
    if fact.status is not FactStatus.OK:
        return None
    val = fact.value
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    if isinstance(val, dict):
        if fact.id in {"git.net_change", "git.churn"}:
            all_bucket = val.get("all")
            if isinstance(all_bucket, dict):
                added = all_bucket.get("added", 0)
                deleted = all_bucket.get("deleted", 0)
                if isinstance(added, (int, float)) and isinstance(deleted, (int, float)):
                    return float(added) + float(deleted)
        if fact.id == "listing.issues_closed" and fact.n is not None:
            return float(fact.n)
    return None


def _avg(values: Sequence[float]) -> float | None:
    return (sum(values) / len(values)) if values else None


def _load_prior_reviews(
    repo: str,
    window: ReviewWindow,
    review_root: Path,
    *,
    max_prior: int = _MAX_PRIOR_WINDOWS,
) -> list[ReviewData]:
    """Load up to `max_prior` earlier `ReviewData` snapshots for `repo` from `review_root`."""
    if not review_root.is_dir():
        return []
    found: list[ReviewData] = []
    for candidate in sorted(review_root.glob(f"*/{DATA_FILENAME}")):
        try:
            loaded = ReviewData.model_validate_json(candidate.read_text(encoding="utf-8"))
        except OSError, ValidationError:
            continue
        if loaded.repo != repo or loaded.window.id == window.id:
            continue
        if loaded.window.end <= window.start:
            found.append(loaded)
    found.sort(key=lambda item: item.window.end)
    return found[-max_prior:]


def _sre_deltas(
    current_sre: SreReview | None,
    priors: Sequence[ReviewData],
) -> list[SloHistoryDelta]:
    if current_sre is None or not current_sre.slos:
        return []
    prior_maps: list[dict[str, SloRow]] = [
        {row.slo: row for row in item.sre.slos} if item.sre is not None else {} for item in priors
    ]
    deltas: list[SloHistoryDelta] = []
    for row in current_sre.slos:
        prior_rows = [pm[row.slo] for pm in prior_maps if row.slo in pm]
        prev = prior_rows[-1] if prior_rows else None
        sli_vals = [pr.sli.value for pr in prior_rows if pr.sli is not None]
        # With no event an SLO has no SLI, and its full budget is no reading.
        budget_vals = [pr.budget_left.value for pr in prior_rows if pr.sli is not None]
        burn_vals = [pr.burn_rate.value for pr in prior_rows if pr.burn_rate is not None]
        deltas.append(
            SloHistoryDelta(
                slo=row.slo,
                service=row.service,
                name=row.name,
                objective=row.objective,
                current_sli=row.sli.value if row.sli is not None else None,
                prev_sli=prev.sli.value if prev is not None and prev.sli is not None else None,
                hist_avg_sli=_avg(sli_vals),
                current_budget_left=row.budget_left.value,
                prev_budget_left=prev.budget_left.value if prev is not None else None,
                hist_avg_budget_left=_avg(budget_vals),
                current_burn_rate=row.burn_rate.value if row.burn_rate is not None else None,
                prev_burn_rate=(
                    prev.burn_rate.value
                    if prev is not None and prev.burn_rate is not None
                    else None
                ),
                hist_avg_burn_rate=_avg(burn_vals),
                current_status=row.status,
                prev_status=prev.status if prev is not None else "",
            )
        )
    return deltas


def _metric_deltas(
    window: ReviewWindow,
    current_facts: Sequence[Fact],
    priors: Sequence[ReviewData],
) -> list[MetricHistoryDelta]:
    prior_fact_maps: list[tuple[str, dict[str, float]]] = []
    for item in priors:
        values: dict[str, float] = {}
        for fact in item.facts:
            num = _scalar_value(fact)
            if num is not None:
                values[fact.id] = num
        prior_fact_maps.append((item.window.id, values))

    deltas: list[MetricHistoryDelta] = []
    for fact in current_facts:
        current = _scalar_value(fact)
        if current is None:
            continue
        series: list[MetricTrendPoint] = []
        prior_vals: list[float] = []
        for win_id, val_map in prior_fact_maps:
            if fact.id in val_map:
                prior_vals.append(val_map[fact.id])
                series.append(MetricTrendPoint(window_id=win_id, value=val_map[fact.id]))
        series.append(MetricTrendPoint(window_id=window.id, value=current))
        deltas.append(
            MetricHistoryDelta(
                fact_id=fact.id,
                section=fact.section,
                unit=fact.unit,
                current=current,
                previous=prior_vals[-1] if prior_vals else None,
                hist_avg=_avg(prior_vals),
                series=series,
            )
        )
    return deltas


def build_review_history(
    window: ReviewWindow,
    current_facts: Sequence[Fact],
    current_sre: SreReview | None,
    priors: Sequence[ReviewData],
) -> ReviewHistory | None:
    """Compute historical deltas against `priors`; returns `None` when no prior windows exist."""
    if not priors:
        return None
    prior_ids = [item.window.id for item in priors]
    return ReviewHistory(
        prior_windows=prior_ids,
        previous_window_id=prior_ids[-1],
        sre_deltas=_sre_deltas(current_sre, priors),
        metric_deltas=_metric_deltas(window, current_facts, priors),
    )


def collect_review_history(
    repo: str,
    window: ReviewWindow,
    current_facts: Sequence[Fact],
    current_sre: SreReview | None,
    *,
    review_root: Path | None = None,
    max_prior: int = _MAX_PRIOR_WINDOWS,
) -> ReviewHistory | None:
    """Load sibling prior `data.json` snapshots under `review_root` and compute deltas."""
    if review_root is None:
        return None
    priors = _load_prior_reviews(repo, window, review_root, max_prior=max_prior)
    return build_review_history(window, current_facts, current_sre, priors)


def resolve_history_for_data(
    data: ReviewData, *, data_path: Path | None = None
) -> ReviewHistory | None:
    """Return `data.history`, or derive it offline from sibling window folders when available."""
    if data.history is not None:
        return data.history
    if data_path is None:
        return None
    repo_root = data_path.parent.parent
    return collect_review_history(
        data.repo,
        data.window,
        data.facts,
        data.sre,
        review_root=repo_root,
    )


__all__: Final[list[str]] = [
    "build_review_history",
    "collect_review_history",
    "resolve_history_for_data",
]
