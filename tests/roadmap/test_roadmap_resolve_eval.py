"""Tests for the resolve gold set, source gate, scorer, fitted cuts, and shadow band (#8283, #11402)."""

from __future__ import annotations

import gc
import json
import re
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
    AgentAnswerer,
    AnswerClass,
    AnswerReply,
    AnswerSource,
    ProposedAnswer,
    Refutation,
    SourceKind,
    SpendCap,
    answer_item,
)
from devops_cli.roadmap.resolve_eval import (
    GoldCase,
    GoldEvalReport,
    GoldSet,
    evaluate_gold_set,
    fit_resolve_cuts,
    live_answerers,
    load_gold_set,
    render_resolve_score,
    verify_gold_sources,
)
from devops_cli.roadmap.resolve_measure import (
    answer_model_name,
    gold_gate_problem,
    gold_score_path,
)
from devops_cli.roadmap.resolve_question_class import (
    GOLD_CLASSES,
    QUESTION_CLASS_POINT,
)
from devops_cli.roadmap.stores.store import Item
from tests.support.fakes.jev import JevFake
from tests.support.fakes.model import ModelFake
from tests.support.resolve_gold import LiveGoldFake, recorded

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
    assert "replay" in (gold_gate_problem(report.score) or "")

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


def test_each_item_of_the_gold_set_has_a_title_no_refine_block_and_no_record() -> None:
    gold = load_gold_set()

    assert set(gold.items) == {case.item_number for case in gold.cases}
    assert len(gold.items) == 58
    assert all(item.title for item in gold.items.values())
    # The refine block holds the answer of each question, and the record holds the state of a job.
    assert [n for n, item in gold.items.items() if "devops-roadmap-refine" in item.body] == []
    assert [n for n, item in gold.items.items() if "devops-roadmap-record" in item.body] == []


def test_no_body_of_the_gold_set_holds_the_answer_of_its_case() -> None:
    def _plain(text: str) -> str:
        return re.sub(r"\W+", " ", text).strip().lower()

    gold = load_gold_set()

    assert [
        case.name
        for case in gold.cases
        if case.answer and _plain(case.answer) in _plain(gold.items[case.item_number].body)
    ] == []


def _case(expected: str = "K_DOC") -> GoldCase:
    return next(case for case in load_gold_set().cases if case.expected_class == expected)


def _set_of(*cases: GoldCase, **item: str) -> GoldSet:
    text = {"title": "The title", "body": "The body"} | item
    return GoldSet.model_validate(
        {
            "rules_date": "2026-12-03",
            "items": {case.item_number: text for case in cases},
            "cases": [case.model_dump(mode="json", by_alias=True) for case in cases],
        }
    )


def _run(gold: GoldSet) -> GoldEvalReport:
    return evaluate_gold_set(gold, write_score=False)


def _cites(case: GoldCase, **source: Any) -> AnswerReply:
    """The gold reply of `case` with another source."""
    reply = AnswerReply.model_validate(case.recorded_reply)
    (answer,) = reply.answers
    fields = {"kind": "path", "ref": case.ref, "quote": case.quote} | source
    return AnswerReply(
        answers=(answer.model_copy(update={"sources": (AnswerSource.model_validate(fields),)}),)
    )


def test_a_gold_set_with_no_item_for_a_case_does_not_load() -> None:
    raw = _set_of(_case()).model_dump(mode="json", by_alias=True) | {"items": {}}

    with pytest.raises(ValueError, match=rf"no item for the cases of \[{_case().item_number}\]"):
        GoldSet.model_validate(raw)


@pytest.mark.mutation_skip
def test_an_item_with_an_empty_body_reaches_the_answer_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    live = LiveGoldFake().install(monkeypatch)

    _run(_set_of(_case(), title="No body", body=""))

    assert [(item.title, item.body) for _, item in live.asked] == [("No body", "")]


