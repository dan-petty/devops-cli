"""Item ranges, 24-hour bins, retention bounds, measure-change checks, and confounder flags (#5219)."""

from __future__ import annotations

import fnmatch
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from statistics import median
from typing import Final

from pydantic import BaseModel, ConfigDict

from devops_cli.roadmap.project_review.closing_commit import (
    ClosingCommitRecord,
    ItemReleaseInfo,
)

SIDE_DURATION: Final[timedelta] = timedelta(days=7)
BIN_DURATION: Final[timedelta] = timedelta(hours=24)
MIN_FULL_BINS: Final[int] = 3
WORKLOAD_SHIFT_FACTOR: Final[float] = 3.0
CONFOUNDER_FLAG_PREFIXES: Final[tuple[str, ...]] = (
    "other changes",
    "config changed",
    "briefs changed",
    "workload shift",
)
MEASURE_CODE_PATHS: Final[tuple[str, ...]] = (
    "src/devops_cli/roadmap/job_result.py",
    "src/devops_cli/roadmap/failure.py",
)
BRIEFS_GLOBS: Final[tuple[str, ...]] = (
    "AGENTS.md",
    "CLAUDE.md",
    ".agents/skills/*",
    ".agents/skills/*/*",
    ".claude/*",
    ".claude/*/*",
    "docs/SELF_IMPROVEMENT.md",
)
_ASSOCIATED_VERDICTS: Final[frozenset[str]] = frozenset(
    {"better", "worse", "fell", "rose", "held", "no change"}
)


class DailyBin(BaseModel):
    """One 24-hour bin bounded between `[start, end)`."""

    model_config = ConfigDict(frozen=True)

    index: int
    start: datetime
    end: datetime
    count: int = 0
    denominator: float = 0.0
    bad_count: int = 0


class BinWindow(BaseModel):
    """Full 24-hour bins retained after `since` and `retention_start` filtering."""

    model_config = ConfigDict(frozen=True)

    start: datetime
    end: datetime
    bins: tuple[DailyBin, ...]
    dropped_before_since: int = 0
    dropped_before_retention: int = 0


class ItemRangePlan(BaseModel):
    """Evaluated before/after ranges, non-verdict states, and confounder flags for one item link."""

    model_config = ConfigDict(frozen=True)

    item: int
    series_key: str
    merged_at: datetime
    release_tag: str | None = None
    release_version: str | None = None
    release_at: datetime | None = None
    before_start: datetime
    before_end: datetime
    after_start: datetime | None = None
    after_end: datetime | None = None
    before_bin_bounds: tuple[tuple[datetime, datetime], ...] = ()
    after_bin_bounds: tuple[tuple[datetime, datetime], ...] = ()
    dropped_before_since: int = 0
    stopped_by_item: int | None = None
    status_override: str | None = None
    reason: str = ""
    flags: tuple[str, ...] = ()
    joint_items: tuple[int, ...] = ()


def cut_daily_bins(
    start: datetime,
    end: datetime,
    *,
    since: datetime | None = None,
    retention_start: datetime | None = None,
) -> tuple[tuple[tuple[datetime, datetime], ...], int, int]:
    """Slice `[start, end)` into full 24h bins, dropping bins before `since` or `retention_start`."""
    kept: list[tuple[datetime, datetime]] = []
    dropped_since = 0
    dropped_retention = 0
    cursor = start
    while cursor + BIN_DURATION <= end:
        bin_end = cursor + BIN_DURATION
        if since is not None and cursor < since:
            dropped_since += 1
        elif retention_start is not None and cursor < retention_start:
            dropped_retention += 1
        else:
            kept.append((cursor, bin_end))
        cursor = bin_end
    return tuple(kept), dropped_since, dropped_retention


def _matches_any(path: str, patterns: Sequence[str]) -> bool:
    return any(
        path == pat or path.startswith(pat.rstrip("*")) or fnmatch.fnmatch(path, pat)
        for pat in patterns
    )


def detect_measure_changed(
    commits: Sequence[ClosingCommitRecord],
    *,
    start: datetime,
    end: datetime,
    measure_releases: Sequence[datetime] = (),
    before_infra_share: float | None = None,
    after_infra_share: float | None = None,
    margin: float = 0.10,
) -> tuple[bool, str]:
    """Check whether the underlying measurement changed between sides (#5219)."""
    for ts in measure_releases:
        if start <= ts <= end:
            return True, "item with role=measure released between sides"
    for record in commits:
        if start <= record.merged_at <= end:
            if any(_matches_any(p, MEASURE_CODE_PATHS) for p in record.paths):
                return True, f"commit {record.sha[:12]} changed result/failure schema"
    if (
        before_infra_share is not None
        and after_infra_share is not None
        and abs(after_infra_share - before_infra_share) > margin
    ):
        return True, f"infra share changed by {abs(after_infra_share - before_infra_share):.2f}"
    return False, ""


