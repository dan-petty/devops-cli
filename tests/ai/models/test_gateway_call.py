"""A model call to the LLM gateway has one retry layer, the gateway, and one deadline (#5965).

The client sends a call again when the call did not reach the gateway, or when a streamed reply
failed before its first event, at most `ai.max_retries` + 1 times. It also sends a call again after
the wait that an HTTP 429 asks for (#11247). A fake gateway answers each call at httpx2's transport
interface, so the real pydantic-ai OpenAI model and the OpenAI SDK read each reply, and no socket
is opened.
"""

from __future__ import annotations

from collections.abc import AsyncIterable, AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import anyio
import httpx2
import pytest
from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import (
    ModelConnectionError,
    ModelHTTPError,
    ModelRateLimitError,
    ModelRequestTimeout,
)
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.compaction import ClearToolResults

from devops_cli.ai import pydantic_ai_bridge
from devops_cli.config.settings import AIConfig, Settings
from devops_cli.roadmap.agent_run import model_call_error
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake
from tests.support.llm_stream_fakes import OPENAI_DONE, SSE, as_requested, openai_chunk, sse_data

GATEWAY = "http://example.com:4000/v1"
REPLY = "the reply"
KEEPALIVE = b": ping\n\n"
# The frame that LiteLLM writes into an open stream when OpenRouter times out (Loki, 2026-11-16).
TIMEOUT_FRAME = sse_data(
    {"error": {"message": "A Timeout Occurred", "type": "timeout", "code": "408"}}
)


def async_reply(frames: list[bytes], *, cut: bool = False) -> httpx2.Response:
    """An SSE response with status 200 for an async client, whose body comes frame by frame. With
    `cut`, the gateway closes the connection after the last frame, before the end of the body."""

    async def body() -> AsyncIterator[bytes]:
        for frame in frames:
            yield frame
        if cut:
            raise httpx2.RemoteProtocolError("peer closed connection without a complete body")

    return httpx2.Response(200, headers={"content-type": SSE}, content=body())


@pytest.fixture(autouse=True)
def _fixed_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """The bridge reads the gateway key from no keyring."""
    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _settings: "sk-test")


def _settings(max_retries: int = 1, **ai_fields: Any) -> Settings:
    settings = Settings()
    settings.ai.provider = "gateway"
    settings.ai.gateway_url = GATEWAY
    settings.ai.max_retries = max_retries
    for field, value in ai_fields.items():
        setattr(settings.ai, field, value)
    return settings


def _reply() -> httpx2.Response:
    return async_reply([openai_chunk(REPLY), openai_chunk(finish_reason="stop"), OPENAI_DONE])


def _gateway(web: WebFake, *answers: Callable[[httpx2.Request], httpx2.Response]) -> list[int]:
    """Serve the chat calls with `answers` in turn, the last one for every later call, and return
    the list that counts the calls."""
    calls: list[int] = []

    def serve(request: httpx2.Request) -> httpx2.Response | None:
        if not request.url.path.endswith("/chat/completions"):
            return None
        calls.append(1)
        return answers[min(len(calls), len(answers)) - 1](request)

    web.serve(serve)
    return calls


