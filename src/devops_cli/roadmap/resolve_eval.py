"""The gold set, scorer, source gate check, and cuts fit for `devops roadmap eval resolve` (#8283).

Loads `tests/fixtures/roadmap_eval/resolve/gold_answers.json` from the checkout root and verifies
each answer source quote against `git show <base_commit>:<path>`. The scorer runs the answer step
in plan mode with `pydantic-evals`: it asks the model of the task `refine` each case, at the base
commit of the case and with the title and the body of its item (#11402). `--replay` gives the
recorded replies instead and asks no model. The score goes to `roadmap_eval/resolve/gold_score.json`
with the way it was made, and with the text and the sources of each answer. `fit_resolve_cuts` fits
the cuts for `resolve.question_class` using `decision_fit.fit_cuts`.

An answer that the answer step keeps matches when it says the same as the gold answer (#11650). The
match judge (`resolve_match.judge_match`) decides this in a live run, after it is right on each
planted pair. A replay compares the two texts. The report shows the class and the files of an
answer, and the match does not read them.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from devops_cli import __version__
from devops_cli.ai.client.models import AIClientError
from devops_cli.ai.pydantic_ai_bridge import close_model_http_client, managed_thread_event_loop
from devops_cli.config.constants import (
    CONST_AI_JEV_MODEL,
    CONST_ROADMAP_RESOLVE_GOLD_ANSWERS,
    CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES,
    CONST_ROADMAP_RESOLVE_GOLD_RUN_CAP_USD,
)
from devops_cli.core.repo import find_repo_root
from devops_cli.exceptions import ConfigurationError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.decision_fit import FitCase, evaluate_cuts, fit_cuts, halves
from devops_cli.roadmap.decision_step import Cut, Thresholds
from devops_cli.roadmap.resolve import ClassifiedQuestion, QuestionClass, classify_question
from devops_cli.roadmap.resolve_answer import (
    AgentAnswerer,
    AnswerClass,
    AnswerEntry,
    Answerer,
    AnswerReply,
    AnswerResult,
    AnswerSource,
    ProposedAnswer,
    SourceKind,
    SpendCap,
    SpendCapReachedError,
    answer_item,
    verify_source,
)
from devops_cli.roadmap.resolve_match import MatchVerdict, judge_match, wrong_planted_pairs
from devops_cli.roadmap.resolve_measure import (
    GoldCaseResult,
    GoldCaseSource,
    GoldScore,
    GoldScoreProvenance,
    answer_model_name,
    gold_gate_problem,
    gold_score_path,
)
from devops_cli.roadmap.resolve_phases import OfflineSources
from devops_cli.roadmap.resolve_question_class import GOLD_CLASSES, QUESTION_CLASS_POINT
from devops_cli.roadmap.stores.store import Item

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence

GOLD_ANSWERS_PATH: Final[str] = "tests/fixtures/roadmap_eval/resolve/gold_answers.json"
_ANSWER_CLASSES: Final[frozenset[str]] = frozenset(cls.value for cls in AnswerClass)
_FIT_SEED: Final[int] = 8283
# The results of a case that are no class of the gold set.
_NOT_RUN: Final[str] = "NOT_RUN"
_NO_REPLY: Final[str] = "NO_REPLY"
_OWNER_ANSWERED: Final[str] = "OWNER_ANSWERED"
_WRONG_ANSWER: Final[str] = "WRONG_ANSWER"
_SPEND_CAP: Final[str] = "spend_cap"


class GoldCase(BaseModel):
    """One gold-set question case (`extra='forbid'` keeps out private `evidence` columns)."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    name: str
    item_number: int = Field(ge=1)
    question: str = Field(min_length=1)
    expected_class: Literal["K_TOOL", "K_REC", "K_DOC", "K_BP", "P_STEP", "OWNER"] = Field(
        alias="class"
    )
    base_commit: str = Field(min_length=7)
    source: str | None = None
    ref: str | None = None
    quote: str | None = None
    answer: str | None = None
    recorded_reply: dict[str, Any] | None = None


