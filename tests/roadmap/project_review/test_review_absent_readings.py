"""A value of the review page with no reading is "-" and its state is "Not known", never "OK" or 0
(DESIGN.md F2, #12141)."""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime, timedelta
from typing import Any, Final

import pytest

from devops_cli.roadmap.project_review.data import (
    CiCdReview,
    CiDailyPoint,
    CiWorkflowStat,
    Fact,
    FactStatus,
    MetricHistoryDelta,
    MetricTrendPoint,
    QueriedNumber,
    RepoReadiness,
    ReviewData,
    ReviewHistory,
    ReviewWindow,
    SloRow,
    SreReview,
    WindowKind,
)
from devops_cli.roadmap.project_review.history import build_review_history
from devops_cli.roadmap.project_review.page import render_review_page
from devops_cli.roadmap.project_review.presentation import build_ci_cd_context
from devops_cli.roadmap.project_review.summaries import build_section_summary

_START: Final = datetime(2026, 12, 7, tzinfo=UTC)
_DASHED_CIRCLE: Final = 'stroke-dasharray="2.6 1.8"'
_TILE: Final = re.compile(
    r'<span class="(?:kpi|slo)-label">(?P<label>[^<]*)</span>\s*'
    r'<span class="(?:kpi|slo)-value">(?P<value>[^<]*)</span>'
    r'(?:\s*<div class="kpi-meta">)?\s*(?P<mark><span class="status-mark.*?</span></span>)?',
    re.DOTALL,
)


def _fact(fact_id: str, value: Any, status: FactStatus = FactStatus.OK) -> Fact:
    return Fact(
        id=fact_id,
        section="kubernetes",
        value=value,
        unit="count",
        n=None,
        source="test",
        query="q",
        definition=f"Definition of {fact_id}.",
        read_at=_START,
        status=status,
        reason="" if status is FactStatus.OK else "The source did not answer.",
    )


def _slo(slo: str, *, events: float, status: Any, burn: float | None) -> SloRow:
    service, _, name = slo.partition("/")
    return SloRow(
        slo=slo,
        service=service,
        name=name,
        sli_definition="Good / total",
        objective=0.99,
        events=QueriedNumber(value=events, query="q"),
        bad_events=QueriedNumber(value=0.0, query="q"),
        sli=QueriedNumber(value=1.0, query="q") if events else None,
        budget=QueriedNumber(value=events * 0.01, query="q"),
        budget_used=QueriedNumber(value=0.0, query="q"),
        budget_left=QueriedNumber(value=1.0, query="q"),
        burn_rate=QueriedNumber(value=burn, query="q") if burn is not None else None,
        status=status,
    )


def _review(*facts: Fact, **parts: Any) -> ReviewData:
    return ReviewData(
        repo="example/project",
        window=ReviewWindow(
            kind=WindowKind.WEEK,
            id="2026-W50",
            base_sha="a" * 40,
            head_sha="b" * 40,
            start=_START,
            end=_START + timedelta(days=7),
            previous_id=None,
        ),
        facts=list(facts),
        **parts,
    )


def _tiles(page: str) -> dict[str, tuple[str, str]]:
    """The value and the state mark of each tile, by its label."""
    return {
        html.unescape(m["label"]): (html.unescape(m["value"]), m["mark"] or "")
        for m in _TILE.finditer(page)
    }


def _state(mark: str) -> str:
    return re.sub(r"<[^>]+>", "", mark)


def _highlight(page: str, label: str) -> str:
    found = re.search(rf"<li>((?:(?!</li>).)*<strong>{label}:</strong>.*?)</li>", page, re.DOTALL)
    assert found is not None, label
    return found[1]


def test_no_burn_rate_and_no_ci_run_are_not_known() -> None:
    """The burn-rate tile and the performance line show the dashed circle, and no "OK"."""
    page = render_review_page(
        _review(sre=SreReview(slos=[_slo("api/avail", events=100, status="met", burn=None)]))
    )
    value, burn_mark = _tiles(page)["Peak window burn rate"]
    performance = _highlight(page, "Performance")

    assert value == "-"
    for part in (burn_mark, performance):
        assert "Not known" in part
        assert _DASHED_CIRCLE in part
        assert "OK" not in part


def test_a_tile_with_no_number_is_not_known() -> None:
    """No headline tile of a review with no reading holds a zero or "OK"."""
    tiles = _tiles(render_review_page(_review(_fact("git.commits", None, FactStatus.ERROR))))
    for label in (
        "Commits",
        "Pull requests merged",
        "Issues closed / opened",
        "CI/CD success rate",
        "CI/CD avg duration",
    ):
        value, mark = tiles[label]
        assert (value, _state(mark)) == ("-", "Not known"), label


def test_an_slo_with_no_event_does_not_count_as_healthy() -> None:
    """An SLO with no event has a budget of 100 % by calculation. The page does not show it as a
    healthy budget, and it tells the number of SLOs with too few events."""
    idle = _slo("runner/duration", events=0, status="low sample", burn=None)
    page = render_review_page(
        _review(sre=SreReview(slos=[idle, _slo("api/avail", events=100, status="met", burn=0.2)]))
    )
    met_states = [_state(m["mark"]) for m in _TILE.finditer(page) if m["label"] == "SLOs met"]
    assert met_states == ["Not known", "Not known"]
    assert "All targets healthy" not in page
    assert "1 of 2 SLOs met objective, 1 had too few events" in _highlight(
        page, "Outages &amp; reliability"
    )

    only_idle = _tiles(render_review_page(_review(sre=SreReview(slos=[idle]))))
    value, mark = only_idle["Lowest error budget left"]
    assert (value, _state(mark)) == ("-", "Not known")


