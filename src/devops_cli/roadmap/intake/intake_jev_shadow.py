"""The shadow mode of `intake.proposal` (#4395, #5275, ADR 0044).

With `intake.proposal` set to `shadow` under `roadmap.decisions`, the triage model gives every
label and every flag, as it does with `off`. After intake checks the reply of the triage model,
`ShadowIntakeModel` asks Jev the proposal questions (`type`, `value`, `effort` and `duplicate`) in
one request and records the answers beside the triage proposal:

- `type`, `value` and `effort`: the option that Jev picks and its probability, beside
  the answer of the triage model;
- `duplicate`: the nearest item with the highest probability, and that probability, beside the
  possible original that intake took from the triage reply. Jev flags an item only at the
  threshold of `intake_proposal_cuts.json`. The flag is a record and never an action: nothing is
  closed or dropped.

The result is a `ShadowObservation` (`intake.jev_shadow` in the job record) plus one ADR 0044
decision record (`devops_cli_decision_point_total` for `intake.proposal`). A Jev error or timeout
records the fallback decision on the chain and changes nothing for the candidate.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Annotated, Any, NamedTuple, Self, cast

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.models.decision import (
    ChoiceAnswer,
    DecisionModel,
    DecisionResponse,
    ScoreAnswer,
)

from devops_cli.config.constants import (
    CONST_AI_JEV_MODEL,
    CONST_ROADMAP_JEV_EFFORT_LEVELS,
    CONST_ROADMAP_JEV_VALUE_LEVELS,
)
from devops_cli.config.settings import Settings
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.decision_point import Mode, ResolverChain
from devops_cli.roadmap.intake.intake_jev import (
    FAILED,
    JevField,
    JevIntakeModel,
    best_neighbour,
    level_name,
)
from devops_cli.roadmap.intake.intake_model import (
    IntakeModel,
    ModelProposal,
    ProposalRequest,
)
from devops_cli.roadmap.intake.intake_proposal import (
    INTAKE_PROPOSAL,
    QUESTION,
    IntakeProposalCase,
    load_intake_cuts,
)

logger = logging.getLogger(__name__)

_PRECISION = 2


class ShadowError(ValueError):
    """The answers of Jev miss a question or hold a wrong kind of answer."""


class ShadowAnswer(NamedTuple):
    """One field of an observation: the answer of Jev, its probability (from 0 to 1), and the
    answer of the triage model. An empty text is no answer: for the duplicate, no item reaches the threshold."""

    jev: str
    probability: Annotated[float, Field(ge=0, le=1)]
    triage: str

    @property
    def agrees(self) -> bool:
        return self.jev == self.triage


class ShadowObservation(BaseModel):
    """What Jev answered for one candidate beside the triage model: the time of the proposal and
    a `ShadowAnswer` for each asked field, by field name."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    at: datetime
    answers: Mapping[str, ShadowAnswer]

    def to_mark(self) -> str:
        """The compact JSON that the job record holds."""
        return self.model_dump_json()

    @classmethod
    def from_mark(cls, mark: str) -> Self:
        """The observation that `to_mark` wrote; a mark that is not one raises `ValueError`."""
        return cls.model_validate_json(mark)


def _answer_of(response: DecisionResponse, name: str, kind: type[Any]) -> Any:
    answer = response.answers.get(name)
    if not isinstance(answer, kind):
        raise ShadowError(MESSAGES.roadmap.intake_jev_shadow_no_answer.format(name=name))
    return answer


def _choice(response: DecisionResponse, field: JevField, triage: str) -> ShadowAnswer:
    answer = cast(ChoiceAnswer, _answer_of(response, field.value, ChoiceAnswer))
    probability = answer.probabilities.get(answer.choice, answer.confidence)
    return ShadowAnswer(answer.choice, round(probability, _PRECISION), triage)


def _score(
    response: DecisionResponse, field: JevField, levels: tuple[tuple[str, str], ...], triage: str
) -> ShadowAnswer:
    answer = cast(ScoreAnswer, _answer_of(response, field.value, ScoreAnswer))
    return ShadowAnswer(level_name(answer, levels), round(answer.confidence, _PRECISION), triage)


