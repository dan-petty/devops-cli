"""What devops-cli tells the LLM gateway about itself on each model call (#1668).

The gateway counts every caller's calls, but every caller sends the one master key, so its
series tell callers apart only by the end-user id that a request names and by its user agent.
devops-cli names its OTel `service.name` as the end-user id, and itself as the user agent, on
its chat calls, its embedding calls and the calls of a pydantic-ai agent. The gateway is faked
at the HTTP edge.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx2
import pytest
from pydantic_ai import Agent

from devops_cli import __version__
from devops_cli.ai.client import LLMClient
from devops_cli.ai.client.factory import build_agent
from devops_cli.ai.client.network import apply_gateway_caller_headers, gateway_caller_headers
from devops_cli.ai.client.run_context import agent_run_context, build_run_id, current_run_id
from devops_cli.ai.rag.embeddings import EmbeddingsEngine
from devops_cli.config.constants import CONST_AI_GATEWAY_TRACE_HEADER
from devops_cli.config.settings import AIConfig, Settings
from devops_cli.http.entry import request_headers
from devops_cli.telemetry.repo_context import repo_scope
from tests.support.fakes.http import WebFake
from tests.support.llm_stream_fakes import OPENAI_DONE, openai_chunk, reply, serve_llm

GATEWAY_URL = "http://example.com:4000/v1"
END_USER_HEADER = "x-litellm-end-user-id"
USER_AGENT = f"devops-cli/{__version__}"


@pytest.fixture(
    params=[None, "roadmap-service", ""],
    ids=["default-service", "named-service", "empty-service"],
)
def service_name(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    """The OTel `service.name` of the process: devops-cli's own, the one a workload sets, or an
    empty value, which the client replaces with devops-cli's own (#3578)."""
    if request.param is None:
        monkeypatch.delenv("OTEL_SERVICE_NAME", raising=False)
        return "devops-cli"
    monkeypatch.setenv("OTEL_SERVICE_NAME", request.param)
    return str(request.param) or "devops-cli"


def _caller(request: httpx2.Request) -> tuple[str | None, str | None]:
    return request.headers.get("user-agent"), request.headers.get(END_USER_HEADER)


def _chat_reply(_request: httpx2.Request) -> httpx2.Response:
    return reply([openai_chunk("OK", finish_reason="stop"), OPENAI_DONE])


def test_a_gateway_chat_call_names_devops_cli_and_its_service(
    web: WebFake, service_name: str
) -> None:
    """A chat call to the gateway names devops-cli as its user agent, not the OpenAI SDK, and
    the process's service as its end user."""
    sent = serve_llm(web, _chat_reply)
    client = LLMClient(
        AIConfig(provider="gateway", gateway_url=GATEWAY_URL, model="devops-chat"),
        api_key="sk-gateway",
        cache_enabled=False,
    )

    client.chat("You are terse.", "Reply with OK.", use_cache=False)

    assert [_caller(request) for request in sent] == [(USER_AGENT, service_name)]


def test_a_chat_call_to_another_provider_names_no_end_user(web: WebFake) -> None:
    """Only the gateway reads the end-user id, so no other endpoint gets it."""
    sent = serve_llm(web, _chat_reply)
    client = LLMClient(
        AIConfig(provider="openai", api_base_url=GATEWAY_URL, model="gpt-4o"),
        api_key="sk-openai",
        cache_enabled=False,
    )

    client.chat("You are terse.", "Reply with OK.", use_cache=False)

    assert [request.headers.get(END_USER_HEADER) for request in sent] == [None]


def _embedding_reply(request: httpx2.Request) -> httpx2.Response:
    texts = json.loads(request.content)["input"]
    return httpx2.Response(
        200,
        json={
            "data": [{"index": i, "embedding": [0.5] * 4} for i in range(len(texts))],
            "usage": {"prompt_tokens": len(texts), "total_tokens": len(texts)},
        },
    )


