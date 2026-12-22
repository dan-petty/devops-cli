"""Tests for item ranges, 24h bins, `since`, `pending`, `expired`, flags, and `measure changed` (#5219)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from devops_cli.roadmap.project_review.closing_commit import (
    ClosingCommitRecord,
    ItemReleaseInfo,
)
from devops_cli.roadmap.project_review.item_ranges import (
    apply_associated_prefix,
    compute_item_range,
)


def _rel(
    item: int, merged_at: datetime, released_at: datetime | None, tag: str | None = "v0.300.0"
) -> ItemReleaseInfo:
    return ItemReleaseInfo(
        item=item,
        commit_sha=f"deadbeef{item:04d}",
        merged_at=merged_at,
        release_tag=tag,
        release_version=tag.lstrip("v") if tag else None,
        release_at=released_at,
    )


def test_ranges_gap_since_pending_expired_joint_and_stopped() -> None:
    """Verify gap exclusion, `since` too-few reason, `pending`, `joint`, stopping, and `expired`."""
    m = datetime(2026, 11, 15, 0, 0, tzinfo=UTC)
    r = datetime(2026, 11, 16, 0, 0, tzinfo=UTC)
    a = datetime(2026, 11, 16, 6, 0, tzinfo=UTC)
    now = datetime(2026, 11, 25, 0, 0, tzinfo=UTC)

    plan = compute_item_range(
        item=4848,
        series_key="usage_error:gh",
        release=_rel(4848, m, r),
        merged_at=m,
        now=now,
        after_first_record_at=a,
        before_denominators=[1000.0, 1000.0, 1000.0],
        after_denominators=[4000.0, 4000.0, 4000.0],
    )
    assert plan.before_start == m - timedelta(days=7)
    assert plan.before_end == m
    assert plan.after_start == a
    assert plan.status_override is None
    assert "workload shift" in plan.flags

    # `since` leaving 2 before bins -> `too few` naming `since`
    since_ts = m - timedelta(days=2, hours=12)
    too_few_plan = compute_item_range(
        item=4848,
        series_key="usage_error:gh",
        release=_rel(4848, m, r),
        merged_at=m,
        now=now,
        after_first_record_at=a,
        since=since_ts,
    )
    assert too_few_plan.status_override == "too few"
    assert since_ts.strftime("%Y-%m-%dT%H:%M:%SZ") in too_few_plan.reason

    # After side of 2 bins while still within 7d -> `pending until <UTC date>`
    pending_plan = compute_item_range(
        item=4848,
        series_key="usage_error:gh",
        release=_rel(4848, m, r),
        merged_at=m,
        now=a + timedelta(days=2, hours=12),
        after_first_record_at=a,
    )
    assert pending_plan.status_override == "pending until 2026-11-23"

    # Peer item in gap (`joint`) + peer later item (`stopped_by_item`)
    gap_peer = _rel(4849, m - timedelta(hours=12), r + timedelta(hours=2), "v0.300.1")
    later_peer = _rel(4850, m + timedelta(days=3), a + timedelta(days=4), "v0.301.0")
    peer_plan = compute_item_range(
        item=4848,
        series_key="usage_error:gh",
        release=_rel(4848, m, r),
        merged_at=m,
        now=now,
        after_first_record_at=a,
        same_series_releases=[gap_peer, later_peer],
    )
    assert peer_plan.stopped_by_item == 4850
    assert peer_plan.after_end == a + timedelta(days=4)
    assert any(flag.startswith("joint") and "4849" in flag for flag in peer_plan.flags)

    # Probe 0 at side start after `since` -> `expired`
    expired_plan = compute_item_range(
        item=4848,
        series_key="usage_error:gh",
        release=_rel(4848, m, r),
        merged_at=m,
        now=now,
        after_first_record_at=a,
        probe_before=0.0,
    )
    assert expired_plan.status_override == "expired"


def test_measure_changed_confounder_flags_and_associated_prefix() -> None:
    """Commits to `job_result.py` give `measure changed`; 2+ confounder flags give `associated`."""
    m = datetime(2026, 11, 15, 0, 0, tzinfo=UTC)
    r = datetime(2026, 11, 16, 0, 0, tzinfo=UTC)
    now = datetime(2026, 11, 25, 0, 0, tzinfo=UTC)

    measure_commit = ClosingCommitRecord(
        sha="aaaabbbbcccc",
        merged_at=m + timedelta(days=1),
        message="fix: update result schema",
        paths=("src/devops_cli/roadmap/job_result.py",),
    )
    other_commit = ClosingCommitRecord(
        sha="ddddeeeeffff",
        merged_at=m + timedelta(days=2),
        message="chore: tweak series",
        paths=("src/devops_cli/roadmap/refine/foo.py",),
    )
    brief_commit = ClosingCommitRecord(
        sha="111122223333",
        merged_at=m + timedelta(days=2),
        message="docs: update AGENTS.md",
        paths=("AGENTS.md",),
    )

    plan_mc = compute_item_range(
        item=5000,
        series_key="job_grade:refine",
        release=_rel(5000, m, r),
        merged_at=m,
        now=now,
        after_first_record_at=r,
        commits=[measure_commit],
    )
    assert plan_mc.status_override == "measure changed"

    plan_flags = compute_item_range(
        item=5000,
        series_key="job_grade:refine",
        release=_rel(5000, m, r),
        merged_at=m,
        now=now,
        after_first_record_at=r,
        series_code_globs=("src/devops_cli/roadmap/refine/*.py",),
        commits=[other_commit, brief_commit],
        config_changes=2,
        before_denominators=[1000.0, 1000.0, 1000.0],
        after_denominators=[4000.0, 4000.0, 4000.0],
    )
    assert "other changes (1)" in plan_flags.flags
    assert "config changed (2)" in plan_flags.flags
    assert "briefs changed (1)" in plan_flags.flags
    assert "workload shift" in plan_flags.flags
    assert apply_associated_prefix("better", plan_flags.flags) == "associated better"


def test_a_failed_configmap_count_adds_no_config_flag() -> None:
    """A ConfigMap read that failed gives `None`, which is no count and adds no flag (#10908)."""
    m = datetime(2026, 11, 15, 0, 0, tzinfo=UTC)
    r = datetime(2026, 11, 16, 0, 0, tzinfo=UTC)
    now = datetime(2026, 11, 25, 0, 0, tzinfo=UTC)

    plan = compute_item_range(
        item=5000,
        series_key="job_grade:refine",
        release=_rel(5000, m, r),
        merged_at=m,
        now=now,
        after_first_record_at=r,
        config_changes=None,
    )

    assert not any(flag.startswith("config changed") for flag in plan.flags)
