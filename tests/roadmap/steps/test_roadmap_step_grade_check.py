"""Tests for `devops_cli.roadmap.steps.grade_check` (#5173)."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Any
from urllib.parse import urlencode

import pytest
import yaml
from pydantic import ValidationError

from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
    CONST_ROADMAP_GRADE_CHECK_TEXT_END_MARKER,
    CONST_ROADMAP_GRADE_CHECK_TEXT_START_MARKER,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.config.settings import RoadmapConfig, Settings
from devops_cli.roadmap.intake.intake import Filer, NewCandidate
from devops_cli.roadmap.job_grade import JobGrade, wilson_interval
from devops_cli.roadmap.job_grade_report import HistoryBaseline
from devops_cli.roadmap.stores.store import encode_job_record, with_record
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_job_result import result_fields

grade_check_module: Any = None
try:
    from devops_cli.roadmap.steps import grade_check as loaded_grade_check

    grade_check_module = loaded_grade_check
except ImportError:
    pass

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "octo/repo"
LOKI_URL = "http://loki.example.invalid:3100"
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _seed_search_quota(github_api: GitHubApiFake) -> None:
    """Seed the `search` quota resource so search calls never hit rate_limit."""
    from devops_cli.github import rate_limiter

    rate_limiter.get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 600.0
    )
    _seed_issue_search(github_api, [])


def _snap(
    *,
    day_offset: int,
    attempts: int,
    successes: int,
    first_pass: int = 0,
    upper: float | None = None,
) -> Any:
    assert grade_check_module is not None
    ratio = (successes / attempts) if attempts > 0 else None
    if upper is None and attempts > 0:
        interval = wilson_interval(successes, attempts)
        upper = interval[1] if interval is not None else None
    lower = None
    if attempts > 0:
        interval = wilson_interval(successes, attempts)
        lower = interval[0] if interval is not None else None
    return grade_check_module.DailyGradeSnapshot(
        day=NOW - timedelta(days=day_offset),
        attempts=attempts,
        successes=successes,
        first_pass=first_pass,
        ratio=ratio,
        lower=lower,
        upper=upper,
    )


def test_held_grade_enters_after_3_checks_holds_at_081_and_exits_at_075() -> None:
    """Verify held-grade hysteresis matches #5173: 3-check entry, Wilson upper hold/exit."""
    assert grade_check_module is not None

    # 3 daily checks with p=0.82 (41/50), then upper=0.81 (keeps 80), then upper=0.75 (exits 80).
    c1 = _snap(day_offset=4, attempts=50, successes=41)
    c2 = _snap(day_offset=3, attempts=50, successes=41)
    c3 = _snap(day_offset=2, attempts=50, successes=41)
    hold = _snap(day_offset=1, attempts=30, successes=20, upper=0.81)
    exit_day = _snap(day_offset=0, attempts=40, successes=25, upper=0.75)

    assert grade_check_module.evaluate_held_grade([c1, c2]) == JobGrade.TOO_FEW
    assert grade_check_module.evaluate_held_grade([c1, c2, c3]) == JobGrade.ACCEPTABLE
    assert grade_check_module.evaluate_held_grade([c1, c2, c3, hold]) == JobGrade.ACCEPTABLE
    assert grade_check_module.evaluate_held_grade([c1, c2, c3, hold, exit_day]) == JobGrade.DEGRADED


def test_grade_check_setting_defaults_to_plan_and_refuses_write() -> None:
    """Verify `roadmap.grade_check.mode` is RowMode defaulting to `plan` (#5173)."""
    cfg = RoadmapConfig()
    assert cfg.grade_check.mode == "plan"

    settings = Settings()
    assert settings.roadmap.grade_check.mode == "plan"

    with pytest.raises(ValidationError, match="mode"):
        RoadmapConfig(grade_check={"mode": "write"})


def _drop_summary(
    *,
    classes: tuple[tuple[str, int, tuple[int, ...]], ...] = (
        ("plan_defect", 8, (101, 102, 103)),
        ("timeout", 4, (201,)),
        ("tests", 2, (301, 302)),
    ),
) -> Any:
    assert grade_check_module is not None
    # 13 days holding 80 (41/50), then day 14 exits 80 -> 70 (upper=0.75).
    history = [
        _snap(day_offset=13 - idx, attempts=50, successes=41, first_pass=30) for idx in range(13)
    ]
    history.append(_snap(day_offset=0, attempts=40, successes=25, first_pass=15, upper=0.75))
    return grade_check_module.WorkflowGradeHistory(
        job="stage",
        repo=REPO,
        snapshots=tuple(history),
        top_classes=tuple(
            grade_check_module.FailureClassSample(failure_class=cls, count=cnt, sample_items=items)
            for cls, cnt, items in classes
        ),
        tokens_per_success=1000.0,
        seconds_per_success=10.0,
    )


def _seed_issue_search(github_api: GitHubApiFake, items: list[dict[str, Any]]) -> None:
    query = f'"{grade_check_module.GRADE_ISSUE_MARKER}" in:body is:issue repo:{REPO}'
    github_api.route(
        "GET",
        f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}",
        github_json({"total_count": len(items), "incomplete_results": False, "items": items}),
    )


