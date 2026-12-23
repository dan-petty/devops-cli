"""Unit tests for the native Pydantic AI provider factory and the bridge model resolution."""

from __future__ import annotations

import asyncio
from typing import Any, get_args

import httpx2
import pytest
from openai.types.shared import ReasoningEffort
from pydantic import BaseModel, Field

from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.providers import create_pydantic_ai_provider
from devops_cli.ai.spend.ledger import SpendLedger
from devops_cli.ai.thinking_stream import (
    ThinkingStreamProcessor,
    extract_think_blocks,
    strip_think_blocks,
)
from devops_cli.config.constants import CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS, CONST_AI_JEV_MODEL
from devops_cli.config.settings import Settings
from devops_cli.exceptions import SSRFBlockedError
from tests.support.fakes.http import WebFake
from tests.support.llm_stream_fakes import serve_llm


class TestPydanticAIProviders:
    """Test suite for native Pydantic AI providers subsystem."""

    @pytest.mark.usefixtures("web")
    def test_create_pydantic_ai_provider_factory(self) -> None:
        """Test unified create_pydantic_ai_provider factory."""
        from pydantic_ai.providers.anthropic import AnthropicProvider as NativeAnthropicProvider
        from pydantic_ai.providers.ollama import OllamaProvider as NativeOllamaProvider
        from pydantic_ai.providers.openai import OpenAIProvider as NativeOpenAIProvider

        ollama_p = create_pydantic_ai_provider("ollama", base_url="http://localhost:11434")
        assert isinstance(ollama_p, NativeOllamaProvider)
        assert ollama_p.base_url == "http://localhost:11434"

        openai_p = create_pydantic_ai_provider(
            "openai", api_key="sk-test-key", base_url="https://api.openai.com/v1"
        )
        assert isinstance(openai_p, NativeOpenAIProvider)
        assert str(openai_p.base_url).rstrip("/") == "https://api.openai.com/v1"

        anthropic_p = create_pydantic_ai_provider("anthropic", api_key="sk-ant-test")
        assert isinstance(anthropic_p, NativeAnthropicProvider)


class TestThinkingStreamWithDynamicTags:
    """Test thinking stream parser with dynamic model thinking tags."""

    def test_strip_and_extract_custom_tags(self) -> None:
        """Verify strip_think_blocks and extract_think_blocks handle custom thinking tags."""
        anthropic_text = "<thinking>Analyzing architecture</thinking>Here is the plan."
        assert strip_think_blocks(anthropic_text, thinking_tags=("<thinking>", "</thinking>")) == (
            "Here is the plan."
        )

        thinks, clean = extract_think_blocks(
            anthropic_text, thinking_tags=("<thinking>", "</thinking>")
        )
        assert thinks == ["Analyzing architecture"]
        assert clean == "Here is the plan."

    def test_thinking_stream_processor_with_anthropic_tags(self) -> None:
        """Verify ThinkingStreamProcessor state machine with Anthropic thinking tags."""
        chunks_thought: list[str] = []
        chunks_content: list[str] = []

        processor = ThinkingStreamProcessor(
            show_thinking=True,
            thinking_tags=("<thinking>", "</thinking>"),
            on_think_chunk=lambda c: chunks_thought.append(c),
            on_content_chunk=lambda c: chunks_content.append(c),
        )

        stream = ["Hello ", "<thinking>", "deliberating ", "carefully", "</thinking>", " World!"]
        for chunk in stream:
            processor.feed(chunk)
        processor.flush()

        assert "".join(chunks_thought) == "deliberating carefully"
        assert "".join(chunks_content) == "Hello  World!"


class TestBridgeModelResolutionWithProviders:
    """Test resolve_pydantic_ai_model with native providers and profiles."""

    def test_resolve_model_with_configured_settings(self) -> None:
        """Verify resolve_pydantic_ai_model uses provider factory and credentials."""
        from devops_cli.ai.pydantic_ai_bridge import resolve_pydantic_ai_model

        settings = Settings()
        settings.ai.provider = "ollama"
        settings.ai.model = "qwen2.5-coder:7b"
        settings.ai.ollama_urls = ["http://localhost:11434"]

        model = resolve_pydantic_ai_model("ollama:qwen2.5-coder:7b", settings=settings)
        assert model is not None
        assert model.model_name == "qwen2.5-coder:7b"


_EXAMPLE_BASE = "https://example.com/v1"
_EXAMPLE_GATEWAY = "http://example.com:4000/v1"
_EXAMPLE_OLLAMA = "http://example.com:11434"


@pytest.fixture
def remote_bridge(monkeypatch: pytest.MonkeyPatch, web: WebFake) -> Any:
    """The bridge with the AI key fixed, so nothing reads a keyring.

    The example.com endpoints resolve to a public address, as they do outside tests.
    """
    from devops_cli.ai import pydantic_ai_bridge

    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _settings: "sk-test")
    return pydantic_ai_bridge


