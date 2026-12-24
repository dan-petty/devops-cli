"""Unit tests for LLM structured output, schema repair, and error reflection retry engine.

The request-body and cache cases answer at the HTTP edge with the `web` fake, read and
write the per-test response cache the autouse fixture provides, and retry with no backoff.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from devops_cli.ai.spend.ledger import SpendLedger

import httpx2
import pytest
from pydantic import BaseModel, Field
from pydantic_ai.messages import ModelRequest
from pydantic_ai.providers.anthropic import AnthropicJsonSchemaTransformer

from devops_cli.ai.client.models import (
    AIClientError,
    OutputTokenLimitError,
    StructuredOutputValidationError,
)
from devops_cli.ai.client.structured import (
    StructuredOutputMixin,
    StructuredReply,
    _prepare_structured_messages,
)
from devops_cli.ai.client.unified import LLMClient
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import CONST_AI_OUTPUT_LIMIT_ATTEMPTS
from devops_cli.config.settings import AIConfig
from devops_cli.models.ai import ChatMessage
from devops_cli.roadmap.refine.refine import RefinementProposal
from devops_cli.telemetry.tracer import get_tracer
from tests.support.fakes.http import WebFake
from tests.support.fakes.model import ModelAnswer, ModelFake
from tests.support.llm_stream_fakes import (
    anthropic_event,
    anthropic_text,
    make_anthropic_model_info_payload,
    serve_llm,
)
from tests.support.paths import REPO_ROOT
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS


@pytest.fixture(autouse=True)
def _isolate_spend_for_structured_tests(spend_ledger: SpendLedger) -> None:
    """Isolate spend records for structured client tests (#2192)."""


class DemoReport(StructuredReply):
    """Test schema for structured generation."""

    title: str
    severity: str = "medium"
    score: int = Field(ge=0, le=100)
    tags: list[str] = Field(default_factory=list)


def _create_mock_client() -> LLMClient:
    """Helper to instantiate LLMClient with safe test configuration."""
    cfg = AIConfig(
        provider="ollama",
        model="demo-model",
        ollama_base_url="http://example.com:11434",
        max_retries=2,
    )
    return LLMClient(config=cfg, api_key="dummy-key")


def test_llm_client_inherits_structured_mixin() -> None:
    """Verify LLMClient class is an instance of StructuredOutputMixin."""
    client = _create_mock_client()
    assert isinstance(client, StructuredOutputMixin)
    assert StructuredOutputMixin in LLMClient.__mro__


def test_prepare_structured_messages_variants() -> None:
    """Verify prompt and user arguments normalize cleanly to ChatMessage list."""
    msgs_from_prompt = _prepare_structured_messages("Audit report request", None)
    assert (len(msgs_from_prompt), msgs_from_prompt[0].role, msgs_from_prompt[0].content) == (
        1,
        "user",
        "Audit report request",
    )

    msgs_from_user = _prepare_structured_messages(None, "User param request")
    assert (len(msgs_from_user), msgs_from_user[0].content) == (1, "User param request")

    existing_msgs = [
        ChatMessage(role="system", content="init"),
        ChatMessage(role="user", content="req"),
    ]
    msgs_from_list = _prepare_structured_messages(existing_msgs, None)
    assert len(msgs_from_list) == 2

    with pytest.raises(ValueError, match="Either prompt or user text must be provided"):
        _prepare_structured_messages(None, None)


def test_chat_structured_immediate_success(model_fake: ModelFake) -> None:
    """Verify chat_structured succeeds on first attempt and keeps instructions free of schema block."""
    client = _create_mock_client()
    raw_response = '{"title": "ZeroBug", "severity": "low", "score": 100, "tags": ["sec"]}'
    model_fake.answer(raw_response)

    report = client.chat_structured(
        system="You are a reviewer",
        prompt="Generate a report",
        schema=DemoReport,
        use_cache=False,
    )
    assert (len(model_fake.requested), report.title, report.score) == (1, "ZeroBug", 100)
    instructions = model_fake.calls[0].messages[0].instructions or ""
    assert "You are a reviewer" in instructions
    assert "structured_output_schema" not in instructions
    assert '"properties"' not in instructions


def test_chat_structured_reflection_retry_succeeds_on_second_turn(model_fake: ModelFake) -> None:
    """Verify validation error triggers pydantic-ai output retry and recovers on retry."""
    client = _create_mock_client()
    bad_attempt_1 = '{"title": "MissingRequiredScore"}'
    good_attempt_2 = '{"title": "FixedReport", "severity": "high", "score": 88}'
    model_fake.answer(bad_attempt_1, good_attempt_2)

    report = client.chat_structured(
        system="System prompt",
        prompt="Initial request",
        schema=DemoReport,
        use_cache=False,
    )
    assert (len(model_fake.requested), report.title, report.score) == (2, "FixedReport", 88)
    retry_req = model_fake.calls[1].messages[-1]
    assert isinstance(retry_req, ModelRequest)
    assert "Field required" in str(retry_req.parts[-1].content)


def test_chat_structured_retry_exhaustion_raises_client_error(model_fake: ModelFake) -> None:
    """Verify retry exhaustion after max_retries raises StructuredOutputValidationError."""
    client = _create_mock_client()
    model_fake.answer("Non-parseable unstructured output")

    with pytest.raises(
        StructuredOutputValidationError,
        match="Response validation failed for model 'demo-model' after 3 attempts",
    ):
        client.chat_structured(
            system="System prompt",
            prompt="Initial prompt",
            schema=DemoReport,
            max_retries=2,
            use_cache=False,
        )
    assert len(model_fake.requested) == 3


def test_chat_structured_requires_schema() -> None:
    """Verify ValueError is raised if schema is omitted."""
    client = _create_mock_client()
    with pytest.raises(ValueError, match="A schema model class must be provided"):
        client.chat_structured(system="sys", prompt="req", schema=None)


# ── The schema request and the response cache, at the HTTP edge (#1363) ──────────────────────

_SYSTEM = "You refine one issue."
_PROMPT = '{"number": 12}'
_VALID = json.dumps(
    {
        "existing_tool": "No open tool covers the need.",
        "problem_statement": "Refine writes nothing.",
        "acceptance_criteria": [
            {
                "name": "A section",
                "requirement": "Refine SHALL write a section.",
                "scenario": "A refine run",
                "when": "refine runs",
                "then": "a section is written",
            }
        ],
    }
)
_MARKDOWN = (
    "# RefinementProposal - Issue #12\n\n| Field | Value |\n|---|---|\n| problem | stale |\n"
)
# Three violations: a criterion given as a string, and two keys the schema does not define.
_THREE_VIOLATIONS = json.dumps(
    {
        "existing_tool": "No open tool covers the need.",
        "problem_statement": "Refine writes nothing.",
        "acceptance_criteria": ["A string"],
        "issue": 12,
        "title": "t",
    }
)
_CONFIGS = {
    "gateway": AIConfig(
        provider="gateway", model="demo-model", gateway_url="http://example.com:4000/v1"
    ),
    "openai": AIConfig(
        provider="openai", model="demo-model", api_base_url="http://example.com:8080/v1"
    ),
    "ollama": AIConfig(
        provider="ollama", model="demo-model", ollama_urls=["http://example.com:11434"]
    ),
    "copilot": AIConfig(provider="copilot", model="demo-model"),
}


def _structured_client(provider: str = "gateway") -> LLMClient:
    return LLMClient(_CONFIGS[provider].model_copy(), api_key="sk")


def _reply(provider: str, text: str) -> httpx2.Response:
    """A provider's chat completion reply carrying `text`, with its token counts."""
    choice = {
        "index": 0,
        "message": {"role": "assistant", "content": text},
        "finish_reason": "stop",
    }
    usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
    return httpx2.Response(
        200,
        json={
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "model": "demo-model",
            "choices": [choice],
            "usage": usage,
        },
    )


def _answering(provider: str, *texts: str) -> Any:
    """A transport handler answering with each text in turn, then the last one again."""
    replies = list(texts)

    def answer(_request: httpx2.Request) -> httpx2.Response:
        return _reply(provider, replies.pop(0) if len(replies) > 1 else replies[0])

    return answer


def _sent_system() -> str:
    """The styled system message used as instructions and cache key for structured calls."""
    return "\n\n".join((_SYSTEM, load_task_prompt("style_ste100.md")))


def _cached_texts(tmp_path: Path) -> list[str]:
    """The reply each entry the per-test response cache wrote to disk holds."""
    from devops_cli.ai.response_cache import get_llm_response_cache

    files = get_llm_response_cache()._resolve_cache_dir().rglob("*.json")
    return [json.loads(path.read_text(encoding="utf-8"))["content"] for path in files]


def test_each_provider_is_sent_the_schema_and_only_its_own_constraint(web: WebFake) -> None:
    """Verify gateway/openai/ollama use NativeOutput (`response_format`), while copilot uses
    PromptedOutput with no `response_format`."""
    bodies: dict[str, Any] = {}
    for provider in _CONFIGS:
        client = _structured_client(provider)
        sent = serve_llm(web, _answering(provider, _VALID))
        client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal, use_cache=False)
        bodies[provider] = json.loads(sent[0].content)

    for prov in ("gateway", "openai", "ollama"):
        assert bodies[prov].get("response_format", {}).get("type") == "json_schema"
        assert bodies[prov]["response_format"]["json_schema"]["name"] == "RefinementProposal"
        assert bodies[prov]["messages"][0]["content"] == _sent_system()

    assert "response_format" not in bodies["copilot"]
    assert _sent_system() in bodies["copilot"]["messages"][0]["content"]


