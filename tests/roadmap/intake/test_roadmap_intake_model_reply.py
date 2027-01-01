"""The reply of the model to intake: its schema, an invalid answer, and the model that the intake
task uses (#1335).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import anyio
import httpx2
import pytest
from pydantic import ValidationError
from pydantic_ai import Agent

from devops_cli.ai.client.models import AIClientError, StructuredOutputValidationError
from devops_cli.config.settings import AIConfig, RoadmapIntakeConfig
from devops_cli.exceptions import RoadmapTimeBudgetError
from devops_cli.exceptions.ai import ModelGatewayUnreachableError
from devops_cli.roadmap.intake.intake import (
    Outcome,
    apply_intake,
    plan_intake,
    render_intake,
)
from devops_cli.roadmap.intake.intake_model import (
    GatewayIntakeModel,
    ModelProposal,
    ProposalRequest,
)
from tests.support.embedding_replies import gateway_config, gateway_reply, serve
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.model import ModelFake
from tests.support.llm_stream_fakes import serve_llm
from tests.support.roadmap_intake import DEFAULT_PROPOSAL, REPO, Embedder, FakeModel, Roadmap


def test_a_proposal_with_a_value_off_its_list_is_skipped_and_writes_nothing(
    roadmap: Roadmap,
) -> None:
    number = roadmap.issue("feat: odd")
    plan = roadmap.plan(FakeModel(proposals={"feat: odd": {"value": "Enormous"}}))
    (decision,) = plan.decisions
    assert (decision.outcome, decision.subject.number, plan.has_writes) == (
        Outcome.SKIP,
        number,
        False,
    )


@dataclass
class _SchemaClient:
    """Answers each proposal request with `DEFAULT_PROPOSAL`, and records the reply schema."""

    schemas: list[type[ModelProposal]] = field(default_factory=list)

    def chat_structured(
        self, system: str, prompt: str, schema: type[ModelProposal], **_: Any
    ) -> ModelProposal:
        self.schemas.append(schema)
        return schema.model_validate(DEFAULT_PROPOSAL)


def _reply_schema(types: tuple[str, ...]) -> type[ModelProposal]:
    """The reply schema that intake sends with a proposal request for `types`."""
    client = _SchemaClient()
    GatewayIntakeModel(AIConfig(), client=client).propose(
        ProposalRequest(title="t", body="b", shortlist=(), types=types)
    )
    return client.schemas[0]


def test_the_reply_schema_lists_the_values_of_each_fixed_field() -> None:
    """The model's structured output keeps to the schema's enums, so it cannot leave `type`
    empty or name a value off its list (#2370)."""
    schema = _reply_schema(("type/bug", "type/feature")).model_json_schema()

    fixed = ("type", "priority", "value", "effort")
    assert (
        {name: schema["properties"][name].get("enum") for name in fixed},
        set(fixed) <= set(schema["required"]),
    ) == (
        {
            "type": ["type/bug", "type/feature"],
            "priority": ["P0-Critical", "P1-High", "P2-Medium", "P3-Low"],
            "value": ["High", "Medium", "Low"],
            "effort": ["High", "Medium", "Low"],
        },
        True,
    )


def test_the_reply_schema_refuses_an_empty_type() -> None:
    schema = _reply_schema(("type/bug", "type/feature"))

    with pytest.raises(ValidationError) as caught:
        schema.model_validate({**DEFAULT_PROPOSAL, "type": ""})

    assert [error["loc"] for error in caught.value.errors()] == [("type",)]


def test_the_reply_schema_requires_priority_facts_with_known_criteria() -> None:
    """The reply schema requires priority_facts and constrains criterion to the written keys (#9557)."""
    from devops_cli.roadmap.intake.priority import PRIORITY_FACT_KEYS

    schema_cls = _reply_schema(("type/bug", "type/feature"))
    json_schema = schema_cls.model_json_schema()

    assert "priority_facts" in json_schema["required"]
    fact_defs = [
        defn
        for defn in json_schema.get("$defs", {}).values()
        if "criterion" in defn.get("properties", {})
    ]
    assert len(fact_defs) == 1
    assert fact_defs[0]["properties"]["criterion"]["enum"] == list(PRIORITY_FACT_KEYS)

    with pytest.raises(ValidationError) as caught:
        schema_cls.model_validate(
            {
                **DEFAULT_PROPOSAL,
                "priority_facts": [{"criterion": "made_up", "quote": "some quote"}],
            }
        )
    assert any(error["loc"][:1] == ("priority_facts",) for error in caught.value.errors())


def test_a_request_with_no_types_keeps_type_as_free_text() -> None:
    schema = _reply_schema(()).model_json_schema()

    assert schema["properties"]["type"] == {"default": "", "title": "Type", "type": "string"}


def test_a_model_answer_that_fails_validation_skips_only_its_candidate(roadmap: Roadmap) -> None:
    """A model that answers, but not in the schema, is not an unreachable gateway: that one
    candidate is skipped with the reason, and the others are placed."""

    class Client:
        def chat_structured(
            self, system: str, prompt: str, schema: type[ModelProposal], **_: Any
        ) -> ModelProposal:
            if "feat: garbled" in prompt:
                raise StructuredOutputValidationError("Response validation failed after 3 tries")
            return schema.model_validate(DEFAULT_PROPOSAL)

    model = GatewayIntakeModel(AIConfig(), embedder=Embedder(), client=Client())
    garbled = roadmap.issue("feat: garbled")
    fine = roadmap.issue("feat: fine")
    plan = plan_intake(roadmap.store, repo=REPO, model=model)
    apply_intake(roadmap.store, plan, repo=REPO)
    skipped = plan.decisions[0]
    assert (
        [d.outcome for d in plan.decisions],
        "Response validation failed" in skipped.reason,
        roadmap.store.item(garbled),
        roadmap.fields(fine)[1],
    ) == ([Outcome.SKIP, Outcome.PLACE], True, None, "P2-Medium")


def test_an_off_list_proposal_skips_its_candidate_after_one_model_call(roadmap: Roadmap) -> None:
    """The reply schema keeps the gateway model's values on their lists (#2370), and
    `chat_structured` asks again when a reply breaks it, so intake asks once: a proposal that
    still names a value off its list skips the candidate with the problem in the report."""
    issue = roadmap.issue("A bad type")
    model = FakeModel(proposals={"A bad type": {"type": "type/perf"}})

    plan = roadmap.plan(model)
    apply_intake(roadmap.store, plan, repo=REPO)

    (decision,) = plan.decisions
    assert (
        decision.outcome,
        len(model.requests),
        "type 'type/perf' is not one of" in decision.reason,
        "type 'type/perf' is not one of" in render_intake(plan, repo=REPO),
        roadmap.store.item(issue),
    ) == (Outcome.SKIP, 1, True, True, None)


def test_intake_proposal_uses_the_intake_task_model_or_falls_back_to_ai_model(
    model_fake: ModelFake,
) -> None:
    """Intake uses ai.tasks.intake model when set; when unset, it falls back to ai.model, and
    the old task `triage` moves it no more (#5903)."""
    from devops_cli.config.settings import AIConfig, AITaskOverride, AITasksConfig
    from devops_cli.roadmap.intake.intake_model import GatewayIntakeModel

    request = ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",))
    model_fake.answer(json.dumps(DEFAULT_PROPOSAL))

    # 1. Only the old triage task: falls back to ai.model
    ai_unset = AIConfig(
        model="base-chat-model",
        tasks=AITasksConfig(triage=AITaskOverride(model="devops-triage")),
    )
    GatewayIntakeModel(ai_unset, embedder=Embedder()).propose(request)
    # 2. Set intake task: uses intake.model
    ai_set = AIConfig(
        model="base-chat-model",
        tasks=AITasksConfig(intake=AITaskOverride(model="intake-model")),
    )
    GatewayIntakeModel(ai_set, embedder=Embedder()).propose(request)

    assert [(call["task"], call["config"].model) for call in model_fake.factory_calls] == [
        ("intake", "base-chat-model"),
        ("intake", "intake-model"),
    ]


def test_intake_time_limit_defaults() -> None:
    """`roadmap.intake` defaults hold `call_timeout_s=110`, `max_attempts=2`, `backoff_s=2`, and
    `total_timeout_s=120`, all positive (#8395, #12389)."""
    cfg = RoadmapIntakeConfig()
    values = (cfg.call_timeout_s, cfg.max_attempts, cfg.backoff_s, cfg.total_timeout_s)
    assert values == (110, 2, 2, 120)
    assert all(value > 0 for value in values)


def test_proposal_call_passes_configured_timeout() -> None:
    """`GatewayIntakeModel.propose` passes `call_timeout_s` as `timeout` to `chat_structured`."""

    @dataclass
    class _TimeoutRecordingClient:
        timeouts: list[float | None] = field(default_factory=list)

        def chat_structured(
            self,
            system: str,
            prompt: str,
            schema: type[ModelProposal],
            *,
            timeout: float | None = None,
        ) -> ModelProposal:
            self.timeouts.append(timeout)
            return schema.model_validate(DEFAULT_PROPOSAL)

    client = _TimeoutRecordingClient()
    cfg = RoadmapIntakeConfig()
    model = GatewayIntakeModel(AIConfig(), client=client, config=cfg)
    model.propose(ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",)))
    assert client.timeouts == [cfg.call_timeout_s]


def test_proposal_timeout_names_propose_phase(clock: ClockFake) -> None:
    """A proposal call that times out raises `ModelGatewayUnreachableError` naming `propose`."""

    @dataclass
    class _TimedOutClient:
        attempts: int = 0

        def chat_structured(
            self,
            system: str,
            prompt: str,
            schema: type[ModelProposal],
            *,
            timeout: float | None = None,
        ) -> ModelProposal:
            self.attempts += 1
            raise AIClientError("gateway timed out", timed_out=True)

    client = _TimedOutClient()
    model = GatewayIntakeModel(AIConfig(), client=client)
    with pytest.raises(ModelGatewayUnreachableError) as caught:
        model.propose(ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",)))

    assert "propose" in str(caught.value).lower()
    assert (client.attempts, clock.waits) == (1, [])


def test_embed_failure_names_embed_phase() -> None:
    """An embed failure raises `ModelGatewayUnreachableError` holding `embed` (#8395)."""

    class _TimeoutEmbedder:
        def embed_texts(self, texts: list[str], *, is_query: bool = False) -> list[list[float]]:
            raise TimeoutError("request timed out")

    model = GatewayIntakeModel(AIConfig(), embedder=_TimeoutEmbedder())
    with pytest.raises(ModelGatewayUnreachableError) as caught:
        model.embed(["issue title"])

    assert "embed" in str(caught.value).lower()


def test_the_comparison_of_intake_waits_for_the_rate_limit_of_the_gateway(
    clock: ClockFake, web: WebFake
) -> None:
    """The engine that intake builds waits one rate-limit window and sends the batch again."""
    sent = serve(web, lambda _request: httpx2.Response(429), gateway_reply)

    vectors = GatewayIntakeModel(gateway_config(), api_key="sk-gateway").embed(["issue title"])

    assert (len(sent), clock.waits, vectors) == (2, [60.0], [[0.5] * 4])


def test_proposal_retries_retryable_5xx_after_backoff_then_succeeds(clock: ClockFake) -> None:
    """A retryable gateway 5xx retries once after `backoff_s` via `clock.sleep` (#8395)."""

    @dataclass
    class _FlakyClient:
        attempts: int = 0

        def chat_structured(
            self,
            system: str,
            prompt: str,
            schema: type[ModelProposal],
            *,
            timeout: float | None = None,
        ) -> ModelProposal:
            self.attempts += 1
            if self.attempts == 1:
                raise AIClientError("unavailable", status=503)
            return schema.model_validate(DEFAULT_PROPOSAL)

    cfg = RoadmapIntakeConfig()
    client = _FlakyClient()
    model = GatewayIntakeModel(AIConfig(), client=client, config=cfg)
    result = model.propose(
        ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",))
    )

    assert (client.attempts, clock.waits, result.priority) == (
        2,
        [float(cfg.backoff_s)],
        DEFAULT_PROPOSAL["priority"],
    )


def test_proposal_retry_after_a_slow_failure_ends_inside_the_total_budget(
    clock: ClockFake,
) -> None:
    """A retryable 5xx after 60 s gives the retry only the rest of `total_timeout_s` (#12389)."""

    @dataclass
    class _SlowFlakyClient:
        attempts: int = 0
        timeouts: list[float | None] = field(default_factory=list)

        def chat_structured(
            self,
            system: str,
            prompt: str,
            schema: type[ModelProposal],
            *,
            timeout: float | None = None,
        ) -> ModelProposal:
            self.attempts += 1
            self.timeouts.append(timeout)
            if self.attempts == 1:
                clock.shift(60.0)
                raise AIClientError("unavailable", status=503)
            clock.shift(1.0)
            return schema.model_validate(DEFAULT_PROPOSAL)

    cfg = RoadmapIntakeConfig()
    client = _SlowFlakyClient()
    model = GatewayIntakeModel(AIConfig(), client=client, config=cfg)
    started = clock.monotonic()
    model.propose(ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",)))

    assert client.timeouts == [110, 58.0]
    assert clock.monotonic() - started < cfg.total_timeout_s


def test_proposal_retry_after_a_slow_server_error_gets_the_short_remainder(
    clock: ClockFake,
) -> None:
    """A retryable 503 after 108 s gives the retry at most the 10 s left of `total_timeout_s` (#12389)."""

    @dataclass
    class _VerySlowFlakyClient:
        attempts: int = 0
        timeouts: list[float | None] = field(default_factory=list)

        def chat_structured(
            self,
            system: str,
            prompt: str,
            schema: type[ModelProposal],
            *,
            timeout: float | None = None,
        ) -> ModelProposal:
            self.attempts += 1
            self.timeouts.append(timeout)
            if self.attempts == 1:
                clock.shift(108.0)
                raise AIClientError("unavailable", status=503)
            return schema.model_validate(DEFAULT_PROPOSAL)

    cfg = RoadmapIntakeConfig()
    client = _VerySlowFlakyClient()
    model = GatewayIntakeModel(AIConfig(), client=client, config=cfg)
    model.propose(ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",)))

    assert client.timeouts[0] == 110
    assert client.timeouts[1] is not None
    assert client.timeouts[1] <= 10


def test_a_budget_that_ends_between_its_reads_does_not_pass_a_zero_timeout(
    clock: ClockFake,
) -> None:
    """A budget that ends while `_call_propose` reads it must not pass timeout 0.0, which
    `chat_structured` reads as no timeout and replaces with the 3600 s default (#12389)."""

    @dataclass
    class _RecordingClient:
        timeouts: list[float | None] = field(default_factory=list)

        def chat_structured(
            self,
            system: str,
            prompt: str,
            schema: type[ModelProposal],
            *,
            timeout: float | None = None,
        ) -> ModelProposal:
            self.timeouts.append(timeout)
            return schema.model_validate(DEFAULT_PROPOSAL)

    cfg = RoadmapIntakeConfig()
    client = _RecordingClient()
    model = GatewayIntakeModel(AIConfig(), client=client, config=cfg)
    readings = 0

    def _end_the_budget_after_the_spent_check() -> None:
        nonlocal readings
        readings += 1
        if readings == 2:
            clock.shift(cfg.total_timeout_s)

    clock.after_each_reading(_end_the_budget_after_the_spent_check)
    model.propose(ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",)))

    assert client.timeouts == [cfg.call_timeout_s]


def test_proposal_retry_limit_raises_with_phase_and_status(clock: ClockFake) -> None:
    """Repeated retryable 5xx stops at `max_attempts` and names `propose` and status (#8395)."""

    @dataclass
    class _FailingClient:
        attempts: int = 0

        def chat_structured(
            self,
            system: str,
            prompt: str,
            schema: type[ModelProposal],
            *,
            timeout: float | None = None,
        ) -> ModelProposal:
            self.attempts += 1
            raise AIClientError("unavailable", status=503)

    cfg = RoadmapIntakeConfig()
    client = _FailingClient()
    model = GatewayIntakeModel(AIConfig(), client=client, config=cfg)
    with pytest.raises(ModelGatewayUnreachableError) as caught:
        model.propose(ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",)))

    msg = str(caught.value).lower()
    assert client.attempts == cfg.max_attempts
    assert "propose" in msg
    assert "503" in msg


def test_a_lasting_rate_limit_ends_a_proposal_inside_its_total_timeout(
    web: WebFake, clock: ClockFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The wait for the request limit of the gateway stays inside `call_timeout_s`. So a proposal
    under a lasting HTTP 429 ends inside `total_timeout_s`, and its error names the status and not
    a spent budget (#11247).

    The test uses the default limits of `roadmap.intake`: the call bound of 110 s takes one wait
    of 60 s, and the second call gets only the rest of `total_timeout_s` (#12389)."""
    # The rate-limit capability reads its deadline from `anyio.current_time`, so the fake clock
    # must drive that clock too.
    loop_time = anyio.current_time
    monkeypatch.setattr(anyio, "current_time", lambda: loop_time() + sum(clock.waits))
    limited = {"error": {"message": "Limit type: requests. Current limit: 120"}}
    sent = serve_llm(
        web, lambda _r: httpx2.Response(429, headers={"retry-after": "60"}, json=limited)
    )
    ai = AIConfig(provider="gateway", gateway_url="http://example.com:4000", model="devops-coder")
    cfg = RoadmapIntakeConfig()
    model = GatewayIntakeModel(ai, api_key="sk-test", config=cfg)
    started = clock.monotonic()

    with (
        Agent.using_sleep(clock.sleep_async),
        pytest.raises(ModelGatewayUnreachableError, match=r"propose .*HTTP 429"),
    ):
        model.propose(ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",)))

    assert len(sent) == 3
    assert clock.monotonic() - started < cfg.total_timeout_s


def test_a_slow_embed_spends_no_proposal_budget(clock: ClockFake) -> None:
    """`embed` that takes more than `total_timeout_s` leaves the budget of `propose` equal (#11229)."""

    class _SlowEmbedder:
        def embed_texts(self, texts: list[str], *, is_query: bool = False) -> list[list[float]]:
            clock.shift(200.0)
            return [[1.0, 0.0] for _ in texts]

    @dataclass
    class _Client:
        called: bool = False

        def chat_structured(
            self,
            system: str,
            prompt: str,
            schema: type[ModelProposal],
            *,
            timeout: float | None = None,
        ) -> ModelProposal:
            self.called = True
            return schema.model_validate(DEFAULT_PROPOSAL)

    cfg = RoadmapIntakeConfig(total_timeout_s=120)
    client = _Client()
    model = GatewayIntakeModel(AIConfig(), embedder=_SlowEmbedder(), client=client, config=cfg)
    model.embed(["one"])

    result = model.propose(
        ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",))
    )

    assert (client.called, result.priority) == (True, DEFAULT_PROPOSAL["priority"])


def test_each_candidate_of_a_round_gets_its_own_total_timeout(clock: ClockFake) -> None:
    """A model that serves many proposals does not run out of `total_timeout_s` for the round: each
    proposal below the limit succeeds, however many follow it (#8395)."""

    @dataclass
    class _SlowClient:
        calls: int = 0

        def chat_structured(
            self,
            system: str,
            prompt: str,
            schema: type[ModelProposal],
            *,
            timeout: float | None = None,
        ) -> ModelProposal:
            self.calls += 1
            clock.shift(60.0)
            return schema.model_validate(DEFAULT_PROPOSAL)

    client = _SlowClient()
    model = GatewayIntakeModel(
        AIConfig(), client=client, config=RoadmapIntakeConfig(total_timeout_s=120)
    )
    request = ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",))

    for _ in range(5):
        model.propose(request)

    assert client.calls == 5


def test_the_retries_of_one_proposal_stop_at_the_total_timeout(clock: ClockFake) -> None:
    """A proposal whose failed attempts spend `total_timeout_s` does not start another (#8395)."""

    @dataclass
    class _SlowFailingClient:
        calls: int = 0

        def chat_structured(
            self,
            system: str,
            prompt: str,
            schema: type[ModelProposal],
            *,
            timeout: float | None = None,
        ) -> ModelProposal:
            self.calls += 1
            clock.shift(60.0)
            raise AIClientError("unavailable", status=503)

    client = _SlowFailingClient()
    cfg = RoadmapIntakeConfig(total_timeout_s=60, max_attempts=3)
    model = GatewayIntakeModel(AIConfig(), client=client, config=cfg)

    with pytest.raises(RoadmapTimeBudgetError, match=r"roadmap\.intake\.total_timeout_s"):
        model.propose(ProposalRequest(title="t", body="b", shortlist=(), types=("type/feature",)))

    assert client.calls == 1
