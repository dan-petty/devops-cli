"""Security-focused tests for AI client endpoint handling."""

from __future__ import annotations

import json

import httpx2
import pytest

from devops_cli.ai.client import AIClientError, LLMClient
from devops_cli.config.settings import AIConfig
from devops_cli.exceptions.security import SSRFBlockedError
from devops_cli.http.egress import EgressLevel
from devops_cli.models.ai import ChatMessage
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.dns import DnsFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.llm_stream_fakes import OPENAI_DONE, openai_chunk, reply, serve_llm
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

pytestmark = pytest.mark.usefixtures("clock")


def test_connection_error_hides_ollama_url() -> None:
    client = LLMClient(AIConfig(provider="ollama", ollama_urls=["http://10.1.2.3:11434"]))

    err = client._connection_error(RuntimeError("boom"))

    assert "10.1.2.3" not in str(err)
    assert "Cannot connect to Ollama" in str(err)


def test_private_api_base_is_rejected_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", raising=False)
    client = LLMClient(AIConfig(provider="openai", api_base_url="http://10.0.0.10:9000"))

    with pytest.raises(SSRFBlockedError, match="loopback egress level refuses"):
        client._create_http_client().get("http://10.0.0.10:9000")


def test_a_cloud_metadata_api_base_is_refused_even_when_private_hosts_are_allowed() -> None:
    """Verify allow_private_network never opens the cloud metadata service to the client."""
    client = LLMClient(
        AIConfig(
            provider="openai", api_base_url="http://169.254.169.254/v1", allow_private_network=True
        )
    )

    with pytest.raises(SSRFBlockedError, match="cloud metadata"):
        client._create_http_client().get("http://169.254.169.254/v1")


def test_private_api_base_is_allowed_only_by_the_clients_own_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify a private API base needs `allow_private_network` on the config the client is given.

    DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK reaches a client only through the settings it sets, so a
    config built without the flag is refused even while the variable is exported.
    """
    monkeypatch.setenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", "true")
    without_flag = LLMClient(AIConfig(provider="openai", api_base_url="http://10.0.0.10:9000"))
    with_flag = LLMClient(
        AIConfig(
            provider="openai", api_base_url="http://10.0.0.10:9000", allow_private_network=True
        )
    )

    with pytest.raises(SSRFBlockedError, match="loopback egress level refuses"):
        without_flag._create_http_client().get("http://10.0.0.10:9000")
    assert with_flag._egress_level() == EgressLevel.PRIVATE


def test_configured_loopback_endpoints_need_no_env_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify every provider's configured loopback endpoint passes, as one policy decides."""
    monkeypatch.delenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", raising=False)
    ollama = LLMClient(AIConfig(provider="ollama", ollama_urls=["http://localhost:11434"]))
    openai = LLMClient(AIConfig(provider="openai", api_base_url="http://127.0.0.1:8000/v1"))
    gateway = LLMClient(AIConfig(provider="gateway", gateway_url="http://localhost:4000/v1"))

    assert (
        ollama._validate_base_url(ollama._config.get_ollama_urls[0], purpose="Ollama"),
        openai._api_base(),
        gateway._api_base(),
    ) == ("http://localhost:11434", "http://127.0.0.1:8000/v1", "http://localhost:4000/v1")


# ── Ollama thinking capability probing ─────────────────────────────────────────


def test_ollama_omits_thinking_when_undeclared(web: WebFake) -> None:
    """When supports_reasoning is undeclared, think parameter is omitted from request."""
    import httpx2

    client = LLMClient(AIConfig(provider="ollama", ollama_urls=["http://localhost:11434"]))

    def answer(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={"message": {"role": "assistant", "content": "OK"}})

    sent = serve_llm(web, answer)

    reply = client._ollama_messages("sys", [ChatMessage(role="user", content="user")])
    assert reply == "OK"
    chat_requests = [r for r in sent if r.url.path == "/api/chat"]
    assert len(chat_requests) == 1
    assert "think" not in json.loads(chat_requests[0].content)


def test_ollama_sends_thinking_when_declared(web: WebFake) -> None:
    """When supports_reasoning is declared, think is sent as True, or omitted when enable_thinking=False."""
    import httpx2

    client = LLMClient(
        AIConfig(provider="ollama", ollama_urls=["http://localhost:11434"], supports_reasoning=True)
    )

    def answer(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={"message": {"role": "assistant", "content": "OK"}})

    sent = serve_llm(web, answer)

    reply1 = client._ollama_messages(
        "sys", [ChatMessage(role="user", content="user")], enable_thinking=True
    )
    reply2 = client._ollama_messages(
        "sys", [ChatMessage(role="user", content="user")], enable_thinking=False
    )
    assert (reply1, reply2) == ("OK", "OK")
    chat_requests = [r for r in sent if r.url.path == "/api/chat"]
    assert len(chat_requests) == 2
    assert (
        json.loads(chat_requests[0].content).get("think"),
        "think" in json.loads(chat_requests[1].content),
    ) == (True, False)