def _claude_answering(model: str, text: str, *, adaptive_thinking: bool) -> Any:
    """A transport handler answering the Models API lookup of `model` and each Messages call."""

    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == f"/v1/models/{model}":
            info = make_anthropic_model_info_payload(model, adaptive_thinking=adaptive_thinking)
            return httpx2.Response(200, json=info)
        payload = json.loads(request.content) if request.content else {}
        if payload.get("stream"):
            frames = [
                anthropic_event(
                    "message_start",
                    message={
                        "id": "msg_1",
                        "content": [],
                        "usage": {"input_tokens": 1, "output_tokens": 0},
                    },
                ),
                anthropic_event(
                    "content_block_start",
                    index=0,
                    content_block={"type": "text", "text": ""},
                ),
                anthropic_text(text, index=0),
                anthropic_event("content_block_stop", index=0),
                anthropic_event(
                    "message_delta",
                    delta={"stop_reason": "end_turn"},
                    usage={"output_tokens": 1},
                ),
                anthropic_event("message_stop"),
            ]
            return httpx2.Response(
                200,
                headers={"content-type": "text/event-stream"},
                content=b"".join(frames),
            )
        message = {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [{"type": "text", "text": text}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        return httpx2.Response(200, json=message)

    return answer


@pytest.mark.parametrize(
    ("model", "thinking", "expect_format"),
    [
        ("claude-sonnet-4-6", False, True),
        ("claude-sonnet-4-6", True, True),
        ("claude-example-1", False, False),
    ],
)
def test_claude_gets_the_output_format_its_models_profile_supports(
    web: WebFake,
    model: str,
    thinking: bool,
    expect_format: bool,
) -> None:
    """Verify a Claude model whose pydantic-ai profile supports JSON-schema output uses NativeOutput
    (`output_config.format`), and a model whose profile disables it uses PromptedOutput without format."""
    client = LLMClient(
        AIConfig(provider="claude", model=model, allow_private_network=True),
        api_key="sk-ant",
    )
    sent = serve_llm(web, _claude_answering(model, _VALID, adaptive_thinking=True))

    client.chat_structured(
        _SYSTEM, _PROMPT, RefinementProposal, use_cache=False, enable_thinking=thinking
    )

    body = json.loads(next(r for r in sent if r.url.path == "/v1/messages").content)
    output_format = {
        "type": "json_schema",
        "schema": AnthropicJsonSchemaTransformer(
            RefinementProposal.model_json_schema(), strict=True
        ).walk(),
    }
    if expect_format:
        assert body.get("output_config", {}).get("format") == output_format
    else:
        assert "output_config" not in body


def test_a_reply_that_fails_the_schema_gets_the_reflection_and_is_never_cached(
    web: WebFake, tmp_path: Path
) -> None:
    """Verify a Markdown first reply is answered with pydantic-ai retry feedback and never cached."""
    client = _structured_client()
    sent = serve_llm(web, _answering("gateway", _MARKDOWN, _VALID))

    proposal = client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal)

    retry = json.loads(sent[1].content)["messages"]
    assert (
        proposal,
        len(sent),
        retry[2]["role"],
        retry[2]["content"],
        retry[-1]["role"],
        "validation" in retry[-1]["content"].lower(),
        [text for text in _cached_texts(tmp_path) if text == _MARKDOWN],
    ) == (
        RefinementProposal.model_validate_json(_VALID),
        2,
        "assistant",
        _MARKDOWN,
        "user",
        True,
        [],
    )


def test_a_cached_reply_that_fails_the_schema_is_never_served(web: WebFake) -> None:
    """Verify a Markdown reply cached at the first attempt's key is passed over for the
    transport, whose valid reply then takes its place."""
    client = _structured_client()
    key = client.cache.generate_key(
        "gateway",
        "demo-model",
        _sent_system(),
        [ChatMessage(role="user", content=_PROMPT)],
        {
            "enable_thinking": False,
            "max_tokens": None,
            "reasoning_effort": None,
            "temperature": 0.1,
            "top_p": 0.95,
        },
    )
    client.cache.set(
        key=key,
        provider="gateway",
        model="demo-model",
        system=_sent_system(),
        prompt=_PROMPT,
        content=_MARKDOWN,
    )
    sent = serve_llm(web, _answering("gateway", _VALID))

    proposal = client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal)

    cached = client.cache.get(key)
    assert (
        proposal,
        [
            [message["role"] for message in json.loads(request.content)["messages"]]
            for request in sent
        ],
        cached.content if cached else None,
    ) == (RefinementProposal.model_validate_json(_VALID), [["system", "user"]], _VALID)