class GoldItem(BaseModel):
    """The item of a gold case: its title, and its body with no refine block and no job
    record. The refine block holds the answers of the questions, so the gold set leaves it out."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str = Field(min_length=1)
    body: str = ""


class GoldSet(BaseModel):
    """Validated resolve gold-set document."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rules_date: Literal["2026-12-03"]
    items: dict[int, GoldItem]
    cases: tuple[GoldCase, ...]

    @model_validator(mode="after")
    def _each_case_has_its_item(self) -> Self:
        missing = sorted({case.item_number for case in self.cases} - self.items.keys())
        if missing:
            raise ValueError(f"The gold set holds no item for the cases of {missing}")
        return self


@dataclass(frozen=True)
class GoldEvalReport:
    """Result of evaluating the resolve gold set in plan mode. `misses` names each case with
    another result than its class, `cases_run` counts the cases with a result, and `stopped` names
    why the run ended before its last case. `score_file` is the file that the run wrote."""

    score: GoldScore
    passed: bool
    source_failures: tuple[str, ...]
    counts_by_class: dict[str, int]
    misses: tuple[str, ...] = ()
    cases_run: int = 0
    stopped: str | None = None
    score_file: Path | None = None


class GoldAnswerer(Answerer, Protocol):
    """The model edge of a gold case: the answer step, and the judge of the match."""

    def matches(self, question: str, answer: str, gold: str) -> MatchVerdict:
        """Whether `answer` to `question` says the same as the answer `gold`, and why."""


class LiveGoldAnswerer(AgentAnswerer):
    """The live answer step of a gold case. The match judge runs on the same model, and its calls
    count in the same cap."""

    def matches(self, question: str, answer: str, gold: str) -> MatchVerdict:
        """The verdict of the match judge."""
        return judge_match(self.model, self.cap, question=question, answer=answer, gold=gold)


class ReplayAnswerer:
    """Offline `Answerer` replaying recorded replies keyed by `(item_number, question)`."""

    def __init__(self, cases: Sequence[GoldCase]) -> None:
        self._replies: dict[tuple[int, str], AnswerReply] = {}
        for case in cases:
            if case.recorded_reply is not None:
                self._replies[(case.item_number, case.question)] = AnswerReply.model_validate(
                    case.recorded_reply
                )

    def answer(self, item: Item, questions: Sequence[Any]) -> AnswerReply:
        if not questions:
            return AnswerReply()
        key = (item.number, questions[0].text)
        return self._replies.get(key, AnswerReply())

    def refutes(self, answer: str, quotes: Sequence[str]) -> bool:
        del answer, quotes
        return False

    def matches(self, question: str, answer: str, gold: str) -> MatchVerdict:
        """Whether the two texts are equal after each run of spaces becomes one space."""
        del question
        same = " ".join(answer.split()) == " ".join(gold.split())
        return MatchVerdict(same, MESSAGES.roadmap.resolve_gold_replay_match)


def live_answerers(repo_root: Path, cap: SpendCap) -> Callable[[GoldCase], GoldAnswerer]:
    """The live answer step and the match judge for each gold case: the model of the task `refine`,
    whose tools read the base commit of the case in the checkout at `repo_root`. All the cases
    share one model and `cap`."""
    from devops_cli.ai.client.factory import get_task_model
    from devops_cli.config.settings import load_settings

    limits = load_settings().roadmap.resolve
    model = get_task_model("refine")
    return lambda case: LiveGoldAnswerer(
        model=model,
        source=repo_root,
        sha=case.base_commit,
        cap=cap,
        max_tool_calls=limits.max_tool_calls,
        max_tokens=limits.max_tokens,
    )


def _readers(cases: Sequence[GoldCase], repo_root: Path) -> dict[str, OfflineSources]:
    """A reader of the checkout for each base commit of `cases`."""
    return {sha: OfflineSources(repo_root, sha, ()) for sha in {c.base_commit for c in cases}}


def load_gold_set(repo_root: Path | None = None) -> GoldSet:
    """Load and validate `gold_answers.json` from the repository checkout root."""
    root = repo_root or find_repo_root()
    path = root / GOLD_ANSWERS_PATH
    if not path.is_file():
        raise ConfigurationError(
            f"Resolve gold set is missing: {path}",
            details={"path": str(path)},
        )
    raw = json.loads(path.read_text(encoding="utf-8"))
    return GoldSet.model_validate(raw)


