"""CI/CD workflow success and duration collector vs. trailing historical average."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from statistics import median
from typing import Any, Final

from devops_cli.config.defaults import DEFAULT_GH_REST_PER_PAGE
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.roadmap.project_review.catalog import ReaderKind, utc_text
from devops_cli.roadmap.project_review.data import (
    CiCdReview,
    CiDailyPoint,
    CiWorkflowStat,
    FactStatus,
    ReviewWindow,
)
from devops_cli.roadmap.project_review.readers import PagedSession, Reads

_GITHUB_ACTIONS_RETENTION_DAYS: Final[int] = 90
_BASELINE_WINDOWS: Final[int] = 4
_MAX_RUN_PAGES: Final[int] = 10
_SUCCESS_CONCLUSIONS: Final[frozenset[str]] = frozenset({"success"})
_FAILURE_CONCLUSIONS: Final[frozenset[str]] = frozenset(
    {"failure", "timed_out", "action_required", "startup_failure"}
)
_CANCELLED_CONCLUSIONS: Final[frozenset[str]] = frozenset({"cancelled"})


@dataclass
class _RunBucket:
    """Mutable accumulator for completed workflow runs."""

    runs: int = 0
    succeeded: int = 0
    failed: int = 0
    cancelled: int = 0
    durations_s: list[float] = field(default_factory=list)

    def add(self, conclusion: str, duration_s: float | None) -> None:
        self.runs += 1
        if conclusion in _SUCCESS_CONCLUSIONS:
            self.succeeded += 1
        elif conclusion in _FAILURE_CONCLUSIONS:
            self.failed += 1
        elif conclusion in _CANCELLED_CONCLUSIONS:
            self.cancelled += 1
        if duration_s is not None and duration_s >= 0.0:
            self.durations_s.append(duration_s)

    def success_rate(self) -> float | None:
        return (self.succeeded / self.runs) if self.runs else None

    def avg_duration(self) -> float | None:
        return (sum(self.durations_s) / len(self.durations_s)) if self.durations_s else None

    def median_duration(self) -> float | None:
        return float(median(self.durations_s)) if self.durations_s else None

    def p95_duration(self) -> float | None:
        if not self.durations_s:
            return None
        ordered = sorted(self.durations_s)
        idx = min(len(ordered) - 1, max(0, int((95 * len(ordered) + 99) // 100) - 1))
        return float(ordered[idx])


def _parse_utc(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        parsed = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _run_duration_seconds(entry: Mapping[str, Any]) -> float | None:
    started = _parse_utc(entry.get("run_started_at")) or _parse_utc(entry.get("created_at"))
    ended = _parse_utc(entry.get("updated_at"))
    if started is None or ended is None:
        return None
    delta = (ended - started).total_seconds()
    return delta if delta >= 0.0 else None


def _extract_runs(page: Any) -> list[Mapping[str, Any]]:
    if isinstance(page, Mapping):
        items = page.get("workflow_runs")
        if isinstance(items, list):
            return [item for item in items if isinstance(item, Mapping)]
    if isinstance(page, list):
        return [item for item in page if isinstance(item, Mapping)]
    return []


def _fetch_completed_runs(
    session: PagedSession,
    repo: str,
    hist_start: datetime,
    end: datetime,
    reads: Reads,
) -> list[Mapping[str, Any]]:
    created_range = f"{utc_text(hist_start)}..{utc_text(end)}"
    path = (
        f"/repos/{repo}/actions/runs?status=completed&created={created_range}"
        f"&per_page={DEFAULT_GH_REST_PER_PAGE}"
    )
    collected: list[Mapping[str, Any]] = []
    for page in session.pages(path, max_pages=_MAX_RUN_PAGES):
        reads.add(ReaderKind.GITHUB_RUNS)
        rows = _extract_runs(page)
        if not rows:
            break
        collected.extend(rows)
        if len(rows) < DEFAULT_GH_REST_PER_PAGE:
            break
    return collected


def summarize_ci_runs(
    runs: Iterable[Mapping[str, Any]],
    window: ReviewWindow,
    *,
    hist_start: datetime,
) -> CiCdReview:
    """Compute window and trailing-baseline CI/CD stats from completed Actions run records."""
    win_total = _RunBucket()
    hist_total = _RunBucket()
    win_by_wf: dict[str, _RunBucket] = defaultdict(_RunBucket)
    hist_by_wf: dict[str, _RunBucket] = defaultdict(_RunBucket)
    daily_buckets: dict[str, _RunBucket] = defaultdict(_RunBucket)

    for entry in runs:
        created = _parse_utc(entry.get("created_at"))
        if created is None:
            continue
        conclusion = str(entry.get("conclusion") or "").lower()
        if not conclusion or conclusion == "skipped":
            continue
        wf_name = str(entry.get("name") or "Workflow")
        duration_s = _run_duration_seconds(entry)
        if window.start < created <= window.end:
            win_total.add(conclusion, duration_s)
            win_by_wf[wf_name].add(conclusion, duration_s)
            daily_buckets[created.strftime("%Y-%m-%d")].add(conclusion, duration_s)
        elif hist_start <= created <= window.start:
            hist_total.add(conclusion, duration_s)
            hist_by_wf[wf_name].add(conclusion, duration_s)

    wf_names = sorted(
        set(win_by_wf) | set(hist_by_wf),
        key=lambda name: (-win_by_wf[name].runs, -hist_by_wf[name].runs, name),
    )
    workflows = [
        CiWorkflowStat(
            name=name,
            runs=win_by_wf[name].runs,
            succeeded=win_by_wf[name].succeeded,
            failed=win_by_wf[name].failed,
            cancelled=win_by_wf[name].cancelled,
            success_rate=win_by_wf[name].success_rate(),
            avg_duration_s=win_by_wf[name].avg_duration(),
            median_duration_s=win_by_wf[name].median_duration(),
            hist_runs=hist_by_wf[name].runs,
            hist_success_rate=hist_by_wf[name].success_rate(),
            hist_avg_duration_s=hist_by_wf[name].avg_duration(),
        )
        for name in wf_names
        if win_by_wf[name].runs > 0 or hist_by_wf[name].runs > 0
    ]
    daily = [
        CiDailyPoint(
            date=day,
            runs=bucket.runs,
            succeeded=bucket.succeeded,
            failed=bucket.failed,
            success_rate=bucket.success_rate(),
            avg_duration_s=bucket.avg_duration(),
        )
        for day, bucket in sorted(daily_buckets.items())
    ]
    hist_days = max(1, int((window.start - hist_start).total_seconds() // 86400))
    return CiCdReview(
        total_runs=win_total.runs,
        succeeded=win_total.succeeded,
        failed=win_total.failed,
        cancelled=win_total.cancelled,
        success_rate=win_total.success_rate(),
        avg_duration_s=win_total.avg_duration(),
        median_duration_s=win_total.median_duration(),
        p95_duration_s=win_total.p95_duration(),
        hist_days=hist_days,
        hist_total_runs=hist_total.runs,
        hist_success_rate=hist_total.success_rate(),
        hist_avg_duration_s=hist_total.avg_duration(),
        hist_median_duration_s=hist_total.median_duration(),
        workflows=workflows,
        daily=daily,
        status=FactStatus.OK,
    )


def collect_ci_cd(
    session: PagedSession,
    repo: str,
    window: ReviewWindow,
    reads: Reads,
    *,
    now: datetime,
) -> CiCdReview:
    """Fetch completed GitHub Actions runs and summarize window vs. historical baseline."""
    cutoff = now - timedelta(days=_GITHUB_ACTIONS_RETENTION_DAYS)
    if window.end < cutoff:
        return CiCdReview(
            status=FactStatus.EXPIRED,
            reason=f"GitHub Actions keeps {_GITHUB_ACTIONS_RETENTION_DAYS} days of run history.",
        )
    span = max(timedelta(days=7), window.end - window.start)
    hist_start = max(cutoff, window.start - span * _BASELINE_WINDOWS)
    try:
        runs = _fetch_completed_runs(session, repo, hist_start, window.end, reads)
    except DevOpsCLIError as exc:
        first_line = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        return CiCdReview(status=FactStatus.ERROR, reason=first_line)
    return summarize_ci_runs(runs, window, hist_start=hist_start)


def merge_ci_workflows(
    workflows: Sequence[CiWorkflowStat], *, limit: int = 12
) -> list[CiWorkflowStat]:
    """Return the top workflows by window activity for display."""
    return list(workflows[:limit])
