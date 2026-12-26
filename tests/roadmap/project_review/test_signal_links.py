"""Tests for listing-snapshot signal link reader and `loop.coverage` (#5219)."""

from __future__ import annotations

from datetime import UTC, datetime

from devops_cli.roadmap.project_review.signal_links import collect_signal_links
from devops_cli.roadmap.steps.grade_check import (
    classes_digest,
    format_grade_marker,
    grade_issue_key,
)
from devops_cli.roadmap.stores.listing_snapshot import LISTING_SCHEMA_KEY, ListingSnapshot
from devops_cli.roadmap.stores.store import IssueRecord

T0 = datetime(2026, 11, 23, 0, 0, tzinfo=UTC)  # ISO week 48 start
T1 = datetime(2026, 11, 30, 0, 0, tzinfo=UTC)  # ISO week 48 end


def _issue(
    number: int,
    *,
    title: str,
    body: str = "",
    labels: tuple[str, ...] = (),
    closed_at: datetime | None = None,
) -> IssueRecord:
    return IssueRecord(
        number=number,
        title=title,
        url=f"https://example.com/issues/{number}",
        body=body,
        state="closed" if closed_at else "open",
        labels=list(labels),
        created_at=datetime(2026, 11, 10, 0, 0, tzinfo=UTC),
        closed_at=closed_at,
        updated_at=closed_at or T0,
    )


def test_signal_links_from_recorded_snapshot_and_coverage() -> None:
    """Recorded #4848-style body yields 6 valid links + 1 grade link + 1 invalid row, 0 GH calls."""
    grade_marker = format_grade_marker(
        job="refine",
        repo="dan-petty/devops-cli",
        key_hash=grade_issue_key("dan-petty/devops-cli", "refine"),
        grade="82",
        classes_hash=classes_digest(()),
        trigger="drop",
    )
    body_4848 = "\n\n".join(
        [
            '<!-- devops-signal {"kind":"usage_error","path":"gh issue view","name":"--json"} -->',
            '<!-- devops-signal {"kind":"usage_error","path":"gh pr view","name":"--json"} -->',
            '<!-- devops-signal {"kind":"usage_error","path":"gh issue list","name":"--json"} -->',
            '<!-- devops-signal {"kind":"usage_error","path":"gh run list","name":"--json"} -->',
            '<!-- devops-signal {"kind":"job_grade","job":"refine"} -->',
            '<!-- devops-signal {"kind":"job_efficiency","job":"refine","measure":"tokens"} -->',
            '<!-- devops-signal {"kind":"usage_error","path":"gh bad","unknown_field":1} -->',
            grade_marker,
        ]
    )
    # Item closed Nov 15 whose after side ends Nov 25 shows inside week 48 (Nov 23..Nov 30).
    closed_nov15 = datetime(2026, 11, 15, 12, 0, tzinfo=UTC)
    snapshot = ListingSnapshot(
        schema_key=LISTING_SCHEMA_KEY,
        repo="dan-petty/devops-cli",
        full_at=T0,
        watermark=T1,
        issues=[
            _issue(
                4848,
                title="fix(cli): trim wrong --json flag suggestions",
                body=body_4848,
                labels=("type/fix",),
                closed_at=closed_nov15,
            ),
            _issue(
                5001,
                title="fix(ai): item with link",
                body='<!-- devops-signal {"kind":"job_grade","job":"intake"} -->',
                labels=("type/fix",),
                closed_at=datetime(2026, 11, 24, 12, 0, tzinfo=UTC),
            ),
            _issue(
                5002,
                title="fix(ai): second item with link",
                body='<!-- devops-signal {"kind":"job_grade","job":"stage"} -->',
                labels=("type/fix",),
                closed_at=datetime(2026, 11, 25, 12, 0, tzinfo=UTC),
            ),
            _issue(
                5003,
                title="fix(ai): third item with grade marker",
                body=grade_marker,
                labels=("type/fix",),
                closed_at=datetime(2026, 11, 26, 12, 0, tzinfo=UTC),
            ),
            _issue(
                5004,
                title="fix(ai): fourth item with no link",
                body="plain fix text",
                labels=("type/fix",),
                closed_at=datetime(2026, 11, 27, 12, 0, tzinfo=UTC),
            ),
        ],
    )
    res = collect_signal_links(
        snapshot,
        window_start=T0,
        window_end=T1,
        after_end_by_item={4848: datetime(2026, 11, 25, 12, 0, tzinfo=UTC)},
    )
    row_4848 = next(item for item in res.items if item.issue_number == 4848)
    assert len(row_4848.links) == 7
    assert any(
        lnk.source == "grade_check" and lnk.repo == "dan-petty/devops-cli" for lnk in row_4848.links
    )
    assert len(res.invalid_rows) == 1
    assert res.invalid_rows[0].label == "invalid signal line"
    assert res.invalid_rows[0].issue == 4848
    assert res.closed_fix_perf_total == 4
    assert res.closed_fix_perf_covered == 3
    assert res.coverage == 0.75
