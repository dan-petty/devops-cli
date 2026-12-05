"""The decision point `intake.proposal` for Jev intake proposals (ADR 0044, #5275)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, NamedTuple

from pydantic_ai.models.decision import NoulQuestion

from devops_cli.config.constants import (
    CONST_ROADMAP_JEV_DATA_NOTE,
    CONST_ROADMAP_JEV_INSTRUCTIONS,
)
from devops_cli.roadmap.decision_point import DecisionPoint
from devops_cli.roadmap.decision_step import Band

if TYPE_CHECKING:
    from collections.abc import Mapping

CUTS_FILE: Final[Path] = Path(__file__).with_name("intake_proposal_cuts.json")
QUESTION: Final[str] = "confidence"
_PIECE_CHARS: Final[int] = 256


class IntakeProposalCuts(NamedTuple):
    """Prior intake proposal cut values loaded from `intake_proposal_cuts.json`."""

    min_confidence: float
    duplicate_threshold: float


def load_intake_cuts(path: Path = CUTS_FILE) -> IntakeProposalCuts:
    """Read the prior `min_confidence` and `duplicate_threshold` cuts from `path`."""
    data = json.loads(path.read_text(encoding="utf-8"))
    confidence_cut = data["cuts"][QUESTION]
    prior = data.get("report", {}).get("prior", {})
    min_confidence = float(prior.get("min_confidence", confidence_cut["continue_below"]))
    duplicate_threshold = float(prior.get("duplicate_threshold", confidence_cut["flag_at"]))
    return IntakeProposalCuts(
        min_confidence=min_confidence,
        duplicate_threshold=duplicate_threshold,
    )


@dataclass(frozen=True)
class IntakeProposalCase:
    """Evidence input for one candidate evaluated by `intake.proposal`."""

    title: str
    body: str = ""
    title_type: str | None = None
    shortlist_count: int = 0
    rule_only: bool = False


def _evidence(case: IntakeProposalCase) -> dict[str, Any]:
    """Build a bounded digest for `intake.proposal` decision records."""
    return {
        "title": case.title[:_PIECE_CHARS],
        "body": case.body[:_PIECE_CHARS],
        "title_type": case.title_type or "",
        "shortlist_count": case.shortlist_count,
        "rule_only": case.rule_only,
    }


def intake_proposal_rule(state: Mapping[str, Any]) -> Band | None:
    """Resolve deterministically from Conventional Commit title type when no model field is needed."""
    if state.get("title_type") and state.get("rule_only"):
        return Band.CONTINUE
    return None


INTAKE_PROPOSAL: Final[DecisionPoint[IntakeProposalCase]] = DecisionPoint(
    name="intake.proposal",
    questions={
        QUESTION: NoulQuestion(
            instructions=(
                CONST_ROADMAP_JEV_INSTRUCTIONS["duplicate"].format(number="any shortlist item")
                + CONST_ROADMAP_JEV_DATA_NOTE
            )
        )
    },
    evidence=_evidence,
    bands={
        Band.CONTINUE: "Accept the proposal with no duplicate flag.",
        Band.REVIEW: "Fallback or review low-confidence proposal.",
        Band.FLAG: "Flag duplicate candidate at the threshold.",
    },
    cuts=CUTS_FILE,
    rule=intake_proposal_rule,
    asks_model=True,
    requires_fit_bar=True,
)

__all__ = [
    "CUTS_FILE",
    "INTAKE_PROPOSAL",
    "QUESTION",
    "IntakeProposalCase",
    "IntakeProposalCuts",
    "intake_proposal_rule",
    "load_intake_cuts",
]
