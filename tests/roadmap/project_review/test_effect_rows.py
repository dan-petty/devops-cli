"""Tests for effect rows, usage key checks, stored compares, store fallback, and BH FDR (#5219)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from devops_cli.roadmap.project_review.closing_commit import ItemReleaseInfo
from devops_cli.roadmap.project_review.data import (
    DATA_FILENAME,
    ReviewData,
    ReviewWindow,
    WindowKind,
)
from devops_cli.roadmap.project_review.effect_rows import (
    EffectRow,
    UsageErrorRecord,
    earlier_review_object_key,
    evaluate_job_efficiency_compare,
    evaluate_job_grade_compare,
    evaluate_tool_error_compare,
    evaluate_usage_key_check,
    evaluate_usage_rate_compare,
    finalize_effect_rows,
    load_earlier_review_data,
)
from devops_cli.roadmap.project_review.item_ranges import compute_item_range
from devops_cli.roadmap.signal_link import SignalLink
from devops_cli.roadmap.version_compare import VersionAttempt


def test_usage_key_removed_displaced_too_few_and_bh_subset() -> None:
    """Recorded #4848 lines give `removed`, displaced key, `too few`, and stored-compare FDR."""
    m = datetime(2026, 11, 15, 0, 0, tzinfo=UTC)
    r = datetime(2026, 11, 16, 0, 0, tzinfo=UTC)
    now = datetime(2026, 11, 25, 0, 0, tzinfo=UTC)
    plan = compute_item_range(
        item=4848,
        series_key="usage_error:gh",
        release=ItemReleaseInfo(
            item=4848,
            commit_sha="deadbeef4848",
            merged_at=m,
            release_tag="v0.300.0",
            release_version="0.300.0",
            release_at=r,
        ),
        merged_at=m,
        now=now,
        after_first_record_at=r,
    )
    records = [
        *(
            UsageErrorRecord(
                at=m - timedelta(days=5) + timedelta(hours=i),
                group="gh",
                path="gh issue view",
                name="--json",
                version="0.299.0",
            )
            for i in range(12)
        ),
        UsageErrorRecord(
            at=r + timedelta(days=1),
            group="gh",
            path="gh issue view",
            name="--fields",
            version="0.300.0",
        ),
    ]
    link = SignalLink(kind="usage_error", path="gh issue view", name="--json")
    row = evaluate_usage_key_check(
        records,
        item=4848,
        link=link,
        range_plan=plan,
        after_group_commands=[400, 400, 400],
    )
    assert row.verdict == "removed"
    assert "--fields" in row.displaced_keys

    # Key with 1 before record gives `too few`
    tiny_link = SignalLink(kind="usage_error", path="gh pr view", name="--json")
    tiny_records = [
        UsageErrorRecord(
            at=m - timedelta(days=1),
            group="gh",
            path="gh pr view",
            name="--json",
            version="0.299.0",
        )
    ]
    tiny_row = evaluate_usage_key_check(
        tiny_records,
        item=4848,
        link=tiny_link,
        range_plan=plan,
        after_group_commands=[400, 400, 400],
    )
    assert tiny_row.verdict == "too few"

    # Stored row is preserved unchanged and excluded from new BH p-value pool.
    cached = EffectRow(
        item=4842,
        kind="job_grade",
        series_key="job_grade:intake",
        label="intake (success)",
        p_value=0.001,
        q_value=0.002,
        verdict="better",
        stored=False,
    )
    new_strong = EffectRow(
        item=4848,
        kind="job_grade",
        series_key="job_grade:refine",
        label="refine (success)",
        p_value=0.01,
        verdict="better",
    )
    finalized = finalize_effect_rows(
        [cached, new_strong],
        stored_by_key={(4842, "job_grade", "intake (success)"): cached},
        window_id="2026-W48",
    )
    assert finalized[0].stored is True
    assert finalized[0].q_value == 0.002
    assert finalized[1].q_value == 0.01
    assert finalized[1].verdict == "better"


def test_load_earlier_review_data_from_folder_and_fake_store(tmp_path: Path) -> None:
    """Read earlier `data.json` from local folder, else content store, else None."""
    win = ReviewWindow(
        kind=WindowKind.WEEK,
        id="2026-W47",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=datetime(2026, 11, 16, 0, 0, tzinfo=UTC),
        end=datetime(2026, 11, 23, 0, 0, tzinfo=UTC),
        previous_id="2026-W46",
    )
    sample = ReviewData(repo="dan-petty/devops-cli", window=win, facts=[])
    serialized = sample.model_dump_json()

    expected_key = earlier_review_object_key("dan-petty/devops-cli", "2026-W47")

    def fake_store(key: str, dest: Path) -> bool:
        if key != expected_key:
            return False
        dest.write_text(serialized, encoding="utf-8")
        return True

    # 1. Missing local folder -> reads from fake store
    from_store = load_earlier_review_data(
        "dan-petty/devops-cli",
        "2026-W47",
        folder_root=tmp_path,
        store_getter=fake_store,
    )
    assert from_store == sample

    # 2. Missing both -> returns None cleanly
    missing = load_earlier_review_data(
        "dan-petty/devops-cli",
        "2026-W47",
        folder_root=tmp_path,
        store_getter=lambda _k, _d: False,
    )
    assert missing is None

    # 3. Local folder present -> prefers local folder without touching store
    local_dir = tmp_path / "project-review" / "dan-petty" / "devops-cli" / "2026-W47"
    local_dir.mkdir(parents=True)
    (local_dir / DATA_FILENAME).write_text(serialized, encoding="utf-8")
    from_folder = load_earlier_review_data(
        "dan-petty/devops-cli",
        "2026-W47",
        folder_root=tmp_path,
        store_getter=lambda _k, _d: (_ for _ in ()).throw(AssertionError("should not hit store")),
    )
    assert from_folder == sample