def test_a_valid_first_reply_is_cached_and_served(web: WebFake, tmp_path: Path) -> None:
    """Verify a valid first reply is written to the cache and answers the same call again."""
    client = _structured_client()
    sent = serve_llm(web, _answering("gateway", _VALID))

    first = client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal)
    again = client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal)

    assert (first, again, len(sent), _cached_texts(tmp_path)) == (
        RefinementProposal.model_validate_json(_VALID),
        RefinementProposal.model_validate_json(_VALID),
        1,
        [_VALID],
    )


@pytest.mark.parametrize(("reply", "violations"), [(_THREE_VIOLATIONS, 3), (_MARKDOWN, 0)])
def test_the_validation_error_counts_the_last_replys_schema_violations(
    web: WebFake, reply: str, violations: int
) -> None:
    """Verify the error carries the last reply's violation count, 0 when it held no JSON."""
    client = _structured_client()
    sent = serve_llm(web, _answering("gateway", reply))

    with pytest.raises(StructuredOutputValidationError) as raised:
        client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal)

    assert (raised.value.violations, len(sent)) == (violations, 3)


@pytest.mark.parametrize(
    ("reply", "error_types"),
    [
        (_THREE_VIOLATIONS, ("extra_forbidden", "model_type")),
        (_MARKDOWN, ()),
    ],
)
def test_the_validation_error_names_the_error_types_of_the_last_reply(
    web: WebFake, reply: str, error_types: tuple[str, ...]
) -> None:
    """Verify the error carries the pydantic error types of the last reply, sorted and without
    a repeat, and none when it held no JSON, so a caller can tell one kind of fault from another."""
    client = _structured_client()
    serve_llm(web, _answering("gateway", reply))

    with pytest.raises(StructuredOutputValidationError) as raised:
        client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal)

    assert raised.value.error_types == error_types


