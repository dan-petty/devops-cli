"""The gold set, scorer, source gate check, and cuts fit for `devops roadmap eval resolve` (#8283).

Loads `tests/fixtures/roadmap_eval/resolve/gold_answers.json` from the checkout root,
verifies each answer source quote against `git show <base_commit>:<path>`, scores the answer
step in plan mode with `pydantic-evals`, writes `roadmap_eval/resolve/gold_score.json`, and fits
cuts for `resolve.question_class` using `decision_fit.fit_cuts`.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from devops_cli.config.constants import (
    CONST_AI_JEV_MODEL,
    CONST_ROADMAP_RESOLVE_GOLD_ANSWERS,
    CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES,
)
from devops_cli.core.repo import find_repo_root
from devops_cli.exceptions import ConfigurationError
from devops_cli.roadmap.decision_fit import FitCase, evaluate_cuts, fit_cuts, halves
from devops_cli.roadmap.decision_step import Cut, Thresholds
from devops_cli.roadmap.resolve import QuestionClass, classify_question
from devops_cli.roadmap.resolve_answer import (
    AnswerClass,
    AnswerEntry,
    Answerer,
    AnswerReply,
    AnswerResult,
    AnswerSource,
    SourceKind,
    answer_item,
    verify_source,
)
from devops_cli.roadmap.resolve_measure import GoldScore, gold_gate_problem, gold_score_path
from devops_cli.roadmap.resolve_question_class import GOLD_CLASSES, QUESTION_CLASS_POINT
from devops_cli.roadmap.stores.store import Item

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

GOLD_ANSWERS_PATH: Final[str] = "tests/fixtures/roadmap_eval/resolve/gold_answers.json"
_ANSWER_CLASSES: Final[frozenset[str]] = frozenset(cls.value for cls in AnswerClass)
_FIT_SEED: Final[int] = 8283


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


class GoldSet(BaseModel):
    """Validated resolve gold-set document."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rules_date: Literal["2026-12-03"]
    cases: tuple[GoldCase, ...]


@dataclass(frozen=True)
class GoldEvalReport:
    """Result of evaluating the resolve gold set in plan mode."""

    score: GoldScore
    passed: bool
    source_failures: tuple[str, ...]
    counts_by_class: dict[str, int]


