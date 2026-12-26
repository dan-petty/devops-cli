"""The job grade report reads the result lines in Loki with metric queries (#5165).

The recorded replies of `tests/fixtures/roadmap/job_grades/replies.json` hold a hand count: the
expected rows below repeat that count, so the report equals it. The fake Loki of
`tests/support/fakes/loki.py` runs the queries on streams of the Service and of the Job pods, so a
test of the selector and of the parse of the two forms of a line reads the lines (#5556).
"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest
from syrupy.assertion import SnapshotAssertion

from devops_cli.exceptions import ServiceRequestError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.logql import query_loki_metrics
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.job_grade import EfficiencyWork, JobGrade, grade_policy, measure_grade
from devops_cli.roadmap.job_grade_report import (
    ClassCount,
    Efficiency,
    FailedCheckCount,
    GradeReport,
    GradeSignal,
    GradeWindow,
    VerdictRead,
    VersionGrade,
    WindowGrade,
    WorkflowGrade,
    build_grade_report,
    grade_report,
    plan_grade_queries,
    render_grade_report,
)
from devops_cli.roadmap.job_result import (
    LINE_PREFIX,
    WATCH_STOP,
    RoadmapJob,
    attempt_context,
    log_job_result,
)
from devops_cli.roadmap.pr_verdict import BotPull, PullKind, PullState, Verdict
from devops_cli.server.json_logs import JsonLogFormatter
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.loki import LokiFake
from tests.support.roadmap_job_grades import (
    AGENT_STREAM,
    ARGO_STEP_STREAM,
    GRADES_REPO,
    LOKI_URL,
    QUERY_PATH,
    RUNNER_STREAM,
    SERVICE_STREAM,
    STAGE_REPORT_STREAM,
    STAGE_STREAM,
    serve_grade_replies,
    written_records,
)


def _row(report: GradeReport, job: str, repo: str | None) -> WorkflowGrade:
    return next(row for row in report.workflows if (row.job, row.repo) == (job, repo))


def _no_trend() -> list[WindowGrade]:
    return [
        WindowGrade(
            window=window,
            measure=measure_grade(attempts=0, successes=0, first_pass=None),
            all_attempts=0,
            infra_share=None,
        )
        for window in (GradeWindow.H24, GradeWindow.H6)
    ]


def test_each_workflow_and_repository_gets_one_row(web: WebFake) -> None:
    """Each job gets a row for each repository with lines, in the order of the jobs, and a job
    with no line gets one row with no repository."""
    serve_grade_replies(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)

    assert [(row.job, row.repo) for row in report.workflows] == [
        ("stage", "example/app"),
        ("stage", "example/infra"),
        ("implement", "example/app"),
        ("refine", "example/app"),
        ("refine_judge", None),
        ("alternatives", None),
        ("intake", "example/app"),
        ("fix_checks", None),
        ("fix_conflict", None),
        ("retitle", None),
        ("review", None),
        ("jev", None),
        ("code_review", None),
        ("grade_check", None),
        ("infra_apply", None),
        ("infra_plan", None),
        ("docs_audit", None),
        ("pages_health", None),
        ("brain_daily", None),
    ]


def test_the_refine_row_equals_the_hand_count(web: WebFake) -> None:
    """22 successes of 25 attempts with no infrastructure cut, and 1 cut: p 0.88, the interval
    [0.70, 0.96], the point grade 80 in the range 70 to 90, and `too few`. The cut changes the
    infrastructure share and not p. 3 of 10 attempts in 24 h are cuts: the infrastructure
    signal."""
    serve_grade_replies(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)

    assert _row(report, "refine", "example/app") == WorkflowGrade(
        job="refine",
        repo="example/app",
        measure=measure_grade(attempts=25, successes=22, first_pass=22),
        all_attempts=26,
        all_ratio=0.8462,
        infra_attempts=1,
        infra_share=0.0385,
        first_pass_ratio=0.88,
        top_classes=[
            ClassCount(failure_class="none", attempts=2),
            ClassCount(failure_class="head_moved", attempts=1),
        ],
        action=grade_policy(JobGrade.TOO_FEW).action,
        efficiency=None,
        versions=[
            VersionGrade(
                version="0.120.0",
                measure=measure_grade(attempts=25, successes=22, first_pass=None),
                all_attempts=26,
                infra_attempts=1,
                infra_share=0.0385,
            )
        ],
        trend=[
            WindowGrade(
                window=GradeWindow.H24,
                measure=measure_grade(attempts=7, successes=6, first_pass=None),
                all_attempts=10,
                infra_share=0.3,
            ),
            WindowGrade(
                window=GradeWindow.H6,
                measure=measure_grade(attempts=0, successes=0, first_pass=None),
                all_attempts=0,
                infra_share=None,
            ),
        ],
        signals=[GradeSignal.INFRA],
    )


def test_the_intake_row_gets_a_grade_and_the_broken_signal(web: WebFake) -> None:
    """25 successes of 41 attempts give the grade 60. The top 3 classes are the largest, a tie
    in the order of the names. Only a version with 10 attempts or more gets a row. 5 attempts
    with no success in 6 h are the broken signal."""
    serve_grade_replies(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)

    assert _row(report, "intake", "example/app") == WorkflowGrade(
        job="intake",
        repo="example/app",
        measure=measure_grade(attempts=41, successes=25, first_pass=25),
        all_attempts=41,
        all_ratio=0.6098,
        infra_attempts=0,
        infra_share=0.0,
        first_pass_ratio=0.6098,
        top_classes=[
            ClassCount(failure_class="head_moved", attempts=12),
            ClassCount(failure_class="concurrency", attempts=2),
            ClassCount(failure_class="parser", attempts=1),
        ],
        action=grade_policy(JobGrade.INEFFECTIVE).action,
        efficiency=None,
        versions=[
            VersionGrade(
                version="0.118.0",
                measure=measure_grade(attempts=34, successes=20, first_pass=None),
                all_attempts=34,
                infra_attempts=0,
                infra_share=0.0,
            )
        ],
        trend=[
            WindowGrade(
                window=GradeWindow.H24,
                measure=measure_grade(attempts=0, successes=0, first_pass=None),
                all_attempts=0,
                infra_share=None,
            ),
            WindowGrade(
                window=GradeWindow.H6,
                measure=measure_grade(attempts=5, successes=0, first_pass=None),
                all_attempts=5,
                infra_share=0.0,
            ),
        ],
        signals=[GradeSignal.BROKEN],
    )
    assert _row(report, "intake", "example/app").measure.grade == JobGrade.INEFFECTIVE


def test_the_stage_row_counts_first_passes_and_efficiency(web: WebFake) -> None:
    """1 of the 2 staged items had no fix round. Tokens and seconds for each success are the
    sums of all attempts over the 2 successes."""
    serve_grade_replies(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)

    assert _row(report, "stage", "example/app") == WorkflowGrade(
        job="stage",
        repo="example/app",
        measure=measure_grade(attempts=3, successes=2, first_pass=1),
        all_attempts=3,
        all_ratio=0.6667,
        infra_attempts=0,
        infra_share=0.0,
        first_pass_ratio=0.3333,
        top_classes=[ClassCount(failure_class="plan_defect", attempts=1)],
        action=grade_policy(JobGrade.TOO_FEW).action,
        efficiency=Efficiency(
            tokens_p50=70000.0,
            tokens_p90=2100000.4,
            tokens_max=2400000.0,
            tokens_per_success=1250000.0,
            seconds_p50=600.0,
            seconds_p90=1500.0,
            seconds_max=1800.0,
            seconds_per_success=1350.0,
            work=EfficiencyWork.REPORT_ONLY,
        ),
        versions=[],
        trend=_no_trend(),
        signals=[],
    )


def test_ten_refine_lines_of_a_refused_key_in_six_hours_give_the_infra_signal(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A refine round that a refused key ends logs the `error` line of its item with the class
    `provider` (#8184). 10 such lines in 6 hours and no other refine line are 10 infrastructure
    cuts of 10 attempts in 24 hours, so the row holds the signal `infra`. The cuts stay out of
    the ratio, so the signal `broken` does not show them."""
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for item in range(1, 11):
            log_job_result(
                RoadmapJob.REFINE,
                GRADES_REPO,
                item,
                "error",
                failure=FailureClass.PROVIDER,
                counts={"tries": 1},
            )
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)

    row = _row(grade_report(GradeWindow.D7, None, LOKI_URL), "refine", GRADES_REPO)

    assert (row.signals, row.infra_attempts, row.measure.attempts) == ([GradeSignal.INFRA], 10, 0)


