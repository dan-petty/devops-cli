"""History-based limits, efficiency targets, and cold-start fallback for `job_grade_report` (#5174)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest

from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.job_grade import JobGrade
from devops_cli.roadmap.job_grade_report import (
    GradeSignal,
    GradeWindow,
    grade_report,
    render_grade_report,
)
from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
from devops_cli.server.json_logs import JsonLogFormatter
from tests.support.fakes.http import WebFake
from tests.support.fakes.loki import LokiFake
from tests.support.roadmap_job_grades import LOKI_URL, SERVICE_STREAM

PROMETHEUS_URL = "http://prometheus.example.invalid:9090"
REPO = "example/app"
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


def _seed_stage_logs(
    caplog: pytest.LogCaptureFixture,
    *,
    successes: int,
    failures: int,
    tokens_per_success: int = 1000,
) -> LokiFake:
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for idx in range(successes):
            log_job_result(
                RoadmapJob.STAGE,
                REPO,
                1000 + idx,
                "staged",
                counts={"plan_calls": 1, "tokens": tokens_per_success, "seconds": 20},
            )
        for idx in range(failures):
            log_job_result(
                RoadmapJob.STAGE,
                REPO,
                2000 + idx,
                "failed",
                failure=FailureClass.PLAN_DEFECT,
                counts={"plan_calls": 2, "tokens": 0, "seconds": 10},
            )
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith("roadmap job result:"):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    return loki


def _prom_vector(samples: list[tuple[str, float]]) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "status": "success",
            "data": {
                "resultType": "vector",
                "result": [
                    {
                        "metric": {
                            "__name__": name,
                            "roadmap_job": "stage",
                            "repo": REPO,
                        },
                        "value": [1700000000, str(val)],
                    }
                    for name, val in samples
                ],
            },
        },
    )


def _serve_loki_and_prometheus(
    web: WebFake, loki: LokiFake, prom_samples: list[tuple[str, float]]
) -> list[str]:
    seen_prom: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path == "/api/v1/query":
            seen_prom.append(request.url.params.get("query", ""))
            return _prom_vector(prom_samples)
        return loki._answer(request)

    web.serve(handler)
    return seen_prom


def test_grade_report_shows_under_own_normal_and_keeps_owner_floor_grade(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """7-day ratio 0.825 (33/40) on 0.95 baseline emits `under its own normal` and keeps grade 80."""
    loki = _seed_stage_logs(caplog, successes=33, failures=7)
    seen_prom = _serve_loki_and_prometheus(
        web,
        loki,
        [
            ("devops_cli:job_baseline_ready:bool", 1.0),
            ("devops_cli:job_success_ratio:ratio28d", 0.95),
            ("devops_cli:job_success_pchart_lower:ratio7d", 0.8466),
            ("devops_cli:job_under_normal:bool7d", 1.0),
        ],
    )

    report = grade_report(
        GradeWindow.D7,
        RepoRef(REPO),
        LOKI_URL,
        now=NOW,
        prometheus_url=PROMETHEUS_URL,
    )
    row = next(r for r in report.workflows if (r.job, r.repo) == ("stage", REPO))
    rendered = render_grade_report(report)

    assert len(seen_prom) == 1
    assert row.measure.grade == JobGrade.ACCEPTABLE
    assert GradeSignal.UNDER_NORMAL in row.signals
    assert "under its own normal" in rendered


def test_grade_report_shows_efficiency_signal_when_7d_median_exceeds_28d_p90(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """7d median tokens 1200 > 28d p90 1000 emits efficiency signal with unchanged grade."""
    loki = _seed_stage_logs(caplog, successes=38, failures=2, tokens_per_success=1200)
    _serve_loki_and_prometheus(
        web,
        loki,
        [
            ("devops_cli:job_baseline_ready:bool", 1.0),
            ("devops_cli:job_success_ratio:ratio28d", 0.95),
            ("devops_cli:job_success_pchart_lower:ratio7d", 0.8466),
            ("devops_cli:job_under_normal:bool7d", 0.0),
            ("devops_cli:job_tokens_per_success:p90_28d", 1000.0),
            ("devops_cli:job_tokens_per_success:median7d", 1200.0),
            ("devops_cli:job_tokens_efficiency_signal:bool7d", 1.0),
        ],
    )

    report = grade_report(
        GradeWindow.D7,
        RepoRef(REPO),
        LOKI_URL,
        now=NOW,
        prometheus_url=PROMETHEUS_URL,
    )
    row = next(r for r in report.workflows if (r.job, r.repo) == ("stage", REPO))
    rendered = render_grade_report(report)

    assert row.measure.grade == JobGrade.WELL
    assert GradeSignal.UNDER_NORMAL not in row.signals
    assert GradeSignal.EFFICIENCY in row.signals
    assert "efficiency" in rendered.casefold()
    assert "tokens" in rendered.casefold()


@pytest.mark.parametrize("case", ["under_28d", "under_100_attempts"])
def test_grade_report_cold_start_uses_fixed_25_percent_and_no_under_normal(
    web: WebFake, caplog: pytest.LogCaptureFixture, case: str
) -> None:
    """Cold start (`ready=0`) suppresses `under its own normal` and uses fixed +25% threshold."""
    loki = _seed_stage_logs(caplog, successes=33, failures=7, tokens_per_success=1200)
    _serve_loki_and_prometheus(
        web,
        loki,
        [
            ("devops_cli:job_baseline_ready:bool", 0.0),
            ("devops_cli:job_success_ratio:ratio28d", 0.95),
            ("devops_cli:job_tokens_per_success:median28d", 1000.0),
            ("devops_cli:job_tokens_per_success:p90_28d", 1000.0),
            ("devops_cli:job_tokens_per_success:median7d", 1200.0),
        ],
    )

    report = grade_report(
        GradeWindow.D7,
        RepoRef(REPO),
        LOKI_URL,
        now=NOW,
        prometheus_url=PROMETHEUS_URL,
    )
    row = next(r for r in report.workflows if (r.job, r.repo) == ("stage", REPO))
    rendered = render_grade_report(report)

    assert row.measure.grade == JobGrade.ACCEPTABLE
    assert GradeSignal.UNDER_NORMAL not in row.signals
    assert GradeSignal.EFFICIENCY not in row.signals
    assert "under its own normal" not in rendered


def test_grade_report_cold_start_ignores_a_mean_far_above_the_median(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A few large attempts raise the 7-day mean 10 times and give no `efficiency` (#11401)."""
    loki = _seed_stage_logs(caplog, successes=38, failures=2, tokens_per_success=10_000)
    _serve_loki_and_prometheus(
        web,
        loki,
        [
            ("devops_cli:job_baseline_ready:bool", 0.0),
            ("devops_cli:job_tokens_per_success:median7d", 1000.0),
            ("devops_cli:job_tokens_per_success:median28d", 1000.0),
        ],
    )

    report = grade_report(
        GradeWindow.D7, RepoRef(REPO), LOKI_URL, now=NOW, prometheus_url=PROMETHEUS_URL
    )
    row = next(r for r in report.workflows if (r.job, r.repo) == ("stage", REPO))

    assert row.efficiency is not None
    assert row.efficiency.tokens_per_success == 10_000
    assert GradeSignal.EFFICIENCY not in row.signals


