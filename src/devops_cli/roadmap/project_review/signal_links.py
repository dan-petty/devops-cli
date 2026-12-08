"""Listing-snapshot reader for `devops-signal` links, invalid lines, and `loop.coverage` (#5219)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Final

from pydantic import BaseModel, ConfigDict

from devops_cli.roadmap.commit_title import commit_type
from devops_cli.roadmap.signal_link import InvalidSignalLine, SignalLink, scan_signal_links
from devops_cli.roadmap.stores.listing_snapshot import ListingSnapshot
from devops_cli.roadmap.stores.store import IssueRecord

MAX_LINKS_PER_ITEM: Final[int] = 20
_FIX_PERF: Final[frozenset[str]] = frozenset({"fix", "perf"})
_FIX_PERF_LABELS: Final[frozenset[str]] = frozenset({"type/fix", "type/perf", "bug", "performance"})


class LinkedItemSignals(BaseModel):
    """Valid signal links parsed from one issue alongside metadata from the listing snapshot."""

    model_config = ConfigDict(frozen=True)

    issue_number: int
    title: str
    state: str
    closed_at: datetime | None = None
    links: tuple[SignalLink, ...]


class InvalidSignalRow(BaseModel):
    """An invalid `devops-signal` comment block recorded without hiding valid links."""

    model_config = ConfigDict(frozen=True)

    label: str = "invalid signal line"
    issue: int
    line: int
    raw: str
    reason: str


class SignalLinksCollection(BaseModel):
    """All signal links, invalid rows, and `loop.coverage` extracted from a listing snapshot."""

    model_config = ConfigDict(frozen=True)

    items: tuple[LinkedItemSignals, ...] = ()
    invalid_rows: tuple[InvalidSignalRow, ...] = ()
    closed_fix_perf_total: int = 0
    closed_fix_perf_covered: int = 0
    coverage: float | None = None


def is_fix_or_perf_issue(issue: IssueRecord) -> bool:
    """Return True when an issue represents a `fix` or `perf` item by label or title."""
    ctype = commit_type(issue.title)
    if ctype in _FIX_PERF:
        return True
    lowered = {lbl.casefold() for lbl in issue.labels}
    return bool(lowered & _FIX_PERF_LABELS)


def item_in_review_scope(
    issue: IssueRecord,
    *,
    window_start: datetime,
    window_end: datetime,
    after_end_by_item: Mapping[int, datetime | None] | None = None,
    retention_start: datetime | None = None,
) -> bool:
    """Return True when an item belongs in the window based on its release/after-side range.

    An item closed before `window_start` still enters the review window if its after-side range
    overlaps `(retention_start or window_start, window_end]` (for example an item closed Nov 15
    whose after side ends Nov 25 shows in ISO week 48).
    """
    if after_end_by_item and issue.number in after_end_by_item:
        after_end = after_end_by_item[issue.number]
        if after_end is None:
            return True
        floor = retention_start or window_start
        return after_end > floor and (issue.closed_at is None or issue.closed_at <= window_end)
    if issue.closed_at is None:
        return True
    if retention_start is not None:
        return issue.closed_at > retention_start and issue.closed_at <= window_end
    return issue.closed_at > window_start and issue.closed_at <= window_end


def _to_invalid_row(issue_number: int, inv: InvalidSignalLine) -> InvalidSignalRow:
    return InvalidSignalRow(
        issue=issue_number,
        line=inv.line,
        raw=inv.raw,
        reason=inv.error,
    )


def collect_signal_links(
    snapshot: ListingSnapshot,
    *,
    window_start: datetime,
    window_end: datetime,
    after_end_by_item: Mapping[int, datetime | None] | None = None,
    retention_start: datetime | None = None,
) -> SignalLinksCollection:
    """Collect valid links, invalid rows, and `loop.coverage` with zero GitHub requests."""
    linked: list[LinkedItemSignals] = []
    invalid_rows: list[InvalidSignalRow] = []
    fix_perf_total = 0
    fix_perf_covered = 0

    for issue in snapshot.issues:
        if issue.pull_request:
            continue
        scanned = scan_signal_links(issue.body)
        if len(scanned.links) > MAX_LINKS_PER_ITEM:
            links = scanned.links[:MAX_LINKS_PER_ITEM]
            invalid_rows.append(
                InvalidSignalRow(
                    issue=issue.number,
                    line=1,
                    raw=f"{len(scanned.links)} links",
                    reason=f"Item exceeds {MAX_LINKS_PER_ITEM} signal links; kept first {MAX_LINKS_PER_ITEM}.",
                )
            )
        else:
            links = scanned.links

        if (
            issue.closed_at is not None
            and window_start < issue.closed_at <= window_end
            and is_fix_or_perf_issue(issue)
        ):
            fix_perf_total += 1
            if links:
                fix_perf_covered += 1

        if not links and not scanned.invalid:
            continue
        if not item_in_review_scope(
            issue,
            window_start=window_start,
            window_end=window_end,
            after_end_by_item=after_end_by_item,
            retention_start=retention_start,
        ):
            continue

        for inv in scanned.invalid:
            invalid_rows.append(_to_invalid_row(issue.number, inv))
        if links:
            linked.append(
                LinkedItemSignals(
                    issue_number=issue.number,
                    title=issue.title,
                    state=issue.state,
                    closed_at=issue.closed_at,
                    links=links,
                )
            )

    coverage = (fix_perf_covered / fix_perf_total) if fix_perf_total > 0 else None
    return SignalLinksCollection(
        items=tuple(linked),
        invalid_rows=tuple(invalid_rows),
        closed_fix_perf_total=fix_perf_total,
        closed_fix_perf_covered=fix_perf_covered,
        coverage=coverage,
    )


__all__ = [
    "MAX_LINKS_PER_ITEM",
    "InvalidSignalRow",
    "LinkedItemSignals",
    "SignalLinksCollection",
    "collect_signal_links",
    "is_fix_or_perf_issue",
    "item_in_review_scope",
]
