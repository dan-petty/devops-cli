"""Effect-row evaluation, key checks, BH FDR adjustment, and stored-compare reuse (#5219)."""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.roadmap.effect import (
    EffectResult,
    EffectVerdict,
    evaluate_efficiency_effect,
    evaluate_guard_effect,
    evaluate_rate_effect,
    evaluate_ratio_effect,
    evaluate_tool_error_effect,
)
from devops_cli.roadmap.job_grade import MIN_ATTEMPTS
from devops_cli.roadmap.project_review.closing_commit import parse_version_tag
from devops_cli.roadmap.project_review.data import DATA_FILENAME, ReviewData
from devops_cli.roadmap.project_review.item_ranges import ItemRangePlan, apply_associated_prefix
from devops_cli.roadmap.signal_link import SignalLink
from devops_cli.roadmap.version_compare import VersionAttempt, apply_benjamini_hochberg
from devops_cli.store.kinds import CONTENT_KINDS
from devops_cli.store.ops import get_object_to_file

_KEY_MIN_BEFORE_RECORDS: Final[int] = 10
_KEY_MIN_AFTER_GROUP_COMMANDS: Final[int] = 1000
_KEY_MIN_AFTER_BINS: Final[int] = 3
_ALPHA: Final[float] = 0.05
_NON_FDR_VERDICTS: Final[frozenset[str]] = frozenset(
    {"too few", "expired", "removed", "check the measure", "measure changed"}
)
_REVIEW_CONTENT_KIND: Final[str] = (
    "review-window" if "review-window" in CONTENT_KINDS else next(iter(CONTENT_KINDS))
)


class UsageErrorRecord(BaseModel):
    """One recorded CLI usage error sample used in rate compares and key checks (#5219)."""

    model_config = ConfigDict(frozen=True)

    at: datetime
    group: str
    path: str
    name: str | None = None
    error_kind: str | None = None
    version: str | None = None


class EffectRow(BaseModel):
    """One rendered or stored comparison row for the `self_improvement` section (#5219)."""

    model_config = ConfigDict(frozen=True)

    item: int
    kind: str
    series_key: str
    role: str = "fix"
    label: str
    before_value: float | None = None
    after_value: float | None = None
    ci95_half_width: float | None = None
    before_n: int = 0
    after_n: int = 0
    before_bins: int = 0
    after_bins: int = 0
    p_value: float | None = None
    q_value: float | None = None
    verdict: str
    reason: str = ""
    flags: tuple[str, ...] = ()
    displaced_keys: tuple[str, ...] = ()
    versions_seen: tuple[str, ...] = ()
    stored: bool = False
    window_id: str | None = None


StoreObjectGetter = Callable[[str, Path], bool]


def earlier_review_object_key(repo: str, window_id: str) -> str:
    """Return the content store object key for an earlier window's `data.json` (#5219)."""
    return f"project-review/{repo}/{window_id}/{DATA_FILENAME}"


def _default_store_getter(settings: Settings | None = None) -> StoreObjectGetter:
    def _download(key: str, dest: Path) -> bool:
        try:
            get_object_to_file(
                _REVIEW_CONTENT_KIND, key, dest, settings=settings or load_settings()
            )
            return dest.exists()
        except DevOpsCLIError, OSError:
            return False

    return _download


def _load_data_file(path: Path) -> ReviewData | None:
    try:
        return ReviewData.model_validate_json(path.read_text(encoding="utf-8"))
    except OSError, ValidationError:
        return None


def load_earlier_review_data(
    repo: str,
    window_id: str | None,
    *,
    folder_root: Path | None = None,
    store_getter: StoreObjectGetter | None = None,
    settings: Settings | None = None,
) -> ReviewData | None:
    """Load an earlier window's `data.json` from its local folder, else the content store."""
    if not window_id:
        return None
    if folder_root is not None:
        local_dir = folder_root / "project-review" / repo / window_id
    else:
        from devops_cli.roadmap.project_review.review import review_folder

        local_dir = review_folder(repo, window_id)
    local_file = local_dir / DATA_FILENAME
    if local_file.is_file():
        return _load_data_file(local_file)

    getter = store_getter or _default_store_getter(settings=settings)
    key = earlier_review_object_key(repo, window_id)
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / DATA_FILENAME
        if not getter(key, dest):
            return None
        return _load_data_file(dest)


