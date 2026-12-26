"""Tests for the resolve gold set, source gate, scorer, fitted cuts, and shadow band (#8283, #11402)."""

from __future__ import annotations

import gc
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.ai.client.models import AIClientError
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
    SourceKind,
    SpendCap,
    SpendCapReachedError,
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
from devops_cli.roadmap.resolve_match import PLANTED_PAIRS
from devops_cli.roadmap.resolve_measure import (
    GoldCaseResult,
    GoldCaseSource,
    GoldScore,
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
from tests.support.resolve_gold import LiveGoldFake, judge_reply, recorded, right_verdict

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
    model_fake.route("<Rubric>", judge_reply)
    cap = SpendCap(limit_usd=1.0)

    answerer = live_answerers(tmp_path, cap)(case)
    report = _run(_set_of(case, title="Title of the item", body="Body of the item"))

    assert isinstance(answerer, AgentAnswerer)
    assert (answerer.source, answerer.sha, answerer.cap) == (tmp_path, case.base_commit, cap)
    assert (answerer.max_tool_calls, answerer.max_tokens) == (60, 400_000)
    assert report.score.matched == 1
    assert report.score.provenance.model == answer_model_name()
    *planted, asked, compared = (call.prompt for call in model_fake.calls)
    assert [pair.answer in prompt for pair, prompt in zip(PLANTED_PAIRS, planted, strict=True)] == [
        True
    ] * len(PLANTED_PAIRS)
    assert "Title of the item" in asked
    assert "Body of the item" in asked
    assert f"<ExpectedOutput>\n{case.answer}\n</ExpectedOutput>" in compared
    # An event loop that a case leaves open in its worker thread fails the test here.
    gc.collect()


def _says(case: GoldCase, text: str, **source: Any) -> AnswerReply:
    """The gold reply of `case` with the text `text` and another source."""
    (answer,) = _cites(case, **source).answers
    return AnswerReply(answers=(answer.model_copy(update={"answer": text}),))


def _file(ref: str | None) -> str:
    return str(ref).rpartition(":")[0]


@pytest.mark.mutation_skip
def test_an_answer_with_more_detail_than_the_gold_answer_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    text = f"{case.answer} It has one more detail."

    def _verdict(question: str, answer: str, gold: str) -> bool:
        return answer == text or right_verdict(question, answer, gold)

    live = LiveGoldFake(lambda c: _says(c, text), verdict=_verdict).install(monkeypatch)

    report = _run(_set_of(case))

    assert report.score.matched == 1
    assert report.misses == ()
    assert live.judged[-1] == (case.question, text, case.answer)
    # The challenger tests a best-practice answer in the answer step, and it decides no match.
    assert live.refuted == []


@pytest.mark.mutation_skip
def test_another_class_and_another_file_match_and_the_report_names_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case("K_TOOL")
    source = {"ref": "AGENTS.md:1", "quote": "AGENTS.md"}

    def _reply(c: GoldCase) -> AnswerReply:
        (answer,) = _cites(c, **source).answers
        return AnswerReply(answers=(answer.model_copy(update={"answer_class": AnswerClass.K_DOC}),))

    LiveGoldFake(_reply).install(monkeypatch)
    report = _run(_set_of(case))

    assert report.score.matched == 1
    assert report.misses == ()
    assert (
        f"Class and file: {case.name}: K_DOC in AGENTS.md, gold K_TOOL in {_file(case.ref)}"
        in render_resolve_score(report).splitlines()
    )

    def _gold_quote_that_no_line_holds(c: GoldCase) -> AnswerReply:
        reply = _reply(c)
        (answer,) = reply.answers
        (gold,) = _cites(c, quote="This text is in no file of the base commit 11650.").answers
        sources = (*answer.sources, *gold.sources)
        return AnswerReply(answers=(answer.model_copy(update={"sources": sources}),))

    LiveGoldFake(_gold_quote_that_no_line_holds).install(monkeypatch)
    shown = render_resolve_score(_run(_set_of(case)))
    assert f"K_DOC in AGENTS.md, gold K_TOOL in {_file(case.ref)}" in shown

    LiveGoldFake().install(monkeypatch)
    assert "Class and file:" not in render_resolve_score(_run(_set_of(case)))


@pytest.mark.mutation_skip
def test_the_score_names_the_file_of_a_command_source_at_the_base_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    start = int(str(case.ref).rpartition(":")[2].split("-")[0])
    read = {
        "kind": "command",
        "ref": "read_file",
        "arguments": {"path": _file(case.ref), "start_line": start, "end_line": start + 5},
    }
    LiveGoldFake(lambda c: _cites(c, **read)).install(monkeypatch)
    (kept,) = _run(_set_of(case)).score.cases

    # A search over the whole repository names no file.
    text = "Canonical Source"
    search = {"kind": "command", "ref": "search_code", "quote": text, "arguments": {"text": text}}
    LiveGoldFake(lambda c: _cites(c, **search)).install(monkeypatch)
    (searched,) = _run(_set_of(case)).score.cases

    assert [(s.file, s.verified) for s in kept.sources] == [(_file(case.ref), True)]
    assert kept.sources[0].ref.startswith("read_file end_line=")
    assert [(s.file, s.verified) for s in searched.sources] == [(None, True)]


@pytest.mark.mutation_skip
def test_an_answer_that_says_another_thing_does_not_match(monkeypatch: pytest.MonkeyPatch) -> None:
    case = _case()
    text = "Nothing is known about this."
    live = LiveGoldFake(lambda c: _says(c, text)).install(monkeypatch)

    report = _run(_set_of(case))

    assert live.judged[-1] == (case.question, text, case.answer)
    assert report.score.matched == 0
    assert report.misses == (f"{case.name}: WRONG_ANSWER",)


@pytest.mark.mutation_skip
def test_an_answer_with_a_quote_that_the_base_commit_does_not_hold_does_not_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    quote = "This text is in no file of the base commit 11650."
    live = LiveGoldFake(lambda c: _cites(c, quote=quote)).install(monkeypatch)

    report = _run(_set_of(case))

    assert report.score.matched == 0
    assert report.misses == (f"{case.name}: NO_SOURCE",)
    # The judge got the planted pairs only.
    assert len(live.judged) == len(PLANTED_PAIRS)
    # A person reads the dropped text and the source that does not hold its quote.
    (result,) = report.score.cases
    assert (result.answer, result.reason) == (case.answer, None)
    assert [(s.quote, s.verified) for s in result.sources] == [(quote, False)]


@pytest.mark.mutation_skip
def test_the_score_file_holds_the_text_and_the_sources_of_each_answer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    case, step = _case(), _case("P_STEP")
    LiveGoldFake().install(monkeypatch)
    target = tmp_path / "score" / "gold_score.json"

    report = evaluate_gold_set(_set_of(case, step), score_path=target)

    written = GoldScore.model_validate_json(target.read_text(encoding="utf-8"))
    assert written == report.score
    assert written.cases == (
        GoldCaseResult(
            name=case.name,
            result="K_DOC",
            gold_class="K_DOC",
            gold_file=_file(case.ref),
            answer_class="K_DOC",
            answer=case.answer,
            sources=(
                GoldCaseSource(
                    kind="path",
                    ref=str(case.ref),
                    file=_file(case.ref),
                    quote=str(case.quote),
                    verified=True,
                ),
            ),
            reason="The texts.",
        ),
        GoldCaseResult(name=step.name, result="P_STEP", gold_class="P_STEP"),
    )
    assert f"Text, class and sources of each answer: {target}" in render_resolve_score(report)


@pytest.mark.mutation_skip
def test_a_wrong_planted_pair_stops_the_run_before_the_gold_cases(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A judge that marks the opposite pair as a match scores no gold case."""
    opposite = next(pair for pair in PLANTED_PAIRS if pair.kind == "opposite")
    live = LiveGoldFake(
        verdict=lambda q, a, g: a == opposite.answer or right_verdict(q, a, g)
    ).install(monkeypatch)
    target = tmp_path / "gold_score.json"

    with pytest.raises(AIClientError, match=r"planted pair: opposite \(The texts\.\)\."):
        evaluate_gold_set(_set_of(_case()), score_path=target)

    assert live.asked == []
    assert not target.exists()


@pytest.mark.mutation_skip
def test_a_case_whose_verdict_fails_does_not_match(monkeypatch: pytest.MonkeyPatch) -> None:
    """A call of the judge that fails in a gold case is a miss, and the output names the error."""
    case = _case()

    def _verdict(question: str, answer: str, gold: str) -> bool:
        if question == case.question:
            raise AIClientError("the match judge did not answer")
        return right_verdict(question, answer, gold)

    LiveGoldFake(verdict=_verdict).install(monkeypatch)

    report = _run(_set_of(case))

    assert (report.score.matched, report.cases_run, report.passed) == (0, 0, False)
    (miss,) = report.misses
    assert miss.startswith(f"{case.name}: ")
    assert "the match judge did not answer" in miss


@pytest.mark.mutation_skip
def test_a_spent_cap_in_the_planted_pairs_stops_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def _spent(*_texts: str) -> bool:
        raise SpendCapReachedError(spent_usd=1.0, limit_usd=1.0)

    live = LiveGoldFake(verdict=_spent).install(monkeypatch)

    report = _run(_set_of(_case()))

    assert report.stopped == "spend_cap"
    assert (report.cases_run, report.score.matched, report.passed) == (0, 0, False)
    assert live.asked == []


@pytest.mark.mutation_skip
def test_a_replay_compares_the_two_texts_and_asks_no_judge(model_fake: ModelFake) -> None:
    case = _case()

    def _replay(text: str) -> GoldEvalReport:
        reply = _says(case, text).model_dump(mode="json")
        gold = _set_of(case.model_copy(update={"recorded_reply": reply}))
        return evaluate_gold_set(gold, replay=True, write_score=False)

    same = _replay("\n  ".join(str(case.answer).split(" ")))
    other = _replay(f"{case.answer} It has one more detail.")

    assert same.score.matched == 1
    assert other.score.matched == 0
    assert other.misses == (f"{case.name}: WRONG_ANSWER",)
    assert model_fake.calls == []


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