def has_workload_shift(
    before_denominators: Sequence[float],
    after_denominators: Sequence[float],
) -> bool:
    """Return True when the median denominator of one side exceeds `3x` the other's."""
    if not before_denominators or not after_denominators:
        return False
    med_b = median(before_denominators)
    med_a = median(after_denominators)
    low = min(med_b, med_a)
    high = max(med_b, med_a)
    if low <= 0:
        return high > 0
    return high > WORKLOAD_SHIFT_FACTOR * low


def count_confounder_flags(flags: Sequence[str]) -> int:
    """Count distinct confounder flag categories in `flags` triggering `associated` prefix."""
    found = 0
    for prefix in CONFOUNDER_FLAG_PREFIXES:
        if any(flag.startswith(prefix) for flag in flags):
            found += 1
    return found


def apply_associated_prefix(verdict: str, flags: Sequence[str]) -> str:
    """Prefix verdict words with `associated ` when 2+ confounder flags apply (#5219)."""
    if verdict in _ASSOCIATED_VERDICTS and count_confounder_flags(flags) >= 2:
        return f"associated {verdict}"
    return verdict


def _peer_releases_bounds(
    *,
    item: int,
    merged_at: datetime,
    after_start: datetime,
    nominal_after_end: datetime,
    now: datetime,
    same_series_releases: Sequence[ItemReleaseInfo],
) -> tuple[datetime, int | None, list[int]]:
    cutoff_end = min(now, nominal_after_end)
    stopped_by: int | None = None
    joint: list[int] = []
    for peer in same_series_releases:
        if peer.item == item or peer.release_at is None:
            continue
        if merged_at < peer.release_at <= after_start:
            joint.append(peer.item)
        elif after_start < peer.release_at <= nominal_after_end and peer.release_at <= cutoff_end:
            cutoff_end = peer.release_at
            stopped_by = peer.item
    return cutoff_end, stopped_by, sorted(joint)


def _commit_confounder_counts(
    commits: Sequence[ClosingCommitRecord],
    *,
    merged_at: datetime,
    end_bound: datetime,
    series_code_globs: Sequence[str],
    linked_items: frozenset[int],
) -> tuple[int, int]:
    other_changes = 0
    brief_changes = 0
    for commit in commits:
        if not (merged_at < commit.merged_at <= end_bound):
            continue
        if any(_matches_any(p, BRIEFS_GLOBS) for p in commit.paths):
            brief_changes += 1
        if (
            series_code_globs
            and any(_matches_any(p, series_code_globs) for p in commit.paths)
            and not (set(commit.closing_items) & linked_items)
        ):
            other_changes += 1
    return other_changes, brief_changes


def _collect_range_flags(
    *,
    joint: Sequence[int],
    merged_at: datetime,
    end_bound: datetime,
    commits: Sequence[ClosingCommitRecord],
    series_code_globs: Sequence[str],
    linked_items: frozenset[int],
    config_changes: int | None,
    before_denominators: Sequence[float],
    after_denominators: Sequence[float],
    old_build_share: float | None,
) -> list[str]:
    flags: list[str] = []
    if joint:
        flags.append(f"joint (#{', #'.join(str(x) for x in joint)})")
    other_changes, brief_changes = _commit_confounder_counts(
        commits,
        merged_at=merged_at,
        end_bound=end_bound,
        series_code_globs=series_code_globs,
        linked_items=linked_items,
    )
    for label, count in (
        ("other changes", other_changes),
        ("config changed", config_changes),
        ("briefs changed", brief_changes),
    ):
        # A failed ConfigMap read gives `None`: no count and no flag (#10908).
        if count is not None and count > 0:
            flags.append(f"{label} ({count})")
    if has_workload_shift(before_denominators, after_denominators):
        flags.append("workload shift")
    if old_build_share is not None and old_build_share > 0:
        flags.append(f"old builds {round(old_build_share * 100)}%")
    return flags


def _resolve_range_status(
    *,
    before_start: datetime,
    before_bins_count: int,
    after_bins_count: int,
    dropped_since: int,
    dropped_ret_b: int,
    dropped_ret_a: int,
    since: datetime | None,
    retention_start: datetime | None,
    probe_before: float | None,
    now: datetime,
    nominal_after_end: datetime,
    stopped_by: int | None,
    measured_changed: bool,
    mc_reason: str,
    flags: list[str],
) -> tuple[str | None, str]:
    before_expired = (
        dropped_ret_b > 0
        or (
            retention_start is not None
            and before_start < retention_start
            and before_bins_count == 0
        )
        or (probe_before == 0.0 and (since is None or before_start >= since))
    )
    if before_expired:
        return "expired", "before side precedes retention or probe at side start returned 0"
    if before_bins_count < MIN_FULL_BINS:
        if since is not None and dropped_since > 0:
            ts = since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            return "too few", f"{before_bins_count} full bins after since {ts}"
        return "too few", f"{before_bins_count} full before bins (need {MIN_FULL_BINS})"
    if after_bins_count < MIN_FULL_BINS:
        if now < nominal_after_end and stopped_by is None:
            due = nominal_after_end.astimezone(UTC).strftime("%Y-%m-%d")
            return f"pending until {due}", f"{after_bins_count} complete after bins so far"
        return "too few", f"{after_bins_count} full after bins (need {MIN_FULL_BINS})"
    if measured_changed:
        return "measure changed", mc_reason
    if dropped_ret_a > 0:
        flags.append("partial after retention")
    return None, ""


