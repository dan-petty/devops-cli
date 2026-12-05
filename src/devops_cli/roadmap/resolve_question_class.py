"""The decision point `resolve.question_class` for `devops roadmap resolve` (ADR 0044, #8283).

Each question that the deterministic rule chain leaves open (`ANSWERABLE`) goes to the
decision point with a short capped digest of the question text, source slot, rule class,
and owner class. Each gold-set class holds one bounded `NoulQuestion` so fitted cuts in
`question_class_cuts.json` record one threshold per class.

In `shadow` mode the resolver records its band (`continue`, `review`, or `flag`) and keeps
the answer step's output unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic_ai.models.decision import NoulQuestion

from devops_cli.config.constants import CONST_ROADMAP_JEV_TIMEOUT_SECONDS
from devops_cli.roadmap.decision_point import DecisionPoint, ResolverChain, chain_of
from devops_cli.roadmap.decision_step import Band

if TYPE_CHECKING:
    from pydantic_ai.models.decision import DecisionModel

    from devops_cli.config.settings import Settings

CUTS_FILE: Final[Path] = Path(__file__).with_name("question_class_cuts.json")
GOLD_CLASSES: Final[tuple[str, ...]] = (
    "K_TOOL",
    "K_REC",
    "K_DOC",
    "K_BP",
    "P_STEP",
    "OWNER",
)
_PIECE_CHARS: Final[int] = 256

_CLASS_PROMPTS: Final[dict[str, str]] = {
    "K_TOOL": "Should the resolver escalate instead of answering with a read-only tool?",
    "K_REC": "Should the resolver escalate instead of answering from a recorded owner decision?",
    "K_DOC": "Should the resolver escalate instead of answering from repository documentation?",
    "K_BP": "Should the resolver escalate instead of proposing a best-practice answer?",
    "P_STEP": "Does this question represent a post-merge step that only a person performs?",
    "OWNER": "Does this question require an owner-only decision instead of an automated answer?",
}

QUESTIONS: Final[dict[str, NoulQuestion]] = {
    name: NoulQuestion(instructions=_CLASS_PROMPTS[name]) for name in GOLD_CLASSES
}


@dataclass(frozen=True)
class QuestionClassCase:
    """Bounded input digest passed to `resolve.question_class` for one extracted question."""

    text: str
    source: str
    classified_class: str
    owner_class: str | None = None


def _evidence(case: QuestionClassCase) -> dict[str, Any]:
    """Build the bounded digest dict for `case` with no secrets."""
    pieces = {
        "text": case.text,
        "source": case.source,
        "classified_class": case.classified_class,
        "owner_class": case.owner_class or "",
    }
    return {name: value[:_PIECE_CHARS] for name, value in pieces.items()}


QUESTION_CLASS_POINT: Final[DecisionPoint[QuestionClassCase]] = DecisionPoint(
    name="resolve.question_class",
    questions=QUESTIONS,
    evidence=_evidence,
    bands={
        Band.CONTINUE: "Keep the rule class and its answer.",
        Band.REVIEW: "Send the question to an owner frame instead of an answer.",
        Band.FLAG: "Send the question to an owner frame and log the case.",
    },
    cuts=CUTS_FILE,
    timeout=CONST_ROADMAP_JEV_TIMEOUT_SECONDS,
)


def question_class_of(
    settings: Settings, *, model: DecisionModel[Any] | None = None
) -> ResolverChain[QuestionClassCase] | None:
    """Return the resolver chain for `resolve.question_class` under `settings`, or None."""
    return chain_of(QUESTION_CLASS_POINT, settings, model=model)


__all__ = [
    "CUTS_FILE",
    "GOLD_CLASSES",
    "QUESTIONS",
    "QUESTION_CLASS_POINT",
    "QuestionClassCase",
    "question_class_of",
]