# Seven violations, two more than a capped report would keep: two criteria given as strings and
# five keys the schema does not define.
_SEVEN_VIOLATIONS = json.dumps(
    {
        "existing_tool": "No open tool covers the need.",
        "problem_statement": "Refine writes nothing.",
        "acceptance_criteria": ["first", "second"],
        **{f"invented_{index}": index for index in range(1, 6)},
    }
)
# Two violations, one of them a key whose name is the model's own text.
_INVENTED_KEY = json.dumps(
    {
        "existing_tool": "No open tool covers the need.",
        "problem_statement": "Refine writes nothing.",
        "acceptance_criteria": ["a string"],
        "leaked_model_key": "y",
    }
)


def test_the_retry_prompt_names_every_violation_of_the_last_reply(web: WebFake) -> None:
    """Verify the retry feedback sent by pydantic-ai names every violation path."""
    client = _structured_client()
    sent = serve_llm(web, _answering("gateway", _SEVEN_VIOLATIONS, _VALID))

    client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal)

    reflection = json.loads(sent[1].content)["messages"][-1]["content"]
    paths = [
        "acceptance_criteria",
        *(f"invented_{index}" for index in range(1, 6)),
    ]
    assert [path for path in paths if path not in reflection] == []


def test_the_validation_error_holds_no_key_the_model_invented(
    monkeypatch: pytest.MonkeyPatch,
    web: WebFake,
    caplog: pytest.LogCaptureFixture,
    config: Callable[..., Any],
) -> None:
    """Verify the error's message carries the violation count and error types alone, so a key
    the model invented reaches neither the message nor the chat_structured span nor a log."""
    from devops_cli.telemetry.exporter import OtlpSignal
    from tests.support.fakes.otlp import decode_export

    config(telemetry={"enabled": True})
    exported: list[dict[str, Any]] = []
    monkeypatch.setattr(
        get_tracer(),
        "export_encoded",
        lambda sig, body, ct: (exported.append(decode_export(OtlpSignal(sig), body, ct)), True)[1],
    )
    client = _structured_client()
    serve_llm(web, _answering("gateway", _INVENTED_KEY))

    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(StructuredOutputValidationError) as raised,
    ):
        client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal)

    get_tracer().flush()
    spans = [
        span
        for payload in exported
        for resource in payload.get("resourceSpans", [])
        for scope in resource["scopeSpans"]
        for span in scope["spans"]
        if span["name"] == "ai.client.chat_structured"
    ]
    assert (
        str(raised.value),
        len(spans),
        "leaked_model_key" in json.dumps(spans),
        "leaked_model_key" in caplog.text,
    ) == (
        "Response validation failed for model 'demo-model' after 3 attempts: the last reply had "
        "2 schema violation(s) (extra_forbidden, model_type).",
        1,
        False,
        False,
    )