def compute_item_range(
    *,
    item: int,
    series_key: str,
    release: ItemReleaseInfo | None,
    merged_at: datetime,
    now: datetime,
    after_first_record_at: datetime | None = None,
    same_series_releases: Sequence[ItemReleaseInfo] = (),
    linked_items: frozenset[int] = frozenset(),
    series_code_globs: Sequence[str] = (),
    commits: Sequence[ClosingCommitRecord] = (),
    since: datetime | None = None,
    retention_start: datetime | None = None,
    probe_before: float | None = None,
    config_changes: int | None = 0,
    before_denominators: Sequence[float] = (),
    after_denominators: Sequence[float] = (),
    old_build_share: float | None = None,
    measure_releases: Sequence[datetime] = (),
    before_infra_share: float | None = None,
    after_infra_share: float | None = None,
    margin: float = 0.10,
) -> ItemRangePlan:
    """Compute M, R, A, 24h bins, status overrides (`too few`/`pending`/`expired`/`measure changed`),
    and all confounder flags for one linked item (#5219)."""
    before_start = merged_at - SIDE_DURATION
    before_end = merged_at

    if release is None or release.release_tag is None:
        due = (merged_at + SIDE_DURATION).astimezone(UTC).strftime("%Y-%m-%d")
        return ItemRangePlan(
            item=item,
            series_key=series_key,
            merged_at=merged_at,
            before_start=before_start,
            before_end=before_end,
            status_override=f"pending until {due}",
            reason="no release tag contains the closing commit yet",
        )

    after_start = after_first_record_at or release.release_at or merged_at
    nominal_after_end = after_start + SIDE_DURATION
    cutoff_end, stopped_by, joint = _peer_releases_bounds(
        item=item,
        merged_at=merged_at,
        after_start=after_start,
        nominal_after_end=nominal_after_end,
        now=now,
        same_series_releases=same_series_releases,
    )
    before_bins, dropped_since, dropped_ret_b = cut_daily_bins(
        before_start, before_end, since=since, retention_start=retention_start
    )
    after_bins, _, dropped_ret_a = cut_daily_bins(
        after_start, cutoff_end, since=since, retention_start=retention_start
    )
    end_bound = max(cutoff_end, before_end)
    flags = _collect_range_flags(
        joint=joint,
        merged_at=merged_at,
        end_bound=end_bound,
        commits=commits,
        series_code_globs=series_code_globs,
        linked_items=linked_items,
        config_changes=config_changes,
        before_denominators=before_denominators,
        after_denominators=after_denominators,
        old_build_share=old_build_share,
    )
    measured_changed, mc_reason = detect_measure_changed(
        commits,
        start=before_start,
        end=end_bound,
        measure_releases=measure_releases,
        before_infra_share=before_infra_share,
        after_infra_share=after_infra_share,
        margin=margin,
    )
    status_override, reason = _resolve_range_status(
        before_start=before_start,
        before_bins_count=len(before_bins),
        after_bins_count=len(after_bins),
        dropped_since=dropped_since,
        dropped_ret_b=dropped_ret_b,
        dropped_ret_a=dropped_ret_a,
        since=since,
        retention_start=retention_start,
        probe_before=probe_before,
        now=now,
        nominal_after_end=nominal_after_end,
        stopped_by=stopped_by,
        measured_changed=measured_changed,
        mc_reason=mc_reason,
        flags=flags,
    )

    return ItemRangePlan(
        item=item,
        series_key=series_key,
        merged_at=merged_at,
        release_tag=release.release_tag,
        release_version=release.release_version,
        release_at=release.release_at,
        before_start=before_start,
        before_end=before_end,
        after_start=after_start,
        after_end=cutoff_end,
        before_bin_bounds=before_bins,
        after_bin_bounds=after_bins,
        dropped_before_since=dropped_since,
        stopped_by_item=stopped_by,
        status_override=status_override,
        reason=reason,
        flags=tuple(flags),
        joint_items=tuple(joint),
    )


__all__ = [
    "BIN_DURATION",
    "BRIEFS_GLOBS",
    "CONFOUNDER_FLAG_PREFIXES",
    "MEASURE_CODE_PATHS",
    "MIN_FULL_BINS",
    "SIDE_DURATION",
    "WORKLOAD_SHIFT_FACTOR",
    "BinWindow",
    "DailyBin",
    "ItemRangePlan",
    "apply_associated_prefix",
    "compute_item_range",
    "count_confounder_flags",
    "cut_daily_bins",
    "detect_measure_changed",
    "has_workload_shift",
]