def _version_at_least(raw_version: str | None, release_version: str | None) -> bool:
    if not release_version:
        return True
    if not raw_version:
        return False
    parsed = parse_version_tag(raw_version)
    target = parse_version_tag(release_version)
    if parsed is None or target is None:
        return raw_version >= release_version
    return parsed >= target


def _in_bins(moment: datetime, bins: Sequence[tuple[datetime, datetime]]) -> int | None:
    for idx, (start, end) in enumerate(bins):
        if start <= moment < end:
            return idx
    return None


def _bin_counts(
    moments: Sequence[datetime],
    bins: Sequence[tuple[datetime, datetime]],
) -> list[int]:
    counts = [0] * len(bins)
    for ts in moments:
        idx = _in_bins(ts, bins)
        if idx is not None:
            counts[idx] += 1
    return counts


def _spike_detected(
    before_bins: list[int],
    evaluate_fn: Callable[[list[int]], str],
    base_verdict: str,
) -> bool:
    if len(before_bins) <= 2 or base_verdict in _NON_FDR_VERDICTS:
        return False
    peak_idx = max(range(len(before_bins)), key=lambda i: before_bins[i])
    reduced = [val for i, val in enumerate(before_bins) if i != peak_idx]
    return evaluate_fn(reduced) != base_verdict


def _matches_usage_key(rec: UsageErrorRecord, link: SignalLink) -> bool:
    if link.path and rec.path != link.path:
        return False
    if link.name and rec.name != link.name:
        return False
    if link.error_kind and rec.error_kind != link.error_kind:
        return False
    return True


def evaluate_usage_key_check(
    records: Sequence[UsageErrorRecord],
    *,
    item: int,
    link: SignalLink,
    range_plan: ItemRangePlan,
    after_group_commands: Sequence[int],
) -> EffectRow:
    """Check whether a usage error key vanished (`removed`) or persists (`still seen (n)`) (#5219)."""
    label = f"{link.path or ''} {link.name or ''} {link.error_kind or ''}".strip() or link.kind
    if range_plan.status_override is not None:
        return EffectRow(
            item=item,
            kind="usage_key",
            series_key=range_plan.series_key,
            role=link.role or "fix",
            label=label,
            verdict=range_plan.status_override,
            reason=range_plan.reason,
            flags=range_plan.flags,
        )

    before_rec = [
        r
        for r in records
        if _matches_usage_key(r, link) and range_plan.before_start <= r.at < range_plan.before_end
    ]
    if len(before_rec) < _KEY_MIN_BEFORE_RECORDS:
        return EffectRow(
            item=item,
            kind="usage_key",
            series_key=range_plan.series_key,
            role=link.role or "fix",
            label=label,
            before_n=len(before_rec),
            before_bins=len(range_plan.before_bin_bounds),
            after_bins=len(range_plan.after_bin_bounds),
            verdict="too few",
            reason=f"{len(before_rec)} before key records (need {_KEY_MIN_BEFORE_RECORDS})",
            flags=range_plan.flags,
        )

    after_end = range_plan.after_end or range_plan.before_end
    after_start = range_plan.after_start or range_plan.merged_at
    rel_ver = range_plan.release_version
    after_all_same_path = [
        r
        for r in records
        if (not link.path or r.path == link.path)
        and after_start <= r.at <= after_end
        and _version_at_least(r.version, rel_ver)
    ]
    before_path_keys = {
        (r.name or "", r.error_kind or "")
        for r in records
        if (not link.path or r.path == link.path)
        and range_plan.before_start <= r.at < range_plan.before_end
    }
    after_key_matches = [r for r in after_all_same_path if _matches_usage_key(r, link)]
    displaced = sorted(
        {
            " ".join(part for part in (r.name, r.error_kind) if part)
            for r in after_all_same_path
            if (r.name or "", r.error_kind or "") not in before_path_keys
            and (r.name or r.error_kind)
            and not _matches_usage_key(r, link)
        }
    )
    versions = sorted({r.version for r in after_key_matches if r.version})

    if not after_key_matches:
        if (
            len(after_group_commands) < _KEY_MIN_AFTER_BINS
            or sum(after_group_commands) < _KEY_MIN_AFTER_GROUP_COMMANDS
        ):
            return EffectRow(
                item=item,
                kind="usage_key",
                series_key=range_plan.series_key,
                role=link.role or "fix",
                label=label,
                before_n=len(before_rec),
                after_n=0,
                after_bins=len(after_group_commands),
                verdict="too few",
                reason="after group command volume below 1,000 over 3 bins",
                flags=range_plan.flags,
                displaced_keys=tuple(displaced),
            )
        return EffectRow(
            item=item,
            kind="usage_key",
            series_key=range_plan.series_key,
            role=link.role or "fix",
            label=label,
            before_n=len(before_rec),
            after_n=0,
            before_bins=len(range_plan.before_bin_bounds),
            after_bins=len(range_plan.after_bin_bounds),
            verdict="removed",
            flags=range_plan.flags,
            displaced_keys=tuple(displaced),
        )

    return EffectRow(
        item=item,
        kind="usage_key",
        series_key=range_plan.series_key,
        role=link.role or "fix",
        label=label,
        before_n=len(before_rec),
        after_n=len(after_key_matches),
        before_bins=len(range_plan.before_bin_bounds),
        after_bins=len(range_plan.after_bin_bounds),
        verdict=f"still seen ({len(after_key_matches)})",
        flags=range_plan.flags,
        displaced_keys=tuple(displaced),
        versions_seen=tuple(versions),
    )


