"""Unit tests for the native Pydantic AI Retries subsystem."""

from __future__ import annotations

from unittest.mock import MagicMock

import httpx2
import pytest
from pydantic_ai.retries import wait_retry_after
from tenacity import RetryCallState

from devops_cli.ai.retries import (
    create_retry_config,
    is_retryable_status_code,
)
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake


class TestPydanticAIRetriesSubsystem:
    """Validate native Pydantic AI retries integration and transports."""

    def test_is_retryable_status_code(self) -> None:
        """Test predicate identifying transient HTTP error codes including 524 Cloudflare timeouts."""
        statuses = (
            408,
            429,
            500,
            502,
            503,
            504,
            520,
            524,
            529,
            200,
            400,
            401,
            403,
            404,
        )
        results = tuple(is_retryable_status_code(code) for code in statuses)
        expected = (
            True,
            True,
            True,
            True,
            True,
            True,
            True,
            True,
            True,
            False,
            False,
            False,
            False,
            False,
        )
        assert results == expected

    def test_create_retry_config_defaults(self) -> None:
        """Verify default RetryConfig creation with exponential backoff and wait_retry_after."""
        config = create_retry_config(max_attempts=4)
        assert "stop" in config
        assert "wait" in config
        assert "retry" in config
        assert config.get("reraise") is True

    def test_wait_retry_after_numeric_header(self) -> None:
        """Verify wait_retry_after parses integer seconds from Retry-After header."""
        wait_fn = wait_retry_after(max_wait=60.0)
        req = httpx2.Request("POST", "https://api.openai.com/v1/chat/completions")
        resp = httpx2.Response(429, headers={"retry-after": "12"}, request=req)
        exc = httpx2.HTTPStatusError("Rate limited", request=req, response=resp)

        mock_state = MagicMock(spec=RetryCallState)
        mock_outcome = MagicMock()
        mock_outcome.exception.return_value = exc
        mock_state.outcome = mock_outcome

        wait_seconds = wait_fn(mock_state)
        assert wait_seconds == 12.0

    def test_wait_retry_after_http_date_header(self) -> None:
        """Verify wait_retry_after parses HTTP date string and caps at max_wait."""
        wait_fn = wait_retry_after(max_wait=45.0)
        req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
        resp = httpx2.Response(
            429,
            headers={"retry-after": "Fri, 31 Dec 2030 23:59:59 GMT"},
            request=req,
        )
        exc = httpx2.HTTPStatusError("Rate limited", request=req, response=resp)

        mock_state = MagicMock(spec=RetryCallState)
        mock_outcome = MagicMock()
        mock_outcome.exception.return_value = exc
        mock_state.outcome = mock_outcome

        wait_seconds = wait_fn(mock_state)
        assert wait_seconds == 45.0

    def test_wait_retry_after_fallback_strategy(self) -> None:
        """Verify wait_retry_after uses fallback strategy when header is absent."""
        fallback = MagicMock(return_value=2.5)
        wait_fn = wait_retry_after(fallback_strategy=fallback)

        req = httpx2.Request("POST", "https://api.ollama.com/api/generate")
        resp = httpx2.Response(500, headers={}, request=req)
        exc = httpx2.HTTPStatusError("Server error", request=req, response=resp)

        mock_state = MagicMock(spec=RetryCallState)
        mock_outcome = MagicMock()
        mock_outcome.exception.return_value = exc
        mock_state.outcome = mock_outcome

        wait_seconds = wait_fn(mock_state)
        assert wait_seconds == 2.5
        fallback.assert_called_once_with(mock_state)

    def test_httpx2_tenacity_transport_sync_retry(self, clock: ClockFake, web: WebFake) -> None:
        """Verify sync HTTPX2TenacityTransport retries and recovers on transient 503."""
        answers = [
            httpx2.Response(503),
            httpx2.Response(200, json={"result": "recovered"}),
        ]
        web.serve(lambda request: answers.pop(0))
        with http_client(EgressLevel.PUBLIC, retries=3) as client:
            resp = client.get("https://example.com/ai")
            attempts = len(web.sent)
            assert (resp.status_code, resp.json(), attempts, clock.waits) == (
                200,
                {"result": "recovered"},
                2,
                [1.0],
            )

    def test_httpx2_tenacity_transport_retries_on_http_524(
        self, clock: ClockFake, web: WebFake
    ) -> None:
        """Verify sync HTTPX2TenacityTransport retries and recovers on Cloudflare HTTP 524 gateway timeout."""
        html_error = "<!DOCTYPE html><html><head><title>524: A timeout occurred</title></head><body>error</body></html>"
        answers = [
            httpx2.Response(524, text=html_error),
            httpx2.Response(524, text=html_error),
            httpx2.Response(200, json={"status": "recovered"}),
        ]
        web.serve(lambda request: answers.pop(0))
        with http_client(EgressLevel.PUBLIC, retries=4) as client:
            resp = client.post("https://example.com/v1/chat/completions", json={"prompt": "hi"})
            attempts = len(web.sent)
            assert (resp.status_code, resp.json(), attempts, clock.waits) == (
                200,
                {"status": "recovered"},
                3,
                [1.0, 2.0],
            )

    def test_request_limited_json_rejects_4xx_and_5xx_responses(self, web: WebFake) -> None:
        """Verify request_limited_json raises for 4xx and 5xx replies and never parses them."""
        from devops_cli.ai.client.network import request_limited_json

        bodies = {
            524: "<!DOCTYPE html><html><title>524: A timeout occurred</title></html>",
            500: '{"error": "internal"}',
            404: '{"error": "not found"}',
        }
        web.serve(
            lambda request: httpx2.Response(
                int(request.url.path.strip("/")),
                text=bodies[int(request.url.path.strip("/"))],
            )
        )
        raised: list[tuple[int, str]] = []
        with http_client(EgressLevel.PUBLIC) as client:
            for status in bodies:
                with pytest.raises(httpx2.HTTPStatusError) as exc_info:
                    request_limited_json(client, "POST", f"https://example.com/{status}")
                raised.append((exc_info.value.response.status_code, exc_info.value.response.text))

        assert raised == list(bodies.items())

    @pytest.mark.asyncio
    async def test_httpx2_async_retry_transport(self, clock: ClockFake, web: WebFake) -> None:
        """Verify async client with retries retries and recovers on transient connect failure."""
        from devops_cli.http.entry import async_http_client

        answers: list[Exception | httpx2.Response] = [
            httpx2.ConnectError("Connection reset by peer"),
            httpx2.Response(200, json={"result": "recovered_async"}),
        ]

        def responder(request: httpx2.Request) -> httpx2.Response:
            item = answers.pop(0)
            if isinstance(item, Exception):
                item.request = request
                raise item
            return item

        web.serve(responder)
        async with async_http_client(EgressLevel.PUBLIC, retries=3) as client:
            resp = await client.get("https://example.com/ai-async")
            attempts = len(web.sent)
            assert (resp.status_code, resp.json(), attempts, clock.waits) == (
                200,
                {"result": "recovered_async"},
                2,
                [1.0],
            )

    def test_provider_uses_async_retry_transport_and_github_session_does_not(
        self,
    ) -> None:
        """Verify create_pydantic_ai_provider installs async retry transport and GitHub session does not."""
        from pydantic_ai.retries import AsyncHTTPX2TenacityTransport

        from devops_cli.ai.providers import create_pydantic_ai_provider
        from devops_cli.github.session_transport import session_client

        provider = create_pydantic_ai_provider(
            "openai", api_key="sk-test", base_url="https://api.openai.com/v1"
        )
        assert isinstance(provider._client._client._transport, AsyncHTTPX2TenacityTransport)

        github_client = session_client()
        assert not isinstance(github_client._transport, AsyncHTTPX2TenacityTransport)

    def test_the_client_of_a_gateway_chat_group_has_no_retry_transport(self) -> None:
        """Verify the HTTP client of a gateway chat group retries nothing: the gateway owns the
        retries, and `GatewayCallModel` sends a call again before it reaches the gateway (#5965)."""
        from devops_cli.ai.providers import create_pydantic_ai_provider

        chat = create_pydantic_ai_provider(
            "openai",
            api_key="sk-test",
            base_url="https://example.com/v1",
            gateway_caller=True,
        )
        jev = create_pydantic_ai_provider(
            "system-one",
            api_key="sk-test",
            base_url="https://example.com/v1",
            gateway_caller=True,
        )

        assert (
            type(chat._client._client._transport).__name__,
            type(jev.client._transport).__name__,
        ) == ("AsyncHTTPTransport", "AsyncHTTPX2TenacityTransport")

    def test_create_retry_config_should_retry_http_status_error(self) -> None:
        """Verify should_retry inspects HTTP status errors."""
        from unittest.mock import MagicMock

        from tenacity import RetryCallState

        from devops_cli.ai.retries import create_retry_config

        config = create_retry_config(retry_statuses=(503,))
        retry_fn = config["retry"]
        req = httpx2.Request("GET", "https://example.com")
        status_err = httpx2.HTTPStatusError(
            "503", request=req, response=httpx2.Response(503, request=req)
        )
        mock_state = MagicMock(spec=RetryCallState)
        mock_outcome = MagicMock()
        mock_outcome.exception.return_value = status_err
        mock_state.outcome = mock_outcome
        assert retry_fn(mock_state)

    def test_validate_retryable_status_raises_only_on_retryable_codes(self) -> None:
        """`validate_retryable_status` raises `HTTPStatusError` for 503/429/408 and ignores 400/409/200 (#8520)."""
        from devops_cli.ai.retries import validate_retryable_status

        req = httpx2.Request("POST", "https://example.com/v1/chat/completions")
        for status in (408, 429, 503):
            with pytest.raises(httpx2.HTTPStatusError) as http_exc:
                validate_retryable_status(httpx2.Response(status, request=req))
            assert http_exc.value.response.status_code == status
        for status in (200, 400, 409):
            validate_retryable_status(httpx2.Response(status, request=req))

    def test_async_http_client_pool_keys_on_validate_response(self) -> None:
        """Pooled `async_http_client` separates clients with different `validate_response` callables (#8520)."""
        from devops_cli.ai.retries import validate_retryable_status
        from devops_cli.http.entry import async_http_client

        plain = async_http_client(EgressLevel.PUBLIC, key="pool-validator-check", retries=3)
        validated = async_http_client(
            EgressLevel.PUBLIC,
            key="pool-validator-check",
            retries=3,
            validate_response=validate_retryable_status,
        )
        same_validated = async_http_client(
            EgressLevel.PUBLIC,
            key="pool-validator-check",
            retries=3,
            validate_response=validate_retryable_status,
        )
        assert (plain is not validated, validated is same_validated) == (True, True)

    async def test_system_one_provider_has_no_status_validator_and_retries_jev_codes(
        self, clock: ClockFake, web: WebFake
    ) -> None:
        """System One keeps `jev_retry_transport` (429/529) without `validate_retryable_status` (#8520)."""
        from devops_cli.ai.providers import create_pydantic_ai_provider
        from devops_cli.ai.retries import validate_retryable_status

        provider = create_pydantic_ai_provider(
            "system-one",
            api_key="sk-test",
            base_url="https://example.com/v1",
            gateway_caller=False,
        )
        assert provider.client._transport.validate_response is not validate_retryable_status

        # Verify 503 does not retry, while 429 retries with jev backoff.
        calls_503 = 0

        def responder_503(req: httpx2.Request) -> httpx2.Response:
            nonlocal calls_503
            calls_503 += 1
            return httpx2.Response(503, request=req)

        web.serve(responder_503)
        clock.waits.clear()
        async with provider.client as client:
            resp_503 = await client.post("https://example.com/v1/decisions", json={"x": 1})
            assert (resp_503.status_code, calls_503) == (503, 1)

            calls_429 = 0

            def responder_429(req: httpx2.Request) -> httpx2.Response:
                nonlocal calls_429
                calls_429 += 1
                if calls_429 == 1:
                    return httpx2.Response(429, request=req)
                return httpx2.Response(200, json={"ok": True}, request=req)

            web.servers.clear()
            web.serve(responder_429)
            resp = await client.post("https://example.com/v1/decisions", json={"x": 1})
        assert (resp.status_code, calls_429, clock.waits) == (200, 2, [0.5])

    def test_transport_retry_stop_uses_default_ai_connect_timeout(self, clock: ClockFake) -> None:
        """`_TransportRetryStop` defaults per-attempt connect cap to `DEFAULT_AI_CONNECT_TIMEOUT_SECONDS` (#8520)."""
        from devops_cli.ai.retries import _TransportRetryStop
        from devops_cli.config.defaults import DEFAULT_AI_CONNECT_TIMEOUT_SECONDS

        stopper = _TransportRetryStop(max_attempts=3)
        req = httpx2.Request(
            "POST",
            "https://example.com/v1/messages",
            extensions={"timeout": {"read": DEFAULT_AI_CONNECT_TIMEOUT_SECONDS * 2}},
        )
        state = MagicMock(spec=RetryCallState)
        state.attempt_number = 1
        state.args = (req,)
        state.outcome = MagicMock()
        state.outcome.exception.return_value = httpx2.ConnectTimeout("timeout", request=req)

        assert not stopper(state)
        clock.sleep(DEFAULT_AI_CONNECT_TIMEOUT_SECONDS - 0.1)
        under = stopper(state)
        clock.sleep(0.2)
        over = stopper(state)
        assert (under, over) == (False, True)

    @pytest.mark.parametrize(
        ("provider_name", "model_spec", "ok_response"),
        [
            (
                "openai",
                "openai:gpt-4o",
                lambda req: httpx2.Response(
                    200,
                    json={
                        "id": "resp_1",
                        "object": "response",
                        "created_at": 0,
                        "model": "gpt-4o",
                        "status": "completed",
                        "output": [
                            {
                                "type": "message",
                                "id": "msg_1",
                                "role": "assistant",
                                "status": "completed",
                                "content": [
                                    {
                                        "type": "output_text",
                                        "text": "ok",
                                        "annotations": [],
                                    }
                                ],
                            }
                        ],
                    },
                    request=req,
                ),
            ),
            (
                "anthropic",
                "anthropic:claude-sonnet-4-6",
                lambda req: httpx2.Response(
                    200,
                    headers={"content-type": "text/event-stream"},
                    content=(
                        b'event: message_start\ndata: {"type": "message_start", "message": {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-4-6", "content": [], "stop_reason": null, "stop_sequence": null, "usage": {"input_tokens": 1, "output_tokens": 0}}}\n\n'
                        b'event: content_block_start\ndata: {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}\n\n'
                        b'event: content_block_delta\ndata: {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "ok"}}\n\n'
                        b'event: content_block_stop\ndata: {"type": "content_block_stop", "index": 0}\n\n'
                        b'event: message_delta\ndata: {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": null}, "usage": {"output_tokens": 1}}\n\n'
                        b'event: message_stop\ndata: {"type": "message_stop"}\n\n'
                    ),
                    request=req,
                ),
            ),
        ],
    )
    def test_direct_remote_model_uses_one_retry_layer_and_no_sdk_retries(
        self,
        provider_name: str,
        model_spec: str,
        ok_response: object,
        clock: ClockFake,
        web: WebFake,
        keyring_store: object,
    ) -> None:
        """Direct inferred models send 3x on connect fail, retry 503->200 once, and fail 409 in 1 send (#8520)."""
        from pydantic_ai import Agent
        from pydantic_ai.exceptions import ModelConnectionError, ModelHTTPError

        from devops_cli.ai.pydantic_ai_bridge import resolve_pydantic_ai_model
        from devops_cli.config.settings import Settings

        keyring_store.set_password("devops-cli", "ai_api_key", "sk-test")  # type: ignore[attr-defined]

        settings = Settings()
        settings.ai.provider = provider_name
        settings.ai.model = model_spec
        settings.ai.api_base_url = "https://example.com/v1"

        model = resolve_pydantic_ai_model(model_spec, settings=settings)
        assert (model.settings or {}).get("max_retries") == 0

        # 1. Connect failure: 3 total sends (not 9).
        def refuse(req: httpx2.Request) -> httpx2.Response:
            raise httpx2.ConnectError("Connection refused", request=req)

        web.serve(refuse)
        with pytest.raises(ModelConnectionError) as connect_exc:
            Agent(model).run_sync("go")
        assert connect_exc.value.phase == "connect"
        connect_sends = len(web.sent)
        connect_waits = list(clock.waits)

        # 2. 503 then 200: 2 sends, 1 transport wait.
        web.sent.clear()
        web.servers.clear()
        clock.waits.clear()
        calls_503 = 0

        def retry_503(req: httpx2.Request) -> httpx2.Response:
            nonlocal calls_503
            calls_503 += 1
            if calls_503 == 1:
                return httpx2.Response(503, json={"error": {"message": "overloaded"}}, request=req)
            return ok_response(req)  # type: ignore[operator]

        web.serve(retry_503)
        res = Agent(model).run_sync("go")
        sends_503 = len(web.sent)
        waits_503 = list(clock.waits)

        # 3. 409 Conflict: 1 send, raises ModelHTTPError(status_code=409).
        web.sent.clear()
        web.servers.clear()
        clock.waits.clear()
        web.serve(
            lambda req: httpx2.Response(409, json={"error": {"message": "conflict"}}, request=req)
        )
        with pytest.raises(ModelHTTPError) as exc_409:
            Agent(model).run_sync("go")

        assert (
            connect_sends,
            connect_waits,
            res.output,
            sends_503,
            waits_503,
            exc_409.value.status_code,
            len(web.sent),
            clock.waits,
        ) == (3, [1.0, 2.0], "ok", 2, [1.0], 409, 1, [])