def test_grade_check_lifecycle_create_idempotent_edit_close_and_triggers(
    github_api: GitHubApiFake,
    roadmap_store: InMemoryRoadmapStore,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify create, idempotency, edit on class change, all 3 triggers, and closes (#5173)."""
    assert grade_check_module is not None

    summary = _drop_summary()
    filed_candidates: list[NewCandidate] = []
    created_issues: list[dict[str, Any]] = []
    issue_number = roadmap_store.seed_issue("fix(roadmap): raise the stage success")

    def fake_filer(candidate: NewCandidate) -> int:
        filed_candidates.append(candidate)
        created_issues.append(
            {
                "number": issue_number,
                "title": candidate.title,
                "body": candidate.body,
                "state": "open",
                "labels": [],
            }
        )
        return issue_number

    # Run 1 (on mode, confirm=True): files 1 issue with expected title, body facts, no priority/milestone.
    _seed_issue_search(github_api, [])
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        res1 = grade_check_module.run_grade_check(
            REPO,
            loki_url=LOKI_URL,
            mode="on",
            confirm=True,
            histories=[summary],
            filer=fake_filer,
            now=NOW,
        )
    assert len(res1.filed) == 1
    assert len(filed_candidates) == 1
    cand = filed_candidates[0]
    assert cand.title == "fix(roadmap): raise the stage success from 62% at grade 70"
    assert grade_check_module.parse_grade_marker(cand.body).trigger == "drop"
    assert cand.filed_by is Filer.AGENT
    assert not any(
        "milestone" in r.content.decode("utf-8", errors="ignore")
        or "priority/" in r.content.decode("utf-8", errors="ignore")
        for r in github_api.sent
    )
    for expected_fragment in (
        "70",
        "40",
        "0.4",
        "plan_defect",
        "#101",
        "#102",
        "#103",
        grade_check_module.GRADE_ISSUE_MARKER,
    ):
        assert expected_fragment in cand.body
    # Result line logged with job=grade_check.
    lines = result_fields(caplog)
    assert any(row["job"] == "grade_check" and row["success"] == "true" for row in lines)

    # Run 2 (same grades): 0 creates, 0 edits.
    github_api.requested.clear()
    _seed_issue_search(github_api, created_issues)
    res2 = grade_check_module.run_grade_check(
        REPO,
        loki_url=LOKI_URL,
        mode="on",
        confirm=True,
        histories=[summary],
        filer=fake_filer,
        now=NOW,
    )
    assert res2.filed == ()
    assert res2.edited == ()
    assert res2.closed == ()

    # Run 3 (top failure class changes): edits body once with new classes hash.
    changed_summary = _drop_summary(
        classes=(
            ("lint", 9, (401, 402)),
            ("timeout", 4, (201,)),
        )
    )
    res3 = grade_check_module.run_grade_check(
        REPO,
        loki_url=LOKI_URL,
        mode="on",
        confirm=True,
        histories=[changed_summary],
        filer=fake_filer,
        now=NOW,
    )
    writes = [w for w in roadmap_store.job_writes() if w.operation == "write_issue_body"]
    assert res3.edited == (issue_number,)
    assert [w.number for w in writes] == [issue_number]
    assert not any(
        r.method == "PATCH" and f"/repos/{REPO}/issues/{issue_number}" in str(r.url)
        for r in github_api.sent
    )
    patched_body = roadmap_store.read_issue_body(issue_number)
    assert "lint" in patched_body
    created_issues[0]["body"] = patched_body

    # Run 4 (7 consecutive daily checks holding >= 80 after 3-check entry): closes issue once as completed.
    recovered_history = [
        _snap(day_offset=9 - idx, attempts=50, successes=42, first_pass=30) for idx in range(10)
    ]
    recovered_summary = grade_check_module.WorkflowGradeHistory(
        job="stage",
        repo=REPO,
        snapshots=tuple(recovered_history),
        top_classes=(),
        tokens_per_success=1000.0,
        seconds_per_success=10.0,
    )
    github_api.route(
        "POST",
        f"/repos/{REPO}/issues/{issue_number}/comments",
        github_json({"id": 900}, status=201),
    )
    github_api.route(
        "PATCH", f"/repos/{REPO}/issues/{issue_number}", github_json({"number": issue_number})
    )
    res4 = grade_check_module.run_grade_check(
        REPO,
        loki_url=LOKI_URL,
        mode="on",
        confirm=True,
        histories=[recovered_summary],
        filer=fake_filer,
        now=NOW,
    )
    assert res4.closed == (issue_number,)
    assert any(
        r.method == "PATCH"
        and f"/repos/{REPO}/issues/{issue_number}" in str(r.url)
        and json.loads((r.content or b"{}").decode("utf-8")).get("state_reason") == "completed"
        and json.loads((r.content or b"{}").decode("utf-8")).get("state") == "closed"
        for r in github_api.sent
    )


def test_a_grade_check_edit_keeps_the_record_refine_and_alternatives(
    github_api: GitHubApiFake, roadmap_store: InMemoryRoadmapStore
) -> None:
    """A confirmed grade-check edit writes through the store and keeps the record block, the
    refine section and the alternatives block after the marked grade text."""
    assert grade_check_module is not None
    summary = _drop_summary(classes=(("lint", 9, (401, 402)),))
    live = (
        "Old grade text.\n\n"
        f"{CONST_ROADMAP_REFINE_START_MARKER}\n## Proposed design\nPlan.\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}\n\n"
        f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nAlternatives check.\n"
        f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}"
    )
    number = roadmap_store.seed_issue(
        "fix(roadmap): raise the stage success",
        body=with_record(live, encode_job_record({}, {"Status": "Ready"})),
    )
    prev_marker = grade_check_module.format_grade_marker(
        job="stage",
        repo=REPO,
        key_hash=grade_check_module.grade_issue_key(REPO, "stage"),
        grade="70",
        classes_hash="0" * 64,
        trigger="drop",
    )
    _seed_issue_search(
        github_api,
        [{"number": number, "title": "stage", "body": prev_marker, "state": "open"}],
    )

    result = grade_check_module.run_grade_check(
        REPO, loki_url=LOKI_URL, mode="on", confirm=True, histories=[summary], now=NOW
    )

    body = roadmap_store.read_issue_body(number)
    writes = [w for w in roadmap_store.job_writes() if w.operation == "write_issue_body"]
    written = roadmap_store.issue(number)
    assert result.edited == (number,)
    assert [w.number for w in writes] == [number]
    assert not any(
        r.method == "PATCH" and f"/repos/{REPO}/issues/{number}" in str(r.url)
        for r in github_api.sent
    )
    assert written is not None
    assert written.job_record.get("Status") == "Ready"
    assert CONST_ROADMAP_REFINE_START_MARKER in body
    assert CONST_ROADMAP_REFINE_END_MARKER in body
    assert CONST_ROADMAP_ALTERNATIVES_START_MARKER in body
    assert CONST_ROADMAP_ALTERNATIVES_END_MARKER in body
    start = body.index(CONST_ROADMAP_GRADE_CHECK_TEXT_START_MARKER)
    end = body.index(CONST_ROADMAP_GRADE_CHECK_TEXT_END_MARKER)
    assert grade_check_module.GRADE_ISSUE_MARKER in body[start:end]
    assert "lint" in body[start:end]
    assert (
        body[end + len(CONST_ROADMAP_GRADE_CHECK_TEXT_END_MARKER) :]
        .strip()
        .startswith(CONST_ROADMAP_REFINE_START_MARKER)
    )


def test_grade_check_100_and_perf_triggers(github_api: GitHubApiFake) -> None:
    """Verify grade 100 (`test(...)`) and efficiency rise (`perf(...)`) (#5173)."""
    assert grade_check_module is not None

    # 1. Held grade 100 triggers `test(<scope>): check the <job> measure at 100% first pass`.
    snaps_100 = tuple(
        _snap(day_offset=3 - idx, attempts=40, successes=40, first_pass=40) for idx in range(4)
    )
    hist_100 = grade_check_module.WorkflowGradeHistory(
        job="intake",
        repo=REPO,
        snapshots=snaps_100,
        top_classes=(),
        tokens_per_success=500.0,
        seconds_per_success=5.0,
    )
    # 2. Held grade 80 with +30% tokens rise triggers `perf(<scope>): cut the <job> tokens for each success`.
    snaps_80 = tuple(
        _snap(day_offset=6 - idx, attempts=50, successes=42, first_pass=30) for idx in range(7)
    )
    hist_perf = grade_check_module.WorkflowGradeHistory(
        job="refine",
        repo=REPO,
        snapshots=snaps_80,
        top_classes=(),
        tokens_per_success=9000.0,
        seconds_per_success=10.0,
        baseline=HistoryBaseline(tokens_median_7d=1300.0, tokens_median_28d=1000.0),
    )

    filed: list[NewCandidate] = []
    _seed_issue_search(github_api, [])
    res = grade_check_module.run_grade_check(
        REPO,
        loki_url=LOKI_URL,
        mode="on",
        confirm=True,
        histories=[hist_100, hist_perf],
        filer=lambda c: filed.append(c) or (600 + len(filed)),
        now=NOW,
    )
    titles = [c.title for c in filed]
    assert "test(roadmap): check the intake measure at 100% first pass" in titles
    assert "perf(roadmap): cut the refine tokens for each success" in titles
    perf_body = next(c.body for c in filed if c.title.startswith("perf("))
    assert "7d median `1300` (28d median: `1000`, 7d mean: `9000`)" in perf_body
    assert len(res.filed) == 2
    markers = [grade_check_module.parse_grade_marker(c.body) for c in filed]
    assert [(m.job, m.trigger) for m in markers] == [("intake", "grade_100"), ("refine", "tokens")]


def _measure_issue(
    *,
    grade: str = "100",
    closed_days_ago: float | None = None,
    trigger: str = "grade_100",
    job: str = "intake",
) -> dict[str, Any]:
    """The grade issue of `job` as the issue search gives it, open or closed."""
    marker = grade_check_module.format_grade_marker(
        job=job,
        repo=REPO,
        key_hash=grade_check_module.grade_issue_key(REPO, job),
        grade=grade,
        classes_hash=grade_check_module.classes_digest(()),
        trigger=trigger,
    )
    issue: dict[str, Any] = {"number": 601, "title": job, "body": marker, "state": "open"}
    if closed_days_ago is not None:
        closed_at = NOW - timedelta(days=closed_days_ago)
        issue |= {"state": "closed", "closed_at": closed_at.isoformat()}
    return issue


def _intake_history(attempts: list[int], *, misses_on: tuple[int, ...] = ()) -> Any:
    """`intake` with one daily check for each entry of `attempts`, the newest last. Each attempt
    is a first pass, but for one on each day (in days ago) of `misses_on`."""
    checks = zip(range(len(attempts) - 1, -1, -1), attempts, strict=True)
    return grade_check_module.WorkflowGradeHistory(
        job="intake",
        repo=REPO,
        snapshots=tuple(
            _snap(day_offset=day, attempts=n, successes=n, first_pass=n - (day in misses_on))
            for day, n in checks
        ),
    )


@pytest.mark.parametrize(
    ("history", "closed_days_ago", "creates"),
    [
        pytest.param(([40] * 14, ()), 5.5, 0, id="no-miss"),
        pytest.param(([40] * 14, (13, 12, 11)), 5.5, 0, id="closed-after-the-last-miss"),
        pytest.param(([40] * 14, (6,)), 8.5, 1, id="miss-after-the-close"),
        pytest.param(([40] * 2 + [20] * 9 + [40] * 3, ()), 5.5, 1, id="grade-left-100"),
        pytest.param(([20] * 9 + [40] * 5, ()), 5.5, 0, id="entry-not-in-the-newest-check"),
    ],
)
def test_closed_grade_100_issue_ends_the_check_of_its_period(
    github_api: GitHubApiFake,
    history: tuple[list[int], tuple[int, ...]],
    closed_days_ago: float,
    creates: int,
) -> None:
    """A closed grade-100 issue stops a new one until a daily check after the close misses a first
    pass or the workflow comes back to grade 100 (#11399)."""
    attempts, misses = history
    _seed_issue_search(github_api, [_measure_issue(closed_days_ago=closed_days_ago)])

    res = grade_check_module.run_grade_check(
        REPO,
        loki_url=LOKI_URL,
        mode="plan",
        histories=[_intake_history(attempts, misses_on=misses)],
        now=NOW,
    )

    assert [c.trigger for c in res.creates] == ["grade_100"] * creates


@pytest.mark.parametrize(
    "closed_days_ago", [(8.5, 5.5), (5.5, 8.5)], ids=["old-first", "new-first"]
)
def test_the_newest_of_two_closed_issues_counts(
    github_api: GitHubApiFake, closed_days_ago: tuple[float, float]
) -> None:
    """Of two closed issues with one trigger, the newest close decides, in each order of the search
    (#11520). The miss of 6 days ago is after the first close and before the second one."""
    issues = [_measure_issue(closed_days_ago=days) for days in closed_days_ago]
    _seed_issue_search(github_api, issues)

    res = grade_check_module.run_grade_check(
        REPO,
        loki_url=LOKI_URL,
        mode="plan",
        histories=[_intake_history([40] * 14, misses_on=(6,))],
        now=NOW,
    )

    assert res.creates == ()


@pytest.mark.parametrize(
    ("grade", "trigger"), [("100", "grade_100"), ("70", "drop"), ("80", "tokens")]
)
def test_open_grade_issue_closes_once_when_the_held_grade_is_too_few(
    github_api: GitHubApiFake, grade: str, trigger: str
) -> None:
    """An open grade issue ends with one comment when its held grade is `too few` (#11399)."""
    history = replace(_intake_history([20] * 14), baseline=HistoryBaseline())
    _seed_issue_search(github_api, [_measure_issue(grade=grade, trigger=trigger)])
    comments = f"/repos/{REPO}/issues/601/comments"
    github_api.route("POST", comments, github_json({"id": 902}, status=201))
    github_api.route("PATCH", f"/repos/{REPO}/issues/601", github_json({"number": 601}))

    def run() -> Any:
        return grade_check_module.run_grade_check(
            REPO, loki_url=LOKI_URL, mode="on", confirm=True, histories=[history], now=NOW
        )

    first = run()
    assert (first.creates, first.edits, first.closed) == ((), (), (601,))
    posted = [r for r in github_api.sent if r.method == "POST" and comments in str(r.url)]
    assert len(posted) == 1
    assert "`too few`" in json.loads(posted[0].content)["body"]

    closed = _measure_issue(grade=grade, closed_days_ago=0, trigger=trigger)
    _seed_issue_search(github_api, [closed])
    second = run()
    assert (second.creates, second.edits, second.closes) == ((), (), ())


# ── An efficiency issue ends with its resource (#11520) ────────────────────────────────────

_OVER = HistoryBaseline(tokens_median_7d=1300.0, tokens_median_28d=1000.0)
_UNDER = HistoryBaseline(tokens_median_7d=1000.0, tokens_median_28d=1000.0)
_TOKENS_UNTOLD = HistoryBaseline(baseline_ratio_28d=0.9)
_ALSO_SECONDS = _OVER.model_copy(update={"seconds_median_7d": 13.0, "seconds_median_28d": 10.0})


def _perf_history(
    *checks: HistoryBaseline | None,
    first_pass: int = 30,
    classes: tuple[tuple[str, int], ...] = (),
) -> Any:
    """`intake` with 14 daily checks at 84%, or at 100% with `first_pass` 50, and the baseline of
    the last daily checks in `checks`, the newest last. None is a check with no record."""
    days = [NOW - timedelta(days=ago) for ago in range(len(checks) - 1, -1, -1)]
    successes = 50 if first_pass == 50 else 42
    return grade_check_module.WorkflowGradeHistory(
        job="intake",
        repo=REPO,
        snapshots=tuple(
            _snap(day_offset=ago, attempts=50, successes=successes, first_pass=first_pass)
            for ago in range(13, -1, -1)
        ),
        top_classes=tuple(
            grade_check_module.FailureClassSample(failure_class=name, count=count)
            for name, count in classes
        ),
        baseline=checks[-1] if checks else None,
        daily_baselines=tuple(
            (day, base) for day, base in zip(days, checks, strict=True) if base is not None
        ),
    )


def _planned(github_api: GitHubApiFake, history: Any, *issues: dict[str, Any]) -> Any:
    """The plan of one run that finds `issues`."""
    _seed_issue_search(github_api, list(issues))
    return grade_check_module.run_grade_check(
        REPO, loki_url=LOKI_URL, mode="plan", histories=[history], now=NOW
    )


def _without_trigger(issue: dict[str, Any]) -> dict[str, Any]:
    """`issue` with the marker form that holds no trigger."""
    body = issue["body"].replace(": v2 ", ": v1 ")
    return {**issue, "body": body[: body.index(" trigger=")] + " -->"}


@pytest.mark.parametrize(
    ("checks", "creates"),
    [
        pytest.param([_OVER] * 5, [], id="stays-over"),
        pytest.param([_OVER, _OVER, _OVER, _UNDER, _OVER], ["tokens"], id="falls-after-the-close"),
        pytest.param([_UNDER, _OVER, _OVER, _OVER, _OVER], [], id="falls-before-the-close"),
        pytest.param([_OVER, _OVER, _UNDER, _OVER, _OVER], ["tokens"], id="under-at-the-close"),
        pytest.param([_OVER, _OVER, _OVER, None, _OVER], [], id="check-with-no-record"),
        pytest.param([_OVER, _OVER, _TOKENS_UNTOLD, _OVER, _OVER], [], id="no-record-of-tokens"),
        pytest.param([_OVER] * 4 + [_ALSO_SECONDS], ["seconds"], id="another-resource"),
    ],
)
def test_a_closed_efficiency_issue_covers_its_resource_until_the_median_falls(
    github_api: GitHubApiFake, checks: list[HistoryBaseline | None], creates: list[str]
) -> None:
    """The `tokens` issue closed 1.5 days ago, between the third and the fourth of 5 daily checks.
    It stops a new one while the median stays over its limit. A check that finds the median under
    its limit, from the last check before the close on, ends that, and a check with no record does
    not. Another resource gets its own issue (#11520)."""
    issue = _measure_issue(grade="80", closed_days_ago=1.5, trigger="tokens")

    plan = _planned(github_api, _perf_history(*checks), issue)

    assert [c.trigger for c in plan.creates] == creates


@pytest.mark.parametrize(
    ("baseline", "closes"),
    [
        pytest.param(None, [], id="no-baseline"),
        pytest.param(_TOKENS_UNTOLD, [], id="no-record-of-tokens"),
        pytest.param(_OVER, [], id="over"),
        pytest.param(_UNDER, [601], id="under"),
    ],
)
@pytest.mark.parametrize("first_pass", [30, 50], ids=["grade-80", "grade-100"])
def test_an_open_efficiency_issue_closes_only_when_its_median_is_under_the_limit(
    github_api: GitHubApiFake,
    baseline: HistoryBaseline | None,
    closes: list[int],
    first_pass: int,
) -> None:
    """14 daily checks at grade `80` or `100` close an open `tokens` issue only when the records
    show a median under its limit (#11520)."""
    grade = "100" if first_pass == 50 else "80"
    issue = _measure_issue(grade=grade, trigger="tokens")

    plan = _planned(github_api, _perf_history(baseline, first_pass=first_pass), issue)

    assert ([c.number for c in plan.closes], plan.creates, plan.edits) == (closes, (), ())


@pytest.mark.parametrize("attempts", [50, 20], ids=["new-failure-class", "too-few"])
def test_a_run_with_no_baseline_changes_no_efficiency_issue(
    github_api: GitHubApiFake, attempts: int
) -> None:
    """A run with no baseline plans no edit for a new failure class and no close at `too few`, and
    the run that reads the baseline again plans it (#11520)."""
    issue = _measure_issue(grade="80", trigger="tokens")
    history = _perf_history(_OVER, classes=(("timeout", 4),))
    if attempts == 20:
        history = replace(_intake_history([20] * 14), baseline=_OVER)

    blind = _planned(github_api, replace(history, baseline=None), issue)
    read = _planned(github_api, history, issue)

    assert (blind.creates, blind.edits, blind.closes) == ((), (), ())
    assert (len(read.edits), len(read.closes)) == ((1, 0) if attempts == 50 else (0, 1))


@pytest.mark.parametrize("told", [True, False], ids=["trigger", "no-trigger"])
@pytest.mark.parametrize("baseline", [None, _UNDER], ids=["no-baseline", "baseline"])
def test_an_open_drop_issue_closes_with_and_without_a_baseline(
    github_api: GitHubApiFake, baseline: HistoryBaseline | None, told: bool
) -> None:
    """14 daily checks at grade `80` close the issue of a drop. An issue whose marker holds no
    trigger closes by the same rule (#11520)."""
    issue = _measure_issue(grade="70", trigger="drop")

    plan = _planned(github_api, _perf_history(baseline), issue if told else _without_trigger(issue))

    assert ([c.number for c in plan.closes], plan.creates, plan.edits) == ([601], (), ())


@pytest.mark.parametrize(
    ("grade", "written", "kept"),
    [("80", "tokens", "tokens"), ("80", None, "drop"), ("100", None, "grade_100")],
    ids=["tokens", "no-trigger", "no-trigger-at-100"],
)
def test_an_edit_keeps_the_trigger_of_the_issue(
    github_api: GitHubApiFake, grade: str, written: str | None, kept: str
) -> None:
    """The marker of an edited body names the trigger that filed the issue. A marker with no
    trigger gives `grade_100` at grade `100` and `drop` at each other grade (#11520)."""
    issue = _measure_issue(grade=grade, trigger=written or "drop")
    history = _perf_history(_OVER, classes=(("timeout", 4),))

    plan = _planned(github_api, history, issue if written else _without_trigger(issue))

    (edit,) = plan.edits
    marker = grade_check_module.parse_grade_marker(edit.body)
    assert (marker.grade, marker.trigger) == ("80", kept)


def test_a_closed_drop_issue_stops_no_issue_for_the_next_drop(github_api: GitHubApiFake) -> None:
    """Only a closed issue of an efficiency trigger or of grade `100` covers its cause (#11520)."""
    issue = _measure_issue(grade="70", closed_days_ago=1.5, trigger="drop", job="stage")

    plan = _planned(github_api, _drop_summary(), issue)

    assert [c.trigger for c in plan.creates] == ["drop"]


def test_a_closed_efficiency_issue_at_grade_100_is_no_check_of_the_measure(
    github_api: GitHubApiFake,
) -> None:
    """The workflow came to grade `100` while its `tokens` issue was open, so its marker holds that
    grade. The closed issue does not stop the issue for grade `100` (#11520)."""
    issue = _measure_issue(grade="100", closed_days_ago=1.5, trigger="tokens")

    plan = _planned(github_api, _perf_history(_UNDER, first_pass=50), issue)

    assert [c.trigger for c in plan.creates] == ["grade_100"]


@pytest.mark.parametrize(
    ("records", "over"),
    [
        pytest.param({"tokens_median_7d": 1250.0, "tokens_median_28d": 1000.0}, True, id="cold-25"),
        pytest.param({"tokens_median_7d": 1249.0, "tokens_median_28d": 1000.0}, False, id="cold"),
        pytest.param({"tokens_median_28d": 1000.0}, None, id="cold-with-no-week"),
        pytest.param({"tokens_median_7d": 1250.0}, None, id="cold-with-no-base"),
        pytest.param({"ready": True, "tokens_signal": True}, True, id="signal"),
        pytest.param(
            {"ready": True, "tokens_signal": False, "tokens_median_7d": 9.0}, False, id="no-signal"
        ),
        pytest.param({"ready": True, "tokens_signal": False}, None, id="no-signal-with-no-week"),
        pytest.param(
            {"ready": True, "tokens_median_7d": 11.0, "tokens_p90_28d": 10.0}, True, id="over-p90"
        ),
        pytest.param(
            {"ready": True, "tokens_median_7d": 10.0, "tokens_p90_28d": 10.0}, False, id="at-p90"
        ),
        pytest.param({"ready": True, "tokens_median_7d": 11.0}, None, id="no-p90"),
    ],
)
def test_the_records_say_whether_a_median_is_over_its_limit(
    records: dict[str, Any], over: bool | None
) -> None:
    """The records give over, not over, or None when they do not say it: the recorded signal is 0
    also for a week with no success (#11520)."""
    baseline = HistoryBaseline(**records)

    assert baseline.over_limit("tokens") is over
    assert baseline.efficiency_exceeded() == (("tokens",) if over else ())


@pytest.mark.parametrize(
    ("prometheus_url", "named"),
    [(None, "prometheus.url"), ("http://prometheus.example.invalid:9090", "no series")],
)
def test_grade_check_logs_one_line_for_a_missing_baseline(
    github_api: GitHubApiFake,
    caplog: pytest.LogCaptureFixture,
    prometheus_url: str | None,
    named: str,
) -> None:
    """A run with no Prometheus address, or with no recorded series, says so once (#11401)."""
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from tests.support.fakes.loki import LokiFake

    loki = LokiFake()
    empty = {"status": "success", "data": {"resultType": "matrix", "result": []}}
    github_api.serve(
        lambda req: (
            github_json(empty) if req.url.path == "/api/v1/query_range" else loki._answer(req)
        )
    )

    with job_lines_to_stderr():
        res = grade_check_module.run_grade_check(
            REPO, loki_url=LOKI_URL, prometheus_url=prometheus_url, mode="plan", now=NOW
        )

    lines = [r for r in caplog.records if "baseline" in r.getMessage()]
    assert [r.levelno for r in lines] == [logging.WARNING]
    assert REPO in lines[0].getMessage()
    assert named in lines[0].getMessage()
    assert json.loads(res.to_json())["baselines"] == 0


def test_grade_check_plan_mode_and_dry_run_send_no_writes_or_requests(
    github_api: GitHubApiFake,
) -> None:
    """Verify plan mode logs 2 would-be creates with 0 writes and --dry-run sends 0 requests (#5173)."""
    assert grade_check_module is not None

    dry = grade_check_module.dry_run_grade_check(REPO, mode="plan")
    assert dry.dry_run is True
    assert len(dry.requests) > 0
    assert github_api.requested == []

    summary1 = _drop_summary()
    summary2 = _drop_summary()
    summary2 = grade_check_module.WorkflowGradeHistory(
        job="refine",
        repo=REPO,
        snapshots=summary1.snapshots,
        top_classes=summary1.top_classes,
        tokens_per_success=1000.0,
        seconds_per_success=10.0,
    )
    _seed_issue_search(github_api, [])
    plan_res = grade_check_module.run_grade_check(
        REPO,
        loki_url=LOKI_URL,
        mode="plan",
        confirm=True,
        histories=[summary1, summary2],
        now=NOW,
    )
    assert len(plan_res.creates) == 2
    assert plan_res.filed == ()
    assert not any(not req.startswith("GET ") for req in github_api.requested)


def test_grade_check_k8s_cronworkflow_and_workflowtemplate_exist() -> None:
    """Verify daily Argo CronWorkflow and WorkflowTemplate manifests exist (#5173)."""
    cron = yaml.safe_load(
        (REPO_ROOT / "k8s" / "devops" / "cronworkflow-grade-check.yaml").read_text(encoding="utf-8")
    )
    wt = yaml.safe_load(
        (REPO_ROOT / "k8s" / "devops" / "workflowtemplate-grade-check.yaml").read_text(
            encoding="utf-8"
        )
    )
    assert cron["kind"] == "CronWorkflow"
    assert cron["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "grade-check"
    assert wt["kind"] == "WorkflowTemplate"
    container = wt["spec"]["templates"][0]["container"]
    assert "grade-check" in container["args"]


def test_fetch_grade_histories_reads_loki_streams_and_computes_baselines(
    github_api: GitHubApiFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify `fetch_grade_histories` queries Loki streams via LogQL and extracts baselines (#5173)."""
    from devops_cli.roadmap.failure import FailureClass
    from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
    from devops_cli.server.json_logs import JsonLogFormatter
    from tests.support.fakes.loki import LokiFake
    from tests.support.roadmap_job_grades import SERVICE_STREAM

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.steps.grade_check")
    for idx in range(2):
        log_job_result(
            RoadmapJob.STAGE,
            REPO,
            100 + idx,
            "failed",
            failure=FailureClass.PLAN_DEFECT,
            counts={"plan_calls": 1, "tokens": 1000, "seconds": 20},
        )
    log_job_result(
        RoadmapJob.STAGE,
        REPO,
        102,
        "staged",
        counts={"plan_calls": 1, "tokens": 2000, "seconds": 10},
    )
    log_job_result(
        RoadmapJob.STAGE,
        REPO,
        103,
        "failed",
        failure=FailureClass.PROVIDER,
        counts={"plan_calls": 1, "tokens": 500, "seconds": 5},
    )
    log_job_result(
        RoadmapJob.STAGE,
        "other/repo",
        104,
        "staged",
        counts={"plan_calls": 1, "tokens": 100, "seconds": 1},
    )
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith("roadmap job result:"):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(github_api)

    histories = grade_check_module.fetch_grade_histories(REPO, LOKI_URL, now=NOW)

    assert len(histories) == 1
    stage = histories[0]
    assert (stage.job, stage.repo, len(stage.snapshots)) == ("stage", REPO, 14)
    latest = stage.snapshots[-1]
    assert (latest.attempts, latest.successes, latest.first_pass) == (3, 1, 1)
    assert stage.tokens_per_success == 4500.0
    assert stage.seconds_per_success == 55.0
    assert stage.baseline is None
    assert stage.top_classes[0].failure_class == "plan_defect"
    assert stage.top_classes[0].sample_items == (100, 101)


def test_fetch_grade_histories_splits_each_count_that_loki_refuses(
    github_api: GitHubApiFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Each success count of the step splits its window on the series limit of Loki, the count of
    the efficiency signal too, and the item samples keep only the label `item` (#10435)."""
    from devops_cli.roadmap.failure import FailureClass
    from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
    from devops_cli.server.json_logs import JsonLogFormatter
    from tests.support.fakes.loki import LokiFake
    from tests.support.roadmap_job_grades import SERVICE_STREAM

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    log_job_result(RoadmapJob.STAGE, REPO, 100, "staged", counts={"plan_calls": 1, "tokens": 2000})
    log_job_result(
        RoadmapJob.STAGE,
        REPO,
        101,
        "failed",
        failure=FailureClass.PLAN_DEFECT,
        counts={"plan_calls": 1, "tokens": 1000},
    )
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith("roadmap job result:"):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    older_half = (NOW - timedelta(hours=84)).strftime("%Y-%m-%dT%H:%M:%SZ")

    older_reads: list[str] = []

    def answer(request: Any) -> Any:
        expr = request.url.params.get("query", "")
        if "version, success, infra" in expr:
            if "[7d]" in expr:
                return github_json(
                    {"error": "maximum number of series (500) reached for a single query"},
                    status=400,
                )
            if request.url.params.get("time") == older_half:
                older_reads.append(expr)
                return github_json(
                    {"status": "success", "data": {"resultType": "vector", "result": []}}
                )
        return loki._answer(request)

    github_api.serve(answer)

    histories = grade_check_module.fetch_grade_histories(REPO, LOKI_URL, now=NOW)

    assert histories[0].tokens_per_success == 3000.0
    # The window that ends at NOW: the snapshot of the day and the efficiency signal.
    assert len(older_reads) == 2
    assert all("[84h]" in expr for expr in older_reads)
    assert [q for q in loki.queries if q.startswith("sum by (item)")] == [
        q for q in loki.queries if q.startswith("sum by (item)") and "| keep item [7d]" in q
    ]
    assert histories[0].top_classes[0].sample_items == (101,)


def test_grade_check_reads_recorded_prometheus_limit_and_efficiency(
    github_api: GitHubApiFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`grade-check` reads recorded limit and efficiency series from Prometheus with no baseline query (#5174)."""
    import httpx2

    from devops_cli.roadmap.failure import FailureClass
    from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
    from devops_cli.server.json_logs import JsonLogFormatter
    from tests.support.fakes.loki import LokiFake
    from tests.support.roadmap_job_grades import SERVICE_STREAM

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.steps.grade_check")
    for idx in range(33):
        log_job_result(
            RoadmapJob.STAGE,
            REPO,
            400 + idx,
            "staged",
            counts={"plan_calls": 1, "tokens": 1200, "seconds": 25},
        )
    for idx in range(7):
        log_job_result(
            RoadmapJob.STAGE,
            REPO,
            500 + idx,
            "failed",
            failure=FailureClass.PLAN_DEFECT,
            counts={"plan_calls": 2, "tokens": 1200, "seconds": 25},
        )
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith("roadmap job result:"):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))

    loki_queries: list[str] = []
    prom_queries: list[dict[str, str]] = []

    def handler(req: httpx2.Request) -> httpx2.Response | None:
        if req.url.path == "/loki/api/v1/query":
            loki_queries.append(req.url.params.get("query", ""))
            return loki._answer(req)
        if req.url.path == "/api/v1/query_range":
            prom_queries.append(dict(req.url.params))
            return httpx2.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "resultType": "matrix",
                        "result": [
                            {
                                "metric": {
                                    "__name__": name,
                                    "roadmap_job": "stage",
                                    "repo": REPO,
                                },
                                "values": [
                                    [(NOW - timedelta(days=1)).timestamp(), str(yesterday)],
                                    [NOW.timestamp(), str(val)],
                                ],
                            }
                            for name, yesterday, val in [
                                ("devops_cli:job_baseline_ready:bool", 1.0, 1.0),
                                ("devops_cli:job_success_ratio:ratio28d", 0.95, 0.95),
                                ("devops_cli:job_success_pchart_lower:ratio7d", 0.8, 0.8466),
                                ("devops_cli:job_under_normal:bool7d", 0.0, 1.0),
                                ("devops_cli:job_tokens_per_success:median28d", 800.0, 800.0),
                                ("devops_cli:job_tokens_per_success:p90_28d", 1000.0, 1000.0),
                                ("devops_cli:job_tokens_per_success:median7d", 900.0, 1200.0),
                                ("devops_cli:job_tokens_efficiency_signal:bool7d", 0.0, 1.0),
                            ]
                        ],
                    },
                },
            )
        return None

    github_api.serve(handler)
    # The median of the day before was under its limit, so the closed issue covers nothing (#11520).
    closed = _measure_issue(grade="80", closed_days_ago=0.5, trigger="tokens", job="stage")
    _seed_issue_search(github_api, [closed])

    result = grade_check_module.run_grade_check(
        REPO,
        loki_url=LOKI_URL,
        prometheus_url="http://prometheus.example.invalid:9090",
        mode="plan",
        confirm=False,
        now=NOW + timedelta(microseconds=250_000),  # A clock gives a part of a second too.
    )

    # One range query reads the 14 daily checks, and the last one is the baseline of the run.
    assert [(q["start"], q["end"], q["step"]) for q in prom_queries] == [
        ("2026-11-21T12:00:00Z", "2026-12-04T12:00:00Z", "1d")
    ]
    # 14*(counts+first_passes) + classes + sample + 1 current 7d efficiency = 33 (only 1 tokens query, no 4-week baseline).
    assert len(loki_queries) == 33
    assert sum(1 for q in loki_queries if "tokens" in q) == 1
    assert any(
        sig.job == "stage" and sig.under_normal and "tokens" in sig.efficiency_metrics
        for sig in result.signals
    )
    assert any("under its own normal" in rec.getMessage() for rec in caplog.records)
    assert any(c.trigger == "tokens" for c in result.creates)
    assert json.loads(result.to_json())["baselines"] == 1
    assert not any("28-day baseline" in rec.getMessage() for rec in caplog.records)


def test_grade_check_edge_branches_off_mode_loki_error_and_seconds_jump(
    github_api: GitHubApiFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify empty snapshots, off mode, Loki failure logging, and seconds jump trigger (#5173)."""
    import httpx2

    from devops_cli.exceptions import ServiceRequestError

    assert grade_check_module.evaluate_held_grade([]) == JobGrade.TOO_FEW
    assert grade_check_module.parse_grade_marker("plain body without marker") is None
    assert (
        grade_check_module.evaluate_held_grade(
            [_snap(day_offset=0, attempts=0, successes=0, first_pass=0)]
        )
        == JobGrade.TOO_FEW
    )

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.steps.grade_check")
    off_res = grade_check_module.run_grade_check(REPO, loki_url=LOKI_URL, mode="off")
    assert off_res.mode == "off"
    assert any("result=checked" in rec.getMessage() for rec in caplog.records)

    github_api.serve(
        lambda req: (
            httpx2.Response(500, text="loki error")
            if req.url.path == "/loki/api/v1/query"
            else None
        )
    )
    caplog.clear()
    with pytest.raises(ServiceRequestError, match="500"):
        grade_check_module.run_grade_check(REPO, loki_url=LOKI_URL, mode="plan", now=NOW)
    assert any("result=failed" in rec.getMessage() for rec in caplog.records)

    github_api.serve(lambda req: None)
    # Seconds jump (> +25%) at held grade 80 triggers perf(...) issue while token jump does not.
    key = grade_check_module.grade_issue_key("stage", REPO)
    closed_hit = {
        "number": 99,
        "state": "closed",
        "title": "old",
        "body": f"<!-- {grade_check_module.GRADE_ISSUE_MARKER}: job=stage repo={REPO} key={key} grade=80 classes=none -->",
    }
    _seed_issue_search(github_api, [closed_hit])
    sec_jump = grade_check_module.WorkflowGradeHistory(
        job="stage",
        repo=REPO,
        snapshots=tuple(
            _snap(day_offset=13 - idx, attempts=50, successes=43, first_pass=30)
            for idx in range(14)
        ),
        top_classes=(),
        tokens_per_success=1000.0,
        seconds_per_success=130.0,
        baseline=HistoryBaseline(
            tokens_median_7d=1000.0,
            tokens_median_28d=1000.0,
            seconds_median_7d=130.0,
            seconds_median_28d=100.0,
        ),
    )
    res = grade_check_module.run_grade_check(
        REPO, loki_url=LOKI_URL, mode="on", confirm=False, histories=[sec_jump], now=NOW
    )
    assert len(res.creates) == 1
    assert res.creates[0].trigger == "seconds"
    assert res.creates[0].candidate.title.startswith("perf(roadmap): cut the stage seconds")


def test_runs_on_one_day_build_the_same_daily_snapshots(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Runs every 6 hours build 14 snapshots 1 day apart each, so one day counts once (#10829)."""
    assert grade_check_module is not None
    monkeypatch.setattr(
        grade_check_module,
        "_snapshot_from_loki",
        lambda *_args, **_kwargs: {"stage": (50, 42, 30)},
    )
    first = grade_check_module.fetch_daily_snapshots(
        REPO, LOKI_URL, now=NOW.replace(hour=5, minute=15)
    )["stage"]
    second = grade_check_module.fetch_daily_snapshots(
        REPO, LOKI_URL, now=NOW.replace(hour=11, minute=15)
    )["stage"]

    for snaps in (first, second):
        assert len(snaps) == 14
        gaps = {later.day - earlier.day for earlier, later in pairwise(snaps)}
        assert gaps == {timedelta(days=1)}
    assert grade_check_module.evaluate_held_grade(first) is JobGrade.ACCEPTABLE
    assert grade_check_module.evaluate_held_grade(second) is JobGrade.ACCEPTABLE


def test_grade_check_cronworkflow_runs_every_6_hours() -> None:
    """The CronWorkflow `grade-check` runs 4 times a day (#10829)."""
    cron = yaml.safe_load(
        (REPO_ROOT / "k8s" / "devops" / "cronworkflow-grade-check.yaml").read_text(encoding="utf-8")
    )
    assert cron["spec"]["schedules"] == ["15 */6 * * *"]


def test_snapshot_from_loki_counts_refine_first_passes(
    github_api: GitHubApiFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`_snapshot_from_loki` counts `refine` first passes from `first_pass=\"true\"` (#8945)."""
    from devops_cli.github.repo_ref import RepoRef
    from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
    from devops_cli.server.json_logs import JsonLogFormatter
    from tests.support.fakes.loki import LokiFake
    from tests.support.roadmap_job_grades import SERVICE_STREAM

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    for item in range(1, 4):
        log_job_result(
            RoadmapJob.REFINE,
            REPO,
            item,
            "ready",
            counts={"tries": 1},
        )
    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith("roadmap job result:"):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(github_api)

    snap = grade_check_module._snapshot_from_loki(REPO, LOKI_URL, NOW, RepoRef(REPO))
    assert snap["refine"] == (3, 3, 3)


def test_setup_errors_log_failed_result_and_raise(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Errors in `resolve_loki_url()` or `get_github_session()` emit `result=failed` (#8865)."""
    from devops_cli.exceptions import DevOpsCLIError
    from devops_cli.exceptions.k8s import KubernetesLoggingError

    assert grade_check_module is not None

    def _fail_session() -> Any:
        raise DevOpsCLIError("missing token")

    def _fail_loki() -> str:
        raise KubernetesLoggingError("missing loki url")

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.job_result")
    monkeypatch.setattr(grade_check_module, "get_github_session", _fail_session)
    with pytest.raises(DevOpsCLIError, match="missing token"):
        grade_check_module.run_grade_check(REPO, loki_url=LOKI_URL, mode="plan", now=NOW)

    session_lines = result_fields(caplog)
    assert len(session_lines) == 1
    assert session_lines[0]["result"] == "failed"

    caplog.clear()
    monkeypatch.setattr(grade_check_module, "resolve_loki_url", _fail_loki)
    with pytest.raises(KubernetesLoggingError, match="missing loki url"):
        grade_check_module.run_grade_check(REPO, mode="plan", now=NOW)

    loki_lines = result_fields(caplog)
    assert len(loki_lines) == 1
    assert loki_lines[0]["result"] == "failed"


def test_dry_run_plans_loki_url_directly_without_github_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`dry_run_grade_check` targets the Loki URL directly rather than api.github.com (#8865)."""
    from devops_cli.config.settings import load_settings

    assert grade_check_module is not None
    explicit = grade_check_module.dry_run_grade_check(
        "dan-petty/devops-cli",
        mode="plan",
        loki_url="http://loki.example.invalid:3100/",
    )
    assert explicit.requests
    assert explicit.requests[0].method == "GET"
    assert explicit.requests[0].target.startswith(
        "http://loki.example.invalid:3100/loki/api/v1/query"
    )
    assert "api.github.com/loki" not in explicit.requests[0].target

    settings = load_settings()
    monkeypatch.setattr(
        grade_check_module,
        "load_settings",
        lambda: settings.model_copy(
            update={
                "loki": settings.loki.model_copy(update={"url": "http://loki.cfg.invalid:3100"})
            }
        ),
    )
    configured = grade_check_module.dry_run_grade_check("dan-petty/devops-cli", mode="plan")
    assert configured.requests[0].target.startswith(
        "http://loki.cfg.invalid:3100/loki/api/v1/query"
    )
