"""CLI command tests for `devops roadmap eval resolve` (#8283, #11402, #11650)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from devops_cli import __version__
from devops_cli.roadmap.resolve_answer import AnswerReply
from devops_cli.roadmap.resolve_eval import GoldCase, load_gold_set
from devops_cli.roadmap.resolve_measure import (
    GoldScore,
    answer_model_name,
    gold_gate_problem,
    gold_score_path,
)
from tests.support.resolve_gold import LiveGoldFake, recorded

pytestmark = pytest.mark.live("git")

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


@pytest.fixture(autouse=True)
def _data_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(tmp_path / "data"))


def _written() -> GoldScore:
    return GoldScore.model_validate_json(gold_score_path().read_text(encoding="utf-8"))


def test_eval_resolve_dry_run_makes_no_writes(cli: Callable[..., Any]) -> None:
    result = cli("roadmap", "eval", "resolve", "--dry-run")

    assert result.exit_code == 0
    assert "87" in result.output
    assert "68 cases" in result.output
    assert "1.00 USD" in result.output
    assert not gold_score_path().exists()


# Reads checkout git tracking (not available in mutmut mutants/).
@pytest.mark.mutation_skip
def test_eval_resolve_replay_asks_no_model_and_marks_its_score(
    cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    live = LiveGoldFake().install(monkeypatch)

    result = cli("roadmap", "eval", "resolve", "--replay")

    assert result.exit_code == 0
    assert "58/58" in result.output
    assert live.roots == []
    written = _written()
    assert written.matched == 58
    assert written.provenance.mode == "replay"
    assert written.provenance.model is None
    assert written.provenance.version == __version__
    assert written.provenance.time is not None
    assert written.provenance.time.tzinfo is not None
    assert written.provenance.spend_usd == 0.0
    assert "replay" in (gold_gate_problem(written) or "")


# Reads checkout git tracking (not available in mutmut mutants/).
@pytest.mark.mutation_skip
def test_eval_resolve_asks_the_live_answerer_for_each_case_with_its_item(
    cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    gold = load_gold_set()
    live = LiveGoldFake(cost=0.001).install(monkeypatch)

    result = cli("roadmap", "eval", "resolve")

    assert result.exit_code == 0, result.output
    assert sum(case.answer is not None for case, _ in live.asked) == 58
    assert sum(case.expected_class == "OWNER" for case, _ in live.asked) == 10
    assert [(item.number, item.title, item.body) for _, item in live.asked] == [
        (case.item_number, gold.items[case.item_number].title, gold.items[case.item_number].body)
        for case, _ in live.asked
    ]
    written = _written()
    assert (written.matched, written.owner_answered, written.owner_failed) == (58, 0, 0)
    assert written.provenance.mode == "live"
    assert written.provenance.model == answer_model_name()
    assert written.provenance.version == __version__
    assert written.provenance.spend_usd == pytest.approx(0.068)
    assert gold_gate_problem(written) is None
    for shown in ("Mode live", str(answer_model_name()), __version__, "0.0680 of 1.00 USD"):
        assert shown in result.output


# Reads checkout git tracking (not available in mutmut mutants/).
@pytest.mark.mutation_skip
@pytest.mark.parametrize(("wrong", "score", "status"), [(1, "57/58", 0), (7, "51/58", 1)])
def test_a_wrong_live_answer_lowers_the_score(
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    wrong: int,
    score: str,
    status: int,
) -> None:
    names = [case.name for case in load_gold_set().cases if case.answer is not None][:wrong]

    def _reply(case: GoldCase) -> AnswerReply | None:
        return AnswerReply() if case.name in names else recorded(case)

    LiveGoldFake(_reply).install(monkeypatch)

    result = cli("roadmap", "eval", "resolve")

    assert score in result.output
    assert result.exit_code == status
    assert all(f"{name}: UNANSWERED" in result.output for name in names)


# Reads checkout git tracking (not available in mutmut mutants/).
@pytest.mark.mutation_skip
def test_the_cap_of_the_gold_run_stops_it_before_the_next_case(
    cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    live = LiveGoldFake(cost=0.30).install(monkeypatch)

    result = cli("roadmap", "eval", "resolve")

    assert result.exit_code == 1
    assert len(live.asked) == 3
    assert "0.9000 of 1.00 USD" in result.output
    assert "3 of 87 cases" in result.output
    assert "spend_cap" in result.output
    # A case after the stop has no result, so a person step counts as none too.
    assert _written().p_step_matched == 0


# Reads checkout git tracking (not available in mutmut mutants/).
@pytest.mark.mutation_skip
def test_a_judge_with_a_wrong_planted_pair_stops_the_command(
    cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    live = LiveGoldFake(verdict=lambda *_texts: True).install(monkeypatch)

    result = cli("roadmap", "eval", "resolve")

    assert result.exit_code == 10
    for kind in ("opposite", "other subject"):
        assert f"{kind} (The texts.)" in " ".join(result.output.split())
    assert live.asked == []
    assert not gold_score_path().exists()
