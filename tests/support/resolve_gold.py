"""Fakes of the live answer step and the match judge for the gold-set scorer of `devops roadmap
resolve` (#11402, #11650)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from devops_cli.roadmap.resolve_answer import AnswerReply, SpendCap
from devops_cli.roadmap.resolve_eval import GoldCase
from devops_cli.roadmap.resolve_match import PLANTED_PAIRS, MatchVerdict
from devops_cli.roadmap.stores.store import Item


def recorded(case: GoldCase) -> AnswerReply | None:
    """The gold answer of `case` as a reply of the model."""
    return AnswerReply.model_validate(case.recorded_reply or {})


def right_verdict(question: str, answer: str, gold: str) -> bool:
    """The verdict of a judge with no fault: the known one of a planted pair, else equal texts."""
    for pair in PLANTED_PAIRS:
        if (pair.question, pair.answer, pair.gold) == (question, answer, gold):
            return pair.matches
    return answer == gold


def judge_reply(prompt: str) -> str:
    """The reply of a model with no fault to a prompt of `LLMJudge`, for `ModelFake.route`."""
    question, answer, gold = (
        re.findall(rf"<{name}>\n(.*?)\n</{name}>", prompt, re.DOTALL)[0]
        for name in ("Input", "Output", "ExpectedOutput")
    )
    matched = right_verdict(question, answer, gold)
    return json.dumps({"reason": "The texts.", "pass": matched, "score": float(matched)})


class LiveGoldFake:
    """Takes the place of `live_answerers`. It gives the reply of `reply` for each case and the
    verdict of `verdict` on each answer, and counts `cost` for each answer run. `refuted` holds the
    answers that the challenger got, and `judged` the texts that the match judge got."""

    def __init__(
        self,
        reply: Callable[[GoldCase], AnswerReply | None] = recorded,
        *,
        cost: float = 0.0,
        verdict: Callable[[str, str, str], bool] = right_verdict,
    ) -> None:
        self.reply = reply
        self.cost = cost
        self.verdict = verdict
        self.asked: list[tuple[GoldCase, Item]] = []
        self.refuted: list[str] = []
        self.judged: list[tuple[str, str, str]] = []
        self.roots: list[Path] = []

    def install(self, monkeypatch: pytest.MonkeyPatch) -> LiveGoldFake:
        monkeypatch.setattr("devops_cli.roadmap.resolve_eval.live_answerers", self)
        return self

    def __call__(self, repo_root: Path, cap: SpendCap) -> Callable[[GoldCase], Any]:
        self.roots.append(repo_root)
        return lambda case: _LiveCase(self, case, cap)


class _LiveCase:
    def __init__(self, fake: LiveGoldFake, case: GoldCase, cap: SpendCap) -> None:
        self._fake, self._case, self._cap = fake, case, cap

    def answer(self, item: Item, questions: Sequence[Any]) -> AnswerReply | None:
        del questions
        self._cap.check()
        self._cap.observe({"cost_usd": self._fake.cost})
        self._fake.asked.append((self._case, item))
        return self._fake.reply(self._case)

    def refutes(self, answer: str, quotes: Sequence[str]) -> bool:
        del quotes
        self._fake.refuted.append(answer)
        return False

    def matches(self, question: str, answer: str, gold: str) -> MatchVerdict:
        self._fake.judged.append((question, answer, gold))
        return MatchVerdict(self._fake.verdict(question, answer, gold), "The texts.")