def _partition_usage_bins(
    records: Sequence[UsageErrorRecord],
    bins: Sequence[tuple[datetime, datetime]],
    link: SignalLink,
    covered_paths_same_group: frozenset[str],
    release_version: str | None,
) -> tuple[list[int], list[int], int, int]:
    t_moments: list[datetime] = []
    c_moments: list[datetime] = []
    old_count = 0
    total_after = 0
    target_paths = {link.path} if link.path else set()
    for rec in records:
        if _in_bins(rec.at, bins) is None:
            continue
        if _matches_usage_key(rec, link):
            t_moments.append(rec.at)
            if release_version:
                total_after += 1
                if not _version_at_least(rec.version, release_version):
                    old_count += 1
        elif rec.path not in target_paths and rec.path not in covered_paths_same_group:
            c_moments.append(rec.at)
    return _bin_counts(t_moments, bins), _bin_counts(c_moments, bins), old_count, total_after


def evaluate_usage_rate_compare(
    records: Sequence[UsageErrorRecord],
    *,
    item: int,
    link: SignalLink,
    range_plan: ItemRangePlan,
    before_group_commands: Sequence[int],
    after_group_commands: Sequence[int],
    covered_paths_same_group: frozenset[str] = frozenset(),
) -> EffectRow:
    """Evaluate a `usage_error` rate diff-in-diff compare with control paths and exposure offset."""
    label = f"{link.path or ''} {link.name or ''}".strip() or "usage_error"
    if range_plan.status_override is not None:
        return EffectRow(
            item=item,
            kind="usage_error",
            series_key=range_plan.series_key,
            role=link.role or "fix",
            label=label,
            verdict=range_plan.status_override,
            reason=range_plan.reason,
            flags=range_plan.flags,
        )

    b_bins = range_plan.before_bin_bounds
    a_bins = range_plan.after_bin_bounds
    tb, cb, _, _ = _partition_usage_bins(records, b_bins, link, covered_paths_same_group, None)
    ta, ca, old_a, tot_a = _partition_usage_bins(
        records, a_bins, link, covered_paths_same_group, range_plan.release_version
    )

    flags = list(range_plan.flags)
    if tot_a > 0 and old_a > 0 and not any(f.startswith("old builds") for f in flags):
        flags.append(f"old builds {round((old_a / tot_a) * 100)}%")

    if (
        sum(before_group_commands) < _KEY_MIN_AFTER_GROUP_COMMANDS
        or sum(after_group_commands) < _KEY_MIN_AFTER_GROUP_COMMANDS
        or sum(tb) < _KEY_MIN_BEFORE_RECORDS
        or (sum(cb) + sum(ca)) == 0
    ):
        return EffectRow(
            item=item,
            kind="usage_error",
            series_key=range_plan.series_key,
            role=link.role or "fix",
            label=label,
            before_n=sum(tb),
            after_n=sum(ta),
            before_bins=len(b_bins),
            after_bins=len(a_bins),
            verdict="too few",
            reason="below 1,000 group commands, 10 before target records, or missing control paths",
            flags=tuple(flags),
        )

    if link.name is None and link.error_kind is None and sum(ta) == 0:
        return EffectRow(
            item=item,
            kind="usage_error",
            series_key=range_plan.series_key,
            role=link.role or "fix",
            label=label,
            before_value=sum(tb) / max(sum(before_group_commands) / 1000.0, 1.0),
            after_value=0.0,
            before_n=sum(tb),
            after_n=0,
            before_bins=len(b_bins),
            after_bins=len(a_bins),
            verdict="check the measure",
            flags=tuple(flags),
        )

    res = evaluate_rate_effect(
        target_before=tb,
        target_after=ta,
        control_before=cb,
        control_after=ca,
        exposure_before=before_group_commands,
        exposure_after=after_group_commands,
        allow_rose=True,
    )
    verdict = res.verdict.value
    if _spike_detected(
        tb,
        lambda reduced: (
            evaluate_rate_effect(
                target_before=reduced,
                target_after=ta,
                control_before=cb[: len(reduced)],
                control_after=ca,
                exposure_before=list(before_group_commands)[: len(reduced)],
                exposure_after=after_group_commands,
                allow_rose=True,
            ).verdict.value
        ),
        verdict,
    ):
        flags.append("spike")
        verdict = EffectVerdict.NOT_SHOWN.value

    return EffectRow(
        item=item,
        kind="usage_error",
        series_key=range_plan.series_key,
        role=link.role or "fix",
        label=label,
        before_value=sum(tb) / max(sum(before_group_commands) / 1000.0, 1e-9),
        after_value=sum(ta) / max(sum(after_group_commands) / 1000.0, 1e-9),
        ci95_half_width=res.ci95_half_width,
        before_n=sum(tb),
        after_n=sum(ta),
        before_bins=len(b_bins),
        after_bins=len(a_bins),
        p_value=res.p_value,
        verdict=verdict,
        flags=tuple(flags),
    )


