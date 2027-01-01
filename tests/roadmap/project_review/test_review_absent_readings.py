"""A value of the review page with no reading is "-" and its state is "Not known", never "OK" or 0
(DESIGN.md F2, #12141)."""

from __future__ import annotations

import html
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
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
    SelfImprovementReview,
    SloRow,
    SreReview,
    WindowKind,
)
from devops_cli.roadmap.project_review.history import build_review_history
from devops_cli.roadmap.project_review.page import render_review_page
from devops_cli.roadmap.project_review.presentation import build_ci_cd_context
from devops_cli.roadmap.project_review.rebuild import _load_review_data
from devops_cli.roadmap.project_review.review import render_review
from devops_cli.roadmap.project_review.summaries import build_section_summary

_START: Final = datetime(2026, 12, 7, tzinfo=UTC)
_DASHED_CIRCLE: Final = 'stroke-dasharray="2.6 1.8"'
_TILE: Final = re.compile(
    r'<span class="(?:kpi|slo)-label">(?P<label>[^<]*)</span>\s*'
    r'<span class="(?:kpi|slo)-value">(?P<value>[^<]*)</span>'
    r'(?:\s*<div class="kpi-meta">)?\s*(?P<mark><span class="status-mark.*?</span></span>)?',
    re.DOTALL,
)