def _refuse(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("Connection refused", request=request)


async def _drain(_ctx: RunContext[None], events: AsyncIterable[Any]) -> None:
    async for _ in events:
        pass


def _agent(model: Any, capabilities: list[Any] = ()) -> Agent[None, str]:
    from devops_cli.ai.models.gateway import gateway_retry_capabilities

    return Agent(model, capabilities=[*gateway_retry_capabilities(model), *capabilities])


def _stream_run(settings: Settings) -> str:
    """The output of one streamed agent run on the gateway's `devops-coder` group."""
    model = pydantic_ai_bridge.resolve_pydantic_ai_model("devops-coder", settings=settings)
    return _agent(model).run_sync("go", event_stream_handler=_drain).output


@pytest.mark.parametrize(
    "first",
    [
        pytest.param(lambda _r: async_reply([KEEPALIVE], cut=True), id="cut"),
        pytest.param(lambda _r: async_reply([KEEPALIVE, TIMEOUT_FRAME]), id="error-frame"),
        pytest.param(lambda _r: async_reply([KEEPALIVE, OPENAI_DONE]), id="empty"),
        pytest.param(_refuse, id="connect"),
    ],
)
def test_a_call_that_fails_before_its_first_event_is_sent_once_more(
    web: WebFake, first: Callable[[httpx2.Request], httpx2.Response]
) -> None:
    """A gateway that answers 200 and then ends the stream, writes an error frame or sends no
    content before the first event, or a connect that fails, gets one more call, and the run
    reads the reply of that call."""
    calls = _gateway(web, first, lambda _r: _reply())

    output = _stream_run(_settings(max_retries=1))

    assert (output, len(calls)) == (REPLY, 2)


def test_a_role_only_first_chunk_does_not_end_the_resend_window(web: WebFake) -> None:
    """LiteLLM sends a first chunk with the role and no text. A stream that fails after it and
    before the first token is sent again."""
    role_chunk = sse_data(
        {"choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}}]}
    )
    role_only = async_reply([role_chunk, TIMEOUT_FRAME])
    calls = _gateway(web, lambda _r: role_only, lambda _r: _reply())

    output = _stream_run(_settings(max_retries=1))

    assert (output, len(calls)) == (REPLY, 2)


def test_an_error_after_the_first_event_is_not_sent_again(web: WebFake) -> None:
    """A stream that failed after its first event fails the call once, inside the stream."""
    calls = _gateway(web, lambda _r: async_reply([openai_chunk("half a"), TIMEOUT_FRAME]))

    with pytest.raises(ModelHTTPError) as raised:
        _stream_run(_settings(max_retries=3))

    assert (raised.value.status_code, raised.value.in_stream, len(calls)) == (408, True, 1)


def test_a_stream_cut_after_the_first_event_is_not_sent_again(web: WebFake) -> None:
    """A stream that the gateway closed after its first event fails the call once, in the read
    phase."""
    calls = _gateway(web, lambda _r: async_reply([openai_chunk("half a")], cut=True))

    with pytest.raises(ModelConnectionError) as raised:
        _stream_run(_settings(max_retries=3))

    assert (raised.value.phase, len(calls)) == ("read", 1)


def test_each_failed_connect_is_sent_at_most_max_retries_plus_one_times(web: WebFake) -> None:
    """A call whose connect fails each time goes out `ai.max_retries` + 1 times, and the run
    raises the error of the last send, not a group of errors."""
    calls = _gateway(web, _refuse)

    with pytest.raises(ModelConnectionError) as raised:
        _stream_run(_settings(max_retries=2))

    assert (raised.value.phase, len(calls)) == ("connect", 3)


def test_each_stream_that_fails_before_its_first_event_is_sent_max_retries_plus_one_times(
    web: WebFake,
) -> None:
    """With `ai.max_retries` 1, as in the cluster, a call goes to the gateway at most two times."""
    calls = _gateway(web, lambda _r: async_reply([KEEPALIVE, TIMEOUT_FRAME]))

    with pytest.raises(ModelHTTPError) as raised:
        _stream_run(_settings(max_retries=1))

    assert (raised.value.status_code, len(calls)) == (408, 2)


@pytest.mark.parametrize("status", [503, 500, 422, 401])
def test_a_status_of_the_gateway_is_not_sent_again(web: WebFake, status: int) -> None:
    """The gateway retried a call already when it answers a status other than 429, so the client
    and its SDK send the call one time, also when the answer names a wait. LiteLLM answers 422 for
    a spent budget."""
    calls = _gateway(
        web,
        lambda _r: httpx2.Response(
            status, headers={"retry-after": "1"}, json={"error": {"message": "no deployment"}}
        ),
    )

    with pytest.raises(ModelHTTPError) as raised:
        _stream_run(_settings(max_retries=3))

    assert (raised.value.status_code, len(calls)) == (status, 1)


def _limited(_request: httpx2.Request, **headers: str) -> httpx2.Response:
    """The answer of LiteLLM 1.115.0 to a call over the request limit of its key
    (`handle_rate_limit_error`), whose `retry-after` is the whole window of the limit."""
    message = "Rate limit exceeded for api_key: x. Limit type: requests. Current limit: 120"
    return httpx2.Response(429, headers=headers, json={"error": {"message": message}})


def _limited_for_a_window(request: httpx2.Request) -> httpx2.Response:
    return _limited(request, **{"retry-after": "60"})


def _run_on(clock: ClockFake, settings: Settings, *, stream: bool) -> str:
    """The output of one run whose waits go to `clock`."""
    model = pydantic_ai_bridge.resolve_pydantic_ai_model("devops-coder", settings=settings)
    with Agent.using_sleep(clock.sleep_async):
        return _agent(model).run_sync("go", event_stream_handler=_drain if stream else None).output


def _whole_or_streamed(request: httpx2.Request) -> httpx2.Response:
    message = {"role": "assistant", "content": REPLY}
    body = {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 1,
        "model": "devops-coder",
        "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
    }
    return as_requested(request, httpx2.Response(200, json=body))


@pytest.mark.parametrize("stream", [True, False], ids=["streamed", "whole"])
def test_a_rate_limit_answer_waits_for_the_reset_and_the_run_goes_on(
    web: WebFake, clock: ClockFake, caplog: pytest.LogCaptureFixture, stream: bool
) -> None:
    """The request limit of a gateway key has a window of 60 s, and LiteLLM refuses a call over it
    at once. The call goes again after each `retry-after`, more often than `ai.max_retries` lets a
    failed connect go, and each wait has one line in the log (#11247)."""
    calls = _gateway(web, _limited_for_a_window, _limited_for_a_window, _whole_or_streamed)

    output = _run_on(clock, _settings(max_retries=0), stream=stream)

    assert (output, len(calls), clock.waits) == (REPLY, 3, [60.0, 60.0])
    lines = [record.getMessage() for record in caplog.records if "HTTP 429" in record.getMessage()]
    assert len(lines) == 2
    assert "60 s" in lines[0]


def test_a_rate_limit_answer_with_no_header_waits_a_window(web: WebFake, clock: ClockFake) -> None:
    """With no `retry-after`, a call that goes again inside the window of 60 s gets the same
    refusal, so the wait covers a window."""
    calls = _gateway(web, _limited, _whole_or_streamed)

    output = _run_on(clock, _settings(), stream=True)

    assert (output, len(calls), len(clock.waits)) == (REPLY, 2, 1)
    assert 60 <= clock.waits[0] <= 120


@pytest.mark.parametrize("stream", [True, False], ids=["streamed", "whole"])
def test_a_rate_limit_that_stays_ends_the_run_after_five_calls(
    web: WebFake, clock: ClockFake, stream: bool
) -> None:
    """The number of waits has a limit, and the run raises the last answer."""
    calls = _gateway(web, _limited_for_a_window)

    with pytest.raises(ModelRateLimitError, match="Limit type: requests"):
        _run_on(clock, _settings(max_retries=1), stream=stream)

    assert (len(calls), clock.waits) == (5, [60.0] * 4)


@pytest.mark.parametrize(
    ("header", "deadline"),
    [
        pytest.param("60", 30, id="past-the-deadline-of-the-call"),
        pytest.param("3600", 1200, id="longer-than-the-longest-wait"),
    ],
)
def test_a_rate_limit_wait_that_does_not_fit_ends_the_run_at_once(
    web: WebFake, clock: ClockFake, header: str, deadline: int
) -> None:
    """A wait that ends after `ai.request_timeout_seconds`, or that is longer than two windows,
    brings no reply, so the run gets the answer at once."""
    calls = _gateway(web, lambda request: _limited(request, **{"retry-after": header}))

    with pytest.raises(ModelRateLimitError, match="Limit type: requests"):
        _run_on(clock, _settings(request_timeout_seconds=deadline), stream=True)

    assert (len(calls), clock.waits) == (1, [])


def test_a_rate_limit_frame_in_a_stream_goes_again_with_no_wait(
    web: WebFake, clock: ClockFake
) -> None:
    """A 429 inside an open stream is a failure of the provider that the router retried for longer
    than the keepalive interval. It keeps the rule of each other failure before the first event."""
    frame = sse_data({"error": {"message": "upstream", "type": "rate_limit", "code": "429"}})
    calls = _gateway(web, lambda _r: async_reply([KEEPALIVE, frame]))

    with pytest.raises(ModelHTTPError, match="429"):
        _run_on(clock, _settings(max_retries=1), stream=True)

    assert (len(calls), clock.waits) == (2, [0.0])


def test_a_rate_limit_answer_after_a_failed_connect_waits(web: WebFake, clock: ClockFake) -> None:
    calls = _gateway(web, _refuse, _limited_for_a_window, _whole_or_streamed)

    output = _run_on(clock, _settings(max_retries=1), stream=True)

    assert (output, len(calls), clock.waits) == (REPLY, 3, [0.0, 60.0])


def test_a_gateway_chat_model_holds_the_call_deadline_and_no_sdk_retries() -> None:
    """The model of a gateway chat group sets the one deadline of a call from
    `ai.request_timeout_seconds`, and turns the retries of the OpenAI SDK off."""
    model = pydantic_ai_bridge.resolve_pydantic_ai_model(
        "devops-coder", settings=_settings(request_timeout_seconds=300)
    )

    settings = model.settings or {}

    assert (settings.get("request_timeout"), settings.get("max_retries")) == (300, 0)


def test_a_stream_that_the_agent_opens_early_reads_the_reply(web: WebFake) -> None:
    """The agent opens a stream before it gives it to the run when a capability can compact the
    history, as the `ClearToolResults` of `Coder` in a roadmap job can (#9837). The stream of
    the gateway gives the reply under the deadline of the call."""
    calls = _gateway(web, lambda _r: _reply())
    model = pydantic_ai_bridge.resolve_pydantic_ai_model("devops-coder", settings=_settings())
    agent = Agent(model, capabilities=[ClearToolResults[None]()])

    output = agent.run_sync("go", event_stream_handler=_drain).output

    assert (output, len(calls)) == (REPLY, 1)


@pytest.mark.parametrize(
    "capabilities",
    [pytest.param([], id="lazy"), pytest.param([ClearToolResults[None]()], id="opened-early")],
)
def test_a_stream_that_stalls_after_its_first_event_ends_at_the_call_deadline(
    web: WebFake, capabilities: list[Any]
) -> None:
    """The deadline of the call covers the read of the stream after its first event too, also
    when the agent opens the stream early."""
    from devops_cli.ai.models.gateway import GatewayCallModel

    def stall(_request: httpx2.Request) -> httpx2.Response:
        async def body() -> AsyncIterator[bytes]:
            yield openai_chunk("first ")
            await anyio.sleep(5)
            yield OPENAI_DONE

        return httpx2.Response(200, headers={"content-type": SSE}, content=body())

    calls = _gateway(web, stall)
    base_model = pydantic_ai_bridge.resolve_pydantic_ai_model(
        "devops-coder", settings=_settings()
    ).wrapped
    model = GatewayCallModel(base_model, max_retries=1, request_timeout=0.3)

    with pytest.raises(ModelRequestTimeout) as raised:
        _agent(model, capabilities=capabilities).run_sync("go", event_stream_handler=_drain)

    assert (raised.value.setting, raised.value.timeout, len(calls)) == (
        "request_timeout",
        0.3,
        1,
    )


def test_cascade_fallback_member_stream_ends_at_request_timeout(web: WebFake) -> None:
    """A GatewayCallModel inside a FallbackModel (cascade/auto) enforces request_timeout on a stream
    that stalls after its first event (#9843)."""
    from pydantic_ai.models.fallback import FallbackModel

    from devops_cli.ai.models.gateway import GatewayCallModel

    def stall(_request: httpx2.Request) -> httpx2.Response:
        async def body() -> AsyncIterator[bytes]:
            yield openai_chunk("first ")
            await anyio.sleep(1.0)
            yield OPENAI_DONE

        return httpx2.Response(200, headers={"content-type": SSE}, content=body())

    calls = _gateway(web, stall)
    base_model = pydantic_ai_bridge.resolve_pydantic_ai_model(
        "devops-coder", settings=_settings()
    ).wrapped
    first = GatewayCallModel(base_model, max_retries=0, request_timeout=0.3)
    second = GatewayCallModel(base_model, max_retries=0, request_timeout=0.3)
    cascade = FallbackModel(first, second)

    with pytest.raises(ModelRequestTimeout) as raised:
        Agent(cascade).run_sync("go", event_stream_handler=_drain)

    assert (raised.value.setting, raised.value.timeout, len(calls)) == (
        "request_timeout",
        0.3,
        1,
    )


@pytest.mark.parametrize(
    "capabilities",
    [pytest.param([], id="lazy"), pytest.param([ClearToolResults[None]()], id="opened-early")],
)
def test_one_deadline_covers_every_send_of_a_call(capabilities: list[Any]) -> None:
    """The deadline starts once for a call. The second send answers 0.3 s after it starts, which
    a new deadline for each send would allow, but the first send took 0.4 s of the one deadline of
    0.5 s already, so the call times out."""
    from devops_cli.ai.models.gateway import GatewayCallModel

    sends: list[int] = []

    class _SlowGateway(TestModel):
        @asynccontextmanager
        async def request_stream(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
            sends.append(1)
            if len(sends) == 1:
                await anyio.sleep(0.4)
                raise ModelHTTPError(408, self.model_name, in_stream=True)
            await anyio.sleep(0.3)
            async with super().request_stream(*args, **kwargs) as stream:
                yield stream

    model = GatewayCallModel(_SlowGateway(), max_retries=1, request_timeout=0.5)

    with pytest.raises(ModelRequestTimeout) as raised:
        _agent(model, capabilities=capabilities).run_sync("go", event_stream_handler=_drain)

    # `RetryOnModelErrors` passes the remaining budget of the shared 0.5 s deadline to attempt 2.
    assert 0.0 < raised.value.timeout < 0.5
    assert len(sends) == 2


def test_one_deadline_covers_every_send_of_a_call_that_is_not_streamed() -> None:
    """A call that is not streamed keeps one deadline over all its sends. The first send fails to
    connect after 0.4 s, and the second answers 0.3 s after it starts, so the call times out."""
    from pydantic_ai.messages import ModelResponse

    from devops_cli.ai.models.gateway import GatewayCallModel

    sends: list[int] = []

    class _SlowGateway(TestModel):
        async def request(self, *args: Any, **kwargs: Any) -> ModelResponse:
            sends.append(1)
            if len(sends) == 1:
                await anyio.sleep(0.4)
                raise ModelConnectionError(self.model_name, "refused", phase="connect")
            await anyio.sleep(0.3)
            return await super().request(*args, **kwargs)

    model = GatewayCallModel(_SlowGateway(), max_retries=1, request_timeout=0.5)

    with pytest.raises(ModelRequestTimeout) as raised:
        _agent(model).run_sync("go")

    # `RetryOnModelErrors` passes the remaining budget of the shared 0.5 s deadline to attempt 2.
    assert 0.0 < raised.value.timeout < 0.5
    assert len(sends) == 2


def test_stalled_keepalive_stream_ends_at_request_timeout_and_reports_timed_out(
    web: WebFake,
) -> None:
    """Keep-alive comments do not extend `ai.request_timeout_seconds` (#6003)."""
    from devops_cli.ai.models.gateway import GatewayCallModel

    def stalled(_request: httpx2.Request) -> httpx2.Response:
        async def body() -> AsyncIterator[bytes]:
            for _ in range(10):
                yield KEEPALIVE
                await anyio.sleep(0.25)

        return httpx2.Response(200, headers={"content-type": SSE}, content=body())

    _gateway(web, stalled)
    settings = _settings(max_retries=0)
    base_model = pydantic_ai_bridge._resolve_string_model("devops-coder", settings).wrapped
    model = GatewayCallModel(base_model, max_retries=0, request_timeout=1.0)

    with pytest.raises(ModelRequestTimeout) as raised:
        Agent(model).run_sync("go", event_stream_handler=_drain)

    client_error = model_call_error(raised.value, "The call's")
    assert (raised.value.setting, raised.value.timeout, client_error.timed_out) == (
        "request_timeout",
        1.0,
        True,
    )
    assert set(model.settings or {}) == {"request_timeout", "max_retries"}


def test_gateway_call_model_settings_and_defaults_hold_only_request_timeout() -> None:
    """Only `request_timeout` remains on GatewayCallModel, AIConfig validators, and bridge (#6003)."""
    import inspect

    from devops_cli.ai.models.gateway import GatewayCallModel
    from devops_cli.config import defaults

    assert not any("FIRST_TOKEN" in name for name in dir(defaults))
    assert not any("first_token" in name for name in AIConfig.model_fields)
    assert "_check_timeout_nesting" not in AIConfig.__pydantic_decorators__.model_validators
    assert set(inspect.signature(GatewayCallModel.__init__).parameters) == {
        "self",
        "wrapped",
        "max_retries",
        "request_timeout",
        "max_tokens",
    }


def test_cascade_fallback_model_is_not_retried_by_gateway_retry_capability(web: WebFake) -> None:
    """`GatewayRetryCapability` sees only the `FallbackExceptionGroup` of an outer `FallbackModel`,
    so a cascade or auto model is not retried (#11111; #9843 notes no roadmap job uses them)."""
    from pydantic_ai.exceptions import FallbackExceptionGroup
    from pydantic_ai.models.fallback import FallbackModel

    from devops_cli.ai.models.gateway import GatewayCallModel, GatewayRetryCapability

    calls = _gateway(web, _refuse)
    base_model = pydantic_ai_bridge.resolve_pydantic_ai_model(
        "devops-coder", settings=_settings()
    ).wrapped
    first = GatewayCallModel(base_model, max_retries=2, request_timeout=1.0)
    second = GatewayCallModel(base_model, max_retries=2, request_timeout=1.0)
    cascade = FallbackModel(first, second)

    with pytest.raises(FallbackExceptionGroup) as raised:
        Agent(cascade, capabilities=[GatewayRetryCapability(max_retries=2)]).run_sync(
            "go", event_stream_handler=_drain
        )

    assert len(raised.value.exceptions) == 2
    assert len(calls) == 2

    settings = _settings()
    model = pydantic_ai_bridge.resolve_pydantic_ai_model("devops-coder", settings=settings)
    assert set(model.settings or {}) >= {"request_timeout", "max_retries"}
    assert not any("first_event" in name for name in (model.settings or {}))


def test_gateway_call_model_merges_task_max_tokens_under_wrapped_settings() -> None:
    """`GatewayCallModel` accepts `max_tokens`, sends it when unset on wrapped model, and yields
    to a Claude group's wrapped cap (#8057)."""
    from devops_cli.ai.models.gateway import GatewayCallModel
    from devops_cli.config.constants import CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS

    settings = _settings()
    base_other = pydantic_ai_bridge.resolve_pydantic_ai_model(
        "deepseek-v4.1-flash-1214", settings=settings
    ).wrapped
    base_claude = pydantic_ai_bridge.resolve_pydantic_ai_model(
        "claude-sonnet-5-5", settings=settings
    ).wrapped

    with_limit = GatewayCallModel(base_other, max_retries=1, request_timeout=5.0, max_tokens=16384)
    without_limit = GatewayCallModel(base_other, max_retries=1, request_timeout=5.0)
    claude_with_limit = GatewayCallModel(
        base_claude, max_retries=1, request_timeout=5.0, max_tokens=16384
    )

    assert (with_limit.settings or {}).get("max_tokens") == 16384
    assert (without_limit.settings or {}).get("max_tokens") is None
    assert (claude_with_limit.settings or {}).get("max_tokens") == (
        CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS
    )
