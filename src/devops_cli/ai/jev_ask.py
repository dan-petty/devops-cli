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
from typing import Annotated, Any, Literal, overload

from pydantic import Field, JsonValue, create_model
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior, UserError
from pydantic_ai.models.decision import (
    ChoiceQuestion,
    DecisionQuestion,
    DecisionRequest,
    NoulCriteria,
    NoulQuestion,
    ScoreQuestion,
)

from devops_cli.ai.client.factory import build_agent
from devops_cli.ai.client.structured import StructuredReply, structured_output_type
from devops_cli.ai.jev import choice_type, create_jev_model, score_type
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


def _noul_field_type(yes: str, no: str) -> Any:
    """Return bounded float when no criteria are given, or described bool when `--yes`/`--no` are set."""
    if not (yes or no):
        return float
    true_opt = Annotated[Literal[True], Field(description=yes)] if yes else Literal[True]
    false_opt = Annotated[Literal[False], Field(description=no)] if no else Literal[False]
    return true_opt | false_opt


def _noul_field_spec(item: str, yes: str, no: str) -> tuple[Any, Any]:
    """Return `(field_type, FieldInfo)` for one `noul` question."""
    field_type = _noul_field_type(yes, no)
    if field_type is float:
        return (field_type, Field(description=item, ge=0, le=1))
    return (field_type, Field(description=item))


def _build_ask_output_model(
    kind: JevAskKind,
    questions: Sequence[str],
    options: Sequence[str],
    levels: Sequence[str],
    yes: str,
    no: str,
) -> tuple[type[Any], list[str]]:
    """Build a Pydantic `output_type` model and ordered question keys for `ask_jev`."""
    fields: dict[str, Any] = {}
    if len(questions) > 1:
        keys = [f"{_QUESTION_NAME}_{idx}" for idx in range(1, len(questions) + 1)]
        for key, item in zip(keys, questions, strict=True):
            fields[key] = _noul_field_spec(item, yes, no)
        return create_model("JevAskNoulBatchOutput", __base__=StructuredReply, **fields), keys

    item = questions[0]
    if kind is JevAskKind.CHOICE:
        criteria = {label: str(desc) for label, desc in _parse_options(options).items()}
        fields[_QUESTION_NAME] = (choice_type(criteria), Field(description=item))
    elif kind is JevAskKind.SCORE:
        fields[_QUESTION_NAME] = (score_type(levels), Field(description=item))
    else:
        fields[_QUESTION_NAME] = _noul_field_spec(item, yes, no)
    return create_model("JevAskOutput", __base__=StructuredReply, **fields), [_QUESTION_NAME]


def _recover_noul(value: Any, details: dict[str, Any], key: str) -> float:
    """Extract a `noul` probability from a bounded float or a bool+confidence pair."""
    if isinstance(value, bool):
        sureness = float(details.get("confidence", {}).get(key, 1.0))
        return 0.5 + 0.5 * sureness if value else 0.5 - 0.5 * sureness
    return float(value)


def _answer_from_run(
    kind: JevAskKind,
    key: str,
    output: Any,
    details: dict[str, Any],
    model_name: str,
    input_tokens: int,
    output_tokens: int,
) -> JevAnswer:
    """Build `JevAnswer` for one field key from an `Agent.run_sync` result."""
    usage = {"model": model_name, "input_tokens": input_tokens, "output_tokens": output_tokens}
    value = getattr(output, key)
    probs = details.get("probabilities", {}).get(key, {})
    confidences = details.get("confidence", {})
    scores = details.get("scores", {})
    if kind is JevAskKind.CHOICE:
        picked = str(value)
        prob_map = {str(k): float(v) for k, v in probs.items()}
        return JevAnswer(
            kind=kind,
            answer=picked,
            probability=prob_map.get(picked, 0.0),
            confidence=float(confidences.get(key, 0.0)),
            probabilities=prob_map,
            **usage,
        )
    if kind is JevAskKind.SCORE:
        score = float(scores.get(key, float(value)))
        prob_map = {str(level): float(p) for level, p in sorted(probs.items())}
        return JevAnswer(
            kind=kind,
            answer=f"{score:g}",
            confidence=float(confidences.get(key, 0.0)),
            score=score,
            probabilities=prob_map,
            **usage,
        )
    prob = _recover_noul(value, details, key)
    return JevAnswer(
        kind=kind,
        answer=_noul_label(prob),
        probability=prob,
        probabilities={"yes": prob, "no": round(1.0 - prob, 6)},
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
    questions = _normalize_questions(question)
    build_jev_request(
        kind, questions, context=context, options=options, levels=levels, yes=yes, no=no
    )
    output_model, keys = _build_ask_output_model(kind, questions, options, levels, yes, no)
    active = settings or load_settings()
    model = create_jev_model(settings=active, timeout=CONST_AI_JEV_ASK_TIMEOUT_SECONDS)
    try:
        agent = build_agent(
            model,
            output_type=structured_output_type(output_model),
            settings=active,
            request_type="ask_jev",
            name="jev_ask",
        )
        result = agent.run_sync(
            context,
            model_settings={"timeout": CONST_AI_JEV_ASK_TIMEOUT_SECONDS},
            timeout=CONST_AI_JEV_ASK_TIMEOUT_SECONDS,
        )
        details = result.response.provider_details or {}
        usage = result.usage
        answered_model = result.response.model_name or CONST_AI_JEV_MODEL
        typed_list = [
            _answer_from_run(
                kind,
                key,
                result.output,
                details,
                answered_model,
                int(usage.input_tokens or 0),
                int(usage.output_tokens or 0),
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