def _remote_settings(provider: str, **ai_fields: Any) -> Settings:
    settings = Settings()
    settings.ai.provider = provider
    for field, value in ai_fields.items():
        setattr(settings.ai, field, value)
    return settings


@pytest.mark.parametrize(
    ("provider", "model", "ai_fields", "expected"),
    [
        ("openai", "gpt-4o", {"api_base_url": _EXAMPLE_BASE}, ("gpt-4o", f"{_EXAMPLE_BASE}/")),
        (
            "claude",
            "claude-sonnet-4-5",
            {"api_base_url": "https://example.com"},
            ("claude-sonnet-4-5", "https://example.com"),
        ),
        ("copilot", "gpt-4o", {}, ("gpt-4o", "https://api.githubcopilot.com")),
        (
            "gateway",
            "devops-review",
            {"gateway_url": _EXAMPLE_GATEWAY},
            ("devops-review", f"{_EXAMPLE_GATEWAY}/"),
        ),
        (
            "gateway",
            "qwen3.8:27b",
            {"gateway_url": _EXAMPLE_GATEWAY},
            ("qwen3.8:27b", f"{_EXAMPLE_GATEWAY}/"),
        ),
        (
            "openai",
            "litellm:devops-coder",
            {"api_base_url": _EXAMPLE_BASE, "gateway_url": _EXAMPLE_GATEWAY},
            ("devops-coder", f"{_EXAMPLE_GATEWAY}/"),
        ),
        (
            "gateway",
            "mistral:7b",
            {"gateway_url": _EXAMPLE_GATEWAY},
            ("mistral:7b", f"{_EXAMPLE_GATEWAY}/"),
        ),
        (
            "gateway",
            "openai:gpt-4o",
            {"gateway_url": _EXAMPLE_GATEWAY},
            ("openai:gpt-4o", f"{_EXAMPLE_GATEWAY}/"),
        ),
        (
            "ollama",
            "litellm:devops-coder",
            {"gateway_url": _EXAMPLE_GATEWAY},
            ("devops-coder", f"{_EXAMPLE_GATEWAY}/"),
        ),
    ],
    ids=[
        "openai-bare",
        "claude-bare",
        "copilot-bare",
        "gateway-bare",
        "gateway-route-with-tag",
        "litellm",
        "gateway-route-named-like-a-provider",
        "gateway-route-with-a-provider-prefix",
        "ollama-litellm",
    ],
)
def test_remote_model_is_sent_to_its_configured_endpoint(
    remote_bridge: Any, provider: str, model: str, ai_fields: dict[str, Any], expected: Any
) -> None:
    """Verify a remote model resolves to a model pointed at the endpoint its settings name."""
    resolved = remote_bridge.resolve_pydantic_ai_model(
        model, settings=_remote_settings(provider, **ai_fields)
    )

    assert (resolved.model_name, str(resolved.base_url)) == expected


@pytest.mark.parametrize(
    ("model", "ai_fields"),
    [
        ("openai:gpt-4o", {"api_base_url": "http://169.254.169.254/v1"}),
        ("litellm:devops-coder", {"gateway_url": "http://169.254.169.254/v1"}),
    ],
)
def test_remote_model_on_a_metadata_address_is_refused_at_the_connect(
    remote_bridge: Any, web: WebFake, model: str, ai_fields: dict[str, Any]
) -> None:
    """Verify a request to a cloud metadata endpoint, whatever setting names it, is never dialled.

    The model builds, and its provider's client refuses the address at the connect. openai does
    not retry the refusal, so it comes out of the first request.
    """
    resolved = remote_bridge.resolve_pydantic_ai_model(
        model, settings=_remote_settings("openai", **ai_fields)
    )

    with pytest.raises(SSRFBlockedError) as raised:
        asyncio.run(resolved.client.with_options(max_retries=0).models.list())
    assert raised.value.error_code == "SSRF_BLOCKED"
    assert web.sent == []


def test_schemeless_url_refused_on_assignment() -> None:
    """Verify a schemeless URL is refused on assignment to ai.api_base_url."""
    from pydantic import ValidationError

    settings = Settings()
    with pytest.raises(ValidationError) as caught:
        settings.ai.api_base_url = "localhost:8000/v1"

    assert "api_base_url" in str(caught.value)


_PRIVATE_BASE = "http://192.0.2.10:4000/v1"


def _reaches(client: Any) -> bool:
    """Whether the client of a model's provider can send a request to the private base URL.

    The egress check refuses the address with SSRFBlockedError before it sends anything.
    """
    try:
        asyncio.run(client.with_options(max_retries=0).models.list())
    except SSRFBlockedError:
        return False
    return True


