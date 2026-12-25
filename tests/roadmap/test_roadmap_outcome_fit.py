"""Tests for Phase B weekly fit of soft-cap values, cuts, and Wilson fix rates (#4871)."""

from __future__ import annotations

import ast
import itertools
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.roadmap.decision_point import (
    DecisionPoint,
    DecisionRecord,
    Mode,
    OutcomeRecord,
    Resolver,
    ResolverChain,
)
from devops_cli.roadmap.decision_step import Band, Cut, Thresholds
from tests.support.paths import REPO_ROOT

NOW = datetime(2026, 12, 5, 4, 0, tzinfo=UTC)


def _thresholds(
    *,
    step: str = "brain.reference_relevance",
    continue_below: float = 0.5,
    flag_at: float = 0.9,
    pinned: bool = False,
    point_pinned: bool = False,
) -> Thresholds:
    return Thresholds(
        step=step,
        model="typesafe/jev-1.14",
        fitted="2026-11-26",
        cases=0,
        cuts={"off_need": Cut(continue_below=continue_below, flag_at=flag_at, pinned=pinned)},
        pinned=point_pinned,
        report={"source": "default"},
    )


def _mixed_pairs(
    point: str,
    *,
    must_run_probs: list[float],
    must_not_run_probs: list[float],
    prefix: str = "c",
) -> tuple[list[DecisionRecord], list[OutcomeRecord]]:
    decisions: list[DecisionRecord] = []
    outcomes: list[OutcomeRecord] = []
    for idx, prob in enumerate(must_not_run_probs):
        cid = f"{prefix}-neg-{idx}"
        decisions.append(
            DecisionRecord(
                id=cid,
                point=point,
                subject=str(idx),
                mode=Mode.SHADOW,
                resolver=Resolver.MODEL,
                band=Band.CONTINUE,
                answers={"off_need": prob},
            )
        )
        outcomes.append(OutcomeRecord(id=cid, point=point, must_run=False, weight=1, result="ok"))
    offset = len(must_not_run_probs)
    for idx, prob in enumerate(must_run_probs):
        cid = f"{prefix}-pos-{idx}"
        decisions.append(
            DecisionRecord(
                id=cid,
                point=point,
                subject=str(idx + offset),
                mode=Mode.SHADOW,
                resolver=Resolver.MODEL,
                band=Band.REVIEW,
                answers={"off_need": prob},
            )
        )
        outcomes.append(OutcomeRecord(id=cid, point=point, must_run=True, weight=1, result="miss"))
    return decisions, outcomes


def _labelled_pairs(
    point: str,
    *,
    pos: int,
    neg: int,
    pos_prob: float = 0.85,
    neg_prob: float = 0.25,
    prefix: str = "c",
) -> tuple[list[DecisionRecord], list[OutcomeRecord]]:
    return _mixed_pairs(
        point,
        must_run_probs=[pos_prob] * pos,
        must_not_run_probs=[neg_prob] * neg,
        prefix=prefix,
    )


class _FakePullWriter:
    def __init__(self) -> None:
        self.commits: list[dict[str, Any]] = []
        self.pulls: list[dict[str, Any]] = []
        self.default_branch_pushes: list[str] = []

    def open_pull(
        self,
        *,
        branch: str,
        base: str,
        title: str,
        body: str,
        files: dict[str, str],
    ) -> int:
        if branch == base:
            self.default_branch_pushes.append(branch)
        self.commits.append({"branch": branch, "files": dict(files)})
        pr_num = len(self.pulls) + 1
        self.pulls.append(
            {"number": pr_num, "branch": branch, "base": base, "title": title, "body": body}
        )
        return pr_num


def test_outcome_floor_keeps_default_under_30(caplog: pytest.LogCaptureFixture) -> None:
    """Fewer than 30 labelled outcomes keeps cut values unchanged and logs source=default."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _labelled_pairs("brain.reference_relevance", pos=14, neg=15)

    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )

    assert res.source == "default"
    assert res.thresholds.cuts["off_need"].continue_below == 0.5
    assert any("source=default" in r.message and "n=29" in r.message for r in caplog.records)


def test_label_floor_keeps_default_when_one_label_below_10(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Forty outcomes with only 9 in must_run keeps source=default."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _labelled_pairs("brain.reference_relevance", pos=9, neg=31)

    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )

    assert res.source == "default"
    assert res.thresholds.cuts["off_need"].continue_below == 0.5
    assert any("source=default" in r.message for r in caplog.records)


def test_held_out_half_failure_keeps_default_and_logs(caplog: pytest.LogCaptureFixture) -> None:
    """When first-half cut misses bar on second half, keeps default and logs held-out result."""
    from devops_cli.roadmap.decision_fit import CutScore, halves
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _labelled_pairs("brain.reference_relevance", pos=20, neg=20)
    names = sorted(d.id for d in decisions)
    strata = {d.id: ("1" if o.must_run else "0") for d, o in zip(decisions, outcomes, strict=True)}
    half_a, _half_b = halves(names, strata, seed=0)
    half_a_set = set(half_a)
    adjusted_decisions = [
        d.model_copy(update={"answers": {"off_need": 0.9}})
        if d.id in half_a_set and o.must_run
        else d.model_copy(update={"answers": {"off_need": 0.4}})
        if o.must_run
        else d
        for d, o in zip(decisions, outcomes, strict=True)
    ]

    def _zero_loss(score: CutScore) -> bool:
        return score.lost == 0

    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        adjusted_decisions,
        outcomes,
        window_days=14,
        bar_fn=_zero_loss,
        today=NOW.date(),
    )

    assert res.source == "default"
    assert res.thresholds.cuts["off_need"].continue_below == 0.5
    assert any("halves_passed=false" in r.message for r in caplog.records)


def _answer_pairs(
    point: str, rows: list[tuple[dict[str, float], bool, int]]
) -> tuple[list[DecisionRecord], list[OutcomeRecord]]:
    """One decision with its outcome for each row of answers, `must_run` and weight."""
    decisions: list[DecisionRecord] = []
    outcomes: list[OutcomeRecord] = []
    for idx, (answers, must_run, weight) in enumerate(rows):
        cid = f"c-{'pos' if must_run else 'neg'}-{idx}"
        decisions.append(
            DecisionRecord(
                id=cid,
                point=point,
                subject=str(idx),
                mode=Mode.SHADOW,
                resolver=Resolver.MODEL,
                band=Band.REVIEW if must_run else Band.CONTINUE,
                answers=answers,
            )
        )
        outcomes.append(
            OutcomeRecord(
                id=cid,
                point=point,
                must_run=must_run,
                weight=weight,
                result="miss" if must_run else "ok",
            )
        )
    return decisions, outcomes


def _two_question_pairs(
    point: str,
) -> tuple[list[DecisionRecord], list[OutcomeRecord]]:
    must_run = [({"q1": 0.52, "q2": 0.1}, True, 1)] * 20
    return _answer_pairs(point, must_run + [({"q1": 0.52, "q2": 0.05}, False, 1)] * 20)


def _two_question_thresholds(*, continue_below: float = 0.5, flag_at: float = 0.9) -> Thresholds:
    return Thresholds(
        step="brain.reference_relevance",
        model="typesafe/jev-1.14",
        fitted="2026-11-26",
        cases=0,
        cuts={
            "q1": Cut(continue_below=continue_below, flag_at=flag_at),
            "q2": Cut(continue_below=continue_below, flag_at=flag_at),
        },
        report={"source": "default"},
    )


def test_clamped_cut_misses_bar_writes_safe_cut(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """#11502 fixture: the clamp raises 0.225 to 0.375, loses 4 cases and is written refused."""
    from devops_cli.roadmap.decision_fit import evaluate_cuts
    from devops_cli.roadmap.decision_point import join as join_records
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _mixed_pairs(
        "brain.reference_relevance",
        must_run_probs=[0.35] * 4 + [0.9] * 16,
        must_not_run_probs=[0.1] * 20,
    )
    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )

    assert res.thresholds.cuts["off_need"].continue_below == 0.375
    assert res.halves_passed is False
    assert res.thresholds.report["halves_passed"] is False
    assert res.changed is True
    assert res.clamped_lost == 4
    assert (
        "outcome_fit clamped_bar point=brain.reference_relevance halves_passed=false lost=4 cases=40"
    ) in caplog.messages
    cases = join_records(decisions, outcomes).fit_cases()
    previous_lost = evaluate_cuts(cases, prev.cuts).lost
    assert evaluate_cuts(cases, res.thresholds.cuts).lost == 4
    assert evaluate_cuts(cases, res.thresholds.cuts).lost == previous_lost


