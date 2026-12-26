"""A fake of the live answer step for the gold-set scorer of `devops roadmap resolve` (#11402)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from devops_cli.roadmap.resolve_answer import AnswerReply, SpendCap
from devops_cli.roadmap.resolve_eval import GoldCase
from devops_cli.roadmap.stores.store import Item


def recorded(case: GoldCase) -> AnswerReply | None:
    """The gold answer of `case` as a reply of the model."""
    return AnswerReply.model_validate(case.recorded_reply or {})


class LiveGoldFake:
    """Takes the place of `live_answerers`. It gives the reply of `reply` for each case, counts
    `cost` for each answer run, and refutes each answer when `refuted` is true."""

    def __init__(
        self,
        reply: Callable[[GoldCase], AnswerReply | None] = recorded,
        *,
        cost: float = 0.0,
        refuted: bool = False,
    ) -> None:
        self.reply = reply
        self.cost = cost
        self.refuted = refuted
        self.asked: list[tuple[GoldCase, Item]] = []
        self.compared: list[tuple[str, tuple[str, ...]]] = []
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
        self._fake.compared.append((answer, tuple(quotes)))
        return self._fake.refuted
