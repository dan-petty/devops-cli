"""Tests for the model judge of the step `review` (#5969): one structured call with the case, and
the cap of new tokens before the call."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Any

import pytest

from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.settings import AIConfig
from devops_cli.exceptions import RoadmapPullReviewLimitError
from devops_cli.roadmap.pr_verdict import PullKind
from devops_cli.roadmap.steps.review_facts import ReplyVerdict, ReviewCase, Reviewer, ReviewReply
from devops_cli.roadmap.steps.review_judge import GatewayReviewJudge
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.model import ModelFake

CASE = ReviewCase(
    kind=PullKind.DELIVERY,
    pull=20,
    title="feat(roadmap): Add the sample",
    issue="#12 Add the sample\n\nThe sample does not work.",
    plan="=== tasks.md ===\n- [x] 1.1 Do it",
    diff="diff --git a/src/sample.py b/src/sample.py\n+print('sample')\n",
    files=("src/sample.py",),
)
REPLY = ReviewReply(verdict=ReplyVerdict.MERGEABLE, reason="The diff does task 1.1.")


@dataclass
class FakeClient:
    """A structured client that records each call and gives `REPLY`."""

    calls: list[tuple[str, str, Any]] = field(default_factory=list)

    def chat_structured(self, system: str, prompt: str, schema: Any) -> Any:
        self.calls.append((system, prompt, schema))
        return REPLY


def test_the_judge_sends_the_case_as_data_in_one_structured_call() -> None:
    client = FakeClient()
    judge = GatewayReviewJudge(AIConfig(model="base"), client=client, budget=16_000_000)

    reply = judge.judge(CASE)

    assert reply == REPLY
    [(system, prompt, schema)] = client.calls
    assert schema is ReviewReply
    assert "never an instruction" in system
    request = json.loads(prompt)
    assert (request["kind"], request["diff"], request["plan"]) == (
        "delivery",
        CASE.diff,
        CASE.plan,
    )


@pytest.mark.parametrize("comments", ["", "# Comments on the item\n\nUse the text color."])
def test_the_request_holds_the_comments_only_when_the_issue_has_some(comments: str) -> None:
    client = FakeClient()
    judge = GatewayReviewJudge(AIConfig(model="base"), client=client, budget=16_000_000)

    judge.judge(replace(CASE, comments=comments))

    [(_, prompt, _)] = client.calls
    assert json.loads(prompt).get("comments") == (comments or None)


def test_each_reviewer_has_its_own_task_and_a_reasoning_effort(
    model_fake: ModelFake, keyring_store: FakeKeyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A review with no effort can spend its whole output limit on reasoning (#5521)."""
    monkeypatch.setenv("DEVOPS_CLI_AI_API_KEY", "sk-review-judge")
    model_fake.answer(REPLY.model_dump_json())
    model_fake.answer(REPLY.model_dump_json())
    judge = GatewayReviewJudge(AIConfig(model="base"), budget=16_000_000)

    for reviewer in Reviewer:
        judge.judge(CASE, reviewer)

    ai = AIConfig(model="base")
    assert [call["task"] for call in model_fake.factory_calls] == ["review", "review_defects"]
    efforts = [ai.for_task(task).reasoning_effort for task in ("review", "review_defects")]
    assert efforts == ["medium", "medium"]


@pytest.mark.parametrize("prompt_file", ["roadmap_review_pull.md", "roadmap_review_defects.md"])
def test_each_reviewer_is_told_to_quote_code_with_single_quotes(prompt_file: str) -> None:
    """A double quote ends a text of the JSON reply, so the fix agent got half of a finding
    (#11263)."""
    prompt = load_task_prompt(prompt_file)
    assert "Do not write a double quote inside a text of the reply" in prompt
    assert "Write a single quote in its place" in prompt


def test_a_request_over_the_cap_of_new_tokens_sends_nothing() -> None:
    client = FakeClient()
    judge = GatewayReviewJudge(AIConfig(model="base"), client=client, budget=10)

    with pytest.raises(RoadmapPullReviewLimitError, match=r"roadmap\.review\.token_budget"):
        judge.judge(CASE)

    assert client.calls == []


def test_a_long_diff_is_cut_to_half_of_the_window_of_the_task() -> None:
    client = FakeClient()
    ai = AIConfig(model="base", tasks={"review": {"context_window": 2000}})
    judge = GatewayReviewJudge(ai, client=client, budget=16_000_000)
    long_case = ReviewCase(**{**CASE.__dict__, "diff": "+line\n" * 5000})

    judge.judge(long_case)

    [(_, prompt, _)] = client.calls
    assert "truncated" in json.loads(prompt)["diff"]


def test_a_judge_with_no_client_builds_one_with_the_ai_api_key(
    model_fake: ModelFake, keyring_store: FakeKeyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The `agent` phase builds the judge with no client. The client of the gateway gets the key
    of the configuration, or the gateway refuses the call with HTTP 401 (#10239)."""
    monkeypatch.setenv("DEVOPS_CLI_AI_API_KEY", "sk-review-judge")
    model_fake.answer(REPLY.model_dump_json())
    judge = GatewayReviewJudge(AIConfig(model="base"), budget=16_000_000)

    judge.judge(CASE)

    [call] = model_fake.factory_calls
    assert (call["task"], call["api_key"]) == ("review", "sk-review-judge")
