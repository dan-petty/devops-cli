"""`devops roadmap eval grades` lists the job `code_review` (#5170)."""

from __future__ import annotations

from devops_cli.models.prometheus import PrometheusQueryResult
from devops_cli.roadmap.job_grade_report import (
    GradeQueryKind,
    GradeWindow,
    build_grade_report,
    plan_grade_queries,
    render_grade_report,
)
from devops_cli.roadmap.job_result import RoadmapJob
from tests.support.roadmap_job_grades import LOKI_URL


def _vector(metric: dict[str, str]) -> PrometheusQueryResult:
    return PrometheusQueryResult.model_validate(
        {
            "status": "success",
            "data": {"resultType": "vector", "result": [{"metric": metric, "value": [0, "1"]}]},
        }
    )


def test_the_grade_report_lists_one_code_review_session() -> None:
    answers: dict[str, PrometheusQueryResult] = {}
    for query in plan_grade_queries(GradeWindow.D7):
        answers[query.key] = PrometheusQueryResult.model_validate(
            {"status": "success", "data": {"resultType": "vector", "result": []}}
        )
        if query.window is not GradeWindow.D7:
            continue
        if query.kind is GradeQueryKind.COUNTS:
            answers[query.key] = _vector(
                {
                    "roadmap_job": RoadmapJob.CODE_REVIEW.value,
                    "repo": "none",
                    "version": "0.1.0",
                    "success": "true",
                    "infra": "false",
                }
            )
        elif query.kind is GradeQueryKind.FIRST_PASSES:
            answers[query.key] = _vector(
                {
                    "roadmap_job": RoadmapJob.CODE_REVIEW.value,
                    "repo": "none",
                    "chunk_retries": "0",
                    "fallbacks": "0",
                }
            )

    report = build_grade_report(GradeWindow.D7, None, LOKI_URL, answers)

    rows = [row for row in report.workflows if row.job == "code_review"]
    assert (len(rows), "code_review" in render_grade_report(report)) == (1, True)