@pytest.mark.parametrize(
    ("provider", "model", "setting"),
    [
        ("openai", "gpt-4o", "api_base_url"),
        ("gateway", "devops-review", "gateway_url"),
        ("openai", "litellm:devops-coder", "gateway_url"),
    ],
)
def test_remote_model_on_a_private_host_dials_it_only_with_the_opt_in(
    remote_bridge: Any, web: WebFake, provider: str, model: str, setting: str
) -> None:
    """Verify a remote model's client dials a private host only once private hosts are allowed.

    The client of the model's provider dials at the configured level, as the LLM client's does:
    loopback without `ai.allow_private_network`, private with it. The connect checks the address,
    so pydantic-ai is not handed a client that reaches what `LLMClient` refuses.
    """
    web.respond("GET", f"{_PRIVATE_BASE}/models", 200, {"object": "list", "data": []})
    reached = [
        _reaches(
            remote_bridge.resolve_pydantic_ai_model(
                model,
                settings=_remote_settings(
                    provider, allow_private_network=flag, **{setting: _PRIVATE_BASE}
                ),
            ).client
        )
        for flag in (False, True)
    ]

    assert reached == [False, True]


def test_provider_factory_dials_a_private_base_url_only_when_told(web: WebFake) -> None:
    """Verify the provider factory's client takes loopback, and a private host only with the opt-in."""
    refused = create_pydantic_ai_provider("openai", base_url=_PRIVATE_BASE, api_key="sk-test")
    allowed = create_pydantic_ai_provider(
        "openai", base_url=_PRIVATE_BASE, api_key="sk-test", allow_private_network=True
    )

    web.respond("GET", f"{_PRIVATE_BASE}/models", 200, {"object": "list", "data": []})

    assert (_reaches(refused.client), _reaches(allowed.client), str(allowed.base_url)) == (
        False,
        True,
        f"{_PRIVATE_BASE}/",
    )


