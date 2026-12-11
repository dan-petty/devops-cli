"""The decision points of the 3 soft caps of the roadmap jobs (ADR 0044, #9116).

A soft cap stops a job after a number of rounds, unless the work still gets smaller: fix-checks
extends while the errors of the check fall, fix-conflict while the conflicted files fall, and
refine while the open findings of the review fall. Each cap asks its point before it extends. The
rule of the point is the rule of the job: `continue` when the count fell, else `flag`. The
decision goes into a `decision` line. A later run that ends the extended work writes one
`decision outcome` line with the same identifier: `success` when the work reached its goal,
`failure` when it did not.

The identifier of an extension waits in the job record of the item until a run reads the end
(`keep_extension`, `close_extensions`). Several extensions of one run of work give several identifiers, comma
separated, and the one end settles all of them.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.settings import load_settings
from devops_cli.roadmap.decision_point import DecisionPoint, chain_of, record_outcome_of
from devops_cli.roadmap.decision_step import Band

if TYPE_CHECKING:
    from collections.abc import Mapping

    from devops_cli.roadmap.stores.store import Item, RoadmapStore

_ROADMAP_DIR: Final[Path] = Path(__file__).parent
_BANDS: Final[dict[Band, str]] = {
    Band.CONTINUE: "Extend the cap by one round: the count fell.",
    Band.REVIEW: "Stop the extension and mark the item for a review.",
    Band.FLAG: "Stop at the soft cap: the count did not fall.",
}
# The weight of an outcome: a stop at the cap loses the whole success of the extended work.
_OUTCOME_WEIGHT: Final[int] = 1


@dataclass(frozen=True)
class SoftCapCase:
    """The input of a soft-cap point: the rounds that ran, the count of this round (errors,
    conflicted files or open findings) and the count of the round before, or None."""

    rounds: int
    current: int
    previous: int | None


@dataclass(frozen=True)
class Extension:
    """The answer of a point: whether the cap extends, and the identifier of the decision line
    (empty when the point wrote none)."""

    extends: bool
    decision_id: str = ""


def _evidence(case: SoftCapCase) -> dict[str, Any]:
    return {"rounds": case.rounds, "current": case.current, "previous": case.previous}


def falling_rule(state: Mapping[str, Any]) -> Band:
    """`continue` when the count fell since the round before, else `flag`."""
    previous = state.get("previous")
    return Band.CONTINUE if previous is not None and state["current"] < previous else Band.FLAG


def _point(name: str, cuts_file: str) -> DecisionPoint[SoftCapCase]:
    return DecisionPoint(
        name=name,
        questions={},
        evidence=_evidence,
        bands=_BANDS,
        cuts=_ROADMAP_DIR / cuts_file,
        rule=falling_rule,
        asks_model=False,
        counts_only=True,
        supports_rule_mode=True,
    )


REPAIR_ROUNDS_POINT: Final[DecisionPoint[SoftCapCase]] = _point(
    "implement.repair_rounds", "soft_cap_repair_rounds_cuts.json"
)
CONFLICT_ROUNDS_POINT: Final[DecisionPoint[SoftCapCase]] = _point(
    "fix_conflict.soft_cap_rounds", "soft_cap_conflict_rounds_cuts.json"
)
REFINE_TRIES_POINT: Final[DecisionPoint[SoftCapCase]] = _point(
    "refine.max_tries", "soft_cap_refine_tries_cuts.json"
)
POINTS: Final[tuple[DecisionPoint[SoftCapCase], ...]] = (
    REPAIR_ROUNDS_POINT,
    CONFLICT_ROUNDS_POINT,
    REFINE_TRIES_POINT,
)


def rule_extends(case: SoftCapCase) -> bool:
    """Whether the rule of the 3 points extends the cap for `case`: the count fell. It writes no
    line, so a plan and a dry run may call it."""
    return falling_rule(_evidence(case)) is Band.CONTINUE


def extension(
    point: DecisionPoint[SoftCapCase], case: SoftCapCase, *, subject: object, record: bool = True
) -> Extension:
    """Ask `point` whether the cap of `case` extends. With `record` false (a plan that writes
    nothing) or with the point off, the rule of the job answers and no line is written. A decision
    that no resolver answered keeps the rule of the job."""
    ruled = rule_extends(case)
    chain = chain_of(point, load_settings()) if record else None
    if chain is None:
        return Extension(ruled)
    decision = chain.decide(case, subject=subject)
    return Extension(decision.band is Band.CONTINUE if decision.acts else ruled, decision.id)


def pending(held: str | None) -> tuple[str, ...]:
    """The identifiers that a job record holds."""
    return tuple(part for part in (held or "").split(",") if part)


def remember(held: str | None, decision_id: str) -> str:
    """The value of the job record after it takes `decision_id` in."""
    return ",".join((*pending(held), decision_id)) if decision_id else held or ""


def settle(point: DecisionPoint[SoftCapCase], held: str | None, *, success: bool) -> int:
    """Write one `decision outcome` line for each identifier in `held`, and return their count."""
    ids = pending(held)
    for identifier in ids:
        record_outcome_of(
            identifier,
            point.name,
            must_run=success,
            weight=_OUTCOME_WEIGHT,
            result="success" if success else "failure",
        )
    return len(ids)


def keep_extension(
    store: RoadmapStore | None, item: Item | None, key: Any, decision_id: str
) -> None:
    """Add `decision_id` to the value of `key` in the job record of `item`."""
    if store is None or item is None or not decision_id:
        return
    store.set_marks(item, {key: remember(item.job_record.get(key), decision_id)})


def close_extensions(
    store: RoadmapStore | None,
    item: Item | None,
    key: Any,
    point: DecisionPoint[SoftCapCase],
    *,
    success: bool,
) -> None:
    """Settle the identifiers that the job record of `item` holds under `key`, and clear them."""
    if store is None or item is None or not item.job_record.get(key):
        return
    settle(point, item.job_record.get(key), success=success)
    store.set_marks(item, {key: None})


__all__ = [
    "CONFLICT_ROUNDS_POINT",
    "POINTS",
    "REFINE_TRIES_POINT",
    "REPAIR_ROUNDS_POINT",
    "Extension",
    "SoftCapCase",
    "close_extensions",
    "extension",
    "falling_rule",
    "keep_extension",
    "pending",
    "remember",
    "rule_extends",
    "settle",
]