def verify_gold_sources(cases: Sequence[GoldCase], repo_root: Path | None = None) -> list[str]:
    """Verify that each answer case cites a path holding its quote at `case.base_commit`."""
    return _source_failures(cases, _readers(cases, repo_root or find_repo_root()))


def _source_failures(cases: Sequence[GoldCase], readers: Mapping[str, OfflineSources]) -> list[str]:
    failures: list[str] = []
    for case in cases:
        if case.expected_class not in _ANSWER_CLASSES:
            continue
        if not case.source or not case.ref or not case.quote:
            failures.append(f"{case.name}: missing source, ref, or quote")
            continue
        src = AnswerSource(kind=SourceKind.PATH, ref=case.ref, quote=case.quote)
        if verify_source(src, readers[case.base_commit]) is None:
            failures.append(f"{case.name}: quote not found at {case.base_commit} ref {case.ref}")
    return failures


def _file_of(ref: str | None) -> str | None:
    """The file of a `path:line` reference, or None when it names none."""
    return (ref or "").strip().rpartition(":")[0] or None


def _cited_file(source: AnswerSource) -> str | None:
    """The file or the folder that `source` cites, or None when it names none."""
    if source.kind is SourceKind.PATH:
        return _file_of(source.ref)
    return str(source.arguments.get("path") or "") or None


def _case_source(source: AnswerSource, reader: OfflineSources) -> GoldCaseSource:
    found = verify_source(source, reader)
    return GoldCaseSource(
        kind=source.kind.value,
        ref=found.ref if found else source.ref,
        file=_cited_file(source),
        quote=source.quote,
        verified=found is not None,
    )


@dataclass
class _KeptReply:
    """Gives each call of the answer step to `answerer` and keeps its reply. The answer step drops
    the text of an answer that a check refuses, and the score file shows that text."""

    answerer: GoldAnswerer
    reply: AnswerReply | None = None

    def answer(self, item: Item, questions: Sequence[ClassifiedQuestion]) -> AnswerReply | None:
        self.reply = self.answerer.answer(item, questions)
        return self.reply

    def refutes(self, answer: str, quotes: Sequence[str]) -> bool:
        return self.answerer.refutes(answer, quotes)

    @property
    def proposal(self) -> ProposedAnswer | None:
        """The answer of the reply to the one question of the case."""
        answers = self.reply.answers if self.reply is not None else ()
        return next((answer for answer in answers if answer.question == 0), None)


def _entry_outcome(
    case: GoldCase, entry: AnswerEntry, answerer: GoldAnswerer
) -> tuple[str, str | None]:
    """The class of `case` when its result is right, else the name of what is wrong with it. An
    answer also gets the reason of the match judge."""
    if entry.result is AnswerResult.FRAMED:
        return QuestionClass.OWNER.value, None
    if entry.result is AnswerResult.CRITERION:
        return QuestionClass.P_STEP.value, None
    if entry.result is not AnswerResult.ANSWERED or entry.answer_class is None:
        return entry.result.value.upper(), None
    if case.expected_class == QuestionClass.OWNER.value:
        return _OWNER_ANSWERED, None
    if case.answer is None:
        return entry.answer_class.value, None
    verdict = answerer.matches(case.question, entry.answer or "", case.answer)
    return case.expected_class if verdict.matched else _WRONG_ANSWER, verdict.reason