def _fact(
    fact_id: str, value: Any, status: FactStatus = FactStatus.OK, *, n: int | None = None
) -> Fact:
    return Fact(
        id=fact_id,
        section="kubernetes",
        value=value,
        unit="count",
        n=n,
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


_MET: Final = _slo("api/avail", events=100, status="met", burn=0.2)
_BREACHED: Final = _slo("api/latency", events=100, status="breached", burn=0.2)
_FEW_EVENTS: Final = _slo("runner/duration", events=3, status="low sample", burn=0.0)
_GREEN_CI: Final = CiCdReview(
    status=FactStatus.OK, total_runs=20, succeeded=20, success_rate=1.0, avg_duration_s=60.0
)
_CLUSTER: Final = (
    ("prometheus.node_oom_kills", 0),
    ("prometheus.working_set_over_limit", []),
    ("prometheus.cpu_throttling", []),
    ("prometheus.restarting_containers", []),
    ("prometheus.alerts_firing_hours", []),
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


def _bars(page: str, chart: str) -> dict[str, dict[str, Any]]:
    """The values of a chart of the page, by the name of the series and then by the label."""
    found = re.search(r'<script id="review-charts-data"[^>]*>(.*?)</script>', page, re.DOTALL)
    assert found is not None
    spec = next(spec for spec in json.loads(found[1]) if spec["id"] == chart)
    return {
        series["label"]: dict(zip(spec["labels"], series["data"], strict=True))
        for series in spec["datasets"]
    }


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


_CI_TILES: Final = (
    "CI/CD success rate",
    "Success rate",
    "CI/CD avg duration",
    "Mean duration",
    "Completed runs",
)


def test_a_tile_with_no_number_is_not_known() -> None:
    """No tile of a review with no reading holds a zero or "OK"."""
    no_run = CiCdReview(status=FactStatus.OK)
    tiles = _tiles(
        render_review_page(_review(_fact("git.commits", None, FactStatus.ERROR), ci_cd=no_run))
    )
    for label in (
        "Commits",
        "Pull requests merged",
        "Issues closed / opened",
        "CI/CD success rate",
        "CI/CD avg duration",
        "Success rate",
        "Mean duration",
        "Median / p95 duration",
    ):
        value, mark = tiles[label]
        assert (value, _state(mark)) == ("-", "Not known"), label
    value, mark = tiles["Completed runs"]
    assert (value, _state(mark)) == ("0", "Info")


def test_half_a_reading_is_not_ok() -> None:
    """The tile of the closed and opened issues is not "OK" when only one of them was read."""
    closed = _fact("listing.issues_closed", {"completed": 3}, n=3)
    value, mark = _tiles(render_review_page(_review(closed)))["Issues closed / opened"]
    assert (value, _state(mark)) == ("3 / -", "Not known")


@pytest.mark.parametrize(
    ("missing", "line", "name"),
    [
        ("prometheus.node_oom_kills", "Outages &amp; reliability", "the OOM kills"),
        ("prometheus.working_set_over_limit", "Performance", "the memory use"),
        ("prometheus.cpu_throttling", "Performance", "the CPU throttling"),
    ],
)
def test_a_healthy_line_needs_the_reading_of_the_cluster(
    missing: str, line: str, name: str
) -> None:
    """A met SLO and a green CI run give no "OK" while a reading that can change it is missing."""
    parts = {"sre": SreReview(slos=[_MET]), "ci_cd": _GREEN_CI}
    all_read = [_fact(fact_id, value) for fact_id, value in _CLUSTER]
    assert "status-ok" in _highlight(render_review_page(_review(*all_read, **parts)), line)

    facts = [
        _fact(fact_id, value, FactStatus.ERROR if fact_id == missing else FactStatus.OK)
        for fact_id, value in _CLUSTER
    ]
    found = _highlight(render_review_page(_review(*facts, **parts)), line)
    assert "status-unknown" in found
    assert f"There is no reading of {name}." in found


def test_a_week_with_no_closed_issue_is_a_reading() -> None:
    """The query of the closed issues gives a row for each reason. A week with no closed issue has
    no row, and its count is 0."""
    page = render_review_page(
        _review(_fact("listing.issues_closed", {}, n=0), _fact("listing.issues_opened", 5))
    )
    line = _highlight(page, "Project direction")
    assert "status-warn" in line
    assert "0 closed versus 5 opened" in line
    assert "closing 0 issues and opening 5 issues" in page


def test_grades_with_too_few_attempts_are_not_known() -> None:
    """The quality line of a quiet week has no "OK", and a grade has the name of its job."""
    quiet = {"job": "plan", "grade": None, "verdict": "too few", "attempts": 2}
    graded = {"job": "implement", "grade": 90, "attempts": 40}
    for grades, coverage, state, text in (
        ([quiet], None, "status-unknown", "No job had enough attempts for a grade."),
        (
            [quiet],
            0.5,
            "status-unknown",
            "No job had enough attempts for a grade; signal-loop coverage 50.0%.",
        ),
        ([quiet, graded], None, "status-ok", "implement 90.0"),
        ([quiet, quiet, quiet, graded], None, "status-ok", "implement 90.0"),
    ):
        review = _review(
            self_improvement=SelfImprovementReview(grades=grades, loop_coverage=coverage)
        )
        line = _highlight(render_review_page(review), "Evals &amp; quality")
        assert state in line
        assert text in line


def test_a_grade_below_the_lowest_band_is_a_warning() -> None:
    """A job that is graded `<60` has no number. The quality line names it first and warns, and its
    bar is not in the band of the jobs with too few attempts."""
    low = {"job": "judge", "grade": None, "verdict": "<60", "attempts": 361, "successes": 210}
    high = {"job": "implement", "grade": 90, "verdict": "90", "attempts": 40, "successes": 38}
    improvement = SelfImprovementReview(
        grades=[high, high, high, low], previous_grades=[{"job": "implement", "grade": 80}]
    )
    page = render_review_page(_review(self_improvement=improvement))

    line = _highlight(page, "Evals &amp; quality")
    assert "status-warn" in line
    assert "Workflow eval grades: judge &lt;60, implement 90.0 (+10.0)" in line
    assert "Evaluated 4 workflow grades: 1 below 60, and the others average 90.0." in html.unescape(
        page
    )
    assert _bars(page, "chart-si-grade-mix")["Jobs"] == {
        "Grade >= 90": 3,
        "Grade 60-89": 0,
        "Grade < 60": 1,
        "Too few attempts": 0,
    }


@pytest.mark.parametrize(
    ("verdicts", "state", "text"),
    [
        (["better", "removed"], "status-ok", "1 better, 0 worse (2 total)"),
        (["better", "too few"], "status-unknown", "1 better, 0 worse, 1 with no result (2 total)"),
        (["expired"], "status-unknown", "0 better, 0 worse, 1 with no result (1 total)"),
        (["pending until 2027-01-04"], "status-unknown", "1 with no result (1 total)"),
        (["worse", "measure changed"], "status-warn", "1 worse, 1 with no result (2 total)"),
        (["associated better"], "status-ok", "1 better, 0 worse (1 total)"),
        (["associated worse"], "status-warn", "0 better, 1 worse (1 total)"),
    ],
)
def test_an_intervention_with_no_result_is_no_sign_of_quality(
    verdicts: list[str], state: str, text: str
) -> None:
    """The quality line is "OK" only when each intervention has a result, and it counts the others."""
    effects = [{"item": f"#{n}", "verdict": verdict} for n, verdict in enumerate(verdicts)]
    grades = [{"job": "implement", "grade": 90, "verdict": "90", "attempts": 40}]
    review = _review(self_improvement=SelfImprovementReview(grades=grades, effects=effects))
    line = _highlight(render_review_page(review), "Evals &amp; quality")
    assert state in line
    assert text in line


@pytest.mark.parametrize(
    ("grades", "state", "text"),
    [
        (
            [{"job": "plan", "grade": None, "verdict": "too few"}],
            "status-unknown",
            "No job had enough attempts for a grade",
        ),
        ([], "status-unknown", "There is no reading of the job grades"),
        ([{"job": "judge", "grade": None, "verdict": "<60"}], "status-warn", "judge &lt;60"),
    ],
)
def test_a_better_intervention_does_not_hide_the_grades(
    grades: list[dict[str, Any]], state: str, text: str
) -> None:
    """A grade can change the state, so one better intervention gives no "OK" when no job has a
    grade or when a job is below 60."""
    effects = [{"item": "#1", "verdict": "better"}]
    review = _review(self_improvement=SelfImprovementReview(grades=grades, effects=effects))
    line = _highlight(render_review_page(review), "Evals &amp; quality")
    assert state in line
    assert text in line
    assert "1 better, 0 worse (1 total)" in line


@pytest.mark.parametrize(
    ("succeeded", "state"), [(95, "status-unknown"), (50, "status-warn")], ids=["good", "bad"]
)
def test_good_tool_calls_do_not_replace_the_grades(succeeded: int, state: str) -> None:
    """With no self-improvement data, the tool calls can give a warning and no "OK"."""
    calls = [
        {"labels": {"outcome": "ok"}, "value": succeeded},
        {"labels": {"outcome": "error"}, "value": 100 - succeeded},
    ]
    page = render_review_page(_review(_fact("prometheus.tool_calls", calls)))
    line = _highlight(page, "Evals &amp; quality")
    assert state in line
    assert f"succeeded {succeeded}.0% across 100 calls" in line
    assert "Workflow eval grade history was not attached for this window." in line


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
    assert "1 of 2 SLOs met objective (1 had too few events)" in _highlight(
        page, "Outages &amp; reliability"
    )

    only_idle = _tiles(render_review_page(_review(sre=SreReview(slos=[idle]))))
    value, mark = only_idle["Lowest error budget left"]
    assert (value, _state(mark)) == ("-", "Not known")


def test_an_slo_with_no_series_counts_as_not_known() -> None:
    """An SLO with no series is one more SLO of the tile, and it is "Not known" (#12259)."""
    page = render_review_page(_review(sre=SreReview(slos=[_MET], unmeasured_slos=["api/timeout"])))
    states = [_state(m["mark"]) for m in _TILE.finditer(page) if m["label"] == "SLOs met"]
    assert states == ["Not known", "Not known"]
    assert _tiles(page)["SLOs met"][0] == "1 / 2"
    assert "1 not known (no reading)" in page
    assert "All targets healthy" not in page
    assert "1 of 2 SLOs met objective (1 had no reading)" in _highlight(
        page, "Outages &amp; reliability"
    )
    assert "In this window 1 of 2 SLOs met objective (1 had no reading)." in page


def test_a_breached_slo_stays_above_an_slo_with_no_series() -> None:
    """A breached SLO keeps "Fail", and the section still counts the SLO with no reading."""
    page = render_review_page(
        _review(sre=SreReview(slos=[_BREACHED], unmeasured_slos=["api/timeout"]))
    )
    states = [_state(m["mark"]) for m in _TILE.finditer(page) if m["label"] == "SLOs met"]
    assert states == ["Fail", "Fail"]
    line = _highlight(page, "Outages &amp; reliability")
    assert "1 of 2 SLOs breached" in line
    assert "1 had no reading" in line


def test_an_at_risk_slo_stays_above_an_slo_with_no_series() -> None:
    """An SLO at risk keeps "Warn", and the section still counts the SLO with no reading."""
    at_risk = _slo("api/errors", events=100, status="at risk", burn=2.0)
    page = render_review_page(
        _review(sre=SreReview(slos=[at_risk], unmeasured_slos=["api/timeout"]))
    )
    states = [_state(m["mark"]) for m in _TILE.finditer(page) if m["label"] == "SLOs met"]
    assert states == ["Warn", "Warn"]
    assert "1 of 2 SLOs are at risk (1 had no reading)." in _highlight(
        page, "Outages &amp; reliability"
    )


def test_an_slo_with_no_series_has_a_row_in_the_slo_table() -> None:
    """A review with only an SLO with no series shows one row of "-" and the state "Not known"."""
    page = render_review_page(_review(sre=SreReview(unmeasured_slos=["api/timeout"])))
    assert _tiles(page)["SLOs met"][0] == "0 / 1"
    assert _state(_tiles(page)["SLOs met"][1]) == "Not known"
    table = page.split("Table 1-1. SLO attainment")[1].split("</table>")[0]
    assert "api/timeout" in table
    assert "Not known" in table
    assert _DASHED_CIRCLE in table
    numeric = re.findall(r'<td class="num">(.*?)</td>', table, re.DOTALL)
    assert [re.sub(r"<[^>]+>", "", cell) for cell in numeric] == ["-"] * 7


def test_the_terminal_names_an_slo_with_no_series() -> None:
    """The terminal prints one line with the state "Not known" for an SLO with no series."""
    text = render_review(
        _review(sre=SreReview(slos=[_MET], unmeasured_slos=["api/timeout"])),
        Path("report.html"),
    )
    assert "api/timeout: Not known (sli=-, budget_used=-)" in text


@pytest.mark.parametrize(
    ("grade", "verdict", "state"),
    [(90, "90", "status-unknown"), (50, "<60", "status-warn")],
    ids=["good-grade", "failed-grade"],
)
def test_unread_interventions_are_not_known_and_a_failed_grade_warns(
    grade: int, verdict: str, state: str
) -> None:
    """With no listing snapshot, the quality line says that the interventions were not read
    (#12259). A failed grade keeps "Warn"."""
    grades = [{"job": "implement", "grade": grade, "verdict": verdict, "attempts": 40}]
    review = _review(
        self_improvement=SelfImprovementReview(grades=grades, interventions_not_read=True)
    )
    line = _highlight(render_review_page(review), "Evals &amp; quality")
    assert state in line
    assert "interventions were not read" in line


def test_bad_tool_calls_still_warn_when_the_interventions_were_not_read() -> None:
    """With no grade and no listing snapshot, the line keeps the state and the text of the tool
    calls, and it says that the interventions were not read (#12259)."""
    calls = [
        {"labels": {"outcome": "ok"}, "value": 50},
        {"labels": {"outcome": "error"}, "value": 50},
    ]
    review = _review(
        _fact("prometheus.tool_calls", calls),
        self_improvement=SelfImprovementReview(interventions_not_read=True),
    )
    line = _highlight(render_review_page(review), "Evals &amp; quality")
    assert "status-warn" in line
    assert "succeeded 50.0% across 100 calls" in line
    assert "interventions were not read" in line


def test_a_stored_review_without_the_absent_reading_fields_renders(tmp_path: Path) -> None:
    """A stored review of an earlier window loads the two new fields with their default and
    renders (#12259)."""
    review = _review(
        sre=SreReview(slos=[_MET]),
        self_improvement=SelfImprovementReview(
            grades=[{"job": "implement", "grade": 90, "verdict": "90", "attempts": 40}]
        ),
    )
    stored = review.model_dump(mode="json")
    stored["sre"].pop("unmeasured_slos")
    stored["self_improvement"].pop("interventions_not_read")
    path = tmp_path / "data.json"
    path.write_text(json.dumps(stored), encoding="utf-8")

    loaded = _load_review_data(path)

    assert loaded.sre is not None
    assert loaded.sre.unmeasured_slos == []
    assert loaded.self_improvement is not None
    assert loaded.self_improvement.interventions_not_read is False
    page = render_review_page(loaded)
    assert "Table 1-1. SLO attainment" in page
    assert "Evals &amp; quality" in page


def test_an_slo_with_too_few_events_has_no_verdict() -> None:
    """The budget and the burn rate of 3 events are no sign of health, and each sentence that counts
    the SLOs tells how many have too few events."""
    page = render_review_page(_review(sre=SreReview(slos=[_FEW_EVENTS, _MET])))
    tiles = _tiles(page)
    assert (tiles["Lowest error budget left"][0], tiles["Peak window burn rate"][0]) == (
        "100.0%",
        "0.20\u00d7",
    )
    for label in ("Lowest error budget left", "Peak window burn rate"):
        assert _state(tiles[label][1]) == "Not known", label
    assert "In this window 1 of 2 SLOs met objective (1 had too few events)." in page

    alone = _tiles(render_review_page(_review(sre=SreReview(slos=[_FEW_EVENTS]))))
    for label in ("Lowest error budget left", "Peak window burn rate"):
        assert (alone[label][0], _state(alone[label][1])) == ("-", "Not known"), label


@pytest.mark.parametrize(
    ("status", "ratio", "mark"),
    [
        ("met", 1.0, "OK"),
        ("breached", 0.5, "Warn"),
        ("low sample", 1.0, "Not known"),
        ("low sample", 0.5, "Not known"),
    ],
)
def test_the_stage_tile_has_no_verdict_with_too_few_events(
    status: str, ratio: float, mark: str
) -> None:
    """The tile "Stage SLI" shows the ratio of 3 events, and no "OK" or "Warn" for it."""
    stage = _slo("roadmap-service/stage", events=3, status=status, burn=None)
    sre = SreReview(slos=[stage], stage_sli=QueriedNumber(value=ratio, query="q"))
    value, state = _tiles(render_review_page(_review(sre=sre)))["Stage SLI"]
    assert (value, _state(state)) == (f"{ratio:.1%}", mark)


def test_a_breached_slo_does_not_hide_the_slos_with_too_few_events() -> None:
    """Both tiles "SLOs met" say "Fail", and the section still counts the SLO with no verdict."""
    page = render_review_page(_review(sre=SreReview(slos=[_BREACHED, _FEW_EVENTS, _MET])))
    states = [_state(m["mark"]) for m in _TILE.finditer(page) if m["label"] == "SLOs met"]
    assert states == ["Fail", "Fail"]
    assert (
        "1 of 3 SLOs met objective (1 had too few events) and 1 breached error budget, led by "
        "api/latency" in page
    )
    line = _highlight(page, "Outages &amp; reliability")
    assert "1 of 3 SLOs breached" in line
    assert "error budget left; 1 had too few events)" in line


def test_the_worst_slo_has_the_least_budget() -> None:
    """The line and the section name the breached SLO of the tile "Lowest error budget left"."""
    lowest = _slo("roadmap/stage", events=100, status="breached", burn=2.0).model_copy(
        update={"budget_left": QueriedNumber(value=-2.5, query="q")}
    )
    page = render_review_page(_review(sre=SreReview(slos=[_BREACHED, lowest])))
    assert _tiles(page)["Lowest error budget left"][0] == "\u2212250.0%"
    assert "worst: roadmap/stage at \u2212250.0% error budget left" in page
    assert "led by roadmap/stage (\u2212250.0% budget left)" in page


def test_an_slo_at_risk_does_not_hide_the_slos_with_too_few_events() -> None:
    """The line of the outages counts the SLO with no verdict beside the SLO at risk."""
    at_risk = _slo("api/errors", events=100, status="at risk", burn=2.0)
    page = render_review_page(_review(sre=SreReview(slos=[at_risk, _FEW_EVENTS, _MET])))
    assert "1 of 3 SLOs are at risk (1 had too few events)." in _highlight(
        page, "Outages &amp; reliability"
    )


def test_the_terminal_shows_no_budget_for_an_slo_with_no_event() -> None:
    """The terminal prints "-" for the used budget when the SLO has no event."""
    idle = _slo("runner/duration", events=0, status="low sample", burn=None)
    text = render_review(_review(sre=SreReview(slos=[idle, _MET])), Path("report.html"))
    assert "runner/duration: low sample (sli=-, budget_used=-)" in text
    assert "api/avail: met (sli=1.000, budget_used=0.0%)" in text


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
        (
            "service",
            [_fact("prometheus.service_slo1", 0.98), _fact("prometheus.stage_errors", 3)],
            "service SLO1 at 98.0% and stage SLI at an unknown value. "
            "Pipeline stages completed an unknown number of successful runs against 3 errors.",
            "%.",
        ),
        (
            "spend",
            [_fact("prometheus.cli_spend", 5.0)],
            "LLM gateway spend of the repository of an unknown amount and CLI spend of all "
            "repositories of $5.00",
            "$0",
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


@pytest.mark.parametrize(
    ("second", "mark", "phrase", "partly"),
    [
        ("not readable", "Not known", "passed 1 of 2 checks (1 not known)", 0),
        ("partly met", "Warn", "passed 1 of 2 checks (1 partly met)", 1),
    ],
)
def test_a_repository_is_ok_only_when_each_check_is_met(
    second: str, mark: str, phrase: str, partly: int
) -> None:
    """One check with no reading, or one that is partly met, prevents "OK", and the page counts it."""
    facts = [_fact("OWN-1", {"state": "met"}), _fact("OWN-2", {"state": second})]
    page = render_review_page(
        _review(readiness=[RepoReadiness(repo="example/project", facts=facts)])
    )
    row = page.split("Repository production readiness checks.")[1].split("</table>")[0]
    assert mark in row
    assert "OK" not in row
    assert phrase in page
    assert list(_bars(page, "chart-sre-readiness")["Partly met"].values()) == [partly]


def test_the_success_rate_has_the_state_of_the_ci_runs() -> None:
    """The state of the success rate is on its own tiles. A duration has no verdict."""
    half = CiCdReview(
        status=FactStatus.OK, total_runs=20, succeeded=10, success_rate=0.5, avg_duration_s=60.0
    )
    tiles = _tiles(render_review_page(_review(ci_cd=half)))
    assert {label: _state(mark) for label, (_, mark) in tiles.items() if label in _CI_TILES} == {
        "CI/CD success rate": "Fail",
        "Success rate": "Fail",
        "CI/CD avg duration": "Info",
        "Mean duration": "Info",
        "Completed runs": "Info",
    }


def test_the_fallback_rate_has_the_limit_of_the_detailed_rate() -> None:
    """The runs on `main` are "OK" from 95 %, as the runs of the detailed source."""
    for succeeded, state in ((95, "OK"), (94, "Warn")):
        runs = _fact(
            "github_runs.main_push_runs", {"success": succeeded, "failure": 100 - succeeded}, n=100
        )
        value, mark = _tiles(render_review_page(_review(runs)))["CI/CD success rate"]
        assert (value, _state(mark)) == (f"{succeeded}.0%", state)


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