def test_model_proposal_schema_forbids_extra_and_requires_fields() -> None:
    """Verify ModelProposal forbids extra fields, defaults priority, and requires value/effort."""
    from pydantic import ValidationError

    from devops_cli.roadmap.intake.intake_model import ModelProposal, proposal_schema

    assert ModelProposal.model_config.get("extra") == "forbid"

    # Extra fields are rejected
    with pytest.raises(ValidationError, match="Extra inputs") as raised:
        ModelProposal.model_validate(
            {"priority": "P1", "value": "High", "effort": "Low", "unrecognized_extra": "bad"}
        )
    assert len(raised.value.errors()) > 0

    # Priority defaults to empty when omitted (e.g. Jev intake); value and effort remain required
    without_priority = ModelProposal.model_validate({"value": "High", "effort": "Low"})
    assert without_priority.priority == ""
    with pytest.raises(ValidationError, match="Field required") as raised:
        ModelProposal.model_validate({"priority": "P1", "effort": "Low"})
    assert len(raised.value.errors()) > 0
    with pytest.raises(ValidationError, match="Field required") as raised:
        ModelProposal.model_validate({"priority": "P1", "value": "High"})
    assert len(raised.value.errors()) > 0

    # The generative intake schema still requires priority alongside value and effort
    chat_schema = proposal_schema([])
    with pytest.raises(ValidationError, match="Field required"):
        chat_schema.model_validate({"value": "High", "effort": "Low"})