def test_remote_model_on_loopback_needs_no_opt_in(
    remote_bridge: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify the default gateway on loopback resolves with private hosts not allowed."""
    monkeypatch.delenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", raising=False)

    resolved = remote_bridge.resolve_pydantic_ai_model(
        "devops-review",
        settings=_remote_settings(
            "gateway",
            gateway_url="http://localhost:4000/v1",
            allow_private_network=False,
        ),
    )

    assert (resolved.model_name, str(resolved.base_url)) == (
        "devops-review",
        "http://localhost:4000/v1/",
    )


@pytest.mark.parametrize(("provider", "model"), [("mock", "gpt-4o"), ("custom", "qwen3.8:27b")])
def test_remote_model_pydantic_ai_cannot_infer_raises(
    remote_bridge: Any, provider: str, model: str
) -> None:
    """Verify a model pydantic-ai cannot build raises naming ai.provider, ai.model and why.

    Neither provider maps to a pydantic-ai prefix, so pydantic-ai is left the bare name: it
    refuses `gpt-4o` as an unknown model, with its hint "Did you mean 'openai-chat:gpt-4o'?",
    and `qwen3.8:27b` as naming an unknown provider.
    """
    from devops_cli.exceptions import ConfigurationError

    with pytest.raises(ConfigurationError) as caught:
        remote_bridge.resolve_pydantic_ai_model(
            model, settings=_remote_settings(provider, api_base_url=_EXAMPLE_BASE)
        )

    assert (
        caught.value.details["key"],
        str(caught.value).startswith(
            f"ai.model {model!r} cannot be resolved for ai.provider {provider!r}: Unknown "
        ),
    ) == ("ai.model", True)


def test_remote_model_whose_provider_package_is_missing_raises(
    remote_bridge: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify a provider prefix whose optional package is not installed raises naming ai.model.

    pydantic-ai raises a bare ImportError ("Please install the `mistral` package ..."), which
    would otherwise escape as an untyped error.
    """
    import sys

    from devops_cli.exceptions import ConfigurationError

    monkeypatch.setitem(sys.modules, "pydantic_ai.providers.mistral", None)
    with pytest.raises(ConfigurationError) as caught:
        remote_bridge.resolve_pydantic_ai_model(
            "mistral:large", settings=_remote_settings("openai", api_base_url=_EXAMPLE_BASE)
        )

    assert caught.value.details["key"] == "ai.model"
    assert str(caught.value).startswith(
        "ai.model 'mistral:large' cannot be resolved for ai.provider 'openai': "
    )
    assert isinstance(caught.value.__cause__, ImportError)


def _cascade_settings(provider: str) -> Settings:
    return _remote_settings(
        provider,
        model="qwen3.8:27b",
        gateway_url=_EXAMPLE_GATEWAY,
        ollama_urls=[_EXAMPLE_OLLAMA],
    )


@pytest.mark.parametrize("provider", ["ollama", "gateway", "openai"])
def test_cascade_reaches_each_gateway_and_then_ollama(remote_bridge: Any, provider: str) -> None:
    """Verify `cascade` is LiteLLM's default chat route, then `ai.model` on Ollama.

    Its members are the bare names `litellm` and `ollama`, which name a path rather
    than a model, so none of them is sent to a gateway as a model of that name.
    """
    cascade = remote_bridge.resolve_pydantic_ai_model(
        "cascade", settings=_cascade_settings(provider)
    )

    from devops_cli.config import constants

    assert (
        [(m.system, m.model_name, str(m.base_url)) for m in cascade.models],
        constants.CONST_AI_GATEWAY_PROVIDERS,
        constants.CONST_AI_CASCADE_PROVIDERS,
        constants.CONST_AI_GATEWAY_URL_SETTINGS,
        getattr(constants, "CONST_AI_GATEWAY_PROVIDER_PORTKEY", None),
    ) == (
        [
            ("openai", "devops-chat", f"{_EXAMPLE_GATEWAY}/"),
            ("ollama", "qwen3.8:27b", f"{_EXAMPLE_OLLAMA}/v1/"),
        ],
        ("litellm",),
        ("litellm", "ollama"),
        {"litellm": "gateway_url"},
        None,
    )


def test_ollama_model_waits_the_configured_timeout(
    remote_bridge: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify an Ollama model is built with `ai.timeout` as its request timeout."""
    from devops_cli.ai.models import ollama as ollama_models

    built: list[dict[str, Any]] = []
    monkeypatch.setattr(
        ollama_models,
        "create_ollama_model",
        lambda model_name, **kwargs: built.append({"model": model_name, **kwargs}),
    )
    settings = _remote_settings("ollama", ollama_urls=["http://example.com:11434"], timeout=12.0)

    remote_bridge.resolve_pydantic_ai_model("ollama:qwen3:8b", settings=settings)

    assert [(call["model"], call["urls"], call["timeout"]) for call in built] == [
        ("ollama:qwen3:8b", ["http://example.com:11434"], 12.0)
    ]


def _planner_request(
    remote_bridge: Any,
    web: WebFake,
    model: str,
    prompt: str | list[Any] = "go",
    **ai_fields: Any,
) -> dict[str, Any]:
    """The request body that an agent with a tool output (the shape of the stage planner) sends
    to the gateway for `model` and the user prompt `prompt`, as the web fake recorded it."""
    import json

    from pydantic import BaseModel
    from pydantic_ai import Agent

    class Proposal(BaseModel):
        summary: str

    web.respond(
        "POST",
        f"{_EXAMPLE_GATEWAY}/chat/completions",
        200,
        {
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 1,
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "final_result",
                                    "arguments": json.dumps({"summary": "ok"}),
                                },
                            }
                        ],
                    },
                }
            ],
            "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
        },
    )
    resolved = remote_bridge.resolve_pydantic_ai_model(
        model, settings=_remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY, **ai_fields)
    )

    result = Agent(resolved, output_type=Proposal).run_sync(prompt)

    assert result.output.summary == "ok"
    (request,) = [call for call in web.recorded if call.url.endswith("/chat/completions")]
    body: dict[str, Any] = json.loads(request.body)
    return body


def _planner_tool_choice(remote_bridge: Any, web: WebFake, model: str) -> Any:
    return _planner_request(remote_bridge, web, model)["tool_choice"]


@pytest.mark.parametrize(
    "model", ["claude-sonnet-5-5", "anthropic/claude-sonnet-5-6", "claude-haiku-5-5"]
)
def test_a_claude_group_is_sent_tool_choice_auto_for_a_tool_output(
    remote_bridge: Any, web: WebFake, model: str
) -> None:
    """Verify an agent with a tool output sends `auto` to a Claude group of the gateway, which
    refuses `required` with a 400 that the gateway fallback then hides (#4205)."""
    assert _planner_tool_choice(remote_bridge, web, model) == "auto"


@pytest.mark.parametrize("model", ["devops-chat", "deepseek-v4.1-flash-1214"])
def test_a_model_that_is_not_a_claude_group_keeps_the_default_tool_choice(
    remote_bridge: Any, web: WebFake, model: str
) -> None:
    """Verify the default profile stays for a model that is not a Claude group: the agent
    still forces the tool output with `required` (#4205)."""
    assert _planner_tool_choice(remote_bridge, web, model) == "required"


def test_a_claude_group_profile_allows_no_forced_tool_choice(remote_bridge: Any) -> None:
    """Verify the profile of a Claude group says that it supports no forced tool choice, and the
    profile of another model says that it does (#4205)."""
    settings = _remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY)

    claude = remote_bridge.resolve_pydantic_ai_model("claude-sonnet-5-5", settings=settings)
    other = remote_bridge.resolve_pydantic_ai_model("devops-chat", settings=settings)

    assert (
        claude.profile.get("supports_forced_tool_choice", True),
        other.profile.get("supports_forced_tool_choice", True),
    ) == (False, True)


@pytest.mark.parametrize(
    "model",
    [
        "claude-sonnet-5-5",
        "anthropic/claude-sonnet-5-5",
        "litellm:claude-sonnet-5-5",
        "anthropic/claude-sonnet-5-6",
    ],
)
def test_each_accepted_name_of_a_claude_group_gets_the_claude_profile(
    remote_bridge: Any, model: str
) -> None:
    """Verify the alias, a provider-prefixed name and a gateway-prefixed name of one Claude group
    get the same profile and the same request settings (#7910)."""
    resolved = remote_bridge.resolve_pydantic_ai_model(
        model, settings=_remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY)
    )
    settings = resolved.settings or {}

    assert (
        resolved.profile.get("supports_forced_tool_choice"),
        settings.get("max_tokens"),
        settings.get("parallel_tool_calls"),
    ) == (False, CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS, False)


def test_the_alias_and_a_provider_prefixed_name_of_a_claude_group_agree(remote_bridge: Any) -> None:
    """Verify the alias and the provider-prefixed name of one Claude model resolve to the same
    profile and the same request settings (#7910)."""
    settings = _remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY)

    alias = remote_bridge.resolve_pydantic_ai_model("claude-sonnet-5-5", settings=settings)
    prefixed = remote_bridge.resolve_pydantic_ai_model(
        "anthropic/claude-sonnet-5-5", settings=settings
    )

    assert (
        alias.profile.get("supports_forced_tool_choice"),
        (alias.settings or {}).get("max_tokens"),
        (alias.settings or {}).get("parallel_tool_calls"),
    ) == (
        prefixed.profile.get("supports_forced_tool_choice"),
        (prefixed.settings or {}).get("max_tokens"),
        (prefixed.settings or {}).get("parallel_tool_calls"),
    )


