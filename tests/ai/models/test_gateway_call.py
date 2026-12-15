"""A model call to the LLM gateway has one retry layer, the gateway, and one deadline (#5965).

The client sends a call again only when the call did not reach the gateway, or when a streamed
reply failed before its first event, at most `ai.max_retries` + 1 times. A fake gateway answers
each call at httpx2's transport interface, so the real pydantic-ai OpenAI model and the OpenAI SDK
read each reply, and no socket is opened.
"""

from __future__ import annotations

from collections.abc import AsyncIterable, AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import anyio
import httpx2
import pytest
from pydantic import ValidationError
from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import (
    ModelConnectionError,
    ModelHTTPError,
    ModelRequestTimeout,
)
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.compaction import ClearToolResults

from devops_cli.ai import pydantic_ai_bridge
from devops_cli.config.settings import AIConfig, Settings
from devops_cli.roadmap.agent_run import model_call_error
from tests.support.fakes.http import WebFake
from tests.support.llm_stream_fakes import OPENAI_DONE, SSE, openai_chunk, sse_data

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


def _stream_run(settings: Settings) -> str:
    """The output of one streamed agent run on the gateway's `devops-coder` group."""
    model = pydantic_ai_bridge.resolve_pydantic_ai_model("devops-coder", settings=settings)
    return Agent(model).run_sync("go", event_stream_handler=_drain).output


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


@pytest.mark.parametrize("status", [503, 401])
def test_a_status_of_the_gateway_is_not_sent_again(web: WebFake, status: int) -> None:
    """The gateway retried a call already when it answers a status, so the client and its SDK
    send the call one time."""
    calls = _gateway(
        web, lambda _r: httpx2.Response(status, json={"error": {"message": "no deployment"}})
    )

    with pytest.raises(ModelHTTPError) as raised:
        _stream_run(_settings(max_retries=3))

    assert (raised.value.status_code, len(calls)) == (status, 1)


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
        Agent(model, capabilities=capabilities).run_sync("go", event_stream_handler=_drain)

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
        Agent(model, capabilities=capabilities).run_sync("go", event_stream_handler=_drain)

    assert (raised.value.timeout, len(sends)) == (0.5, 2)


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
        Agent(model).run_sync("go")

    assert (raised.value.timeout, len(sends)) == (0.5, 2)


def test_stalled_keepalive_stream_ends_at_first_token_timeout_and_reports_timed_out(
    web: WebFake,
) -> None:
    """Keep-alive comments do not extend the wait for the first content event (#6000)."""
    from devops_cli.ai.models.gateway import GatewayCallModel

    pings: list[int] = []

    def stalled(_request: httpx2.Request) -> httpx2.Response:
        async def body() -> AsyncIterator[bytes]:
            for _ in range(5):
                pings.append(1)
                yield KEEPALIVE
                await anyio.sleep(0.4)

        return httpx2.Response(200, headers={"content-type": SSE}, content=body())

    _gateway(web, stalled)
    settings = _settings(max_retries=0)
    base_model = pydantic_ai_bridge._resolve_string_model("devops-coder", settings).wrapped
    model = GatewayCallModel(
        base_model, max_retries=0, request_timeout=5.0, first_token_timeout=0.2
    )

    with pytest.raises(ModelRequestTimeout) as raised:
        Agent(model).run_sync("go", event_stream_handler=_drain)

    client_error = model_call_error(raised.value, "The call's")
    assert (raised.value.setting, raised.value.timeout, len(pings), client_error.timed_out) == (
        "first_event_timeout",
        0.2,
        1,
        True,
    )


def test_stalled_first_send_closes_stream_and_resends_once(web: WebFake) -> None:
    """When `max_retries` is 1, a stalled first send closes its stream and resends once."""
    from devops_cli.ai.models.gateway import GatewayCallModel

    closed: list[bool] = []

    def stalled(_request: httpx2.Request) -> httpx2.Response:
        async def body() -> AsyncIterator[bytes]:
            try:
                for _ in range(10):
                    yield KEEPALIVE
                    await anyio.sleep(0.05)
            finally:
                closed.append(True)

        return httpx2.Response(200, headers={"content-type": SSE}, content=body())

    calls = _gateway(web, stalled, lambda _r: _reply())
    settings = _settings(max_retries=1)
    base_model = pydantic_ai_bridge._resolve_string_model("devops-coder", settings).wrapped
    model = GatewayCallModel(
        base_model, max_retries=1, request_timeout=5.0, first_token_timeout=0.15
    )

    output = Agent(model).run_sync("go", event_stream_handler=_drain).output

    assert (output, len(calls), closed) == (REPLY, 2, [True])


def test_role_only_chunk_then_keepalive_stall_resends_on_first_token_timeout(
    web: WebFake,
) -> None:
    """A role-only chunk does not emit content, so keep-alives after it still trigger resend."""
    from devops_cli.ai.models.gateway import GatewayCallModel

    role_chunk = sse_data(
        {"choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}}]}
    )

    def role_stall(_request: httpx2.Request) -> httpx2.Response:
        async def body() -> AsyncIterator[bytes]:
            yield role_chunk
            for _ in range(10):
                yield KEEPALIVE
                await anyio.sleep(0.05)

        return httpx2.Response(200, headers={"content-type": SSE}, content=body())

    calls = _gateway(web, role_stall, lambda _r: _reply())
    settings = _settings(max_retries=1)
    base_model = pydantic_ai_bridge._resolve_string_model("devops-coder", settings).wrapped
    model = GatewayCallModel(
        base_model, max_retries=1, request_timeout=5.0, first_token_timeout=0.15
    )

    output = Agent(model).run_sync("go", event_stream_handler=_drain).output

    assert (output, len(calls)) == (REPLY, 2)


def test_slow_stream_after_first_content_event_does_not_hit_first_token_timeout(
    web: WebFake,
) -> None:
    """Once the first content event arrives, pauses longer than the deadline still finish."""
    from devops_cli.ai.models.gateway import GatewayCallModel

    def slow_tail(_request: httpx2.Request) -> httpx2.Response:
        async def body() -> AsyncIterator[bytes]:
            yield openai_chunk("first ")
            await anyio.sleep(0.3)
            yield openai_chunk("second")
            yield openai_chunk(finish_reason="stop")
            yield OPENAI_DONE

        return httpx2.Response(200, headers={"content-type": SSE}, content=body())

    calls = _gateway(web, slow_tail)
    settings = _settings(max_retries=1)
    base_model = pydantic_ai_bridge._resolve_string_model("devops-coder", settings).wrapped
    model = GatewayCallModel(
        base_model, max_retries=1, request_timeout=5.0, first_token_timeout=0.15
    )

    output = Agent(model).run_sync("go", event_stream_handler=_drain).output

    assert (output, len(calls)) == ("first second", 1)


def test_gateway_first_token_timeout_setting_default_bridge_and_nesting() -> None:
    """Default `ai.first_token_timeout_seconds` is 60, wired to model settings, and nested."""
    settings = _settings()
    model = pydantic_ai_bridge.resolve_pydantic_ai_model("devops-coder", settings=settings)

    assert (model.settings or {}).get("first_event_timeout") == (
        settings.ai.first_token_timeout_seconds
    )

    with pytest.raises(ValidationError, match=r"ai\.first_token_timeout_seconds") as exc_info:
        AIConfig(first_token_timeout_seconds=120, request_timeout_seconds=90)
    assert "ai.request_timeout_seconds" in str(exc_info.value)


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