def test_clamped_cut_losing_fewer_cases_is_written_refused() -> None:
    """The input of #11556: the previous cut loses 10 cases, and the clamped cut loses 4."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    decisions, outcomes = _mixed_pairs(
        "brain.reference_relevance",
        must_run_probs=[0.35] * 4 + [0.4] * 6 + [0.9] * 10,
        must_not_run_probs=[0.1] * 20,
    )
    res = fit_point_cuts(
        "brain.reference_relevance",
        _thresholds(continue_below=0.5, flag_at=0.9),
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )

    assert res.thresholds.cuts["off_need"].continue_below == 0.375
    assert res.thresholds.report["halves_passed"] is False
    assert res.clamped_lost == 4


def test_clamped_cut_losing_more_cases_keeps_previous_cuts(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A clamped cut that loses 20 must-run cases while the previous cuts lose none is kept."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _two_question_thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _two_question_pairs("brain.reference_relevance")
    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )

    assert res.thresholds.cuts == prev.cuts
    assert res.halves_passed is False
    assert res.changed is False
    assert res.clamped_lost == 20
    assert any("clamped_bar" in m and "lost=20" in m for m in caplog.messages)


@pytest.mark.parametrize(
    ("q1_cases", "q1_weight", "q2_cases", "q2_weight"), [(10, 5, 10, 1), (10, 1, 4, 5)]
)
def test_clamped_cut_losing_more_weight_or_more_cases_keeps_previous_cuts(
    q1_cases: int, q1_weight: int, q2_cases: int, q2_weight: int
) -> None:
    """The clamped cuts lose the cases of `q1` and find those of `q2`: as many cases with more
    weight, or more cases with less weight."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    prev = _two_question_thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _answer_pairs(
        "resolve.question_class",
        [({"q1": 0.55, "q2": 0.1}, True, q1_weight)] * q1_cases
        + [({"q1": 0.1, "q2": 0.4}, True, q2_weight)] * q2_cases
        + [({"q1": 0.55, "q2": 0.05}, False, 1)] * 20,
    )
    res = fit_point_cuts(
        "resolve.question_class", prev, decisions, outcomes, window_days=14, today=NOW.date()
    )

    assert res.thresholds.cuts == prev.cuts
    assert res.changed is False
    assert res.clamped_lost == q1_cases


def test_refused_clamp_brings_no_removed_question_back() -> None:
    """The records are older than the removal of the question `q2`, so they still answer it."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    both = _two_question_thresholds(continue_below=0.5, flag_at=0.9)
    prev = both.model_copy(update={"cuts": {"q1": both.cuts["q1"]}})
    decisions, outcomes = _answer_pairs(
        "resolve.question_class",
        [({"q1": 0.35, "q2": 0.1}, True, 1)] * 4
        + [({"q1": 0.9, "q2": 0.1}, True, 1)] * 16
        + [({"q1": 0.1, "q2": 0.1}, False, 1)] * 20,
    )
    res = fit_point_cuts(
        "resolve.question_class", prev, decisions, outcomes, window_days=14, today=NOW.date()
    )

    assert res.thresholds.cuts == prev.cuts
    assert res.changed is False


def test_refused_clamp_keeps_previous_cuts_with_a_question_of_no_record() -> None:
    """The records are older than the question `new_need`, so no run can score its cut."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    old = _thresholds(continue_below=0.5, flag_at=0.9)
    prev = old.model_copy(
        update={"cuts": {**old.cuts, "new_need": Cut(continue_below=0.5, flag_at=0.9)}}
    )
    decisions, outcomes = _mixed_pairs(
        "brain.reference_relevance",
        must_run_probs=[0.35] * 4 + [0.9] * 16,
        must_not_run_probs=[0.1] * 20,
    )
    res = fit_point_cuts(
        "brain.reference_relevance", prev, decisions, outcomes, window_days=14, today=NOW.date()
    )

    assert res.thresholds.cuts == prev.cuts
    assert res.changed is False
    assert res.clamped_lost == 4


