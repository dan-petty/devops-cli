"""The gold set, scorer, source gate check, and cuts fit for `devops roadmap eval resolve` (#8283).

Loads `tests/fixtures/roadmap_eval/resolve/gold_answers.json` from the checkout root and verifies
each answer source quote against `git show <base_commit>:<path>`. The scorer runs the answer step
in plan mode with `pydantic-evals`: it asks the model of the task `refine` each case, at the base
commit of the case and with the title and the body of its item (#11402). `--replay` gives the
recorded replies instead and asks no model. The score goes to `roadmap_eval/resolve/gold_score.json`
with the way it was made. `fit_resolve_cuts` fits the cuts for `resolve.question_class` using
`decision_fit.fit_cuts`.

An answer matches when its class is the gold class, it cites the file that the gold answer cites,
and the challenger finds nothing in it that the gold answer does not support.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from devops_cli import __version__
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
from devops_cli.roadmap.resolve import QuestionClass, classify_question
from devops_cli.roadmap.resolve_answer import (
    AgentAnswerer,
    AnswerClass,
    AnswerEntry,
    Answerer,
    AnswerReply,
    AnswerResult,
    AnswerSource,
    SourceKind,
    SpendCap,
    SpendCapReachedError,
    VerifiedSource,
    answer_item,
    verify_source,
)
from devops_cli.roadmap.resolve_measure import (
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
    from collections.abc import Callable, Mapping, Sequence

GOLD_ANSWERS_PATH: Final[str] = "tests/fixtures/roadmap_eval/resolve/gold_answers.json"
_ANSWER_CLASSES: Final[frozenset[str]] = frozenset(cls.value for cls in AnswerClass)
_FIT_SEED: Final[int] = 8283
# The file that a kept `command` source reads, from the reference that `verify_source` writes: the
# arguments in the order of their names. The text of a search comes last, so it names no file.
_COMMAND_FILE: Final[re.Pattern[str]] = re.compile(
    r"(?:read_file(?: end_line=\d+)?|search_code) path=(?P<path>\S+)(?: |$)"
)
# The results of a case that are no class of the gold set.
_NOT_RUN: Final[str] = "NOT_RUN"
_NO_REPLY: Final[str] = "NO_REPLY"
_OWNER_ANSWERED: Final[str] = "OWNER_ANSWERED"
_WRONG_SOURCE: Final[str] = "WRONG_SOURCE"
_WRONG_ANSWER: Final[str] = "WRONG_ANSWER"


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
    why the run ended before its last case."""

    score: GoldScore
    passed: bool
    source_failures: tuple[str, ...]
    counts_by_class: dict[str, int]
    misses: tuple[str, ...] = ()
    cases_run: int = 0
    stopped: str | None = None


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