def test_removed_hand_written_structured_retry_machinery() -> None:
    """Verify removed retry/reflection/constraint helpers are no longer exported or present."""
    import inspect

    from devops_cli.ai import schema_reflection
    from devops_cli.ai.client import network
    from devops_cli.config import defaults

    assert "backoff_seconds" not in inspect.signature(LLMClient.chat_structured).parameters
    assert not hasattr(defaults, "DEFAULT_STRUCTURED_RETRY_BACKOFF_SECONDS")
    assert not hasattr(schema_reflection, "build_schema_reflection_message")
    assert not hasattr(network, "ReplySchema")
    assert not hasattr(network, "reply_schema")
    assert not hasattr(network, "constrain_reply")


def test_chat_structured_releases_model_call_slot_when_request_raises(
    web: WebFake, clock: Any
) -> None:
    """Verify the Service model-call slot is released even when the HTTP call fails."""
    from devops_cli.ai.client import network

    network.set_model_call_limit(1, hosted=1, timeout_seconds=THREAD_HANDOFF_BOUND_SECONDS)
    try:
        client = LLMClient(_CONFIGS["gateway"].model_copy(update={"max_retries": 0}), api_key="sk")
        serve_llm(web, lambda _request: httpx2.Response(500, json={"error": "upstream"}))
        with pytest.raises(AIClientError, match="model call failed"):
            client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal, use_cache=False)

        serve_llm(web, _answering("gateway", _VALID))
        result = client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal, use_cache=False)
        assert result == RefinementProposal.model_validate_json(_VALID)
    finally:
        network.reset_model_call_limit()


def test_chat_structured_raises_inside_running_event_loop(web: WebFake) -> None:
    """Verify calling synchronous chat_structured from a running event loop raises AIClientError."""
    import asyncio

    client = _structured_client("gateway")
    serve_llm(web, _answering("gateway", _VALID))

    async def _inside_loop() -> None:
        client.chat_structured(_SYSTEM, _PROMPT, RefinementProposal, use_cache=False)

    with pytest.raises(AIClientError, match="event loop"):
        asyncio.run(_inside_loop())


def test_chat_structured_multiturn_history_user_kwarg_and_cache_hit(web: WebFake) -> None:
    """Verify user= kwarg, multi-turn ChatMessage history, enable_thinking, and cache hit."""
    client = _structured_client("gateway")
    sent = serve_llm(web, _answering("gateway", _VALID))
    expected = RefinementProposal.model_validate_json(_VALID)

    first = client.chat_structured(
        _SYSTEM,
        user=_PROMPT,
        schema=RefinementProposal,
        enable_thinking=True,
        use_cache=True,
    )
    second = client.chat_structured(
        _SYSTEM,
        user=_PROMPT,
        schema=RefinementProposal,
        enable_thinking=True,
        use_cache=True,
    )
    assert first == expected
    assert second == expected
    assert len(sent) == 1

    history_messages = [
        ChatMessage(role="user", content="first turn"),
        ChatMessage(role="assistant", content="acknowledged"),
        ChatMessage(role="user", content=_PROMPT),
    ]
    third = client.chat_structured(
        _SYSTEM,
        history_messages,
        schema=RefinementProposal,
        use_cache=False,
    )
    assert third == expected
    body = json.loads(sent[-1].content)
    assert [msg["role"] for msg in body["messages"]] == ["system", "user", "assistant", "user"]


