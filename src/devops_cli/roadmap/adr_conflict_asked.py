"""The decision point `alternatives.adr_conflict_asked` (ADR 0044, #10605).

The alternatives check records an ADR conflict when the quote is in the item and the option is in
the ADR. It does not check that the item asks for the rejected option: the gate of #9028 found 5 of
7 recorded conflicts false. The point asks the decision model one closed question about each
confirmed conflict: does the item ask for the rejected option? A probability under the
`continue_below` cut gives the band *continue*, which keeps the conflict.

The process that holds the model key asks the point: in the cluster that is the `agent` phase, not
`publish`, which confirms and records the conflict (ADR 0061).

The point runs in `shadow` only: the chain writes the decision record and the count, and the check
records the conflict as before for each band. Its cuts file holds start cuts with no labelled case,
and the fit bar refuses the mode `on` until a fit on 2 swapped halves of the labelled cases (#9028).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic_ai.models.decision import NoulQuestion

from devops_cli.roadmap.decision_point import DecisionPoint, ResolverChain, chain_of
from devops_cli.roadmap.decision_step import Band

if TYPE_CHECKING:
    from pydantic_ai.models.decision import DecisionModel

    from devops_cli.config.settings import Settings

CUTS_FILE: Final[Path] = Path(__file__).with_name("adr_conflict_asked_cuts.json")
# The one question of the point. A yes keeps the conflict, as the cuts read a probability.
QUESTION: Final[str] = "asks_rejected_option"
_INSTRUCTIONS: Final[str] = (
    "Does the item ask for the rejected option of the ADR: does its text request that option "
    "itself, and not only name it, quote it or ask for something else?"
)
# The size limit of each piece of the digest, in characters.
_PIECE_CHARS: Final[int] = 512


@dataclass(frozen=True)
class ConflictCase:
    """The input of the point for one confirmed conflict: the title of the ADR, the rejected
    option, the text of the ADR section that lists its options, the quote of the item, and the
    title of the item."""

    adr_title: str
    option: str
    options_text: str
    quote: str
    need: str


def _evidence(case: ConflictCase) -> dict[str, Any]:
    """The digest of `case`, each piece cut to the size limit."""
    return {
        "adr": case.adr_title[:_PIECE_CHARS],
        "rejected_option": case.option[:_PIECE_CHARS],
        "adr_options": case.options_text[: _PIECE_CHARS * 4],
        "item_quote": case.quote[:_PIECE_CHARS],
        "item_title": case.need[:_PIECE_CHARS],
    }


ADR_CONFLICT_ASKED: Final[DecisionPoint[ConflictCase]] = DecisionPoint(
    name="alternatives.adr_conflict_asked",
    questions={QUESTION: NoulQuestion(instructions=_INSTRUCTIONS)},
    evidence=_evidence,
    bands={
        Band.CONTINUE: "Keep the recorded conflict.",
        Band.REVIEW: "The item may not ask for the rejected option.",
        Band.FLAG: "The item does not ask for the rejected option, and the case is logged.",
    },
    cuts=CUTS_FILE,
    requires_fit_bar=True,
)


def conflict_asked_of(
    settings: Settings, *, model: DecisionModel[Any] | None = None
) -> ResolverChain[ConflictCase] | None:
    """The resolver chain of the point under `settings`, or None when the point does not run."""
    return chain_of(ADR_CONFLICT_ASKED, settings, model=model)


__all__ = ["ADR_CONFLICT_ASKED", "CUTS_FILE", "QUESTION", "ConflictCase", "conflict_asked_of"]