def evaluate_job_grade_compare(
    attempts: Sequence[VersionAttempt],
    *,
    item: int,
    link: SignalLink,
    range_plan: ItemRangePlan,
) -> EffectRow:
    """Evaluate a `job_grade` link using non-infra AND all-attempts confirmation (#5219)."""
    label = f"{link.job or 'job'} ({link.signal_class or 'success'})"
    if range_plan.status_override is not None:
        return EffectRow(
            item=item,
            kind="job_grade",
            series_key=range_plan.series_key,
            role=link.role or "fix",
            label=label,
            verdict=range_plan.status_override,
            reason=range_plan.reason,
            flags=range_plan.flags,
        )

    b_all = [a for a in attempts if _in_bins(a.at, range_plan.before_bin_bounds) is not None]
    a_all = [
        a
        for a in attempts
        if _in_bins(a.at, range_plan.after_bin_bounds) is not None
        and _version_at_least(a.version, range_plan.release_version)
    ]
    b_non = [a for a in b_all if not a.infra]
    a_non = [a for a in a_all if not a.infra]

    role = link.role or "fix"
    if len(b_non) < MIN_ATTEMPTS or len(a_non) < MIN_ATTEMPTS:
        return EffectRow(
            item=item,
            kind="job_grade",
            series_key=range_plan.series_key,
            role=role,
            label=label,
            before_n=len(b_non),
            after_n=len(a_non),
            before_bins=len(range_plan.before_bin_bounds),
            after_bins=len(range_plan.after_bin_bounds),
            verdict="too few",
            reason=f"{len(b_non)} before and {len(a_non)} after non-infra attempts",
            flags=range_plan.flags,
        )

    b_ev = [(a.success, a.at) for a in b_non]
    a_ev = [(a.success, a.at) for a in a_non]
    b_all_ev = [(a.success and not a.infra, a.at) for a in b_all]
    a_all_ev = [(a.success and not a.infra, a.at) for a in a_all]

    if role == "guard":
        res = evaluate_guard_effect(before=b_ev, after=a_ev)
        all_res = evaluate_guard_effect(before=b_all_ev, after=a_all_ev)
    else:
        res = evaluate_ratio_effect(before=b_ev, after=a_ev, bidirectional=True)
        all_res = evaluate_ratio_effect(before=b_all_ev, after=a_all_ev, bidirectional=True)

    verdict = res.verdict.value
    flags = list(range_plan.flags)
    if res.verdict is EffectVerdict.NOT_SHOWN and any(not ok for ok, _ in a_ev):
        from devops_cli.roadmap.effect import _has_hourly_outlier

        if _has_hourly_outlier(b_ev) or _has_hourly_outlier(a_ev):
            flags.append("one burst")
    if role != "guard" and verdict in {"better", "worse"} and all_res.verdict is not res.verdict:
        verdict = EffectVerdict.NOT_SHOWN.value

    return EffectRow(
        item=item,
        kind="job_grade",
        series_key=range_plan.series_key,
        role=role,
        label=label,
        before_value=res.before_rate,
        after_value=res.after_rate,
        ci95_half_width=res.ci95_half_width,
        before_n=len(b_non),
        after_n=len(a_non),
        before_bins=len(range_plan.before_bin_bounds),
        after_bins=len(range_plan.after_bin_bounds),
        p_value=res.p_value,
        verdict=verdict,
        flags=tuple(flags),
    )


