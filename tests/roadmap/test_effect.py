"""Tests for `devops_cli.roadmap.effect` (#5175)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from devops_cli.roadmap.effect import (
    EffectVerdict,
    evaluate_guard_effect,
    evaluate_rate_effect,
    evaluate_ratio_effect,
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
