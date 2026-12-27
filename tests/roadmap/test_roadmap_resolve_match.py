"""Tests for the match judge of the resolve gold set and its planted pairs (#11650)."""

from __future__ import annotations

import contextlib
import sqlite3
from typing import TYPE_CHECKING, Any

import pytest
from pydantic_ai.exceptions import ModelConnectionError, ModelHTTPError

from devops_cli.ai.client.models import AIClientError
from devops_cli.roadmap.resolve_answer import SpendCap, SpendCapReachedError
from devops_cli.roadmap.resolve_match import (
    PLANTED_PAIRS,
    MatchVerdict,
    PairKind,
    judge_match,
    wrong_planted_pairs,
)
from tests.support.fakes.model import ModelAnswer, ModelFake
from tests.support.resolve_gold import judge_reply, right_verdict

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from devops_cli.ai.spend.ledger import SpendLedger


class _HostedModel(ModelFake):
    """A model fake at a hosted endpoint, so its calls have a price."""

    base_url = "https://llm.example.com/v1"


def _judge(model: Any, cap: SpendCap | None = None) -> MatchVerdict:
    return judge_match(
        model,
        cap or SpendCap(limit_usd=1.0),
        question="Which limit applies?",
        answer="Three retries apply, one after the other.",
        gold="Three retries apply.",
    )


def test_the_planted_pairs_hold_a_match_and_each_kind_of_difference() -> None:
    assert {pair.kind: pair.matches for pair in PLANTED_PAIRS} == {
        PairKind.SAME: True,
        PairKind.MORE_DETAIL: True,
        PairKind.OPPOSITE: False,
        PairKind.OTHER_SUBJECT: False,
    }
    assert all(pair.answer != pair.gold for pair in PLANTED_PAIRS)


def test_the_pair_of_adr_0043_is_a_planted_pair_that_says_the_same() -> None:
    """The refutation prompt refused this answer of the second live run, and it says the same."""
    (pair,) = (pair for pair in PLANTED_PAIRS if pair.kind is PairKind.SAME)

    assert pair.question == "Which record is the merge-gate record?"
    assert pair.answer.endswith("It holds the live merge-gate rules.")
    assert pair.gold.endswith("It holds the required checks.")


def test_the_pair_with_more_detail_holds_a_detail_that_its_gold_answer_leaves_out() -> None:
    """A judge that permits no detail must get this pair wrong."""
    (pair,) = (pair for pair in PLANTED_PAIRS if pair.kind is PairKind.MORE_DETAIL)

    details = ("(OWNER, MEMBER, COLLABORATOR)", "refine approval")
    assert [(detail in pair.answer, detail in pair.gold) for detail in details] == [
        (True, False)
    ] * len(details)


def test_a_judge_with_no_fault_gets_no_planted_pair_wrong() -> None:
    assert wrong_planted_pairs(lambda q, a, g: MatchVerdict(right_verdict(q, a, g), "")) == ()


@pytest.mark.parametrize("matched", [True, False])
def test_a_judge_with_one_verdict_for_all_gets_the_pairs_of_the_other_verdict_wrong(
    matched: bool,
) -> None:
    wrong = wrong_planted_pairs(lambda *_texts: MatchVerdict(matched, "The reason."))

    names = ("opposite", "other subject") if matched else ("same", "more detail")
    assert wrong == tuple(f"{name} (The reason.)" for name in names)


@pytest.mark.parametrize("matched", [True, False])
def test_the_match_judge_compares_the_answer_with_the_gold_answer_of_the_question(
    model_fake: ModelFake, matched: bool
) -> None:
    model_fake.answer(f'{{"reason": "Why.", "pass": {str(matched).lower()}, "score": 1.0}}')

    verdict = _judge(model_fake)

    assert verdict == MatchVerdict(matched=matched, reason="Why.")
    (call,) = model_fake.calls
    assert call.prompt.startswith(
        "<Input>\nWhich limit applies?\n</Input>\n"
        "<Output>\nThree retries apply, one after the other.\n</Output>\n"
        "<ExpectedOutput>\nThree retries apply.\n</ExpectedOutput>\n"
        "<Rubric>\nThe output gives the same decision or fact as the expected output."
    )


def test_a_match_call_writes_its_spend_record_and_counts_in_the_cap(
    spend_ledger: SpendLedger, config: Callable[..., Path]
) -> None:
    config(ai={"price_overrides": {"fake-model": {"prompt_usd_per_million": 1000.0}}})
    cap = SpendCap(limit_usd=1.0)
    model = _HostedModel()
    model.answer(
        ModelAnswer('{"reason": "", "pass": true, "score": 1}', input_tokens=100, output_tokens=7)
    )

    _judge(model, cap)

    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as conn:
        rows = conn.execute(
            "SELECT model, prompt_tokens, completion_tokens, request_type FROM ai_spend_records"
        ).fetchall()
    assert rows == [("fake-model", 100, 7, "judge")]
    assert cap.spent_usd == pytest.approx(0.1)


def test_a_spent_cap_stops_the_match_judge_before_its_call(model_fake: ModelFake) -> None:
    cap = SpendCap(limit_usd=1.0, spent_usd=0.7, largest_call_usd=0.4)

    with pytest.raises(SpendCapReachedError, match=r"0\.7"):
        _judge(model_fake, cap)

    assert model_fake.calls == []


def test_a_spent_cap_stops_the_second_request_of_a_match_call(config: Callable[..., Path]) -> None:
    """A reply that is no verdict asks the model again, and the cap holds for that request too."""
    config(ai={"price_overrides": {"fake-model": {"prompt_usd_per_million": 60_000.0}}})
    model = _HostedModel("no verdict")

    with pytest.raises(SpendCapReachedError, match=r"0\.6"):
        _judge(model)

    assert len(model.calls) == 1


def test_a_match_call_that_reached_no_server_is_sent_again(model_fake: ModelFake) -> None:
    """The judge has the retries of a gateway model, as each agent of the project has."""
    from devops_cli.ai.models.gateway import GatewayCallModel

    model_fake.answer(ModelConnectionError("fake-model", "refused", phase="connect"))
    model_fake.answer('{"reason": "Why.", "pass": true, "score": 1.0}')

    verdict = _judge(GatewayCallModel(model_fake, max_retries=1, request_timeout=30.0))

    assert verdict == MatchVerdict(matched=True, reason="Why.")
    assert len(model_fake.calls) == 2


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (ModelHTTPError(status_code=500, model_name="fake-model"), "The match judge's model call"),
        ("no verdict", "The match judge gave no valid verdict"),
    ],
)
def test_a_match_call_with_no_verdict_raises_and_gives_no_match(
    model_fake: ModelFake, answer: Exception | str, message: str
) -> None:
    model_fake.answer(answer)

    with pytest.raises(AIClientError, match=message):
        _judge(model_fake)


def test_the_judge_reply_of_the_model_fake_is_right_on_each_planted_pair(
    model_fake: ModelFake,
) -> None:
    model_fake.route("<Rubric>", judge_reply)
    cap = SpendCap(limit_usd=1.0)

    wrong = wrong_planted_pairs(
        lambda question, answer, gold: judge_match(
            model_fake, cap, question=question, answer=answer, gold=gold
        )
    )

    assert wrong == ()
    assert len(model_fake.calls) == len(PLANTED_PAIRS)
