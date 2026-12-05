"""Model-tier trials for roadmap workflows (#5177).

Provides:
- Deterministic SHA-256 item routing (`is_candidate_item`, `resolve_task_model_choice`) so `share`
  trials send a stable fraction of items to the candidate without mutating task settings.
- Trial lookup helpers for both `share` and `shadow` trials (`active_trial`).
- Statistical evaluation (`evaluate_trial`) using:
  - Immediate `revert` when 5+ candidate attempts yield 0 successes within 6 hours.
  - Two-proportion comparison (`statsmodels.stats.proportion.test_proportions_2indep`) to `revert`
    when the candidate degrades success with `p < 0.05`.
  - Wilson 95% lower-bound grade checks (`job_grade.measure_grade`) enforcing grade holding and,
    for `local` candidates, point grade >= 80 (`JobGrade.ACCEPTABLE`).
  - Efficiency comparison (`scipy.stats.mannwhitneyu` + per-success ratios) enforcing <=25%
    cost/seconds increase per success for `local` candidates.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict

from devops_cli.config.settings import ModelTrialConfig, TrialMode, TrialReason
from devops_cli.roadmap.job_grade import (
    GradeMeasure,
    JobGrade,
    grade_policy,
    measure_grade,
)

# Circuit breaker window and failure threshold (#5177).
ZERO_SUCCESS_WINDOW: Final[timedelta] = timedelta(hours=6)
ZERO_SUCCESS_MIN_ATTEMPTS: Final[int] = 5
# Significance level for two-proportion degradation revert (#5177).
REVERT_P_VALUE: Final[float] = 0.05
# Local candidate requirements: point grade >= 80 and <=25% cost/time increase (#5177).
LOCAL_MIN_GRADE_FLOOR: Final[float] = 0.80
LOCAL_MAX_EFFICIENCY_RATIO: Final[float] = 1.25


class TrialOutcome(StrEnum):
    """Decision outcome returned by `evaluate_trial` (#5177)."""

    MOVE = "move"
    REVERT = "revert"
    CONTINUE = "continue"


@dataclass(frozen=True)
class AttemptSample:
    """Normalized per-attempt measurement read from job result lines (#5177)."""

    at: datetime
    success: bool
    first_pass: bool = False
    cost_usd: float = 0.0
    seconds: float = 0.0


class TrialDecision(BaseModel):
    """Decision record produced by `evaluate_trial` (#5177)."""

    model_config = ConfigDict(frozen=True)

    trial: str
    task: str
    current: str
    candidate: str
    outcome: TrialOutcome
    reason: str
    p_value: float | None = None
    current_measure: GradeMeasure
    candidate_measure: GradeMeasure
    candidate_cost_ratio: float | None = None
    candidate_seconds_ratio: float | None = None
    cost_p_value: float | None = None
    seconds_p_value: float | None = None

    def format_record(self) -> str:
        """Render a structured summary holding `trial=`, `outcome=`, p-value, and Wilson interval."""
        parts = [
            f"trial={self.trial}",
            f"task={self.task}",
            f"current={self.current}",
            f"candidate={self.candidate}",
            f"outcome={self.outcome.value}",
            f"reason={self.reason}",
            f"attempts={self.candidate_measure.attempts}/{self.current_measure.attempts}",
            f"successes={self.candidate_measure.successes}/{self.current_measure.successes}",
        ]
        if self.p_value is not None:
            parts.append(f"p={self.p_value:.4f}")
        if self.candidate_measure.lower is not None and self.candidate_measure.upper is not None:
            parts.append(
                f"wilson=[{self.candidate_measure.lower:.4f},{self.candidate_measure.upper:.4f}]"
            )
        if self.candidate_cost_ratio is not None:
            parts.append(f"cost_ratio={self.candidate_cost_ratio:.3f}")
        if self.candidate_seconds_ratio is not None:
            parts.append(f"seconds_ratio={self.candidate_seconds_ratio:.3f}")
        return " ".join(parts)


def active_trial(
    trials: Sequence[ModelTrialConfig],
    task: str,
    *,
    mode: TrialMode | None = None,
) -> ModelTrialConfig | None:
    """Return the first active trial configured for `task` (and `mode` if given)."""
    for entry in trials:
        if entry.task != task:
            continue
        if mode is not None and entry.mode is not mode:
            continue
        return entry
    return None


def active_shadow_trial(
    trials: Sequence[ModelTrialConfig],
    point_name: str,
) -> ModelTrialConfig | None:
    """Return a configured `shadow` trial targeting a decision point or `decision_model` (#5177)."""
    for key in (point_name, "decision_model", "decision"):
        found = active_trial(trials, key, mode=TrialMode.SHADOW)
        if found is not None:
            return found
    return None


def is_candidate_item(item: int, share: float, *, trial_name: str = "") -> bool:
    """Stable SHA-256 low-32-bit hash assignment sending `share` of items to candidate (#5177)."""
    if share <= 0.0:
        return False
    if share >= 1.0:
        return True
    key = f"{trial_name}:{item}" if trial_name else str(item)
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    bucket = int.from_bytes(digest[-4:], "big")
    return bucket < share * (1 << 32)


def resolve_task_model_choice(
    task: str,
    current_model: str,
    *,
    trials: Sequence[ModelTrialConfig],
    item: int | None = None,
    trial: ModelTrialConfig | None = None,
) -> tuple[str, ModelTrialConfig | None, bool]:
    """Resolve `(selected_model, active_trial, routed_to_candidate)` for `task` and `item`."""
    selected_trial = trial or active_trial(trials, task, mode=TrialMode.SHARE)
    if selected_trial is None or selected_trial.mode is not TrialMode.SHARE or item is None:
        return current_model, selected_trial, False
    if is_candidate_item(item, selected_trial.share, trial_name=selected_trial.trial_name):
        return selected_trial.candidate, selected_trial, True
    return current_model, selected_trial, False


def _has_zero_success_window(samples: Sequence[AttemptSample], now: datetime) -> bool:
    """True when `ZERO_SUCCESS_MIN_ATTEMPTS`+ attempts in the last 6h all failed."""
    cutoff = now - ZERO_SUCCESS_WINDOW
    window = [s for s in samples if cutoff <= s.at <= now]
    return len(window) >= ZERO_SUCCESS_MIN_ATTEMPTS and not any(s.success for s in window)


def _two_proportion_p_value(cand_ok: int, cand_n: int, curr_ok: int, curr_n: int) -> float | None:
    """Compute two-sided p-value comparing candidate vs current proportions."""
    if cand_n == 0 or curr_n == 0:
        return None
    from statsmodels.stats.proportion import test_proportions_2indep

    result = test_proportions_2indep(cand_ok, cand_n, curr_ok, curr_n)
    pvalue = float(result.pvalue)
    return None if pvalue != pvalue else pvalue


def _efficiency_ratio_and_p(
    candidate_samples: Sequence[AttemptSample],
    current_samples: Sequence[AttemptSample],
    *,
    field: str,
) -> tuple[float | None, float | None]:
    """Return `(per_success_ratio, mannwhitney_p_value)` for `cost_usd` or `seconds`."""
    cand_ok = [s for s in candidate_samples if s.success]
    curr_ok = [s for s in current_samples if s.success]
    if not cand_ok or not curr_ok:
        return None, None
    cand_mean = sum(getattr(s, field) for s in candidate_samples) / len(cand_ok)
    curr_mean = sum(getattr(s, field) for s in current_samples) / len(curr_ok)
    ratio = (cand_mean / curr_mean) if curr_mean > 0 else None

    cand_vals = [float(getattr(s, field)) for s in cand_ok]
    curr_vals = [float(getattr(s, field)) for s in curr_ok]
    if len(set(cand_vals) | set(curr_vals)) <= 1:
        return ratio, None
    from scipy.stats import mannwhitneyu

    res = mannwhitneyu(cand_vals, curr_vals, alternative="two-sided")
    pvalue = float(res.pvalue)
    return ratio, (None if pvalue != pvalue else pvalue)


def _measure(samples: Sequence[AttemptSample]) -> GradeMeasure:
    """Build `GradeMeasure` for one arm from attempt samples."""
    attempts = len(samples)
    successes = sum(1 for s in samples if s.success)
    first_pass = sum(1 for s in samples if s.first_pass)
    return measure_grade(attempts=attempts, successes=successes, first_pass=first_pass)


def _floor_for(grade: JobGrade | None) -> float:
    """Numeric proportion floor associated with `grade` (`100` maps to `0.90`)."""
    if grade is None or grade is JobGrade.TOO_FEW:
        return 0.0
    if grade is JobGrade.CHECK_MEASURE:
        return 0.90
    floor = grade_policy(grade).floor
    return 0.0 if floor is None else floor


def evaluate_trial(
    trial: ModelTrialConfig,
    *,
    current_model: str,
    current_samples: Sequence[AttemptSample],
    candidate_samples: Sequence[AttemptSample],
    started_at: datetime | None = None,
    now: datetime | None = None,
) -> TrialDecision:
    """Evaluate a model trial against the statistical move/revert rules (#5177)."""
    ref_now = now or max(
        (s.at for s in (*current_samples, *candidate_samples)),
        default=datetime.now(UTC),
    )
    curr_measure = _measure(current_samples)
    cand_measure = _measure(candidate_samples)
    cost_ratio, cost_p = _efficiency_ratio_and_p(
        candidate_samples, current_samples, field="cost_usd"
    )
    sec_ratio, sec_p = _efficiency_ratio_and_p(candidate_samples, current_samples, field="seconds")
    p_value = _two_proportion_p_value(
        cand_measure.successes,
        cand_measure.attempts,
        curr_measure.successes,
        curr_measure.attempts,
    )

    def _result(outcome: TrialOutcome, reason: str) -> TrialDecision:
        return TrialDecision(
            trial=trial.trial_name,
            task=trial.task,
            current=current_model,
            candidate=trial.candidate,
            outcome=outcome,
            reason=reason,
            p_value=p_value,
            current_measure=curr_measure,
            candidate_measure=cand_measure,
            candidate_cost_ratio=cost_ratio,
            candidate_seconds_ratio=sec_ratio,
            cost_p_value=cost_p,
            seconds_p_value=sec_p,
        )

    if _has_zero_success_window(candidate_samples, ref_now):
        return _result(TrialOutcome.REVERT, "no_success_window")

    elapsed_max = started_at is not None and (ref_now - started_at) >= timedelta(
        days=trial.max_days
    )
    min_met = (
        curr_measure.attempts >= trial.min_attempts and cand_measure.attempts >= trial.min_attempts
    )
    if not (min_met or (elapsed_max and curr_measure.attempts > 0 and cand_measure.attempts > 0)):
        return _result(TrialOutcome.CONTINUE, "insufficient_samples")

    cand_rate = cand_measure.ratio or 0.0
    curr_rate = curr_measure.ratio or 0.0
    if cand_rate < curr_rate and p_value is not None and p_value < REVERT_P_VALUE:
        return _result(TrialOutcome.REVERT, "worse_p_value")

    current_floor = _floor_for(curr_measure.point_grade)
    if cand_measure.lower is None or cand_measure.lower < current_floor:
        return _result(TrialOutcome.CONTINUE, "below_grade_floor")

    if trial.reason is TrialReason.LOCAL:
        if cand_rate < LOCAL_MIN_GRADE_FLOOR:
            return _result(TrialOutcome.CONTINUE, "local_below_grade_80")
        if (cost_ratio is not None and cost_ratio > LOCAL_MAX_EFFICIENCY_RATIO) or (
            sec_ratio is not None and sec_ratio > LOCAL_MAX_EFFICIENCY_RATIO
        ):
            return _result(TrialOutcome.CONTINUE, "efficiency_over_limit")

    return _result(TrialOutcome.MOVE, "grade_held")


__all__ = [
    "LOCAL_MAX_EFFICIENCY_RATIO",
    "LOCAL_MIN_GRADE_FLOOR",
    "REVERT_P_VALUE",
    "ZERO_SUCCESS_MIN_ATTEMPTS",
    "ZERO_SUCCESS_WINDOW",
    "AttemptSample",
    "TrialDecision",
    "TrialOutcome",
    "active_shadow_trial",
    "active_trial",
    "evaluate_trial",
    "is_candidate_item",
    "resolve_task_model_choice",
]
