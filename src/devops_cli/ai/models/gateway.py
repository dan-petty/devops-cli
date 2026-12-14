"""The pydantic-ai model of a call to a chat group of the LLM gateway: one retry layer (#5965).

The gateway owns the retries and the fallbacks of a call (`router_settings` of
`llm/gateway/config.yaml` of the environment tree). The client sends a call again only in two
cases that no layer of the gateway retries:

- The call did not reach the gateway: its connect failed, or the pool had no free connection.
- A streamed reply failed before its first event. LiteLLM writes such a failure into the open
  stream, after its status 200, and raises a failure with a 4xx status other than 429 with no
  fallback (`_handle_stream_fallback_error`). An OpenRouter timeout comes in the stream as code 408.

A status that the gateway answers is not sent again, because the gateway retried the call and
tried its fallbacks already. A failure after the first event fails the call once.

pydantic-ai's `FallbackModel` sends the call: it holds the chat model `ai.max_retries` + 1 times,
and it waits for the first event of a stream before it gives the stream to the caller. The
`WrapperModel` around it keeps the name and the profile of the chat model. One `request_timeout`
deadline covers every send of a call and the read of the stream:

- For a call that is not streamed, the agent graph starts the deadline of the chat model.
- For a stream, pydantic-ai sets a deadline on the stream that a model gives, and that stream must
  be unread. The `FallbackModel` read the first event already, so the call starts no deadline for
  the graph, as a `FallbackModel` does (#9837). The call starts the deadline itself, and each send
  pulls its events under it and under a `first_event_timeout` deadline of its own (#6000).

The OpenAI SDK under the chat model makes no retry of its own (`ModelSettings.max_retries` 0).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from dataclasses import replace
from typing import Any, Final

from pydantic_ai import RunContext
from pydantic_ai.exceptions import (
    FallbackExceptionGroup,
    ModelAPIError,
    ModelConnectionError,
    ModelRequestTimeout,
    ModelTimeoutError,
    UnexpectedModelBehavior,
)
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters, StreamedResponse
from pydantic_ai.models._request_timeout import RequestDeadline
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings, merge_model_settings

from devops_cli.ai.client.network import gateway_served_backend, gateway_served_model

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
    if isinstance(error, ModelRequestTimeout):
        return error.setting == "first_event_timeout"
    if isinstance(error, ModelConnectionError):
        return not isinstance(error, ModelTimeoutError)
    return isinstance(error, UnexpectedModelBehavior)


@contextmanager
def _last_error() -> Iterator[None]:
    """Raise the error of the last send in place of the group of errors of a `FallbackModel`, so
    the caller gets the class of the error and its cause, as for one send."""
    try:
        yield
    except FallbackExceptionGroup as group:
        last = group.exceptions[-1]
        raise last from last.__cause__


class _Send(WrapperModel):
    """One send of a streamed call: the chat model under the `request_timeout` deadline of the
    whole call, and under a `first_event_timeout` deadline that starts with the send."""

    def __init__(self, wrapped: Model, call: RequestDeadline | None) -> None:
        super().__init__(wrapped)
        self._call = call

    def _start_request_deadline(
        self, model_settings: ModelSettings | None, *, stream: bool
    ) -> RequestDeadline | None:
        own = super()._start_request_deadline(model_settings, stream=stream)
        if own is None or self._call is None:
            return own
        return replace(own, timeout=self._call.timeout, deadline=self._call.deadline)


class GatewayCallModel(WrapperModel):
    """The chat model of a gateway group, sent at most `max_retries` + 1 times for one call, under
    one deadline of `request_timeout` seconds unless the run sets another."""

    def __init__(
        self,
        wrapped: Model,
        *,
        max_retries: int,
        request_timeout: float,
        first_token_timeout: float | None = None,
        max_tokens: int | None = None,
    ) -> None:
        super().__init__(wrapped)
        self._sends = max_retries + 1
        self._calls = FallbackModel(*[self.wrapped] * self._sends, fallback_on=never_sent)
        defaults: ModelSettings = {"request_timeout": request_timeout, "max_retries": 0}
        if first_token_timeout is not None:
            defaults["first_event_timeout"] = first_token_timeout
        if max_tokens is not None:
            defaults["max_tokens"] = max_tokens
        self._defaults = defaults
        self.served_model: str | None = None
        self.served_backend: str | None = None

    def _start_request_deadline(
        self, model_settings: ModelSettings | None, *, stream: bool
    ) -> RequestDeadline | None:
        """The `request_timeout` deadline over every send of a call that is not streamed. A stream
        gets none: `request_stream` gives it to each send, because a `FallbackModel` reads the
        first event of the stream before the caller gets it (#9837)."""
        if stream:
            return None
        return super()._start_request_deadline(model_settings, stream=False)

    @property
    def settings(self) -> ModelSettings | None:
        """The settings of the chat model over the deadline of a call and no SDK retries."""
        return merge_model_settings(self._defaults, self.wrapped.settings)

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
            with _last_error():
                response = await self._calls.request(
                    messages, effective_settings, model_request_parameters
                )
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
            call = super()._start_request_deadline(effective_settings, stream=False)
            sends = FallbackModel(
                *[_Send(self.wrapped, call)] * self._sends, fallback_on=failed_before_first_event
            )
            async with AsyncExitStack() as stack:
                with _last_error():
                    stream = await stack.enter_async_context(
                        sends.request_stream(
                            messages,
                            effective_settings,
                            model_request_parameters,
                            run_context,
                        )
                    )
                self.served_model = gateway_served_model.get()
                self.served_backend = gateway_served_backend.get()
                yield stream
        finally:
            gateway_served_model.reset(token)
            gateway_served_backend.reset(backend_token)


__all__ = ["GatewayCallModel", "failed_before_first_event", "never_sent"]