def test_a_provider_prefixed_claude_name_is_sent_tool_choice_auto(
    remote_bridge: Any, web: WebFake
) -> None:
    """Verify an agent with a tool output sends `auto` for a provider-prefixed name of a Claude
    group, and the gateway still gets the full route (#7910)."""
    body = _planner_request(remote_bridge, web, "anthropic/claude-sonnet-5-5")

    assert (body.get("tool_choice"), body.get("model")) == ("auto", "anthropic/claude-sonnet-5-5")


def test_a_gateway_route_that_is_not_a_claude_group_keeps_the_profile_of_its_provider(
    remote_bridge: Any,
) -> None:
    """Verify a gateway route that is not a Claude group keeps `supports_forced_tool_choice` at
    its default true and holds no `max_tokens` setting (#7910)."""
    resolved = remote_bridge.resolve_pydantic_ai_model(
        "openai/gpt-4o", settings=_remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY)
    )

    assert resolved.profile.get("supports_forced_tool_choice", True) is True
    assert "max_tokens" not in (resolved.settings or {})


def test_request_output_limit_and_gateway_task_max_tokens(remote_bridge: Any, web: WebFake) -> None:
    """`request_output_limit` reports the Claude cap or the task `max_tokens`, and gateway
    resolution applies `ai.tasks.stage.max_tokens` when configured (#8057)."""
    settings = _remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY)
    stage_unset = settings.ai.for_task("stage")
    assert remote_bridge.request_output_limit("claude-sonnet-5-5", stage_unset) == (
        CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS
    )
    assert remote_bridge.request_output_limit("deepseek-v4.1-flash-1214", stage_unset) is None

    settings.ai.tasks.stage.max_tokens = 16384
    stage_set = settings.ai.for_task("stage")
    assert remote_bridge.request_output_limit("deepseek-v4.1-flash-1214", stage_set) == 16384
    assert remote_bridge.request_output_limit("claude-sonnet-5-5", stage_set) == (
        CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS
    )

    task_settings = settings.model_copy(update={"ai": stage_set})
    body = _planner_request(remote_bridge, web, "deepseek-v4.1-flash-1214")
    assert "max_tokens" not in body

    resolved = remote_bridge.resolve_pydantic_ai_model(
        "deepseek-v4.1-flash-1214", settings=task_settings
    )
    assert (resolved.settings or {}).get("max_tokens") == 16384


def test_a_claude_name_under_a_direct_provider_takes_no_gateway_settings(
    remote_bridge: Any,
) -> None:
    """Verify the Claude request profile stays on the gateway path: a direct Anthropic model takes
    no cache break and no request settings of a Claude group (#7910)."""
    from devops_cli.ai.models.claude_group import takes_cache_breaks

    resolved = remote_bridge.resolve_pydantic_ai_model(
        "anthropic:claude-sonnet-5-5", settings=_remote_settings("anthropic")
    )
    settings = resolved.settings or {}

    assert takes_cache_breaks(resolved) is False
    assert ("max_tokens" in settings, "parallel_tool_calls" in settings) == (False, False)


