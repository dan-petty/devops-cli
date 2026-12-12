"""Four-arm group-analysis benchmark: the G10 arm scorer and the keep-or-delete gate (#5820).

An arm is k reviews of one corpus from one checkout, so its prompt lives in that checkout; this
module scores the sessions of each arm and reads a candidate arm against the A/A floor.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from devops_cli.config.constants import (
    CONST_REVIEW_ANALYSIS_FILENAME,
    CONST_REVIEW_CANDIDATES_FILENAME,
    CONST_REVIEW_FINDINGS_FILENAME,
    CONST_REVIEW_PROFILE_FILENAME,
)
from devops_cli.config.defaults import DEFAULT_REVIEW_BENCHMARK_RUNS

ArmName = Literal["baseline", "A/A", "G", "L"]
DecisionKind = Literal["keep", "delete"]

REQUIRED_PRODUCERS: Final[tuple[str, ...]] = ("mypy", "semgrep")
MAX_TOKEN_INCREASE_RATIO: Final[float] = 0.10
_FLOAT_EPSILON: Final[float] = 1e-9

ARMS: Final[tuple[ArmName, ...]] = ("baseline", "A/A", "G", "L")
ARM_RUNS: Final[int] = DEFAULT_REVIEW_BENCHMARK_RUNS


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FloorRange(_StrictModel):
    """Inclusive `[low, high]` A/A noise floor for one producer's G10 accept rate."""

    low: float
    high: float

    def above_floor(self, rate: float) -> bool:
        """Return True only when *rate* strictly exceeds the A/A upper bound."""
        return rate > self.high + _FLOAT_EPSILON

    def below_floor(self, rate: float) -> bool:
        """Return True when *rate* drops strictly below the A/A lower bound."""
        return rate < self.low - _FLOAT_EPSILON

    def format_range(self) -> str:
        """Format the `[low, high]` range for Markdown tables."""
        return f"[{self.low:.2f}, {self.high:.2f}]"


class SessionProducerScore(_StrictModel):
    """Per-session G10 group acceptance counts and `group_analysis` prompt tokens."""

    session_id: str
    producer_verified: dict[str, int] = Field(default_factory=dict)
    producer_dispatched: dict[str, int] = Field(default_factory=dict)
    producer_rates: dict[str, float] = Field(default_factory=dict)
    verified_groups: int = 0
    dispatched_groups: int = 0
    group_analysis_prompt_tokens: int = 0


class ArmScore(_StrictModel):
    """Aggregated G10 accept rates and token efficiency across an arm's sessions."""

    arm: ArmName
    runs: int
    producer_rates: dict[str, float] = Field(default_factory=dict)
    producer_verified: dict[str, int] = Field(default_factory=dict)
    producer_dispatched: dict[str, int] = Field(default_factory=dict)
    session_producer_rates: list[dict[str, float]] = Field(default_factory=list)
    prompt_tokens: int = 0
    verified_groups: int = 0
    prompt_tokens_per_accepted_group: float | None = None


class ArmDecision(_StrictModel):
    """Keep-or-delete decision for one candidate arm with named failing gates."""

    arm: ArmName
    decision: DecisionKind
    failed_gates: tuple[str, ...] = ()
    token_change_ratio: float | None = None


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return raw if isinstance(raw, dict) else {}


