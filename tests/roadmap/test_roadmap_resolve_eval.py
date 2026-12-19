"""Tests for the resolve gold set, source gate, scorer, fitted cuts, and shadow band (#8283)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_RESOLVE_GOLD_ANSWERS,
    CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES,
    CONST_ROADMAP_RESOLVE_GOLD_OWNER_QUESTIONS,
    CONST_ROADMAP_RESOLVE_GOLD_P_STEPS,
)
from devops_cli.roadmap.decision_point import Mode, ResolverChain
from devops_cli.roadmap.decision_step import Thresholds
from devops_cli.roadmap.resolve import QuestionClass, classify_question
from devops_cli.roadmap.resolve_answer import (
    AnswerClass,
    AnswerReply,
    AnswerSource,
    ProposedAnswer,
    SourceKind,
    answer_item,
)
from devops_cli.roadmap.resolve_eval import (
    evaluate_gold_set,
    fit_resolve_cuts,
    load_gold_set,
    verify_gold_sources,
)
from devops_cli.roadmap.resolve_measure import gold_gate_problem, gold_score_path
from devops_cli.roadmap.resolve_question_class import (
    GOLD_CLASSES,
    QUESTION_CLASS_POINT,
)
from devops_cli.roadmap.stores.store import Item
from tests.support.fakes.jev import JevFake

pytestmark = pytest.mark.live("git")

if TYPE_CHECKING:
    from collections.abc import Mapping


class _NullReader:
    """In-memory reader serving exact fixture paths without subprocess overhead where overridden."""

    def file(self, path: str) -> str | None:
        return None

    def comment(self, url: str) -> str | None:
        return None

    def command(self, tool: str, arguments: Mapping[str, str | int]) -> str | None:
        return None


def test_gold_set_holds_rule_date_valid_classes_and_no_evidence_key() -> None:
    gold = load_gold_set()
    raw = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "fixtures"
            / "roadmap_eval"
            / "resolve"
            / "gold_answers.json"
        ).read_text(encoding="utf-8")
    )

    assert gold.rules_date == "2026-12-03"
    assert all("evidence" not in entry for entry in raw["cases"])
    assert {case.expected_class for case in gold.cases} <= set(GOLD_CLASSES)

    answer_count = sum(case.expected_class in {c.value for c in AnswerClass} for case in gold.cases)
    p_step_count = sum(case.expected_class == QuestionClass.P_STEP.value for case in gold.cases)
    owner_count = sum(case.expected_class == QuestionClass.OWNER.value for case in gold.cases)
    assert answer_count == CONST_ROADMAP_RESOLVE_GOLD_ANSWERS
    assert p_step_count == CONST_ROADMAP_RESOLVE_GOLD_P_STEPS
    assert owner_count == CONST_ROADMAP_RESOLVE_GOLD_OWNER_QUESTIONS
    assert CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES / CONST_ROADMAP_RESOLVE_GOLD_ANSWERS >= 52 / 58


# Reads checkout git tracking (not available in mutmut mutants/).
@pytest.mark.mutation_skip
def test_gold_sources_exist_at_base_commit_and_missing_quote_fails() -> None:
    gold = load_gold_set()
    assert verify_gold_sources(gold.cases) == []

    first_answer = next(c for c in gold.cases if c.source is not None)
    broken = first_answer.model_copy(
        update={"quote": "this quote does not exist at the base commit 999"}
    )
    failures = verify_gold_sources((broken,))
    assert len(failures) == 1
    assert broken.name in failures[0]


# Reads checkout git tracking (not available in mutmut mutants/).
@pytest.mark.mutation_skip
def test_scorer_writes_gold_score_and_enforces_bar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(tmp_path / "data"))
    gold = load_gold_set()

    report = evaluate_gold_set(gold, replay=True, write_score=True)
    score_file = gold_score_path()
    assert score_file.is_file()
    assert report.passed is True
    assert report.score.matched == CONST_ROADMAP_RESOLVE_GOLD_ANSWERS
    assert report.score.p_step_matched == CONST_ROADMAP_RESOLVE_GOLD_P_STEPS
    assert report.score.owner_answered == 0
    assert gold_gate_problem(report.score) is None

    # A failing reply set misses the bar (drop answer replies below 52/58 ratio).
    mutated = tuple(
        case.model_copy(update={"recorded_reply": AnswerReply().model_dump(mode="json")})
        if case.source is not None and idx < 10
        else case
        for idx, case in enumerate(gold.cases)
    )
    failing = evaluate_gold_set(
        gold.model_copy(update={"cases": mutated}), replay=True, write_score=False
    )
    assert failing.passed is False
    assert gold_gate_problem(failing.score) is not None


def test_scorer_fits_cuts_for_every_gold_class_and_point_loads_them(tmp_path: Path) -> None:
    gold = load_gold_set()
    cuts_path = tmp_path / "question_class_cuts.json"

    thresholds = fit_resolve_cuts(gold, output_path=cuts_path)

    assert cuts_path.is_file()
    loaded = Thresholds.load(cuts_path)
    assert loaded.step == QUESTION_CLASS_POINT.name
    assert set(loaded.cuts) == set(GOLD_CLASSES)
    assert loaded == thresholds
    assert QUESTION_CLASS_POINT.thresholds().step == QUESTION_CLASS_POINT.name


def test_resolve_question_class_shadow_records_band_and_keeps_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jev = JevFake()
    monkeypatch.setenv("DEVOPS_CLI_AI_DECISION_MODEL", "typesafe/jev-1.14")
    jev.picks = dict.fromkeys(GOLD_CLASSES, 0.25)

    chain = ResolverChain(
        QUESTION_CLASS_POINT,
        Mode.SHADOW,
        model_name="typesafe/jev-1.14",
        model=jev.model,
    )
    item = Item(
        number=8283,
        title="Sample item",
        url="https://example.com/8283",
        body="Body",
    )
    questions = (
        classify_question("Pending a person after the merge: verify the pod logs."),
        classify_question("Which retry limit applies?"),
    )

    class _ReplayOne:
        def answer(self, _item: Item, qs: Any) -> AnswerReply:
            return AnswerReply(
                answers=(
                    ProposedAnswer(
                        question=1,
                        answer_class=AnswerClass.K_DOC,
                        answer="Three retries apply.",
                        sources=(
                            AnswerSource(
                                kind=SourceKind.PATH,
                                ref="docs/a.md:1",
                                quote="Three retries apply.",
                            ),
                        ),
                    ),
                )
            )

        def refutes(self, answer: str, quotes: Any) -> bool:
            return False

    class _MemReader(_NullReader):
        def file(self, path: str) -> str | None:
            return "Three retries apply.\n" if path == "docs/a.md" else None

    off_result = answer_item(item, questions, answerer=_ReplayOne(), reader=_MemReader())
    shadow_result = answer_item(
        item,
        questions,
        answerer=_ReplayOne(),
        reader=_MemReader(),
        question_chain=chain,
    )

    assert off_result.entries == shadow_result.entries
    assert off_result.frame == shadow_result.frame
    assert len(shadow_result.question_decisions) == 1
    assert shadow_result.question_decisions[0].band is not None