def test_a_gateway_embedding_call_names_devops_cli_and_its_service(
    web: WebFake, service_name: str, spend_ledger: Any
) -> None:
    """An embedding call to the gateway names devops-cli as its user agent, not httpx2, and the
    process's service as its end user."""
    web.serve(_embedding_reply)
    config = AIConfig(provider="gateway", gateway_url=GATEWAY_URL, allow_private_network=True)
    config.tasks.embedding.model = "qwen3-embedding:0.6b"

    EmbeddingsEngine(config, api_key="sk-gateway", valkey_client=None).embed_texts(["chunk"])

    assert [_caller(request) for request in web.sent] == [(USER_AGENT, service_name)]


def _completion(_request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 1,
            "model": "devops-chat",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "OK"},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        },
    )


def test_a_pydantic_ai_agent_call_to_the_gateway_names_devops_cli_and_its_service(
    monkeypatch: pytest.MonkeyPatch, service_name: str, web: WebFake
) -> None:
    """A call of a pydantic-ai agent on the gateway, as refine's investigation sends, names
    devops-cli as its user agent, not pydantic-ai, and the process's service as its end user."""
    from devops_cli.ai import pydantic_ai_bridge

    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _settings: "sk-gateway")
    web.serve(_completion)
    settings = Settings()
    settings.ai.provider = "gateway"
    settings.ai.gateway_url = GATEWAY_URL
    model = pydantic_ai_bridge.resolve_pydantic_ai_model("devops-chat", settings=settings)

    Agent(model).run_sync("Reply with OK.")

    assert [_caller(request) for request in web.sent] == [(USER_AGENT, service_name)]


def test_the_request_headers_name_this_release_of_devops_cli_as_the_user_agent() -> None:
    """The user agent is the installed release, not a release named in the code."""
    assert request_headers()["User-Agent"] == USER_AGENT


_RUN_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*-[0-9]+-[0-9]+-[0-9a-f]{8}$")


def test_agent_run_context_sets_and_resets_run_id() -> None:
    """Entering `agent_run_context` populates `current_run_id()` and resetting leaves None."""
    assert current_run_id() is None
    with agent_run_context("stage", 5437, 1) as run_id:
        assert current_run_id() == run_id
        assert _RUN_ID_PATTERN.match(run_id)
        assert len(run_id) <= 64
        assert "@" not in run_id
    assert current_run_id() is None


@pytest.mark.parametrize(
    "job",
    [
        "refine@example.com",
        "stage-" + ("x" * 70) + "@example.com",
        "   ",
    ],
)
def test_build_run_id_sanitizes_job_and_caps_at_64_chars(job: str) -> None:
    """Run ids keep `<job>-<item>-<attempt>-<8 hex>`, drop `@`, and stay <= 64 characters."""
    run_id = build_run_id(job, 5437, 2)
    assert _RUN_ID_PATTERN.match(run_id)
    assert len(run_id) <= 64
    assert "@" not in run_id


def test_gateway_caller_headers_reflect_active_run_context() -> None:
    """`CONST_AI_GATEWAY_TRACE_HEADER` names `x-litellm-trace-id` and tracks active context."""
    assert CONST_AI_GATEWAY_TRACE_HEADER == "x-litellm-trace-id"
    assert CONST_AI_GATEWAY_TRACE_HEADER not in gateway_caller_headers()
    with agent_run_context("refine", 5437, 1, run_id="refine-5437-1-0123abcd"):
        assert gateway_caller_headers()[CONST_AI_GATEWAY_TRACE_HEADER] == "refine-5437-1-0123abcd"
    assert CONST_AI_GATEWAY_TRACE_HEADER not in gateway_caller_headers()


