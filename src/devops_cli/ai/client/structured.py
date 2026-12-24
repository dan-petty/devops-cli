"""Structured output execution over pydantic-ai NativeOutput / PromptedOutput retries."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any, cast, get_args, get_origin, overload

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic_ai import ModelRetry, NativeOutput, PromptedOutput
from pydantic_ai.capabilities import Hooks
from pydantic_ai.exceptions import (
    ModelAPIError,
    OutputTokenLimitExceeded,
    ToolRetryError,
    UnexpectedModelBehavior,
)
from pydantic_ai.messages import (
    FinishReason,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
    is_retry,
)
from pydantic_ai.settings import ModelSettings

from devops_cli.ai.client.models import (
    AIClientError,
    CallSampling,
    LLMResponse,
    OutputTokenLimitError,
    StructuredOutputValidationError,
    genai_provider_name,
)
from devops_cli.ai.client.style_request import with_style_request
from devops_cli.ai.schema_reflection import ViolationText
from devops_cli.config.constants import (
    CONST_AI_OUTPUT_LIMIT_ATTEMPTS,
    CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN,
    CONST_UNCACHED_FINISH_REASONS,
)
from devops_cli.config.defaults import (
    DEFAULT_HTTP_TIMEOUT_SECONDS,
    DEFAULT_STRUCTURED_OUTPUT_MAX_RETRIES,
)
from devops_cli.exceptions.ai import StructuredOutputSchemaError
from devops_cli.exceptions.validation import ValidationTypeError
from devops_cli.lang import MESSAGES
from devops_cli.models.ai import ChatMessage
from devops_cli.telemetry import trace_span
from devops_cli.telemetry.instruments import AI_STRUCTURED_ATTEMPTS_TOTAL, emit

if TYPE_CHECKING:
    from devops_cli.config.settings import AIConfig

logger = logging.getLogger(__name__)

__all__ = [
    "StructuredOutputMixin",
    "StructuredReply",
    "_prepare_structured_messages",
    "run_structured_output",
    "structured_output_type",
]


class StructuredReply(BaseModel):
    """The base of each structured reply and of each model nested in one (#9198).

    Pydantic keeps a field that has a default out of the `required` list of the JSON schema, so a
    model can answer `{}` or a null object and validation fills the defaults. The two options
    below generate the schema in serialization mode and list each such field as required, so the
    constraint that `chat_structured` sends names every key. Validation still fills a missing key
    with its default. A nested model needs this base too, because Pydantic applies the config only
    to the model that sets it.

    Limit: Pydantic fails to build the schema when one reply refers to the same nested reply model
    twice, or when a reply model refers to itself. Keep each nested model in one place only.
    """

    model_config = ConfigDict(
        json_schema_mode_override="serialization",
        json_schema_serialization_defaults_required=True,
    )


@overload
def structured_output_type[T: StructuredReply](model: type[T]) -> type[T]: ...


@overload
def structured_output_type[T: StructuredReply](model: type[list[T]]) -> type[list[T]]: ...


def structured_output_type(model: Any) -> Any:
    """Give back `model` when it is a `StructuredReply` class, or a list of one, else raise
    `TypeError` (#9278).

    An agent call that sends its reply model with `output_type=` and not through `chat_structured`
    wraps the model here. A plain `BaseModel` keeps a field with a default out of the `required`
    list of its schema. A test fails on a call in `src` that names a model with no wrap.
    """
    item = get_args(model)[0] if get_origin(model) is list else model
    if not (isinstance(item, type) and issubclass(item, StructuredReply)):
        name = getattr(item, "__name__", str(item))
        raise ValidationTypeError(MESSAGES.ai.reply_model_not_structured.format(model=name))
    return model


def _guard_sync_event_loop() -> None:
    """Fail with a clear AIClientError when called from an active asyncio event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    raise AIClientError("chat_structured cannot run on a thread with a running asyncio event loop.")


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
    raise StructuredOutputSchemaError("Either prompt or user text must be provided.")


def _to_pydantic_history(
    messages: list[ChatMessage],
) -> tuple[str | None, list[ModelMessage] | None]:
    """Split normalized ChatMessages into user prompt text and optional ModelMessage history."""
    if len(messages) == 1 and messages[0].role == "user":
        return messages[0].content, None

    user_prompt: str | None = None
    prior = messages
    if messages and messages[-1].role == "user":
        user_prompt = messages[-1].content
        prior = messages[:-1]

    history: list[ModelMessage] = []
    for msg in prior:
        if msg.role == "assistant":
            history.append(ModelResponse(parts=[TextPart(content=msg.content)]))
        else:
            history.append(ModelRequest(parts=[UserPromptPart(content=msg.content)]))
    return user_prompt, (history or None)


def _structured_output_type[T: StructuredReply](
    model: Any,
    schema: type[T],
) -> NativeOutput[T] | PromptedOutput[T]:
    """Select NativeOutput when model profile supports JSON-schema output, else PromptedOutput."""
    profile = getattr(model, "profile", None) or {}
    if profile.get("supports_json_schema_output"):
        return NativeOutput(schema)
    return PromptedOutput(schema)


def _structured_model_settings(
    config: AIConfig,
    *,
    timeout: float | None,
    request_timeout_seconds: float | None,
    completion_limit: int | None,
    enable_thinking: bool,
    is_reasoning: bool,
) -> ModelSettings:
    """Build per-request ModelSettings matching provider timeout, limit, sampling, and thinking rules."""
    effective_timeout = (
        timeout
        or request_timeout_seconds
        or getattr(config, "timeout", None)
        or DEFAULT_HTTP_TIMEOUT_SECONDS
    )
    settings: dict[str, Any] = {"timeout": float(effective_timeout)}
    if completion_limit is not None:
        settings["max_tokens"] = int(completion_limit)

    provider = str(getattr(config, "provider", "") or "")
    suppress_sampling = (
        getattr(config, "use_model_sampling", False)
        or (provider == "openai" and is_reasoning)
        or provider == "claude"
    )
    if not suppress_sampling:
        if getattr(config, "temperature", None) is not None:
            settings["temperature"] = float(config.temperature)
        if getattr(config, "top_p", None) is not None:
            settings["top_p"] = float(config.top_p)

    if enable_thinking:
        effort = getattr(config, "reasoning_effort", None)
        settings["thinking"] = effort or True

    return cast("ModelSettings", settings)


def _error_details_from_cause(cause: BaseException | None) -> list[Mapping[str, Any]]:
    """Extract schema violation dicts from ToolRetryError or ValidationError (0 if non-JSON)."""
    details: list[Mapping[str, Any]] = []
    if isinstance(cause, ToolRetryError):
        content = cause.tool_retry.content
        if isinstance(content, list):
            details = [item for item in content if isinstance(item, Mapping)]
        elif isinstance(cause.__cause__, ValidationError):
            details = list(cause.__cause__.errors())
    elif isinstance(cause, ValidationError):
        details = list(cause.errors())
    if details and all(err.get("type") == "json_invalid" for err in details):
        return []
    return details


def _to_violation_text(err: Mapping[str, Any]) -> ViolationText:
    """Convert a pydantic error dict into masked bounded ViolationText."""
    loc = ".".join(str(step) for step in err.get("loc", ())) or "root"
    return ViolationText(
        loc=loc,
        type=str(err.get("type", "")),
        message=str(err.get("msg", "")),
    )


def _structured_validation_error(
    model_name: str,
    attempts: int,
    cause: BaseException | None,
) -> StructuredOutputValidationError:
    """Map an exhausted validation cause into StructuredOutputValidationError without reply text."""
    details = _error_details_from_cause(cause)
    violations = len(details)
    error_types = tuple(sorted({str(err.get("type", "")) for err in details if err.get("type")}))
    violation_texts = tuple(
        _to_violation_text(err) for err in details[:CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN]
    )
    if violations:
        summary = f"{violations} schema violation(s) ({', '.join(error_types)})"
    else:
        summary = "no JSON object the schema could validate"
    return StructuredOutputValidationError(
        f"Response validation failed for model '{model_name}' after {attempts} attempts: "
        f"the last reply had {summary}.",
        violations=violations,
        error_types=error_types,
        violation_texts=violation_texts,
    )


def _count_retry_parts(messages: Sequence[ModelMessage]) -> int:
    """Count pydantic-ai retry parts across ModelRequest messages."""
    return sum(
        1
        for msg in messages
        if isinstance(msg, ModelRequest)
        for part in msg.parts
        if is_retry(part)
    )


def _last_response_text_and_finish(
    messages: Sequence[ModelMessage],
    fallback_json: str,
) -> tuple[str, FinishReason | None]:
    """Extract raw response text and finish_reason from the final ModelResponse."""
    for msg in reversed(messages):
        if isinstance(msg, ModelResponse):
            text_chunks = [part.content for part in msg.parts if isinstance(part, TextPart)]
            raw = "".join(text_chunks) if text_chunks else fallback_json
            return raw, msg.finish_reason
    return fallback_json, None


def _output_limit_error(
    model_name: str, limit: int | None, exc: OutputTokenLimitExceeded
) -> OutputTokenLimitError:
    """Map a reply that the output token limit cut into `OutputTokenLimitError`, with the limit
    that the call set and the output tokens of the last reply of the run (#10865). The message
    holds none of the reply."""
    conversation = exc.conversation
    messages = conversation.messages if conversation is not None else []
    last = next((msg for msg in reversed(messages) if isinstance(msg, ModelResponse)), None)
    output_tokens = last.usage.output_tokens if last is not None else None
    shown = limit or "provider default"
    return OutputTokenLimitError(
        f"Model '{model_name}' structured reply reached the output token limit ({shown}).",
        limit=limit,
        output_tokens=output_tokens,
    )


def _run_until_uncut(run: Callable[[], Any], model_name: str, limit: int | None) -> Any:
    """The result of `run`, started again after each reply that the output token limit cut, at
    most `CONST_AI_OUTPUT_LIMIT_ATTEMPTS` times in all (#10902)."""
    attempt = 1
    while True:
        try:
            return run()
        except OutputTokenLimitExceeded as exc:
            error = _output_limit_error(model_name, limit, exc)
            if attempt >= CONST_AI_OUTPUT_LIMIT_ATTEMPTS:
                raise error from exc
        logger.warning(MESSAGES.ai.structured_reply_cut.format(error=error))
        attempt += 1


def _emit_invalid_attempts(model_name: str, count: int) -> None:
    for _ in range(count):
        emit(AI_STRUCTURED_ATTEMPTS_TOTAL, 1.0, {"model": model_name, "outcome": "invalid"})


def run_structured_output[T: StructuredReply](
    model: Any,
    *,
    config: AIConfig,
    system: str,
    messages: list[ChatMessage],
    schema: type[T],
    max_retries: int = DEFAULT_STRUCTURED_OUTPUT_MAX_RETRIES,
    enable_thinking: bool = False,
    timeout: float | None = None,
    request_timeout_seconds: float | None = None,
    completion_limit: int | None = None,
    is_reasoning: bool = False,
) -> tuple[T, str, FinishReason | None]:
    """Execute one structured pydantic-ai agent run and map errors, metrics, and raw reply.

    `_run_until_uncut` starts the run again when the output token limit cuts the reply."""
    from devops_cli.ai.client import factory
    from devops_cli.ai.spend.stage import resolve_spend_stage
    from devops_cli.roadmap.agent_run import model_call_error

    _guard_sync_event_loop()
    model_name = str(getattr(config, "model", "default"))
    effective_retries = max(0, int(max_retries))
    output_type = _structured_output_type(model, schema)
    model_settings = _structured_model_settings(
        config,
        timeout=timeout,
        request_timeout_seconds=request_timeout_seconds,
        completion_limit=completion_limit,
        enable_thinking=enable_thinking,
        is_reasoning=is_reasoning,
    )
    user_prompt, history = _to_pydantic_history(messages)

    last_retry_count = 0

    def _track_retries(_ctx: Any, request_context: Any) -> Any:
        nonlocal last_retry_count
        last_retry_count = _count_retry_parts(request_context.messages)
        return request_context

    agent = factory.build_agent(
        model,
        output_type=output_type,
        instructions=system,
        retries={"output": effective_retries},
        capabilities=[Hooks(prepare_model_request=_track_retries)],
        request_type="chat_structured",
        stage=resolve_spend_stage(None, getattr(config, "task_name", None)),
        name="structured",
    )

    try:
        result = _run_until_uncut(
            lambda: agent.run_sync(
                user_prompt, message_history=history, model_settings=model_settings
            ),
            model_name,
            completion_limit,
        )
    except ModelAPIError as exc:
        raise model_call_error(exc, f"Model '{model_name}'") from exc
    except UnexpectedModelBehavior as exc:
        cause = exc.__cause__
        if isinstance(cause, (ValidationError, ToolRetryError, ModelRetry)):
            _emit_invalid_attempts(model_name, last_retry_count + 1)
            raise _structured_validation_error(model_name, last_retry_count + 1, cause) from None
        raise AIClientError(f"Model '{model_name}' structured reply failed.") from exc
    except RuntimeError as exc:
        msg = str(exc)
        if "event loop" in msg.lower() or "already running" in msg.lower():
            raise AIClientError(
                "chat_structured cannot run inside an active event loop or sync callback."
            ) from exc
        raise

    invalid_count = _count_retry_parts(result.all_messages())
    _emit_invalid_attempts(model_name, invalid_count)
    emit(AI_STRUCTURED_ATTEMPTS_TOTAL, 1.0, {"model": model_name, "outcome": "valid"})
    raw_text, finish_reason = _last_response_text_and_finish(
        result.all_messages(), result.output.model_dump_json()
    )
    return result.output, raw_text, finish_reason


class StructuredOutputMixin:
    """Mixin delegating structured JSON generation and output retries to pydantic-ai."""

    _config: AIConfig

    def _structured_model(self) -> Any:
        raise NotImplementedError

    def _chat_cache_options(
        self, enable_thinking: bool, sampling: CallSampling, *, bridge: bool = False
    ) -> dict[str, Any]:
        raise NotImplementedError

    def _record_cache_hit(self) -> None:
        raise NotImplementedError

    def _cache_chat_entry(
        self,
        cache_key: str,
        system: str,
        out_messages: list[ChatMessage],
        res: LLMResponse,
        context_tag: str | None,
    ) -> None:
        raise NotImplementedError

    def _completion_limit(self) -> int | None:
        return None

    def _supports_reasoning(self) -> bool:
        return bool(getattr(self._config, "supports_reasoning", False))

    def chat_structured[T: StructuredReply](
        self,
        system: str,
        prompt: str | list[ChatMessage] | None = None,
        schema: type[T] | None = None,
        *,
        user: str | None = None,
        max_retries: int = DEFAULT_STRUCTURED_OUTPUT_MAX_RETRIES,
        enable_thinking: bool = False,
        use_cache: bool = True,
        context_tag: str | None = None,
        timeout: float | None = None,
    ) -> T:
        """Send chat request and guarantee validated structured Pydantic output via pydantic-ai."""
        if schema is None:
            raise StructuredOutputSchemaError("A schema model class must be provided.")
        _guard_sync_event_loop()

        from devops_cli.ai.client import network

        messages = _prepare_structured_messages(prompt, user)
        styled_system = with_style_request(system)
        model_name = str(getattr(self._config, "model", "default"))
        provider_name = str(getattr(self._config, "provider", "unknown"))
        schema_name = getattr(schema, "__name__", str(schema))

        cache_opts = self._chat_cache_options(enable_thinking, CallSampling(), bridge=True)
        cache_obj = getattr(self, "_cache", None)
        cache_key = (
            cache_obj.generate_key(
                provider=provider_name,
                model=model_name,
                system=styled_system,
                messages_or_prompt=messages,
                options=cache_opts,
            )
            if cache_obj is not None
            else ""
        )

        with trace_span(
            "ai.client.chat_structured",
            attributes={
                "gen_ai.provider.name": genai_provider_name(provider_name),
                "gen_ai.request.model": model_name,
                "schema.name": schema_name,
                "max_retries": max_retries,
            },
        ) as span_h:
            if use_cache and cache_obj is not None:
                cached = cache_obj.get(cache_key)
                if cached is not None and cached.content:
                    try:
                        parsed_hit = schema.model_validate_json(cached.content)
                    except ValidationError, ValueError:
                        parsed_hit = None
                    if parsed_hit is not None:
                        self._record_cache_hit()
                        return parsed_hit

            try:
                with network.model_call_slot(model_name):
                    parsed, raw_text, finish_reason = run_structured_output(
                        self._structured_model(),
                        config=self._config,
                        system=system,
                        messages=messages,
                        schema=schema,
                        max_retries=max_retries,
                        enable_thinking=enable_thinking,
                        timeout=timeout,
                        request_timeout_seconds=getattr(self, "_request_timeout_seconds", None),
                        completion_limit=self._completion_limit(),
                        is_reasoning=self._supports_reasoning(),
                    )
            except Exception as exc:
                span_h.record_exception(exc)
                raise

            if (
                use_cache
                and cache_obj is not None
                and finish_reason not in CONST_UNCACHED_FINISH_REASONS
                and raw_text.strip()
            ):
                try:
                    schema.model_validate_json(raw_text)
                    cached_content = raw_text
                except ValidationError, ValueError:
                    cached_content = parsed.model_dump_json()
                self._cache_chat_entry(
                    cache_key,
                    styled_system,
                    messages,
                    LLMResponse(cached_content, finish_reason=finish_reason),
                    context_tag,
                )

            return parsed