def _duplicate(
    request: ProposalRequest, response: DecisionResponse, original: int | None
) -> ShadowAnswer:
    near, probability = best_neighbour(request, response)
    flagged = near is not None and probability >= load_intake_cuts().duplicate_threshold
    return ShadowAnswer(
        str(near.number) if flagged and near is not None else "",
        round(probability, _PRECISION),
        str(original) if original is not None else "",
    )


def observation_of(
    request: ProposalRequest,
    response: DecisionResponse,
    triage: ModelProposal,
    original: int | None,
    at: datetime,
) -> ShadowObservation:
    """The observation for the `response` of Jev and the `triage` reply, whose checked possible
    original is `original`. A missing or wrong-kind choice or score answer raises `ShadowError`;
    the decision model refuses a partial reply."""
    answers: dict[str, ShadowAnswer] = {}
    if request.needs_type:
        answers[JevField.TYPE] = _choice(response, JevField.TYPE, triage.type)
    answers[JevField.VALUE] = _score(
        response, JevField.VALUE, CONST_ROADMAP_JEV_VALUE_LEVELS, triage.value
    )
    answers[JevField.EFFORT] = _score(
        response, JevField.EFFORT, CONST_ROADMAP_JEV_EFFORT_LEVELS, triage.effort
    )
    if request.shortlist:
        answers[JevField.DUPLICATE] = _duplicate(request, response, original)
    return ShadowObservation(at=at, answers=answers)


class ShadowIntakeModel:
    """Intake's model calls with the triage model (`base`) for the proposal and the embeddings,
    and Jev for the observation. `decider` is the Jev decision model; with none, each request
    builds it from `settings` through the gateway. `now` gives the time of an observation."""

    def __init__(
        self,
        base: IntakeModel,
        decider: DecisionModel[Any] | None = None,
        *,
        settings: Settings | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._base = base
        self._jev = JevIntakeModel(base, decider, settings=settings, fall_back=False)
        self._now = now or (lambda: datetime.now(UTC).replace(microsecond=0))
        model_name = (
            getattr(decider, "model_name", "")
            or (settings.ai.decision_model if settings is not None else "")
            or CONST_AI_JEV_MODEL
        )
        self._model_name = str(model_name)
        self._chain = ResolverChain(
            INTAKE_PROPOSAL,
            Mode.SHADOW,
            model_name=self._model_name,
            model=decider,
            settings=settings,
        )

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """The embeddings of the base model."""
        return self._base.embed(texts)

    def propose(self, request: ProposalRequest) -> ModelProposal:
        """The proposal of the base model. Jev has no part in it."""
        return self._base.propose(request)

    def observation(
        self, request: ProposalRequest, triage: ModelProposal, duplicate: int | None
    ) -> ShadowObservation | None:
        """What Jev answers beside `triage`, or None when Jev fails: records one ADR 0044 decision."""
        started = time.perf_counter()
        case = IntakeProposalCase(
            title=request.title,
            body=request.body,
            shortlist_count=len(request.shortlist),
        )
        try:
            response = self._jev.answers(request)
            observation = observation_of(request, response, triage, duplicate, self._now())
        except (*FAILED, ShadowError) as exc:
            logger.warning(
                MESSAGES.roadmap.intake_jev_shadow_failed.format(
                    error=f"{type(exc).__name__}: {exc}"[:300]
                )
            )
            self._chain.record_observation_failure(
                case, subject=request.title, error=exc, started=started
            )
            return None
        _, best_prob = best_neighbour(request, response)
        self._chain.record_model_observation(
            case,
            subject=request.title,
            probabilities={QUESTION: best_prob},
            model_name=response.model_name or self._model_name,
            started=started,
        )
        return observation

    def observe(
        self, request: ProposalRequest, triage: ModelProposal, duplicate: int | None
    ) -> str | None:
        """The mark for the job record of the issue, or None when Jev failed."""
        observation = self.observation(request, triage, duplicate)
        return observation.to_mark() if observation is not None else None


__all__ = [
    "ShadowAnswer",
    "ShadowError",
    "ShadowIntakeModel",
    "ShadowObservation",
    "observation_of",
]