def test_a_workflow_with_only_infrastructure_cuts_has_no_ratio(web: WebFake) -> None:
    """An attempt that an infrastructure cut ended counts in the share and not in p."""
    serve_grade_replies(web)

    row = _row(grade_report(GradeWindow.D7, None, LOKI_URL), "stage", "example/infra")

    assert (row.measure, row.all_attempts, row.infra_share, row.first_pass_ratio) == (
        measure_grade(attempts=0, successes=0, first_pass=0),
        1,
        1.0,
        None,
    )


def test_a_job_with_no_line_has_no_ratio(web: WebFake) -> None:
    """A job that wrote no line in the window gets `too few`, no ratio and no efficiency."""
    serve_grade_replies(web)

    row = _row(grade_report(GradeWindow.D7, None, LOKI_URL), "refine_judge", None)

    assert row == WorkflowGrade(
        job="refine_judge",
        repo=None,
        measure=measure_grade(attempts=0, successes=0, first_pass=0),
        all_attempts=0,
        all_ratio=None,
        infra_attempts=0,
        infra_share=None,
        first_pass_ratio=None,
        top_classes=[],
        action=grade_policy(JobGrade.TOO_FEW).action,
        efficiency=None,
        versions=[],
        trend=_no_trend(),
        signals=[],
    )


def test_the_report_sends_one_request_for_each_planned_query(web: WebFake) -> None:
    """The report sends each planned query once to the instant query of Loki."""
    serve_grade_replies(web)

    grade_report(GradeWindow.D7, None, LOKI_URL)

    assert [
        (request.url.split("?")[0], httpx2.URL(request.url).params["query"])
        for request in web.recorded
    ] == [(f"{LOKI_URL}{QUERY_PATH}", query.expr) for query in plan_grade_queries(GradeWindow.D7)]


def test_a_trend_window_that_is_the_report_window_is_queried_once() -> None:
    """With the 24-hour window, the counts of 24 h serve the report and the trend."""
    assert [query.key for query in plan_grade_queries(GradeWindow.H24)] == [
        "counts@24h",
        "classes@24h",
        "first_passes@24h",
        "tokens_p50@24h",
        "tokens_p90@24h",
        "tokens_max@24h",
        "tokens_sum@24h",
        "seconds_p50@24h",
        "seconds_p90@24h",
        "seconds_max@24h",
        "seconds_sum@24h",
        "drafted@24h",
        "watch_stops@24h",
        "staged@24h",
        "stage_watch_stops@24h",
        "tool_calls@24h",
        "tool_errors@24h",
        "failed_checks@24h",
        "causes@24h",
        "engine_counts@24h",
        "engine_first_passes@24h",
        "engine_tokens_sum@24h",
        "engine_seconds_sum@24h",
        "counts@6h",
    ]


def test_a_repository_filter_reaches_each_query() -> None:
    """`--repo` puts a case-insensitive match of the repository, its dots escaped, in each query."""
    queries = plan_grade_queries(GradeWindow.D7, RepoRef("example/my.app"))

    assert [
        query.key for query in queries if "| repo=~`(?i)example/my\\.app`" not in query.expr
    ] == []