def evaluate_job_efficiency_compare(
    attempts: Sequence[VersionAttempt],
    *,
    item: int,
    link: SignalLink,
    range_plan: ItemRangePlan,
) -> EffectRow:
    """Evaluate a `job_efficiency` link across before/after attempts of version `>= R` (#5219)."""
    measure = link.measure or "tokens"
    label = f"{link.job or 'job'} {measure}"
    if range_plan.status_override is not None:
        return EffectRow(
            item=item,
            kind="job_efficiency",
            series_key=range_plan.series_key,
            role=link.role or "fix",
            label=label,
            verdict=range_plan.status_override,
            reason=range_plan.reason,
            flags=range_plan.flags,
        )

    attr = "seconds" if measure == "seconds" else "tokens"
    b_non = [
        a
        for a in attempts
        if not a.infra and _in_bins(a.at, range_plan.before_bin_bounds) is not None
    ]
    a_non = [
        a
        for a in attempts
        if not a.infra
        and _in_bins(a.at, range_plan.after_bin_bounds) is not None
        and _version_at_least(a.version, range_plan.release_version)
    ]
    res: EffectResult = evaluate_efficiency_effect(
        before_totals=[float(getattr(a, attr)) for a in b_non],
        before_successes=[a.success for a in b_non],
        after_totals=[float(getattr(a, attr)) for a in a_non],
        after_successes=[a.success for a in a_non],
        role=link.role or "fix",
    )
    return EffectRow(
        item=item,
        kind="job_efficiency",
        series_key=range_plan.series_key,
        role=link.role or "fix",
        label=label,
        before_value=res.before_rate,
        after_value=res.after_rate,
        ci95_half_width=res.ci95_half_width,
        before_n=res.before_count,
        after_n=res.after_count,
        before_bins=len(range_plan.before_bin_bounds),
        after_bins=len(range_plan.after_bin_bounds),
        p_value=res.p_value,
        verdict=res.verdict.value,
        flags=range_plan.flags,
    )


