"""The efficiency rows of the self-improvement section hold only a job whose grade is a number of
`_EFFICIENCY_MIN_GRADE` or more (#12269)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from devops_cli.github.repo_ref import RepoRef
from devops_cli.models.prometheus import PrometheusQueryResult
from devops_cli.roadmap.job_grade import GradeMeasure, GradeWindow, JobGrade, grade_policy
from devops_cli.roadmap.job_grade_report import GradeReport, WorkflowGrade
from devops_cli.roadmap.project_review import self_improvement
from devops_cli.roadmap.project_review.data import ReviewWindow, WindowKind
from devops_cli.roadmap.project_review.readers import Reads

START = datetime(2026, 12, 7, tzinfo=UTC)
END = datetime(2026, 12, 14, tzinfo=UTC)
WINDOW = ReviewWindow(
    kind=WindowKind.WEEK,
    id="2026-W50",
    base_sha="a" * 40,
    head_sha="b" * 40,
    start=START,
    end=END,
    previous_id=None,
)
REPO = "dan-petty/devops-cli"
LOKI_URL = "https://loki.example.com"
SECONDS = "604800s"


def _measure(grade: JobGrade) -> GradeMeasure:
    return GradeMeasure(
        attempts=100,
        successes=60,
        first_pass=None,
        ratio=0.6,
        lower=0.5,
        upper=0.7,
        point_grade=grade,
        grade=grade,
        range_low=grade,
        range_high=grade,
    )


def _workflow(job: str, grade: JobGrade) -> WorkflowGrade:
    return WorkflowGrade(
        job=job,
        repo=REPO,
        measure=_measure(grade),
        all_attempts=100,
        all_ratio=0.6,
        infra_attempts=0,
        infra_share=0.0,
        first_pass_ratio=None,
        top_classes=[],
        action=grade_policy(grade).action,
        efficiency=None,
        versions=[],
        trend=[],
        signals=[],
    )


def _collect(
    monkeypatch: pytest.MonkeyPatch, workflows: list[WorkflowGrade]
) -> tuple[list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    """The grade rows, the efficiency rows and the failure modes from a stubbed grade report."""
    report = GradeReport(
        window=GradeWindow.D7,
        repo=None,
        loki_url=LOKI_URL,
        workflows=workflows,
    )
    monkeypatch.setattr(self_improvement, "build_grade_report", lambda *_args, **_kwargs: report)

    def loki(queries: list[str], _url: str, _at: str) -> list[PrometheusQueryResult]:
        return [PrometheusQueryResult(status="success") for _ in queries]

    return self_improvement._collect_grade_rows(
        LOKI_URL, RepoRef(REPO), REPO, WINDOW, SECONDS, Reads(), loki
    )


def test_a_job_graded_below_60_has_no_efficiency_row(monkeypatch: pytest.MonkeyPatch) -> None:
    grade_rows, efficiency_rows, _ = _collect(
        monkeypatch, [_workflow("refine_judge", JobGrade.COIN_FLIP)]
    )

    assert [row["job"] for row in efficiency_rows] == []
    assert [row["job"] for row in grade_rows] == ["refine_judge"]


def test_a_job_graded_60_has_no_efficiency_row(monkeypatch: pytest.MonkeyPatch) -> None:
    _, efficiency_rows, _ = _collect(monkeypatch, [_workflow("intake", JobGrade.INEFFECTIVE)])

    assert [row["job"] for row in efficiency_rows] == []


def test_a_job_graded_too_few_has_no_efficiency_row(monkeypatch: pytest.MonkeyPatch) -> None:
    _, efficiency_rows, _ = _collect(monkeypatch, [_workflow("refine", JobGrade.TOO_FEW)])

    assert [row["job"] for row in efficiency_rows] == []


def test_jobs_graded_80_90_or_100_have_an_efficiency_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflows = [
        _workflow("intake", JobGrade.ACCEPTABLE),
        _workflow("stage", JobGrade.WELL),
        _workflow("implement", JobGrade.CHECK_MEASURE),
    ]

    grade_rows, efficiency_rows, _ = _collect(monkeypatch, workflows)

    assert [row["job"] for row in efficiency_rows] == ["intake", "stage", "implement"]
    assert [row["job"] for row in grade_rows] == ["intake", "stage", "implement"]