def test_the_report_counts_the_json_line_of_the_service_and_the_plain_line_of_a_stage_job_pod(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The Service logs a result line as JSON on stdout. A stage Job logs it as plain text on
    stderr (#5556). Each line counts once, in its job."""
    implement, stage = written_records(
        caplog, (RoadmapJob.IMPLEMENT, "drafted"), (RoadmapJob.STAGE, "staged")
    )
    loki = LokiFake()
    loki.push(SERVICE_STREAM, JsonLogFormatter().format(implement))
    loki.push(STAGE_STREAM, stage.getMessage())
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)

    assert {(row.job, row.repo): row.all_attempts for row in report.workflows if row.repo} == {
        ("stage", GRADES_REPO): 1,
        ("implement", GRADES_REPO): 1,
    }


def test_the_report_counts_the_line_of_a_job_that_no_longer_exists_as_a_job_of_its_own(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The plan repair step is gone (#8039), and its lines stay in the log of the window. A line of
    a job with a name that is no member of `RoadmapJob` counts under its name, after the jobs."""
    (stage,) = written_records(caplog, (RoadmapJob.STAGE, "staged"))
    loki = LokiFake()
    loki.push(SERVICE_STREAM, stage.getMessage().replace("job=stage", "job=fix_plan"))
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)

    assert {(row.job, row.repo): row.all_attempts for row in report.workflows if row.repo} == {
        ("fix_plan", GRADES_REPO): 1
    }


def test_a_runner_line_and_a_line_that_names_the_prefix_count_no_attempt(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The log of a runner pod holds the output of a coding agent and of its tests, and the plan
    report of a stage Job holds the titles of issues. Neither line is an attempt."""
    (stage,) = written_records(caplog, (RoadmapJob.STAGE, "staged"))
    loki = LokiFake()
    loki.push(RUNNER_STREAM, stage.getMessage())
    loki.push(STAGE_REPORT_STREAM, f"- #7 fix(roadmap): {stage.getMessage()}")
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)

    assert [(row.job, row.all_attempts) for row in report.workflows if row.all_attempts] == []


def test_the_report_counts_the_line_of_a_scheduled_step_in_the_container_main_once(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The scheduled steps run in an Argo `container:` template, which Argo names `main`. Their
    failed lines count in their jobs (#9542). The lines of the containers `agent` and `runner`
    stay out: they hold the output of tests."""
    grade_check, pages_health = written_records(
        caplog, (RoadmapJob.GRADE_CHECK, "failed"), (RoadmapJob.PAGES_HEALTH, "failed")
    )
    loki = LokiFake()
    loki.push(ARGO_STEP_STREAM, grade_check.getMessage())
    loki.push(ARGO_STEP_STREAM, pages_health.getMessage())
    loki.push(AGENT_STREAM, pages_health.getMessage())
    loki.push(RUNNER_STREAM, grade_check.getMessage())
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)

    assert {(row.job, row.repo): row.all_attempts for row in report.workflows if row.repo} == {
        ("grade_check", GRADES_REPO): 1,
        ("pages_health", GRADES_REPO): 1,
    }


def test_the_report_counts_the_line_of_a_model_step_in_the_container_main_once(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The selector reads every result line of the container `main`, not only the three scheduled
    steps. The steps of the templates project-review, roadmap-brain and roadmap-resolve run
    `review` and `jev` calls there, and their lines count once (#9542)."""
    review, jev = written_records(
        caplog, (RoadmapJob.REVIEW, "failed"), (RoadmapJob.JEV, "failed_open")
    )
    loki = LokiFake()
    loki.push(ARGO_STEP_STREAM, review.getMessage())
    loki.push(ARGO_STEP_STREAM, jev.getMessage())
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)

    assert {(row.job, row.repo): row.all_attempts for row in report.workflows if row.repo} == {
        ("review", GRADES_REPO): 1,
        ("jev", GRADES_REPO): 1,
    }


def test_the_recording_rules_and_the_dashboard_read_the_result_lines_with_the_report_selector() -> (
    None
):
    """A selector that differs gives a recording rule or a panel that counts other lines than the
    grade does (#9542). Each query of them for the result lines starts with the selector."""
    from devops_cli.roadmap.job_grade_report import RESULT_LINE_SELECTOR

    rules = Path("k8s/devops/monitoring/loki-rules-values.yaml").read_text(encoding="utf-8")
    dashboard = json.loads(
        Path("k8s/devops/dashboards/roadmap-service-telemetry.json").read_text(encoding="utf-8")
    )
    panel_queries = [
        target["expr"]
        for panel in _panels(dashboard)
        for target in panel.get("targets", [])
        if f'|= "{LINE_PREFIX}' in target.get("expr", "")
    ]
    rule_selectors = re.findall(r'(\{namespace="devops"[^}]*\}) \|= "' + LINE_PREFIX, rules)

    assert (
        len(rule_selectors) > 0,
        len(panel_queries) > 0,
        {*rule_selectors},
        [query for query in panel_queries if RESULT_LINE_SELECTOR not in query],
    ) == (True, True, {RESULT_LINE_SELECTOR}, [])


def _panels(node: dict[str, Any]) -> list[dict[str, Any]]:
    """Each panel of `node`, also the panels that a collapsed row holds."""
    panels = list(node.get("panels", []))
    return [found for panel in panels for found in (panel, *_panels(panel))]


def test_a_refused_query_raises_the_loki_error(web: WebFake) -> None:
    """A query that Loki refuses stops the report with the status of the reply."""
    web.serve(lambda _request: httpx2.Response(400, text="parse error at line 1"))

    with pytest.raises(ServiceRequestError) as raised:
        grade_report(GradeWindow.D7, None, LOKI_URL)

    assert (raised.value.status_code, raised.value.exit_code) == (400, 1)


def test_an_unreachable_loki_raises_the_loki_error(web: WebFake, clock: ClockFake) -> None:
    """A Loki that refuses the connection on each attempt stops the report with no status."""

    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("Connection refused", request=request)

    web.serve(refuse)

    with pytest.raises(ServiceRequestError) as raised:
        grade_report(GradeWindow.D7, None, LOKI_URL)

    assert (raised.value.status_code, raised.value.attempts) == (None, 4)


def test_the_table_shows_each_workflow(web: WebFake, snapshot: SnapshotAssertion) -> None:
    """The table gives one line for each workflow and repository (including fix_conflict), then
    the classes, the action, the versions, the efficiency and the signals of each row with attempts."""
    serve_grade_replies(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)
    rendered = render_grade_report(report)
    assert "fix_conflict" in rendered
    assert rendered == snapshot


def _drafted_lines(caplog: pytest.LogCaptureFixture) -> None:
    """Items 7 to 10 of `GRADES_REPO` ended at the draft, item 7 after a repair round, and item 11
    stopped."""
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for item in (7, 8, 9, 10):
            counts = {"repair_rounds": 1 if item == 7 else 0, "tokens": 1000, "seconds": 60}
            log_job_result(RoadmapJob.IMPLEMENT, GRADES_REPO, item, "drafted", counts=counts)
        log_job_result(
            RoadmapJob.IMPLEMENT,
            GRADES_REPO,
            11,
            "stopped",
            failure=FailureClass.TEST,
            counts={"repair_rounds": 0, "tokens": 1000, "seconds": 60},
        )


def test_the_implement_row_scores_each_drafted_attempt_by_the_forge_state_of_its_delivery(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A drafted attempt succeeds when its delivery merged or is ready, fails when the delivery
    closed with no merge, and stays out of the attempts while the delivery is a draft (#6559). A
    delivery opened before the window gives its forge state, and only the deliveries opened in the
    window count in the verdicts."""
    _drafted_lines(caplog)
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)
    queries = plan_grade_queries(GradeWindow.D7)
    answers = query_loki_metrics([query.expr for query in queries], LOKI_URL)
    since = datetime(2026, 11, 2, tzinfo=UTC)
    before = datetime(2026, 10, 20, tzinfo=UTC)
    verdicts = VerdictRead(
        bot="example-bot[bot]",
        partial_score=0.5,
        pulls=[
            BotPull(GRADES_REPO, 21, PullKind.DELIVERY, None, item=7, state=PullState.MERGED),
            BotPull(GRADES_REPO, 22, PullKind.DELIVERY, None, item=8, created=before),
            BotPull(GRADES_REPO, 23, PullKind.DELIVERY, None, item=9, state=PullState.CLOSED),
            BotPull(GRADES_REPO, 24, PullKind.DELIVERY, None, item=10, draft=True),
        ],
        opened_since=since,
    )

    report = build_grade_report(
        GradeWindow.D7,
        None,
        LOKI_URL,
        {query.key: answer for query, answer in zip(queries, answers, strict=True)},
        verdicts,
    )

    row = _row(report, "implement", GRADES_REPO)
    assert row.verdicts is not None
    assert (
        row.measure.attempts,
        row.measure.successes,
        row.measure.first_pass,
        row.drafts_pending,
        row.verdicts.pulls,
    ) == (4, 2, 1, 1, 3)
    assert "whose delivery is still a draft, out of the attempts: 1." in render_grade_report(report)


def test_the_implement_row_scores_the_drafted_lines_of_each_pull_request_once(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A drafted line names its pull request (`pull`), and the report scores the lines of one pull
    request once, by that pull request (#6559). With n lines, a success counts 1 success and n - 1
    failures, because an earlier Job of the same pull request did not reach the outcome alone; a
    failure counts n failures; a draft keeps the n lines pending. Item 7 had two Jobs on one pull
    request that merged. Item 8 had a pull request that closed, then one that merged. Item 9 had a
    pull request that merged, then a new draft."""
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for item, pull in ((7, 30), (7, 30), (8, 31), (8, 32), (9, 33), (9, 34)):
            counts = {"repair_rounds": 0, "tokens": 1000, "seconds": 60, "pull": pull}
            log_job_result(RoadmapJob.IMPLEMENT, GRADES_REPO, item, "drafted", counts=counts)
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)
    queries = plan_grade_queries(GradeWindow.D7)
    answers = query_loki_metrics([query.expr for query in queries], LOKI_URL)
    merged, closed = PullState.MERGED, PullState.CLOSED
    verdicts = VerdictRead(
        bot="example-bot[bot]",
        partial_score=0.5,
        pulls=[
            BotPull(GRADES_REPO, 30, PullKind.DELIVERY, None, item=7, state=merged),
            BotPull(GRADES_REPO, 31, PullKind.DELIVERY, None, item=8, state=closed),
            BotPull(GRADES_REPO, 32, PullKind.DELIVERY, None, item=8, state=merged),
            BotPull(GRADES_REPO, 33, PullKind.DELIVERY, None, item=9, state=merged),
            BotPull(GRADES_REPO, 34, PullKind.DELIVERY, None, item=9, draft=True),
        ],
    )

    report = build_grade_report(
        GradeWindow.D7,
        None,
        LOKI_URL,
        {query.key: answer for query, answer in zip(queries, answers, strict=True)},
        verdicts,
    )

    row = _row(report, "implement", GRADES_REPO)
    assert (
        row.measure.attempts,
        row.measure.successes,
        row.measure.first_pass,
        row.drafts_pending,
    ) == (5, 3, 2, 1)


def test_a_stop_of_the_watch_row_and_the_drafted_line_of_its_pull_request_count_one_delivery(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The watch row logs a `stopped` line for the draft of a Job that logged `drafted`, so one
    delivery has two lines (#8183). The stop is the outcome of that hand-off: each stop line takes
    one `drafted` line of its pull request out of the attempts, and the stop line counts. Item 7
    stopped on a lint check, and a person merged its draft later: 1 failure, and no success. Item
    8 stopped on a cancelled check: 1 infrastructure cut, and no attempt. Item 9 had two Jobs on
    one draft, which stopped and closed: the stop and the other Job are 2 failures. Item 10 merged
    with no stop: 1 success, a first pass."""
    caplog.clear()
    stops = ((7, 30, FailureClass.LINT), (8, 31, FailureClass.CI_INFRA), (9, 32, FailureClass.TEST))
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for item, pull in ((7, 30), (8, 31), (9, 32), (9, 32), (10, 33)):
            counts = {"repair_rounds": 0, "tokens": 1000, "seconds": 60, "pull": pull}
            log_job_result(RoadmapJob.IMPLEMENT, GRADES_REPO, item, "drafted", counts=counts)
        for item, pull, failure in stops:
            log_job_result(
                RoadmapJob.IMPLEMENT,
                GRADES_REPO,
                item,
                "stopped",
                failure=failure,
                counts={"pull": pull},
                names=WATCH_STOP,
            )
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)
    queries = plan_grade_queries(GradeWindow.D7)
    answers = query_loki_metrics([query.expr for query in queries], LOKI_URL)
    merged, closed = PullState.MERGED, PullState.CLOSED
    verdicts = VerdictRead(
        bot="example-bot[bot]",
        partial_score=0.5,
        pulls=[
            BotPull(GRADES_REPO, 30, PullKind.DELIVERY, None, item=7, state=merged),
            BotPull(GRADES_REPO, 31, PullKind.DELIVERY, None, item=8, draft=True),
            BotPull(GRADES_REPO, 32, PullKind.DELIVERY, None, item=9, state=closed),
            BotPull(GRADES_REPO, 33, PullKind.DELIVERY, None, item=10, state=merged),
        ],
    )

    report = build_grade_report(
        GradeWindow.D7,
        None,
        LOKI_URL,
        {query.key: answer for query, answer in zip(queries, answers, strict=True)},
        verdicts,
    )

    row = _row(report, "implement", GRADES_REPO)
    assert (
        row.measure.attempts,
        row.measure.successes,
        row.measure.first_pass,
        row.drafts_pending,
        row.infra_attempts,
        row.all_attempts,
    ) == (4, 1, 1, 0, 1, 5)


def test_a_stage_watch_stop_takes_the_staged_line_of_its_plan_out_of_the_stage_row(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The watch row logs a `stopped` line of `stage` for a plan whose review fix rounds are used
    up, and the stage Job logged `staged` for the same plan (#11558). One plan is one attempt: the
    stop takes the `staged` line out of the attempts, successes and first passes."""
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        log_job_result(
            RoadmapJob.STAGE,
            GRADES_REPO,
            7,
            "staged",
            counts={"plan": 30, "plan_calls": 1, "tokens": 1000, "seconds": 60},
        )
        log_job_result(
            RoadmapJob.STAGE,
            GRADES_REPO,
            7,
            "stopped",
            failure=FailureClass.NO_CHANGE_IN_FIX,
            counts={"pull": 30},
            names=WATCH_STOP,
        )
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)
    queries = plan_grade_queries(GradeWindow.D7)
    answers = query_loki_metrics([query.expr for query in queries], LOKI_URL)

    report = build_grade_report(
        GradeWindow.D7,
        None,
        LOKI_URL,
        {query.key: answer for query, answer in zip(queries, answers, strict=True)},
    )

    row = _row(report, "stage", GRADES_REPO)
    assert (
        row.measure.attempts,
        row.measure.successes,
        row.measure.first_pass,
        row.all_attempts,
    ) == (1, 0, 0, 1)
    assert "no_change_in_fix" in [entry.failure_class for entry in row.top_classes]


def test_with_no_bot_the_implement_row_counts_the_lines_as_written(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """With no bot the report reads no pull request, so a drafted line counts as its line says."""
    _drafted_lines(caplog)
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)

    row = _row(grade_report(GradeWindow.D7, None, LOKI_URL), "implement", GRADES_REPO)

    assert (row.measure.attempts, row.measure.successes, row.drafts_pending) == (5, 4, None)


def test_a_repository_that_github_spells_in_another_case_joins_the_row_of_loki(
    web: WebFake,
) -> None:
    """A bot pull request of `Example/App` counts in the row `example/app` of Loki, a repository
    with no line gets its own row, and a job that opens no pull request has no verdicts (#5968)."""
    serve_grade_replies(web)
    queries = plan_grade_queries(GradeWindow.D7)
    answers = query_loki_metrics([query.expr for query in queries], LOKI_URL)
    verdicts = VerdictRead(
        bot="example-bot[bot]",
        partial_score=0.5,
        pulls=[
            BotPull("Example/App", 1, PullKind.PLAN, Verdict.MERGEABLE),
            BotPull("example/web", 2, PullKind.DELIVERY, None),
        ],
    )

    report = build_grade_report(
        GradeWindow.D7,
        None,
        LOKI_URL,
        {query.key: answer for query, answer in zip(queries, answers, strict=True)},
        verdicts,
    )

    rows = {(row.job, row.repo): row.verdicts for row in report.workflows}
    stage = rows["stage", "example/app"]
    assert stage is not None
    assert (stage.pulls, stage.score, ("stage", "Example/App") in rows) == (1, 1.0, False)
    web_row = rows["implement", "example/web"]
    assert web_row is not None
    assert (web_row.pulls, web_row.open, web_row.score) == (1, 1, None)
    assert rows["refine", "example/app"] is None


def test_a_bot_pull_request_opened_before_the_window_adds_no_row(web: WebFake) -> None:
    """The search reads the pull requests that changed in the window, and a pull request opened
    before the window gives only the forge outcome of a drafted line, so a repository whose only
    pull request is that one gets no row (#6559)."""
    serve_grade_replies(web)
    queries = plan_grade_queries(GradeWindow.D7)
    answers = query_loki_metrics([query.expr for query in queries], LOKI_URL)
    before = datetime(2026, 10, 20, tzinfo=UTC)
    verdicts = VerdictRead(
        bot="example-bot[bot]",
        partial_score=0.5,
        pulls=[BotPull("example/old", 3, PullKind.PLAN, Verdict.MERGEABLE, created=before)],
        opened_since=datetime(2026, 11, 2, tzinfo=UTC),
    )

    report = build_grade_report(
        GradeWindow.D7,
        None,
        LOKI_URL,
        {query.key: answer for query, answer in zip(queries, answers, strict=True)},
        verdicts,
    )

    assert [row.job for row in report.workflows if row.repo == "example/old"] == []


def test_a_version_row_gives_every_attempt_and_its_infrastructure_share(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """#6527: a version row counts every attempt and gives its infrastructure share beside the
    measure of non-cut attempts."""
    caplog.clear()
    counts = {"tokens": 1000, "seconds": 60}
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for item in range(1, 7):
            log_job_result(RoadmapJob.IMPLEMENT, GRADES_REPO, item, "drafted", counts=counts)
        for item in range(7, 10):
            log_job_result(
                RoadmapJob.IMPLEMENT,
                GRADES_REPO,
                item,
                "stopped",
                failure=FailureClass.TEST,
                counts=counts,
            )
        for item in range(10, 13):
            log_job_result(
                RoadmapJob.IMPLEMENT,
                GRADES_REPO,
                item,
                "stopped",
                failure=FailureClass.CI_INFRA,
                counts=counts,
            )
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)
    row = _row(report, "implement", GRADES_REPO)

    assert len(row.versions) == 1
    version = row.versions[0]
    assert (
        version.measure.attempts,
        version.measure.successes,
        version.all_attempts,
        version.infra_attempts,
        version.infra_share,
    ) == (9, 6, 12, 3, 0.25)
    version_line = next(
        line
        for line in render_grade_report(report).splitlines()
        if line.lstrip().startswith("Version ")
    )
    assert "6 of 9" in version_line
    assert "all attempts 12, infrastructure cuts 3" in version_line
    assert "0.25" in version_line


def test_each_planned_query_keeps_only_its_used_labels() -> None:
    """Every grade query drops unused stream and extracted labels via `keep` before range
    aggregation, and before `unwrap` for efficiency queries (#7064)."""
    from devops_cli.roadmap.job_grade_report import GradeQueryKind

    by_key = {query.key: query.expr for query in plan_grade_queries(GradeWindow.D7)}

    assert (
        "| keep roadmap_job, repo, version, success, infra [7d]"
        in by_key[f"{GradeQueryKind.COUNTS}@{GradeWindow.D7}"]
    )
    classes_expr = by_key[f"{GradeQueryKind.CLASSES}@{GradeWindow.D7}"]
    assert '| success="false" | infra="false"' in classes_expr
    assert "| keep roadmap_job, repo, failure_class, success, infra [7d]" in classes_expr

    fc_expr = by_key[f"{GradeQueryKind.FAILED_CHECKS}@{GradeWindow.D7}"]
    assert '| roadmap_job="refine" | success="false" | infra="false"' in fc_expr
    assert (
        "| keep roadmap_job, repo, failed_1, roadmap_job, success, infra [7d]" in fc_expr
        or "| keep roadmap_job, repo, failed_1, success, infra [7d]" in fc_expr
    )

    drafted_expr = by_key[f"{GradeQueryKind.DRAFTED}@{GradeWindow.D7}"]
    assert '| roadmap_job="implement" | result="drafted" | infra="false"' in drafted_expr
    assert "| keep repo, item, pull, first_pass [7d]" in drafted_expr

    stops_expr = by_key[f"{GradeQueryKind.WATCH_STOPS}@{GradeWindow.D7}"]
    assert '| roadmap_job="implement" | result="stopped" |= " row=watch "' in stops_expr
    assert "| keep repo, item, pull [7d]" in stops_expr

    staged_expr = by_key[f"{GradeQueryKind.STAGED}@{GradeWindow.D7}"]
    assert '| roadmap_job="stage" | result="staged" | infra="false"' in staged_expr
    assert "| keep repo, item, plan, first_pass [7d]" in staged_expr

    stage_stops_expr = by_key[f"{GradeQueryKind.STAGE_WATCH_STOPS}@{GradeWindow.D7}"]
    assert '| roadmap_job="stage" | result="stopped" |= " row=watch "' in stage_stops_expr
    assert "| keep repo, item, pull [7d]" in stage_stops_expr

    fp_expr = by_key[f"{GradeQueryKind.FIRST_PASSES}@{GradeWindow.D7}"]
    assert '| success="true" | infra="false"' in fp_expr
    assert 'first_pass="true"' in fp_expr
    assert "| keep roadmap_job, repo, first_pass [7d]" in fp_expr

    for kind in (
        GradeQueryKind.TOKENS_P50,
        GradeQueryKind.TOKENS_P90,
        GradeQueryKind.TOKENS_MAX,
        GradeQueryKind.TOKENS_SUM,
    ):
        assert "| keep roadmap_job, repo, tokens | unwrap tokens [7d]" in by_key[f"{kind}@7d"]
    for kind in (
        GradeQueryKind.SECONDS_P50,
        GradeQueryKind.SECONDS_P90,
        GradeQueryKind.SECONDS_MAX,
        GradeQueryKind.SECONDS_SUM,
    ):
        assert "| keep roadmap_job, repo, seconds | unwrap seconds [7d]" in by_key[f"{kind}@7d"]


def test_count_query_splits_window_in_half_and_sums_on_series_limit(web: WebFake) -> None:
    """When Loki rejects a count query on the 500-series limit, `grade_report` splits the
    window into `[84h]` halves at `end - 84h` and `end` and sums the counts (#7064)."""
    from devops_cli.roadmap.job_result import RoadmapJob

    now = datetime(2026, 11, 25, 4, 0, tzinfo=UTC)
    seen_counts_splits: list[tuple[str, str | None]] = []

    def answer(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path != QUERY_PATH:
            return None
        expr = request.url.params.get("query", "")
        at = request.url.params.get("time")
        if "version, success, infra" in expr and "[7d]" in expr:
            return httpx2.Response(
                400,
                text="maximum number of series (500) reached for a single query",
            )
        if "version, success, infra" in expr and "[84h]" in expr:
            seen_counts_splits.append((expr, at))
            if at == "2026-11-21T16:00:00Z":
                result = [
                    {
                        "metric": {
                            "roadmap_job": RoadmapJob.STAGE.value,
                            "repo": GRADES_REPO,
                            "version": "0.214.0",
                            "success": "true",
                            "infra": "false",
                        },
                        "value": [1795579200, "2"],
                    },
                    {
                        "metric": {
                            "roadmap_job": RoadmapJob.IMPLEMENT.value,
                            "repo": GRADES_REPO,
                            "version": "0.214.0",
                            "success": "false",
                            "infra": "false",
                        },
                        "value": [1795579200, "1"],
                    },
                ]
            else:
                result = [
                    {
                        "metric": {
                            "roadmap_job": RoadmapJob.STAGE.value,
                            "repo": GRADES_REPO,
                            "version": "0.214.0",
                            "success": "true",
                            "infra": "false",
                        },
                        "value": [1795579200, "3"],
                    },
                    {
                        "metric": {
                            "roadmap_job": RoadmapJob.STAGE.value,
                            "repo": GRADES_REPO,
                            "version": "0.215.0",
                            "success": "false",
                            "infra": "false",
                        },
                        "value": [1795579200, "1"],
                    },
                ]
            return httpx2.Response(
                200, json={"status": "success", "data": {"resultType": "vector", "result": result}}
            )
        return httpx2.Response(
            200, json={"status": "success", "data": {"resultType": "vector", "result": []}}
        )

    web.serve(answer)

    report = grade_report(GradeWindow.D7, None, LOKI_URL, now=now)

    assert [at for _, at in seen_counts_splits] == [
        "2026-11-21T16:00:00Z",
        "2026-11-25T04:00:00Z",
    ]
    stage = _row(report, RoadmapJob.STAGE.value, GRADES_REPO)
    implement = _row(report, RoadmapJob.IMPLEMENT.value, GRADES_REPO)
    assert (stage.measure.attempts, stage.measure.successes) == (6, 5)
    assert (implement.measure.attempts, implement.measure.successes) == (1, 0)


def test_count_query_stops_splitting_at_one_hour_floor(web: WebFake) -> None:
    """Recursive splitting stops before sub-1h windows and raises `ServiceRequestError` (#7064)."""
    import re

    seen_ranges: list[str] = []

    def answer(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path != QUERY_PATH:
            return None
        expr = request.url.params.get("query", "")
        matched = re.search(r"\[(\d+[smhd])\]", expr)
        if matched:
            seen_ranges.append(matched.group(1))
        return httpx2.Response(
            400,
            text="maximum number of series (500) reached for a single query",
        )

    web.serve(answer)

    with pytest.raises(ServiceRequestError) as raised:
        grade_report(GradeWindow.H6, None, LOKI_URL, now=datetime(2026, 11, 25, 4, 0, tzinfo=UTC))

    assert raised.value.status_code == 400
    assert seen_ranges[:3] == ["6h", "3h", "90m"]
    assert len(seen_ranges) == 3


def test_other_400_error_does_not_split(web: WebFake) -> None:
    """Syntax 400 errors that do not name the series limit are not split (#7064)."""
    web.serve(lambda _request: httpx2.Response(400, text="parse error: unexpected syntax"))

    with pytest.raises(ServiceRequestError) as syntax_err:
        grade_report(GradeWindow.D7, None, LOKI_URL)

    assert (syntax_err.value.status_code, len(web.sent)) == (400, 1)


def test_non_count_series_limit_does_not_split(web: WebFake) -> None:
    """Series-limit 400 errors on non-count quantile queries are not split (#7064)."""

    def fail_quantile(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path != QUERY_PATH:
            return None
        expr = request.url.params.get("query", "")
        if "quantile_over_time" in expr:
            return httpx2.Response(
                400,
                text="maximum number of series (500) reached for a single query",
            )
        return httpx2.Response(
            200, json={"status": "success", "data": {"resultType": "vector", "result": []}}
        )

    web.serve(fail_quantile)

    with pytest.raises(ServiceRequestError) as quantile_err:
        grade_report(GradeWindow.D7, None, LOKI_URL)

    assert quantile_err.value.status_code == 400
    assert len(web.sent) == 4


def test_render_grade_report_shows_verdict_error_and_keeps_loki_rows(web: WebFake) -> None:
    """When `verdict_error` is recorded, rendering keeps all Loki rows and shows the reason
    (#5984)."""
    serve_grade_replies(web)
    base = grade_report(GradeWindow.D7, None, LOKI_URL)
    report = base.model_copy(update={"verdict_error": "GitHub GraphQL rate limit"})

    rendered = render_grade_report(report)

    assert "verdicts not read: GitHub GraphQL rate limit" in rendered
    assert len(report.workflows) == len(base.workflows)
    assert "stage" in rendered


def test_grades_show_efficiency_for_refine_alternatives_and_refine_judge(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """`grade_report` reports non-null efficiency values for `refine`, `alternatives`, and
    `refine_judge` when their result lines carry `tokens=` (#6360)."""
    loki = LokiFake()
    records: list[logging.LogRecord] = []
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for job, result in (
            (RoadmapJob.REFINE, "ready"),
            (RoadmapJob.ALTERNATIVES, "none"),
            (RoadmapJob.REFINE_JUDGE, "approved"),
        ):
            log_job_result(
                job,
                "example/app",
                7,
                result,
                counts={"tokens": 100, "seconds": 5},
            )
    records = [r for r in caplog.records if r.getMessage().startswith(LINE_PREFIX)]
    for record in records:
        loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    web.serve(
        lambda request: (
            httpx2.Response(
                200, json={"status": "success", "data": {"resultType": "streams", "result": []}}
            )
            if request.url.path == "/loki/api/v1/query_range"
            else None
        )
    )
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)
    by_job = {row.job: row for row in report.workflows if row.repo == "example/app"}
    for job in (RoadmapJob.REFINE, RoadmapJob.ALTERNATIVES, RoadmapJob.REFINE_JUDGE):
        assert by_job[job.value].efficiency is not None
        assert by_job[job.value].efficiency.tokens_p50 == 100.0


def _seed_by_model_logs(loki: LokiFake, caplog: pytest.LogCaptureFixture) -> None:
    """Populate `loki` with sample per-model result lines for local, frontier, and held tiers."""
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for idx in range(37):
            log_job_result(
                RoadmapJob.INTAKE,
                "example/app",
                idx + 1,
                "placed",
                counts={
                    "fallbacks": 0,
                    "input_tokens_p50": 3200,
                    "input_tokens_max": 3200,
                    "seconds": 4,
                    "cost_usd_micros": 2000,
                },
                names={
                    "model": "deepseek-v4.1-flash-1214",
                    "route": "openrouter/deepseek/deepseek-v4.1-flash-1214",
                },
            )
        for idx, tok in enumerate((2000, 2000, 4000, 6000, 8000)):
            log_job_result(
                RoadmapJob.INTAKE,
                "example/app",
                200 + idx,
                "placed",
                counts={
                    "fallbacks": 0,
                    "input_tokens_p50": tok,
                    "input_tokens_max": tok,
                    "seconds": 10,
                    "cost_usd_micros": 0,
                },
                names={"model": "qwen3.8:27b", "route": "local/qwen3.8:27b"},
            )
        for idx in range(22):
            log_job_result(
                RoadmapJob.STAGE,
                "example/app",
                300 + idx,
                "staged",
                counts={
                    "plan_calls": 1,
                    "input_tokens_max": 40000,
                    "seconds": 20,
                    "cost_usd_micros": 5000,
                },
                names={
                    "model": "deepseek-v4.1-flash-1214",
                    "route": "openrouter/deepseek/deepseek-v4.1-flash-1214",
                },
            )
        for idx in range(18):
            cls = FailureClass.PLAN_DEFECT if idx < 13 else FailureClass.CI_INFRA
            loki.push(
                SERVICE_STREAM,
                f"roadmap job result: job=stage repo=example/app item=#{350 + idx} result=failed "
                f"success=false class={cls.value} infra=false first_pass=false plan_calls=1 "
                "input_tokens_max=40000 seconds=20 cost_usd_micros=5000 "
                "model=deepseek-v4.1-flash-1214 route=openrouter/deepseek/deepseek-v4.1-flash-1214 "
                "pipeline=1 unit=- version=0.279.8",
            )
        for idx in range(22):
            log_job_result(
                RoadmapJob.STAGE,
                "example/app",
                400 + idx,
                "staged",
                counts={
                    "plan_calls": 1,
                    "input_tokens_max": 40000,
                    "seconds": 20,
                    "cost_usd_micros": 10000,
                },
                names={"model": "claude-sonnet-5-5", "route": "anthropic/claude-sonnet-5-5"},
            )
        for idx in range(18):
            cls = FailureClass.PLAN_DEFECT if idx < 13 else FailureClass.TIMEOUT
            log_job_result(
                RoadmapJob.STAGE,
                "example/app",
                450 + idx,
                "failed",
                failure=cls,
                counts={
                    "plan_calls": 1,
                    "input_tokens_max": 40000,
                    "seconds": 20,
                    "cost_usd_micros": 10000,
                },
                names={"model": "claude-sonnet-5-5", "route": "anthropic/claude-sonnet-5-5"},
            )
        for idx in range(22):
            log_job_result(
                RoadmapJob.FIX_CHECKS,
                "example/app",
                500 + idx,
                "repaired",
                counts={
                    "attempt": 1,
                    "input_tokens_max": 20000,
                    "seconds": 10,
                    "cost_usd_micros": 1000,
                },
                names={"model": "qwen3.8-flash", "route": "openrouter/qwen/qwen3.8-flash"},
            )
        for idx in range(18):
            cls = FailureClass.CI_INFRA if idx < 13 else FailureClass.TIMEOUT
            loki.push(
                SERVICE_STREAM,
                f"roadmap job result: job=fix_checks repo=example/app item=#{550 + idx} result=stopped "
                f"success=false class={cls.value} infra=false first_pass=false attempt=1 "
                "input_tokens_max=20000 seconds=10 cost_usd_micros=1000 "
                "model=qwen3.8-flash route=openrouter/qwen/qwen3.8-flash pipeline=1 unit=- version=0.279.8",
            )


def test_by_model_report_joins_models_tokens_cost_and_recommendations(
    web: WebFake,
    config: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`--by-model` joins per-model grades, token percentiles, cost/s, local/frontier rules, and Sonnet hold (#5176)."""
    config(
        ai={
            "tasks": {
                "intake": {"context_window": 32768},
                "stage": {"context_window": 256000},
            }
        }
    )
    loki = LokiFake()
    _seed_by_model_logs(loki, caplog)

    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    web.serve(
        lambda request: (
            httpx2.Response(
                200, json={"status": "success", "data": {"resultType": "streams", "result": []}}
            )
            if request.url.path == "/loki/api/v1/query_range"
            else None
        )
    )
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL, by_model=True)
    by_key = {(m.job, m.model, m.route): m for m in report.models}

    intake_ds = by_key[
        ("intake", "deepseek-v4.1-flash-1214", "openrouter/deepseek/deepseek-v4.1-flash-1214")
    ]
    assert intake_ds.hosted is True
    assert intake_ds.context_window == 32768
    assert intake_ds.measure.attempts == 37
    assert intake_ds.first_pass_ratio == 1.0
    assert intake_ds.recommendation is not None
    assert intake_ds.recommendation.label == "local candidate"
    assert intake_ds.recommendation.attempts == 37
    assert intake_ds.recommendation.context_window == 32768

    intake_local = by_key[("intake", "qwen3.8:27b", "local/qwen3.8:27b")]
    assert intake_local.hosted is False
    assert intake_local.context_window == 32768
    assert intake_local.input_tokens_p50 == 4000.0
    assert intake_local.recommendation is None

    stage_ds = by_key[
        ("stage", "deepseek-v4.1-flash-1214", "openrouter/deepseek/deepseek-v4.1-flash-1214")
    ]
    assert stage_ds.recommendation is not None
    assert stage_ds.recommendation.label == "frontier candidate"

    stage_sonnet = by_key[("stage", "claude-sonnet-5-5", "anthropic/claude-sonnet-5-5")]
    assert stage_sonnet.recommendation is not None
    assert stage_sonnet.recommendation.label == "frontier candidate, held by the owner"
    assert stage_sonnet.recommendation.held_by_owner is True

    fix_flash = by_key[("fix_checks", "qwen3.8-flash", "openrouter/qwen/qwen3.8-flash")]
    assert fix_flash.recommendation is None


def test_by_effort_splits_attempts_including_lines_without_effort_and_keeps_workflow_grade(
    web: WebFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`--by effort` groups attempts by `effort=` (`none` when absent) without changing workflow grades (#6008)."""
    loki = LokiFake()
    with caplog.at_level(logging.INFO):
        for idx in range(5):
            log_job_result(
                RoadmapJob.STAGE,
                "example/app",
                100 + idx,
                "staged" if idx < 4 else "failed",
                failure=None if idx < 4 else FailureClass.PLAN_DEFECT,
                counts={"plan_calls": 1},
                effort="Low",
            )
        for idx in range(2):
            log_job_result(
                RoadmapJob.STAGE,
                "example/app",
                200 + idx,
                "staged" if idx < 1 else "failed",
                failure=None if idx < 1 else FailureClass.PLAN_DEFECT,
                counts={"plan_calls": 1},
                effort="High",
            )
        for idx in range(22):
            log_job_result(
                RoadmapJob.STAGE,
                "example/app",
                300 + idx,
                "staged" if idx < 18 else "failed",
                failure=None if idx < 18 else FailureClass.PLAN_DEFECT,
                counts={"plan_calls": 1},
                effort="Medium",
            )
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    # Pre-change result line without an `effort=` token counts under `none`.
    loki.push(
        SERVICE_STREAM,
        "roadmap job result: job=stage repo=example/app item=#401 result=staged "
        "success=true class=none infra=false first_pass=true plan_calls=1 "
        "pipeline=1 unit=- version=0.279.8",
    )
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL, by_effort=True)
    stage_row = _row(report, "stage", "example/app")

    assert stage_row.measure.grade == "80"
    assert stage_row.measure.attempts == 30
    assert stage_row.measure.successes == 24
    assert stage_row.measure.ratio == 0.8

    by_effort = {entry.effort: entry for entry in stage_row.efforts}
    assert list(by_effort) == ["low", "medium", "high", "none"]
    assert (by_effort["low"].measure.attempts, by_effort["low"].measure.successes) == (5, 4)
    assert by_effort["low"].measure.ratio == 0.8
    assert by_effort["low"].measure.lower is not None
    assert by_effort["low"].measure.upper is not None
    assert by_effort["low"].measure.lower <= 0.8 <= by_effort["low"].measure.upper
    assert (by_effort["high"].measure.attempts, by_effort["high"].measure.successes) == (2, 1)
    assert (by_effort["none"].measure.attempts, by_effort["none"].measure.successes) == (1, 1)
    rendered = render_grade_report(report)
    assert "effort" in rendered.casefold()
    assert "low" in rendered


def test_by_branch_runs_gives_the_grade_and_the_cost_of_each_value(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A refine line without the field counts as one run, and another job gets no row (#11390)."""
    loki = LokiFake()

    def attempt(item: int, result: str, *, runs: int, cost: int) -> None:
        with caplog.at_level(logging.INFO), attempt_context() as tally:
            tally.record_model(100, cost / 1_000_000)
            counts = {"branch_runs": runs, "tries": 1}
            failure = FailureClass.PROVIDER if result == "error" else None
            log_job_result(
                RoadmapJob.REFINE, "example/app", item, result, failure=failure, counts=counts
            )

    for item in range(1, 5):
        attempt(item, "failed" if item == 4 else "ready", runs=2, cost=300_000)
    for item in range(5, 7):
        attempt(item, "ready" if item == 5 else "error", runs=1, cost=100_000)
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    for job, result in (("refine", "ready"), ("stage", "staged")):
        loki.push(
            SERVICE_STREAM,
            f"roadmap job result: job={job} repo=example/app item=#9 result={result} success=true "
            "class=none infra=false first_pass=true cost_usd_micros=50000 pipeline=1 unit=- "
            "version=0.279.8",
        )
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL, by_branch_runs=True)

    refine_row = _row(report, "refine", "example/app")
    assert _row(report, "stage", "example/app").branch_runs == []
    assert refine_row.measure.attempts == 6
    seen = [
        (
            entry.branch_runs,
            entry.measure.attempts,
            entry.measure.successes,
            entry.measure.ratio,
            entry.infra_attempts,
            entry.cost_usd,
            entry.cost_per_success,
        )
        for entry in refine_row.branch_runs
    ]
    assert seen == [(1, 2, 2, 1.0, 1, 0.25, 0.125), (2, 4, 3, 0.75, 0, 1.2, pytest.approx(0.4))]
    for entry in refine_row.branch_runs:
        assert entry.measure.lower is not None
        assert entry.measure.upper is not None
        assert entry.measure.lower <= (entry.measure.ratio or 0) <= entry.measure.upper
    rendered = render_grade_report(report)
    assert "Grades for each value of branch_runs in the 7d window:" in rendered
    assert re.search(r"refine\s+example/app\s+2\s+4\s+3\s+0\.75.*\$1\.2000\s+\$0\.4000", rendered)


def test_per_engine_rows_report_grade_ratio_builds_first_passes_and_efficiency(
    web: WebFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`LokiFake` serving both `coder` and `kilo` stage lines renders one row per engine (#7269)."""
    loki = LokiFake()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for idx in range(30):
            log_job_result(
                RoadmapJob.STAGE,
                GRADES_REPO,
                100 + idx,
                "staged" if idx < 24 else "failed",
                failure=None if idx < 24 else FailureClass.PLAN_DEFECT,
                counts={
                    "plan_calls": 1,
                    "tokens": 2000 if idx < 24 else 1000,
                    "seconds": 60 if idx < 24 else 30,
                },
                engine="coder",
            )
        for idx in range(30):
            log_job_result(
                RoadmapJob.STAGE,
                GRADES_REPO,
                200 + idx,
                "staged" if idx < 27 else "failed",
                failure=None if idx < 27 else FailureClass.PLAN_DEFECT,
                counts={
                    "plan_calls": 1,
                    "tokens": 1000,
                    "seconds": 40 if idx < 27 else 20,
                },
                engine="kilo",
            )
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)
    stage_row = _row(report, "stage", GRADES_REPO)

    by_engine = {entry.engine: entry for entry in stage_row.engines}
    assert sorted(by_engine) == ["coder", "kilo"]
    coder = by_engine["coder"]
    kilo = by_engine["kilo"]
    assert coder.measure.grade == "80"
    assert coder.measure.ratio == pytest.approx(0.8)
    assert coder.first_pass_ratio == pytest.approx(0.8)
    assert coder.tokens_per_success == pytest.approx((24 * 2000 + 6 * 1000) / 24)
    assert coder.seconds_per_success == pytest.approx((24 * 60 + 6 * 30) / 24)
    assert kilo.measure.grade == "90"
    assert kilo.measure.ratio == pytest.approx(0.9)
    assert kilo.first_pass_ratio == pytest.approx(0.9)
    assert kilo.tokens_per_success == pytest.approx(round((27 * 1000 + 3 * 1000) / 27, 1))
    assert kilo.seconds_per_success == pytest.approx(round((27 * 40 + 3 * 20) / 27, 1))

    rendered = render_grade_report(report)
    assert "coder" in rendered
    assert "kilo" in rendered
    assert "Plans build" in rendered

    from devops_cli.roadmap.plan_outcome import (
        ImplementAttemptLine,
        StagePlanAttempt,
        plan_outcomes_by_repo_and_engine,
    )

    now = datetime(2026, 11, 9, 12, 0, tzinfo=UTC)
    stages = [
        StagePlanAttempt(repo=GRADES_REPO, item=100, plan=501, at=now, engine="coder"),
        StagePlanAttempt(repo=GRADES_REPO, item=200, plan=502, at=now, engine="kilo"),
        StagePlanAttempt(repo=GRADES_REPO, item=201, plan=503, at=now, engine="kilo"),
    ]
    impls = [
        ImplementAttemptLine(repo=GRADES_REPO, item=200, result="drafted", at=now, pull=602),
        ImplementAttemptLine(repo=GRADES_REPO, item=201, result="drafted", at=now, pull=603),
    ]
    pulls = [
        BotPull(
            repo=GRADES_REPO,
            number=602,
            kind=PullKind.DELIVERY,
            item=200,
            verdict=Verdict.MERGEABLE,
            state=PullState.MERGED,
        ),
        BotPull(
            repo=GRADES_REPO,
            number=603,
            kind=PullKind.DELIVERY,
            item=201,
            verdict=Verdict.MERGEABLE,
            state=PullState.MERGED,
        ),
    ]
    by_eng_outcomes = plan_outcomes_by_repo_and_engine(stages, impls, pulls)
    assert by_eng_outcomes[(GRADES_REPO, "coder")].plans_that_build == 0
    assert by_eng_outcomes[(GRADES_REPO, "kilo")].plans_that_build == 2


def test_the_refine_row_counts_failed_checks_and_keeps_classes_and_fields(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """`refine` failure lines with `failed_1` and `infra=false` populate `failed_checks` beside
    `top_classes` without hiding `none` or changing `_FIELDS` (#8197)."""
    from devops_cli.roadmap.job_grade_report import RESULT_LINES

    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for item in (1, 2):
            log_job_result(
                RoadmapJob.REFINE,
                GRADES_REPO,
                item,
                "retry",
                failure=None,
                names={"failed_1": "missing_source"},
            )
        log_job_result(
            RoadmapJob.REFINE,
            GRADES_REPO,
            3,
            "failed",
            failure=None,
            names={"failed_1": "judge_refused"},
        )
        log_job_result(
            RoadmapJob.REFINE,
            GRADES_REPO,
            4,
            "retry",
            failure=FailureClass.FORM_CHECK,
            names={"failed_1": "acceptance_criteria.0.then"},
        )
        # Infra failure must be ignored by failed_checks just as by top_classes.
        log_job_result(
            RoadmapJob.REFINE,
            GRADES_REPO,
            5,
            "error",
            failure=FailureClass.PROVIDER,
            names={"failed_1": "missing_source"},
        )
        log_job_result(RoadmapJob.REFINE, GRADES_REPO, 6, "ready")

    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)
    refine_row = _row(report, "refine", GRADES_REPO)

    assert refine_row.top_classes == [
        ClassCount(failure_class="none", attempts=3),
        ClassCount(failure_class="form_check", attempts=1),
    ]
    assert refine_row.failed_checks == [
        FailedCheckCount(check="missing_source", attempts=2),
        FailedCheckCount(check="acceptance_criteria.0.then", attempts=1),
        FailedCheckCount(check="judge_refused", attempts=1),
    ]

    rendered = render_grade_report(report)
    assert "Failure classes: none 3, form_check 1." in rendered
    assert (
        "Failed checks: missing_source 2, acceptance_criteria.0.then 1, judge_refused 1."
        in rendered
    )

    telemetry = json.loads(
        Path("k8s/devops/dashboards/roadmap-service-telemetry.json").read_text(encoding="utf-8")
    )
    panel = next(p for p in telemetry["panels"] if p.get("title") == "Refine: failed checks (7 d)")
    expr = panel["targets"][0]["expr"]
    assert RESULT_LINES in expr
    assert "failed_1" in expr


def test_refine_workflow_and_model_rows_share_first_pass_grade_100(
    web: WebFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """30 `refine` attempts with `first_pass=true` give grade `100` matching model rows (#8945)."""
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for item in range(1, 31):
            log_job_result(
                RoadmapJob.REFINE,
                GRADES_REPO,
                item,
                "ready",
                counts={"tries": 1},
                names={"model": "fake-model", "route": "local/fake"},
            )
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    web.serve(
        lambda request: (
            httpx2.Response(
                200, json={"status": "success", "data": {"resultType": "streams", "result": []}}
            )
            if request.url.path == "/loki/api/v1/query_range"
            else None
        )
    )
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL, by_model=True)
    row = _row(report, "refine", GRADES_REPO)
    model_row = next(m for m in report.models if m.job == "refine" and m.model == "fake-model")

    assert row.first_pass_ratio == 1.0
    assert row.measure.grade is JobGrade.CHECK_MEASURE
    assert row.measure.first_pass == 30
    assert row.measure.first_pass == model_row.measure.first_pass


def test_retitle_success_with_first_pass_true_has_no_first_pass_ratio(
    web: WebFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A job outside `FIRST_PASS` keeps `first_pass_ratio=None` even with `first_pass=true` (#8945)."""
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        log_job_result(RoadmapJob.RETITLE, GRADES_REPO, 1, "clear")
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)
    row = _row(report, "retitle", GRADES_REPO)

    assert row.measure.successes == 1
    assert row.measure.first_pass is None
    assert row.first_pass_ratio is None


def test_drafted_line_with_first_pass_false_is_not_first_pass() -> None:
    """`_drafted` reads `first_pass` from the line rather than `repair_rounds` (#8945)."""
    from devops_cli.models.prometheus import PrometheusQueryResult, PrometheusSeries
    from devops_cli.roadmap.job_grade_report import _drafted

    result = PrometheusQueryResult(
        status="success",
        result_type="vector",
        series=[
            PrometheusSeries(
                labels={"repo": GRADES_REPO, "item": "1", "pull": "10", "first_pass": "false"},
                value="1",
            ),
            PrometheusSeries(
                labels={"repo": GRADES_REPO, "item": "2", "pull": "11", "first_pass": "true"},
                value="1",
            ),
        ],
    )
    drafted = _drafted(result)
    assert [(entry.item, entry.first_pass) for entry in drafted] == [(1, False), (2, True)]


def test_per_engine_table_shows_infra_share_column(
    web: WebFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`LokiFake` serving `coder` and `kilo` stage lines where 2 of 10 `kilo` lines have
    `infra=true` renders `0.20` in the `Infra` column of the `kilo` row (#7958)."""
    loki = LokiFake()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for idx in range(5):
            log_job_result(
                RoadmapJob.STAGE,
                GRADES_REPO,
                300 + idx,
                "staged",
                failure=None,
                counts={"plan_calls": 1, "tokens": 1000, "seconds": 30},
                engine="coder",
            )
        for idx in range(10):
            is_infra = idx < 2
            log_job_result(
                RoadmapJob.STAGE,
                GRADES_REPO,
                400 + idx,
                "failed" if is_infra else "staged",
                failure=FailureClass.CI_INFRA if is_infra else None,
                counts={"plan_calls": 1, "tokens": 1000, "seconds": 30},
                engine="kilo",
            )
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)
    rendered = render_grade_report(report)

    engine_section = rendered.split("Per-engine", maxsplit=1)[1]
    section_lines = [line for line in engine_section.splitlines() if line.strip()]
    header_line = next(line for line in section_lines if "Engine" in line)
    kilo_line = next(line for line in section_lines if "kilo" in line)
    coder_line = next(line for line in section_lines if "coder" in line)

    assert (
        "Infra" in header_line,
        kilo_line.split()[-1],
        coder_line.split()[-1],
    ) == (True, "0.20", "0.00")


def test_by_model_report_has_a_review_row_with_the_p90_request(web: WebFake) -> None:
    """Two `review` lines with one model and route give one row with the interpolated p90 of `input_tokens_max` (#10689)."""
    loki = LokiFake()
    for item, tokens in ((1, 1000), (2, 3000)):
        loki.push(
            SERVICE_STREAM,
            f"roadmap job result: job=review repo=example/app item=#{item} result=judged "
            "success=true class=none infra=false first_pass=true attempt=1 model_calls=1 "
            f"input_tokens_max={tokens} seconds=10 cost_usd_micros=1000 "
            "model=qwen3.8:27b route=local/qwen3.8:27b pipeline=1 unit=- version=0.279.8",
        )
    web.serve(
        lambda request: (
            httpx2.Response(
                200, json={"status": "success", "data": {"resultType": "streams", "result": []}}
            )
            if request.url.path == "/loki/api/v1/query_range"
            else None
        )
    )
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL, by_model=True)

    (row,) = [m for m in report.models if m.job == "review"]
    assert (row.model, row.route, row.input_tokens_p90) == (
        "qwen3.8:27b",
        "local/qwen3.8:27b",
        2800.0,
    )
