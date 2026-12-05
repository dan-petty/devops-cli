"""Tests for the item cohort funnel report (`devops roadmap eval funnel`, #5494)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from graphql import (
    DocumentNode,
    FieldNode,
    OperationDefinitionNode,
    VariableNode,
    Visitor,
    parse,
    visit,
)

from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.job_funnel import (
    _NODE_TIMELINE_QUERY,
    _SEARCH_QUERY,
    FunnelItem,
    FunnelPath,
    FunnelPull,
    _window_search,
    build_funnel_report,
    parse_issue_timeline,
    plan_funnel_queries,
    read_repo_funnel_items,
    render_funnel_report,
)
from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.http import WebFake
from tests.support.fakes.loki import LokiFake
from tests.support.roadmap_funnel import (
    SEARCH_LIMIT,
    cross_reference,
    issue_node,
    label_event,
    ready_event,
    searches,
    serve_search,
    source_pull,
    stamp,
    timeline,
)
from tests.support.roadmap_job_grades import (
    LOKI_URL,
    SERVICE_STREAM,
    STAGE_STREAM,
    hold_graphql_quota,
)

_REPO = "example/app"
_OTHER_REPO = "example/tools"
# The name of `_REPO` before a rename. GitHub answers a request for it with the data of `_REPO`.
_OLD_REPO = "example/old-app"
_SINCE = datetime(2026, 11, 1, tzinfo=UTC)
_UNTIL = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
_NOW = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
_API = "https://api.github.com"
_GRAPHQL_REQUEST = f"POST {_API}/graphql"


def _ts(year: int, month: int, day: int, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def _labeled(at: datetime, name: str) -> dict[str, Any]:
    return {"event": "labeled", "created_at": at.isoformat(), "label": {"name": name}}


def _unlabeled(at: datetime, name: str) -> dict[str, Any]:
    return {"event": "unlabeled", "created_at": at.isoformat(), "label": {"name": name}}


def _cross_ref_pr(
    number: int,
    title: str,
    *,
    created_at: datetime,
    head_ref: str,
    state: str = "closed",
    draft: bool = False,
    merged_at: datetime | None = None,
    ready_at: datetime | None = None,
) -> dict[str, Any]:
    return {
        "event": "cross-referenced",
        "created_at": created_at.isoformat(),
        "source": {
            "type": "issue",
            "issue": {
                "number": number,
                "title": title,
                "state": state,
                "draft": draft,
                "created_at": created_at.isoformat(),
                "head": {"ref": head_ref},
                "ready_at": ready_at.isoformat() if ready_at is not None else None,
                "pull_request": {
                    "url": f"https://api.github.com/repos/{_REPO}/pulls/{number}",
                    "merged_at": merged_at.isoformat() if merged_at is not None else None,
                },
            },
        },
    }


def _step(cohort: Any, name: str, *, path: FunnelPath | None = None) -> Any:
    return next(s for s in cohort.steps if s.step == name and s.path == path)


def _ready_item(number: int, asked: str = _REPO) -> FunnelItem:
    """The item that `_serve_ready_item` gives, with no pull request."""
    return FunnelItem(
        repo=asked,
        number=number,
        created_at=_ts(2026, 11, 17, 9),
        new_at=_ts(2026, 11, 17, 10),
        ready_at=_ts(2026, 11, 17, 11),
        cohort="2026-W47",
        state="open",
    )


def _serve_ready_item(
    api: GitHubApiFake,
    number: int,
    *references: dict[str, Any],
    closing_pulls: Sequence[int] = (),
) -> None:
    """Give the search one item that became Ready on 2026-11-17, with `references` in its
    timeline."""
    serve_search(
        api,
        [
            issue_node(
                number,
                created_at=_ts(2026, 11, 17, 9),
                updated_at=_ts(2026, 11, 18, 12),
                events=[
                    label_event(_ts(2026, 11, 17, 10), "status/new"),
                    label_event(_ts(2026, 11, 17, 11), "status/ready"),
                    *references,
                ],
                closing_pulls=closing_pulls,
            )
        ],
    )


def test_latest_ready_after_unlabeled_cancellation_uses_new_iso_week() -> None:
    """An unlabeled `status/ready` cancels an earlier Ready event; re-readying in week 47 places
    the item once in week 47 and never in week 45."""
    events = [
        _labeled(_ts(2026, 11, 3, 9), "status/new"),
        _labeled(_ts(2026, 11, 3, 12), "status/ready"),  # ISO week 45
        _unlabeled(_ts(2026, 11, 9, 10), "status/ready"),
        _labeled(_ts(2026, 11, 17, 10), "status/new"),
        _labeled(_ts(2026, 11, 17, 14), "status/ready"),  # ISO week 47
    ]
    item = parse_issue_timeline(
        _REPO, 101, created_at=_ts(2026, 11, 3, 8), state="open", events=events
    )
    assert item is not None
    assert item.cohort == "2026-W47"

    report = build_funnel_report([item], since=_SINCE, until=_NOW, loki_url=LOKI_URL, repos=[_REPO])

    assert [c.cohort for c in report.cohorts] == ["2026-W47"]
    assert report.cohorts[0].items_count == 1
    step1 = _step(report.cohorts[0], "New (placed) to Ready")
    assert step1.n == 1
    assert step1.median_seconds == 4 * 3600.0


def test_forward_status_transition_keeps_ready_cohort() -> None:
    """When `write_status` replaces `status/ready` with `status/in-progress`, the unlabel is a
    forward progression rather than cancellation."""
    events = [
        _labeled(_ts(2026, 11, 18, 8), "status/new"),
        _labeled(_ts(2026, 11, 18, 9), "status/ready"),  # ISO week 47
        _unlabeled(_ts(2026, 11, 18, 10), "status/ready"),
        _labeled(_ts(2026, 11, 18, 10), "status/in-progress"),
    ]
    item = parse_issue_timeline(
        _REPO, 102, created_at=_ts(2026, 11, 18, 7), state="open", events=events
    )
    assert item is not None
    assert (item.cohort, item.ready_at) == ("2026-W47", _ts(2026, 11, 18, 9))


def test_continue_path_uses_plan_open_step_not_g1_merged_step() -> None:
    """Same head branch on plan and delivery PR selects path `continue`."""
    branch = "docs/openspec/5494-eval-funnel"
    events = [
        _labeled(_ts(2026, 11, 17, 10), "status/new"),
        _labeled(_ts(2026, 11, 17, 11), "status/ready"),
        _cross_ref_pr(
            200,
            "docs(spec): plan #5494 eval funnel",
            created_at=_ts(2026, 11, 17, 12),
            head_ref=branch,
            state="closed",
            merged_at=None,
        ),
        _cross_ref_pr(
            201,
            "feat(roadmap): eval funnel",
            created_at=_ts(2026, 11, 17, 13),
            head_ref=branch,
            state="closed",
            draft=False,
            ready_at=_ts(2026, 11, 17, 14),
            merged_at=_ts(2026, 11, 17, 16),
        ),
    ]
    item = parse_issue_timeline(
        _REPO, 5494, created_at=_ts(2026, 11, 17, 9), state="closed", events=events
    )
    assert item is not None
    assert item.path is FunnelPath.CONTINUE

    report = build_funnel_report([item], since=_SINCE, until=_NOW, loki_url=LOKI_URL, repos=[_REPO])
    cohort = report.cohorts[0]
    cont_step = _step(cohort, "plan PR open to ready delivery PR", path=FunnelPath.CONTINUE)
    g1_step = _step(cohort, "plan PR merged to ready delivery PR", path=FunnelPath.G1)
    assert (cont_step.n, cont_step.passed, cont_step.median_seconds) == (1, 1, 2 * 3600.0)
    assert (g1_step.n, g1_step.passed, g1_step.in_progress) == (0, 0, 0)


def test_g1_path_tracks_plan_merged_to_ready_delivery_pr() -> None:
    """Distinct branches with merged plan PR select path `G1`."""
    events = [
        _labeled(_ts(2026, 11, 17, 10), "status/new"),
        _labeled(_ts(2026, 11, 17, 11), "status/ready"),
        _cross_ref_pr(
            300,
            "docs(spec): plan #5494 eval funnel",
            created_at=_ts(2026, 11, 17, 12),
            head_ref="docs/openspec/5494-eval-funnel",
            merged_at=_ts(2026, 11, 17, 13),
        ),
        _cross_ref_pr(
            301,
            "feat(roadmap): eval funnel",
            created_at=_ts(2026, 11, 17, 14),
            head_ref="feat/5494-eval-funnel",
            draft=False,
            ready_at=_ts(2026, 11, 17, 15),
            merged_at=_ts(2026, 11, 17, 17),
        ),
    ]
    item = parse_issue_timeline(
        _REPO, 5495, created_at=_ts(2026, 11, 17, 9), state="closed", events=events
    )
    assert item is not None
    assert item.path is FunnelPath.G1

    report = build_funnel_report([item], since=_SINCE, until=_NOW, loki_url=LOKI_URL, repos=[_REPO])
    cohort = report.cohorts[0]
    g1_step = _step(cohort, "plan PR merged to ready delivery PR", path=FunnelPath.G1)
    merge_step = _step(cohort, "ready delivery PR to merge", path=FunnelPath.G1)
    assert (g1_step.n, g1_step.passed, g1_step.median_seconds) == (1, 1, 2 * 3600.0)
    assert (merge_step.n, merge_step.passed, merge_step.median_seconds) == (1, 1, 2 * 3600.0)


def _item_ready_to_plan(
    number: int, *, passed_seconds: float | None, state: str = "open"
) -> FunnelItem:
    ready_at = _ts(2026, 11, 17, 10)
    plan_pr = (
        FunnelPull(
            number=1000 + number,
            title=f"docs(spec): plan #{number} item",
            head_ref=f"docs/openspec/{number}-item",
            state="open",
            draft=False,
            created_at=ready_at + timedelta(seconds=passed_seconds),
        )
        if passed_seconds is not None
        else None
    )
    return FunnelItem(
        repo=_REPO,
        number=number,
        created_at=ready_at - timedelta(hours=1),
        new_at=ready_at - timedelta(minutes=30),
        ready_at=ready_at,
        cohort="2026-W47",
        state=state,
        plan_pr=plan_pr,
    )


def test_step_measures_wilson_bounds_smallest_change_and_quantiles() -> None:
    """Eight passes out of ten completed items yield known Wilson interval, MDE, median, and p90."""
    durations = [100.0, 200.0, 300.0, 400.0, 500.0, 600.0, 700.0, 800.0]
    items = [
        _item_ready_to_plan(i + 1, passed_seconds=d, state="closed")
        for i, d in enumerate(durations)
    ]
    items += [_item_ready_to_plan(9, passed_seconds=None, state="closed")]
    items += [_item_ready_to_plan(10, passed_seconds=None, state="closed")]

    report = build_funnel_report(items, since=_SINCE, until=_NOW, loki_url=LOKI_URL, repos=[_REPO])
    step = _step(report.cohorts[0], "Ready to plan PR open")

    assert (step.n, step.passed, step.in_progress) == (10, 8, 0)
    assert step.share == pytest.approx(0.8)
    assert step.wilson_lower == pytest.approx(0.490, abs=0.001)
    assert step.wilson_upper == pytest.approx(0.943, abs=0.001)
    assert step.smallest_change == pytest.approx(0.227, abs=0.001)
    assert step.median_seconds == pytest.approx(450.0)
    assert step.p90_seconds == pytest.approx(730.0)


def test_young_open_item_counts_as_in_progress_outside_share() -> None:
    """An open item younger than window p90 increments `in_progress` and stays out of `n`."""
    passed_ready = _ts(2026, 11, 10, 10)  # ISO week 46: sets window p90 = 1000s
    passed = FunnelItem(
        repo=_REPO,
        number=1,
        created_at=passed_ready - timedelta(hours=1),
        new_at=passed_ready - timedelta(hours=1),
        ready_at=passed_ready,
        cohort="2026-W46",
        state="open",
        plan_pr=FunnelPull(
            number=50,
            title="docs(spec): plan #1 passed",
            head_ref="docs/openspec/1-passed",
            state="open",
            draft=False,
            created_at=passed_ready + timedelta(seconds=1000),
        ),
    )
    now = _ts(2026, 11, 18, 12)
    young = FunnelItem(
        repo=_REPO,
        number=2,
        created_at=now - timedelta(seconds=500),
        new_at=now - timedelta(seconds=500),
        ready_at=now - timedelta(seconds=300),  # age 300s < p90 1000s (week 47)
        cohort="2026-W47",
        state="open",
    )
    stale = FunnelItem(
        repo=_REPO,
        number=3,
        created_at=now - timedelta(seconds=3000),
        new_at=now - timedelta(seconds=3000),
        ready_at=now - timedelta(seconds=2000),  # age 2000s >= p90 1000s (week 47)
        cohort="2026-W47",
        state="open",
    )

    report = build_funnel_report(
        [passed, young, stale], since=_SINCE, until=now, loki_url=LOKI_URL, repos=[_REPO]
    )
    w47 = next(c for c in report.cohorts if c.cohort == "2026-W47")
    step = _step(w47, "Ready to plan PR open")

    assert (step.in_progress, step.n, step.passed, step.failed) == (1, 1, 0, 1)
    assert step.share == 0.0


def test_loki_tokens_cost_and_missing_result_line_counts(
    caplog: pytest.LogCaptureFixture, web: WebFake
) -> None:
    """Loki sums divide by step passes; an item with no result line stays in n with 0 tokens and
    increments `missing_result_lines`."""
    loki = LokiFake()
    with caplog.at_level("INFO", logger="devops_cli.roadmap.job_result"):
        caplog.clear()
        log_job_result(
            RoadmapJob.STAGE,
            _REPO,
            11,
            "staged",
            counts={"tokens": 1000, "cost_usd_micros": 2000},
        )
        log_job_result(
            RoadmapJob.STAGE,
            _REPO,
            12,
            "staged",
            counts={"tokens": 1000, "cost_usd_micros": 2000},
        )
    lines = [r.getMessage() for r in caplog.records if "roadmap job result:" in r.getMessage()]
    loki.push(SERVICE_STREAM, f'{{"message": "{lines[0]}"}}')
    loki.push(STAGE_STREAM, lines[1])
    loki.serve(web)

    items = [
        _item_ready_to_plan(11, passed_seconds=60.0),
        _item_ready_to_plan(12, passed_seconds=120.0),
        _item_ready_to_plan(13, passed_seconds=None, state="closed"),
    ]
    from devops_cli.roadmap.job_funnel import read_loki_funnel_totals

    totals = read_loki_funnel_totals(RepoRef(_REPO), since=_SINCE, until=_NOW, loki_url=LOKI_URL)
    report = build_funnel_report(
        items, since=_SINCE, until=_NOW, loki_url=LOKI_URL, repos=[_REPO], loki_totals=totals
    )
    cohort = report.cohorts[0]
    step_ready = _step(cohort, "Ready to plan PR open")

    assert cohort.missing_result_lines == 1
    assert report.missing_result_lines == 1
    assert (cohort.total_tokens, cohort.total_cost_usd_micros) == (2000, 4000)
    assert step_ready.n == 3
    assert step_ready.passed == 2
    assert step_ready.tokens_per_success == pytest.approx(1000.0)
    assert step_ready.cost_usd_micros_per_success == pytest.approx(2000.0)
    assert {item.item: item.new_to_staged_tokens for item in cohort.items} == {
        11: 1000,
        12: 1000,
        13: 0,
    }
    text = render_funnel_report(report)
    assert "no result line: 1" in text.lower() or "missing result line" in text.lower()


def test_plan_funnel_queries_use_result_lines_and_repo_filter() -> None:
    """Planned LogQL queries build cleanly over `RESULT_LINES` with optional repo filter."""
    queries = plan_funnel_queries(RepoRef(_REPO), window="24h")
    assert len(queries) == 3
    assert all("sum by (repo, roadmap_job, item)" in q.expr for q in queries)
    assert all("example/app" in q.expr for q in queries)


def test_reference_from_another_repository_gives_the_item_no_pull_request(
    github_api: GitHubApiFake,
) -> None:
    """A pull request of another repository that names the item is no plan and no delivery of the
    item (#8178)."""
    hold_graphql_quota()
    _serve_ready_item(
        github_api,
        7,
        cross_reference(
            _ts(2026, 11, 17, 12),
            source_pull(
                207,
                "feat(tools): use the report of the app",
                created_at=_ts(2026, 11, 17, 12),
                head_ref="feat/207-use-the-report",
                merged_at=_ts(2026, 11, 17, 13),
            ),
            is_cross_repository=True,
        ),
    )

    items = read_repo_funnel_items(RepoRef(_REPO), since=_SINCE, until=_UNTIL)

    assert items == [_ready_item(7)]
    assert github_api.requested == [_GRAPHQL_REQUEST]


def test_the_number_of_an_outside_reference_reads_no_request(github_api: GitHubApiFake) -> None:
    """The item takes no date of the pull request that the other repository holds at the number of
    its reference, and the reader sends no request for that number (#8178)."""
    hold_graphql_quota()
    _serve_ready_item(
        github_api,
        7,
        cross_reference(
            _ts(2026, 11, 17, 12),
            source_pull(
                207,
                "feat(tools): use the report of the app",
                created_at=_ts(2026, 11, 17, 12),
                head_ref="feat/207-use-the-report",
                merged_at=_ts(2026, 11, 17, 13),
            ),
            is_cross_repository=True,
        ),
    )

    items = read_repo_funnel_items(RepoRef(_REPO), since=_SINCE, until=_UNTIL)

    assert items == [_ready_item(7)]
    assert [request.url.path for request in github_api.sent] == ["/graphql"]


def test_reference_from_the_repository_of_the_item_gives_its_plan_and_delivery(
    github_api: GitHubApiFake,
) -> None:
    """A plan pull request and a delivery pull request of the repository of the item that name
    the item are its plan and its delivery, with the dates that the answer gives."""
    hold_graphql_quota()
    _serve_ready_item(
        github_api,
        7,
        cross_reference(
            _ts(2026, 11, 17, 12),
            source_pull(
                300,
                "docs(spec): plan #7 report the totals",
                created_at=_ts(2026, 11, 17, 12),
                head_ref="docs/openspec/7-report-the-totals",
                merged_at=_ts(2026, 11, 17, 13),
            ),
        ),
        cross_reference(
            _ts(2026, 11, 17, 14),
            source_pull(
                301,
                "feat(app): report the totals",
                created_at=_ts(2026, 11, 17, 14),
                head_ref="feat/7-report-the-totals",
                merged_at=_ts(2026, 11, 17, 17),
                events=[ready_event(_ts(2026, 11, 17, 15))],
            ),
        ),
        closing_pulls=(301,),
    )

    items = read_repo_funnel_items(RepoRef(_REPO), since=_SINCE, until=_UNTIL)

    plan = FunnelPull(
        number=300,
        title="docs(spec): plan #7 report the totals",
        head_ref="docs/openspec/7-report-the-totals",
        state="closed",
        draft=False,
        created_at=_ts(2026, 11, 17, 12),
        merged_at=_ts(2026, 11, 17, 13),
        ready_at=_ts(2026, 11, 17, 12),
    )
    delivery = FunnelPull(
        number=301,
        title="feat(app): report the totals",
        head_ref="feat/7-report-the-totals",
        state="closed",
        draft=False,
        created_at=_ts(2026, 11, 17, 14),
        merged_at=_ts(2026, 11, 17, 17),
        ready_at=_ts(2026, 11, 17, 15),
    )
    assert items == [_ready_item(7).model_copy(update={"plan_pr": plan, "delivery_pr": delivery})]
    assert github_api.requested == [_GRAPHQL_REQUEST]


def test_item_of_a_renamed_repository_keeps_its_pull_request(github_api: GitHubApiFake) -> None:
    """When the caller uses the name from before a rename, GitHub answers the search for it with
    the data of the repository, and a reference from that repository stays the plan pull request
    of the item."""
    hold_graphql_quota()
    _serve_ready_item(
        github_api,
        7,
        cross_reference(
            _ts(2026, 11, 17, 12),
            source_pull(
                300,
                "docs(spec): plan #7 report the totals",
                created_at=_ts(2026, 11, 17, 12),
                head_ref="docs/openspec/7-report-the-totals",
                merged_at=_ts(2026, 11, 17, 13),
            ),
        ),
        cross_reference(
            _ts(2026, 11, 17, 12),
            source_pull(
                207,
                "feat(tools): use the report of the app",
                created_at=_ts(2026, 11, 17, 12),
                head_ref="feat/207-use-the-report",
                merged_at=_ts(2026, 11, 17, 13),
            ),
            is_cross_repository=True,
        ),
    )

    items = read_repo_funnel_items(RepoRef(_OLD_REPO), since=_SINCE, until=_UNTIL)

    plan = FunnelPull(
        number=300,
        title="docs(spec): plan #7 report the totals",
        head_ref="docs/openspec/7-report-the-totals",
        state="closed",
        draft=False,
        created_at=_ts(2026, 11, 17, 12),
        merged_at=_ts(2026, 11, 17, 13),
        ready_at=_ts(2026, 11, 17, 12),
    )
    assert items == [_ready_item(7, _OLD_REPO).model_copy(update={"plan_pr": plan})]
    assert github_api.requested == [_GRAPHQL_REQUEST]


def test_a_reference_whose_source_is_no_pull_request_gives_the_item_no_pull_request(
    github_api: GitHubApiFake,
) -> None:
    """A cross-reference whose source is an issue names no pull request, so it gives the item no
    plan and no delivery pull request."""
    hold_graphql_quota()
    _serve_ready_item(
        github_api,
        7,
        cross_reference(
            _ts(2026, 11, 17, 12),
            {"__typename": "Issue"},
        ),
    )

    items = read_repo_funnel_items(RepoRef(_REPO), since=_SINCE, until=_UNTIL)

    assert items == [_ready_item(7)]
    assert github_api.requested == [_GRAPHQL_REQUEST]


def _ready_issue(number: int, *, updated_at: datetime) -> dict[str, Any]:
    """One issue of the window that became Ready, with the events that place it."""
    return issue_node(
        number,
        created_at=_SINCE,
        updated_at=updated_at,
        events=[
            label_event(_SINCE, "status/new"),
            label_event(_SINCE + timedelta(hours=1), "status/ready"),
        ],
    )


def test_a_window_of_250_issues_takes_at_most_ten_requests(github_api: GitHubApiFake) -> None:
    """The number of requests does not grow by one for each issue: the 250 issues of the window
    take three searches of 100."""
    hold_graphql_quota()
    issues = [
        _ready_issue(number, updated_at=_SINCE + timedelta(hours=number))
        for number in range(1, 251)
    ]
    serve_search(github_api, issues)

    items = read_repo_funnel_items(RepoRef(_REPO), since=_SINCE, until=_UNTIL)

    assert len(items) == 250
    assert len({item.number for item in items}) == 250
    assert len(github_api.requested) <= 10


def test_a_window_past_the_search_limit_reads_the_earlier_date_slice(
    github_api: GitHubApiFake,
) -> None:
    """A search of the window that holds more results than GitHub returns is split into date
    slices, and each issue of the window is read once."""
    hold_graphql_quota()
    earlier = [
        _ready_issue(number, updated_at=_SINCE + timedelta(minutes=number * 15))
        for number in range(1, SEARCH_LIMIT + 51)
    ]
    later = [
        _ready_issue(number, updated_at=_SINCE + timedelta(days=12, minutes=number))
        for number in range(SEARCH_LIMIT + 51, SEARCH_LIMIT + 101)
    ]
    issues = [*earlier, *later]
    serve_search(github_api, issues)

    items = read_repo_funnel_items(RepoRef(_REPO), since=_SINCE, until=_UNTIL)

    assert len(items) == len(issues)
    assert len({item.number for item in items}) == len(issues)
    middle = _SINCE + (_UNTIL - _SINCE) / 2
    assert any(f"..{stamp(middle)}" in search for search in searches(github_api))
    assert len(github_api.requested) <= 20


def _documents() -> dict[str, DocumentNode]:
    """The GraphQL documents that the reader sends, parsed."""
    return {
        "search": parse(_SEARCH_QUERY),
        "node": parse(_NODE_TIMELINE_QUERY),
    }


class _Variables(Visitor):
    """The variables that a document uses, in the arguments of its fields."""

    def __init__(self) -> None:
        super().__init__()
        self.used: set[str] = set()

    def enter_variable(self, node: VariableNode, *_args: object) -> None:
        self.used.add(node.name.value)


@pytest.mark.parametrize("name", ["search", "node"])
def test_a_query_uses_each_variable_that_it_declares(name: str) -> None:
    """GitHub refuses a query that declares a variable it does not use, so a timeline that
    continues must send its cursor as the `after` argument."""
    document = _documents()[name]
    operation = document.definitions[0]
    assert isinstance(operation, OperationDefinitionNode)
    declared = {definition.variable.name.value for definition in operation.variable_definitions}
    used = _Variables()
    visit(document, used)

    assert used.used == declared


def test_the_timeline_query_of_a_node_reads_after_the_cursor() -> None:
    """Without `after`, each request of a timeline past one page reads its first page again."""
    assert _NODE_TIMELINE_QUERY.count("after: $cursor") == 2
    assert "after: $cursor" not in _SEARCH_QUERY.split("nodes {", 1)[1]


def test_the_search_asks_for_the_type_of_each_result() -> None:
    """The reader keeps the nodes whose `__typename` is `Issue`, so the search must ask for it."""
    search = _documents()["search"].definitions[0]
    assert isinstance(search, OperationDefinitionNode)
    result = search.selection_set.selections[0]
    assert isinstance(result, FieldNode)
    assert result.selection_set is not None
    nodes = next(
        field
        for field in result.selection_set.selections
        if isinstance(field, FieldNode) and field.name.value == "nodes"
    )
    assert nodes.selection_set is not None
    assert "__typename" in {
        field.name.value for field in nodes.selection_set.selections if isinstance(field, FieldNode)
    }


def test_a_search_of_the_window_holds_one_updated_range() -> None:
    """GitHub applies one `updated:` qualifier only, so a window is one range, not two bounds."""
    search = _window_search(RepoRef(_REPO), _SINCE, _UNTIL)

    assert search == (f"repo:{_REPO} is:issue updated:{stamp(_SINCE)}..{stamp(_UNTIL)}")
    assert search.count("updated:") == 1


def test_a_timeline_past_one_page_continues_by_node_id(github_api: GitHubApiFake) -> None:
    """An issue whose timeline has more than one page is read on by its node ID, so a Ready event
    past the first page still places the item."""
    hold_graphql_quota()
    serve_search(
        github_api,
        [
            issue_node(
                7,
                created_at=_ts(2026, 11, 17, 9),
                updated_at=_ts(2026, 11, 18, 12),
                events=[label_event(_ts(2026, 11, 17, 10), "status/new")],
                cursor="page-2",
            )
        ],
    )

    def answer(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path != "/graphql":
            return None
        variables = json.loads(request.content).get("variables") or {}
        if variables.get("id") != "I_7":
            return None
        return github_json(
            {
                "data": {
                    "node": {
                        "__typename": "Issue",
                        "id": "I_7",
                        "timelineItems": timeline(
                            [label_event(_ts(2026, 11, 17, 11), "status/ready")]
                        ),
                    }
                }
            }
        )

    github_api.serve(answer)

    items = read_repo_funnel_items(RepoRef(_REPO), since=_SINCE, until=_UNTIL)

    assert items == [_ready_item(7)]
    assert github_api.requested == [_GRAPHQL_REQUEST, _GRAPHQL_REQUEST]


def test_parse_issue_timeline_picks_closing_delivery_over_unrelated_and_later_release() -> None:
    """Among an unrelated merged PR, the closing PR, and a later release PR, only the closing
    PR is chosen as `delivery_pr` (#8204)."""
    events = [
        _labeled(_ts(2026, 11, 17, 10), "status/new"),
        _labeled(_ts(2026, 11, 17, 11), "status/ready"),
        _cross_ref_pr(
            101,
            "fix(ci): unrelated change",
            created_at=_ts(2026, 11, 17, 12),
            head_ref="fix/unrelated",
            merged_at=_ts(2026, 11, 17, 13),
        ),
        _cross_ref_pr(
            102,
            "fix(app): deliver item",
            created_at=_ts(2026, 11, 17, 14),
            head_ref="fix/item",
            merged_at=_ts(2026, 11, 17, 15),
        ),
        _cross_ref_pr(
            103,
            "chore(main): release 1.0.0",
            created_at=_ts(2026, 11, 17, 16),
            head_ref="release-please--branches--main",
            merged_at=_ts(2026, 11, 17, 17),
        ),
    ]

    item = parse_issue_timeline(
        _REPO,
        701,
        created_at=_ts(2026, 11, 17, 9),
        state="closed",
        events=events,
        closing_pulls=(102,),
    )

    assert item is not None
    assert item.delivery_pr is not None
    assert item.delivery_pr.number == 102


def test_parse_issue_timeline_gives_no_delivery_when_no_pr_closes_items() -> None:
    """A merged pull request that references two items without closing either is not the delivery
    pull request of either item (#8204)."""
    shared_ref = _cross_ref_pr(
        200,
        "ci(ci): workflow bump",
        created_at=_ts(2026, 11, 17, 12),
        head_ref="ci/workflow-bump",
        merged_at=_ts(2026, 11, 17, 13),
    )
    events = [
        _labeled(_ts(2026, 11, 17, 10), "status/new"),
        _labeled(_ts(2026, 11, 17, 11), "status/ready"),
        shared_ref,
    ]

    first = parse_issue_timeline(
        _REPO,
        702,
        created_at=_ts(2026, 11, 17, 9),
        state="open",
        events=events,
        closing_pulls=(),
    )
    second = parse_issue_timeline(
        _REPO,
        703,
        created_at=_ts(2026, 11, 17, 9),
        state="open",
        events=events,
        closing_pulls=(),
    )

    assert first is not None
    assert first.delivery_pr is None
    assert second is not None
    assert second.delivery_pr is None


def test_parse_issue_timeline_with_plan_and_closing_delivery_keeps_g1_report() -> None:
    """An item with one plan PR and one closing delivery PR on distinct branches keeps `FunnelPath.G1`
    and its `ready delivery PR to merge` step totals (#8204)."""
    events = [
        _labeled(_ts(2026, 11, 17, 10), "status/new"),
        _labeled(_ts(2026, 11, 17, 11), "status/ready"),
        _cross_ref_pr(
            300,
            "docs(spec): plan #704",
            created_at=_ts(2026, 11, 17, 12),
            head_ref="docs/openspec/704-item",
            merged_at=_ts(2026, 11, 17, 13),
        ),
        _cross_ref_pr(
            301,
            "feat(app): deliver #704",
            created_at=_ts(2026, 11, 17, 14),
            head_ref="feat/704-item",
            draft=False,
            ready_at=_ts(2026, 11, 17, 15),
            merged_at=_ts(2026, 11, 17, 17),
        ),
    ]

    item = parse_issue_timeline(
        _REPO,
        704,
        created_at=_ts(2026, 11, 17, 9),
        state="closed",
        events=events,
        closing_pulls=(301,),
    )
    assert item is not None
    assert item.plan_pr is not None
    assert item.plan_pr.number == 300
    assert item.delivery_pr is not None
    assert item.delivery_pr.number == 301
    assert item.path is FunnelPath.G1

    report = build_funnel_report([item], since=_SINCE, until=_NOW, loki_url=LOKI_URL, repos=[_REPO])
    merge_step = _step(report.cohorts[0], "ready delivery PR to merge", path=FunnelPath.G1)
    assert (merge_step.n, merge_step.passed) == (1, 1)


def test_read_repo_funnel_items_queries_closed_by_pull_requests_and_ignores_release(
    github_api: GitHubApiFake,
) -> None:
    """Window search queries `closedByPullRequestsReferences` on each issue node and ignores a
    later release PR that names the issue without closing it (#8204)."""
    hold_graphql_quota()
    _serve_ready_item(
        github_api,
        705,
        cross_reference(
            _ts(2026, 11, 17, 14),
            source_pull(
                301,
                "feat(app): deliver 705",
                created_at=_ts(2026, 11, 17, 14),
                head_ref="feat/705-item",
                merged_at=_ts(2026, 11, 17, 15),
            ),
        ),
        cross_reference(
            _ts(2026, 11, 17, 16),
            source_pull(
                302,
                "chore(main): release 1.0.0",
                created_at=_ts(2026, 11, 17, 16),
                head_ref="release-please--branches--main",
                merged_at=_ts(2026, 11, 17, 17),
            ),
        ),
        closing_pulls=(301,),
    )

    items = read_repo_funnel_items(RepoRef(_REPO), since=_SINCE, until=_UNTIL)

    sent_query = json.loads(github_api.sent[0].content).get("query", "")
    assert "closedByPullRequestsReferences" in sent_query
    assert len(items) == 1
    assert items[0].delivery_pr is not None
    assert items[0].delivery_pr.number == 301
