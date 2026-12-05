"""Before/after effect estimators for roadmap workflow interventions (#5175)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from typing import Final

import numpy as np
import statsmodels.api as sm
from pydantic import BaseModel, ConfigDict
from scipy import stats
from statsmodels.stats.rates import test_poisson_2indep

from devops_cli.roadmap.job_grade import MIN_ATTEMPTS

_MAX_HOURLY_BAD_SHARE: Final[float] = 0.25
_MIN_CLUSTER_COUNT: Final[int] = 2
_RESAMPLES: Final[int] = 1000
_ALPHA: Final[float] = 0.05


class EffectVerdict(StrEnum):
    """Categorical verdict returned by effect estimators."""

    WORSE = "worse"
    TOO_FEW = "too few"
    CHECK_THE_MEASURE = "check the measure"
    HELD = "held"
    FELL = "fell"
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


def _has_hourly_outlier(events: Sequence[tuple[bool, datetime]]) -> bool:
    bad_hours = [(ts.year, ts.month, ts.day, ts.hour) for ok, ts in events if not ok]
    if len(bad_hours) < _MIN_CLUSTER_COUNT * 2:
        return False
    peak = Counter(bad_hours).most_common(1)[0][1]
    return peak >= _MIN_CLUSTER_COUNT and (peak / len(bad_hours)) > _MAX_HOURLY_BAD_SHARE


def _difference_in_means(x: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean(x) - np.mean(y))


def evaluate_ratio_effect(
    *,
    before: Sequence[tuple[bool, datetime]],
    after: Sequence[tuple[bool, datetime]],
    seed: int = 42,
) -> EffectResult:
    """Evaluate success ratio change from `before` to `after` using a seeded permutation test."""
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
    return EffectResult(
        verdict=verdict,
        before_count=n_before,
        after_count=n_after,
        before_rate=before_rate,
        after_rate=after_rate,
        p_value=pval,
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
    boot = stats.bootstrap(
        (before_arr, after_arr),
        _difference_in_means,
        n_resamples=_RESAMPLES,
        confidence_level=0.95,
        method="percentile",
        random_state=np.random.default_rng(seed),
    )
    upper = float(boot.confidence_interval.high)
    verdict = EffectVerdict.HELD if upper <= margin else EffectVerdict.NOT_SHOWN
    return EffectResult(
        verdict=verdict,
        before_count=n_before,
        after_count=n_after,
        before_rate=before_rate,
        after_rate=after_rate,
        drop_upper_bound=upper,
    )


def evaluate_rate_effect(
    *,
    target_before: int | Sequence[int],
    target_after: int | Sequence[int],
    control_before: int | Sequence[int],
    control_after: int | Sequence[int],
) -> EffectResult:
    """Compare target vs control counts before and after via overdispersed Poisson GLM or 2-rate test."""
    if (
        isinstance(target_before, int)
        and isinstance(target_after, int)
        and isinstance(control_before, int)
        and isinstance(control_after, int)
    ):
        res = test_poisson_2indep(
            target_after,
            max(control_after, 1),
            target_before,
            max(control_before, 1),
            alternative="smaller",
        )
        pval = float(res.pvalue)
        verdict = EffectVerdict.FELL if pval < _ALPHA else EffectVerdict.NOT_SHOWN
        return EffectResult(
            verdict=verdict,
            before_count=target_before,
            after_count=target_after,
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
    model = sm.GLM(endog, exog, family=sm.families.Poisson())
    fit = model.fit(scale="X2") if len(endog) > exog.shape[1] else model.fit()
    coef = float(fit.params[3])
    pval = float(fit.pvalues[3])
    verdict = EffectVerdict.FELL if (coef < 0.0 and pval < _ALPHA) else EffectVerdict.NOT_SHOWN
    return EffectResult(
        verdict=verdict,
        before_count=sum(tb_seq),
        after_count=sum(ta_seq),
        p_value=pval,
    )


__all__ = [
    "EffectResult",
    "EffectVerdict",
    "evaluate_guard_effect",
    "evaluate_rate_effect",
    "evaluate_ratio_effect",
]