def test_job_grade_efficiency_usage_rate_still_seen_and_tool_error_rows() -> None:
    """Cover job grade, efficiency, usage rate (`fell`, `check the measure`, `still seen`), and tool compares."""
    m = datetime(2026, 11, 15, 0, 0, tzinfo=UTC)
    r = datetime(2026, 11, 16, 0, 0, tzinfo=UTC)
    now = datetime(2026, 11, 25, 0, 0, tzinfo=UTC)
    plan = compute_item_range(
        item=4848,
        series_key="job_grade:refine",
        release=ItemReleaseInfo(
            item=4848,
            commit_sha="deadbeef4848",
            merged_at=m,
            release_tag="v0.300.0",
            release_version="0.300.0",
            release_at=r,
        ),
        merged_at=m,
        now=now,
        after_first_record_at=r,
    )

    attempts = [
        *[
            VersionAttempt(
                job="refine",
                repo="dan-petty/devops-cli",
                version="0.299.0",
                at=m - timedelta(hours=3 * i + 1),
                success=(i % 3 != 0),
                tokens=1000,
                seconds=30.0,
            )
            for i in range(45)
        ],
        *[
            VersionAttempt(
                job="refine",
                repo="dan-petty/devops-cli",
                version="0.300.0",
                at=r + timedelta(hours=3 * i + 1),
                success=(i % 15 != 0),
                tokens=400,
                seconds=10.0,
            )
            for i in range(45)
        ],
    ]
    g_row = evaluate_job_grade_compare(
        attempts,
        item=4848,
        link=SignalLink(kind="job_grade", job="refine"),
        range_plan=plan,
    )
    assert g_row.verdict in {"better", "not shown"}
    e_row = evaluate_job_efficiency_compare(
        attempts,
        item=4848,
        link=SignalLink(kind="job_efficiency", job="refine", measure="tokens"),
        range_plan=plan,
    )
    assert e_row.verdict == "better"

    # Usage rate compare (`fell`) + `still seen (n)` key check + `tool_error` compare
    usage_records = [
        *[
            UsageErrorRecord(
                at=m - timedelta(days=5) + timedelta(hours=(i * 4)),
                group="gh",
                path="gh issue view",
                name="--json",
                version="0.299.0",
            )
            for i in range(30)
        ],
        *[
            UsageErrorRecord(
                at=m - timedelta(days=5) + timedelta(hours=(i * 4)),
                group="gh",
                path="gh pr list",
                name="--limit",
                version="0.299.0",
            )
            for i in range(30)
        ],
        *[
            UsageErrorRecord(
                at=r + timedelta(days=1) + timedelta(hours=(i * 4)),
                group="gh",
                path="gh pr list",
                name="--limit",
                version="0.300.0",
            )
            for i in range(30)
        ],
        *[
            UsageErrorRecord(
                at=r + timedelta(days=1) + timedelta(hours=(i * 12)),
                group="gh",
                path="gh issue view",
                name="--json",
                version="0.298.0" if i == 0 else "0.300.0",
            )
            for i in range(3)
        ],
    ]
    still = evaluate_usage_key_check(
        usage_records,
        item=4848,
        link=SignalLink(kind="usage_error", path="gh issue view", name="--json"),
        range_plan=plan,
        after_group_commands=[500] * 7,
    )
    assert still.verdict.startswith("still seen")

    rate_row = evaluate_usage_rate_compare(
        usage_records,
        item=4848,
        link=SignalLink(kind="usage_error", path="gh issue view"),
        range_plan=plan,
        before_group_commands=[500] * len(plan.before_bin_bounds),
        after_group_commands=[500] * len(plan.after_bin_bounds),
    )
    assert rate_row.verdict in {"fell", "not shown"}
    assert any(f.startswith("old builds") for f in rate_row.flags)

    tool_row = evaluate_tool_error_compare(
        item=4848,
        link=SignalLink(kind="tool_error", row="implement", tool="rg"),
        range_plan=plan,
        before_errors=[20, 22, 18],
        before_calls=[98, 102, 100],
        after_errors=[2, 3, 2],
        after_calls=[99, 101, 100],
    )
    assert tool_row.verdict == "better"