def test_six_weekly_fits_reach_the_correct_cut() -> None:
    """Six weekly fits on the #11502 fixture reach 0.225 with a lost count that never rises."""
    from devops_cli.roadmap.decision_fit import evaluate_cuts
    from devops_cli.roadmap.decision_point import join as join_records
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    prev = _thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _mixed_pairs(
        "brain.reference_relevance",
        must_run_probs=[0.35] * 4 + [0.9] * 16,
        must_not_run_probs=[0.1] * 20,
    )
    cases = join_records(decisions, outcomes).fit_cases()
    results = []
    for _ in range(6):
        res = fit_point_cuts(
            "brain.reference_relevance",
            prev,
            decisions,
            outcomes,
            window_days=14,
            today=NOW.date(),
        )
        results.append(res)
        prev = res.thresholds

    cuts = [r.thresholds.cuts["off_need"].continue_below for r in results]
    assert cuts[:3] == [0.375, 0.2812, 0.225]
    assert [r.halves_passed for r in results[:3]] == [False, True, True]
    lost = [evaluate_cuts(cases, r.thresholds.cuts).lost for r in results]
    assert lost == [4, 0, 0, 0, 0, 0]
    assert all(later <= earlier for earlier, later in itertools.pairwise(lost))


def test_refused_clamp_keeps_mode_on_refused(tmp_path: Path) -> None:
    """A cuts file from a refused clamped cut keeps mode on refused."""
    from devops_cli.roadmap.decision_table import check_modes
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    prev = _thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _mixed_pairs(
        "brain.reference_relevance",
        must_run_probs=[0.35] * 4 + [0.9] * 16,
        must_not_run_probs=[0.1] * 20,
    )
    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )
    path = tmp_path / "brain_reference_relevance_cuts.json"
    path.write_text(res.thresholds.model_dump_json(), encoding="utf-8")

    with pytest.raises(ValueError, match=r"brain\.reference_relevance"):
        check_modes({"brain.reference_relevance": "on"}, {"brain.reference_relevance": path})


@pytest.mark.parametrize(
    ("point", "changed", "state"),
    [
        (
            "brain.reference_relevance",
            True,
            "cut written with halves_passed=false. Mode `on` refuses this file: if the point runs "
            "in `on`, take it out of `on` before the merge",
        ),
        ("refine.max_tries", True, "cut written with halves_passed=false"),
        ("brain.reference_relevance", False, "previous cuts kept"),
    ],
)
def test_build_pr_body_names_refused_clamped_cut(point: str, changed: bool, state: str) -> None:
    """The fit report names a refused clamped cut with its lost count, and the points whose mode
    `on` refuses the written file."""
    from devops_cli.roadmap.outcome_fit import CutFitResult, _build_pr_body

    body = _build_pr_body(
        repo="acme/widgets",
        held_jobs=["implement"],
        unheld_jobs=[],
        cut_results={
            point: CutFitResult(
                point=point,
                thresholds=_thresholds(continue_below=0.375, flag_at=0.9),
                source="fitted" if changed else "default",
                n=40,
                window_days=14,
                halves_passed=False,
                changed=changed,
                clamped_lost=4,
            )
        },
        soft_results={},
        proposed_ceilings={},
    )

    assert f"### Refused clamped cuts\n- `{point}`: lost=4, n=40, {state}\n" in body


def test_build_pr_body_omits_refused_section_without_refusal() -> None:
    """A fit with no refused clamped cut holds no refused section."""
    from devops_cli.roadmap.outcome_fit import CutFitResult, _build_pr_body

    body = _build_pr_body(
        repo="acme/widgets",
        held_jobs=["implement"],
        unheld_jobs=[],
        cut_results={
            "brain.reference_relevance": CutFitResult(
                point="brain.reference_relevance",
                thresholds=_thresholds(),
                source="fitted",
                n=40,
                window_days=14,
                halves_passed=True,
                changed=False,
            )
        },
        soft_results={},
        proposed_ceilings={},
    )

    assert "### Refused clamped cuts" not in body


def test_clamped_cut_meets_bar_is_written(caplog: pytest.LogCaptureFixture) -> None:
    """A clamp that moves the cut to 0.6 still skips no case that must run."""
    from devops_cli.roadmap.decision_fit import evaluate_cuts
    from devops_cli.roadmap.decision_point import join as join_records
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _thresholds(continue_below=0.8, flag_at=0.95)
    decisions, outcomes = _mixed_pairs(
        "brain.reference_relevance",
        must_run_probs=[0.72] * 10 + [0.95] * 10,
        must_not_run_probs=[0.1] * 20,
    )
    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )

    assert res.thresholds.cuts["off_need"].continue_below == 0.6
    assert res.halves_passed is True
    assert res.changed is True
    cases = join_records(decisions, outcomes).fit_cases()
    assert evaluate_cuts(cases, res.thresholds.cuts).lost == 0


def test_clamped_cut_is_checked_with_the_given_bar() -> None:
    """A bar that permits 4 lost cases accepts the clamped cut that the default bar refuses."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    decisions, outcomes = _mixed_pairs(
        "brain.reference_relevance",
        must_run_probs=[0.35] * 4 + [0.9] * 16,
        must_not_run_probs=[0.1] * 20,
    )
    res = fit_point_cuts(
        "brain.reference_relevance",
        _thresholds(continue_below=0.5, flag_at=0.9),
        decisions,
        outcomes,
        window_days=14,
        bar_fn=lambda score: score.lost <= 4,
        today=NOW.date(),
    )

    assert res.thresholds.cuts["off_need"].continue_below == 0.375
    assert res.halves_passed is True


def test_clamped_paths_log_one_signal_line_per_signal(caplog: pytest.LogCaptureFixture) -> None:
    """Both the kept-default and the clamped paths write one signal line per signal."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    decisions, outcomes = _mixed_pairs(
        "brain.reference_relevance",
        must_run_probs=[0.35] * 4 + [0.9] * 16,
        must_not_run_probs=[0.1] * 20,
    )
    fit_point_cuts(
        "brain.reference_relevance",
        _thresholds(continue_below=0.5, flag_at=0.9),
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )
    signal = "outcome_fit signal=brain.reference_relevance.off_need.continue_below"
    assert [m for m in caplog.messages if "outcome_fit signal=" in m] == [
        f"{signal} value=0.3750 source=fitted n=40 window=14d clamped=true"
    ]
    caplog.clear()

    decisions, outcomes = _two_question_pairs("brain.reference_relevance")
    fit_point_cuts(
        "brain.reference_relevance",
        _two_question_thresholds(continue_below=0.5, flag_at=0.9),
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )
    assert [m for m in caplog.messages if "outcome_fit signal=" in m] == [
        "outcome_fit signal=brain.reference_relevance.q1.continue_below "
        "value=0.5000 source=default n=40 window=14d clamped=false",
        "outcome_fit signal=brain.reference_relevance.q2.continue_below "
        "value=0.5000 source=default n=40 window=14d clamped=false",
    ]
    caplog.clear()

    decisions, outcomes = _mixed_pairs(
        "brain.reference_relevance",
        must_run_probs=[0.72] * 10 + [0.95] * 10,
        must_not_run_probs=[0.1] * 20,
    )
    fit_point_cuts(
        "brain.reference_relevance",
        _thresholds(continue_below=0.8, flag_at=0.95),
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )
    assert [m for m in caplog.messages if "outcome_fit signal=" in m] == [
        f"{signal} value=0.6000 source=fitted n=40 window=14d clamped=true"
    ]


