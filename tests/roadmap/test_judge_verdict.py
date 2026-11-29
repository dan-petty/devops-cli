"""Tests for resolving `refine_judge` verdicts by whether they hold (#5905)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import httpx2
import pytest

from devops_cli.exceptions.git import GitHubUnreadError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.models.prometheus import PrometheusQueryResult, PrometheusSeries
from devops_cli.roadmap.job_grade import MIN_ATTEMPTS, JobGrade, measure_grade
from devops_cli.roadmap.job_grade_report import (
    GradeQueryKind,
    GradeWindow,
    build_grade_report,
    grade_report,
    plan_grade_queries,
    render_grade_report,
)
from devops_cli.roadmap.job_result import RoadmapJob
from devops_cli.roadmap.judge_verdict import (
    ItemLabelEvent,
    JudgeOutcome,
    JudgeOutcomeRead,
    JudgeVerdictRecord,
    JudgeVerdictSummary,
    read_item_label_events,
    resolve_judge_outcomes,
)
from devops_cli.roadmap.stores.store import JudgeVerdict
from tests.support.roadmap_job_grades import LOKI_URL

if TYPE_CHECKING:
    from tests.support.fakes.http import WebFake

_T0 = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
_H1 = "a" * 64
_H2 = "b" * 64


def _record(
    item: int,
    verdict: JudgeVerdict,
    minutes: int,
    *,
    body_hash: str | None = _H1,
    repo: str | None = "example/app",
) -> JudgeVerdictRecord:
    return JudgeVerdictRecord(
        repo=repo,
        item=item,
        verdict=verdict,
        at=_T0 + timedelta(minutes=minutes),
        body_hash=body_hash,
    )


def _label(
    item: int,
    label: str,
    minutes: int,
    *,
    repo: str | None = "example/app",
) -> ItemLabelEvent:
    return ItemLabelEvent(
        repo=repo,
        item=item,
        label=label,
        at=_T0 + timedelta(minutes=minutes),
    )


def _judge_answers(approved: int, refused: int) -> dict[str, PrometheusQueryResult]:
    series: list[PrometheusSeries] = []
    if approved:
        series.append(
            PrometheusSeries(
                labels={
                    "roadmap_job": RoadmapJob.REFINE_JUDGE.value,
                    "repo": "example/app",
                    "version": "1",
                    "success": "true",
                    "infra": "false",
                },
                value=str(approved),
            )
        )
    if refused:
        series.append(
            PrometheusSeries(
                labels={
                    "roadmap_job": RoadmapJob.REFINE_JUDGE.value,
                    "repo": "example/app",
                    "version": "1",
                    "success": "false",
                    "infra": "false",
                },
                value=str(refused),
            )
        )
    counts_key = f"{GradeQueryKind.COUNTS}@{GradeWindow.H24}"
    answers: dict[str, PrometheusQueryResult] = {
        q.key: PrometheusQueryResult(status="success", series=[])
        for q in plan_grade_queries(GradeWindow.H24)
    }
    answers[counts_key] = PrometheusQueryResult(status="success", series=series)
    return answers


def test_verdict_with_no_later_record_is_open() -> None:
    """A verdict with no later roadmap record of its item resolves to `open`."""
    rec = _record(5905, JudgeVerdict.APPROVED, 0)
    assert resolve_judge_outcomes([rec], []) == [(rec, JudgeOutcome.OPEN)]


def test_approved_verdict_is_held_by_later_planned_label() -> None:
    """An approval followed by a `status/planned` label event of the same item is `held`."""
    rec = _record(5905, JudgeVerdict.APPROVED, 0)
    events = [_label(5905, "status/planned", 10)]
    assert resolve_judge_outcomes([rec], events) == [(rec, JudgeOutcome.HELD)]


def test_approved_verdict_is_not_held_by_return_or_different_body_refusal() -> None:
    """An approval followed by `status/new` or a different-body refusal before `status/planned`
    resolves to `not_held`."""
    by_return = _record(5905, JudgeVerdict.APPROVED, 0, body_hash=_H1)
    by_refusal = _record(5906, JudgeVerdict.APPROVED, 0, body_hash=_H1)
    later_refusal = _record(5906, JudgeVerdict.REFUSED, 5, body_hash=_H2)
    events = [
        _label(5905, "status/new", 10),
        _label(5906, "status/planned", 20),
    ]
    outcomes = resolve_judge_outcomes([by_return, by_refusal, later_refusal], events)
    assert outcomes == [
        (by_return, JudgeOutcome.NOT_HELD),
        (by_refusal, JudgeOutcome.NOT_HELD),
        (later_refusal, JudgeOutcome.OPEN),
    ]


def test_refused_verdict_is_held_by_return_or_changed_approval_and_not_held_by_same_body() -> None:
    """A refusal is `held` on `status/new` or later approval with a different hash, and
    `not_held` when a later approval reviews the same body hash."""
    held_return = _record(5905, JudgeVerdict.REFUSED, 0, body_hash=_H1)
    held_changed = _record(5906, JudgeVerdict.REFUSED, 0, body_hash=_H1)
    later_changed_ok = _record(5906, JudgeVerdict.APPROVED, 10, body_hash=_H2)
    not_held_same = _record(5907, JudgeVerdict.REFUSED, 0, body_hash=_H1)
    later_same_ok = _record(5907, JudgeVerdict.APPROVED, 10, body_hash=_H1)
    events = [_label(5905, "status/new", 5)]

    outcomes = resolve_judge_outcomes(
        [held_return, held_changed, later_changed_ok, not_held_same, later_same_ok],
        events,
    )
    assert outcomes == [
        (held_return, JudgeOutcome.HELD),
        (held_changed, JudgeOutcome.HELD),
        (later_changed_ok, JudgeOutcome.OPEN),
        (not_held_same, JudgeOutcome.NOT_HELD),
        (later_same_ok, JudgeOutcome.OPEN),
    ]


def test_resolver_uses_no_model_client() -> None:
    """Outcome resolution runs deterministically on fixed records with no model call."""
    records = [
        _record(1, JudgeVerdict.APPROVED, 0, body_hash=_H1),
        _record(2, JudgeVerdict.REFUSED, 0, body_hash=_H1),
        _record(2, JudgeVerdict.APPROVED, 15, body_hash=_H2),
    ]
    events = [_label(1, "status/planned", 10)]
    resolved = resolve_judge_outcomes(records, events)
    assert [outcome for _, outcome in resolved] == [
        JudgeOutcome.HELD,
        JudgeOutcome.HELD,
        JudgeOutcome.OPEN,
    ]


def test_ratio_excludes_open_verdicts_while_counting_attempts_toward_min_attempts() -> None:
    """`measure_grade` uses closed verdicts (`ratio_attempts`) for the ratio and total `attempts`
    for the 30-attempt minimum."""
    two_of_three = measure_grade(attempts=3, successes=2, first_pass=None, ratio_attempts=3)
    assert two_of_three.ratio == pytest.approx(0.6667)

    one_of_two = measure_grade(attempts=4, successes=1, first_pass=None, ratio_attempts=2)
    assert one_of_two.attempts == 4
    assert one_of_two.ratio == pytest.approx(0.5)

    enough_attempts = measure_grade(
        attempts=MIN_ATTEMPTS,
        successes=1,
        first_pass=None,
        ratio_attempts=2,
    )
    assert enough_attempts.attempts == MIN_ATTEMPTS
    assert enough_attempts.ratio == pytest.approx(0.5)
    assert enough_attempts.grade == JobGrade.COIN_FLIP


def test_report_scores_judge_by_held_verdicts_and_renders_approval_refusal_counts() -> None:
    """`build_grade_report` and `render_grade_report` score `refine_judge` by held verdicts,
    leave open verdicts out of the ratio, and render `approved=N` and `refused=M`."""
    records = [
        _record(101, JudgeVerdict.APPROVED, 0, body_hash=_H1),
        _record(102, JudgeVerdict.APPROVED, 5, body_hash=_H1),
        _record(103, JudgeVerdict.APPROVED, 10, body_hash=_H1),
        _record(104, JudgeVerdict.REFUSED, 15, body_hash=_H1),
        _record(105, JudgeVerdict.REFUSED, 20, body_hash=_H1),
    ]
    events = [
        _label(101, "status/planned", 30),  # approved -> held
        _label(102, "status/new", 30),  # approved -> not_held
        # 103 approved -> open
        _label(104, "status/new", 30),  # refused -> held
        # 105 refused -> open
    ]
    report = build_grade_report(
        GradeWindow.H24,
        None,
        LOKI_URL,
        _judge_answers(approved=3, refused=2),
        judge_outcomes=JudgeOutcomeRead(records=records, label_events=events),
    )
    row = next(r for r in report.workflows if r.job == RoadmapJob.REFINE_JUDGE)

    assert row.measure.attempts == 5
    assert row.measure.successes == 2
    assert row.measure.ratio == pytest.approx(0.6667)
    assert row.judge_verdicts == JudgeVerdictSummary(
        approved=3,
        refused=2,
        held=2,
        not_held=1,
        open=2,
    )
    rendered = render_grade_report(report)
    assert "approved=3" in rendered
    assert "refused=2" in rendered


class _FakeGraphQL:
    """Minimal GraphQL client returning scripted label timeline nodes."""

    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, dict[str, Any] | None]] = []

    def graphql(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append((query, variables))
        return self._responses.pop(0)


def test_read_item_label_events_filters_to_planned_and_new() -> None:
    """GraphQL timeline reader keeps `status/planned` and `status/new` events."""
    fake = _FakeGraphQL(
        [
            {
                "data": {
                    "repository": {
                        "issue": {
                            "timelineItems": {
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                                "nodes": [
                                    {
                                        "createdAt": "2026-11-16T12:10:00Z",
                                        "label": {"name": "status/ready"},
                                    },
                                    {
                                        "createdAt": "2026-11-16T12:20:00Z",
                                        "label": {"name": "status/planned"},
                                    },
                                    {
                                        "createdAt": "2026-11-16T12:30:00Z",
                                        "label": {"name": "status/new"},
                                    },
                                ],
                            }
                        }
                    }
                }
            }
        ]
    )
    events = read_item_label_events(fake, [("example/app", 5905)], since=_T0 - timedelta(hours=1))
    assert [(e.item, e.label) for e in events] == [
        (5905, "status/planned"),
        (5905, "status/new"),
    ]


def test_grade_report_reads_judge_lines_from_loki_and_timelines_when_judge_ran(
    web: WebFake,
) -> None:
    """`grade_report` queries Loki log lines and GraphQL item timelines when `refine_judge` has
    attempts in the window."""
    queries = {q.expr: q.key for q in plan_grade_queries(GradeWindow.H24)}
    counts_key = f"{GradeQueryKind.COUNTS}@{GradeWindow.H24}"
    judge_line = json.dumps(
        {
            "roadmap_job": "refine_judge",
            "repo": "example/app",
            "item": 5905,
            "result": "refused",
            "body_hash": _H1,
        }
    )

    def answer(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path == "/loki/api/v1/query":
            key = queries.get(request.url.params.get("query", ""))
            series = (
                [
                    {
                        "metric": {
                            "roadmap_job": "refine_judge",
                            "repo": "example/app",
                            "version": "1",
                            "success": "false",
                            "infra": "false",
                        },
                        "value": [0, "1"],
                    }
                ]
                if key == counts_key
                else []
            )
            return httpx2.Response(
                200, json={"status": "success", "data": {"resultType": "vector", "result": series}}
            )
        if request.url.path == "/loki/api/v1/query_range":
            return httpx2.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "resultType": "streams",
                        "result": [
                            {
                                "stream": {"roadmap_job": "refine_judge", "repo": "example/app"},
                                "values": [[str(int(_T0.timestamp() * 1_000_000_000)), judge_line]],
                            }
                        ],
                    },
                },
            )
        return None

    web.serve(answer)
    fake_gh = _FakeGraphQL(
        [
            {
                "data": {
                    "repository": {
                        "issue": {
                            "timelineItems": {
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                                "nodes": [
                                    {
                                        "createdAt": "2026-11-16T12:20:00Z",
                                        "label": {"name": "status/new"},
                                    }
                                ],
                            }
                        }
                    }
                }
            }
        ]
    )

    report = grade_report(
        GradeWindow.H24,
        None,
        LOKI_URL,
        now=_T0 + timedelta(hours=1),
        reads=fake_gh,
    )
    row = next(r for r in report.workflows if r.job == RoadmapJob.REFINE_JUDGE)

    assert row.measure.attempts == 1
    assert row.measure.successes == 1
    assert row.measure.ratio == 1.0
    assert row.judge_verdicts == JudgeVerdictSummary(
        approved=0, refused=1, held=1, not_held=0, open=0
    )


def test_loki_line_parsing_handles_plain_and_json_wrapped_lines(web: WebFake) -> None:
    """`read_judge_records_from_loki` parses plain `job=refine_judge` lines, JSON `message`
    wrappers, ISO timestamps, and filters by repository."""
    from devops_cli.roadmap.job_result import LINE_PREFIX
    from devops_cli.roadmap.judge_verdict import read_judge_records_from_loki

    plain = (
        f"{LINE_PREFIX} job=refine_judge repo=example/app item=#42 result=approved body_hash={_H1}"
    )
    wrapped = json.dumps(
        {
            "message": f"{LINE_PREFIX} job=refine_judge repo=example/app item=#43 result=refused body_hash={_H2}"
        }
    )
    ignored = json.dumps(
        {"message": f"{LINE_PREFIX} job=refine repo=example/app item=#44 result=ready"}
    )

    def answer(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path != "/loki/api/v1/query_range":
            return None
        return httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "resultType": "streams",
                    "result": [
                        {
                            "stream": {},
                            "values": [
                                [str(int(_T0.timestamp() * 1_000_000_000)), plain],
                                ["2026-11-16T12:05:00Z", wrapped],
                                ["2026-11-16T12:06:00Z", ignored],
                            ],
                        }
                    ],
                },
            },
        )

    web.serve(answer)
    records = read_judge_records_from_loki(
        timedelta(hours=24),
        RepoRef("example/app"),
        LOKI_URL,
        end=_T0 + timedelta(hours=1),
        selector='{namespace="devops"}',
        line_prefix=LINE_PREFIX,
    )
    assert [(r.item, r.verdict, r.body_hash) for r in records] == [
        (42, JudgeVerdict.APPROVED, _H1),
        (43, JudgeVerdict.REFUSED, _H2),
    ]


def test_timeline_reader_paginates_and_raises_on_graphql_errors() -> None:
    """`read_item_label_events` follows cursors, skips missing issues, and raises
    `GitHubUnreadError` on GraphQL errors."""
    paginated = _FakeGraphQL(
        [
            {
                "data": {
                    "repository": {
                        "issue": {
                            "timelineItems": {
                                "pageInfo": {"hasNextPage": True, "endCursor": "c1"},
                                "nodes": [
                                    {
                                        "createdAt": "2026-11-16T12:15:00Z",
                                        "label": {"name": "status/planned"},
                                    }
                                ],
                            }
                        }
                    }
                }
            },
            {
                "data": {
                    "repository": {
                        "issue": {
                            "timelineItems": {
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                                "nodes": [
                                    {
                                        "createdAt": "2026-11-16T12:25:00Z",
                                        "label": {"name": "status/new"},
                                    }
                                ],
                            }
                        }
                    }
                }
            },
            {"data": {"repository": {"issue": None}}},
        ]
    )
    events = read_item_label_events(
        paginated,
        [("example/app", 1), ("example/app", 2)],
        since=_T0,
    )
    assert [(e.item, e.label) for e in events] == [
        (1, "status/planned"),
        (1, "status/new"),
    ]

    failing = _FakeGraphQL([{"errors": [{"message": "forbidden"}]}])
    with pytest.raises(GitHubUnreadError, match="forbidden"):
        read_item_label_events(failing, [("example/app", 1)], since=_T0)


def test_build_grade_report_empty_judge_records_and_github_error(
    web: WebFake,
) -> None:
    """Empty judge outcomes fall back cleanly to raw counts, and `grade_report` surfaces
    `GitHubUnreadError` in `verdict_error`."""
    empty_report = build_grade_report(
        GradeWindow.H24,
        None,
        LOKI_URL,
        _judge_answers(approved=2, refused=0),
        judge_outcomes=JudgeOutcomeRead(records=[], label_events=[]),
    )
    row = next(r for r in empty_report.workflows if r.job == RoadmapJob.REFINE_JUDGE)
    assert row.judge_verdicts is None
    assert row.measure.successes == 2

    extra_repo_report = build_grade_report(
        GradeWindow.H24,
        None,
        LOKI_URL,
        {
            q.key: PrometheusQueryResult(status="success", series=[])
            for q in plan_grade_queries(GradeWindow.H24)
        },
        judge_outcomes=JudgeOutcomeRead(
            records=[_record(5905, JudgeVerdict.APPROVED, 0, repo="example/other")],
            label_events=[],
        ),
    )
    assert any(
        r.job == RoadmapJob.REFINE_JUDGE and r.repo == "example/other"
        for r in extra_repo_report.workflows
    )

    queries = {q.expr: q.key for q in plan_grade_queries(GradeWindow.H24)}
    counts_key = f"{GradeQueryKind.COUNTS}@{GradeWindow.H24}"

    judge_line = json.dumps(
        {
            "roadmap_job": "refine_judge",
            "repo": "example/app",
            "item": 5905,
            "result": "approved",
            "body_hash": _H1,
        }
    )

    def answer(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path == "/loki/api/v1/query_range":
            return httpx2.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "resultType": "streams",
                        "result": [
                            {
                                "stream": {"roadmap_job": "refine_judge", "repo": "example/app"},
                                "values": [[str(int(_T0.timestamp() * 1_000_000_000)), judge_line]],
                            }
                        ],
                    },
                },
            )
        if request.url.path != "/loki/api/v1/query":
            return None
        key = queries.get(request.url.params.get("query", ""))
        series = (
            [
                {
                    "metric": {
                        "roadmap_job": "refine_judge",
                        "repo": "example/app",
                        "version": "1",
                        "success": "true",
                        "infra": "false",
                    },
                    "value": [0, "1"],
                }
            ]
            if key == counts_key
            else []
        )
        return httpx2.Response(
            200, json={"status": "success", "data": {"resultType": "vector", "result": series}}
        )

    web.serve(answer)
    errored = grade_report(
        GradeWindow.H24,
        None,
        LOKI_URL,
        now=_T0 + timedelta(hours=1),
        reads=_FakeGraphQL([{"errors": [{"message": "timeline unavailable"}]}]),
    )
    assert errored.verdict_error is not None
    assert "timeline unavailable" in errored.verdict_error