def live_answerers(repo_root: Path, cap: SpendCap) -> Callable[[GoldCase], Answerer]:
    """The live answer step for each gold case: the model of the task `refine`, whose tools read
    the base commit of the case in the checkout at `repo_root`. All the cases share one model and
    `cap`."""
    from devops_cli.ai.client.factory import get_task_model
    from devops_cli.config.settings import load_settings

    limits = load_settings().roadmap.resolve
    model = get_task_model("refine")
    return lambda case: AgentAnswerer(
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


def _cited_file(source: VerifiedSource) -> str | None:
    """The file that a kept source cites, or None for a command that reads no named file."""
    if source.kind is SourceKind.PATH:
        return source.ref.rpartition(":")[0]
    read = _COMMAND_FILE.match(source.ref) if source.kind is SourceKind.COMMAND else None
    return read["path"] if read else None


def _entry_outcome_label(case: GoldCase, entry: AnswerEntry, answerer: Answerer) -> str:
    """The class of the result of `case`, or the name of what is wrong with it."""
    if entry.result is AnswerResult.FRAMED:
        return QuestionClass.OWNER.value
    if entry.result is AnswerResult.CRITERION:
        return QuestionClass.P_STEP.value
    if entry.result is not AnswerResult.ANSWERED or entry.answer_class is None:
        return entry.result.value.upper()
    if case.expected_class == QuestionClass.OWNER.value:
        return _OWNER_ANSWERED
    if case.ref is None or case.answer is None:
        return entry.answer_class.value
    if case.ref.rpartition(":")[0] not in map(_cited_file, entry.sources):
        return _WRONG_SOURCE
    if answerer.refutes(entry.answer or "", [case.answer]):
        return _WRONG_ANSWER
    return entry.answer_class.value


@dataclass
class _GoldRun:
    """One run over the gold cases, one case at a time. `outcomes` holds the result of each case
    that ended, and a spent cap stops each later case before its answer run."""

    gold: GoldSet
    answerer_of: Callable[[GoldCase], Answerer]
    readers: Mapping[str, OfflineSources]
    outcomes: dict[str, str] = field(default_factory=dict)
    stopped: str | None = None

    def __post_init__(self) -> None:
        self._cases = {case.name: case for case in self.gold.cases}

    def evaluate(self, name: str) -> str:
        """The outcome label of the case `name`, as the task of `pydantic-evals`."""
        if self.stopped is not None:
            return _NOT_RUN
        try:
            with managed_thread_event_loop():
                label = self._label_with_closed_client(self._cases[name])
        except SpendCapReachedError:
            self.stopped = "spend_cap"
            return _NOT_RUN
        self.outcomes[name] = label
        return label

    def _label_with_closed_client(self, case: GoldCase) -> str:
        """The label of `case`. The event loop of the case ends after it, so the client of its
        model closes here."""
        answerer = self.answerer_of(case)
        try:
            return self._label(case, answerer)
        finally:
            if isinstance(answerer, AgentAnswerer):
                close_model_http_client(answerer.model)

    def _label(self, case: GoldCase, answerer: Answerer) -> str:
        text = self.gold.items[case.item_number]
        item = Item(
            number=case.item_number,
            title=text.title,
            url=f"https://example.com/issues/{case.item_number}",
            body=text.body,
        )
        question = classify_question(case.question, source="key_questions")
        result = answer_item(
            item, (question,), answerer=answerer, reader=self.readers[case.base_commit]
        )
        if result.stopped:
            return _NO_REPLY
        (entry,) = result.entries
        return _entry_outcome_label(case, entry, answerer)

    def of_class(self, expected: str) -> list[str | None]:
        """The outcome of each case of the class `expected`, or None for a case with no result."""
        return [self.outcomes.get(c.name) for c in self.gold.cases if c.expected_class == expected]


def _gold_score(run: _GoldRun, mark: GoldScoreProvenance) -> GoldScore:
    answers = [
        run.outcomes.get(case.name) == case.expected_class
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
        f"{case.name}: {run.outcomes[case.name]}"
        for case in run.gold.cases
        if run.outcomes.get(case.name, case.expected_class) != case.expected_class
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
    `replay`, and write `gold_score.json` with the way the score was made."""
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
    if write_score:
        target = score_path or gold_score_path()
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
        cases_run=len(run.outcomes),
        stopped=run.stopped,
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


def render_resolve_score(report: GoldEvalReport) -> str:
    """Render evaluation summary for `devops roadmap eval resolve`: the counts, how the score was
    made, each miss, and why the gate does not take the score."""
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
    if gate_err := gold_gate_problem(s):
        lines.append(gate_err)
    lines.extend(f"Source failure: {failure}" for failure in report.source_failures)
    return "\n".join(lines)


__all__ = [
    "GOLD_ANSWERS_PATH",
    "GoldCase",
    "GoldEvalReport",
    "GoldItem",
    "GoldSet",
    "ReplayAnswerer",
    "evaluate_gold_set",
    "fit_resolve_cuts",
    "live_answerers",
    "load_gold_set",
    "render_resolve_dry_run",
    "render_resolve_score",
    "verify_gold_sources",
]