def test_ollama_non_thinking_400_raises_ai_client_error(
    web: WebFake,
) -> None:
    """A 400 unrelated to thinking is surfaced as AIClientError, not retried."""
    import httpx2

    client = LLMClient(AIConfig(provider="ollama", ollama_urls=["http://localhost:11434"]))

    serve_llm(web, lambda request: httpx2.Response(400, json={"error": "model not found"}))

    with pytest.raises(AIClientError, match="HTTP 400"):
        client._ollama_messages("sys", [ChatMessage(role="user", content="user")])


def test_get_ollama_urls_parsing() -> None:
    from devops_cli.ai.models.ollama import normalize_ollama_base_url
    from devops_cli.exceptions import InvalidURLError

    cfg1 = AIConfig(ollama_urls=["http://172.16.0.1:11434", "http://172.16.0.2:11434/"])
    assert cfg1.get_ollama_urls == ["http://172.16.0.1:11434", "http://172.16.0.2:11434"]

    cfg2 = AIConfig(ollama_urls=["http://10.0.0.1:11434/", "http://10.0.0.2:11434"])
    assert cfg2.get_ollama_urls == ["http://10.0.0.1:11434", "http://10.0.0.2:11434"]

    cfg_upper = AIConfig(ollama_urls=["HTTP://example.com:11434"])
    assert cfg_upper.get_ollama_urls == ["http://example.com:11434"]

    from pydantic import ValidationError

    with pytest.raises(ValidationError) as raised:
        AIConfig(ollama_urls=["example.com:11434"])
    assert len(raised.value.errors()) > 0

    with pytest.raises(InvalidURLError) as raised:
        normalize_ollama_base_url("example.com:11434")
    assert raised.value.error_code == "INVALID_URL"


def test_ollama_multiserver_failover(monkeypatch: pytest.MonkeyPatch, web: WebFake) -> None:
    import httpx2

    cfg = AIConfig(
        provider="ollama",
        ollama_urls=["http://localhost:11434", "http://localhost:11435"],
        max_retries=0,
    )
    client = LLMClient(cfg)

    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.port == 11434:
            raise httpx2.ConnectError("Connection refused", request=request)
        return httpx2.Response(
            200, json={"message": {"role": "assistant", "content": "Hello from server 2"}}
        )

    sent = serve_llm(web, answer)
    monkeypatch.setattr(LLMClient, "_load_and_increment_rr_index", classmethod(lambda cls, n: 0))

    reply = client._ollama_messages("sys", [ChatMessage(role="user", content="hi")])
    assert reply == "Hello from server 2"
    assert [str(request.url) for request in sent] == [
        "http://localhost:11434/api/chat",
        "http://localhost:11435/api/chat",
    ]


# Copies of `devops_cli.ai.client.network`'s round-robin and slot state that the client once
# kept. A copy of the index was taken once, at class creation, and never followed the module's.
_LEGACY_OLLAMA_RR_STATE = (
    "_global_ollama_url_index",
    "_global_ollama_url_lock",
    "_ollama_active_lock",
    "_ollama_semaphores",
    "_ollama_sem_lock",
    "_active_ollama_requests",
)