@pytest.mark.parametrize(
    ("model", "marks"),
    [
        ("claude-sonnet-5-5", [{"type": "ephemeral"}, None]),
        ("deepseek-v4.1-flash-1214", [None, None]),
    ],
)
def test_only_a_claude_group_sends_a_cache_break_of_the_prompt_as_cache_control(
    remote_bridge: Any, web: WebFake, model: str, marks: list[Any]
) -> None:
    """Verify a Claude group gets `cache_control` on the part before a `CachePoint`, so a later
    request that repeats the part reads it from the cache, and another model gets the same parts
    with no mark (#7922)."""
    from pydantic_ai.messages import CachePoint

    body = _planner_request(remote_bridge, web, model, ["stable", CachePoint(), "rest"])

    content = body["messages"][-1]["content"]
    assert (
        [part["text"] for part in content],
        [part.get("cache_control") for part in content],
    ) == (["stable", "rest"], marks)


@pytest.mark.parametrize(
    ("model", "takes"), [("claude-sonnet-5-5", True), ("deepseek-v4.1-flash-1214", False)]
)
def test_only_the_model_of_a_claude_group_takes_a_cache_break(
    remote_bridge: Any, model: str, takes: bool
) -> None:
    """Verify the stage job asks for a cache break through the retry wrapper of a gateway call
    (#7922)."""
    from devops_cli.ai.models.claude_group import takes_cache_breaks

    resolved = remote_bridge.resolve_pydantic_ai_model(
        model, settings=_remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY)
    )

    assert takes_cache_breaks(resolved) is takes


@pytest.mark.parametrize(
    ("ai_fields", "sent"), [({"reasoning_effort": "high"}, "high"), ({}, None)]
)
def test_a_claude_group_is_sent_the_reasoning_effort_of_its_task(
    remote_bridge: Any, web: WebFake, ai_fields: dict[str, str], sent: str | None
) -> None:
    """Verify a Claude group gets the reasoning effort that the config of the task sets, and none
    when the config sets none, so the model then takes its own default (#7974)."""
    body = _planner_request(remote_bridge, web, "claude-sonnet-5-5", **ai_fields)

    assert body.get("reasoning_effort") == sent


_TASK_EFFORT_MODEL = "deepseek-v4.1-flash-1214"


class _Proposal(StructuredReply):
    """The reply of a structured call, as the gateway answers one."""

    summary: str


def _task_effort_settings(task_effort: str | None, global_effort: str | None = None) -> Settings:
    """The settings of the roadmap jobs: provider `gateway`, the route of the jobs, and the task
    `refine` with `task_effort`, over `global_effort`."""
    settings = _remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY, model=_TASK_EFFORT_MODEL)
    settings.ai.reasoning_effort = global_effort
    settings.ai.tasks.refine.model = _TASK_EFFORT_MODEL
    settings.ai.tasks.refine.reasoning_effort = task_effort
    return settings


def _serve_proposal(web: WebFake) -> None:
    """Make the gateway of the web fake answer each chat request with a valid `_Proposal`."""
    web.respond(
        "POST",
        f"{_EXAMPLE_GATEWAY}/chat/completions",
        200,
        {
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 1,
            "model": _TASK_EFFORT_MODEL,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": '{"summary": "ok"}'},
                }
            ],
            "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
        },
    )


def _chat_bodies(web: WebFake) -> list[dict[str, Any]]:
    """The bodies of the chat requests that the web fake recorded."""
    import json

    return [
        json.loads(request.body)
        for request in web.recorded
        if request.url.endswith("/chat/completions")
    ]


def _task_effort_bodies(settings: Settings, web: WebFake) -> list[dict[str, Any]]:
    """The request bodies that a `chat_structured` call and a `build_agent` run of the task
    `refine` send to the gateway, as the web fake recorded them (#9214)."""
    from pydantic_ai import NativeOutput

    from devops_cli.ai.client import LLMClient
    from devops_cli.ai.client.factory import build_agent

    _serve_proposal(web)
    structured = LLMClient(settings.ai.for_task("refine"), api_key="sk").chat_structured(
        "sys", "go", _Proposal, use_cache=False
    )
    agent_reply = build_agent(
        task="refine", settings=settings, output_type=NativeOutput(_Proposal), name="test_agent"
    ).run_sync("go")

    assert (structured.summary, agent_reply.output.summary) == ("ok", "ok")
    return _chat_bodies(web)


@pytest.mark.parametrize(
    ("task_effort", "sent"), [("low", "low"), (None, "no key")], ids=["task-effort", "no-effort"]
)
def test_a_task_reasoning_effort_reaches_a_structured_call_and_an_agent_run(
    remote_bridge: Any,
    web: WebFake,
    spend_ledger: SpendLedger,
    task_effort: str | None,
    sent: str,
) -> None:
    """Verify a structured call and an agent run of the task `refine` send the reasoning effort of
    the task to a gateway chat model, and no field when neither the task nor `ai` sets one, so the
    model then takes its own default (#9214)."""
    bodies = _task_effort_bodies(_task_effort_settings(task_effort), web)

    assert [body.get("reasoning_effort", "no key") for body in bodies] == [sent, sent]