def test_soft_value_censoring_and_minimum_sample_floor(caplog: pytest.LogCaptureFixture) -> None:
    """Cap-stopped runs enter SurvfuncRight as censored; n < 59 keeps source=default."""
    from devops_cli.roadmap.outcome_fit import SoftCapEntry, SoftRun, fit_soft_value

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    entry = SoftCapEntry(
        signal="stage.ask_seconds",
        job="stage",
        value=728.0,
        default=728.0,
        ceiling=2000.0,
    )

    # Fewer than 59 runs -> default
    short_runs = [SoftRun(value=500.0, cap_stopped=False) for _ in range(58)]
    short_res = fit_soft_value(entry, short_runs, window_days=14)
    assert short_res.source == "default"
    assert short_res.value == 728.0
    assert any("n=58" in r.message and "source=default" in r.message for r in caplog.records)

    # Censored cap-stopped run at lower duration is >= passed-runs-only 0.95 quantile
    passed_only = [SoftRun(value=float(10 + i), cap_stopped=False) for i in range(60)]
    wide_entry = entry.model_copy(update={"value": 70.0, "default": 70.0})
    passed_res = fit_soft_value(wide_entry, passed_only, window_days=14)
    with_censored = [*passed_only, SoftRun(value=25.0, cap_stopped=True)]
    censored_res = fit_soft_value(wide_entry, with_censored, window_days=14)
    assert censored_res.value >= passed_res.value
    assert censored_res.source == "fitted"


def test_per_run_clamp_limits_jump_to_25_percent(caplog: pytest.LogCaptureFixture) -> None:
    """A 60% jump clamps to previous * 1.25 and writes a clamp log line."""
    from devops_cli.roadmap.outcome_fit import SoftCapEntry, SoftRun, fit_soft_value

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    entry = SoftCapEntry(
        signal="stage.ask_seconds",
        job="stage",
        value=100.0,
        default=100.0,
        ceiling=500.0,
    )
    runs = [SoftRun(value=160.0, cap_stopped=False) for _ in range(60)]

    res = fit_soft_value(entry, runs, window_days=14)

    assert res.value == pytest.approx(125.0)
    assert res.clamped is True
    assert any("clamped" in r.message for r in caplog.records)


def test_pinned_value_wins_for_cut_and_soft_cap(caplog: pytest.LogCaptureFixture) -> None:
    """A pinned setting keeps its exact value and writes source=pinned to the log."""
    from devops_cli.roadmap.outcome_fit import SoftCapEntry, SoftRun, fit_point_cuts, fit_soft_value

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _thresholds(continue_below=0.45, flag_at=0.88, pinned=True)
    decisions, outcomes = _labelled_pairs("brain.reference_relevance", pos=20, neg=20)
    cut_res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )
    assert cut_res.source == "pinned"
    assert cut_res.thresholds.cuts["off_need"].continue_below == 0.45

    entry = SoftCapEntry(
        signal="implement.repair_rounds",
        job="implement",
        value=3.0,
        default=3.0,
        ceiling=12.0,
        pinned=True,
    )
    soft_res = fit_soft_value(entry, [SoftRun(value=5.0) for _ in range(65)], window_days=14)
    assert soft_res.source == "pinned"
    assert soft_res.value == 3.0
    assert any("source=pinned" in r.message for r in caplog.records)