def test_run_structured_output_maps_non_validation_unexpected_behavior() -> None:
    """Verify UnexpectedModelBehavior without validation/retry cause maps to AIClientError."""
    from pydantic_ai.exceptions import UnexpectedModelBehavior

    from devops_cli.ai.client.structured import run_structured_output

    fake = ModelFake()
    fake.route_error("", UnexpectedModelBehavior("protocol glitch"))
    with pytest.raises(AIClientError, match="structured reply failed"):
        run_structured_output(
            fake,
            config=AIConfig(model="fake-model"),
            system="sys",
            messages=[ChatMessage(role="user", content="hello")],
            schema=RefinementProposal,
        )


@pytest.mark.parametrize(
    ("answer", "limit"),
    [
        pytest.param(
            ModelAnswer(content="", thinking="loop", finish_reason="length", output_tokens=131072),
            None,
            id="no-output",
        ),
        pytest.param(
            ModelAnswer(content='{"title": "cut', finish_reason="length", output_tokens=4096),
            4096,
            id="cut-json",
        ),
    ],
)
def test_run_structured_output_raises_the_output_limit_error_for_a_reply_the_limit_cut(
    answer: ModelAnswer, limit: int | None
) -> None:
    """A reply that the output token limit cut is a fault of the reply, not of the provider: the
    error keeps the limit that the call set and the output tokens of the reply (#10865)."""
    from devops_cli.ai.client.structured import run_structured_output

    fake = ModelFake()
    fake.answer(answer)
    with pytest.raises(OutputTokenLimitError) as caught:
        run_structured_output(
            fake,
            config=AIConfig(model="fake-model"),
            system="sys",
            messages=[ChatMessage(role="user", content="hello")],
            schema=DemoReport,
            completion_limit=limit,
        )

    assert (
        caught.value.limit,
        caught.value.output_tokens,
        caught.value.reason,
        fake.call_count,
    ) == (
        limit,
        answer.output_tokens,
        f"OUTPUT_TOKEN_LIMIT, limit {limit or 'provider default'}, "
        f"{answer.output_tokens} output tokens",
        CONST_AI_OUTPUT_LIMIT_ATTEMPTS,
    )


def test_run_structured_output_asks_again_after_a_reply_the_limit_cut() -> None:
    """A model that reasons until the limit does so at random, so the call takes one new reply to
    the same messages before it fails (#10902)."""
    from devops_cli.ai.client.structured import run_structured_output

    fake = ModelFake()
    fake.answer(
        ModelAnswer(content="", thinking="loop", finish_reason="length", output_tokens=64000)
    )
    fake.answer(ModelAnswer(content='{"title": "done", "score": 7}'))

    report, _raw, _finish = run_structured_output(
        fake,
        config=AIConfig(model="fake-model"),
        system="sys",
        messages=[ChatMessage(role="user", content="hello")],
        schema=DemoReport,
        completion_limit=64000,
    )

    assert (report.title, report.score, fake.call_count) == ("done", 7, 2)


def test_run_structured_output_keeps_a_complete_reply_that_ends_at_the_limit() -> None:
    """A reply can hold its whole answer and still end with `length`. A new reply could be worse,
    so the call keeps the first (#10902)."""
    from devops_cli.ai.client.structured import run_structured_output

    fake = ModelFake()
    fake.answer(ModelAnswer(content='{"title": "done", "score": 7}  ', finish_reason="length"))

    report, _raw, _finish = run_structured_output(
        fake,
        config=AIConfig(model="fake-model"),
        system="sys",
        messages=[ChatMessage(role="user", content="hello")],
        schema=DemoReport,
    )

    assert (report.title, report.score, fake.call_count) == ("done", 7, 1)


# ── Every key of a structured reply schema is required (#9198) ────────────────────────────────

