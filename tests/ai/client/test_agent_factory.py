"""Tests for build_agent construction and per-request spend tracking."""

from __future__ import annotations

import contextlib
import sqlite3
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

import pytest
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage

from devops_cli.ai.client.factory import build_agent
from devops_cli.ai.models.gateway import CutReplyRetry
from devops_cli.ai.spend.ledger import SpendLedger, track_request_spend
from devops_cli.core.clock import sleep
from devops_cli.github.request_scope import request_scope

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake
    from tests.support.fakes.otlp import FakeCollector


def _spend_rows(ledger: SpendLedger) -> Sequence[tuple[Any, ...]]:
    with contextlib.closing(sqlite3.connect(ledger.db_path)) as conn:
        rows: Sequence[tuple[Any, ...]] = conn.execute(
            "SELECT request_type, stage, provider, prompt_tokens > 0, completion_tokens > 0 "
            "FROM ai_spend_records"
        ).fetchall()
    return rows


def test_build_agent_creates_pydantic_ai_agent(model_fake: ModelFake) -> None:
    """build_agent constructs a native pydantic-ai Agent with instructions and tools."""

    def sample_tool(x: int) -> int:
        return x * 2

    agent = build_agent(
        task="chat",
        instructions="System instructions",
        tools=[sample_tool],
        name="test_agent",
    )
    assert isinstance(agent, Agent)
    assert agent.model is model_fake


def test_build_agent_tracks_spend_for_each_model_request(
    model_fake: ModelFake, spend_ledger: SpendLedger
) -> None:
    """Every model request made by the agent records one entry in the spend ledger."""
    model_fake.answer("First reply")

    agent = build_agent(
        task="chat",
        request_type="chat_test",
        stage="chat",
        name="test_agent",
    )
    res = agent.run_sync("Hello")
    assert res.output == "First reply"

    rows = _spend_rows(spend_ledger)
    assert len(rows) == 1
    assert rows[0][:3] == ("chat_test", "chat", "fake")


