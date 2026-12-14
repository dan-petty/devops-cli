"""Offline precision and 95% Wilson score interval for review findings (#5522)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Final

_WILSON_ALPHA: Final[float] = 0.05


def proportion_confint(
    count: int, nobs: int, *, alpha: float = _WILSON_ALPHA, method: str = "wilson"
) -> tuple[float, float]:
    """Lazily delegate to `statsmodels.stats.proportion.proportion_confint` (#9197)."""
    from statsmodels.stats.proportion import proportion_confint as _proportion_confint

    low, high = _proportion_confint(count, nobs, method=method, alpha=alpha)
    return float(low), float(high)


@dataclass(frozen=True, slots=True)
class ReviewPrecision:
    """Precision summary across decided review finding verdicts."""

    n: int
    precision: float | None
    interval: tuple[float, float] | None
    verified: int
    mitigated: int
    invalidated: int
    unverified: int


def review_precision(findings: Iterable[Any]) -> ReviewPrecision:
    """Compute precision (`(verified + mitigated) / n`) and 95% Wilson score interval (#5522).

    `VERIFIED` and `MITIGATED` count as true positives, `INVALIDATED` counts as false positive,
    and `UNVERIFIED` is excluded from `n`. When `n == 0`, returns `precision=None` and
    `interval=None` without calling `proportion_confint`.
    """
    verified = 0
    mitigated = 0
    invalidated = 0
    unverified = 0
    for item in findings:
        raw = item if isinstance(item, str) else getattr(item, "status", "")
        status = str(raw).upper()
        if status == "VERIFIED":
            verified += 1
        elif status == "MITIGATED":
            mitigated += 1
        elif status == "INVALIDATED":
            invalidated += 1
        else:
            unverified += 1

    correct = verified + mitigated
    decided = correct + invalidated
    if decided == 0:
        return ReviewPrecision(
            n=0,
            precision=None,
            interval=None,
            verified=verified,
            mitigated=mitigated,
            invalidated=invalidated,
            unverified=unverified,
        )
    low, high = proportion_confint(correct, decided, method="wilson", alpha=_WILSON_ALPHA)
    return ReviewPrecision(
        n=decided,
        precision=correct / decided,
        interval=(float(low), float(high)),
        verified=verified,
        mitigated=mitigated,
        invalidated=invalidated,
        unverified=unverified,
    )


def format_precision_line(summary: ReviewPrecision) -> str:
    """Format one summary line for `devops review stats` (#5522)."""
    if summary.precision is None or summary.interval is None:
        return f"review_precision n={summary.n} precision=none ci_low=none ci_high=none"
    return (
        f"review_precision n={summary.n} precision={summary.precision:.3f} "
        f"ci_low={summary.interval[0]:.3f} ci_high={summary.interval[1]:.3f}"
    )


__all__ = ["ReviewPrecision", "format_precision_line", "review_precision"]
