"""Offline calibration report for post-attempt evaluation questions (#8496).

Loads one bar file (`bar.json`) and one JSON case file per labelled failed attempt,
splits cases into two failure-class stratified halves with `decision_fit.halves`,
fits a probability floor cut on each half and validates it on the held-out half
(ADR 0044 rule 4), and compares unfloored held-out agreement against failure-class
and run-facts baselines using `pydantic_evals`. Makes no model or network request.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from devops_cli.exceptions.config import ConfigurationError
from devops_cli.roadmap.decision_fit import halves

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

BAR_FILENAME: Final = "bar.json"
REASON_NO_FITTED_CUT: Final = "no fitted cut"
REASON_NO_GAIN_FAILURE_CLASS: Final = "no gain over the failure class"
REASON_NO_GAIN_RUN_FACTS: Final = "no gain over the run facts"
_EPS: Final = 1e-12


class CalibrationBar(BaseModel):
    """Pre-registered acceptance bar stored alongside the calibration cases (ADR 0044)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    min_agreement: float = Field(default=0.80, ge=0.0, le=1.0)
    min_coverage: float = Field(default=0.50, ge=0.0, le=1.0)
    seed: int = 0


class QuestionRecord(BaseModel):
    """Recorded model answer, its probability, and the hand label for one question."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    answer: str
    probability: float = Field(ge=0.0, le=1.0)
    label: str


class CalibrationRunFacts(BaseModel):
    """Run-fact counts recorded on the attempt's `roadmap job evaluation:` line."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    repeat_reads: int | None = None
    repeat_searches: int | None = None
    tool_errors: int | None = None
    context_tokens: int | None = None
    open_findings: int | None = None

    def pattern(self) -> tuple[int, ...]:
        """Encode each count as -1 (unknown/None), 0 (zero), or 1 (non-zero)."""
        values = (
            self.repeat_reads,
            self.repeat_searches,
            self.tool_errors,
            self.context_tokens,
            self.open_findings,
        )
        return tuple(-1 if value is None else (0 if value == 0 else 1) for value in values)


class CalibrationCase(BaseModel):
    """One labelled failed attempt for offline question calibration."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job: str
    repo: str
    item: int
    attempt: int
    failure_class: str
    run_facts: CalibrationRunFacts
    questions: dict[str, QuestionRecord]


class RetainedQuestion(BaseModel):
    """A calibrated question that met the bar on both held-out halves and beat both baselines."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    agreement: float
    cut: float


class RemovedQuestion(BaseModel):
    """A calibrated question removed by the cut rule or a baseline comparison."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    reason: str


class CalibrationReport(BaseModel):
    """JSON output of `devops roadmap eval calibrate`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    attempts: int
    retained: list[RetainedQuestion]
    removed: list[RemovedQuestion]


