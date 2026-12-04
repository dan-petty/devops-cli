"""Jev decides the proposal fields of intake (#4298, #5282).

TypeSafe Jev (`typesafe/jev-1.14`) is a System One decision model: it answers pick-one, rubric and
yes/no questions with a probability and a confidence, and writes no text. `JevIntakeModel` sends one
typed Agent output model through `build_agent`:

- `type`: a pick-one field over the `type/*` labels, asked only when the title gives none;
- `value` and `effort`: `IntEnum` rubrics (`ValueLevel`, `EffortLevel`) using `UseEnumMemberDocstrings`;
- `duplicates`: a `list` field over the shortlist options (one `NoulQuestion` per nearest item).

The answers become the same `ModelProposal` that the triage model returns, so the checks of intake
decide which values stand. A neighbour whose probability reaches the threshold is a possible original,
and intake only flags it: the candidate is still placed. Jev gives no evidence for a P0 and no related item.

With `roadmap.intake.jev` set to `shadow`, `intake_jev_shadow` uses the answers of this module for an
observation, and the triage model decides.

Jev fails open. An error, a timeout, a missing answer (`UnexpectedModelBehavior`) or a confidence below
the least leaves the whole proposal to the triage model, and a counter records which fields came from
which model. Mode `shadow` counts in the same counter, with its own outcomes.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from contextlib import nullcontext
from enum import IntEnum, StrEnum
from typing import Any, cast

from pydantic import Field, JsonValue, create_model
from pydantic_ai import UseEnumMemberDocstrings
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior, UserError
from pydantic_ai.models.decision import (
    ChoiceAnswer,
    DecisionAnswer,
    DecisionModel,
    DecisionResponse,
    NoulAnswer,
    ScoreAnswer,
)

from devops_cli.ai.client.factory import build_agent
from devops_cli.ai.jev import choice_type, create_jev_model, prompt_for_state
from devops_cli.config.constants import (
    CONST_ROADMAP_JEV_DATA_NOTE,
    CONST_ROADMAP_JEV_DUPLICATE_THRESHOLD,
    CONST_ROADMAP_JEV_DUPLICATE_YES,
    CONST_ROADMAP_JEV_EFFORT_LEVELS,
    CONST_ROADMAP_JEV_INSTRUCTIONS,
    CONST_ROADMAP_JEV_MIN_CONFIDENCE,
    CONST_ROADMAP_JEV_TIMEOUT_SECONDS,
    CONST_ROADMAP_JEV_VALUE_LEVELS,
)
from devops_cli.config.settings import Settings
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.intake.intake_model import (
    IntakeModel,
    ModelProposal,
    Neighbour,
    ProposalRequest,
    UnusableProposalError,
)
from devops_cli.telemetry.instruments import ROADMAP_INTAKE_JEV_FIELDS_TOTAL, emit

logger = logging.getLogger(__name__)

_DUPLICATES_FIELD = "duplicates"
_Levels = tuple[tuple[str, str], ...]


class ValueLevel(UseEnumMemberDocstrings, IntEnum):
    """0-2 Value rubric for intake (`CONST_ROADMAP_JEV_VALUE_LEVELS`)."""

    LOW = 0
    """Few users or maintainers notice the change."""
    MEDIUM = 1
    """The change helps a group of users or maintainers in their normal work."""
    HIGH = 2
    """The change helps most users."""


class EffortLevel(UseEnumMemberDocstrings, IntEnum):
    """0-2 Effort rubric for intake (`CONST_ROADMAP_JEV_EFFORT_LEVELS`)."""

    LOW = 0
    """One module or one document, with a small test."""
    MEDIUM = 1
    """Several modules, or a new command or check with its tests and documents."""
    HIGH = 2
    """A new subsystem, a migration, or a change that crosses many packages."""


class JevField(StrEnum):
    """A proposal field that intake asks Jev for: a label of the counter."""

    TYPE = "type"
    PRIORITY = "priority"
    VALUE = "value"
    EFFORT = "effort"
    DUPLICATE = "duplicate"


class JevOutcome(StrEnum):
    """What happened to a field: a label of the counter. Mode `on` counts which model gave the
    field (`jev` or `fallback`). Mode `shadow` counts whether Jev agrees with the triage model
    (`agree` or `differ`), or `jev_error` when Jev gave no answer."""

    JEV = "jev"
    FALLBACK = "fallback"
    AGREE = "agree"
    DIFFER = "differ"
    JEV_ERROR = "jev_error"


def count_field(field: str, outcome: JevOutcome) -> None:
    """Add one to the counter of the Jev fields of intake for `field` and `outcome`."""
    emit(ROADMAP_INTAKE_JEV_FIELDS_TOTAL, 1, {"field": field, "outcome": outcome.value})


class JevUnusableError(ValueError):
    """Jev answered, but not with a confidence that intake takes."""


# A failed call of Jev: the library raises `ModelAPIError` for HTTP and connection errors,
# `UnexpectedModelBehavior` for a body it can't read or missing answers, `UserError` for a request
# it can't send; the model comes from the gateway settings, whose errors are `DevOpsCLIError`s.
FAILED = (ModelAPIError, UnexpectedModelBehavior, UserError, DevOpsCLIError, OSError, TimeoutError)


def _instruction(field: JevField, **named: object) -> str:
    return CONST_ROADMAP_JEV_INSTRUCTIONS[field.value].format(**named) + CONST_ROADMAP_JEV_DATA_NOTE


def _type_criteria(request: ProposalRequest) -> dict[str, str]:
    meanings = dict(request.type_notes)
    return {label: str(meanings.get(label) or label) for label in request.types}


def _intake_output_model(request: ProposalRequest) -> type[Any]:
    """Build the Pydantic output model holding rubrics, type pick-one, and duplicate list."""
    fields: dict[str, Any] = {}
    if request.needs_type and len(request.types) >= 2:
        fields[JevField.TYPE] = (
            choice_type(_type_criteria(request)),
            Field(description=_instruction(JevField.TYPE)),
        )
    fields[JevField.VALUE] = (
        ValueLevel,
        Field(description=_instruction(JevField.VALUE)),
    )
    fields[JevField.EFFORT] = (
        EffortLevel,
        Field(description=_instruction(JevField.EFFORT)),
    )
    if len(request.shortlist) >= 2:
        dup_options = {str(n.number): CONST_ROADMAP_JEV_DUPLICATE_YES for n in request.shortlist}
        list_ctor: Any = list
        fields[_DUPLICATES_FIELD] = (
            list_ctor[choice_type(dup_options)],
            Field(description=_instruction(JevField.DUPLICATE, number="each listed item")),
        )
    elif len(request.shortlist) == 1:
        near = request.shortlist[0]
        dup_single_fields: dict[str, Any] = {
            str(near.number): (
                float,
                Field(
                    ge=0,
                    le=1,
                    description=_instruction(JevField.DUPLICATE, number=near.number),
                ),
            )
        }
        single_model: type[Any] = create_model("IntakeDuplicateSingle", **dup_single_fields)
        fields[_DUPLICATES_FIELD] = (
            single_model,
            Field(description=_instruction(JevField.DUPLICATE, number=near.number)),
        )
    output_type: type[Any] = create_model("IntakeJevOutput", **fields)
    return output_type


def _state(request: ProposalRequest) -> JsonValue:
    return {
        "title": request.title,
        "body": request.body,
        "shortlist": [
            {"number": n.number, "title": n.title, "state": n.state, "excerpt": n.excerpt}
            for n in request.shortlist
        ],
    }


def _confident(name: str, answer: ChoiceAnswer | ScoreAnswer, least: float) -> None:
    if answer.confidence < least:
        raise JevUnusableError(
            MESSAGES.roadmap.intake_jev_low_confidence.format(
                field=name, confidence=answer.confidence, least=least
            )
        )


def _choice(name: str, response: DecisionResponse, least: float) -> tuple[str, str]:
    """The option a choice answer picked, and the reason line for it."""
    answer = response.answers.get(name)
    if not isinstance(answer, ChoiceAnswer):
        raise UnexpectedModelBehavior(f"Missing or invalid answer for {name!r}")
    _confident(name, answer, least)
    reason = MESSAGES.roadmap.intake_jev_choice_reason.format(
        choice=answer.choice, probability=answer.probabilities.get(answer.choice, 0.0)
    )
    return answer.choice, reason


def level_name(answer: ScoreAnswer, levels: _Levels) -> str:
    """The name of the level that a score answer rounds to."""
    return levels[min(max(round(answer.score), 0), len(levels) - 1)][0]


def _level(name: str, levels: _Levels, response: DecisionResponse, least: float) -> tuple[str, str]:
    """The level a score answer rounds to, and the reason line for it."""
    answer = response.answers.get(name)
    if not isinstance(answer, ScoreAnswer):
        raise UnexpectedModelBehavior(f"Missing or invalid answer for {name!r}")
    _confident(name, answer, least)
    picked = level_name(answer, levels)
    reason = MESSAGES.roadmap.intake_jev_score_reason.format(
        level=picked, confidence=answer.confidence
    )
    return picked, reason


def best_neighbour(
    request: ProposalRequest, response: DecisionResponse
) -> tuple[Neighbour | None, float]:
    """The nearest item with the highest yes/no probability, and that probability: none and 0 for
    a request with no nearest item."""
    best_near, best = None, 0.0
    for near in request.shortlist:
        raw = response.answers.get(f"{_DUPLICATES_FIELD}.{near.number}") or response.answers.get(
            f"duplicate_of_{near.number}"
        )
        if not isinstance(raw, NoulAnswer):
            raise UnexpectedModelBehavior(f"Missing duplicate answer for #{near.number}")
        probability = raw.noul
        if probability > best:
            best_near, best = near, probability
    return best_near, best


def _original(request: ProposalRequest, response: DecisionResponse) -> dict[str, Any]:
    """The fields of the nearest item that Jev is sure asks for the same change, or none."""
    near, best = best_neighbour(request, response)
    if near is None or best < CONST_ROADMAP_JEV_DUPLICATE_THRESHOLD:
        return {}
    return {
        "duplicate_of": near.number,
        "shared_change": near.title,
        "duplicate_reason": MESSAGES.roadmap.intake_jev_duplicate_reason.format(probability=best),
    }


def proposal_from(
    request: ProposalRequest,
    response: DecisionResponse,
    least: float = CONST_ROADMAP_JEV_MIN_CONFIDENCE,
) -> ModelProposal:
    """The `ModelProposal` that the answers of Jev make. Raises `JevUnusableError` when a choice
    or score answer has a confidence below `least`."""
    fields: dict[str, Any] = {}
    if request.needs_type:
        fields["type"], fields["type_reason"] = _choice(JevField.TYPE, response, least)
    fields["value"], fields["value_reason"] = _level(
        JevField.VALUE, CONST_ROADMAP_JEV_VALUE_LEVELS, response, least
    )
    fields["effort"], fields["effort_reason"] = _level(
        JevField.EFFORT, CONST_ROADMAP_JEV_EFFORT_LEVELS, response, least
    )
    return ModelProposal.model_validate(fields | _original(request, response))


def asked_fields(request: ProposalRequest) -> list[JevField]:
    """The fields that a request asks Jev for."""
    fields = [JevField.TYPE] if request.needs_type else []
    fields += [JevField.VALUE, JevField.EFFORT]
    return fields + ([JevField.DUPLICATE] if request.shortlist else [])


def _to_decision_response(
    request: ProposalRequest, output: Any, details: dict[str, Any], model_name: str
) -> DecisionResponse:
    """Materialize a `DecisionResponse` from `Agent` output and `provider_details`."""
    answers: dict[str, DecisionAnswer] = {}
    confidences = details.get("confidence", {})
    probs = details.get("probabilities", {})
    scores = details.get("scores", {})
    if request.needs_type:
        if hasattr(output, JevField.TYPE):
            picked_type = str(output.type)
            type_conf = float(confidences.get(JevField.TYPE, 1.0))
            type_probs = {str(k): float(v) for k, v in probs.get(JevField.TYPE, {}).items()}
        else:
            picked_type = str(request.types[0])
            type_conf = 1.0
            type_probs = {picked_type: 1.0}
        answers[JevField.TYPE] = ChoiceAnswer(
            choice=picked_type,
            confidence=type_conf,
            probabilities=type_probs,
        )
    for field in (JevField.VALUE, JevField.EFFORT):
        level_val = float(scores.get(field, float(int(getattr(output, field)))))
        answers[field] = ScoreAnswer(
            score=level_val,
            confidence=float(confidences.get(field, 1.0)),
            probabilities={int(k): float(v) for k, v in probs.get(field, {}).items()},
        )
    if len(request.shortlist) >= 2:
        dup_probs = probs.get(_DUPLICATES_FIELD, {})
        for near in request.shortlist:
            key = str(near.number)
            answers[f"{_DUPLICATES_FIELD}.{key}"] = NoulAnswer(noul=float(dup_probs[key]))
    elif len(request.shortlist) == 1:
        near = request.shortlist[0]
        key = str(near.number)
        dup_map = getattr(output, _DUPLICATES_FIELD).model_dump()
        answers[f"{_DUPLICATES_FIELD}.{key}"] = NoulAnswer(noul=float(dup_map[key]))
    return DecisionResponse(answers=cast(Any, answers), model_name=model_name)


class JevIntakeModel:
    """Intake's model calls with Jev for the proposal and `base` for the embeddings and the
    fallback. `decider` is the Jev decision model; with none, the first request builds it from
    `settings` through the gateway. With `fall_back` false, a request that Jev can't decide
    raises `UnusableProposalError` and no counter is sent: the evaluation compares Jev alone.
    `min_confidence` is the least confidence of a choice or score answer that is taken.
    """

    def __init__(
        self,
        base: IntakeModel,
        decider: DecisionModel[Any] | None = None,
        *,
        settings: Settings | None = None,
        fall_back: bool = True,
        min_confidence: float = CONST_ROADMAP_JEV_MIN_CONFIDENCE,
    ) -> None:
        self._base = base
        self._given = decider
        self._settings = settings
        self._fall_back = fall_back
        self._least = min_confidence
        self.fallbacks: int = 0

    def _fresh_decider(self) -> DecisionModel[Any]:
        """A model for one request, built from the settings through the gateway."""
        return create_jev_model(settings=self._settings)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """The embeddings of the base model."""
        return self._base.embed(texts)

    def answers(self, request: ProposalRequest) -> DecisionResponse:
        """The answers of Jev to the questions of `request` via `build_agent`."""
        from devops_cli.ai.pydantic_ai_bridge import (
            close_model_http_client,
            managed_thread_event_loop,
        )

        decider = self._given or self._fresh_decider()
        output_model = _intake_output_model(request)
        agent = build_agent(
            decider,
            output_type=output_model,
            settings=self._settings,
            request_type="intake",
        )
        loop_guard = managed_thread_event_loop() if self._given is None else nullcontext()
        with loop_guard:
            try:
                result = agent.run_sync(
                    prompt_for_state(_state(request)),
                    model_settings={
                        "timeout": CONST_ROADMAP_JEV_TIMEOUT_SECONDS,
                        "decision_boolean_threshold": CONST_ROADMAP_JEV_DUPLICATE_THRESHOLD,
                    },
                    timeout=CONST_ROADMAP_JEV_TIMEOUT_SECONDS,
                )
            finally:
                if self._given is None:
                    close_model_http_client(decider)
        details = result.response.provider_details or {}
        model_name = result.response.model_name or getattr(decider, "model_name", "jev")
        return _to_decision_response(request, result.output, details, model_name)

    def _count(self, fields: Sequence[JevField], outcome: JevOutcome) -> None:
        if not self._fall_back:
            return
        for field in fields:
            count_field(field.value, outcome)

    def propose(self, request: ProposalRequest) -> ModelProposal:
        """The proposal that Jev's answers make, or the base model's when Jev fails."""
        fields = asked_fields(request)
        try:
            response = self.answers(request)
            proposal = proposal_from(request, response, self._least)
        except (*FAILED, JevUnusableError) as exc:
            reason = str(exc)[:300]
            if not self._fall_back:
                raise UnusableProposalError(reason) from exc
            logger.warning(MESSAGES.roadmap.intake_jev_fallback.format(error=reason))
            self._count(fields, JevOutcome.FALLBACK)
            self.fallbacks += 1
            return self._base.propose(request)
        self._count(fields, JevOutcome.JEV)
        return proposal


__all__ = [
    "FAILED",
    "EffortLevel",
    "JevField",
    "JevIntakeModel",
    "JevOutcome",
    "JevUnusableError",
    "ValueLevel",
    "asked_fields",
    "best_neighbour",
    "count_field",
    "level_name",
    "proposal_from",
]
