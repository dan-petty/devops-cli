"""Decision point `brain.merge_same_need` (ADR 0044, #4687).

ADR 0071 item 7 keeps only the point `brain.reference_relevance`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic_ai.models.decision import NoulQuestion

from devops_cli.config.constants import CONST_ROADMAP_BRAIN_MERGE_DECISION_TIMEOUT_SECONDS
from devops_cli.roadmap.decision_point import DecisionPoint, ResolverChain, chain_of
from devops_cli.roadmap.decision_step import Band

if TYPE_CHECKING:
    from pydantic_ai.models.decision import DecisionModel

    from devops_cli.config.settings import Settings

CUTS_FILE: Final[Path] = Path(__file__).with_name("brain_merge_same_need_cuts.json")
QUESTION: Final[str] = "same_need"
_INSTRUCTIONS: Final[str] = (
    "Do the two brain entries name the same underlying need or tool problem?"
)
_PIECE_CHARS: Final[int] = 256


@dataclass(frozen=True)
class MergePairCase:
    """Short evidence for an ambiguous brain entry pair considered for merging."""

    title_a: str
    title_b: str
    need_a: str
    need_b: str
    tool_id: str
    overlap: float


def _evidence(case: MergePairCase) -> dict[str, Any]:
    """Build bounded evidence dictionary for `case`."""
    return {
        "title_a": case.title_a[:_PIECE_CHARS],
        "title_b": case.title_b[:_PIECE_CHARS],
        "need_a": case.need_a[:_PIECE_CHARS],
        "need_b": case.need_b[:_PIECE_CHARS],
        "tool_id": case.tool_id[:_PIECE_CHARS],
        "overlap": round(float(case.overlap), 4),
    }


MERGE_SAME_NEED: Final[DecisionPoint[MergePairCase]] = DecisionPoint(
    name="brain.merge_same_need",
    questions={QUESTION: NoulQuestion(instructions=_INSTRUCTIONS)},
    evidence=_evidence,
    bands={
        Band.CONTINUE: "Keep entries separate.",
        Band.REVIEW: "Send pair to the consolidate judge.",
        Band.FLAG: "Send pair to the consolidate judge and log it.",
    },
    cuts=CUTS_FILE,
    timeout=CONST_ROADMAP_BRAIN_MERGE_DECISION_TIMEOUT_SECONDS,
    requires_fit_bar=True,
)


def merge_same_need_of(
    settings: Settings, *, model: DecisionModel[Any] | None = None
) -> ResolverChain[MergePairCase] | None:
    """Return resolver chain for `brain.merge_same_need`, or None when inactive."""
    return chain_of(MERGE_SAME_NEED, settings, model=model)


__all__ = [
    "CUTS_FILE",
    "MERGE_SAME_NEED",
    "QUESTION",
    "MergePairCase",
    "merge_same_need_of",
]
