"""Structured output and JSON schema repair mixin for unified AI client."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any, TypeVar

from pydantic import BaseModel, TypeAdapter, ValidationError

from devops_cli.ai.client.models import (
    LLMResponse,
    ReplyRejectedError,
    StructuredOutputValidationError,
    genai_provider_name,
)
from devops_cli.ai.client.network import ReplySchema, constrain_reply
from devops_cli.ai.client.style_request import with_style_request
from devops_cli.ai.response_repair import repair_json
from devops_cli.ai.schema_reflection import (
    SchemaReflectionReport,
    build_schema_reflection_message,
    extract_schema_reflection,
)
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.ai.thinking_stream import strip_think_blocks
from devops_cli.config.constants import (
    CONST_JSON_REPAIR_SOURCE_CHAT_STRUCTURED,
    CONST_MAX_ERROR_DETAIL_LENGTH,
)
from devops_cli.config.defaults import (
    DEFAULT_STRUCTURED_OUTPUT_MAX_RETRIES,
    DEFAULT_STRUCTURED_RETRY_BACKOFF_SECONDS,
)
from devops_cli.config.settings import AIConfig
from devops_cli.core import clock
from devops_cli.exceptions.ai import StructuredOutputSchemaError
from devops_cli.models.ai import ChatMessage
from devops_cli.telemetry import trace_span
from devops_cli.telemetry.instruments import AI_STRUCTURED_ATTEMPTS_TOTAL, emit

logger = logging.getLogger(__name__)

# The explicit per-request timeout override when a caller bounds an individual request (#4856).
_CURRENT_REQUEST_TIMEOUT: ContextVar[float | None] = ContextVar(
    "_CURRENT_REQUEST_TIMEOUT", default=None
)

T = TypeVar("T", bound=BaseModel)

# Why a reply failed: the schema's report when it held JSON that broke the schema, else a sentence
# saying why no JSON was read from it.
SchemaFailure = SchemaReflectionReport | str

__all__ = [
    "StructuredOutputMixin",
    "_extract_candidate_json",
    "_parse_json_payload",
    "_prepare_structured_messages",
    "_repair_and_validate_payload",
    "_validate_schema_payload",
]


def _extract_candidate_json(raw_text: str) -> str:
    """Extract candidate JSON substring by removing thinking blocks and markdown fences."""
    cleaned = strip_think_blocks(raw_text).strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if match:
        return match.group(1).strip()
    return cleaned


def _parse_json_payload(candidate: str, cleaned: str) -> tuple[Any, bool, str | None]:
    """Parse candidate string to JSON object or array, repairing malformed syntax if needed (#875)."""
    repaired, was_repaired = repair_json(candidate, source=CONST_JSON_REPAIR_SOURCE_CHAT_STRUCTURED)
    if isinstance(repaired, dict | list):
        return repaired, was_repaired, None
    if cleaned != candidate:
        repaired_full, was_repaired_full = repair_json(
            cleaned, source=CONST_JSON_REPAIR_SOURCE_CHAT_STRUCTURED
        )
        if isinstance(repaired_full, dict | list):
            return repaired_full, was_repaired_full, None
    return None, False, "Model response does not contain a valid JSON object or array."


def _validate_schema_payload[T: BaseModel](
    json_data: Any,
    schema: type[T],
) -> tuple[T | None, SchemaFailure | None]:
    """Validate parsed JSON data against Pydantic schema with lossless structured reflection."""
    try:
        if hasattr(schema, "model_validate"):
            return schema.model_validate(json_data), None
        return TypeAdapter(schema).validate_python(json_data), None
    except ValidationError as exc:
        return None, extract_schema_reflection(exc, max_errors=exc.error_count())
    except Exception as exc:  # noqa: BLE001
        err_msg = str(exc)
        if len(err_msg) > CONST_MAX_ERROR_DETAIL_LENGTH:
            err_msg = err_msg[: CONST_MAX_ERROR_DETAIL_LENGTH - 3] + "..."
        return None, f"Schema validation error: {err_msg}"


def _repair_and_validate_payload[T: BaseModel](
    raw_text: str,
    schema: type[T],
) -> tuple[T | None, bool, SchemaFailure | None]:
    """Extract, repair, and validate raw model text against target schema."""
    cleaned = strip_think_blocks(raw_text).strip()
    candidate = _extract_candidate_json(raw_text)
    json_data, was_repaired, parse_err = _parse_json_payload(candidate, cleaned)
    if parse_err is not None or json_data is None:
        return None, was_repaired, parse_err

    model_inst, schema_err = _validate_schema_payload(json_data, schema)
    if schema_err is not None:
        return None, was_repaired, schema_err

    return model_inst, was_repaired, None


def _error_types(failure: SchemaFailure) -> tuple[str, ...]:
    """The pydantic error types of the last reply's violations, sorted and without a repeat."""
    if isinstance(failure, SchemaReflectionReport):
        return tuple(sorted({violation.error_type for violation in failure.violations}))
    return ()


def _failure_summary(failure: SchemaFailure) -> str:
    """What the last reply's failure was, holding none of the reply: its violation count and their
    pydantic error types, never a field path, since a path can be a key the model invented."""
    if isinstance(failure, SchemaReflectionReport):
        return f"{failure.total_errors} schema violation(s) ({', '.join(_error_types(failure))})"
    return "no JSON object the schema could validate"


def _validation_failure(
    model_name: str, attempts: int, failure: SchemaFailure
) -> StructuredOutputValidationError:
    """The error for a call whose every reply failed, counting the last one's violations.

    Its message reaches spans, logs and intake's skip reason, so it carries no model text; the
    full report went to the model in the reflection prompt.
    """
    violations = failure.total_errors if isinstance(failure, SchemaReflectionReport) else 0
    return StructuredOutputValidationError(
        f"Response validation failed for model '{model_name}' after {attempts} attempts: "
        f"the last reply had {_failure_summary(failure)}.",
        violations=violations,
        error_types=_error_types(failure),
    )


def _with_reply_schema(system: str, json_schema: dict[str, Any]) -> str:
    """The system prompt of a structured call, built from four parts.

    The parts are the caller's system prompt, the style request, the instruction to answer with
    one JSON object, and the schema of that object. The schema ends the text.
    """
    instruction = load_task_prompt("structured_output_schema.md")
    parts = (with_style_request(system), instruction, json.dumps(json_schema, ensure_ascii=False))
    return "\n\n".join(part for part in parts if part)


def _prepare_structured_messages(
    prompt: str | list[ChatMessage] | None,
    user: str | None,
) -> list[ChatMessage]:
    """Normalize user prompt input into a list of ChatMessage instances."""
    if prompt is None and user is not None:
        return [ChatMessage(role="user", content=user)]
    if isinstance(prompt, str):
        return [ChatMessage(role="user", content=prompt)]
    if isinstance(prompt, list):
        return list(prompt)
    if user is not None:
        return [ChatMessage(role="user", content=user)]
    raise StructuredOutputSchemaError("Either prompt or user text must be provided.")


class StructuredOutputMixin:
    """Mixin adding structured JSON generation, repair, and error reflection retry to LLMClient."""

    _config: AIConfig

    def chat_messages(
        self,
        system: str,
        messages: list[ChatMessage],
        *,
        enable_thinking: bool = True,
        validator: Callable[[str], bool] | None = None,
        max_retries: int | None = None,
        use_cache: bool = True,
        starting_point: str | None = None,
        context_tag: str | None = None,
        append_cache: bool | None = None,
    ) -> LLMResponse:
        raise NotImplementedError

    def _execute_structured_step[T: BaseModel](
        self,
        system: str,
        messages: list[ChatMessage],
        schema: type[T],
        *,
        enable_thinking: bool,
        use_cache: bool,
        context_tag: str | None,
    ) -> tuple[T | None, bool, SchemaFailure | None, str]:
        """Dispatch a single chat request and evaluate parsed schema outcome.

        The schema check is the request's validator, so a reply that fails it is neither served
        from the response cache nor written to it, and comes back on `ReplyRejectedError` for
        the reflection.
        """
        evaluated: dict[str, tuple[T | None, bool, SchemaFailure | None]] = {}

        def _validate(text: str) -> bool:
            outcome = _repair_and_validate_payload(text, schema)
            evaluated[text] = outcome
            return outcome[0] is not None

        try:
            res = self.chat_messages(
                system,
                messages,
                enable_thinking=enable_thinking,
                use_cache=use_cache,
                context_tag=context_tag,
                max_retries=0,
                validator=_validate,
            )
        except ReplyRejectedError as rejected:
            res = LLMResponse(rejected.reply)
        raw_text = res.text if hasattr(res, "text") else str(res)
        outcome = evaluated.get(raw_text)
        if outcome is None:
            outcome = _repair_and_validate_payload(raw_text, schema)
        model_inst, was_repaired, failure = outcome
        return model_inst, was_repaired, failure, raw_text

    def _handle_structured_retry(
        self,
        messages: list[ChatMessage],
        raw_text: str,
        failure: SchemaFailure,
        attempt: int,
        backoff_seconds: float,
    ) -> None:
        """Back off, and append the reply and the reflection on its failure to the messages."""
        clock.sleep(backoff_seconds * (2 ** (attempt - 1)))
        messages.append(ChatMessage(role="assistant", content=raw_text))
        messages.append(build_schema_reflection_message(failure))

    def chat_structured[T: BaseModel](
        self,
        system: str,
        prompt: str | list[ChatMessage] | None = None,
        schema: type[T] | None = None,
        *,
        user: str | None = None,
        max_retries: int = DEFAULT_STRUCTURED_OUTPUT_MAX_RETRIES,
        backoff_seconds: float = DEFAULT_STRUCTURED_RETRY_BACKOFF_SECONDS,
        enable_thinking: bool = False,
        use_cache: bool = True,
        context_tag: str | None = None,
        timeout: float | None = None,
    ) -> T:
        """Send chat request and guarantee validated structured Pydantic output with repair and retry.

        The system message ends with the schema's JSON Schema, introduced by
        `structured_output_schema.md`, for every provider. Inside `constrain_reply` the gateway
        and ollama providers also get it as their request's constraint, and the openai and claude
        providers get it where the pydantic-ai profile of their model supports JSON-schema output
        (`ReplySchema`); copilot gets none. Only the first attempt reads and writes the response
        cache, and only a reply that validates is written or served.
        """
        if schema is None:
            raise StructuredOutputSchemaError("A schema model class must be provided.")

        token = _CURRENT_REQUEST_TIMEOUT.set(timeout) if timeout is not None else None
        try:
            return self._chat_structured_dispatch(
                system,
                prompt,
                schema,
                user=user,
                max_retries=max_retries,
                backoff_seconds=backoff_seconds,
                enable_thinking=enable_thinking,
                use_cache=use_cache,
                context_tag=context_tag,
            )
        finally:
            if token is not None:
                _CURRENT_REQUEST_TIMEOUT.reset(token)

    def _chat_structured_dispatch[T: BaseModel](
        self,
        system: str,
        prompt: str | list[ChatMessage] | None,
        schema: type[T],
        *,
        user: str | None,
        max_retries: int,
        backoff_seconds: float,
        enable_thinking: bool,
        use_cache: bool,
        context_tag: str | None,
    ) -> T:

        messages = _prepare_structured_messages(prompt, user)
        model_name = str(getattr(self._config, "model", "default"))
        provider_name = str(getattr(self._config, "provider", "unknown"))
        schema_name = getattr(schema, "__name__", str(schema))
        json_schema = schema.model_json_schema()
        structured_system = _with_reply_schema(system, json_schema)
        max_attempts = max(1, max_retries + 1)
        last_error: SchemaFailure = "Unknown schema error"

        with (
            trace_span(
                "ai.client.chat_structured",
                attributes={
                    "gen_ai.provider.name": genai_provider_name(provider_name),
                    "gen_ai.request.model": model_name,
                    "schema.name": schema_name,
                    "max_retries": max_retries,
                },
            ) as span_h,
            constrain_reply(ReplySchema(schema_name, json_schema)),
        ):
            for attempt in range(1, max_attempts + 1):
                attempt_cache = use_cache if attempt == 1 else False
                model_inst, was_repaired, failure, raw_text = self._execute_structured_step(
                    structured_system,
                    messages,
                    schema,
                    enable_thinking=enable_thinking,
                    use_cache=attempt_cache,
                    context_tag=context_tag,
                )
                if model_inst is not None:
                    emit(
                        AI_STRUCTURED_ATTEMPTS_TOTAL,
                        1.0,
                        {"model": model_name, "outcome": "valid"},
                    )
                    span_h.set_attribute("structured.attempts", attempt)
                    span_h.set_attribute("structured.was_repaired", was_repaired)
                    return model_inst

                last_error = failure or "Failed to validate schema."
                emit(
                    AI_STRUCTURED_ATTEMPTS_TOTAL,
                    1.0,
                    {"model": model_name, "outcome": "invalid"},
                )
                if attempt < max_attempts:
                    self._handle_structured_retry(
                        messages, raw_text, last_error, attempt, backoff_seconds
                    )

            exc = _validation_failure(model_name, max_attempts, last_error)
            span_h.record_exception(exc)
            raise exc