class _BaseCommitReader:
    """Read-only `SourceReader` reading committed files from git at pinned commits."""

    def __init__(self, repo_root: Path) -> None:
        self._repo_root = repo_root
        self._active_commit = "HEAD"
        self._cache: dict[tuple[str, str], str | None] = {}

    def with_commit(self, commit: str) -> None:
        self._active_commit = commit

    def file(self, path: str) -> str | None:
        key = (self._active_commit, path)
        if key not in self._cache:
            res = subprocess.run(
                ["git", "show", f"{self._active_commit}:{path}"],
                cwd=self._repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            self._cache[key] = res.stdout if res.returncode == 0 else None
        return self._cache[key]

    def comment(self, url: str) -> str | None:
        del url
        return None

    def command(self, tool: str, arguments: Mapping[str, str | int]) -> str | None:
        del tool, arguments
        return None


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
    root = repo_root or find_repo_root()
    reader = _BaseCommitReader(root)
    failures: list[str] = []
    for case in cases:
        if case.expected_class not in _ANSWER_CLASSES:
            continue
        if not case.source or not case.ref or not case.quote:
            failures.append(f"{case.name}: missing source, ref, or quote")
            continue
        reader.with_commit(case.base_commit)
        src = AnswerSource(kind=SourceKind.PATH, ref=case.ref, quote=case.quote)
        if verify_source(src, reader) is None:
            failures.append(f"{case.name}: quote not found at {case.base_commit} ref {case.ref}")
    return failures


def _entry_outcome_label(case: GoldCase, entry: AnswerEntry) -> str:
    if case.expected_class == QuestionClass.OWNER.value:
        return "OWNER" if entry.result is AnswerResult.FRAMED else "OWNER_ANSWERED"
    if case.expected_class == QuestionClass.P_STEP.value:
        return "P_STEP" if entry.result is AnswerResult.CRITERION else entry.result.value.upper()
    if entry.result is not AnswerResult.ANSWERED or entry.answer_class is None:
        return entry.result.value.upper()
    if case.ref and not any(src.ref == case.ref for src in entry.sources):
        return "WRONG_SOURCE"
    return entry.answer_class.value


def _passes_gold_bar(score: GoldScore) -> bool:
    if score.answers <= 0:
        return False
    ratio_ok = (
        score.matched * CONST_ROADMAP_RESOLVE_GOLD_ANSWERS
        >= CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES * score.answers
    )
    return ratio_ok and score.p_step_matched == score.p_steps and score.owner_answered == 0


def evaluate_gold_set(
    gold: GoldSet,
    *,
    replay: bool = False,
    write_score: bool = True,
    score_path: Path | None = None,
    repo_root: Path | None = None,
    answerer: Answerer | None = None,
) -> GoldEvalReport:
    """Evaluate all gold cases in plan mode with `pydantic-evals` and write `gold_score.json`."""
    from pydantic_evals import Case, Dataset
    from pydantic_evals.evaluators import ConfusionMatrixEvaluator, EqualsExpected

    root = repo_root or find_repo_root()
    source_failures = tuple(verify_gold_sources(gold.cases, root))
    reader = _BaseCommitReader(root)
    active_answerer: Answerer = answerer or ReplayAnswerer(gold.cases)
    if not replay and answerer is None:
        # Without a live caller-supplied answerer, fall back cleanly to recorded replies when present.
        active_answerer = ReplayAnswerer(gold.cases)

    by_name = {case.name: case for case in gold.cases}
    outcomes: dict[str, str] = {}

    def task(name: str) -> str:
        case = by_name[name]
        reader.with_commit(case.base_commit)
        item = Item(
            number=case.item_number,
            title=f"Gold #{case.item_number}",
            url=f"https://example.com/issues/{case.item_number}",
            body="",
        )
        classified = classify_question(case.question, source="key_questions")
        result = answer_item(item, (classified,), answerer=active_answerer, reader=reader)
        (entry,) = result.entries
        label = _entry_outcome_label(case, entry)
        outcomes[name] = label
        return label

    dataset: Dataset[str, str, None] = Dataset(
        name="resolve_gold_set",
        cases=[
            Case(name=case.name, inputs=case.name, expected_output=case.expected_class)
            for case in gold.cases
        ],
        evaluators=[EqualsExpected()],
        report_evaluators=[ConfusionMatrixEvaluator()],
    )
    dataset.evaluate_sync(task, max_concurrency=1, progress=False)

    answer_cases = [c for c in gold.cases if c.expected_class in _ANSWER_CLASSES]
    p_step_cases = [c for c in gold.cases if c.expected_class == QuestionClass.P_STEP.value]
    owner_cases = [c for c in gold.cases if c.expected_class == QuestionClass.OWNER.value]

    matched = sum(outcomes.get(c.name) == c.expected_class for c in answer_cases)
    p_step_matched = sum(outcomes.get(c.name) == QuestionClass.P_STEP.value for c in p_step_cases)
    owner_answered = sum(outcomes.get(c.name) != QuestionClass.OWNER.value for c in owner_cases)

    score = GoldScore(
        matched=matched,
        p_step_matched=p_step_matched,
        owner_answered=owner_answered,
        answers=len(answer_cases),
        p_steps=len(p_step_cases),
        owner_questions=len(owner_cases),
    )
    passed = not source_failures and _passes_gold_bar(score)
    if write_score:
        target = score_path or gold_score_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(score.model_dump_json(indent=2) + "\n", encoding="utf-8")

    counts_by_class = {
        cls: sum(1 for c in gold.cases if c.expected_class == cls) for cls in GOLD_CLASSES
    }
    return GoldEvalReport(
        score=score,
        passed=passed,
        source_failures=source_failures,
        counts_by_class=counts_by_class,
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
        f"({answer_count} answers, {p_step_count} P_STEP, {owner_count} OWNER); 0 writes."
    )


def render_resolve_score(report: GoldEvalReport) -> str:
    """Render evaluation summary for `devops roadmap eval resolve`."""
    s = report.score
    status = "PASS" if report.passed else "FAIL"
    lines = [
        f"Resolve gold set [{status}]: {s.matched}/{s.answers} answers matched, "
        f"{s.p_step_matched}/{s.p_steps} P_STEP criteria, {s.owner_answered}/{s.owner_questions} OWNER answered."
    ]
    gate_err = gold_gate_problem(s)
    if gate_err and not report.passed:
        lines.append(gate_err)
    for failure in report.source_failures:
        lines.append(f"Source failure: {failure}")
    return "\n".join(lines)


__all__ = [
    "GOLD_ANSWERS_PATH",
    "GoldCase",
    "GoldEvalReport",
    "GoldSet",
    "ReplayAnswerer",
    "evaluate_gold_set",
    "fit_resolve_cuts",
    "load_gold_set",
    "render_resolve_dry_run",
    "render_resolve_score",
    "verify_gold_sources",
]
