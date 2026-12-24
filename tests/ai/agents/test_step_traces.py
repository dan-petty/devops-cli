"""`StepTraces` sends the steps of a long agent run in traces of their own (#11236)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import UsageLimits

from devops_cli.ai.agents.step_traces import StepTraces
from devops_cli.config.constants import CONST_AI_TRACE_MODEL_REQUESTS
from devops_cli.research.judge import build_judge_agent
from devops_cli.roadmap.phases.agent import _build_agent, _ToolLog
from devops_cli.roadmap.refine.refine_investigation import InvestigationTools, investigate
from devops_cli.roadmap.stage.stage_agent import StageRunLog, build_stage_agent
from devops_cli.telemetry.library_spans import install_library_spans
from devops_cli.telemetry.tracer import trace_span
from tests.support.fakes.model import ModelFake
from tests.support.fakes.otlp import ExportedSpan, FakeCollector


def _run(requests: int, *, runs: int = 1) -> None:
    """Run one agent `runs` times in a job span. Each run makes `requests` model requests, and
    each reply but the last calls a tool that opens an own span."""
    asked = 0

    def reply(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        nonlocal asked
        asked += 1
        if asked % requests:
            return ModelResponse(parts=[ToolCallPart("look", {})])
        return ModelResponse(parts=[TextPart("done")])

    agent = Agent(FunctionModel(reply), name="coder", capabilities=[StepTraces()])

    @agent.tool_plain
    def look() -> str:
        with trace_span("roadmap.lookup"):
            return "seen"

    install_library_spans()
    with trace_span("service.job"):
        for _ in range(runs):
            agent.run_sync("go", usage_limits=UsageLimits(request_limit=requests))


def _named(spans: list[ExportedSpan], name: str) -> list[ExportedSpan]:
    return [span for span in spans if span.name.split(" ")[0] == name]


def test_a_long_run_starts_a_linked_trace_for_each_group_of_model_requests(
    otlp: FakeCollector,
) -> None:
    """The trace of the job keeps the run span, and no trace holds more requests than the limit."""
    _run(2 * CONST_AI_TRACE_MODEL_REQUESTS + 1)

    spans = otlp.spans
    (job,), (run,) = _named(spans, "service.job"), _named(spans, "invoke_agent")
    assert {s.name for s in spans if s.trace_id == job.trace_id} == {"service.job", run.name}
    chats = Counter(span.trace_id for span in _named(spans, "chat"))
    assert sorted(chats.values()) == [
        1,
        CONST_AI_TRACE_MODEL_REQUESTS,
        CONST_AI_TRACE_MODEL_REQUESTS,
    ]
    roots = [span for span in _named(spans, "agent_step") if span.parent_span_id is None]
    assert {root.trace_id for root in roots} == set(chats)
    assert [root.links for root in roots] == [((run.trace_id, run.span_id),)] * 3


def test_a_tool_call_stays_in_the_trace_of_the_request_that_asked_for_it(
    otlp: FakeCollector,
) -> None:
    """Each tool span and the own span in it nest under a step of the trace of their request."""
    _run(3)

    by_id = {span.span_id: span for span in otlp.spans}
    (chat_trace,) = {span.trace_id for span in _named(otlp.spans, "chat")}
    lookups = _named(otlp.spans, "roadmap.lookup")
    assert len(lookups) == 2
    for lookup in lookups:
        tool = by_id[lookup.parent_span_id or ""]
        assert (tool.name, tool.trace_id) == ("execute_tool look", chat_trace)
        assert by_id[tool.parent_span_id or ""].name == "agent_step"


def test_each_run_of_one_agent_counts_its_own_requests(otlp: FakeCollector) -> None:
    """Two runs of one agent share no trace, so each group links to the span of its own run."""
    _run(2, runs=2)

    runs = {(span.trace_id, span.span_id) for span in _named(otlp.spans, "invoke_agent")}
    roots = [span for span in _named(otlp.spans, "agent_step") if span.parent_span_id is None]
    assert len(runs) == len(roots) == 2
    assert {link for root in roots for link in root.links} == runs


def test_a_run_with_no_telemetry_ends_as_usual() -> None:
    """With no instrumentation there is no run span to link to, and the run goes on."""
    agent = Agent(
        FunctionModel(lambda _messages, _info: ModelResponse(parts=[TextPart("done")])),
        name="coder",
        capabilities=[StepTraces()],
    )

    assert agent.run_sync("go").output == "done"


class _Reply(BaseModel):
    summary: str


def _implement(folder: Path) -> None:
    env = {"HOME": str(folder)}
    model = TestModel(call_tools=[])
    _build_agent(model, folder, env, 200_000, _ToolLog(), "implement").run_sync("go")


def _stage(folder: Path) -> None:
    build_stage_agent(
        TestModel(call_tools=[]),
        folder,
        env={"HOME": str(folder)},
        instructions="Plan the item.",
        window=200_000,
        log=StageRunLog(),
    ).run_sync("go")


def _investigation(folder: Path) -> None:
    tools = InvestigationTools(source=folder, sha="0" * 40)
    investigate(TestModel(call_tools=[]), "Read.", "{}", tools, _Reply, name="refine")


def _research_judge(_folder: Path) -> None:
    corpus: Any = None  # The model calls no tool, so nothing reads the corpus.
    build_judge_agent(TestModel(call_tools=[]), corpus).run_sync("go")


@pytest.mark.parametrize("run", [_implement, _stage, _investigation, _research_judge])
def test_the_model_requests_of_each_agent_with_a_tool_loop_leave_the_trace_of_the_job(
    run: Callable[[Path], None], tmp_path: Path, otlp: FakeCollector
) -> None:
    """The agents of implement and fix-checks, of stage, of each investigation and of the research
    judge have `StepTraces`."""
    install_library_spans()
    with trace_span("service.job"):
        run(tmp_path)

    (job,), (agent,) = _named(otlp.spans, "service.job"), _named(otlp.spans, "invoke_agent")
    chats = _named(otlp.spans, "chat")
    assert agent.trace_id == job.trace_id
    assert chats
    assert job.trace_id not in {chat.trace_id for chat in chats}


def test_the_turns_of_a_chat_leave_the_trace_of_the_session(
    cli: Callable[..., Any], model_fake: ModelFake, otlp: FakeCollector
) -> None:
    """A long session does not fill one trace: each turn of `devops ai chat` starts its own."""
    model_fake.answer("reply")
    install_library_spans()

    cli("ai", "chat", "--no-tools", "--no-rag", "--no-prewarm", input="p1\np2\nexit\n")

    (session,) = _named(otlp.spans, "ai.chat")
    turns = {span.trace_id for span in _named(otlp.spans, "chat")}
    assert len(turns) == 2
    assert session.trace_id not in turns