def test_a_task_reasoning_effort_wins_over_the_global_effort(
    remote_bridge: Any, web: WebFake, spend_ledger: SpendLedger
) -> None:
    """Verify a gateway chat model sends the effort of the task over `ai.reasoning_effort`, so a
    value under `ai.tasks.refine` reaches a call of `refine` (#9214)."""
    bodies = _task_effort_bodies(_task_effort_settings("low", global_effort="high"), web)

    assert [body.get("reasoning_effort") for body in bodies] == ["low", "low"]


@pytest.mark.parametrize(
    ("efforts", "sent"),
    [
        ((None, "low"), ["no key", "low"]),
        (("low", None), ["low", "no key"]),
        (("low", "high"), ["low", "high"]),
        (("low", "low"), ["low"]),
    ],
    ids=["none-then-low", "low-then-none", "low-then-high", "same-effort"],
)
def test_a_cached_structured_reply_answers_only_a_call_at_the_same_reasoning_effort(
    remote_bridge: Any,
    web: WebFake,
    spend_ledger: SpendLedger,
    efforts: tuple[str | None, str | None],
    sent: list[str],
) -> None:
    """Verify the reply cache keys a structured call of a gateway chat model on the reasoning
    effort that its request sends: a call at another effort sends its own request, and a call at
    the same effort takes the cached reply (#9214)."""
    from devops_cli.ai.client import LLMClient

    _serve_proposal(web)
    for effort in efforts:
        config = _task_effort_settings(effort).ai.for_task("refine")
        LLMClient(config, api_key="sk").chat_structured("sys", "go", _Proposal)

    assert [body.get("reasoning_effort", "no key") for body in _chat_bodies(web)] == sent


class _Verdict(BaseModel):
    """The answer of a decision model to one Noul question."""

    is_bug: float = Field(ge=0, le=1, description="Is this a software defect?")


def _decision_task_settings(task_effort: str | None) -> Settings:
    """The settings of `_task_effort_settings`, with the decision model on the task `refine`."""
    settings = _task_effort_settings(task_effort)
    settings.ai.tasks.refine.model = CONST_AI_JEV_MODEL
    return settings


def test_a_decision_model_of_the_gateway_gets_no_task_reasoning_effort(
    remote_bridge: Any, web: WebFake, spend_ledger: SpendLedger
) -> None:
    """Verify a decision model of the gateway gets no reasoning effort, also when its task sets
    one: an agent run sends none on the Decisions route, and a call at `high` takes the cached
    reply of the same call with no effort, because the two requests are the same (#9214)."""
    import json

    from devops_cli.ai.client import LLMClient
    from devops_cli.ai.client.factory import build_agent

    def gateway(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/systemone"):
            answer = {"is_bug": {"type": "noul", "noul": 0.96, "confidence": 0.9}}
            return httpx2.Response(
                200,
                json={
                    "id": "gen-dec-1",
                    "model": CONST_AI_JEV_MODEL,
                    "answers": answer,
                    "usage": {"input_tokens": 3, "output_tokens": 2},
                },
            )
        message = {"role": "assistant", "content": "ok"}
        return httpx2.Response(
            200,
            json={
                "id": "chatcmpl-1",
                "object": "chat.completion",
                "created": 1,
                "model": CONST_AI_JEV_MODEL,
                "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
            },
        )

    sent = serve_llm(web, gateway)
    verdict = build_agent(
        task="refine",
        settings=_decision_task_settings("high"),
        output_type=_Verdict,
        request_type="decision",
        name="test_agent",
    ).run_sync("Is the page blank after Pay a defect?")
    replies = [
        LLMClient(_decision_task_settings(effort).ai.for_task("refine"), api_key="sk").chat(
            "sys", "go"
        )
        for effort in (None, "high")
    ]

    assert (
        verdict.output.is_bug,
        [
            (request.url.path.rpartition("/")[2], "reasoning_effort" in json.loads(request.content))
            for request in sent
        ],
        replies[0] == replies[1],
    ) == (pytest.approx(0.96), [("systemone", False), ("completions", False)], True)


def test_a_cached_chat_reply_answers_a_call_at_another_task_reasoning_effort(
    remote_bridge: Any, web: WebFake, spend_ledger: SpendLedger
) -> None:
    """Verify the reply cache key of a `chat` call of a gateway chat model holds no task reasoning
    effort: its driver sends none, so a call at `low` takes the cached reply of the same call with
    no effort and sends no second request (#9466)."""
    import json

    from devops_cli.ai.client import LLMClient

    def gateway(request: httpx2.Request) -> httpx2.Response:
        message = {"role": "assistant", "content": "ok"}
        return httpx2.Response(
            200,
            json={
                "id": "chatcmpl-1",
                "object": "chat.completion",
                "created": 1,
                "model": _TASK_EFFORT_MODEL,
                "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
            },
        )

    sent = serve_llm(web, gateway)
    for effort in (None, "low"):
        LLMClient(_task_effort_settings(effort).ai.for_task("refine"), api_key="sk").chat(
            "sys", "go"
        )

    assert ["reasoning_effort" in json.loads(request.content) for request in sent] == [False]


@pytest.mark.parametrize("effort", get_args(get_args(ReasoningEffort)[0]))
def test_each_accepted_task_reasoning_effort_reaches_a_gateway_model(
    remote_bridge: Any, effort: str
) -> None:
    """Verify each level of `openai.types.shared.ReasoningEffort` reaches the settings of a
    gateway chat model, so the settings refuse a value that the bridge cannot send (#9465)."""
    settings = _remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY, model=_TASK_EFFORT_MODEL)
    settings.ai.tasks.refine.reasoning_effort = effort
    task_settings = settings.model_copy(update={"ai": settings.ai.for_task("refine")})

    resolved = remote_bridge.resolve_pydantic_ai_model(_TASK_EFFORT_MODEL, settings=task_settings)

    assert (resolved.settings or {}).get("openai_reasoning_effort") == effort


