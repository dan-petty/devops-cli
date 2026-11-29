"""Ask TypeSafe Jev (`typesafe/jev-1.14`) closed questions about evidence and return typed answers (#4306, #5284).

`devops ai ask-jev` and the MCP tool `ai_ask_jev` call `ask_jev`. Requests require explicit
`--context` evidence and use one of the System One decision-model kinds:

- `choice` picks one of the options (single question). The answer is the option and its probability.
- `noul` is a yes/no question (supports multiple questions in one request). Probabilities inside
  [0.30, 0.70] report `unsure`.
- `score` rates the text against a rubric of ordered levels (single question).

A Jev answer is evidence for a person or an agent to check, not a verdict. The module is a
boundary, because an agent chooses its input:

- It refuses a call with missing or whitespace-only `context` before any request.
- It refuses an input larger than `CONST_AI_JEV_ASK_MAX_INPUT_BYTES` UTF-8 bytes before any request.
- It refuses an input that holds a secret, because the request leaves the cluster to the hosted
  model (SECURITY.md, item 13). Project text and code may go to Jev; a secret never does.
- An error and an answer hold neither the key of the gateway nor the text of the input.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from typing import Any, cast, overload

from pydantic import JsonValue
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior, UserError
from pydantic_ai.models.decision import (
    ChoiceAnswer,
    ChoiceQuestion,
    DecisionQuestion,
    DecisionRequest,
    NoulAnswer,
    NoulCriteria,
    NoulQuestion,
    ScoreAnswer,
    ScoreQuestion,
)

from devops_cli.ai.jev import create_jev_model, decide_with_jev
from devops_cli.ai.jev_ask_models import JevAnswer, JevAskKind
from devops_cli.config.constants import (
    CONST_AI_JEV_ASK_MAX_INPUT_BYTES,
    CONST_AI_JEV_ASK_MAX_LEVELS,
    CONST_AI_JEV_ASK_MAX_OPTIONS,
    CONST_AI_JEV_ASK_MIN_LEVELS,
    CONST_AI_JEV_ASK_MIN_OPTIONS,
    CONST_AI_JEV_ASK_NOUL_HIGH_THRESHOLD,
    CONST_AI_JEV_ASK_NOUL_LOW_THRESHOLD,
    CONST_AI_JEV_ASK_OPTION_SEPARATOR,
    CONST_AI_JEV_ASK_TIMEOUT_SECONDS,
    CONST_AI_JEV_MODEL,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions.ai import LLMInferenceError, ModelGatewayUnreachableError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.decision_step import log_jev_decision
from devops_cli.security.sanitizer import mask_secrets

__all__ = ["ask_jev", "build_jev_request", "jev_request_body"]

# The name of a single question in a request; multi-question noul calls use answer_1..answer_n.
_QUESTION_NAME = "answer"


def _normalize_questions(question: str | Sequence[str]) -> list[str]:
    """Normalize a single question string or sequence into a non-empty list of strings."""
    return [question] if isinstance(question, str) else list(question)


def _noul_label(probability: float) -> str:
    """Classify a `noul` probability into `yes`, `no`, or `unsure` (#5284)."""
    if probability > CONST_AI_JEV_ASK_NOUL_HIGH_THRESHOLD:
        return "yes"
    if probability < CONST_AI_JEV_ASK_NOUL_LOW_THRESHOLD:
        return "no"
    return "unsure"


def _parse_options(options: Sequence[str]) -> dict[str, JsonValue]:
    """Map the `label=description` options to the criteria of a choice question.

    An option with no separator is its own description.
    """
    criteria: dict[str, JsonValue] = {}
    for option in options:
        label, separator, description = option.partition(CONST_AI_JEV_ASK_OPTION_SEPARATOR)
        label = label.strip()
        if not label:
            raise ValidationError(MESSAGES.ai.ask_jev_empty_label, field="option")
        if label in criteria:
            raise ValidationError(MESSAGES.ai.ask_jev_duplicate_label, field="option")
        criteria[label] = description.strip() if separator and description.strip() else label
    return criteria


def _check_kind_inputs(
    kind: JevAskKind, options: Sequence[str], levels: Sequence[str], yes: str, no: str
) -> None:
    """Refuse an input that does not belong to the kind, or that is out of bounds."""
    stray = {
        "option": bool(options) and kind is not JevAskKind.CHOICE,
        "level": bool(levels) and kind is not JevAskKind.SCORE,
        "yes": bool(yes) and kind is not JevAskKind.NOUL,
        "no": bool(no) and kind is not JevAskKind.NOUL,
    }
    for name, is_stray in stray.items():
        if is_stray:
            raise ValidationError(
                MESSAGES.ai.ask_jev_stray_input.format(name=name, kind=kind.value), field=name
            )
    if kind is JevAskKind.CHOICE and not (
        CONST_AI_JEV_ASK_MIN_OPTIONS <= len(options) <= CONST_AI_JEV_ASK_MAX_OPTIONS
    ):
        raise ValidationError(
            MESSAGES.ai.ask_jev_option_count.format(
                low=CONST_AI_JEV_ASK_MIN_OPTIONS, high=CONST_AI_JEV_ASK_MAX_OPTIONS
            ),
            field="option",
        )
    if kind is JevAskKind.SCORE and not (
        CONST_AI_JEV_ASK_MIN_LEVELS <= len(levels) <= CONST_AI_JEV_ASK_MAX_LEVELS
    ):
        raise ValidationError(
            MESSAGES.ai.ask_jev_level_count.format(
                low=CONST_AI_JEV_ASK_MIN_LEVELS, high=CONST_AI_JEV_ASK_MAX_LEVELS
            ),
            field="level",
        )


def _check_text(texts: Sequence[str]) -> None:
    """Refuse an input that exceeds the UTF-8 byte budget or holds a secret.

    The messages name the rule and never quote the input, which can be a secret.
    """
    size = sum(len(text.encode("utf-8")) for text in texts)
    if size > CONST_AI_JEV_ASK_MAX_INPUT_BYTES:
        raise ValidationError(
            MESSAGES.ai.ask_jev_too_large.format(size=size, limit=CONST_AI_JEV_ASK_MAX_INPUT_BYTES),
            field="question",
        )
    if any(mask_secrets(text) != text for text in texts):
        raise ValidationError(MESSAGES.ai.ask_jev_secret, field="question")


def build_jev_request(
    kind: JevAskKind,
    question: str | Sequence[str],
    *,
    context: str = "",
    options: Sequence[str] = (),
    levels: Sequence[str] = (),
    yes: str = "",
    no: str = "",
) -> DecisionRequest:
    """Build the DecisionRequest, refusing missing context, invalid inputs, byte overflow, or secrets."""
    questions = _normalize_questions(question)
    if not questions or any(not item.strip() for item in questions):
        raise ValidationError(MESSAGES.ai.ask_jev_empty_question, field="question")
    if not context.strip():
        raise ValidationError(MESSAGES.ai.ask_jev_empty_context, field="context")
    if len(questions) > 1 and kind is not JevAskKind.NOUL:
        raise ValidationError(
            MESSAGES.ai.ask_jev_single_question_kind.format(kind=kind.value), field="question"
        )
    _check_kind_inputs(kind, options, levels, yes, no)
    _check_text([*questions, context, *options, *levels, yes, no])
    if len(questions) > 1:
        criteria = NoulCriteria(true=yes or None, false=no or None) if yes or no else None
        payload: dict[str, DecisionQuestion] = {
            f"{_QUESTION_NAME}_{idx}": NoulQuestion(instructions=item, criteria=criteria)
            for idx, item in enumerate(questions, start=1)
        }
        return DecisionRequest(state=context, questions=payload)
    item = questions[0]
    asked: DecisionQuestion
    if kind is JevAskKind.CHOICE:
        asked = ChoiceQuestion(instructions=item, criteria=_parse_options(options))
    elif kind is JevAskKind.SCORE:
        asked = ScoreQuestion(instructions=item, criteria=list(levels))
    else:
        criteria = NoulCriteria(true=yes or None, false=no or None) if yes or no else None
        asked = NoulQuestion(instructions=item, criteria=criteria)
    return DecisionRequest(state=context, questions={_QUESTION_NAME: asked})


def jev_request_body(request: DecisionRequest) -> dict[str, Any]:
    """The JSON body that the System One endpoint takes for `request`, with unset fields left out."""

    def wire(question: DecisionQuestion) -> dict[str, Any]:
        fields = dataclasses.asdict(question)
        if criteria := fields.get("criteria"):
            if isinstance(criteria, dict):
                fields["criteria"] = {k: v for k, v in criteria.items() if v is not None}
        return {key: value for key, value in fields.items() if value is not None}

    return {
        "state": request.state,
        "model": CONST_AI_JEV_MODEL,
        "questions": {name: wire(question) for name, question in request.questions.items()},
    }


def _typed_answer(
    kind: JevAskKind, raw: Any, model_name: str, input_tokens: int, output_tokens: int
) -> JevAnswer:
    """Read the answer of Jev for one question into the typed result."""
    usage = {"model": model_name, "input_tokens": input_tokens, "output_tokens": output_tokens}
    if kind is JevAskKind.CHOICE:
        choice = cast(ChoiceAnswer, raw)
        return JevAnswer(
            kind=kind,
            answer=choice.choice,
            probability=choice.probabilities.get(choice.choice, 0.0),
            confidence=choice.confidence,
            probabilities=dict(choice.probabilities),
            **usage,
        )
    if kind is JevAskKind.SCORE:
        scored = cast(ScoreAnswer, raw)
        return JevAnswer(
            kind=kind,
            answer=f"{scored.score:g}",
            confidence=scored.confidence,
            score=scored.score,
            probabilities={str(level): p for level, p in sorted(scored.probabilities.items())},
            **usage,
        )
    yes_no = cast(NoulAnswer, raw)
    return JevAnswer(
        kind=kind,
        answer=_noul_label(yes_no.noul),
        probability=yes_no.noul,
        probabilities={"yes": yes_no.noul, "no": round(1.0 - yes_no.noul, 6)},
        **usage,
    )


@overload
def ask_jev(
    kind: JevAskKind,
    question: str,
    *,
    context: str = "",
    options: Sequence[str] = (),
    levels: Sequence[str] = (),
    yes: str = "",
    no: str = "",
    settings: Settings | None = None,
) -> JevAnswer: ...


@overload
def ask_jev(
    kind: JevAskKind,
    question: Sequence[str],
    *,
    context: str = "",
    options: Sequence[str] = (),
    levels: Sequence[str] = (),
    yes: str = "",
    no: str = "",
    settings: Settings | None = None,
) -> JevAnswer | list[JevAnswer]: ...


def ask_jev(
    kind: JevAskKind,
    question: str | Sequence[str],
    *,
    context: str = "",
    options: Sequence[str] = (),
    levels: Sequence[str] = (),
    yes: str = "",
    no: str = "",
    settings: Settings | None = None,
) -> JevAnswer | list[JevAnswer]:
    """Send one or more questions about `context` to Jev and return typed answer(s).

    Raises ValidationError before any request when context is missing, inputs exceed bounds, or text
    holds a secret, and ModelGatewayUnreachableError on transport failure or timeout.
    """
    request = build_jev_request(
        kind, question, context=context, options=options, levels=levels, yes=yes, no=no
    )
    active = settings or load_settings()
    model = create_jev_model(settings=active, timeout=CONST_AI_JEV_ASK_TIMEOUT_SECONDS)
    try:
        response = decide_with_jev(
            request,
            model=model,
            model_settings={"timeout": CONST_AI_JEV_ASK_TIMEOUT_SECONDS},
        )
        usage = response.usage
        keys = list(request.questions)
        typed_list = [
            _typed_answer(
                kind,
                response.answers[key],
                response.model_name,
                usage.input_tokens,
                usage.output_tokens,
            )
            for key in keys
        ]
    except (ModelAPIError, TimeoutError) as exc:
        log_jev_decision("ask-jev", error=exc)
        raise ModelGatewayUnreachableError(
            str(getattr(model, "base_url", CONST_AI_JEV_MODEL)),
            exc,
            consequence=MESSAGES.ai.ask_jev_consequence,
        ) from exc
    except (UnexpectedModelBehavior, UserError, KeyError, TypeError, ValueError) as exc:
        log_jev_decision("ask-jev", error=exc)
        raise LLMInferenceError(
            MESSAGES.ai.ask_jev_unreadable.format(cause=mask_secrets(str(exc))[:200]),
            provider=active.ai.provider,
            model=CONST_AI_JEV_MODEL,
        ) from exc
    except BaseException as exc:
        log_jev_decision("ask-jev", error=exc)
        raise
    if len(typed_list) == 1:
        log_jev_decision("ask-jev", answer=typed_list[0].answer)
        return typed_list[0]
    log_jev_decision("ask-jev", answer=",".join(item.answer for item in typed_list))
    return typed_list
