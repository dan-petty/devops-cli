"""The pydantic-ai model and retry capability of a call to a chat group of the LLM gateway (#5965, #11111).

The gateway owns the retries and the fallbacks of a call (`router_settings` of
`llm/gateway/config.yaml` of the environment tree). The client sends a call again only in two
cases that no layer of the gateway retries:

- The call did not reach the gateway: its connect failed, or the pool had no free connection.
- A streamed reply failed before its first event. LiteLLM writes such a failure into the open
  stream, after its status 200, and raises a failure with a 4xx status other than 429 with no
  fallback (`_handle_stream_fallback_error`). An OpenRouter timeout comes in the stream as code 408.

A status that the gateway answers is not sent again, because the gateway retried the call and
tried its fallbacks already. A failure after the first event fails the call once.

`GatewayRetryCapability` subclasses pydantic-ai's `RetryOnModelErrors` with `initial_delay=0`:
it owns the retry budget and keeps one `request_timeout` deadline across every attempt. For a
non-streamed call, only `never_sent` errors retry. For a streamed call, `failed_before_first_event`
errors retry before the first event reaches the caller. `GatewayCallModel` keeps the model's
default settings (`request_timeout`, `max_retries=0`, optional `max_tokens`) and captures
`served_model` and `served_backend` from response headers.

A cascade or auto model is a `FallbackModel`: `GatewayRetryCapability` sees only its group error,
so it does not retry a cascade model (#9843 notes that no roadmap job uses these models).

The OpenAI SDK under the chat model makes no retry of its own (`ModelSettings.max_retries` 0).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Final

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability, RetryOnModelErrors
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelTimeoutError,
    RetryModelRequest,
    UnexpectedModelBehavior,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models import Model, ModelRequestContext, ModelRequestParameters, StreamedResponse
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings, merge_model_settings
from pydantic_core import from_json

from devops_cli.ai.client.network import gateway_served_backend, gateway_served_model
from devops_cli.config.constants import CONST_AI_OUTPUT_LIMIT_ATTEMPTS

# The transport phases of a failure that sent no request: the connect, and the wait for a free
# connection of the pool.
_NOT_SENT: Final = frozenset({"connect", "pool"})


def never_sent(error: Exception) -> bool:
    """Whether `error` ended a call before the call left the client: a failed connect, or no free
    connection in the pool."""
    return isinstance(error, ModelConnectionError) and error.phase in _NOT_SENT


def failed_before_first_event(error: Exception) -> bool:
    """Whether `error`, raised before the first event of a stream, lets the call go again: the
    call never left the client, an error frame came inside the stream, the stream broke, or it
    ended with no content. A status of the gateway, a timeout of the client and the deadline of
    the call do not. An error frame keeps the category of its status: pydantic-ai raises the 408 of
    a timeout frame as a `ModelTimeoutError`, so the frame is read before the timeout."""
    if never_sent(error):
        return True
    if isinstance(error, ModelAPIError) and error.in_stream:
        return True
    if isinstance(error, ModelConnectionError):
        return not isinstance(error, ModelTimeoutError)
    return isinstance(error, UnexpectedModelBehavior)


class GatewayRetryCapability(RetryOnModelErrors[Any]):
    """Retry a gateway chat call through `RetryOnModelErrors` with `initial_delay=0` (#11111).

    Non-streamed calls retry only `never_sent` failures. Streamed calls retry
    `failed_before_first_event` failures before any output reaches the consumer.
    """

    def __init__(self, *, max_retries: int) -> None:
        super().__init__(
            retry_on=failed_before_first_event,
            max_attempts=max_retries + 1,
            initial_delay=0.0,
        )

    async def on_model_request_error(
        self,
        ctx: RunContext[Any],
        *,
        request_context: ModelRequestContext,
        error: Exception,
    ) -> ModelResponse:
        if not request_context.streaming and not never_sent(error):
            raise error
        return await super().on_model_request_error(
            ctx, request_context=request_context, error=error
        )


def _holds_an_answer(response: ModelResponse) -> bool:
    """Whether `response` holds tool calls that all have complete arguments, or a complete JSON
    object, also in a Markdown fence. As in pydantic-ai, a call with no arguments is cut: the
    limit can end a reply after the name of the tool."""
    calls = [part.args for part in response.parts if isinstance(part, ToolCallPart)]
    text = "".join(part.content for part in response.parts if isinstance(part, TextPart))
    try:
        for args in calls or [text[text.find("{") : text.rfind("}") + 1]]:
            if not args:
                return False
            if isinstance(args, str):
                from_json(args)
    except ValueError:
        return False
    return True


@dataclass
class CutReplyRetry(AbstractCapability[Any]):
    """Send a request again when the output token limit cut its reply before the reply held an
    answer, at most `CONST_AI_OUTPUT_LIMIT_ATTEMPTS` replies for each step (#10902).

    `RetryOnModelErrors` can do this too, but it judges no streamed reply, and it sets
    `max_retries` to 0, so an Ollama model loses the retries of its SDK. The event handler of a run
    (`drain_events`) reads the stream to its end, so a streamed reply can go again here. Do not use
    this class with `run_stream()`, which cannot take a second stream.
    """

    _step: int | None = field(default=None, init=False, repr=False)
    _cut: int = field(default=0, init=False, repr=False)

    async def for_run(self, ctx: RunContext[Any]) -> CutReplyRetry:
        """A copy for each run, so runs at the same time do not share a count."""
        return CutReplyRetry()

    async def after_model_request(
        self,
        ctx: RunContext[Any],
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        if response.finish_reason != "length" or _holds_an_answer(response):
            return response
        self._cut = self._cut + 1 if self._step == ctx.run_step else 1
        self._step = ctx.run_step
        if self._cut >= CONST_AI_OUTPUT_LIMIT_ATTEMPTS:
            return response
        raise RetryModelRequest


class GatewayCallModel(WrapperModel):
    """The chat model of a gateway group: keeps default call settings and captures the served
    model and backend headers."""

    def __init__(
        self,
        wrapped: Model,
        *,
        max_retries: int,
        request_timeout: float,
        max_tokens: int | None = None,
    ) -> None:
        super().__init__(wrapped)
        self.max_retries = max_retries
        defaults: ModelSettings = {"request_timeout": request_timeout, "max_retries": 0}
        if max_tokens is not None:
            defaults["max_tokens"] = max_tokens
        self._defaults = defaults
        self.served_model: str | None = None
        self.served_backend: str | None = None

    @property
    def settings(self) -> ModelSettings | None:
        """The settings of the chat model over the deadline of a call and no SDK retries."""
        return merge_model_settings(self._defaults, self.wrapped.settings)

    def _start_request_deadline(self, model_settings: ModelSettings | None, *, stream: bool) -> Any:
        """Include `self.settings` so an outer `FallbackModel` enforces `request_timeout` (#9843)."""
        return super()._start_request_deadline(
            merge_model_settings(self.settings, model_settings), stream=stream
        )

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        token = gateway_served_model.set(None)
        backend_token = gateway_served_backend.set(None)
        self.served_model = None
        self.served_backend = None
        try:
            effective_settings = merge_model_settings(self.settings, model_settings)
            response = await super().request(messages, effective_settings, model_request_parameters)
            self.served_model = gateway_served_model.get()
            self.served_backend = gateway_served_backend.get()
            return response
        finally:
            gateway_served_model.reset(token)
            gateway_served_backend.reset(backend_token)

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncIterator[StreamedResponse]:
        token = gateway_served_model.set(None)
        backend_token = gateway_served_backend.set(None)
        self.served_model = None
        self.served_backend = None
        try:
            effective_settings = merge_model_settings(self.settings, model_settings)
            async with super().request_stream(
                messages, effective_settings, model_request_parameters, run_context
            ) as stream:
                self.served_model = gateway_served_model.get()
                self.served_backend = gateway_served_backend.get()
                yield stream
        finally:
            gateway_served_model.reset(token)
            gateway_served_backend.reset(backend_token)


def gateway_retry_capability(model: Any) -> GatewayRetryCapability | None:
    """Return `GatewayRetryCapability` when `model` wraps a `GatewayCallModel`, else None."""
    current = model
    while isinstance(current, WrapperModel):
        if isinstance(current, GatewayCallModel):
            return GatewayRetryCapability(max_retries=current.max_retries)
        current = current.wrapped
    return None


__all__ = [
    "CutReplyRetry",
    "GatewayCallModel",
    "GatewayRetryCapability",
    "failed_before_first_event",
    "gateway_retry_capability",
    "never_sent",
]