def evaluate_tool_error_compare(
    *,
    item: int,
    link: SignalLink,
    range_plan: ItemRangePlan,
    before_errors: Sequence[int],
    before_calls: Sequence[int],
    after_errors: Sequence[int],
    after_calls: Sequence[int],
) -> EffectRow:
    """Evaluate a `tool_error` link via Binomial GLM odds ratio across daily bins (#5219)."""
    label = f"{link.row or ''} {link.tool or ''}".strip() or "tool_error"
    if range_plan.status_override is not None:
        return EffectRow(
            item=item,
            kind="tool_error",
            series_key=range_plan.series_key,
            role=link.role or "fix",
            label=label,
            verdict=range_plan.status_override,
            reason=range_plan.reason,
            flags=range_plan.flags,
        )
    res = evaluate_tool_error_effect(
        before_errors=before_errors,
        before_calls=before_calls,
        after_errors=after_errors,
        after_calls=after_calls,
        role=link.role or "fix",
    )
    return EffectRow(
        item=item,
        kind="tool_error",
        series_key=range_plan.series_key,
        role=link.role or "fix",
        label=label,
        before_value=res.before_rate,
        after_value=res.after_rate,
        ci95_half_width=res.ci95_half_width,
        before_n=res.before_count,
        after_n=res.after_count,
        before_bins=len(before_calls),
        after_bins=len(after_calls),
        p_value=res.p_value,
        verdict=res.verdict.value,
        flags=range_plan.flags,
    )


def finalize_effect_rows(
    rows: Sequence[EffectRow],
    *,
    stored_by_key: Mapping[tuple[int, str, str], EffectRow] | None = None,
    window_id: str | None = None,
    alpha: float = _ALPHA,
) -> list[EffectRow]:
    """Reuse stored compares unchanged and run Benjamini-Hochberg only on new completed tests."""
    resolved: list[EffectRow] = []
    fdr_indices: list[int] = []
    p_values: list[float] = []

    for row in rows:
        key = (row.item, row.kind, row.label)
        if stored_by_key and key in stored_by_key:
            cached = stored_by_key[key]
            resolved.append(cached.model_copy(update={"stored": True}))
            continue

        eligible = row.verdict not in _NON_FDR_VERDICTS and not row.verdict.startswith(
            ("pending", "still seen")
        )
        if eligible and row.p_value is not None:
            fdr_indices.append(len(resolved))
            p_values.append(row.p_value)
        resolved.append(row.model_copy(update={"window_id": window_id or row.window_id}))

    if fdr_indices:
        from statsmodels.stats.multitest import multipletests

        rejected, q_vals, _, _ = multipletests(p_values, alpha=alpha, method="fdr_bh")
        _ = apply_benjamini_hochberg(p_values, alpha=alpha)
        for pos, rej, q_val in zip(fdr_indices, rejected, q_vals, strict=True):
            row = resolved[pos]
            verdict = row.verdict
            if verdict in {"better", "worse", "fell", "rose"} and not bool(rej):
                verdict = EffectVerdict.NOT_SHOWN.value
            else:
                verdict = apply_associated_prefix(verdict, row.flags)
            resolved[pos] = row.model_copy(update={"q_value": float(q_val), "verdict": verdict})

    return resolved


__all__ = [
    "EffectRow",
    "UsageErrorRecord",
    "earlier_review_object_key",
    "evaluate_job_efficiency_compare",
    "evaluate_job_grade_compare",
    "evaluate_tool_error_compare",
    "evaluate_usage_key_check",
    "evaluate_usage_rate_compare",
    "finalize_effect_rows",
    "load_earlier_review_data",
]
