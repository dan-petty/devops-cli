"""Tests for `devops_cli.roadmap.effect` (#5175)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from devops_cli.roadmap.effect import (
    EffectVerdict,
    evaluate_efficiency_effect,
    evaluate_guard_effect,
    evaluate_rate_effect,
    evaluate_ratio_effect,
    evaluate_tool_error_effect,
)

T0 = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)


def _events(total: int, bad: int, *, hour_gap_minutes: int = 60) -> list[tuple[bool, datetime]]:
    out: list[tuple[bool, datetime]] = []
    for idx in range(total):
        success = idx >= bad
        out.append((success, T0 + timedelta(minutes=idx * hour_gap_minutes)))
    return out


def test_effect_ratio_verdicts_worse_too_few_and_measure_check() -> None:
    """Ratio effect returns `worse`, `too few`, and `check the measure` per #5175 scenarios."""
    worse = evaluate_ratio_effect(before=_events(40, 4), after=_events(40, 16))
    assert worse.verdict == EffectVerdict.WORSE

    too_few = evaluate_ratio_effect(before=_events(25, 3), after=_events(15, 5))
    assert too_few.verdict == EffectVerdict.TOO_FEW

    perfect = evaluate_ratio_effect(before=_events(40, 4), after=_events(30, 0))
    assert perfect.verdict == EffectVerdict.CHECK_THE_MEASURE


def test_effect_guard_margin_and_held_and_not_shown() -> None:
    """Small drop 0.85->0.83 with margin is `not shown`, and 200@0.85 vs 200@0.84 with 0.10 margin is `held`."""
    minor = evaluate_guard_effect(
        before=_events(100, 15, hour_gap_minutes=60),
        after=_events(100, 17, hour_gap_minutes=60),
        margin=0.10,
    )
    assert minor.verdict == EffectVerdict.NOT_SHOWN

    held = evaluate_guard_effect(
        before=_events(200, 30, hour_gap_minutes=30),
        after=_events(200, 32, hour_gap_minutes=30),
        margin=0.10,
    )
    assert held.verdict == EffectVerdict.HELD


def test_effect_target_fell_and_hourly_outlier_rejection() -> None:
    """Control-adjusted target drop 60->6 is `fell`, and >25% bad events in one hour is `not shown`."""
    fell = evaluate_rate_effect(
        target_before=60,
        target_after=6,
        control_before=100,
        control_after=100,
    )
    assert fell.verdict == EffectVerdict.FELL

    fell_glm = evaluate_rate_effect(
        target_before=[28, 32],
        target_after=[2, 4],
        control_before=[49, 51],
        control_after=[50, 50],
    )
    assert fell_glm.verdict == EffectVerdict.FELL

    # 8 failures total in after window, 3 in hour 0 (37.5% > 25%) => outlier => not shown.
    clustered_after = [
        (False, T0),
        (False, T0 + timedelta(minutes=5)),
        (False, T0 + timedelta(minutes=10)),
        *(
            [(False, T0 + timedelta(hours=i + 1)) for i in range(5)]
            + [(True, T0 + timedelta(hours=i + 6)) for i in range(32)]
        ),
    ]
    outlier = evaluate_ratio_effect(before=_events(40, 4), after=clustered_after)
    assert outlier.verdict == EffectVerdict.NOT_SHOWN


def test_bidirectional_ratio_efficiency_rate_and_tool_error_effects() -> None:
    """Verify `better`, `rose`, `no change`, `efficiency`, and `tool_error` estimators (#5219)."""
    better = evaluate_ratio_effect(
        before=_events(50, 20),
        after=_events(50, 3),
        bidirectional=True,
    )
    assert better.verdict == EffectVerdict.BETTER
    assert better.ci95_half_width is not None

    no_change = evaluate_ratio_effect(
        before=_events(200, 30, hour_gap_minutes=20),
        after=_events(200, 30, hour_gap_minutes=20),
        bidirectional=True,
        margin=0.15,
    )
    assert no_change.verdict == EffectVerdict.NO_CHANGE

    # Rate compare with exposure offset + `rose`
    rose = evaluate_rate_effect(
        target_before=[2, 3, 2],
        target_after=[30, 32, 28],
        control_before=[50, 50, 50],
        control_after=[50, 50, 50],
        exposure_before=[1000, 1000, 1000],
        exposure_after=[1000, 1000, 1000],
        allow_rose=True,
    )
    assert rose.verdict == EffectVerdict.ROSE
    assert rose.ci95_half_width is not None

    # Efficiency ratio: `too few`, `better`, `no change`
    eff_few = evaluate_efficiency_effect(
        before_totals=[100.0] * 5,
        before_successes=[True] * 5,
        after_totals=[50.0] * 5,
        after_successes=[True] * 5,
    )
    assert eff_few.verdict == EffectVerdict.TOO_FEW

    eff_better = evaluate_efficiency_effect(
        before_totals=[1000.0 + i for i in range(20)],
        before_successes=[True] * 20,
        after_totals=[200.0 + i for i in range(20)],
        after_successes=[True] * 20,
    )
    assert eff_better.verdict == EffectVerdict.BETTER

    eff_guard = evaluate_efficiency_effect(
        before_totals=[200.0] * 20,
        before_successes=[True] * 20,
        after_totals=[200.0] * 20,
        after_successes=[True] * 20,
        role="guard",
    )
    assert eff_guard.verdict == EffectVerdict.HELD

    # Tool error Binomial GLM: `too few`, `check the measure`, `better`, `guard`
    tool_few = evaluate_tool_error_effect(
        before_errors=[1, 1, 1],
        before_calls=[10, 10, 10],
        after_errors=[0, 0, 0],
        after_calls=[20, 20, 20],
    )
    assert tool_few.verdict == EffectVerdict.TOO_FEW

    tool_perfect = evaluate_tool_error_effect(
        before_errors=[5, 5, 5],
        before_calls=[50, 50, 50],
        after_errors=[0, 0, 0],
        after_calls=[50, 50, 50],
    )
    assert tool_perfect.verdict == EffectVerdict.CHECK_THE_MEASURE

    tool_better = evaluate_tool_error_effect(
        before_errors=[20, 22, 18],
        before_calls=[100, 100, 100],
        after_errors=[2, 3, 2],
        after_calls=[100, 100, 100],
    )
    assert tool_better.verdict == EffectVerdict.BETTER

    tool_guard = evaluate_tool_error_effect(
        before_errors=[4, 6, 5],
        before_calls=[190, 210, 200],
        after_errors=[5, 4, 6],
        after_calls=[205, 195, 200],
        role="guard",
    )
    assert tool_guard.verdict == EffectVerdict.HELD

    rate_no_change = evaluate_rate_effect(
        target_before=[10, 11, 9, 10],
        target_after=[10, 10, 11, 9],
        control_before=[100, 102, 98, 100],
        control_after=[100, 99, 101, 100],
        exposure_before=[1000, 1000, 1000, 1000],
        exposure_after=[1000, 1000, 1000, 1000],
        allow_rose=True,
        margin=2.0,
    )
    assert rate_no_change.verdict == EffectVerdict.NO_CHANGE

    tool_no_change = evaluate_tool_error_effect(
        before_errors=[9, 11, 10],
        before_calls=[200, 200, 200],
        after_errors=[10, 9, 11],
        after_calls=[200, 200, 200],
        margin=2.0,
    )
    assert tool_no_change.verdict == EffectVerdict.NO_CHANGE
