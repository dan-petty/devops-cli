"""Before/after effect estimators for roadmap workflow interventions (#5175)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from typing import Any, Final

import numpy as np
from pydantic import BaseModel, ConfigDict

from devops_cli.roadmap.job_grade import MIN_ATTEMPTS

_MAX_HOURLY_BAD_SHARE: Final[float] = 0.25
_MIN_CLUSTER_COUNT: Final[int] = 2
_RESAMPLES: Final[int] = 1000
_ALPHA: Final[float] = 0.05


class EffectVerdict(StrEnum):
    """Categorical verdict returned by effect estimators."""

    BETTER = "better"
    WORSE = "worse"
    TOO_FEW = "too few"
    CHECK_THE_MEASURE = "check the measure"
    HELD = "held"
    FELL = "fell"
    ROSE = "rose"
    NO_CHANGE = "no change"
    NOT_SHOWN = "not shown"


class EffectResult(BaseModel):
    """Estimated before/after intervention effect and verdict."""

    model_config = ConfigDict(frozen=True)

    verdict: EffectVerdict
    before_count: int
    after_count: int
    before_rate: float | None = None
    after_rate: float | None = None
    p_value: float | None = None
    drop_upper_bound: float | None = None
    ci95_low: float | None = None
    ci95_high: float | None = None
    ci95_half_width: float | None = None
    ci90_low: float | None = None
    ci90_high: float | None = None


def _has_hourly_outlier(events: Sequence[tuple[bool, datetime]]) -> bool:
    bad_hours = [(ts.year, ts.month, ts.day, ts.hour) for ok, ts in events if not ok]
    if len(bad_hours) < _MIN_CLUSTER_COUNT * 2:
        return False
    peak = Counter(bad_hours).most_common(1)[0][1]
    return peak >= _MIN_CLUSTER_COUNT and (peak / len(bad_hours)) > _MAX_HOURLY_BAD_SHARE


def _difference_in_means(x: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean(x) - np.mean(y))


def _change_in_means(x: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean(y) - np.mean(x))


def _bootstrap_bounds(
    before_arr: np.ndarray,
    after_arr: np.ndarray,
    *,
    seed: int,
    stat_fn: Any = _change_in_means,
) -> tuple[float, float, float, float]:
    """Return 95% `(low, high)` and 90% `(low, high)` percentile bootstrap bounds."""
    from scipy import stats

    b95 = stats.bootstrap(
        (before_arr, after_arr),
        stat_fn,
        n_resamples=_RESAMPLES,
        confidence_level=0.95,
        method="percentile",
        random_state=np.random.default_rng(seed),
    )
    b90 = stats.bootstrap(
        (before_arr, after_arr),
        stat_fn,
        n_resamples=_RESAMPLES,
        confidence_level=0.90,
        method="percentile",
        random_state=np.random.default_rng(seed),
    )
    return (
        float(b95.confidence_interval.low),
        float(b95.confidence_interval.high),
        float(b90.confidence_interval.low),
        float(b90.confidence_interval.high),
    )


def evaluate_ratio_effect(
    *,
    before: Sequence[tuple[bool, datetime]],
    after: Sequence[tuple[bool, datetime]],
    seed: int = 42,
    bidirectional: bool = False,
    margin: float = 0.10,
    min_attempts: int = MIN_ATTEMPTS,
) -> EffectResult:
    """Evaluate success ratio change from `before` to `after` using a seeded permutation test."""
    n_before, n_after = len(before), len(after)
    if n_before < min_attempts or n_after < min_attempts:
        return EffectResult(
            verdict=EffectVerdict.TOO_FEW, before_count=n_before, after_count=n_after
        )

    before_rate = sum(1 for ok, _ in before if ok) / n_before
    after_rate = sum(1 for ok, _ in after if ok) / n_after
    if _has_hourly_outlier(before) or _has_hourly_outlier(after):
        return EffectResult(
            verdict=EffectVerdict.NOT_SHOWN,
            before_count=n_before,
            after_count=n_after,
            before_rate=before_rate,
            after_rate=after_rate,
        )
    if sum(1 for ok, _ in after if ok) == n_after:
        return EffectResult(
            verdict=EffectVerdict.CHECK_THE_MEASURE,
            before_count=n_before,
            after_count=n_after,
            before_rate=before_rate,
            after_rate=after_rate,
        )

    before_arr = np.array([1.0 if ok else 0.0 for ok, _ in before], dtype=float)
    after_arr = np.array([1.0 if ok else 0.0 for ok, _ in after], dtype=float)
    ci95_low, ci95_high, ci90_low, ci90_high = _bootstrap_bounds(before_arr, after_arr, seed=seed)
    half_width = (ci95_high - ci95_low) / 2.0
    from scipy import stats

    if not bidirectional:
        perm = stats.permutation_test(
            (before_arr, after_arr),
            _difference_in_means,
            n_resamples=_RESAMPLES,
            alternative="greater",
            random_state=np.random.default_rng(seed),
        )
        pval = float(perm.pvalue)
        verdict = (
            EffectVerdict.WORSE
            if (pval < _ALPHA and after_rate < before_rate)
            else EffectVerdict.NOT_SHOWN
        )
    else:
        perm = stats.permutation_test(
            (before_arr, after_arr),
            _change_in_means,
            n_resamples=_RESAMPLES,
            alternative="two-sided",
            random_state=np.random.default_rng(seed),
        )
        pval = float(perm.pvalue)
        if pval < _ALPHA:
            verdict = EffectVerdict.BETTER if after_rate > before_rate else EffectVerdict.WORSE
        elif ci90_low >= -margin and ci90_high <= margin:
            verdict = EffectVerdict.NO_CHANGE
        else:
            verdict = EffectVerdict.NOT_SHOWN
    return EffectResult(
        verdict=verdict,
        before_count=n_before,
        after_count=n_after,
        before_rate=before_rate,
        after_rate=after_rate,
        p_value=pval,
        ci95_low=ci95_low,
        ci95_high=ci95_high,
        ci95_half_width=half_width,
        ci90_low=ci90_low,
        ci90_high=ci90_high,
    )


def evaluate_guard_effect(
    *,
    before: Sequence[tuple[bool, datetime]],
    after: Sequence[tuple[bool, datetime]],
    margin: float = 0.10,
    seed: int = 42,
) -> EffectResult:
    """Evaluate a non-inferiority guard using a seeded percentile bootstrap of `before - after`."""
    n_before, n_after = len(before), len(after)
    if n_before < MIN_ATTEMPTS or n_after < MIN_ATTEMPTS:
        return EffectResult(
            verdict=EffectVerdict.TOO_FEW, before_count=n_before, after_count=n_after
        )

    before_rate = sum(1 for ok, _ in before if ok) / n_before
    after_rate = sum(1 for ok, _ in after if ok) / n_after
    if _has_hourly_outlier(after):
        return EffectResult(
            verdict=EffectVerdict.NOT_SHOWN,
            before_count=n_before,
            after_count=n_after,
            before_rate=before_rate,
            after_rate=after_rate,
        )

    before_arr = np.array([1.0 if ok else 0.0 for ok, _ in before], dtype=float)
    after_arr = np.array([1.0 if ok else 0.0 for ok, _ in after], dtype=float)
    from scipy import stats

    boot = stats.bootstrap(
        (before_arr, after_arr),
        _difference_in_means,
        n_resamples=_RESAMPLES,
        confidence_level=0.95,
        method="percentile",
        random_state=np.random.default_rng(seed),
    )
    upper = float(boot.confidence_interval.high)
    ci95_low = -upper
    ci95_high = -float(boot.confidence_interval.low)
    verdict = EffectVerdict.HELD if upper <= margin else EffectVerdict.NOT_SHOWN
    if after_rate < before_rate and -float(boot.confidence_interval.low) < 0:
        verdict = EffectVerdict.WORSE
    return EffectResult(
        verdict=verdict,
        before_count=n_before,
        after_count=n_after,
        before_rate=before_rate,
        after_rate=after_rate,
        drop_upper_bound=upper,
        ci95_low=ci95_low,
        ci95_high=ci95_high,
        ci95_half_width=(ci95_high - ci95_low) / 2.0,
    )


def evaluate_rate_effect(
    *,
    target_before: int | Sequence[int],
    target_after: int | Sequence[int],
    control_before: int | Sequence[int],
    control_after: int | Sequence[int],
    exposure_before: Sequence[int] | None = None,
    exposure_after: Sequence[int] | None = None,
    allow_rose: bool = False,
    margin: float = 1.25,
) -> EffectResult:
    """Compare target vs control counts before and after via overdispersed Poisson GLM or 2-rate test."""
    if (
        isinstance(target_before, int)
        and isinstance(target_after, int)
        and isinstance(control_before, int)
        and isinstance(control_after, int)
    ):
        from statsmodels.stats.rates import test_poisson_2indep

        res = test_poisson_2indep(
            target_after,
            max(control_after, 1),
            target_before,
            max(control_before, 1),
            alternative="two-sided" if allow_rose else "smaller",
        )
        pval = float(res.pvalue)
        ratio_before = target_before / max(control_before, 1)
        ratio_after = target_after / max(control_after, 1)
        if pval < _ALPHA:
            verdict = (
                EffectVerdict.ROSE
                if (allow_rose and ratio_after > ratio_before)
                else (EffectVerdict.FELL if ratio_after < ratio_before else EffectVerdict.NOT_SHOWN)
            )
        else:
            verdict = EffectVerdict.NOT_SHOWN
        return EffectResult(
            verdict=verdict,
            before_count=target_before,
            after_count=target_after,
            before_rate=ratio_before,
            after_rate=ratio_after,
            p_value=pval,
        )

    tb_seq = [target_before] if isinstance(target_before, int) else list(target_before)
    ta_seq = [target_after] if isinstance(target_after, int) else list(target_after)
    cb_seq = [control_before] if isinstance(control_before, int) else list(control_before)
    ca_seq = [control_after] if isinstance(control_after, int) else list(control_after)
    endog = np.array([*cb_seq, *ca_seq, *tb_seq, *ta_seq], dtype=float)
    exog = np.array(
        [
            *([1.0, 0.0, 0.0, 0.0] for _ in cb_seq),
            *([1.0, 1.0, 0.0, 0.0] for _ in ca_seq),
            *([1.0, 0.0, 1.0, 0.0] for _ in tb_seq),
            *([1.0, 1.0, 1.0, 1.0] for _ in ta_seq),
        ],
        dtype=float,
    )
    offset = None
    if exposure_before is not None and exposure_after is not None:
        exp_vals = [
            *list(exposure_before),
            *list(exposure_after),
            *list(exposure_before),
            *list(exposure_after),
        ]
        offset = np.log(np.maximum(np.array(exp_vals, dtype=float), 1.0))
    import statsmodels.api as sm

    model = sm.GLM(endog, exog, family=sm.families.Poisson(), offset=offset)
    fit = model.fit(scale="X2") if len(endog) > exog.shape[1] else model.fit()
    coef = float(fit.params[3])
    pval = float(fit.pvalues[3])
    se = float(fit.bse[3]) if hasattr(fit, "bse") else 0.0
    z95 = 1.959963984540054
    z90 = 1.6448536269514722
    ci95_low = float(np.exp(coef - z95 * se))
    ci95_high = float(np.exp(coef + z95 * se))
    ci90_low = float(np.exp(coef - z90 * se))
    ci90_high = float(np.exp(coef + z90 * se))
    before_rate = float(sum(tb_seq) / max(sum(cb_seq), 1))
    after_rate = float(sum(ta_seq) / max(sum(ca_seq), 1))
    if pval < _ALPHA:
        if coef < 0.0:
            verdict = EffectVerdict.FELL
        elif allow_rose and coef > 0.0:
            verdict = EffectVerdict.ROSE
        else:
            verdict = EffectVerdict.NOT_SHOWN
    elif ci90_low >= (1.0 / margin) and ci90_high <= margin:
        verdict = EffectVerdict.NO_CHANGE
    else:
        verdict = EffectVerdict.NOT_SHOWN
    return EffectResult(
        verdict=verdict,
        before_count=sum(tb_seq),
        after_count=sum(ta_seq),
        before_rate=before_rate,
        after_rate=after_rate,
        p_value=pval,
        ci95_low=ci95_low,
        ci95_high=ci95_high,
        ci95_half_width=(ci95_high - ci95_low) / 2.0,
        ci90_low=ci90_low,
        ci90_high=ci90_high,
    )


def evaluate_efficiency_effect(
    *,
    before_totals: Sequence[float],
    before_successes: Sequence[bool],
    after_totals: Sequence[float],
    after_successes: Sequence[bool],
    margin: float = 1.20,
    min_successes: int = 10,
    role: str = "fix",
    seed: int = 42,
) -> EffectResult:
    """Evaluate ratio of `(all-attempt resource total) / successes` across item units (#5219)."""
    b_succ = sum(1 for ok in before_successes if ok)
    a_succ = sum(1 for ok in after_successes if ok)
    if b_succ < min_successes or a_succ < min_successes:
        return EffectResult(
            verdict=EffectVerdict.TOO_FEW,
            before_count=b_succ,
            after_count=a_succ,
        )
    before_rate = float(sum(before_totals) / b_succ)
    after_rate = float(sum(after_totals) / a_succ)
    if before_rate <= 0:
        return EffectResult(
            verdict=EffectVerdict.NOT_SHOWN,
            before_count=b_succ,
            after_count=a_succ,
            before_rate=before_rate,
            after_rate=after_rate,
        )

    b_units = np.array([t * len(before_totals) / b_succ for t in before_totals], dtype=float)
    a_units = np.array([t * len(after_totals) / a_succ for t in after_totals], dtype=float)
    from scipy import stats

    perm = stats.permutation_test(
        (b_units, a_units),
        _change_in_means,
        n_resamples=_RESAMPLES,
        alternative="two-sided",
        random_state=np.random.default_rng(seed),
    )
    pval = float(perm.pvalue)
    ratio = after_rate / before_rate

    def _ratio_stat(x: np.ndarray, y: np.ndarray) -> float:
        mx = float(np.mean(x))
        return float(np.mean(y) / mx) if mx > 0 else 1.0

    ci95_low, ci95_high, ci90_low, ci90_high = _bootstrap_bounds(
        b_units, a_units, seed=seed, stat_fn=_ratio_stat
    )
    if role == "guard":
        verdict = (
            EffectVerdict.WORSE
            if (pval < _ALPHA and ratio > margin)
            else (EffectVerdict.HELD if ci90_high <= margin else EffectVerdict.NOT_SHOWN)
        )
    elif pval < _ALPHA:
        verdict = EffectVerdict.BETTER if ratio < 1.0 else EffectVerdict.WORSE
    elif ci90_low >= (1.0 / margin) and ci90_high <= margin:
        verdict = EffectVerdict.NO_CHANGE
    else:
        verdict = EffectVerdict.NOT_SHOWN
    return EffectResult(
        verdict=verdict,
        before_count=b_succ,
        after_count=a_succ,
        before_rate=before_rate,
        after_rate=after_rate,
        p_value=pval,
        ci95_low=ci95_low,
        ci95_high=ci95_high,
        ci95_half_width=(ci95_high - ci95_low) / 2.0,
        ci90_low=ci90_low,
        ci90_high=ci90_high,
    )


def evaluate_tool_error_effect(
    *,
    before_errors: Sequence[int],
    before_calls: Sequence[int],
    after_errors: Sequence[int],
    after_calls: Sequence[int],
    margin: float = 1.25,
    role: str = "fix",
) -> EffectResult:
    """Evaluate Binomial GLM odds ratio with `scale='X2'` across daily tool-call bins (#5219)."""
    b_err, a_err = sum(before_errors), sum(after_errors)
    b_cal, a_cal = sum(before_calls), sum(after_calls)
    if b_cal < 50 or a_cal < 50 or b_err < 5 or len(before_calls) < 3 or len(after_calls) < 3:
        return EffectResult(verdict=EffectVerdict.TOO_FEW, before_count=b_cal, after_count=a_cal)
    before_rate = b_err / b_cal
    after_rate = a_err / a_cal
    if a_err == 0:
        return EffectResult(
            verdict=EffectVerdict.CHECK_THE_MEASURE,
            before_count=b_cal,
            after_count=a_cal,
            before_rate=before_rate,
            after_rate=after_rate,
        )
    succ = [
        max(c - e, 0)
        for e, c in [
            *zip(before_errors, before_calls, strict=True),
            *zip(after_errors, after_calls, strict=True),
        ]
    ]
    err = [*before_errors, *after_errors]
    endog = np.column_stack([np.array(err, dtype=float), np.array(succ, dtype=float)])
    exog = np.array(
        [*([1.0, 0.0] for _ in before_calls), *([1.0, 1.0] for _ in after_calls)], dtype=float
    )
    import statsmodels.api as sm

    model = sm.GLM(endog, exog, family=sm.families.Binomial())
    fit = model.fit(scale="X2")
    coef = float(fit.params[1])
    pval = float(fit.pvalues[1])
    se = float(fit.bse[1])
    z95, z90 = 1.959963984540054, 1.6448536269514722
    ci95_low, ci95_high = float(np.exp(coef - z95 * se)), float(np.exp(coef + z95 * se))
    ci90_low, ci90_high = float(np.exp(coef - z90 * se)), float(np.exp(coef + z90 * se))
    if role == "guard":
        verdict = (
            EffectVerdict.WORSE
            if (pval < _ALPHA and coef > 0.0)
            else (EffectVerdict.HELD if ci90_high <= margin else EffectVerdict.NOT_SHOWN)
        )
    elif pval < _ALPHA:
        verdict = EffectVerdict.BETTER if coef < 0.0 else EffectVerdict.WORSE
    elif ci90_low >= (1.0 / margin) and ci90_high <= margin:
        verdict = EffectVerdict.NO_CHANGE
    else:
        verdict = EffectVerdict.NOT_SHOWN
    return EffectResult(
        verdict=verdict,
        before_count=b_cal,
        after_count=a_cal,
        before_rate=before_rate,
        after_rate=after_rate,
        p_value=pval,
        ci95_low=ci95_low,
        ci95_high=ci95_high,
        ci95_half_width=(ci95_high - ci95_low) / 2.0,
        ci90_low=ci90_low,
        ci90_high=ci90_high,
    )


__all__ = [
    "EffectResult",
    "EffectVerdict",
    "evaluate_efficiency_effect",
    "evaluate_guard_effect",
    "evaluate_rate_effect",
    "evaluate_ratio_effect",
    "evaluate_tool_error_effect",
]