@pytest.mark.mutation_skip
def test_a_live_case_asks_the_refine_model_at_its_base_commit(
    model_fake: ModelFake, tmp_path: Path
) -> None:
    case = _case()
    model_fake.answer(recorded(case))
    model_fake.answer(Refutation(refuted=False))
    cap = SpendCap(limit_usd=1.0)

    answerer = live_answerers(tmp_path, cap)(case)
    report = _run(_set_of(case, title="Title of the item", body="Body of the item"))

    assert isinstance(answerer, AgentAnswerer)
    assert (answerer.source, answerer.sha, answerer.cap) == (tmp_path, case.base_commit, cap)
    assert (answerer.max_tool_calls, answerer.max_tokens) == (60, 400_000)
    assert report.score.matched == 1
    assert report.score.provenance.model == answer_model_name()
    asked, compared = (call.prompt for call in model_fake.calls)
    assert "Title of the item" in asked
    assert "Body of the item" in asked
    assert str(case.answer)[:30] in compared
    # An event loop that a case leaves open in its worker thread fails the test here.
    gc.collect()


@pytest.mark.mutation_skip
def test_a_line_range_of_the_gold_file_matches_and_another_file_does_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    path, _, line = str(case.ref).rpartition(":")
    start = int(line.split("-")[0])
    LiveGoldFake(lambda c: _cites(c, ref=f"{path}:{start}-{start + 1}")).install(monkeypatch)
    assert _run(_set_of(case)).score.matched == 1

    LiveGoldFake(lambda c: _cites(c, ref="AGENTS.md:1", quote="AGENTS.md")).install(monkeypatch)
    other = _run(_set_of(case))
    assert other.score.matched == 0
    assert other.misses == (f"{case.name}: WRONG_SOURCE",)


@pytest.mark.mutation_skip
def test_a_command_source_runs_at_the_base_commit_and_names_its_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    path, _, lines = str(case.ref).rpartition(":")
    start = int(lines.split("-")[0])
    read = {
        "kind": "command",
        "ref": "read_file",
        "arguments": {"path": path, "start_line": start, "end_line": start + 5},
    }
    LiveGoldFake(lambda c: _cites(c, **read)).install(monkeypatch)
    assert _run(_set_of(case)).score.matched == 1

    # A search over the whole repository names no file.
    text = "Canonical Source"
    search = {"kind": "command", "ref": "search_code", "quote": text, "arguments": {"text": text}}
    LiveGoldFake(lambda c: _cites(c, **search)).install(monkeypatch)
    assert _run(_set_of(case)).misses == (f"{case.name}: WRONG_SOURCE",)


@pytest.mark.mutation_skip
def test_an_answer_that_the_gold_answer_refutes_does_not_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()

    def _empty(c: GoldCase) -> AnswerReply:
        reply = recorded(c)
        assert reply is not None
        (answer,) = reply.answers
        text = "Nothing is known about this."
        return AnswerReply(answers=(answer.model_copy(update={"answer": text}),))

    live = LiveGoldFake(_empty, refuted=True).install(monkeypatch)

    report = _run(_set_of(case))

    assert live.compared == [("Nothing is known about this.", (case.answer,))]
    assert report.score.matched == 0
    assert report.misses == (f"{case.name}: WRONG_ANSWER",)


@pytest.mark.mutation_skip
def test_an_owner_case_with_no_result_is_no_answer_and_no_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = _case("OWNER")
    gold = _set_of(_case(), owner)

    def _raises(case: GoldCase) -> AnswerReply | None:
        if case.expected_class != "OWNER":
            return recorded(case)
        raise RuntimeError("the gateway did not answer")

    LiveGoldFake().install(monkeypatch)
    framed = _run(gold)
    assert (framed.score.owner_answered, framed.score.owner_failed) == (0, 0)
    assert framed.passed is True

    LiveGoldFake(lambda c: None if c.expected_class == "OWNER" else recorded(c)).install(
        monkeypatch
    )
    stopped = _run(gold)
    LiveGoldFake(_raises).install(monkeypatch)
    failed = _run(gold)

    for report, reason in ((stopped, "NO_REPLY"), (failed, "the gateway did not answer")):
        assert (report.score.owner_answered, report.score.owner_failed) == (0, 1)
        assert report.passed is False
        shown = render_resolve_score(report)
        assert "1/1 OWNER with no result" in shown
        assert owner.name in shown
        assert reason in shown
        assert str(gold_gate_problem(report.score)) in shown.splitlines()


@pytest.mark.mutation_skip
def test_an_owner_case_that_the_model_answers_counts_as_answered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answered = _case().model_copy(update={"expected_class": "OWNER", "name": "owner_answered"})
    LiveGoldFake().install(monkeypatch)

    report = _run(_set_of(answered))

    assert (report.score.owner_answered, report.score.owner_failed) == (1, 0)
    assert report.misses == ("owner_answered: OWNER_ANSWERED",)