def test_a_direct_provider_model_takes_no_task_reasoning_effort(remote_bridge: Any) -> None:
    """Verify the effort is for a gateway chat model: a model of a direct provider takes no
    `openai_reasoning_effort` setting, which its request would refuse (#9214)."""
    settings = _remote_settings("anthropic", api_base_url=_EXAMPLE_BASE)
    settings.ai.tasks.refine.reasoning_effort = "high"
    task_settings = settings.model_copy(update={"ai": settings.ai.for_task("refine")})

    resolved = remote_bridge.resolve_pydantic_ai_model(
        "anthropic:claude-sonnet-5-5", settings=task_settings
    )

    assert "openai_reasoning_effort" not in (resolved.settings or {})


@pytest.mark.parametrize("model", ["claude-sonnet-5-5", "claude-haiku-5-5"])
def test_a_claude_group_model_carries_the_output_cap_in_its_settings(
    remote_bridge: Any, model: str
) -> None:
    """Verify the model of a Claude group sets `max_tokens`, above the Anthropic default of 4096
    that a stage plan does not fit in (#4220)."""
    resolved = remote_bridge.resolve_pydantic_ai_model(
        model, settings=_remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY)
    )

    cap = (resolved.settings or {}).get("max_tokens")

    assert cap is not None
    assert cap > 4096


@pytest.mark.parametrize("model", ["claude-sonnet-5-5", "claude-haiku-5-5"])
def test_a_request_to_a_claude_group_sends_the_output_cap(
    remote_bridge: Any, web: WebFake, model: str
) -> None:
    """Verify the request body that reaches the gateway holds `max_tokens`, so the gateway
    does not apply its own default of 4096 (#4220)."""
    resolved = remote_bridge.resolve_pydantic_ai_model(
        model, settings=_remote_settings("gateway", gateway_url=_EXAMPLE_GATEWAY)
    )
    body = _planner_request(remote_bridge, web, model)

    # The OpenAI chat API names the cap `max_completion_tokens`; the gateway turns it into the
    # `max_tokens` of the provider.
    assert body.get("max_completion_tokens") == (resolved.settings or {}).get("max_tokens")
    assert (body.get("max_completion_tokens") or 0) > 4096


@pytest.mark.parametrize("model", ["claude-sonnet-5-5", "claude-haiku-5-5"])
def test_a_request_to_a_claude_group_forbids_parallel_tool_calls(
    remote_bridge: Any, web: WebFake, model: str
) -> None:
    """Verify the request body that reaches the gateway holds `parallel_tool_calls` false, so
    the gateway tells Anthropic to make one tool call at a time and joins no arguments of
    several calls into one JSON text (#4228)."""
    body = _planner_request(remote_bridge, web, model)

    assert body.get("parallel_tool_calls") is False


@pytest.mark.parametrize("model", ["devops-chat", "deepseek-v4.1-flash-1214"])
def test_a_model_that_is_not_a_claude_group_keeps_parallel_tool_calls(
    remote_bridge: Any, web: WebFake, model: str
) -> None:
    """Verify the setting is for a Claude group only: another model sets none, and so keeps the
    parallel tool calls of its provider (#4228)."""
    body = _planner_request(remote_bridge, web, model)

    assert "parallel_tool_calls" not in body


@pytest.mark.parametrize("model", ["devops-chat", "deepseek-v4.1-flash-1214"])
def test_a_model_that_is_not_a_claude_group_sends_no_output_cap(
    remote_bridge: Any, web: WebFake, model: str
) -> None:
    """Verify the cap is for a Claude group only: another model keeps the limit of its gateway
    entry (#4220)."""
    body = _planner_request(remote_bridge, web, model)

    assert ("max_tokens" in body, "max_completion_tokens" in body) == (False, False)