def test_llm_client_and_build_agent_send_one_trace_id_per_run_and_none_outside(
    monkeypatch: pytest.MonkeyPatch, web: WebFake, spend_ledger: Any
) -> None:
    """Both `LLMClient` and `build_agent` send one `x-litellm-trace-id` across calls of a run, a
    new id on a second run, and no trace header outside a run even when reusing the same client."""
    from devops_cli.ai import pydantic_ai_bridge

    del spend_ledger
    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _settings: "sk-gateway")
    web.serve(
        lambda request: (
            _chat_reply(request)
            if json.loads(request.content or b"{}").get("stream")
            else _completion(request)
        )
    )
    client = LLMClient(
        AIConfig(provider="gateway", gateway_url=GATEWAY_URL, model="devops-chat"),
        api_key="sk-gateway",
        cache_enabled=False,
    )
    settings = Settings()
    settings.ai.provider = "gateway"
    settings.ai.gateway_url = GATEWAY_URL

    # Outside any run: neither stack sends x-litellm-trace-id
    client.chat("You are terse.", "Reply with OK.", use_cache=False)
    build_agent("devops-chat", settings=settings, name="test_agent").run_sync("Reply with OK.")

    # Inside run 1: both stacks share run 1's trace id
    with agent_run_context("stage", 5437, 1) as run_one:
        client.chat("You are terse.", "Reply with OK.", use_cache=False)
        build_agent("devops-chat", settings=settings, name="test_agent").run_sync("Reply with OK.")

    # Outside after run 1: reused LLMClient sends no stale trace header
    client.chat("You are terse.", "Reply with OK.", use_cache=False)

    # Inside run 2: both stacks share a distinct run 2 trace id
    with agent_run_context("stage", 5437, 2) as run_two:
        client.chat("You are terse.", "Reply with OK.", use_cache=False)
        build_agent("devops-chat", settings=settings, name="test_agent").run_sync("Reply with OK.")

    chat_requests = [req for req in web.sent if req.url.path.endswith("/chat/completions")]
    assert [req.headers.get(CONST_AI_GATEWAY_TRACE_HEADER) for req in chat_requests] == [
        None,
        None,
        run_one,
        run_one,
        None,
        run_two,
        run_two,
    ]
    assert run_one != run_two


def test_gateway_caller_headers_reflect_active_repo_scope() -> None:
    """`gateway_caller_headers` carries `x-litellm-spend-logs-metadata` with lowercase `repo`
    only inside an active valid `repo_scope`, and `apply_gateway_caller_headers` clears stale
    metadata outside a scope (#4578)."""
    header = "x-litellm-spend-logs-metadata"
    assert header not in gateway_caller_headers()

    with repo_scope("Dan-Petty/DevOps-CLI"):
        headers = gateway_caller_headers()
        assert json.loads(headers[header]) == {"repo": "dan-petty/devops-cli"}

    with repo_scope(None):
        assert header not in gateway_caller_headers()
    with repo_scope("not-a-repo"):
        assert header not in gateway_caller_headers()

    assert header not in gateway_caller_headers()

    stale_request = httpx2.Request("POST", GATEWAY_URL, headers={header: '{"repo": "old/repo"}'})
    apply_gateway_caller_headers(stale_request)
    assert header not in stale_request.headers


def test_llm_client_and_build_agent_send_repo_metadata_header(
    monkeypatch: pytest.MonkeyPatch, web: WebFake, spend_ledger: Any
) -> None:
    """Both `LLMClient` and `build_agent` send `x-litellm-spend-logs-metadata` matching the active
    `repo_scope` and omit it outside any scope (#4578)."""
    from devops_cli.ai import pydantic_ai_bridge

    del spend_ledger
    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _settings: "sk-gateway")
    web.serve(
        lambda request: (
            _chat_reply(request)
            if json.loads(request.content or b"{}").get("stream")
            else _completion(request)
        )
    )
    client = LLMClient(
        AIConfig(provider="gateway", gateway_url=GATEWAY_URL, model="devops-chat"),
        api_key="sk-gateway",
        cache_enabled=False,
    )
    settings = Settings()
    settings.ai.provider = "gateway"
    settings.ai.gateway_url = GATEWAY_URL

    client.chat("You are terse.", "Reply with OK.", use_cache=False)
    build_agent("devops-chat", settings=settings, name="test_agent").run_sync("Reply with OK.")

    with repo_scope("Dan-Petty/DevOps-CLI"):
        client.chat("You are terse.", "Reply with OK.", use_cache=False)
        build_agent("devops-chat", settings=settings, name="test_agent").run_sync("Reply with OK.")

    client.chat("You are terse.", "Reply with OK.", use_cache=False)

    chat_requests = [req for req in web.sent if req.url.path.endswith("/chat/completions")]
    metadata_values = [req.headers.get("x-litellm-spend-logs-metadata") for req in chat_requests]
    assert [json.loads(v) if v is not None else None for v in metadata_values] == [
        None,
        None,
        {"repo": "dan-petty/devops-cli"},
        {"repo": "dan-petty/devops-cli"},
        None,
    ]