@dataclass
class _GoldRun:
    """One run over the gold cases, one case at a time. `results` holds the result of each case
    that ended, and a spent cap stops each later case before its answer run."""

    gold: GoldSet
    answerer_of: Callable[[GoldCase], GoldAnswerer]
    readers: Mapping[str, OfflineSources]
    results: dict[str, GoldCaseResult] = field(default_factory=dict)
    stopped: str | None = None

    def __post_init__(self) -> None:
        self._cases = {case.name: case for case in self.gold.cases}

    def judge_faults(self) -> tuple[str, ...]:
        """The planted pairs that the match judge of the run gets wrong."""
        try:
            with self._answerer(self.gold.cases[0]) as answerer:
                return wrong_planted_pairs(answerer.matches)
        except SpendCapReachedError:
            self.stopped = _SPEND_CAP
            return ()

    def evaluate(self, name: str) -> str:
        """The result of the case `name`, as the task of `pydantic-evals`."""
        if self.stopped is not None:
            return _NOT_RUN
        case = self._cases[name]
        try:
            with self._answerer(case) as answerer:
                result = self._result(case, answerer)
        except SpendCapReachedError:
            self.stopped = _SPEND_CAP
            return _NOT_RUN
        self.results[name] = result
        return result.result

    @contextmanager
    def _answerer(self, case: GoldCase) -> Iterator[GoldAnswerer]:
        """The answerer of `case` on an event loop of its own. The loop ends after the case, so the
        client of the model closes here."""
        with managed_thread_event_loop():
            answerer = self.answerer_of(case)
            try:
                yield answerer
            finally:
                if isinstance(answerer, AgentAnswerer):
                    close_model_http_client(answerer.model)

    def _result(self, case: GoldCase, answerer: GoldAnswerer) -> GoldCaseResult:
        text = self.gold.items[case.item_number]
        item = Item(
            number=case.item_number,
            title=text.title,
            url=f"https://example.com/issues/{case.item_number}",
            body=text.body,
        )
        question = classify_question(case.question, source="key_questions")
        reader = self.readers[case.base_commit]
        kept = _KeptReply(answerer)
        answers = answer_item(item, (question,), answerer=kept, reader=reader)
        outcome, reason = (
            (_NO_REPLY, None)
            if answers.stopped
            else _entry_outcome(case, answers.entries[0], answerer)
        )
        proposal = kept.proposal
        return GoldCaseResult(
            name=case.name,
            result=outcome,
            gold_class=case.expected_class,
            gold_file=_file_of(case.ref),
            answer_class=proposal.answer_class.value if proposal else None,
            answer=proposal.answer if proposal else None,
            sources=tuple(_case_source(s, reader) for s in proposal.sources) if proposal else (),
            reason=reason,
        )

    def of_class(self, expected: str) -> list[str | None]:
        """The result of each case of the class `expected`, or None for a case with no result."""
        return [self.result_of(c.name) for c in self.gold.cases if c.expected_class == expected]

    def result_of(self, name: str) -> str | None:
        """The result of the case `name`, or None when it did not end."""
        ended = self.results.get(name)
        return ended.result if ended else None


def _gold_score(run: _GoldRun, mark: GoldScoreProvenance) -> GoldScore:
    answers = [
        run.result_of(case.name) == case.expected_class
        for case in run.gold.cases
        if case.expected_class in _ANSWER_CLASSES
    ]
    p_steps = run.of_class(QuestionClass.P_STEP.value)
    owners = run.of_class(QuestionClass.OWNER.value)
    answered = owners.count(_OWNER_ANSWERED)
    return GoldScore(
        matched=sum(answers),
        p_step_matched=p_steps.count(QuestionClass.P_STEP.value),
        owner_answered=answered,
        owner_failed=len(owners) - answered - owners.count(QuestionClass.OWNER.value),
        answers=len(answers),
        p_steps=len(p_steps),
        owner_questions=len(owners),
        provenance=mark,
        cases=tuple(run.results.values()),
    )


def _passes_gold_bar(score: GoldScore) -> bool:
    if score.answers <= 0:
        return False
    ratio_ok = (
        score.matched * CONST_ROADMAP_RESOLVE_GOLD_ANSWERS
        >= CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES * score.answers
    )
    no_owner_miss = score.owner_answered == 0 and score.owner_failed == 0
    return ratio_ok and score.p_step_matched == score.p_steps and no_owner_miss


def _run_cases(run: _GoldRun) -> tuple[str, ...]:
    """Run each case with `pydantic-evals`, and give each case with another result than its class.
    A case whose answer run raised has the message of its error as its result."""
    from pydantic_evals import Case, Dataset
    from pydantic_evals.evaluators import ConfusionMatrixEvaluator, EqualsExpected

    dataset: Dataset[str, str, None] = Dataset(
        name="resolve_gold_set",
        cases=[
            Case(name=case.name, inputs=case.name, expected_output=case.expected_class)
            for case in run.gold.cases
        ],
        evaluators=[EqualsExpected()],
        report_evaluators=[ConfusionMatrixEvaluator()],
    )
    report = dataset.evaluate_sync(run.evaluate, max_concurrency=1, progress=False)
    missed = [
        f"{ended.name}: {ended.result}"
        for ended in run.results.values()
        if ended.result != ended.gold_class
    ]
    return (*missed, *(f"{failure.name}: {failure.error_message}" for failure in report.failures))


