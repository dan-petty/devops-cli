"""Tests for grading `stage` by plan outcomes and failed implement tokens (#5603)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx2
import pytest

from devops_cli.ai.client.unified import LLMClient
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.job_grade import GradeWindow
from devops_cli.roadmap.job_grade_report import (
    RESULT_LINE_SELECTOR,
    GradeQueryKind,
    build_grade_report,
    plan_grade_queries,
    render_grade_report,
)
from devops_cli.roadmap.job_result import LINE_PREFIX, RoadmapJob
from devops_cli.roadmap.plan_outcome import (
    ImplementAttemptLine,
    PlanFailureReason,
    PlanOutcomeStatus,
    StagePlanAttempt,
    plan_funnel,
    plan_outcome,
    plan_outcomes_by_repo,
    read_plan_attempt_lines,
    stage_plan_query,
)
from devops_cli.roadmap.pr_verdict import BotPull, PullKind, PullState, Verdict
from tests.support.fakes.http import WebFake
from tests.support.fakes.loki import LokiFake
from tests.support.roadmap_job_grades import ARGO_STEP_STREAM, GRADES_REPO, LOKI_URL

_T0 = datetime(2026, 11, 14, 0, 0, tzinfo=UTC)


def _stage(item: int, plan: int, hours: int = 0) -> StagePlanAttempt:
    return StagePlanAttempt(repo=GRADES_REPO, item=item, plan=plan, at=_T0 + timedelta(hours=hours))


def _impl(
    item: int,
    result: str,
    hours: int,
    *,
    pull: int | None = None,
    failure_class: str | None = None,
    tokens: int = 0,
) -> ImplementAttemptLine:
    return ImplementAttemptLine(
        repo=GRADES_REPO,
        item=item,
        result=result,
        at=_T0 + timedelta(hours=hours),
        pull=pull,
        failure_class=failure_class,
        tokens=tokens,
    )


def _plan_pr(
    number: int,
    *,
    verdict: Verdict | None = None,
    state: PullState = PullState.OPEN,
) -> BotPull:
    return BotPull(
        repo=GRADES_REPO,
        number=number,
        kind=PullKind.PLAN,
        verdict=verdict,
        state=state,
    )


def _delivery_pr(number: int, *, state: PullState = PullState.MERGED) -> BotPull:
    return BotPull(
        repo=GRADES_REPO,
        number=number,
        kind=PullKind.DELIVERY,
        verdict=Verdict.MERGEABLE if state is PullState.MERGED else None,
        state=state,
    )


@pytest.mark.parametrize(
    ("verdict", "expected_reason"),
    [
        (Verdict.NEEDS_FIX, PlanFailureReason.PLAN_NEEDS_FIX),
        (Verdict.DISCARD_PLAN, PlanFailureReason.PLAN_DISCARDED),
    ],
)
def test_plan_verdict_is_failure(verdict: Verdict, expected_reason: PlanFailureReason) -> None:
    """A plan with first verdict needs fix or discard plan fails (#5603)."""
    outcomes = plan_outcome([_stage(1, 101)], [], [_plan_pr(101, verdict=verdict)])

    assert len(outcomes) == 1
    assert (outcomes[0].plan, outcomes[0].status, outcomes[0].reason) == (
        101,
        PlanOutcomeStatus.FAILURE,
        expected_reason.value,
    )


def test_closed_unmerged_plan_is_failure() -> None:
    """Closing a plan pull request without merging marks the plan failed (#5603)."""
    outcomes = plan_outcome(
        [_stage(1, 101)],
        [],
        [_plan_pr(101, state=PullState.CLOSED)],
    )

    assert len(outcomes) == 1
    assert (outcomes[0].status, outcomes[0].reason) == (
        PlanOutcomeStatus.FAILURE,
        PlanFailureReason.PLAN_CLOSED.value,
    )


def test_built_plan_is_success() -> None:
    """A plan whose delivery PR merges with no failure signal or verdict failure succeeds (#5603)."""
    outcomes = plan_outcome(
        [_stage(1, 101, hours=0)],
        [_impl(1, "drafted", hours=1, pull=202)],
        [_plan_pr(101), _delivery_pr(202, state=PullState.MERGED)],
    )

    assert len(outcomes) == 1
    assert (outcomes[0].plan, outcomes[0].status, outcomes[0].delivery_pull) == (
        101,
        PlanOutcomeStatus.SUCCESS,
        202,
    )


@pytest.mark.parametrize(
    ("failure_class", "expected_reason"),
    [
        ("outside_plan", PlanFailureReason.OUTSIDE_PLAN),
        ("plan_defect", PlanFailureReason.PLAN_DEFECT),
        ("tests_lost", PlanFailureReason.TESTS_LOST),
    ],
)
def test_implement_plan_class_stop_is_failure_with_tokens(
    failure_class: str, expected_reason: PlanFailureReason
) -> None:
    """Plan-class stops on implement mark the plan failed and sum failed tokens (#5603)."""
    outcomes = plan_outcome(
        [_stage(1, 101, hours=0)],
        [_impl(1, "stopped", hours=1, failure_class=failure_class, tokens=36_200_000)],
        [_plan_pr(101)],
    )

    assert len(outcomes) == 1
    assert (outcomes[0].status, outcomes[0].reason, outcomes[0].tokens) == (
        PlanOutcomeStatus.FAILURE,
        expected_reason.value,
        36_200_000,
    )


def test_open_plan_without_signals_returns_open() -> None:
    """An open plan pull request without failure labels or implement lines is open (#5603)."""
    outcomes = plan_outcome([_stage(1, 101)], [], [_plan_pr(101)])

    assert len(outcomes) == 1
    assert outcomes[0].status is PlanOutcomeStatus.OPEN


def test_latest_stage_line_joins_implement_line() -> None:
    """An implement line joins to the latest prior stage line of the same item (#5603)."""
    outcomes = plan_outcome(
        [_stage(1, 100, hours=0), _stage(1, 101, hours=1)],
        [_impl(1, "drafted", hours=2, pull=202)],
        [_plan_pr(100), _plan_pr(101), _delivery_pr(202, state=PullState.MERGED)],
    )
    by_plan = {o.plan: o for o in outcomes}

    assert (by_plan[100].status, by_plan[101].status) == (
        PlanOutcomeStatus.OPEN,
        PlanOutcomeStatus.SUCCESS,
    )


def test_funnel_counts_and_report_integration(monkeypatch: pytest.MonkeyPatch) -> None:
    """`plan_funnel` counts attempts vs unique PRs and `build_grade_report` + `render_grade_report`
    report JSON `plan_outcome` and text lines with zero model calls (#5603)."""

    def _forbid_model(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("model client must not be called")

    monkeypatch.setattr(LLMClient, "chat", _forbid_model)

    attempts = [_stage(1, 101), _stage(1, 101, hours=1), _stage(2, 102), _stage(3, 103)]
    outcomes = plan_outcome(
        attempts,
        [
            _impl(1, "drafted", hours=2, pull=201),
            _impl(2, "stopped", hours=2, failure_class="outside_plan", tokens=36_200_000),
        ],
        [_plan_pr(101), _delivery_pr(201), _plan_pr(102), _plan_pr(103)],
    )
    funnel = plan_funnel(attempts, outcomes)

    assert (
        funnel.attempts,
        funnel.plan_pull_requests,
        funnel.plans_that_build,
        funnel.failures,
        funnel.open,
        funnel.tokens,
    ) == (4, 3, 1, 1, 1, 36_200_000)

    from devops_cli.models.prometheus import PrometheusQueryResult, PrometheusSeries

    parsed_answers: dict[str, PrometheusQueryResult] = {
        query.key: PrometheusQueryResult(status="success", series=[])
        for query in plan_grade_queries(GradeWindow.D7)
    }
    parsed_answers[f"{GradeQueryKind.COUNTS}@{GradeWindow.D7}"] = PrometheusQueryResult(
        status="success",
        series=[
            PrometheusSeries(
                labels={
                    "roadmap_job": RoadmapJob.STAGE.value,
                    "repo": GRADES_REPO,
                    "version": "1",
                    "success": "true",
                    "infra": "false",
                },
                value="2",
            )
        ],
    )
    single_funnel = plan_funnel(
        [_stage(1, 101), _stage(2, 102)],
        plan_outcome(
            [_stage(1, 101), _stage(2, 102)],
            [
                _impl(1, "drafted", hours=1, pull=201),
                _impl(2, "stopped", hours=1, failure_class="outside_plan", tokens=36_200_000),
            ],
            [_plan_pr(101), _delivery_pr(201), _plan_pr(102)],
        ),
    )

    report = build_grade_report(
        GradeWindow.D7,
        None,
        LOKI_URL,
        parsed_answers,
        plan_outcomes={GRADES_REPO: single_funnel},
    )
    stage_row = next(
        row for row in report.workflows if row.job == RoadmapJob.STAGE and row.repo == GRADES_REPO
    )
    assert stage_row.plan_outcome is not None
    assert (
        stage_row.plan_outcome.plans_that_build,
        stage_row.plan_outcome.failures,
        stage_row.plan_outcome.tokens,
    ) == (1, 1, 36_200_000)

    rendered = render_grade_report(report)
    assert "Plans that build 1/2" in rendered
    assert "Failed implement tokens 36200000" in rendered


def test_stage_plan_query_captures_plan_and_groups_by_plan() -> None:
    """`stage_plan_query` extracts `plan` and groups `by (plan)` (#5603)."""
    query = stage_plan_query(GradeWindow.D7)
    assert r"plan=(?P<plan>\S+)" in query
    assert "by (plan)" in query

    scoped = stage_plan_query(GradeWindow.D7, repo=RepoRef(GRADES_REPO))
    assert f"repo=~`(?i){GRADES_REPO}`" in scoped


def test_the_plan_reads_take_the_lines_of_the_container_main(web: WebFake) -> None:
    """The stage Workflow and the sweep write their lines in the container `main`, so both reads
    of the plan funnel take the selector of the job grades (#11250)."""
    line = f"{LINE_PREFIX} job=stage repo={GRADES_REPO} item=#4 result=staged plan=77 version=1"
    loki = LokiFake()
    loki.push(ARGO_STEP_STREAM, json.dumps({"message": line}))
    empty = {"status": "success", "data": {"resultType": "streams", "result": []}}
    web.serve(lambda _request: httpx2.Response(200, json=empty))

    read_plan_attempt_lines(GradeWindow.D7, None, LOKI_URL, end=_T0)

    counts = loki.query(stage_plan_query(GradeWindow.D7))
    assert [(row["metric"], row["value"][1]) for row in counts] == [({"plan": "77"}, "1")]
    [request] = web.sent
    sent = request.url.params["query"]
    assert sent.startswith(RESULT_LINE_SELECTOR)
    for other in ("implement", "retitle"):
        loki.push(ARGO_STEP_STREAM, line.replace("job=stage", f"job={other}"))
    [taken] = loki.query(f"sum by (container) (count_over_time({sent} [7d]))")
    assert taken["value"][1] == "2"


def test_plan_outcomes_by_repo_and_read_plan_attempt_lines(web: WebFake) -> None:
    """`plan_outcomes_by_repo` groups summaries per repo and `read_plan_attempt_lines` decodes JSON
    and plain result lines from Loki `query_range` (#5603)."""
    by_repo = plan_outcomes_by_repo(
        [_stage(1, 101), _stage(2, 102)],
        [_impl(1, "drafted", hours=1, pull=201)],
        [_delivery_pr(201)],
    )
    assert by_repo[GRADES_REPO].plans_that_build == 1
    assert by_repo[GRADES_REPO].open == 1

    stage_json = json.dumps(
        {"message": "roadmap job result: job=stage repo=example/app item=#4 result=staged plan=77"}
    )
    impl_plain = (
        "roadmap job result: job=implement repo=example/app item=#4 "
        "result=stopped class=outside_plan pull=- tokens=4200"
    )
    ignored = "unrelated log line"
    missing_item = "roadmap job result: job=stage repo=none item=bad result=staged"

    web.serve(
        lambda request: (
            httpx2.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "resultType": "streams",
                        "result": [
                            {
                                "stream": {"container": "service"},
                                "values": [
                                    ["1731542400000000000", stage_json],
                                    ["1731546000000000000", impl_plain],
                                    ["1731546100", ignored],
                                    ["1731546200", missing_item],
                                ],
                            }
                        ],
                    },
                },
            )
            if request.url.path == "/loki/api/v1/query_range"
            else None
        )
    )

    stages, impls = read_plan_attempt_lines(
        GradeWindow.D7,
        RepoRef(GRADES_REPO),
        LOKI_URL,
        end=_T0 + timedelta(hours=4),
    )
    assert len(stages) == 1
    assert (stages[0].item, stages[0].plan) == (4, 77)
    assert len(impls) == 1
    assert (impls[0].result, impls[0].failure_class, impls[0].pull, impls[0].tokens) == (
        "stopped",
        "outside_plan",
        None,
        4200,
    )