def test_llmclient_has_no_legacy_ollama_rr_state(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify the client keeps no copy of the module's round-robin state and orders by it."""
    client = LLMClient(
        AIConfig(
            provider="ollama", ollama_urls=["http://example.com:11434", "http://example.com:11435"]
        )
    )
    monkeypatch.setattr(LLMClient, "_load_and_increment_rr_index", classmethod(lambda cls, n: 1))

    order = [url for _index, url in client._get_ollama_urls_loop()]

    assert (
        [name for name in _LEGACY_OLLAMA_RR_STATE if hasattr(LLMClient, name)],
        [name for name in ("_ollama_url_index", "_ollama_url_lock") if name in vars(client)],
        order,
    ) == ([], [], ["http://example.com:11435", "http://example.com:11434"])


def test_preload_models(web: WebFake) -> None:
    cfg = AIConfig(
        provider="ollama",
        model="gemma4:26b",
        ollama_urls=["http://localhost:11434", "http://localhost:11435"],
    )
    client = LLMClient(cfg)
    web.respond("POST", "http://localhost:11434/api/generate", 200, {"status": "success"})
    web.respond("POST", "http://localhost:11435/api/generate", 200, {"status": "success"})

    results = client.preload_models()

    assert results == {"http://localhost:11434": True, "http://localhost:11435": True}
    assert sorted(web.requested) == [
        "http://localhost:11434/api/generate",
        "http://localhost:11435/api/generate",
    ]


def test_preload_models_non_blocking(web: WebFake) -> None:
    import threading

    cfg = AIConfig(
        provider="ollama",
        model="gemma4:26b",
        ollama_urls=["http://localhost:11434"],
    )
    client = LLMClient(cfg)
    completed_event = threading.Event()
    callback_results: dict[str, bool] = {}

    web.respond("POST", "http://localhost:11434/api/generate", 200, {"status": "success"})

    def on_done(res: dict[str, bool]) -> None:
        callback_results.update(res)
        completed_event.set()

    client.preload_models(blocking=False, on_complete=on_done)
    assert completed_event.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    assert callback_results == {"http://localhost:11434": True}


def test_the_prewarm_thread_keeps_the_trace_of_its_caller(
    web: WebFake, otlp: FakeCollector
) -> None:
    """A span that the non-blocking prewarm opens on its thread is a child of the span that
    started the prewarm, not a new trace root (#8504)."""
    import threading

    from devops_cli.telemetry import trace_span

    client = LLMClient(
        AIConfig(provider="ollama", model="gemma4:26b", ollama_urls=["http://localhost:11434"])
    )
    completed = threading.Event()
    web.respond("POST", "http://localhost:11434/api/generate", 200, {"status": "success"})

    def on_done(_results: dict[str, bool]) -> None:
        with trace_span("prewarm.done"):
            pass
        completed.set()

    with trace_span("prewarm.caller"):
        client.preload_models(blocking=False, on_complete=on_done)
        assert completed.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    spans = {span.name: span for span in otlp.spans}
    caller, done = spans["prewarm.caller"], spans["prewarm.done"]
    assert (done.parent_span_id, done.trace_id) == (caller.span_id, caller.trace_id)


def test_llm_response_processing_time(web: WebFake) -> None:
    cfg = AIConfig(provider="ollama", ollama_urls=["http://localhost:11434"])
    client = LLMClient(cfg)

    serve_llm(
        web,
        lambda request: httpx2.Response(
            200,
            json={
                "message": {"role": "assistant", "content": "Done"},
                "prompt_eval_duration": 4_000_000_000,
                "eval_duration": 6_000_000_000,
                "total_duration": 60_000_000_000,
            },
        ),
    )
    res = client.chat("sys", "user")
    assert isinstance(res, str)
    assert res == "Done"
    assert res.processing_seconds == 10.0


def test_ollama_max_parallel_concurrency_slots(clock: ClockFake, web: WebFake) -> None:
    import threading

    # The pool models independent callers: a worker must not inherit the context of the test.
    from concurrent.futures import ThreadPoolExecutor  # noqa: TID251

    cfg = AIConfig(
        provider="ollama",
        ollama_urls=["http://localhost:11434"],
        ollama_max_parallel=2,
    )
    client = LLMClient(cfg)
    concurrent_active = 0
    max_observed_concurrent = 0
    lock = threading.Lock()

    def answer(request: httpx2.Request) -> httpx2.Response:
        nonlocal concurrent_active, max_observed_concurrent
        with lock:
            concurrent_active += 1
            max_observed_concurrent = max(max_observed_concurrent, concurrent_active)
        clock.sleep(0.05)
        with lock:
            concurrent_active -= 1
        return httpx2.Response(
            200, json={"message": {"role": "assistant", "content": "Parallel reply"}}
        )

    serve_llm(web, answer)

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(client.chat, "sys", f"user {i}") for i in range(5)]
        results = [f.result() for f in futures]

    assert len(results) == 5
    assert all(r == "Parallel reply" for r in results)
    assert max_observed_concurrent <= 2


def test_ollama_error_message_masks_secrets(web: WebFake) -> None:
    client = LLMClient(AIConfig(provider="ollama", ollama_urls=["http://localhost:11434"]))

    serve_llm(
        web,
        lambda request: httpx2.Response(
            500,
            text="Internal error with token=ghp_secret123456789012345678901234567890 and key=sk-ant-secret12345678901234567890",
        ),
    )

    with pytest.raises(AIClientError) as exc_info:
        client._try_single_ollama_request(
            "http://localhost:11434", "http://localhost:11434", "sys", [], False, 1
        )

    err_msg = str(exc_info.value)
    assert "ghp_secret" not in err_msg
    assert "sk-ant-secret" not in err_msg
    assert "<masked-github-token>" in err_msg


def test_ollama_stream_error_message_masks_secrets(web: WebFake) -> None:
    client = LLMClient(AIConfig(provider="ollama", ollama_urls=["http://localhost:11434"]))
    web.answer(
        "http://localhost:11434/api/chat",
        502,
        body="Gateway error containing token=ghp_secret987654321098765432109876543210",
    )

    with pytest.raises(AIClientError) as exc_info:
        list(
            client._try_single_ollama_stream(
                "http://localhost:11434", "http://localhost:11434", "sys", [], False, 1
            )
        )

    err_msg = str(exc_info.value)
    assert "ghp_secret" not in err_msg
    assert "<masked-github-token>" in err_msg


def test_a_client_given_a_transport_sends_its_requests_through_it(dns: DnsFake) -> None:
    """Verify `transport=` is the way a caller hands the client its own transport.

    This test builds the transport by hand on purpose: the `transport=` parameter is the thing under test.
    """
    dns.answer_every_name()
    seen: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(str(request.url))
        return reply([openai_chunk("OK", finish_reason="stop"), OPENAI_DONE])

    client = LLMClient(
        AIConfig(provider="openai", api_base_url="https://api.openai.com/v1", model="gpt-4o"),
        api_key="sk-test",
        transport=httpx2.MockTransport(handler),
        cache_enabled=False,
    )

    answer = client.chat("sys", "hi", use_cache=False)

    assert (str(answer), seen) == ("OK", ["https://api.openai.com/v1/chat/completions"])