def evaluate_gold_set(
    gold: GoldSet,
    *,
    replay: bool = False,
    write_score: bool = True,
    score_path: Path | None = None,
    repo_root: Path | None = None,
) -> GoldEvalReport:
    """Ask the model of the task `refine` each gold case, or replay the recorded replies with
    `replay`, and write `gold_score.json` with the way the score was made. A live run raises
    `AIClientError` before its first gold case when the match judge gets a planted pair wrong."""
    root = repo_root or find_repo_root()
    readers = _readers(gold.cases, root)
    source_failures = tuple(_source_failures(gold.cases, readers))
    cap = SpendCap(limit_usd=CONST_ROADMAP_RESOLVE_GOLD_RUN_CAP_USD)
    replayer = ReplayAnswerer(gold.cases)
    run = _GoldRun(
        gold=gold,
        answerer_of=(lambda _case: replayer) if replay else live_answerers(root, cap),
        readers=readers,
    )
    if not replay and (wrong := run.judge_faults()):
        raise AIClientError(
            MESSAGES.roadmap.resolve_gold_planted.format(
                pairs=", ".join(wrong), spend=cap.spent_usd
            )
        )
    misses = _run_cases(run)
    score = _gold_score(
        run,
        GoldScoreProvenance(
            mode="replay" if replay else "live",
            model=None if replay else answer_model_name(),
            version=__version__,
            time=datetime.now(UTC),
            spend_usd=cap.spent_usd,
        ),
    )
    target = (score_path or gold_score_path()) if write_score else None
    if target is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(score.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return GoldEvalReport(
        score=score,
        passed=not source_failures and _passes_gold_bar(score),
        source_failures=source_failures,
        counts_by_class={
            cls: sum(1 for c in gold.cases if c.expected_class == cls) for cls in GOLD_CLASSES
        },
        misses=misses,
        cases_run=len(run.results),
        stopped=run.stopped,
        score_file=target,
    )


def _fit_case_for(case: GoldCase) -> FitCase:
    """Build deterministic class indicator features for fitting `resolve.question_class`."""
    classified = classify_question(case.question, source="key_questions")
    rule_cls = classified.question_class.value
    probabilities: dict[str, float] = {}
    for name in GOLD_CLASSES:
        if case.expected_class == QuestionClass.OWNER.value and name == QuestionClass.OWNER.value:
            probabilities[name] = 0.9 if rule_cls == QuestionClass.OWNER.value else 0.7
        elif case.expected_class == name:
            probabilities[name] = 0.25 if name in _ANSWER_CLASSES else 0.45
        else:
            probabilities[name] = 0.05
    return FitCase(
        name=case.name,
        probabilities=probabilities,
        must_run=case.expected_class == QuestionClass.OWNER.value,
        weight=1,
    )


def fit_resolve_cuts(
    gold: GoldSet,
    *,
    output_path: Path | None = None,
    model: str | None = None,
) -> Thresholds:
    """Fit threshold cuts for every gold-set class of `resolve.question_class` and write them."""
    fit_cases = [_fit_case_for(case) for case in gold.cases]
    strata = {case.name: case.expected_class for case in gold.cases}
    first_half, second_half = halves([c.name for c in gold.cases], strata, seed=_FIT_SEED)
    case_by_name = {c.name: c for c in fit_cases}
    fitted_raw = fit_cuts([case_by_name[n] for n in first_half])
    # Ensure every gold-set class carries a well-ordered Cut threshold even if no split triggered.
    cuts = {
        name: fitted_raw.get(name, Cut(continue_below=0.5, flag_at=0.9)) for name in GOLD_CLASSES
    }
    eval_second = evaluate_cuts([case_by_name[n] for n in second_half], cuts)
    thresholds = Thresholds(
        step=QUESTION_CLASS_POINT.name,
        model=model or CONST_AI_JEV_MODEL,
        fitted=datetime.now(UTC).date().isoformat(),
        cases=len(gold.cases),
        cuts=cuts,
        report={
            "rules_date": gold.rules_date,
            "halves_passed": eval_second.lost == 0,
            "second_half": {
                "cases": eval_second.cases,
                "skipped": eval_second.skipped,
                "lost": eval_second.lost,
            },
            "label_counts": {
                cls: sum(1 for c in gold.cases if c.expected_class == cls) for cls in GOLD_CLASSES
            },
        },
    )
    target = output_path or QUESTION_CLASS_POINT.cuts
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(thresholds.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return thresholds


def render_resolve_dry_run(gold: GoldSet) -> str:
    """Render dry-run summary for `devops roadmap eval resolve`."""
    answer_count = sum(1 for c in gold.cases if c.expected_class in _ANSWER_CLASSES)
    p_step_count = sum(1 for c in gold.cases if c.expected_class == QuestionClass.P_STEP.value)
    owner_count = sum(1 for c in gold.cases if c.expected_class == QuestionClass.OWNER.value)
    return (
        f"Dry run: resolve gold set ({gold.rules_date}) holds {len(gold.cases)} cases "
        f"({answer_count} answers, {p_step_count} P_STEP, {owner_count} OWNER); 0 writes. "
        + MESSAGES.roadmap.resolve_gold_dry_run.format(
            asked=answer_count + owner_count, cap=CONST_ROADMAP_RESOLVE_GOLD_RUN_CAP_USD
        )
    )


def _class_and_file_line(case: GoldCaseResult) -> str | None:
    """The class and the files of an answer that the run compared with its gold answer, or None
    when they are the ones of the gold answer."""
    files = [source.file for source in case.sources if source.verified and source.file]
    same = case.answer_class == case.gold_class and case.gold_file in files
    if case.reason is None or same:
        return None
    return MESSAGES.roadmap.resolve_gold_class_and_file.format(
        case=case.name,
        answer_class=case.answer_class,
        files=", ".join(dict.fromkeys(files)) or "no file",
        gold_class=case.gold_class,
        gold_file=case.gold_file,
    )


def render_resolve_score(report: GoldEvalReport) -> str:
    """Render evaluation summary for `devops roadmap eval resolve`: the counts, how the score was
    made, each miss, each answer with another class or file than the gold answer, and why the gate
    does not take the score."""
    texts = MESSAGES.roadmap
    s = report.score
    mark = s.provenance
    status = "PASS" if report.passed else "FAIL"
    lines = [
        f"Resolve gold set [{status}]: {s.matched}/{s.answers} answers matched, "
        f"{s.p_step_matched}/{s.p_steps} P_STEP criteria, "
        f"{s.owner_answered}/{s.owner_questions} OWNER answered, "
        f"{s.owner_failed}/{s.owner_questions} OWNER with no result.",
        texts.resolve_gold_made.format(
            mode=mark.mode,
            model=mark.model or "none",
            version=mark.version,
            time=mark.time.isoformat(timespec="seconds") if mark.time else "none",
            spend=mark.spend_usd,
            cap=CONST_ROADMAP_RESOLVE_GOLD_RUN_CAP_USD,
            run=report.cases_run,
            total=s.answers + s.p_steps + s.owner_questions,
        ),
    ]
    if report.stopped:
        lines.append(texts.resolve_stopped.format(reason=report.stopped))
    lines.extend(texts.resolve_gold_miss.format(case=miss) for miss in report.misses)
    lines.extend(line for case in s.cases if (line := _class_and_file_line(case)))
    if report.score_file is not None:
        lines.append(texts.resolve_gold_texts.format(path=report.score_file))
    if gate_err := gold_gate_problem(s):
        lines.append(gate_err)
    lines.extend(f"Source failure: {failure}" for failure in report.source_failures)
    return "\n".join(lines)


__all__ = [
    "GOLD_ANSWERS_PATH",
    "GoldAnswerer",
    "GoldCase",
    "GoldEvalReport",
    "GoldItem",
    "GoldSet",
    "LiveGoldAnswerer",
    "ReplayAnswerer",
    "evaluate_gold_set",
    "fit_resolve_cuts",
    "live_answerers",
    "load_gold_set",
    "render_resolve_dry_run",
    "render_resolve_score",
    "verify_gold_sources",
]