def test_a_window_with_no_event_is_no_part_of_the_average_budget() -> None:
    """The average of the prior windows leaves out the full budget of a window with no event."""
    slos = [
        SreReview(slos=[_slo("api/avail", events=events, status=status, burn=None)])
        for events, status in ((0, "low sample"), (100, "met"))
    ]
    idle, current = _review(sre=slos[0]), _review(sre=slos[1])
    history = build_review_history(current.window, [], current.sre, [idle])
    assert history is not None
    assert history.sre_deltas[0].hist_avg_budget_left is None


def test_unread_firing_hours_are_not_zero_alerts() -> None:
    """With the alert rules read and the firing hours not read, the page counts no alert as 0."""
    rules = _fact("prometheus.alert_rules", [{"labels": {"rule_group": "g"}, "value": 12}])
    unread = _fact("prometheus.alerts_firing_hours", None, FactStatus.ERROR)
    page = render_review_page(_review(rules, unread))
    tiles = _tiles(page)
    for label in ("Distinct alerts fired", "Total firing duration"):
        value, mark = tiles[label]
        assert (value, _state(mark)) == ("-", "Not known"), label
    assert _state(tiles["Configured alert rules"][1]) == "Info"
    assert "No alerts fired" not in page
    assert "0 firing alerts" not in page
    assert "None of the 12" not in page

    quiet = _tiles(render_review_page(_review(rules, _fact("prometheus.alerts_firing_hours", []))))
    value, mark = quiet["Distinct alerts fired"]
    assert (value, _state(mark)) == ("0", "OK")


def test_highlights_with_no_reading_are_not_known() -> None:
    """Each line of the executive summary says that it has no reading, and it counts nothing as 0."""
    page = render_review_page(_review())
    for label in (
        "Outages &amp; reliability",
        "Project direction",
        "Performance",
        "Evals &amp; quality",
    ):
        line = _highlight(page, label)
        assert _DASHED_CIRCLE in line, label
        assert not re.search(r"\b0 ", re.sub(r"<svg.*?</svg>", "", line)), label


def test_a_throttled_container_is_a_warning_with_no_ci_run() -> None:
    """An abnormal reading wins over a missing CI reading in the performance line."""
    throttled = _fact(
        "prometheus.cpu_throttling", [{"labels": {"container": "worker"}, "value": 0.4}]
    )
    assert "status-warn" in _highlight(render_review_page(_review(throttled)), "Performance")


@pytest.mark.parametrize(
    ("section", "facts", "expected", "refused"),
    [
        (
            "kubernetes",
            [_fact("prometheus.node_oom_kills", 0)],
            "no reading of the memory use, the CPU throttling and the container restarts",
            "ran with no OOM kills",
        ),
        (
            "alerts",
            [_fact("prometheus.notifications", 4)],
            "The firing hours of the alerts are not known",
            "zero delivery failures",
        ),
        (
            "activity",
            [_fact("listing.issues_opened", 5)],
            "an unknown number of merged pull requests",
            " 0 ",
        ),
        (
            "changes",
            [_fact("git.commit_types", {"fix": 3})],
            "an unknown number of commits",
            " 0 ",
        ),
        (
            "dependencies",
            [_fact("listing.renovate_opened", 5)],
            "merged an unknown number of dependency updates",
            " 0 ",
        ),
    ],
)
def test_a_section_summary_names_what_has_no_reading(
    section: str, facts: list[Fact], expected: str, refused: str
) -> None:
    """The summary of a section with one reading does not state the other values as 0 or healthy."""
    text = build_section_summary(section, section, facts, _review(*facts))
    assert expected in text
    assert refused not in text


def test_metric_summary_counts_the_metrics_that_moved() -> None:
    """The metric summary counts each metric that rose or fell, and names the largest change."""
    history = ReviewHistory(
        prior_windows=["2026-W49"],
        metric_deltas=[
            MetricHistoryDelta(
                fact_id=fact_id,
                section="changes",
                unit="count",
                current=current,
                previous=100.0,
                hist_avg=100.0,
                series=[MetricTrendPoint(window_id="2026-W50", value=current)],
            )
            for fact_id, current in (
                ("git.commits", 150.0),
                ("git.releases", 110.0),
                ("git.churn", 90.0),
            )
        ],
    )
    page = render_review_page(_review(history=history))
    assert "(2 rose, 1 declined)" in page
    assert "The largest shift was Commits at +50% vs avg" in page


def test_a_repository_with_an_unreadable_check_is_not_ok() -> None:
    """The readiness state of a repository is "Not known" while a check has no reading."""
    facts = [
        _fact("OWN-1", {"state": "met"}),
        _fact("OWN-2", {"state": "not readable"}),
    ]
    page = render_review_page(
        _review(readiness=[RepoReadiness(repo="example/project", facts=facts)])
    )
    row = page.split("Repository production readiness checks.")[1].split("</table>")[0]
    assert "Not known" in row
    assert "OK" not in row
    assert "passed 1 of 2 checks (1 not known)" in page


def test_a_ci_run_with_no_duration_draws_no_bar() -> None:
    """A day and a workflow with no measured duration have no value in the duration charts."""
    ci = CiCdReview(
        status=FactStatus.OK,
        total_runs=2,
        succeeded=2,
        success_rate=1.0,
        daily=[CiDailyPoint(date="2026-12-08", runs=2, succeeded=2, failed=0, success_rate=1.0)],
        workflows=[CiWorkflowStat(name="CI", runs=2, succeeded=2, failed=0, success_rate=1.0)],
    )
    _, charts = build_ci_cd_context(_review(ci_cd=ci), {})
    data = {spec["id"]: [ds["data"] for ds in spec["datasets"]] for spec in charts}
    assert data["chart-ci-daily-duration"] == [[None]]
    assert data["chart-ci-workflows-duration"] == [[None], [None]]
