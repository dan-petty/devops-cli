"""Tests for Chart.js presentation, CI/CD baseline, work breakdown, history, and cluster assets."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from devops_cli.roadmap.project_review.assets import (
    CHART_JS_REL_PATH,
    REPORT_JS_REL_PATH,
    bucket_asset_base,
    stage_local_assets,
)
from devops_cli.roadmap.project_review.cicd import collect_ci_cd, summarize_ci_runs
from devops_cli.roadmap.project_review.data import (
    Collection,
    Fact,
    FactStatus,
    QueriedNumber,
    RepoReadiness,
    ReviewData,
    ReviewWindow,
    SloRow,
    SreReview,
    WindowKind,
    write_review,
)
from devops_cli.roadmap.project_review.history import (
    build_review_history,
    resolve_history_for_data,
)
from devops_cli.roadmap.project_review.page import render_review_page
from devops_cli.roadmap.project_review.readers import Reads
from devops_cli.roadmap.project_review.rebuild import rebuild_review
from devops_cli.store.indexes import (
    BucketKindEntry,
    IndexObjectEntry,
    render_bucket_index_html,
    render_index_html,
)
from devops_cli.store.kinds import resolve_content_kind


def _make_window(window_id: str, start: datetime) -> ReviewWindow:
    return ReviewWindow(
        kind=WindowKind.WEEK,
        id=window_id,
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=start,
        end=start + timedelta(days=7),
        previous_id=None,
    )


def _sample_slo(slo: str, sli: float, budget_left: float, burn: float, status: str) -> SloRow:
    service, _, name = slo.partition("/")
    return SloRow(
        slo=slo,
        service=service,
        name=name,
        sli_definition="Good / total",
        objective=0.99,
        events=QueriedNumber(value=1000.0, query="q"),
        bad_events=QueriedNumber(value=(1.0 - sli) * 1000.0, query="q"),
        sli=QueriedNumber(value=sli, query="q"),
        budget=QueriedNumber(value=10.0, query="q"),
        budget_used=QueriedNumber(value=1.0 - budget_left, query="q"),
        budget_left=QueriedNumber(value=budget_left, query="q"),
        burn_rate=QueriedNumber(value=burn, query="q"),
        max_1h_burn_rate=QueriedNumber(value=burn, query="q"),
        status=status,  # type: ignore[arg-type]
    )


def test_bucket_asset_base_and_local_staging(tmp_path: Path) -> None:
    """Shared asset relative paths resolve cleanly at every bucket depth and stage offline."""
    assert (
        bucket_asset_base("project-review/owner/repo/2026-W46/index.html") == "../../../../assets"
    )
    assert (
        bucket_asset_base("project-review/version/owner/repo/v1..v2/index.html")
        == "../../../../../assets"
    )
    assert bucket_asset_base("index.html") == "assets"

    staged = stage_local_assets(tmp_path)
    assert (tmp_path / "assets" / CHART_JS_REL_PATH).is_file()
    assert (tmp_path / "assets" / REPORT_JS_REL_PATH).is_file()
    assert len(staged) == 2


def test_summarize_ci_runs_computes_window_and_historical_baseline() -> None:
    """CI/CD collector computes success rate, duration percentiles, daily trend, and baseline."""
    start = datetime(2026, 11, 9, 0, 0, tzinfo=UTC)
    window = _make_window("2026-W46", start)
    hist_start = start - timedelta(days=28)

    runs: list[dict[str, Any]] = [
        # Current window: 2 passes (120s, 180s), 1 failure (60s)
        {
            "name": "CI",
            "conclusion": "success",
            "created_at": "2026-11-10T10:00:00Z",
            "run_started_at": "2026-11-10T10:00:00Z",
            "updated_at": "2026-11-10T10:02:00Z",
        },
        {
            "name": "CI",
            "conclusion": "success",
            "created_at": "2026-11-10T12:00:00Z",
            "run_started_at": "2026-11-10T12:00:00Z",
            "updated_at": "2026-11-10T12:03:00Z",
        },
        {
            "name": "Release",
            "conclusion": "failure",
            "created_at": "2026-11-11T08:00:00Z",
            "run_started_at": "2026-11-11T08:00:00Z",
            "updated_at": "2026-11-11T08:01:00Z",
        },
        # Historical baseline: 2 passes (200s, 200s)
        {
            "name": "CI",
            "conclusion": "success",
            "created_at": "2026-10-25T10:00:00Z",
            "run_started_at": "2026-10-25T10:00:00Z",
            "updated_at": "2026-10-25T10:03:20Z",
        },
        {
            "name": "CI",
            "conclusion": "success",
            "created_at": "2026-10-26T10:00:00Z",
            "run_started_at": "2026-10-26T10:00:00Z",
            "updated_at": "2026-10-26T10:03:20Z",
        },
    ]

    summary = summarize_ci_runs(runs, window, hist_start=hist_start)

    assert summary.total_runs == 3
    assert summary.succeeded == 2
    assert summary.failed == 1
    assert summary.success_rate == 2 / 3
    assert summary.avg_duration_s == 120.0
    assert summary.median_duration_s == 120.0
    assert summary.hist_total_runs == 2
    assert summary.hist_success_rate == 1.0
    assert summary.hist_avg_duration_s == 200.0
    assert [d.date for d in summary.daily] == ["2026-11-10", "2026-11-11"]
    assert [w.name for w in summary.workflows] == ["CI", "Release"]


def test_collect_ci_cd_marks_expired_outside_retention() -> None:
    """Windows older than 90 days return EXPIRED with zero requests."""
    start = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
    window = _make_window("2026-W01", start)
    reads = Reads()

    class _NeverSession:
        def pages(self, path: str, *, max_pages: int | None = None) -> Any:
            raise AssertionError(f"Unexpected request: {path}")

    res = collect_ci_cd(
        _NeverSession(),
        "example/project",
        window,
        reads,
        now=datetime(2026, 11, 16, 0, 0, tzinfo=UTC),
    )
    assert res.status is FactStatus.EXPIRED
    assert reads.counts == {}


def test_history_computes_sre_and_metric_deltas_across_prior_windows(tmp_path: Path) -> None:
    """Historical builder computes SLO and scalar metric deltas from sibling `data.json` files."""
    t1 = datetime(2026, 11, 2, 0, 0, tzinfo=UTC)
    t2 = datetime(2026, 11, 9, 0, 0, tzinfo=UTC)
    w1 = _make_window("2026-W45", t1)
    w2 = _make_window("2026-W46", t2)

    prior = ReviewData(
        repo="example/project",
        window=w1,
        facts=[
            Fact(
                id="git.commits",
                section="changes",
                value=10,
                unit="commits",
                n=10,
                source="git",
                query="git log",
                definition="Commits.",
                read_at=w1.end,
                status=FactStatus.OK,
            )
        ],
        sre=SreReview(slos=[_sample_slo("svc/avail", 0.992, 0.20, 0.8, "at risk")]),
    )
    current = ReviewData(
        repo="example/project",
        window=w2,
        facts=[
            Fact(
                id="git.commits",
                section="changes",
                value=15,
                unit="commits",
                n=15,
                source="git",
                query="git log",
                definition="Commits.",
                read_at=w2.end,
                status=FactStatus.OK,
            )
        ],
        sre=SreReview(slos=[_sample_slo("svc/avail", 0.998, 0.80, 0.2, "met")]),
    )

    write_review(prior, tmp_path / "2026-W45")
    current_path = write_review(current, tmp_path / "2026-W46")

    resolved = resolve_history_for_data(current, data_path=current_path)
    assert resolved is not None
    assert resolved.prior_windows == ["2026-W45"]
    assert resolved.previous_window_id == "2026-W45"
    assert len(resolved.sre_deltas) == 1
    assert resolved.sre_deltas[0].current_sli == 0.998
    assert resolved.sre_deltas[0].hist_avg_sli == 0.992
    assert len(resolved.metric_deltas) == 1
    assert resolved.metric_deltas[0].current == 15.0
    assert resolved.metric_deltas[0].hist_avg == 10.0

    direct = build_review_history(w2, current.facts, current.sre, [prior])
    assert direct == resolved


def test_render_review_page_includes_chartjs_sre_cicd_work_breakdown_and_grouped_coverage(
    tmp_path: Path,
) -> None:
    """Rendered HTML embeds Chart.js specs for SRE, CI/CD, work breakdown, and collapses skipped rows."""
    t1 = datetime(2026, 11, 2, 0, 0, tzinfo=UTC)
    t2 = datetime(2026, 11, 9, 0, 0, tzinfo=UTC)
    w1 = _make_window("2026-W45", t1)
    w2 = _make_window("2026-W46", t2)

    ci_cd = summarize_ci_runs(
        [
            {
                "name": "CI",
                "conclusion": "success",
                "created_at": "2026-11-10T10:00:00Z",
                "run_started_at": "2026-11-10T10:00:00Z",
                "updated_at": "2026-11-10T10:02:00Z",
            },
            {
                "name": "CI",
                "conclusion": "success",
                "created_at": "2026-10-20T10:00:00Z",
                "run_started_at": "2026-10-20T10:00:00Z",
                "updated_at": "2026-10-20T10:04:00Z",
            },
        ],
        w2,
        hist_start=t2 - timedelta(days=28),
    )

    prior = ReviewData(
        repo="example/project",
        window=w1,
        facts=[
            Fact(
                id="git.commits",
                section="changes",
                value=8,
                unit="commits",
                n=8,
                source="git",
                query="git log",
                definition="Commits.",
                read_at=w1.end,
                status=FactStatus.OK,
            )
        ],
        sre=SreReview(slos=[_sample_slo("svc/avail", 0.992, 0.2, 0.8, "at risk")]),
    )
    current = ReviewData(
        repo="example/project",
        window=w2,
        facts=[
            Fact(
                id="git.commits",
                section="changes",
                value=12,
                unit="commits",
                n=12,
                source="git",
                query="git log",
                definition="Commits.",
                read_at=w2.end,
                status=FactStatus.OK,
            ),
            Fact(
                id="git.commit_types",
                section="changes",
                value={"feat": 7, "fix": 5},
                unit="commits",
                n=12,
                source="git",
                query="git log",
                definition="Commits by type.",
                read_at=w2.end,
                status=FactStatus.OK,
            ),
            Fact(
                id="git.net_change",
                section="changes",
                value={
                    "all": {"files": 4, "added": 120, "deleted": 30},
                    "generated": {"files": 0, "added": 0, "deleted": 0},
                },
                unit="lines",
                n=4,
                source="git",
                query="git diff",
                definition="Net change.",
                read_at=w2.end,
                status=FactStatus.OK,
            ),
            Fact(
                id="listing.issues_work",
                section="activity",
                value=[
                    {
                        "number": 42,
                        "title": "Fix report charts",
                        "state": "closed",
                        "state_reason": "completed",
                        "labels": ["type/fix", "priority/p1"],
                        "milestone": "v1.0",
                        "action": "closed",
                    }
                ],
                unit="issues",
                n=1,
                source="listing",
                query="issues",
                definition="Issues active in window.",
                read_at=w2.end,
                status=FactStatus.OK,
            ),
            Fact(
                id="listing.work_by_label",
                section="activity",
                value=[
                    {
                        "label": "type/fix",
                        "family": "type",
                        "issues_opened": 0,
                        "issues_closed": 1,
                        "pulls_merged": 2,
                        "total": 3,
                    }
                ],
                unit="items",
                n=3,
                source="listing",
                query="issues",
                definition="Work by label.",
                read_at=w2.end,
                status=FactStatus.OK,
            ),
            Fact(
                id="github.release_list",
                section="activity",
                value=[
                    {
                        "tag_name": "v1.2.0",
                        "name": "v1.2.0",
                        "created_at": "2026-11-12T00:00:00Z",
                        "published_at": "2026-11-12T00:00:00Z",
                        "prerelease": False,
                    }
                ],
                unit="releases",
                n=1,
                source="github",
                query="releases",
                definition="Releases.",
                read_at=w2.end,
                status=FactStatus.OK,
            ),
            Fact(
                id="prometheus.node_cpu_p95",
                section="kubernetes",
                value=None,
                unit="ratio",
                n=None,
                source="prometheus",
                query="q",
                definition="Node CPU p95.",
                read_at=w2.end,
                status=FactStatus.SKIPPED,
                reason="The setting prometheus.url has no value.",
            ),
        ],
        sre=SreReview(slos=[_sample_slo("svc/avail", 0.998, 0.8, 0.2, "met")]),
        readiness=[
            RepoReadiness(
                repo="example/project",
                facts=[
                    Fact(
                        id="OWN-3",
                        section="readiness",
                        value={"state": "met", "scope": "Repo", "level": "Required"},
                        unit="readiness",
                        n=1,
                        source="github",
                        query="q",
                        definition="OpenSpec config.",
                        read_at=w2.end,
                        status=FactStatus.OK,
                    )
                ],
            )
        ],
        ci_cd=ci_cd,
        history=build_review_history(w2, [], None, [prior]),
        collection=Collection(reads={"listing": 1}, seconds=0.4),
    )

    history = build_review_history(w2, current.facts, current.sre, [prior])
    html_text = render_review_page(current, asset_base="../../../../assets", history=history)

    assert f'src="../../../../assets/{CHART_JS_REL_PATH}"' in html_text
    assert f'src="../../../../assets/{REPORT_JS_REL_PATH}"' in html_text
    assert '<meta name="color-scheme" content="light dark">' in html_text
    assert "+120 / \u221230 (4 files)" in html_text
    assert '{"all":' not in html_text
    assert "Fix report charts" in html_text
    assert "v1.2.0" in html_text
    assert "type/fix" in html_text
    assert "1 metric" in html_text
    assert "The setting prometheus.url has no value." in html_text

    payload_match = re.search(
        r'<script id="review-charts-data" type="application/json">(.*?)</script>',
        html_text,
        re.S,
    )
    assert payload_match is not None
    chart_specs = json.loads(payload_match.group(1))
    chart_ids = {spec["id"] for spec in chart_specs}
    assert {
        "chart-sre-budget",
        "chart-ci-daily-success",
        "chart-ci-daily-duration",
        "chart-work-commit-types",
        "chart-work-by-label",
        "chart-metrics-delta",
    } <= chart_ids

    data_path = write_review(current, tmp_path / "offline")
    written = rebuild_review(data_path)
    assert (tmp_path / "offline" / "assets" / CHART_JS_REL_PATH) in written


def test_store_indexes_render_human_directory_with_design_tokens() -> None:
    """Bucket root and project-review index pages render token-styled grouped navigation."""
    bucket_html = render_bucket_index_html(
        "reports",
        [BucketKindEntry(kind="project-review", prefix="project-review/", object_count=10)],
    ).decode("utf-8")
    assert "Project reviews" in bucket_html
    assert "--color-bg" in bucket_html
    assert '<meta name="color-scheme" content="light dark">' in bucket_html

    spec = resolve_content_kind("project-review")
    kind_html = render_index_html(
        spec,
        [
            IndexObjectEntry(key="project-review/acme/app/index.html", size=500),
            IndexObjectEntry(key="project-review/acme/app/2026-W46/index.html", size=4096),
            IndexObjectEntry(key="project-review/acme/app/2026-W46/data.json", size=12000),
        ],
    ).decode("utf-8")
    assert "acme/app" in kind_html
    assert "2026-W46" in kind_html
    assert "All stored objects (3)" in kind_html
    assert "--color-bg" in kind_html