def test_pinned_cut_keeps_value_without_pinning_the_point(caplog: pytest.LogCaptureFixture) -> None:
    """A pinned cut keeps its value when another cut of the same point is fitted."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = Thresholds(
        step="brain.reference_relevance",
        model="typesafe/jev-1.14",
        fitted="2026-11-26",
        cases=0,
        cuts={
            "off_need": Cut(continue_below=0.45, flag_at=0.88, pinned=True),
            "second": Cut(continue_below=0.5, flag_at=0.9, pinned=False),
        },
        pinned=False,
        report={"source": "default"},
    )
    decisions: list[DecisionRecord] = []
    outcomes: list[OutcomeRecord] = []
    for idx in range(40):
        must_run = idx >= 20
        prob = 0.9 if must_run else 0.1
        cid = f"c-{idx}"
        decisions.append(
            DecisionRecord(
                id=cid,
                point="brain.reference_relevance",
                subject=str(idx),
                mode=Mode.SHADOW,
                resolver=Resolver.MODEL,
                band=Band.REVIEW if must_run else Band.CONTINUE,
                answers={"off_need": prob, "second": prob},
            )
        )
        outcomes.append(
            OutcomeRecord(
                id=cid,
                point="brain.reference_relevance",
                must_run=must_run,
                weight=1,
                result="miss" if must_run else "ok",
            )
        )

    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )

    assert res.thresholds.cuts["off_need"].continue_below == 0.45
    assert (
        "outcome_fit signal=brain.reference_relevance.off_need.continue_below"
        " value=0.4500 source=pinned n=40 window=14d clamped=false"
    ) in caplog.messages


def test_wilson_fix_rate_matches_22_of_25_and_uses_only_job_grade_wilson() -> None:
    """22/25 refits to point=0.88, interval=[0.70, 0.96] using job_grade.wilson_interval only."""
    from devops_cli.roadmap.outcome_fit import CodeOutcome, refit_fix_rates

    rates = refit_fix_rates([CodeOutcome(code="no_tool", fixes=22, attempts=25)])
    rate = rates["no_tool"]
    assert rate.point == pytest.approx(0.88)
    assert rate.lower == pytest.approx(0.70)
    assert rate.upper == pytest.approx(0.96)

    # Source check: outcome_fit.py calls job_grade.wilson_interval and defines no second wilson fn
    src_path = REPO_ROOT / "src" / "devops_cli" / "roadmap" / "outcome_fit.py"
    source = src_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(src_path))
    wilson_defs = [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and "wilson" in node.name.lower()
    ]
    assert wilson_defs == []
    assert "from devops_cli.roadmap.job_grade import" in source
    assert "wilson_interval" in source


def _daily_snapshots(
    days: int,
    *,
    attempts: int = 40,
    successes: int = 34,
    first_pass: int | None = None,
) -> tuple[Any, ...]:
    """Build `days` consecutive daily grade snapshots ending at `NOW`."""
    from datetime import timedelta

    from devops_cli.roadmap.job_grade import wilson_interval
    from devops_cli.roadmap.steps.grade_check import DailyGradeSnapshot

    fp = successes if first_pass is None else first_pass
    interval = wilson_interval(successes, attempts)
    ratio = successes / attempts if attempts > 0 else None
    return tuple(
        DailyGradeSnapshot(
            day=NOW - timedelta(days=days - 1 - idx),
            attempts=attempts,
            successes=successes,
            first_pass=fp,
            ratio=ratio,
            lower=interval[0] if interval is not None else None,
            upper=interval[1] if interval is not None else None,
        )
        for idx in range(days)
    )


def test_hard_ceiling_stays_reviewed_and_pr_proposes_new_ceiling(tmp_path: Path) -> None:
    """Fitted value above reviewed ceiling keeps ceiling in JSON and proposes it in PR body."""
    from devops_cli.roadmap.outcome_fit import (
        JobOutcomeData,
        SoftCapDefaults,
        SoftCapEntry,
        SoftRun,
        run_weekly_outcome_fit,
    )

    defaults_path = tmp_path / "soft_cap_defaults.json"
    entry = SoftCapEntry(
        signal="implement.repair_rounds",
        job="implement",
        value=9.0,
        default=3.0,
        ceiling=10.0,
    )
    defaults_path.write_text(
        SoftCapDefaults(signals={"implement.repair_rounds": entry}).model_dump_json(indent=2),
        encoding="utf-8",
    )
    writer = _FakePullWriter()

    report = run_weekly_outcome_fit(
        jobs={
            "implement": JobOutcomeData(
                daily_snapshots=_daily_snapshots(3, attempts=50, successes=42, first_pass=40),
                soft_runs={"implement.repair_rounds": [SoftRun(value=15.0) for _ in range(60)]},
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={},
        pull_writer=writer,
        repo="acme/widgets",
        now=NOW,
    )

    saved = SoftCapDefaults.model_validate_json(defaults_path.read_text(encoding="utf-8"))
    assert saved.signals["implement.repair_rounds"].value == pytest.approx(10.0)
    assert saved.signals["implement.repair_rounds"].ceiling == pytest.approx(10.0)
    assert report.proposed_ceilings["implement.repair_rounds"] > 10.0
    assert len(writer.pulls) == 1
    assert "11.25" in writer.pulls[0]["body"] or "ceiling" in writer.pulls[0]["body"].lower()


def test_grade_70_skips_fit_and_grade_80_opens_pr_at_last_value(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Grade 70 opens 0 PRs and sets rule mode at last values; Grade 80 fits and opens 1 PR."""
    from devops_cli.roadmap.outcome_fit import (
        JobOutcomeData,
        SoftCapDefaults,
        run_weekly_outcome_fit,
    )

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    cuts_path = tmp_path / "reference_relevance_cuts.json"
    cuts_path.write_text(_thresholds().model_dump_json(indent=2), encoding="utf-8")
    defaults_path = tmp_path / "soft_cap_defaults.json"
    defaults_path.write_text(
        SoftCapDefaults(signals={}).model_dump_json(indent=2), encoding="utf-8"
    )

    # 1. Under 80% (70%) -> no PR and log message
    writer_low = _FakePullWriter()
    decisions, outcomes = _labelled_pairs("brain.reference_relevance", pos=20, neg=20)
    res_low = run_weekly_outcome_fit(
        jobs={
            "brain": JobOutcomeData(
                daily_snapshots=_daily_snapshots(3, attempts=40, successes=28, first_pass=28),
                decisions_14d=decisions,
                outcomes_14d=outcomes,
                point_jobs=("brain.reference_relevance",),
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={"brain.reference_relevance": cuts_path},
        pull_writer=writer_low,
        repo="acme/widgets",
        now=NOW,
    )
    assert res_low.pull_number is None
    assert writer_low.pulls == []
    assert any("under" in r.message.lower() and "80" in r.message for r in caplog.records)

    # 2. Holds 80% (32/40 = 80%) -> fits cut and opens PR without touching default branch
    writer_ok = _FakePullWriter()
    res_ok = run_weekly_outcome_fit(
        jobs={
            "brain": JobOutcomeData(
                daily_snapshots=_daily_snapshots(3, attempts=40, successes=32, first_pass=32),
                decisions_14d=decisions,
                outcomes_14d=outcomes,
                point_jobs=("brain.reference_relevance",),
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={"brain.reference_relevance": cuts_path},
        pull_writer=writer_ok,
        repo="acme/widgets",
        now=NOW,
    )
    assert res_ok.pull_number == 1
    assert len(writer_ok.pulls) == 1
    assert writer_ok.default_branch_pushes == []
    fitted = Thresholds.load(cuts_path)
    last_cut = fitted.cuts["off_need"].continue_below
    assert last_cut != 0.5

    # 3. Grade drops from 80 to 70 between runs -> keeps last value and recommends rule mode
    writer_lost = _FakePullWriter()
    res_lost = run_weekly_outcome_fit(
        jobs={
            "brain": JobOutcomeData(
                daily_snapshots=_daily_snapshots(3, attempts=40, successes=28, first_pass=28),
                decisions_14d=decisions,
                outcomes_14d=outcomes,
                point_jobs=("brain.reference_relevance",),
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={"brain.reference_relevance": cuts_path},
        pull_writer=writer_lost,
        repo="acme/widgets",
        now=NOW,
    )
    assert res_lost.pull_number is None
    assert Thresholds.load(cuts_path).cuts["off_need"].continue_below == last_cut
    assert res_lost.point_modes["brain.reference_relevance"] == Mode.RULE
    point = DecisionPoint(
        name="brain.reference_relevance",
        questions={},
        evidence=lambda g: dict(g),
        bands={Band.CONTINUE: "ok", Band.REVIEW: "rev", Band.FLAG: "flag"},
        cuts=cuts_path,
        rule=lambda g: Band.CONTINUE if g.get("ok") else Band.REVIEW,
        asks_model=False,
    )
    chain = ResolverChain(point, res_lost.point_modes["brain.reference_relevance"])
    rec = chain.decide({"ok": True}, subject="1")
    assert rec.resolver is Resolver.RULE
    assert rec.band is Band.CONTINUE


def test_window_widening_to_28d_and_line_join(caplog: pytest.LogCaptureFixture) -> None:
    """Join parses log lines, pairs attempts by id, and widens 14d->28d when <30 outcomes."""
    from devops_cli.roadmap.outcome_fit import join_log_lines, select_window_records

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    d14, o14 = _labelled_pairs("brain.reference_relevance", pos=10, neg=10, prefix="w14")
    d28, o28 = _labelled_pairs("brain.reference_relevance", pos=20, neg=20, prefix="w28")

    joined = join_log_lines([d.line() for d in d14[:1]], [o.line() for o in o14[:1]])
    assert len(joined.cases) == 1

    window_days, selected_d, selected_o = select_window_records(d14, o14, d28, o28)
    assert window_days == 28
    assert len(selected_d) == 40
    assert len(selected_o) == 40


def test_soft_cap_defaults_file_matches_repository_defaults() -> None:
    """Repository soft_cap_defaults.json parses and matches reviewed defaults."""
    from devops_cli.config.defaults import (
        DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS,
        DEFAULT_ROADMAP_FIX_CONFLICT_HARD_CAP,
        DEFAULT_ROADMAP_FIX_CONFLICT_SOFT_CAP,
    )
    from devops_cli.roadmap.outcome_fit import SOFT_CAP_DEFAULTS_FILE, SoftCapDefaults

    data = json.loads(SOFT_CAP_DEFAULTS_FILE.read_text(encoding="utf-8"))
    parsed = SoftCapDefaults.model_validate(data)
    assert parsed.signals["implement.repair_rounds"].default == float(
        DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS
    )
    assert parsed.signals["fix_conflict.soft_cap_rounds"].default == float(
        DEFAULT_ROADMAP_FIX_CONFLICT_SOFT_CAP
    )
    assert parsed.signals["fix_conflict.soft_cap_rounds"].ceiling == float(
        DEFAULT_ROADMAP_FIX_CONFLICT_HARD_CAP
    )


def test_downward_clamp_and_existing_open_pr_update() -> None:
    """Downward clamp limits drops to 25% and GitHubPullWriter updates an existing open PR."""
    from types import SimpleNamespace

    from devops_cli.roadmap.outcome_fit import (
        GitHubPullWriter,
        SoftCapEntry,
        SoftRun,
        fit_soft_value,
    )

    entry = SoftCapEntry(
        signal="stage.ask_seconds",
        job="stage",
        value=200.0,
        default=200.0,
        ceiling=1000.0,
    )
    down = fit_soft_value(entry, [SoftRun(value=50.0) for _ in range(60)], window_days=14)
    assert down.value == pytest.approx(150.0)
    assert down.clamped is True

    class _ExistingSession:
        def rest(self, method: str, path: str, body: Any = None) -> Any:
            if path.endswith("/git/ref/heads/main"):
                return {"object": {"sha": "base123"}}
            if path.endswith("/git/commits/base123"):
                return {"tree": {"sha": "tree123"}}
            if path.endswith("/git/trees"):
                return {"sha": "newtree123"}
            if path.endswith("/git/commits"):
                return {"sha": "newcommit123"}
            return {}

    class _ExistingClient:
        def __init__(self) -> None:
            self.updated: list[int] = []

        def find_open_pull(self, repo: str, *, head: str, base: str | None = None) -> Any:
            return SimpleNamespace(number=99)

        def create_draft_pull(self, *a: Any, **kw: Any) -> Any:
            raise AssertionError("should update existing PR")

        def update_pull(self, repo: str, number: int, *, title: str, body: str) -> None:
            self.updated.append(number)

    client_existing = _ExistingClient()
    writer_existing = GitHubPullWriter(_ExistingSession(), client_existing, "acme/widgets")  # type: ignore[arg-type]
    assert (
        writer_existing.open_pull(
            branch="chore/outcome-fit-2026-12-05",
            base="main",
            title="t",
            body="b",
            files={"a": "b"},
        )
        == 99
    )
    assert client_existing.updated == [99]


def test_github_pull_writer_branches_and_updates_alternatives_fix_rates(tmp_path: Path) -> None:
    """GitHubPullWriter commits to a topic branch via draft PR, and fix_rates persist in cuts JSON."""
    from types import SimpleNamespace

    from devops_cli.exceptions import GitHubNotFoundError, ValidationError
    from devops_cli.roadmap.outcome_fit import (
        CodeOutcome,
        GitHubPullWriter,
        JobOutcomeData,
        SoftCapDefaults,
        run_weekly_outcome_fit,
    )

    alt_cuts = tmp_path / "alternatives_cuts.json"
    alt_cuts.write_text(
        json.dumps(
            {
                "step": "alternatives.reply_fixable",
                "model": "rule",
                "fitted": "2026-11-15",
                "cases": 7,
                "cuts": {},
                "report": {"fixable_codes": ["no_tool"]},
            }
        ),
        encoding="utf-8",
    )
    defaults_path = tmp_path / "soft_cap_defaults.json"
    defaults_path.write_text(
        SoftCapDefaults(signals={}).model_dump_json(indent=2), encoding="utf-8"
    )

    class _FakeSession:
        def rest(self, method: str, path: str, body: Any = None) -> Any:
            if path.endswith("/git/ref/heads/main"):
                return {"object": {"sha": "base123"}}
            if path.endswith("/git/commits/base123"):
                return {"tree": {"sha": "tree123"}}
            if path.endswith("/git/trees"):
                return {"sha": "newtree123"}
            if path.endswith("/git/commits"):
                return {"sha": "newcommit123"}
            if "/git/ref/heads/chore/" in path:
                raise GitHubNotFoundError("missing ref")
            return {}

    class _FakeClient:
        def find_open_pull(self, repo: str, *, head: str, base: str | None = None) -> Any:
            return None

        def create_draft_pull(
            self, repo: str, *, title: str, body: str, head: str, base: str
        ) -> Any:
            return SimpleNamespace(number=42)

        def update_pull(self, *a: Any, **kw: Any) -> None:
            raise AssertionError("unexpected update")

    writer_new = GitHubPullWriter(_FakeSession(), _FakeClient(), "acme/widgets")  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="Refusing to push"):
        writer_new.open_pull(branch="main", base="main", title="t", body="b", files={})

    res = run_weekly_outcome_fit(
        jobs={
            "alternatives": JobOutcomeData(
                daily_snapshots=_daily_snapshots(3, attempts=40, successes=35),
                code_outcomes=(CodeOutcome(code="no_tool", fixes=22, attempts=25),),
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={"alternatives.reply_fixable": alt_cuts},
        pull_writer=writer_new,
        repo="acme/widgets",
        now=NOW,
    )
    assert res.pull_number == 42
    saved_alt = json.loads(alt_cuts.read_text(encoding="utf-8"))
    assert saved_alt["report"]["fix_rates"]["no_tool"]["point"] == pytest.approx(0.88)


def test_held_grade_gate_skips_at_two_days_and_tunes_at_three_days(tmp_path: Path) -> None:
    """Two held daily checks propose no cap change; three held daily checks (>=0.80) tune it."""
    from devops_cli.roadmap.outcome_fit import (
        JobOutcomeData,
        SoftCapDefaults,
        SoftCapEntry,
        SoftRun,
        run_weekly_outcome_fit,
    )

    defaults_path = tmp_path / "soft_cap_defaults.json"
    entry = SoftCapEntry(
        signal="implement.repair_rounds",
        job="implement",
        value=4.0,
        default=3.0,
        ceiling=10.0,
    )
    defaults_path.write_text(
        SoftCapDefaults(signals={"implement.repair_rounds": entry}).model_dump_json(indent=2),
        encoding="utf-8",
    )
    runs = {"implement.repair_rounds": [SoftRun(value=6.0) for _ in range(60)]}

    writer_two = _FakePullWriter()
    report_two = run_weekly_outcome_fit(
        jobs={
            "implement": JobOutcomeData(
                daily_snapshots=_daily_snapshots(2, attempts=40, successes=34),
                soft_runs=runs,
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={},
        pull_writer=writer_two,
        repo="acme/widgets",
        now=NOW,
    )
    assert report_two.held_jobs == ()
    assert report_two.unheld_jobs == ("implement",)
    assert report_two.soft_results == {}
    assert writer_two.pulls == []

    writer_three = _FakePullWriter()
    report_three = run_weekly_outcome_fit(
        jobs={
            "implement": JobOutcomeData(
                daily_snapshots=_daily_snapshots(3, attempts=40, successes=34),
                soft_runs=runs,
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={},
        pull_writer=writer_three,
        repo="acme/widgets",
        now=NOW,
    )
    assert report_three.held_jobs == ("implement",)
    assert report_three.soft_results["implement.repair_rounds"].changed is True
    assert len(writer_three.pulls) == 1


def test_outcome_fit_cli_prints_without_confirm_and_opens_pr_with_confirm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`devops roadmap step outcome-fit` prints one JSON line without `--confirm` and calls
    `run_weekly_outcome_fit` with a pull writer with `--confirm` (#9117)."""
    from typer.testing import CliRunner

    from devops_cli.commands.roadmap import app as roadmap_app
    from devops_cli.roadmap.outcome_fit import (
        JobOutcomeData,
        SoftCapDefaults,
        SoftCapEntry,
        SoftRun,
    )
    from devops_cli.roadmap.steps import outcome_fit as step_mod

    defaults_path = tmp_path / "soft_cap_defaults.json"
    entry = SoftCapEntry(
        signal="implement.repair_rounds",
        job="implement",
        value=4.0,
        default=3.0,
        ceiling=10.0,
    )
    defaults_path.write_text(
        SoftCapDefaults(signals={"implement.repair_rounds": entry}).model_dump_json(indent=2),
        encoding="utf-8",
    )
    fake_jobs = {
        "implement": JobOutcomeData(
            daily_snapshots=_daily_snapshots(3, attempts=40, successes=34),
            soft_runs={"implement.repair_rounds": [SoftRun(value=6.0) for _ in range(60)]},
        )
    }
    writer = _FakePullWriter()

    monkeypatch.setattr(step_mod, "SOFT_CAP_DEFAULTS_FILE", defaults_path)
    monkeypatch.setattr(step_mod, "_registry_cuts_paths", lambda: {})
    monkeypatch.setattr(step_mod, "fetch_outcome_fit_jobs", lambda repo, url, now=None: fake_jobs)
    monkeypatch.setattr(step_mod, "GitHubPullWriter", lambda session, client, repo: writer)

    runner = CliRunner()
    res_plan = runner.invoke(
        roadmap_app,
        ["step", "outcome-fit", "--repo", "acme/widgets", "--loki-url", "http://loki.test:3100"],
    )
    assert res_plan.exit_code == 0, res_plan.output
    parsed_plan = json.loads(res_plan.stdout.strip())
    assert parsed_plan["held_jobs"] == ["implement"]
    assert parsed_plan["pull_number"] is None
    assert writer.pulls == []

    monkeypatch.setattr(step_mod, "get_github_session", lambda: type("S", (), {"client": None})())
    res_confirm = runner.invoke(
        roadmap_app,
        [
            "step",
            "outcome-fit",
            "--repo",
            "acme/widgets",
            "--loki-url",
            "http://loki.test:3100",
            "--confirm",
        ],
    )
    assert res_confirm.exit_code == 0, res_confirm.output
    parsed_confirm = json.loads(res_confirm.stdout.strip())
    assert parsed_confirm["pull_number"] == 1
    assert len(writer.pulls) == 1


def test_outcome_fit_cli_dry_run_sends_no_request(monkeypatch: pytest.MonkeyPatch) -> None:
    """`devops roadmap step outcome-fit --dry-run` prints planned requests and sends none."""
    from typer.testing import CliRunner

    from devops_cli.commands.roadmap import app as roadmap_app
    from devops_cli.roadmap.steps import outcome_fit as step_mod

    called: list[str] = []
    monkeypatch.setattr(
        step_mod,
        "fetch_outcome_fit_jobs",
        lambda *a, **kw: called.append("loki") or {},
    )
    monkeypatch.setattr(
        step_mod,
        "get_github_session",
        lambda: called.append("github"),
    )

    runner = CliRunner()
    res = runner.invoke(
        roadmap_app,
        [
            "step",
            "outcome-fit",
            "--repo",
            "acme/widgets",
            "--loki-url",
            "http://loki.test:3100",
            "--dry-run",
        ],
    )
    assert res.exit_code == 0, res.output
    assert called == []
    assert "outcome-fit" in res.output
    assert "/repos/acme/widgets/pulls" in res.output


def test_fetch_outcome_fit_jobs_and_helpers_read_loki_records(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Cover Loki decision/outcome parsing, registry helpers, and `run_outcome_fit` seams (#9117)."""
    from datetime import timedelta

    from devops_cli.k8s.logql import LogEntry
    from devops_cli.roadmap.outcome_fit import SoftCapDefaults
    from devops_cli.roadmap.steps import outcome_fit as step_mod

    assert isinstance(step_mod._registry_cuts_paths(), dict)
    assert isinstance(step_mod._points_by_job(), dict)
    assert step_mod._extract_decision_text('{"message": " decision ok "}') == "decision ok"
    assert step_mod._extract_decision_text("{not-json") == "{not-json"
    assert step_mod._extract_decision_text("plain line") == "plain line"

    recent_ts = str(int((NOW - timedelta(days=2)).timestamp() * 1e9))
    older_ts = str(int((NOW - timedelta(days=20)).timestamp() * 1e9))
    sample_decs, sample_outs = _labelled_pairs("brain.reference_relevance", pos=1, neg=1)
    dec_recent = sample_decs[0].line()
    dec_old = sample_decs[1].line()
    out_recent = sample_outs[0].line()
    entries = [
        LogEntry(timestamp=recent_ts, line=json.dumps({"message": dec_recent})),
        LogEntry(timestamp=older_ts, line=dec_old),
        LogEntry(timestamp=recent_ts, line=out_recent),
        LogEntry(timestamp=recent_ts, line="unrelated log line"),
    ]
    monkeypatch.setattr(
        step_mod,
        "fetch_daily_snapshots",
        lambda repo, url, now=None: {"brain": _daily_snapshots(3, attempts=40, successes=34)},
    )

    def _fake_window(*_a: Any, **kw: Any) -> list[LogEntry]:
        start_ns = int(kw["start"].timestamp() * 1e9)
        end_ns = int(kw["end"].timestamp() * 1e9)
        return [e for e in entries if start_ns <= int(e.timestamp) < end_ns]

    monkeypatch.setattr(step_mod, "read_loki_window", _fake_window)

    jobs = step_mod.fetch_outcome_fit_jobs("acme/widgets", "http://loki.test:3100", now=NOW)
    assert list(jobs) == ["brain"]
    assert len(jobs["brain"].decisions_28d) == 2
    assert len(jobs["brain"].decisions_14d) == 1
    assert len(jobs["brain"].outcomes_28d) == 1
    assert len(jobs["brain"].outcomes_14d) == 1

    # Cover `run_outcome_fit` dry_run, jobs=, loki_reader=, and pull_writer= branches.
    dry = step_mod.run_outcome_fit("acme/widgets", loki_url="http://loki.test:3100", dry_run=True)
    assert dry.dry_run is True

    defaults_path = tmp_path / "soft.json"
    defaults_path.write_text(SoftCapDefaults(signals={}).model_dump_json(), encoding="utf-8")
    writer = _FakePullWriter()
    res_jobs = step_mod.run_outcome_fit(
        "acme/widgets",
        jobs=jobs,
        confirm=True,
        pull_writer=writer,
        soft_cap_defaults_path=defaults_path,
        cuts_paths={},
        now=NOW,
    )
    assert res_jobs.held_jobs == ("brain",)
    res_reader = step_mod.run_outcome_fit(
        "acme/widgets",
        loki_url="http://loki.test:3100",
        loki_reader=lambda r, u, at: jobs,
        soft_cap_defaults_path=defaults_path,
        cuts_paths={},
        now=NOW,
    )
    assert res_reader.held_jobs == ("brain",)


def test_outcome_fit_cli_exclusive_flags_and_error_handling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`--dry-run` + `--confirm` and `DevOpsCLIError` both exit 1 cleanly (#9117)."""
    from typer.testing import CliRunner

    from devops_cli.commands.roadmap import app as roadmap_app
    from devops_cli.exceptions import DevOpsCLIError
    from devops_cli.roadmap.steps import outcome_fit as step_mod

    runner = CliRunner()
    res_both = runner.invoke(
        roadmap_app,
        ["step", "outcome-fit", "--repo", "acme/widgets", "--dry-run", "--confirm"],
    )
    assert res_both.exit_code == 1

    def _boom(*args: object, **kwargs: object) -> object:
        raise DevOpsCLIError("loki unavailable")

    monkeypatch.setattr(step_mod, "run_outcome_fit", _boom)
    res_err = runner.invoke(
        roadmap_app,
        ["step", "outcome-fit", "--repo", "acme/widgets", "--loki-url", "http://loki.test:3100"],
    )
    assert res_err.exit_code == 1
    assert "loki unavailable" in res_err.output


def test_read_decision_records_chunks_by_day_with_longer_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`_read_decision_records` slices the 28-day window into 1-day Loki reads with timeout 30 s
    so live Loki does not hit the default 10 s read timeout (#11186, #4843)."""
    from datetime import timedelta

    from devops_cli.roadmap.steps import outcome_fit as step_mod

    seen: list[tuple[object, object, object]] = []

    def _capture(_query: object, _url: str, **kw: object) -> list[object]:
        seen.append((kw.get("start"), kw.get("end"), kw.get("timeout")))
        return []

    monkeypatch.setattr(step_mod, "read_loki_window", _capture)
    start = NOW - timedelta(days=28)
    step_mod._read_decision_records("http://loki.test:3100", start=start, end=NOW)

    assert len(seen) == 28
    assert seen[0][0] == start
    assert seen[-1][1] == NOW
    assert all(
        (slice_end - slice_start) <= timedelta(days=1) and timeout == 30.0  # type: ignore[operator]
        for slice_start, slice_end, timeout in seen
    )