def _finding_producers(session_dir: Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for filename in (CONST_REVIEW_CANDIDATES_FILENAME, CONST_REVIEW_FINDINGS_FILENAME):
        payload = _load_json(session_dir / filename)
        for row in payload.get("findings", ()):
            if not isinstance(row, Mapping):
                continue
            producer = str(row.get("producer") or row.get("tool") or "").strip().lower()
            if not producer:
                continue
            for key in ("fingerprint", "fingerprint_v2", "finding_id"):
                fid = row.get(key)
                if isinstance(fid, str) and fid:
                    mapping[fid] = producer
    return mapping


def _group_producers(
    group: Mapping[str, Any],
    by_finding_id: Mapping[str, str],
) -> set[str]:
    producers: set[str] = set()
    for fid in group.get("finding_ids", ()):
        if isinstance(fid, str) and fid in by_finding_id:
            producers.add(by_finding_id[fid])
    if producers:
        return producers
    for ref_key in group.get("needed_keys", ()):
        if isinstance(ref_key, str) and ref_key.startswith("rule:"):
            parts = ref_key.split(":")
            if len(parts) >= 2 and parts[1]:
                producers.add(parts[1].strip().lower())
    return producers


def _group_analysis_prompt_tokens(profile_data: Mapping[str, Any]) -> int:
    total = 0
    for stage in profile_data.get("stages", ()):
        if isinstance(stage, Mapping) and stage.get("name") == "group_analysis":
            total += int(stage.get("prompt_tokens") or 0)
    return total


def score_session_dir(session_dir: Path) -> SessionProducerScore:
    """Compute per-producer G10 accept rates and `group_analysis` prompt tokens for one session."""
    by_finding = _finding_producers(session_dir)
    analysis = _load_json(session_dir / CONST_REVIEW_ANALYSIS_FILENAME)
    profile = _load_json(session_dir / CONST_REVIEW_PROFILE_FILENAME)

    verified_by_prod: Counter[str] = Counter()
    dispatched_by_prod: Counter[str] = Counter()
    verified_groups = 0
    dispatched_groups = 0

    for group in analysis.get("groups", ()):
        if not isinstance(group, Mapping):
            continue
        status = str(group.get("status") or "")
        if status == "skipped":
            continue
        dispatched_groups += 1
        is_verified = status == "verified"
        if is_verified:
            verified_groups += 1
        for producer in _group_producers(group, by_finding):
            dispatched_by_prod[producer] += 1
            if is_verified:
                verified_by_prod[producer] += 1

    rates = {
        producer: verified_by_prod[producer] / count
        for producer, count in sorted(dispatched_by_prod.items())
        if count > 0
    }
    return SessionProducerScore(
        session_id=session_dir.name,
        producer_verified=dict(sorted(verified_by_prod.items())),
        producer_dispatched=dict(sorted(dispatched_by_prod.items())),
        producer_rates=rates,
        verified_groups=verified_groups,
        dispatched_groups=dispatched_groups,
        group_analysis_prompt_tokens=_group_analysis_prompt_tokens(profile),
    )


def score_arm_sessions(arm: ArmName, session_dirs: Sequence[Path]) -> ArmScore:
    """Aggregate G10 accept rates and prompt tokens per accepted group over an arm's sessions."""
    session_scores = [score_session_dir(path) for path in session_dirs]
    verified_by_prod: Counter[str] = Counter()
    dispatched_by_prod: Counter[str] = Counter()
    total_tokens = 0
    total_verified = 0

    for score in session_scores:
        verified_by_prod.update(score.producer_verified)
        dispatched_by_prod.update(score.producer_dispatched)
        total_tokens += score.group_analysis_prompt_tokens
        total_verified += score.verified_groups

    rates = {
        producer: verified_by_prod[producer] / count
        for producer, count in sorted(dispatched_by_prod.items())
        if count > 0
    }
    tokens_per_accepted = (total_tokens / total_verified) if total_verified > 0 else None
    return ArmScore(
        arm=arm,
        runs=len(session_scores),
        producer_rates=rates,
        producer_verified=dict(sorted(verified_by_prod.items())),
        producer_dispatched=dict(sorted(dispatched_by_prod.items())),
        session_producer_rates=[score.producer_rates for score in session_scores],
        prompt_tokens=total_tokens,
        verified_groups=total_verified,
        prompt_tokens_per_accepted_group=tokens_per_accepted,
    )


def compute_aa_floor(
    aa_session_rates: Sequence[Mapping[str, float]],
) -> dict[str, FloorRange]:
    """Compute the `[min, max]` A/A G10 accept-rate floor for every observed producer."""
    values_by_producer: dict[str, list[float]] = {}
    for session_rates in aa_session_rates:
        for producer, rate in session_rates.items():
            values_by_producer.setdefault(producer, []).append(float(rate))
    return {
        producer: FloorRange(low=min(rates), high=max(rates))
        for producer, rates in sorted(values_by_producer.items())
        if rates
    }


def _check_required_producers(
    candidate: ArmScore,
    aa_floor: Mapping[str, FloorRange],
) -> list[str]:
    failed: list[str] = []
    for producer in REQUIRED_PRODUCERS:
        floor = aa_floor.get(producer)
        rate = candidate.producer_rates.get(producer)
        if floor is None or rate is None or not floor.above_floor(rate):
            failed.append(producer)
    return failed


def _check_producer_drops(
    candidate: ArmScore,
    aa_floor: Mapping[str, FloorRange],
) -> list[str]:
    failed: list[str] = []
    for producer, floor in sorted(aa_floor.items()):
        rate = candidate.producer_rates.get(producer)
        if rate is None or floor.below_floor(rate):
            failed.append(f"producer_drop:{producer}")
    return failed


def _token_ratio(
    candidate: ArmScore,
    baseline: ArmScore,
) -> float | None:
    cand = candidate.prompt_tokens_per_accepted_group
    base = baseline.prompt_tokens_per_accepted_group
    if cand is None or base is None or base <= 0:
        return None
    return (cand - base) / base


def decide_arm(
    candidate: ArmScore,
    *,
    baseline: ArmScore,
    aa_floor: Mapping[str, FloorRange],
    max_token_increase_ratio: float = MAX_TOKEN_INCREASE_RATIO,
) -> ArmDecision:
    """Keep an arm only when mypy and semgrep beat the A/A floor, no producer drops, and tokens <= +10%."""
    failed: list[str] = []
    failed.extend(_check_required_producers(candidate, aa_floor))
    failed.extend(_check_producer_drops(candidate, aa_floor))

    token_ratio = _token_ratio(candidate, baseline)
    cand_tok = candidate.prompt_tokens_per_accepted_group
    base_tok = baseline.prompt_tokens_per_accepted_group
    if cand_tok is None:
        failed.append("prompt_tokens")
    elif (
        base_tok is not None
        and base_tok > 0
        and token_ratio is not None
        and token_ratio > max_token_increase_ratio + _FLOAT_EPSILON
    ):
        failed.append("prompt_tokens")

    return ArmDecision(
        arm=candidate.arm,
        decision="keep" if not failed else "delete",
        failed_gates=tuple(failed),
        token_change_ratio=token_ratio,
    )


def evaluate_arms_with_pydantic_evals(
    scores: Sequence[ArmScore],
    *,
    aa_floor: Mapping[str, FloorRange],
    max_token_increase_ratio: float = MAX_TOKEN_INCREASE_RATIO,
) -> dict[ArmName, ArmDecision]:
    """Evaluate candidate arms (`G` and `L`) through a `pydantic-evals` Dataset and Evaluator."""
    from pydantic_evals import Case, Dataset
    from pydantic_evals.evaluators import EvaluationReason, Evaluator, EvaluatorContext

    by_arm = {score.arm: score for score in scores}
    baseline = by_arm["baseline"]
    decisions: dict[ArmName, ArmDecision] = {}

    @dataclass
    class _ArmGateEvaluator(Evaluator[ArmName, ArmDecision, None]):
        def evaluate(
            self,
            ctx: EvaluatorContext[ArmName, ArmDecision, None],
        ) -> EvaluationReason:
            dec = ctx.output
            reason = (
                "passed all gates"
                if dec.decision == "keep"
                else f"failed gates: {', '.join(dec.failed_gates)}"
            )
            return EvaluationReason(value=dec.decision == "keep", reason=reason)

    candidate_names: list[ArmName] = [name for name in ("G", "L") if name in by_arm]
    if not candidate_names:
        return decisions

    def _task(arm_name: ArmName) -> ArmDecision:
        decision = decide_arm(
            by_arm[arm_name],
            baseline=baseline,
            aa_floor=aa_floor,
            max_token_increase_ratio=max_token_increase_ratio,
        )
        decisions[arm_name] = decision
        return decision

    dataset: Dataset[ArmName, ArmDecision, None] = Dataset(
        name="group-analysis-arm-benchmark",
        cases=[Case(name=arm_name, inputs=arm_name) for arm_name in candidate_names],
        evaluators=[_ArmGateEvaluator()],
    )
    dataset.evaluate_sync(_task, max_concurrency=1, progress=False)
    return decisions


def _format_rate(rates: Mapping[str, float], producer: str) -> str:
    value = rates.get(producer)
    return "n/a" if value is None else f"{value:.2f}"


def _format_floor(aa_floor: Mapping[str, FloorRange]) -> str:
    parts = [
        f"{producer} {aa_floor[producer].format_range()}"
        for producer in REQUIRED_PRODUCERS
        if producer in aa_floor
    ]
    return "; ".join(parts) if parts else "n/a"


def _format_tokens(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f}"


def _format_decision(
    arm: ArmName,
    decisions: Mapping[ArmName, ArmDecision],
) -> str:
    if arm == "baseline":
        return "baseline"
    if arm == "A/A":
        return "floor"
    dec = decisions.get(arm)
    if dec is None:
        return "n/a"
    if dec.decision == "keep":
        return "keep"
    gates = ", ".join(dec.failed_gates)
    return f"delete ({gates})" if gates else "delete"


def render_benchmark_report(
    scores: Sequence[ArmScore],
    *,
    aa_floor: Mapping[str, FloorRange],
    decisions: Mapping[ArmName, ArmDecision],
) -> str:
    """Render a Markdown table holding one row per arm and every benchmark result column."""
    floor_text = _format_floor(aa_floor)
    lines = [
        "| Arm | A/A floor | mypy rate | semgrep rate | Prompt tokens / accepted group | Decision |",
        "| --- | --- | ---: | ---: | ---: | --- |",
    ]
    for score in scores:
        lines.append(
            f"| {score.arm} | {floor_text} | {_format_rate(score.producer_rates, 'mypy')} "
            f"| {_format_rate(score.producer_rates, 'semgrep')} "
            f"| {_format_tokens(score.prompt_tokens_per_accepted_group)} "
            f"| {_format_decision(score.arm, decisions)} |"
        )
    return "\n".join(lines)


__all__ = [
    "ARMS",
    "ARM_RUNS",
    "MAX_TOKEN_INCREASE_RATIO",
    "REQUIRED_PRODUCERS",
    "ArmDecision",
    "ArmName",
    "ArmScore",
    "DecisionKind",
    "FloorRange",
    "SessionProducerScore",
    "compute_aa_floor",
    "decide_arm",
    "evaluate_arms_with_pydantic_evals",
    "render_benchmark_report",
    "score_arm_sessions",
    "score_session_dir",
]
