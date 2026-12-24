"""Which replies that end at the output token limit `CutReplyRetry` asks for again (#10902)."""

from __future__ import annotations

import pytest
from pydantic_ai import Agent
from pydantic_ai.exceptions import OutputTokenLimitExceeded
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    ModelResponsePart,
    TextPart,
    ThinkingPart,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from devops_cli.ai.models.gateway import CutReplyRetry

_JSON = '{"title": "done", "nested": {"score": 7}}'


@pytest.mark.parametrize(
    ("parts", "requests"),
    [
        pytest.param([TextPart(f"{_JSON}  ")], 1, id="json"),
        pytest.param([TextPart(f"```json\n{_JSON}\n```")], 1, id="fenced-json"),
        pytest.param([ToolCallPart("look", '{"path": "a"}')], 1, id="call"),
        pytest.param([ToolCallPart("look", {"path": "a"})], 1, id="call-with-parsed-arguments"),
        pytest.param([ThinkingPart("loop")], 2, id="thinking-only"),
        pytest.param([TextPart("The title is")], 2, id="prose"),
        pytest.param([TextPart(_JSON[:-1])], 2, id="cut-json"),
        pytest.param([TextPart("[" * 200_000)], 2, id="deep-nesting"),
        pytest.param([ToolCallPart("look", '{"path": ')], 2, id="cut-call"),
        pytest.param([ToolCallPart("look", "")], 2, id="call-with-no-arguments"),
        pytest.param(
            [ToolCallPart("look", '{"path": "a"}'), ToolCallPart("look", '{"pa')], 2, id="one-cut"
        ),
    ],
)
def test_only_a_reply_with_no_complete_answer_is_asked_for_again(
    parts: list[ModelResponsePart], requests: int
) -> None:
    """The first step takes 1 request for a complete reply and 2 for a cut one."""
    steps: list[int] = []

    def reply(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        steps.append(len(messages))
        if len(steps) == 1:
            return ModelResponse(parts=parts, finish_reason="length")
        return ModelResponse(parts=[TextPart("Second reply")])

    agent = Agent(FunctionModel(reply), capabilities=[CutReplyRetry()])

    @agent.tool_plain
    def look(path: str) -> str:
        return path

    agent.run_sync("Hello")

    assert steps.count(1) == requests


def test_a_step_takes_at_most_two_cut_replies() -> None:
    """The run fails with the error of pydantic-ai when the limit cuts the second reply too."""
    asked: list[int] = []

    def reply(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        asked.append(len(messages))
        return ModelResponse(parts=[ThinkingPart("loop")], finish_reason="length")

    with pytest.raises(OutputTokenLimitExceeded, match="token limit"):
        Agent(FunctionModel(reply), capabilities=[CutReplyRetry()]).run_sync("Hello")

    assert asked == [1, 1]
