"""Tests for Chart.js presentation, CI/CD baseline, work breakdown, history, and cluster assets."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.roadmap.project_review.assets import (
    CHART_JS_REL_PATH,
    UI_CSS_REL_PATH,
    UI_JS_REL_PATH,
    bucket_asset_base,
    shared_assets,
    stage_local_assets,
)
from devops_cli.roadmap.project_review.cicd import (
    collect_ci_cd,
    merge_ci_workflows,
    summarize_ci_runs,
)
from devops_cli.roadmap.project_review.data import (
    CiCdReview,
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
from devops_cli.roadmap.project_review.presentation import (
    build_ci_cd_context,
    format_bytes,
    format_delta_pct,
    format_delta_pp,
    format_duration,
    format_fact_display,
    format_number,
    format_ratio_pct,
    human_label,
)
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
    chart_js = (tmp_path / "assets" / CHART_JS_REL_PATH).read_text(encoding="utf-8")
    # The path is the cache key of the file, so it holds the version of the file (#11061).
    version = chart_js.partition("Chart.js v")[2].split()[0]
    assert CHART_JS_REL_PATH == f"vendor/chart.js/{version}/chart.umd.min.js"
    assert (tmp_path / "assets" / UI_CSS_REL_PATH).is_file()
    assert (tmp_path / "assets" / UI_JS_REL_PATH).is_file()
    assert len(staged) == 3

    # Strict CSP (script-src 'self', zero eval / new Function) and pre-commit <= 500 KiB guard.
    for asset in shared_assets():
        raw = asset.local_path.read_text(encoding="utf-8")
        assert asset.local_path.stat().st_size < 500 * 1024
        assert "eval(" not in raw
        assert "new Function(" not in raw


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

    assert f'href="../../../../assets/{UI_CSS_REL_PATH}"' in html_text
    assert f'src="../../../../assets/{CHART_JS_REL_PATH}"' in html_text
    assert f'src="../../../../assets/{UI_JS_REL_PATH}"' in html_text
    assert 'id="devops-ui-root" data-ui-mode="review"' in html_text
    assert 'id="review-page-data"' in html_text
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


def test_store_indexes_render_human_directory_with_hummingbird_vue_bundle() -> None:
    """Bucket root and project-review index pages load the shared Hummingbird + Vue bundle."""
    bucket_html = render_bucket_index_html(
        "reports",
        [BucketKindEntry(kind="project-review", prefix="project-review/", object_count=10)],
    ).decode("utf-8")
    assert "Project reviews" in bucket_html
    assert f'href="assets/{UI_CSS_REL_PATH}"' in bucket_html
    assert f'src="assets/{UI_JS_REL_PATH}"' in bucket_html
    assert 'id="devops-ui-root" data-ui-mode="index"' in bucket_html
    assert 'id="store-index-data"' in bucket_html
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
    assert f'href="../assets/{UI_CSS_REL_PATH}"' in kind_html
    assert f'src="../assets/{UI_JS_REL_PATH}"' in kind_html
    match = re.search(
        r'<script id="store-index-data" type="application/json">(.*?)</script>',
        kind_html,
        re.S,
    )
    assert match is not None
    index_payload = json.loads(match.group(1))
    assert index_payload["view"] == "project-review-kind"
    assert index_payload["repos"][0]["repo"] == "acme/app"


def test_collect_ci_cd_fetches_pages_handles_errors_and_cancelled_runs() -> None:
    """`collect_ci_cd` paginates completed runs, counts cancelled/skipped runs, and captures errors."""
    start = datetime(2026, 11, 9, 0, 0, tzinfo=UTC)
    window = _make_window("2026-W46", start)
    now = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)

    class _PagesSession:
        def pages(self, path: str, *, max_pages: int | None = None) -> Any:
            yield {
                "workflow_runs": [
                    {
                        "name": "Lint",
                        "conclusion": "cancelled",
                        "created_at": "2026-11-10T10:00:00Z",
                        "run_started_at": "2026-11-10T10:00:00Z",
                        "updated_at": "2026-11-10T10:00:45Z",
                    },
                    {
                        "name": "Lint",
                        "conclusion": "skipped",
                        "created_at": "2026-11-10T11:00:00Z",
                        "run_started_at": "2026-11-10T11:00:00Z",
                        "updated_at": "2026-11-10T11:00:05Z",
                    },
                    {"name": "BadDate", "conclusion": "success", "created_at": "not-a-date"},
                    {
                        "name": "Build",
                        "conclusion": "success",
                        "created_at": "2026-11-11T10:00:00Z",
                        "run_started_at": "2026-11-11T10:00:00Z",
                        "updated_at": "2026-11-11T10:05:00Z",
                    },
                ]
            }

    reads = Reads()
    res = collect_ci_cd(_PagesSession(), "example/project", window, reads, now=now)
    assert res.status is FactStatus.OK
    assert res.total_runs == 2
    assert res.cancelled == 1
    assert res.succeeded == 1
    assert res.p95_duration_s == 300.0
    assert len(merge_ci_workflows(res.workflows, limit=1)) == 1
    assert reads.counts["github_runs"] == 1

    class _ErrorSession:
        def pages(self, path: str, *, max_pages: int | None = None) -> Any:
            raise DevOpsCLIError("GitHub rate limited\ndetails")

    err_res = collect_ci_cd(_ErrorSession(), "example/project", window, Reads(), now=now)
    assert err_res.status is FactStatus.ERROR
    assert err_res.reason == "GitHub rate limited"


def test_presentation_formatters_and_fallback_ci_and_work_items() -> None:
    """Formatting helpers handle bytes, durations, ratios, deltas, nested mappings, and fallbacks."""
    assert human_label("prometheus.ingress_5xx_share") == "Ingress 5xx share"
    assert format_number(-1234.5) == "\u22121,234.5"
    assert format_number(12.345) == "12.35"
    assert format_duration(None) == "-"
    assert format_duration(5.2) == "5.2\u00a0s"
    assert format_duration(119.6) == "2m\u00a000s"
    assert format_duration(5400.0) == "1.5\u00a0h"
    assert format_bytes(512) == "512\u00a0B"
    assert format_bytes(2048) == "2.0\u00a0KiB"
    assert format_bytes(5 * 1024**2) == "5.0\u00a0MiB"
    assert format_bytes(2 * 1024**3) == "2.0\u00a0GiB"
    assert format_ratio_pct(None) == "-"
    assert format_ratio_pct(0.995) == "99.5%"
    assert format_delta_pp(0.95, 0.95)["tone"] == "neutral"
    assert format_delta_pp(0.85, 0.95)["tone"] == "fail"
    assert format_delta_pp(0.93, 0.95)["tone"] == "warn"
    assert format_delta_pct(10.0, 10.0)["tone"] == "neutral"
    assert format_delta_pct(15.0, 10.0, lower_is_better=True)["tone"] == "fail"
    assert format_delta_pct(11.0, 10.0, lower_is_better=True)["tone"] == "warn"

    end = datetime(2026, 11, 16, 0, 0, tzinfo=UTC)
    assert format_fact_display(
        Fact(
            id="prometheus.gpu_memory",
            section="kubernetes",
            value=0.75,
            unit="ratio",
            n=None,
            source="prometheus",
            query="q",
            definition="d",
            read_at=end,
            status=FactStatus.OK,
        )
    ) == ("75.0%", True)
    assert format_fact_display(
        Fact(
            id="prometheus.db_mem",
            section="kubernetes",
            value=1024 * 1024,
            unit="bytes",
            n=None,
            source="prometheus",
            query="q",
            definition="d",
            read_at=end,
            status=FactStatus.OK,
        )
    ) == ("1.0\u00a0MiB", True)
    assert format_fact_display(
        Fact(
            id="prometheus.gateway_spend",
            section="spend",
            value=4.5,
            unit="USD",
            n=None,
            source="prometheus",
            query="q",
            definition="d",
            read_at=end,
            status=FactStatus.OK,
        )
    ) == ("$4.50", True)
    assert format_fact_display(
        Fact(
            id="prometheus.dns_latency_p95",
            section="kubernetes",
            value=125.0,
            unit="s",
            n=None,
            source="prometheus",
            query="q",
            definition="d",
            read_at=end,
            status=FactStatus.OK,
        )
    ) == ("2m\u00a005s", True)
    assert format_fact_display(
        Fact(
            id="git.net_change",
            section="changes",
            value={
                "all": {"files": 2, "added": 10, "deleted": 3},
                "generated": {"files": 1, "added": 5, "deleted": 0},
            },
            unit="lines",
            n=2,
            source="git",
            query="q",
            definition="d",
            read_at=end,
            status=FactStatus.OK,
        )
    ) == ("+10 / \u22123 (2 files), 1 generated", False)
    assert format_fact_display(
        Fact(
            id="custom.map",
            section="activity",
            value={"a": 1, "b": 2, "c": 3, "d": 4, "e": {"x": 5}},
            unit="items",
            n=5,
            source="git",
            query="q",
            definition="d",
            read_at=end,
            status=FactStatus.OK,
        )
    )[0].endswith("(+1 more)")

    w = _make_window("2026-W46", datetime(2026, 11, 9, 0, 0, tzinfo=UTC))
    fallback_fact = Fact(
        id="github_runs.main_push_runs",
        section="activity",
        value={"success": 4, "failure": 1, "cancelled": 0},
        unit="runs",
        n=5,
        source="github_runs",
        query="q",
        definition="d",
        read_at=end,
        status=FactStatus.OK,
    )
    fallback_data = ReviewData(
        repo="example/project",
        window=w,
        facts=[
            fallback_fact,
            Fact(
                id="git.release_tags",
                section="changes",
                value=[{"tag": "v0.9.0", "created": "2026-11-10T00:00:00Z"}],
                unit="tags",
                n=1,
                source="git",
                query="q",
                definition="d",
                read_at=end,
                status=FactStatus.OK,
            ),
            Fact(
                id="listing.pulls_work",
                section="activity",
                value=[
                    {
                        "number": 99,
                        "title": "Add dashboard charts",
                        "labels": ["type/feature"],
                        "milestone": "Q4",
                    }
                ],
                unit="pull requests",
                n=1,
                source="listing",
                query="q",
                definition="d",
                read_at=end,
                status=FactStatus.OK,
            ),
        ],
    )
    ci_ctx, ci_charts = build_ci_cd_context(fallback_data, {f.id: f for f in fallback_data.facts})
    assert ci_ctx["has_data"] is True
    assert ci_ctx["total_runs"] == 5
    assert ci_charts[0]["id"] == "chart-ci-status"

    err_data = ReviewData(
        repo="example/project",
        window=w,
        facts=[],
        ci_cd=CiCdReview(status=FactStatus.ERROR, reason="Actions unavailable"),
    )
    err_ctx, err_charts = build_ci_cd_context(err_data, {})
    assert err_ctx["has_data"] is False
    assert err_charts == []

    rendered = render_review_page(fallback_data)
    assert "v0.9.0" in rendered
    assert "Add dashboard charts" in rendered
    assert "type/feature" in rendered


def test_collect_ci_cd_slices_high_volume_repos_past_page_cap() -> None:
    """High-volume repos past the 10-page cap split into window/baseline slices and disclose sampling."""
    from urllib.parse import parse_qs, urlparse

    from devops_cli.github.error_classifier import listing_past_page_cap

    start = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    window = _make_window("2026-W50", start)
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    seen_ranges: list[str] = []

    class _HighVolumeSession:
        def pages(self, path: str, *, max_pages: int | None = None) -> Any:
            created = parse_qs(urlparse(path).query)["created"][0]
            seen_ranges.append(created)
            low_str, high_str = created.split("..")
            low = datetime.fromisoformat(low_str.replace("Z", "+00:00"))
            high = datetime.fromisoformat(high_str.replace("Z", "+00:00"))
            span_days = (high - low).total_seconds() / 86400.0
            if span_days > 10.0:
                yield {"total_count": 2500, "workflow_runs": [{"id": 1}]}
                raise listing_past_page_cap(path=path, max_pages=max_pages or 10)

            mid = low + (high - low) / 2
            day_stamp = mid.strftime("%Y-%m-%dT%H:%M:%SZ")
            end_stamp = (mid + timedelta(seconds=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
            # Simulate a high-volume slice (> 200 runs) with 3 pages; collector stops cleanly at cap.
            for page_idx in range(3):
                if page_idx >= (max_pages or 10):
                    raise listing_past_page_cap(path=path, max_pages=max_pages or 10)
                run_id = int(mid.timestamp()) + page_idx
                yield {
                    "total_count": 1400,
                    "workflow_runs": [
                        {
                            "id": run_id,
                            "name": "CI Quality Gate",
                            "conclusion": "success",
                            "created_at": day_stamp,
                            "run_started_at": day_stamp,
                            "updated_at": end_stamp,
                        }
                    ]
                    * 100,
                }

    reads = Reads()
    res = collect_ci_cd(_HighVolumeSession(), "example/busy-repo", window, reads, now=now)

    assert res.status is FactStatus.OK
    assert res.total_runs == 14  # 7 daily slices * 2 capped pages (deduplicated by run_id)
    assert res.hist_total_runs == 14  # 7 baseline slices * 2 capped pages
    assert len(res.daily) == 7
    assert res.success_rate == 1.0
    assert res.avg_duration_s == 90.0
    assert res.hist_success_rate == 1.0
    assert "sampled" in res.reason.lower()
    # Initial probe + 7 window slices + 7 baseline slices = 15 ranges.
    assert len(seen_ranges) == 15

    # Presentation surfaces the sampling note alongside the historical comparison count.
    review_data = ReviewData(repo="example/busy-repo", window=window, facts=[], ci_cd=res)
    ci_ctx, _charts = build_ci_cd_context(review_data, {})
    assert ci_ctx["has_data"] is True
    assert "sampled" in ci_ctx["source_note"].lower()


def test_collect_ci_cd_recovers_when_initial_listing_raises_page_cap_without_total_count() -> None:
    """When a listing omits total_count and raises listing_past_page_cap, slicing recovers cleanly."""
    from urllib.parse import parse_qs, urlparse

    from devops_cli.github.error_classifier import listing_past_page_cap

    start = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    window = _make_window("2026-W50", start)
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)

    class _NoCountOverflowSession:
        def pages(self, path: str, *, max_pages: int | None = None) -> Any:
            created = parse_qs(urlparse(path).query)["created"][0]
            low_str, high_str = created.split("..")
            low = datetime.fromisoformat(low_str.replace("Z", "+00:00"))
            high = datetime.fromisoformat(high_str.replace("Z", "+00:00"))
            if (high - low).total_seconds() > 10 * 86400:
                raise listing_past_page_cap(path=path, max_pages=max_pages or 10)
            mid = low + (high - low) / 2
            ts = mid.strftime("%Y-%m-%dT%H:%M:%SZ")
            end_ts = (mid + timedelta(seconds=60)).strftime("%Y-%m-%dT%H:%M:%SZ")
            yield {
                "workflow_runs": [
                    {
                        "id": int(mid.timestamp()),
                        "name": "PR Checks",
                        "conclusion": "success",
                        "created_at": ts,
                        "run_started_at": ts,
                        "updated_at": end_ts,
                    }
                ]
            }

    res = collect_ci_cd(_NoCountOverflowSession(), "example/medium-repo", window, Reads(), now=now)
    assert res.status is FactStatus.OK
    assert res.total_runs == 7
    assert res.hist_total_runs == 7
    assert res.reason == ""


def test_human_date_formatters_cover_dates_timestamps_and_ranges() -> None:
    """Human date formatters handle ISO strings, datetimes, single-day ranges, and invalid inputs."""
    from devops_cli.roadmap.project_review.presentation import (
        format_date_human,
        format_date_range_human,
        format_datetime_human,
        format_short_day,
    )

    d1 = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    d2 = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
    assert format_date_human(d1) == "Dec 7, 2026"
    assert format_date_human("2026-12-07T15:30:00Z") == "Dec 7, 2026"
    assert format_date_human("") == "-"
    assert format_date_human("not-a-date") == "not-a-date"
    assert format_short_day("2026-12-07") == "Dec 7"
    assert format_short_day(None) == "-"
    assert format_datetime_human("2026-12-13T23:59:00Z") == "Dec 13, 2026, 23:59 UTC"
    assert format_datetime_human(None) == "-"
    assert format_date_range_human(d1, d2) == "Dec 7 – Dec 14, 2026 (UTC)"
    assert format_date_range_human("2026-12-07", "2026-12-07") == "Dec 7, 2026 (UTC)"
    assert format_date_range_human("2026-12-28", "2027-01-04") == "Dec 28, 2026 – Jan 4, 2027 (UTC)"
    assert format_date_range_human(None, None) == "-"


def test_codebase_ticket_mix_alerts_and_sre_incident_summaries_render_without_window_repetition() -> (
    None
):
    """Codebase charts, ticket tallies, alert charts, and incident summaries avoid raw lists and ID repetition."""
    from devops_cli.roadmap.project_review.data import (
        IncidentImpact,
        IncidentSection,
        IncidentTimelineEntry,
        NarrativeParagraph,
        ReviewNarrative,
    )
    from devops_cli.roadmap.project_review.presentation import build_alerts_context

    start = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    window = _make_window("2026-W50", start)
    end = window.end

    facts = [
        Fact(
            id="git.commits",
            section="changes",
            value=42,
            unit="commits",
            n=42,
            source="git",
            query="git log",
            definition="Commits.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="git.commit_types",
            section="changes",
            value={"feat": 18, "fix": 14, "chore": 10},
            unit="commits",
            n=42,
            source="git",
            query="git log",
            definition="Commit types.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="git.net_change",
            section="changes",
            value={
                "all": {"files": 20, "added": 500, "deleted": 120},
                "generated": {"files": 2, "added": 100, "deleted": 20},
            },
            unit="lines",
            n=20,
            source="git",
            query="git diff",
            definition="Net change.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="git.churn",
            section="changes",
            value={
                "all": {"files": 25, "added": 900, "deleted": 250},
                "generated": {"files": 2, "added": 100, "deleted": 20},
                "by_role": {
                    "Human": {"commits": 20, "files": 15, "added": 500, "deleted": 140},
                    "devops-cli-service[bot]": {
                        "commits": 12,
                        "files": 8,
                        "added": 220,
                        "deleted": 60,
                    },
                    "renovate[bot]": {"commits": 10, "files": 4, "added": 80, "deleted": 30},
                    "Generated": {"commits": 2, "files": 2, "added": 100, "deleted": 20},
                },
            },
            unit="lines",
            n=42,
            source="git",
            query="git log",
            definition="Total code churn.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="git.hotspots",
            section="changes",
            value=[
                {"path": "src/app.py", "commits": 9},
                {"path": "web/src/main.ts", "commits": 6},
            ],
            unit="commits",
            n=15,
            source="git",
            query="git log",
            definition="Hotspots.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="openspec.deltas",
            section="changes",
            value={"added": 4, "modified": 2, "removed": 0},
            unit="requirements",
            n=6,
            source="openspec",
            query="openspec",
            definition="OpenSpec deltas.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="git.releases",
            section="changes",
            value={"minor": 1, "patch": 3},
            unit="releases",
            n=4,
            source="git",
            query="git tag",
            definition="Release bumps.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="github.release_list",
            section="activity",
            value=[
                {
                    "tag_name": "v2.1.0",
                    "name": "v2.1.0",
                    "published_at": "2026-12-13T10:00:00Z",
                    "prerelease": False,
                },
                {
                    "tag_name": "v2.0.1",
                    "name": "v2.0.1",
                    "published_at": "2026-12-08T09:00:00Z",
                    "prerelease": False,
                },
            ],
            unit="releases",
            n=2,
            source="github",
            query="releases",
            definition="Releases.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="listing.work_by_label",
            section="activity",
            value=[
                {
                    "label": "type/feat",
                    "family": "type",
                    "issues_opened": 3,
                    "issues_closed": 6,
                    "pulls_merged": 5,
                    "total": 14,
                },
                {
                    "label": "priority/p1",
                    "family": "priority",
                    "issues_opened": 2,
                    "issues_closed": 4,
                    "pulls_merged": 3,
                    "total": 9,
                },
                {
                    "label": "scope/roadmap",
                    "family": "scope",
                    "issues_opened": 1,
                    "issues_closed": 5,
                    "pulls_merged": 4,
                    "total": 10,
                },
                {
                    "label": "effort/small",
                    "family": "effort",
                    "issues_opened": 0,
                    "issues_closed": 3,
                    "pulls_merged": 2,
                    "total": 5,
                },
            ],
            unit="items",
            n=38,
            source="listing",
            query="issues",
            definition="Work by label.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="prometheus.alerts_firing_hours",
            section="alerts",
            value=[
                {"labels": {"alertname": "KubePodCrashLooping"}, "value": 12.5},
                {"labels": {"alertname": "HighLatency"}, "value": 3.0},
            ],
            unit="hours",
            n=2,
            source="prometheus",
            query="ALERTS",
            definition="Firing alerts.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="prometheus.alert_rules",
            section="alerts",
            value=[
                {"labels": {"rule_group": "/etc/rules;kubernetes-apps"}, "value": 18},
                {"labels": {"rule_group": "/etc/rules;node-exporter"}, "value": 12},
            ],
            unit="rules",
            n=2,
            source="prometheus",
            query="prometheus_rule_group_rules",
            definition="Alert rules.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="prometheus.oom_kills_devops",
            section="service",
            value=[
                {
                    "labels": {"container": "init", "namespace": "devops", "reason": "Completed"},
                    "value": 1038.0,
                },
                {
                    "labels": {"container": "worker", "namespace": "devops", "reason": "OOMKilled"},
                    "value": 6.0,
                },
            ],
            unit="containers",
            n=2,
            source="prometheus",
            query="kube_pod_container_status_terminated_reason",
            definition="Terminated containers in devops.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="prometheus.requests_over_allocatable",
            section="service",
            value=[
                {"labels": {"resource": "memory"}, "value": 0.41},
                {"labels": {"resource": "cpu"}, "value": 0.39},
            ],
            unit="ratio",
            n=2,
            source="prometheus",
            query="requests_over_allocatable",
            definition="Requests over allocatable.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="lizard.complexity",
            section="changes",
            value=[
                {
                    "path": "src/app.py",
                    "base": {"functions": 4, "ccn_max": 3, "ccn_sum": 8},
                    "head": {"functions": 5, "ccn_max": 6, "ccn_sum": 14},
                }
            ],
            unit="ccn",
            n=1,
            source="lizard",
            query="lizard",
            definition="Cyclomatic complexity.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="prometheus.database_memory",
            section="kubernetes",
            value=[{"labels": {"namespace": "llm", "pod": "qdrant-0"}, "value": 2 * 1024**3}],
            unit="bytes",
            n=1,
            source="prometheus",
            query="container_memory_working_set_bytes",
            definition="Database memory.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="prometheus.spend_by_row",
            section="spend",
            value=[{"labels": {"row": "refine"}, "value": 12.5}],
            unit="USD",
            n=1,
            source="prometheus",
            query="spend_by_row",
            definition="Spend by row.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="prometheus.gpu_memory",
            section="kubernetes",
            value=[
                {"labels": {"gpu": "0", "modelName": "RTX 3090"}, "value": 0.72},
                {"labels": {"namespace": "llm", "pod": "db-0", "container": "pg"}, "value": 0.65},
                {"labels": {"sync_status": "Synced", "health_status": "Healthy"}, "value": 12.0},
                {"labels": {"row": "refine", "outcome": "ok"}, "value": 40.0},
            ],
            unit="ratio",
            n=4,
            source="prometheus",
            query="gpu_memory",
            definition="Cluster resource labels.",
            read_at=end,
            status=FactStatus.OK,
        ),
    ]

    alerts_ctx, alerts_charts = build_alerts_context({f.id: f for f in facts})
    assert alerts_ctx["has_data"] is True
    assert alerts_ctx["total_rules"] == 30
    assert {c["id"] for c in alerts_charts} == {
        "chart-alerts-firing",
        "chart-alerts-rules-by-group",
    }

    incident = IncidentSection(
        summary=(
            "Incident detected in 2026-W50: api/latency used 57.9% of error budget (>= 50%); "
            "roadmap-service/stage used 352.2% of error budget; "
            "Alert RoadmapServiceGitHubThrottled fired for 600 min (>= 30 min); "
            "Alert RoadmapServiceGitHubThrottled fired for 300 min (>= 30 min)"
        ),
        triggers=[
            "api/latency used 57.9% of error budget (>= 50%)",
            "roadmap-service/stage used 352.2% of error budget",
            "Alert RoadmapServiceGitHubThrottled fired for 600 min (>= 30 min)",
            "Alert RoadmapServiceGitHubThrottled fired for 300 min (>= 30 min)",
        ],
        root_cause="api/latency used 57.9% of error budget (>= 50%)",
        impact=IncidentImpact(slo="api/latency"),
        timeline=[
            IncidentTimelineEntry(
                time_utc="2026-12-13T18:05:00Z",
                source="alert",
                event="HighLatency fired",
            ),
            IncidentTimelineEntry(
                time_utc="2026-12-13T18:06:00Z",
                source="error_log",
                event="timeout waiting for upstream",
            ),
        ],
    )
    review_data = ReviewData(
        repo="example/project",
        window=window,
        facts=facts,
        sre=SreReview(
            slos=[_sample_slo("api/latency", 0.99, 0.5, 1.5, "at risk")], incident=incident
        ),
        narrative=ReviewNarrative(
            result="fallback",
            paragraphs=[
                NarrativeParagraph(
                    kind="functional_change",
                    text="Window 2026-W50 recorded 0 functional change entries.",
                    source="fallback",
                ),
                NarrativeParagraph(
                    kind="lead",
                    text="Window 2026-W50 facts: git.commits=42.",
                    source="fallback",
                ),
                NarrativeParagraph(
                    kind="incident",
                    text=(
                        "Incident triggered: Incident detected in 2026-W50: "
                        "api/latency used 57.9% of error budget (>= 50%)"
                    ),
                    source="fallback",
                ),
            ],
        ),
        collection=Collection(reads={"git": 1}, seconds=0.2),
    )

    from html.parser import HTMLParser

    class _VisibleTextExtractor(HTMLParser):
        def __init__(self) -> None:
            super().__init__()
            self._in_script = False
            self.parts: list[str] = []

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            if tag.lower() == "script":
                self._in_script = True

        def handle_endtag(self, tag: str) -> None:
            if tag.lower() == "script":
                self._in_script = False

        def handle_data(self, data: str) -> None:
            if not self._in_script:
                self.parts.append(data)

    html_text = render_review_page(review_data)
    extractor = _VisibleTextExtractor()
    extractor.feed(html_text)
    visible_text = "".join(extractor.parts)
    # Window ID appears only in <title>, breadcrumb, and <h1> (never repeated across body text).
    assert len(re.findall(r"2026-W50", visible_text)) == 3
    assert "Dec 7 – Dec 14, 2026 (UTC)" in visible_text
    assert "Dec 13, 2026, 18:05 UTC" in visible_text
    assert "Dec 8, 2026 – Dec 13, 2026" in visible_text
    assert "KubePodCrashLooping" in visible_text
    assert "small: 5" in visible_text
    # Prometheus vector facts use their `labels` values instead of placeholder "item".
    assert "devops/init · Completed" in visible_text
    assert "devops/worker · OOMKilled" in visible_text
    assert "memory" in visible_text
    assert "cpu" in visible_text
    assert "GPU 0 · RTX 3090" in visible_text
    assert "llm/db-0 (pg)" in visible_text
    assert "Synced / Healthy" in visible_text
    assert "refine · ok" in visible_text
    assert "2.0\u00a0GiB" in visible_text
    assert "$12.50" in visible_text
    assert "<td>item</td>" not in html_text
    # Raw semicolon alert/budget prose wall is replaced by concise summary + threshold charts.
    assert "fired for 600 min (>= 30 min)" not in visible_text
    assert "0 functional change entries" not in visible_text
    assert "2 SLOs exceeded the 50% error-budget threshold" in visible_text
    assert "1 alert crossed the 30-minute threshold across 2 episodes" in visible_text

    payload_match = re.search(
        r'<script id="review-charts-data" type="application/json">(.*?)</script>',
        html_text,
        re.S,
    )
    assert payload_match is not None
    chart_specs = json.loads(payload_match.group(1))
    chart_ids = {spec["id"] for spec in chart_specs}
    assert all(spec.get("kind") not in {"doughnut", "pie"} for spec in chart_specs)
    releases_chart = next(spec for spec in chart_specs if spec["id"] == "chart-work-releases")
    assert releases_chart["kind"] == "horizontal-bar"
    assert releases_chart["valueTitle"] == "Releases"
    churn_chart = next(spec for spec in chart_specs if spec["id"] == "chart-codebase-churn")
    assert any("devops-cli-service[bot]" in lbl for lbl in churn_chart["labels"])
    assert any("renovate[bot]" in lbl for lbl in churn_chart["labels"])
    assert any("Human" in lbl for lbl in churn_chart["labels"])
    assert any("Generated" in lbl for lbl in churn_chart["labels"])
    assert {
        "chart-sre-incident-budgets",
        "chart-sre-incident-alerts",
        "chart-sre-budget",
        "chart-sre-timeline-sources",
        "chart-alerts-firing",
        "chart-alerts-rules-by-group",
        "chart-work-commit-types",
        "chart-codebase-churn",
        "chart-codebase-hotspots",
        "chart-codebase-openspec",
        "chart-work-releases",
        "chart-tickets-by-type",
        "chart-tickets-by-priority",
        "chart-tickets-by-scope",
        "chart-work-by-label",
    } <= chart_ids


def _service_wide_fact(fact_id: str, section: str, value: Any) -> Fact:
    end = datetime(2026, 12, 14, tzinfo=UTC)
    return Fact(
        id=fact_id,
        section=section,
        value=value,
        unit="USD",
        n=1,
        source="prometheus",
        query="q",
        definition="d",
        read_at=end,
        status=FactStatus.OK,
    )


def test_the_summaries_name_the_spend_and_the_tool_calls_of_all_repositories() -> None:
    """The CLI spend, the Job spend and the tool calls have no repo label, so each summary that
    names them says that they are of all repositories (#10855)."""
    from devops_cli.roadmap.project_review.summaries import build_section_summary

    data = ReviewData(
        repo="example/project",
        window=_make_window("2026-W50", datetime(2026, 12, 7, tzinfo=UTC)),
        facts=[],
    )
    spend = build_section_summary(
        "spend",
        "Spend",
        [
            _service_wide_fact("prometheus.gateway_spend", "spend", 2.0),
            _service_wide_fact("prometheus.cli_spend", "spend", 5.0),
        ],
        data,
    )
    jobs = build_section_summary(
        "agentic_jobs",
        "Agentic jobs",
        [
            _service_wide_fact(
                "prometheus.tool_calls",
                "agentic_jobs",
                [{"labels": {"row": "implement", "outcome": "ok"}, "value": 10}],
            ),
            _service_wide_fact(
                "prometheus.spend_by_row",
                "agentic_jobs",
                [{"labels": {"row": "implement"}, "value": 3}],
            ),
        ],
        data,
    )

    assert "CLI spend of all repositories of $5.00" in spend
    assert "$2.00" in spend
    assert jobs.count("of all repositories") == 2
    assert human_label("prometheus.cli_spend") == "CLI model spend (all repositories)"
