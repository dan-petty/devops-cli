"""Decision point `brain.entry_quality` (ADR 0044, #4687).

ADR 0071 item 7 keeps only the point `brain.reference_relevance`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic import JsonValue
from pydantic_ai.models.decision import ScoreQuestion

from devops_cli.config.constants import CONST_ROADMAP_BRAIN_EVALUATE_DECISION_TIMEOUT_SECONDS
from devops_cli.roadmap.decision_point import DecisionPoint, ResolverChain, chain_of
from devops_cli.roadmap.decision_step import Band

if TYPE_CHECKING:
    from pydantic_ai.models.decision import DecisionModel

    from devops_cli.config.settings import Settings

CUTS_FILE: Final[Path] = Path(__file__).with_name("brain_entry_quality_cuts.json")
QUESTION: Final[str] = "quality_risk"
_INSTRUCTIONS: Final[str] = (
    "Rate risk that this brain entry is stale or weakly supported relative to current sources."
)
_CRITERIA: Final[list[JsonValue]] = [
    "Strong active support, recent source commit, and frequent use.",
    "Moderate support or aging source with occasional use.",
    "Little support, stale or closed source, or zero recent use.",
]


@dataclass(frozen=True)
class EntryQualityCase:
    """Summary metrics for evaluating a project brain insight entry."""

    entry_id: str
    age_days: int
    source_open: bool
    uses: int
    support: int
    adr_in_force: bool = True


def _evidence(case: EntryQualityCase) -> dict[str, Any]:
    """Build numeric/short-flag evidence dictionary for `case`."""
    return {
        "entry_id": case.entry_id[:64],
        "age_days": max(0, int(case.age_days)),
        "source_open": bool(case.source_open),
        "uses": max(0, int(case.uses)),
        "support": max(0, int(case.support)),
        "adr_in_force": bool(case.adr_in_force),
    }


ENTRY_QUALITY: Final[DecisionPoint[EntryQualityCase]] = DecisionPoint(
    name="brain.entry_quality",
    questions={QUESTION: ScoreQuestion(instructions=_INSTRUCTIONS, criteria=_CRITERIA)},
    evidence=_evidence,
    bands={
        Band.CONTINUE: "Keep score outcome.",
        Band.REVIEW: "Queue entry for weekly improve check.",
        Band.FLAG: "Queue entry for weekly improve check and log it.",
    },
    cuts=CUTS_FILE,
    timeout=CONST_ROADMAP_BRAIN_EVALUATE_DECISION_TIMEOUT_SECONDS,
    requires_fit_bar=True,
)


def entry_quality_of(
    settings: Settings, *, model: DecisionModel[Any] | None = None
) -> ResolverChain[EntryQualityCase] | None:
    """Return resolver chain for `brain.entry_quality`, or None when inactive."""
    return chain_of(ENTRY_QUALITY, settings, model=model)


__all__ = [
    "CUTS_FILE",
    "ENTRY_QUALITY",
    "QUESTION",
    "EntryQualityCase",
    "entry_quality_of",
]