def _load_json_file(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigurationError(
            f"Could not read calibration JSON file {path}: {exc}",
            details={"path": str(path)},
        ) from exc


def load_calibration_folder(
    cases_dir: Path,
) -> tuple[CalibrationBar, list[tuple[str, CalibrationCase]]]:
    """Load `bar.json` and every attempt JSON case file from `cases_dir`."""
    if not cases_dir.is_dir():
        raise ConfigurationError(
            f"Calibration cases directory does not exist: {cases_dir}",
            details={"path": str(cases_dir)},
        )
    bar_path = cases_dir / BAR_FILENAME
    if not bar_path.is_file():
        raise ConfigurationError(
            f"Calibration bar file {BAR_FILENAME} not found in {cases_dir}",
            details={"path": str(bar_path)},
        )
    try:
        bar = CalibrationBar.model_validate(_load_json_file(bar_path))
    except ValidationError as exc:
        raise ConfigurationError(
            f"Invalid calibration bar in {bar_path}: {exc}",
            details={"path": str(bar_path)},
        ) from exc

    case_paths = sorted(
        path
        for path in cases_dir.iterdir()
        if path.is_file() and path.suffix == ".json" and path.name != BAR_FILENAME
    )
    if not case_paths:
        raise ConfigurationError(
            f"No calibration case JSON files found in {cases_dir}",
            details={"path": str(cases_dir)},
        )

    loaded: list[tuple[str, CalibrationCase]] = []
    for path in case_paths:
        try:
            case = CalibrationCase.model_validate(_load_json_file(path))
        except ValidationError as exc:
            raise ConfigurationError(
                f"Invalid calibration case in {path}: {exc}",
                details={"path": str(path)},
            ) from exc
        loaded.append((path.stem, case))
    return bar, loaded


def _agreement_via_pydantic_evals(
    dataset_name: str,
    pairs: Sequence[tuple[str, str, str]],
) -> float:
    """Compute exact-match agreement over `(case_name, predicted, label)` using pydantic-evals."""
    if not pairs:
        return 0.0
    from pydantic_evals import Case, Dataset
    from pydantic_evals.evaluators import EqualsExpected

    predictions = {name: predicted for name, predicted, _ in pairs}
    dataset: Dataset[str, str, None] = Dataset(
        name=dataset_name,
        cases=[Case(name=name, inputs=name, expected_output=label) for name, _, label in pairs],
        evaluators=[EqualsExpected()],
    )
    report = dataset.evaluate_sync(
        lambda case_name: predictions[case_name], max_concurrency=1, progress=False
    )
    matched = sum(
        1
        for item in report.cases
        if item.assertions.get("EqualsExpected") and item.assertions["EqualsExpected"].value
    )
    return matched / len(pairs)


def _meets_bar(
    cases: Sequence[tuple[str, CalibrationCase]],
    question: str,
    floor: float,
    bar: CalibrationBar,
) -> tuple[bool, float]:
    """Return `(passes_bar, agreement)` for `cases` at or above probability `floor`."""
    if not cases:
        return False, 0.0
    covered = [
        (name, case.questions[question].answer, case.questions[question].label)
        for name, case in cases
        if case.questions[question].probability >= floor
    ]
    coverage = len(covered) / len(cases)
    if coverage + _EPS < bar.min_coverage or not covered:
        return False, 0.0
    agreement = _agreement_via_pydantic_evals(f"calibrate_{question}_cut", covered)
    return agreement + _EPS >= bar.min_agreement, agreement


def _fit_floor(
    fit_cases: Sequence[tuple[str, CalibrationCase]],
    question: str,
    bar: CalibrationBar,
) -> float | None:
    """Return the lowest probability floor in `fit_cases` that reaches `bar`, or None."""
    candidate_floors = sorted({case.questions[question].probability for _, case in fit_cases})
    for floor in candidate_floors:
        passes, _ = _meets_bar(fit_cases, question, floor, bar)
        if passes:
            return floor
    return None


def _most_frequent_label(labels: Sequence[str]) -> str:
    """Return the most frequent label with deterministic lexicographical tie-breaking."""
    counts = Counter(labels)
    best_count = max(counts.values())
    return min(label for label, count in counts.items() if count == best_count)


def _baseline_agreement(
    fit_cases: Sequence[tuple[str, CalibrationCase]],
    eval_cases: Sequence[tuple[str, CalibrationCase]],
    question: str,
    key_fn: Callable[[CalibrationCase], object],
    dataset_name: str,
) -> float:
    """Fit a majority-label baseline grouped by `key_fn` on `fit_cases` and score on `eval_cases`."""
    if not eval_cases or not fit_cases:
        return 0.0
    grouped: dict[object, list[str]] = {}
    all_labels: list[str] = []
    for _, case in fit_cases:
        label = case.questions[question].label
        all_labels.append(label)
        grouped.setdefault(key_fn(case), []).append(label)
    fallback = _most_frequent_label(all_labels)
    lookup = {group: _most_frequent_label(labels) for group, labels in grouped.items()}
    pairs = [
        (name, lookup.get(key_fn(case), fallback), case.questions[question].label)
        for name, case in eval_cases
    ]
    return _agreement_via_pydantic_evals(dataset_name, pairs)


def _calibrate_question(
    question: str,
    cases_a: Sequence[tuple[str, CalibrationCase]],
    cases_b: Sequence[tuple[str, CalibrationCase]],
    bar: CalibrationBar,
) -> RetainedQuestion | RemovedQuestion:
    """Evaluate one question across swapped halves for fitted cut and baseline gains."""
    if not cases_a or not cases_b:
        return RemovedQuestion(name=question, reason=REASON_NO_FITTED_CUT)

    floor_a = _fit_floor(cases_a, question, bar)
    floor_b = _fit_floor(cases_b, question, bar)
    if floor_a is None or floor_b is None:
        return RemovedQuestion(name=question, reason=REASON_NO_FITTED_CUT)

    pass_b, agree_cut_b = _meets_bar(cases_b, question, floor_a, bar)
    pass_a, agree_cut_a = _meets_bar(cases_a, question, floor_b, bar)
    if not (pass_a and pass_b):
        return RemovedQuestion(name=question, reason=REASON_NO_FITTED_CUT)

    unfloored_a = _agreement_via_pydantic_evals(
        f"calibrate_{question}_unfloored_a",
        [
            (name, case.questions[question].answer, case.questions[question].label)
            for name, case in cases_a
        ],
    )
    unfloored_b = _agreement_via_pydantic_evals(
        f"calibrate_{question}_unfloored_b",
        [
            (name, case.questions[question].answer, case.questions[question].label)
            for name, case in cases_b
        ],
    )
    mean_unfloored = (unfloored_a + unfloored_b) / 2.0

    fc_mean = (
        _baseline_agreement(
            cases_a, cases_b, question, lambda c: c.failure_class, f"calibrate_{question}_fc_b"
        )
        + _baseline_agreement(
            cases_b, cases_a, question, lambda c: c.failure_class, f"calibrate_{question}_fc_a"
        )
    ) / 2.0
    rf_mean = (
        _baseline_agreement(
            cases_a,
            cases_b,
            question,
            lambda c: c.run_facts.pattern(),
            f"calibrate_{question}_rf_b",
        )
        + _baseline_agreement(
            cases_b,
            cases_a,
            question,
            lambda c: c.run_facts.pattern(),
            f"calibrate_{question}_rf_a",
        )
    ) / 2.0

    best_baseline = max(fc_mean, rf_mean)
    if mean_unfloored < best_baseline or math.isclose(mean_unfloored, best_baseline, abs_tol=_EPS):
        reason = (
            REASON_NO_GAIN_RUN_FACTS if rf_mean > fc_mean + _EPS else REASON_NO_GAIN_FAILURE_CLASS
        )
        return RemovedQuestion(name=question, reason=reason)

    return RetainedQuestion(
        name=question,
        agreement=round((agree_cut_a + agree_cut_b) / 2.0, 4),
        cut=round(max(floor_a, floor_b), 4),
    )


def calibrate_cases(
    cases: Sequence[tuple[str, CalibrationCase]],
    bar: CalibrationBar,
) -> CalibrationReport:
    """Calibrate every question present across `cases` using `bar`."""
    by_name: Mapping[str, CalibrationCase] = dict(cases)
    names = [name for name, _ in cases]
    strata = {name: case.failure_class for name, case in cases}
    half_a_names, half_b_names = halves(names, strata, seed=bar.seed)

    question_names = sorted({q for _, case in cases for q in case.questions})
    retained: list[RetainedQuestion] = []
    removed: list[RemovedQuestion] = []
    for question in question_names:
        cases_a = [
            (name, by_name[name]) for name in half_a_names if question in by_name[name].questions
        ]
        cases_b = [
            (name, by_name[name]) for name in half_b_names if question in by_name[name].questions
        ]
        outcome = _calibrate_question(question, cases_a, cases_b, bar)
        if isinstance(outcome, RetainedQuestion):
            retained.append(outcome)
        else:
            removed.append(outcome)
    return CalibrationReport(attempts=len(cases), retained=retained, removed=removed)


def calibrate_folder(cases_dir: Path) -> CalibrationReport:
    """Load a calibration folder and compute the offline calibration report."""
    bar, cases = load_calibration_folder(cases_dir)
    return calibrate_cases(cases, bar)


__all__ = [
    "BAR_FILENAME",
    "REASON_NO_FITTED_CUT",
    "REASON_NO_GAIN_FAILURE_CLASS",
    "REASON_NO_GAIN_RUN_FACTS",
    "CalibrationBar",
    "CalibrationCase",
    "CalibrationReport",
    "CalibrationRunFacts",
    "QuestionRecord",
    "RemovedQuestion",
    "RetainedQuestion",
    "calibrate_cases",
    "calibrate_folder",
    "load_calibration_folder",
]