def test_grade_report_cold_start_triggers_at_25_percent_rise(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """Cold start (`ready=0`) triggers `efficiency` when the 7-day median is 25% above the 28-day
    median (#5174, #11401)."""
    loki_high = _seed_stage_logs(caplog, successes=38, failures=2, tokens_per_success=1000)
    _serve_loki_and_prometheus(
        web,
        loki_high,
        [
            ("devops_cli:job_baseline_ready:bool", 0.0),
            ("devops_cli:job_tokens_per_success:median7d", 1250.0),
            ("devops_cli:job_tokens_per_success:median28d", 1000.0),
        ],
    )
    high_report = grade_report(
        GradeWindow.D7,
        RepoRef(REPO),
        LOKI_URL,
        now=NOW,
        prometheus_url=PROMETHEUS_URL,
    )
    high_row = next(r for r in high_report.workflows if (r.job, r.repo) == ("stage", REPO))
    assert GradeSignal.EFFICIENCY in high_row.signals
    assert GradeSignal.UNDER_NORMAL not in high_row.signals
    assert "25% or more" in render_grade_report(high_report)


def test_dry_run_plans_include_prometheus_when_configured(
    cli: Callable[..., Any],
) -> None:
    """`dry_run_grade_check` and `eval grades --dry-run` plan Prometheus queries when set (#5174)."""
    from devops_cli.roadmap.job_grade_report import HistoryBaseline
    from devops_cli.roadmap.steps.grade_check import (
        DailyGradeSnapshot,
        GradeCheckMarker,
        WorkflowGradeHistory,
        _render_body,
        classes_digest,
        dry_run_grade_check,
        grade_issue_key,
        parse_grade_marker,
    )

    dry = dry_run_grade_check(REPO, loki_url=LOKI_URL, prometheus_url=PROMETHEUS_URL)
    assert any("/api/v1/query" in req.target for req in dry.requests)

    hist = WorkflowGradeHistory(
        job="stage",
        repo=REPO,
        snapshots=(
            DailyGradeSnapshot(
                day=NOW,
                attempts=40,
                successes=33,
                first_pass=30,
                ratio=0.825,
                lower=0.68,
                upper=0.91,
            ),
        ),
        tokens_per_success=1200.0,
        seconds_per_success=25.0,
        baseline=HistoryBaseline(
            ready=True,
            baseline_ratio_28d=0.95,
            pchart_lower_7d=0.8466,
            under_normal=True,
            tokens_median_7d=1200.0,
            tokens_p90_28d=1000.0,
            tokens_signal=True,
        ),
    )
    marker = GradeCheckMarker(
        job="stage",
        repo=REPO,
        key_hash=grade_issue_key(REPO, "stage"),
        grade="80",
        classes_hash=classes_digest(()),
        trigger="tokens",
    )
    body = _render_body(hist, JobGrade.ACCEPTABLE, marker)
    assert "### Signals" in body
    assert "under its own normal" in body
    assert parse_grade_marker(body) is not None

    res = cli(
        "roadmap",
        "eval",
        "grades",
        "--repo",
        REPO,
        "--loki-url",
        LOKI_URL,
        "--prometheus-url",
        PROMETHEUS_URL,
        "--dry-run",
    )
    assert res.exit_code == 0, res.output
    assert "/api/v1/query" in res.output