# The reply models of the issue table and the models nested in them. `_reply_classes` collects the
# subclasses of `StructuredReply` and this test holds the collection to the list.
_REPLY_CLASS_NAMES = frozenset(
    {
        "Verification",
        "Finding",
        "Locator",
        "SplitPlan",
        "SplitPart",
        "ModelProposal",
        "ModelEvidence",
        "Judgement",
        "Proposal",
        "Rebuttal",
        "Citation",
        "MemberVerdict",
        "ProposedMember",
        "ReviewReply",
        "ReplyEvidence",
        "RefineReply",
        "RefinementProposal",
        "AcceptanceCriterion",
        "CannotBuild",
        "DeferredPart",
        "DesignOption",
        "QuestionAnswer",
        "EnhancedMetadataOutput",
        "SocraticInquiryResult",
        "KnowledgeGap",
        "ClarifyingQuestion",
        "CodeLookupInstruction",
        "MentalModel",
        "StateTransition",
        "CausalGraph",
        "CausalNode",
        "CausalEdge",
        "InvariantRule",
        "GroupingReply",
        "GroupedSignatures",
        "JudgeFinding",
        "Refutation",
        "AnswerReply",
        "ProposedAnswer",
        "AnswerSource",
        "AlternativesReply",
        "AdrConflict",
        "ConflictResolution",
        "ResolvedConflictFile",
        "Statement",
    }
)


def _reply_modules() -> list[str]:
    """The dotted name of each `src/devops_cli` module whose text names `StructuredReply`."""
    source_root = REPO_ROOT / "src"
    modules: list[str] = []
    for path in sorted(source_root.rglob("*.py")):
        if "StructuredReply" not in path.read_text(encoding="utf-8"):
            continue
        parts = list(path.relative_to(source_root).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        modules.append(".".join(parts))
    return modules


def _subclasses(owner: object) -> Iterator[type[StructuredReply]]:
    """Each `StructuredReply` subclass in the attributes of `owner`, at each depth."""
    for value in vars(owner).values():
        if not (isinstance(value, type) and issubclass(value, StructuredReply)):
            continue
        if value is StructuredReply:
            continue
        yield value
        yield from _subclasses(value)


def _reply_classes() -> dict[str, type[StructuredReply]]:
    """Each `StructuredReply` subclass that the reply modules of `src/devops_cli` define."""
    classes: dict[str, type[StructuredReply]] = {}
    for module_name in _reply_modules():
        for reply_class in _subclasses(import_module(module_name)):
            classes[reply_class.__name__] = reply_class
    return classes


def _field_schema_keys(schema_class: type[BaseModel]) -> set[str]:
    """The JSON-schema key of each field of `schema_class`: its alias, else its field name."""
    return {
        field.serialization_alias or field.alias or name
        for name, field in schema_class.model_fields.items()
    }


def _assert_each_key_is_required(where: str, entry: dict[str, Any]) -> None:
    """Assert that `entry` lists each of its property names in its `required` list."""
    missing = set(entry.get("properties", {})) - set(entry.get("required", []))
    assert not missing, f"{where} lists no required key for {sorted(missing)}"


def test_structured_reply_base_config() -> None:
    """Verify the base model lists each field with a default in the schema `required` list."""
    assert (
        StructuredReply.model_config["json_schema_mode_override"],
        StructuredReply.model_config["json_schema_serialization_defaults_required"],
        StructuredReply.__bases__,
    ) == ("serialization", True, (BaseModel,))


def test_every_structured_reply_model_derives_from_the_base() -> None:
    """Verify each reply model and each model nested in a reply derives from `StructuredReply`."""
    collected = set(_reply_classes())
    assert sorted(_REPLY_CLASS_NAMES - collected) == []


def test_every_structured_reply_key_is_required() -> None:
    """Verify the schema of each `StructuredReply` subclass lists each property name in
    `required`, in its top schema and in each `$defs` entry, and that its properties are its
    model fields."""
    classes = _reply_classes()
    for name, reply_class in classes.items():
        schema = reply_class.model_json_schema()
        _assert_each_key_is_required(name, schema)
        assert set(schema.get("properties", {})) == _field_schema_keys(reply_class), name
        for definition_name, entry in schema.get("$defs", {}).items():
            where = f"{name}.{definition_name}"
            _assert_each_key_is_required(where, entry)
            nested = classes.get(definition_name)
            if nested is not None and entry.get("type") == "object":
                assert set(entry.get("properties", {})) == _field_schema_keys(nested), where