def test_a_cut_reply_that_is_asked_for_again_writes_its_own_spend_record(
    spend_ledger: SpendLedger,
) -> None:
    """The reply that the output token limit cut costs its tokens, so the ledger holds one record
    for it and one for the reply that answers, each with the seconds of its request (#10902)."""
    replies = iter(
        [
            ModelResponse(
                parts=[], finish_reason="length", usage=RequestUsage(output_tokens=64000)
            ),
            ModelResponse(parts=[TextPart("Second reply")], usage=RequestUsage(output_tokens=7)),
        ]
    )

    def reply(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        sleep(0.02)
        return next(replies)

    agent = build_agent(FunctionModel(reply), name="test_agent", capabilities=[CutReplyRetry()])
    res = agent.run_sync("Hello")

    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as db:
        spent = db.execute(
            "SELECT completion_tokens, duration_seconds >= 0.02 FROM ai_spend_records"
        ).fetchall()
    assert (res.output, sorted(spent)) == ("Second reply", [(7, 1), (64000, 1)])


def test_the_retry_of_a_cut_reply_keeps_the_retries_of_the_model_sdk() -> None:
    """An Ollama model gets its retry of a 503 from the OpenAI SDK, which a `max_retries` of 0 in
    the settings of the request turns off (#10902)."""
    seen: list[Any] = []

    def reply(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.append((info.model_settings or {}).get("max_retries"))
        return ModelResponse(parts=[TextPart("Reply")])

    build_agent(FunctionModel(reply), name="test_agent", capabilities=[CutReplyRetry()]).run_sync(
        "Hello"
    )

    assert seen == [None]


_GATEWAY_URL = "https://llm.example.com/v1"

_SERIES = (
    "devops_cli_ai_requests_total",
    "devops_cli_ai_tokens_total",
    "devops_cli_ai_spend_usd_total",
    "devops_cli_ai_model_answers_total",
)


def test_each_model_request_of_an_agent_adds_one_answer_count(
    model_fake: ModelFake, otlp: FakeCollector
) -> None:
    """A request of an agent that `build_agent` makes counts the model that answered it, as the
    run of an implement step does, so a stage or refine run shows a gateway fallback (#4475)."""
    model_fake.answer("First reply")

    build_agent(task="chat", name="test_agent").run_sync("Hello")

    assert otlp.points("devops_cli_ai_model_answers_total") == [
        (
            {
                "asked": "fake-model",
                "answered": "fake-model",
                "served": "fake-model",
                "fallback": "false",
                "row": "other",
            },
            1,
        )
    ]


def test_the_ai_series_of_a_request_carry_the_job_row_that_sent_it(
    model_fake: ModelFake, otlp: FakeCollector
) -> None:
    """The request, token, spend and answer series of a request name the job row of the Service
    that sent it, so a query splits the tokens of stage from those of refine (#4475)."""
    model_fake.answer("First reply")

    with request_scope(row="stage"):
        build_agent(task="chat", name="test_agent").run_sync("Hello")

    assert {
        name: sorted({attributes["row"] for attributes, _ in otlp.points(name)}) for name in _SERIES
    } == {name: ["stage"] for name in _SERIES}


def test_a_request_on_the_deepseek_group_costs_its_cached_and_new_input_and_its_output(
    spend_ledger: SpendLedger, config: Callable[..., Any]
) -> None:
    """A request of an agent gives the ledger the prompt tokens that the provider read from its
    cache, as the run of an implement step does (#4403). Of 1,000,000 prompt tokens, 900,000 come
    from the cache: 0.1 x 0.1 + 0.9 x 0.007 + 0.1 x 0.5 USD for 100,000 completion tokens
    (#4475, #10043)."""
    deepseek = "deepseek-v4.1-flash-1214"
    config(k8s={"domain": "example.com"}, ai={"gateway_url": _GATEWAY_URL})

    def reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(
            parts=[TextPart("ok")],
            usage=RequestUsage(
                input_tokens=1_000_000, cache_read_tokens=900_000, output_tokens=100_000
            ),
            model_name=deepseek,
        )

    model = FunctionModel(reply, model_name=deepseek)
    setattr(model, "served_by", "https://api.openai.com")
    build_agent(model, name="test_agent").run_sync("Hi")

    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as conn:
        (cost,) = conn.execute("SELECT cost_usd FROM ai_spend_records").fetchone()
    assert round(cost, 6) == 0.0663


def test_a_request_on_a_claude_group_costs_its_cache_reads_and_writes_at_the_cache_rates(
    spend_ledger: SpendLedger, config: Callable[..., Any]
) -> None:
    """The spend hook gives the ledger the cache reads and the cache writes of a reply (#3658).
    Of 2,000,000 prompt tokens on Sonnet 5.5, 1,000,000 are cache reads at 0.10 USD and 1,000,000
    are cache writes at 2.50 USD per million: 2.60 USD, not 4.00 USD at the input price."""
    sonnet = "claude-sonnet-5-5"
    config(k8s={"domain": "example.com"}, ai={"gateway_url": _GATEWAY_URL})

    def reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(
            parts=[TextPart("ok")],
            usage=RequestUsage(
                input_tokens=2_000_000, cache_read_tokens=1_000_000, cache_write_tokens=1_000_000
            ),
            model_name=sonnet,
        )

    model = FunctionModel(reply, model_name=sonnet)
    setattr(model, "served_by", "https://api.openai.com")
    build_agent(model, name="test_agent").run_sync("Hi")

    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as conn:
        row = conn.execute(
            "SELECT cache_read_tokens, cache_write_tokens, round(cost_usd, 6) FROM ai_spend_records"
        ).fetchone()
    assert row == (1_000_000, 1_000_000, 2.6)


def _durations(ledger: SpendLedger) -> list[float]:
    with contextlib.closing(sqlite3.connect(ledger.db_path)) as conn:
        rows = conn.execute("SELECT duration_seconds FROM ai_spend_records ORDER BY id").fetchall()
    return [row[0] for row in rows]


def _clock(monkeypatch: pytest.MonkeyPatch, *readings: float) -> None:
    """Give the hook of `build_agent` a monotonic clock that returns `readings` in order."""
    ticks = iter(readings)
    monkeypatch.setattr("devops_cli.ai.client.factory.monotonic", lambda: next(ticks))


def test_a_request_records_the_time_of_its_model_request(
    model_fake: ModelFake, spend_ledger: SpendLedger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The record of a request holds the seconds between the start and the end of the model
    request on the monotonic clock, not the wall clock (#4504)."""
    model_fake.answer("First reply")
    _clock(monkeypatch, 10.0, 10.25)

    build_agent(task="chat", name="test_agent").run_sync("Hello")

    assert _durations(spend_ledger) == [0.25]


def test_each_request_of_a_run_records_its_own_duration(
    spend_ledger: SpendLedger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run of two model requests writes two records, and the second does not reuse the
    duration of the first (#4504)."""
    calls = 0

    def reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal calls
        calls += 1
        if calls == 1:
            return ModelResponse(parts=[ToolCallPart("lookup", {})])
        return ModelResponse(parts=[TextPart("done")])

    def lookup() -> str:
        return "found"

    agent = build_agent(FunctionModel(reply), tools=[lookup], name="test_agent")
    _clock(monkeypatch, 1.0, 1.2, 2.0, 2.5)

    agent.run_sync("Hello")

    assert [round(seconds, 4) for seconds in _durations(spend_ledger)] == [0.2, 0.5]


def test_a_failed_model_request_writes_no_record_and_the_next_request_is_timed_from_its_start(
    spend_ledger: SpendLedger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A model request that raises writes no record, and its start time does not carry to the
    next request (#4504)."""
    failing = True

    def reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if failing:
            raise RuntimeError("model down")
        return ModelResponse(parts=[TextPart("ok")])

    agent = build_agent(FunctionModel(reply), name="test_agent")
    _clock(monkeypatch, 5.0, 6.0, 7.5)
    with pytest.raises(RuntimeError, match="model down"):
        agent.run_sync("Hello")
    assert _durations(spend_ledger) == []

    failing = False
    agent.run_sync("Hello")

    assert _durations(spend_ledger) == [1.5]


def test_the_timed_record_keeps_the_fields_of_the_request(
    spend_ledger: SpendLedger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The record that holds the duration also holds the provider, model, token counts, cache-read
    tokens, request type and stage of the request (#4504)."""

    def reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(
            parts=[TextPart("ok")],
            usage=RequestUsage(input_tokens=100, cache_read_tokens=60, output_tokens=7),
        )

    _clock(monkeypatch, 0.0, 0.5)
    build_agent(
        FunctionModel(reply, model_name="timed-model"),
        request_type="chat_test",
        stage="analysis",
        name="test_agent",
    ).run_sync("Hi")

    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as conn:
        row = conn.execute(
            "SELECT model, prompt_tokens, completion_tokens, request_type, stage, duration_seconds "
            "FROM ai_spend_records"
        ).fetchone()
    assert row == ("timed-model", 100, 7, "chat_test", "analysis", 0.5)


def test_the_backend_report_averages_the_recorded_durations(spend_ledger: SpendLedger) -> None:
    """The mean duration of a backend is the mean of the durations of its records (#4504)."""
    for seconds in (0.1, 0.3):
        track_request_spend(
            provider="gateway",
            model="m",
            server="example.com",
            served_by="http://backend.example.com",
            duration_seconds=seconds,
            ledger=spend_ledger,
        )

    report = spend_ledger.get_lifetime_report()

    assert [backend.mean_duration_seconds for backend in report.backends] == [0.2]


def test_the_backend_report_counts_a_build_agent_request_with_a_served_by(
    spend_ledger: SpendLedger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The spend hook of `build_agent` passes `served_by`, so the backend breakdown counts the
    request and prices it at the gateway (#4716)."""
    from pydantic_ai.models.function import FunctionModel

    class Served(FunctionModel):
        served_by = "http://backend.example.com"

    def reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart("ok")], usage=RequestUsage(input_tokens=100))

    _clock(monkeypatch, 0.0, 0.5)
    build_agent(
        Served(reply, model_name="served-model"), request_type="chat_test", name="test_agent"
    ).run_sync("Hi")

    report = spend_ledger.get_lifetime_report()

    assert [(backend.served_by, backend.request_count) for backend in report.backends] == [
        ("http://backend.example.com", 1)
    ]


def test_build_agent_with_gateway_url_as_served_by_does_not_classify_as_local_spend(
    spend_ledger: SpendLedger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When a model's served_by points to the gateway endpoint, build_agent does not treat it as a local backend (#5867)."""

    class GatewayModel(FunctionModel):
        served_by = "http://llm-gateway.llm.svc.cluster.local:4000/v1"

    def reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(
            parts=[TextPart("ok")], usage=RequestUsage(input_tokens=100, output_tokens=20)
        )

    _clock(monkeypatch, 0.0, 0.5)
    build_agent(
        GatewayModel(reply, model_name="deepseek-v4.1-flash-1214"),
        request_type="chat_test",
        name="test_agent",
    ).run_sync("Hi")

    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as conn:
        row = conn.execute(
            "SELECT model, pricing_source, cost_usd, served_by FROM ai_spend_records WHERE model = 'deepseek-v4.1-flash-1214'"
        ).fetchone()

    assert row is not None
    assert row[1] != "local"
    assert row[2] > 0.0
    assert row[3] is None


@pytest.mark.parametrize("stream", [False, True], ids=["blocking", "stream"])
@pytest.mark.parametrize(
    ("header_model", "expected_served", "expected_cost"),
    [
        pytest.param(
            "openrouter/deepseek/deepseek-v4.1-flash",
            "openrouter/deepseek/deepseek-v4.1-flash",
            0.3,
            id="order-2-header",
        ),
        pytest.param(None, "deepseek-v4.1-flash-1214", 0.1, id="no-header-fallback"),
    ],
)
def test_build_agent_gateway_deployment_header_prices_and_keeps_answer_group(
    web: Any,
    spend_ledger: SpendLedger,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
    stream: bool,
    header_model: str | None,
    expected_served: str,
    expected_cost: float,
) -> None:
    """Agent runs capture `x-litellm-model-name` onto `GatewayCallModel` for ledger pricing while
    keeping the body model group on `devops_cli_ai_model_answers_total` (#6002)."""
    from collections.abc import AsyncIterable

    import httpx2

    from devops_cli.ai import pydantic_ai_bridge
    from devops_cli.config.settings import Settings
    from tests.support.llm_stream_fakes import SSE, completion_chunks

    group = "deepseek-v4.1-flash-1214"
    settings = Settings()
    settings.k8s.domain = "example.com"
    settings.ai.provider = "gateway"
    settings.ai.gateway_url = _GATEWAY_URL
    settings.ai.max_retries = 0
    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _s: "sk-test")

    headers = {"x-litellm-model-name": header_model} if header_model is not None else {}
    body = {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 0,
        "model": group,
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}
        ],
        "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0, "total_tokens": 1_000_000},
    }

    def serve(req: httpx2.Request) -> httpx2.Response:
        if not stream:
            return httpx2.Response(200, json=body, headers=headers)

        async def _chunks() -> Any:
            for frame in completion_chunks(body):
                yield frame

        return httpx2.Response(200, headers={**headers, "content-type": SSE}, content=_chunks())

    web.serve(serve)

    async def _drain(_ctx: Any, events: AsyncIterable[Any]) -> None:
        async for _ in events:
            pass

    agent = build_agent(group, settings=settings, name="test_agent")
    if stream:
        agent.run_sync("Hi", event_stream_handler=_drain)
    else:
        agent.run_sync("Hi")

    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as conn:
        row = conn.execute(
            "SELECT model, served_model, pricing_source, round(cost_usd, 6) FROM ai_spend_records"
        ).fetchone()
    assert row == (group, expected_served, "builtin:hosted_group_prices", expected_cost)
    assert otlp.points("devops_cli_ai_model_answers_total") == [
        (
            {
                "asked": group,
                "answered": group,
                "served": expected_served,
                "fallback": "false",
                "row": "other",
            },
            1,
        )
    ]


_GATEWAY_API_BASE = "http://ollama-48gib-fast.ollama.svc.cluster.local:11434"
_LOCAL_GROUP = "local/qwen3.8:27b"


def _configure_gateway(config: Callable[..., Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """Configure a gateway run against `_GATEWAY_URL`, with a test key and no retry."""
    from devops_cli.ai import pydantic_ai_bridge

    config(
        k8s={"domain": "example.com"},
        ai={"provider": "gateway", "gateway_url": _GATEWAY_URL, "max_retries": 0},
    )
    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _s: "sk-test")


def _serve_gateway_reply(web: Any, group: str, headers: dict[str, str], *, stream: bool) -> None:
    """Serve one gateway reply of `group` that carries `headers`, blocking or streamed."""
    import httpx2

    from tests.support.llm_stream_fakes import SSE, completion_chunks

    body = {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 0,
        "model": group,
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}
        ],
        "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0, "total_tokens": 1_000_000},
    }

    def serve(req: httpx2.Request) -> httpx2.Response:
        if not stream:
            return httpx2.Response(200, json=body, headers=headers)

        async def _chunks() -> Any:
            for frame in completion_chunks(body):
                yield frame

        return httpx2.Response(200, headers={**headers, "content-type": SSE}, content=_chunks())

    web.serve(serve)


async def _drain_events(_ctx: Any, events: Any) -> None:
    async for _ in events:
        pass


def _run_gateway_agent(group: str, *, stream: bool) -> None:
    """Run one agent turn on `group`, blocking or streamed."""
    agent = build_agent(group, name="test_agent")
    if stream:
        agent.run_sync("Hi", event_stream_handler=_drain_events)
    else:
        agent.run_sync("Hi")


def _spend_backend(ledger: SpendLedger) -> tuple[Any, ...]:
    """The `backend` and `served_by` columns of the one ledger row."""
    with contextlib.closing(sqlite3.connect(ledger.db_path)) as conn:
        row: tuple[Any, ...] = conn.execute(
            "SELECT backend, served_by FROM ai_spend_records"
        ).fetchone()
    return row


def _request_labels(otlp: FakeCollector) -> dict[str, str]:
    """The labels of the one `devops_cli_ai_requests_total` sample."""
    points = otlp.points("devops_cli_ai_requests_total")
    assert len(points) == 1
    labels: dict[str, str] = points[0][0]
    return labels


@pytest.mark.parametrize("stream", [False, True], ids=["blocking", "stream"])
def test_an_agent_gateway_call_names_the_backend_api_base_of_the_reply(
    web: Any,
    spend_ledger: SpendLedger,
    otlp: FakeCollector,
    config: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    stream: bool,
) -> None:
    """A gateway reply that names its backend api base records the host of that backend in the
    ledger row and on `devops_cli_ai_requests_total`, and the provider label stays `gateway`
    (#6497)."""
    _configure_gateway(config, monkeypatch)
    _serve_gateway_reply(
        web,
        _LOCAL_GROUP,
        {
            "x-litellm-model-api-base": _GATEWAY_API_BASE,
            "x-litellm-model-name": "ollama_chat/qwen3.8:27b",
        },
        stream=stream,
    )

    _run_gateway_agent(_LOCAL_GROUP, stream=stream)

    assert _spend_backend(spend_ledger) == ("ollama-48gib-fast", _GATEWAY_API_BASE)
    labels = _request_labels(otlp)
    assert (labels["backend"], labels["provider"]) == ("ollama-48gib-fast", "gateway")


@pytest.mark.parametrize("stream", [False, True], ids=["blocking", "stream"])
def test_an_agent_gateway_call_names_the_backend_api_base_with_no_deployment_model(
    web: Any,
    spend_ledger: SpendLedger,
    otlp: FakeCollector,
    config: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    stream: bool,
) -> None:
    """A gateway reply that names its backend api base and no deployment model still records the
    host of that backend, because the api base decides the backend (#6497)."""
    _configure_gateway(config, monkeypatch)
    _serve_gateway_reply(
        web, _LOCAL_GROUP, {"x-litellm-model-api-base": _GATEWAY_API_BASE}, stream=stream
    )

    _run_gateway_agent(_LOCAL_GROUP, stream=stream)

    assert _spend_backend(spend_ledger) == ("ollama-48gib-fast", _GATEWAY_API_BASE)
    labels = _request_labels(otlp)
    assert (labels["backend"], labels["provider"]) == ("ollama-48gib-fast", "gateway")


@pytest.mark.parametrize("stream", [False, True], ids=["blocking", "stream"])
def test_a_hosted_agent_gateway_call_keeps_its_provider_label(
    web: Any,
    spend_ledger: SpendLedger,
    otlp: FakeCollector,
    config: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    stream: bool,
) -> None:
    """A hosted gateway reply that names its deployment model and no api base records the provider
    segment of that model, so a bare model name is never guessed (#6497)."""
    group = "claude-sonnet-5-5"
    _configure_gateway(config, monkeypatch)
    _serve_gateway_reply(
        web,
        group,
        {"x-litellm-model-name": "openrouter/anthropic/claude-sonnet-5-5"},
        stream=stream,
    )

    _run_gateway_agent(group, stream=stream)

    assert _spend_backend(spend_ledger) == ("openrouter", None)
    labels = _request_labels(otlp)
    assert (labels["backend"], labels["provider"]) == ("openrouter", "gateway")


def test_build_agent_carries_style_request_once() -> None:
    """`build_agent` attaches the ASD-STE100 style request to agent instructions once (#5424)."""
    from devops_cli.ai.client.style_request import with_style_request
    from devops_cli.ai.task_loader import load_task_prompt

    style = load_task_prompt("style_ste100.md")
    seen: list[str] = []

    def reply(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.append(info.instructions or "")
        return ModelResponse(parts=[TextPart("ok")])

    model = FunctionModel(reply)
    build_agent(model, instructions="Base instructions", name="test_agent").run_sync("hi")
    build_agent(model, system_prompt="System prompt only", name="test_agent").run_sync("hi")
    build_agent(
        model, instructions=with_style_request("Already styled"), name="test_agent"
    ).run_sync("hi")
    build_agent(model, instructions=["First part"], name="test_agent").run_sync("hi")
    build_agent(model, instructions=[with_style_request("First part")], name="test_agent").run_sync(
        "hi"
    )

    assert seen[0] == with_style_request("Base instructions")
    assert style in seen[1]
    assert seen[2].count(style) == 1
    assert style in seen[3]
    assert seen[4].count(style) == 1
