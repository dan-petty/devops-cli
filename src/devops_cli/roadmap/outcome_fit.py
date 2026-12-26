"""Weekly Phase B fit of soft-cap values, decision-point cuts, and Wilson fix rates (#4871).

Runs only for jobs that hold 80% (`JobGrade.ACCEPTABLE` or better from `job_grade.measure_grade`).
Reads joined `decision` and `decision outcome` records over 14 days (widening to 28 days when
the 14-day window holds fewer than 30 labelled outcomes), fits point cuts with swapped held-out
halves checks (`decision_fit`), fits 0.95 soft-cap quantiles via `SurvfuncRight` with cap-stopped
runs right-censored when `n >= 59`, refits per-code Wilson intervals exclusively via
`job_grade.wilson_interval`, enforces 25% per-run clamps, honors pinned values, keeps hard
ceilings reviewed (proposing ceiling increases only in PR text), leaves losing-hold jobs at their
last values in `rule` mode, and opens one draft PR on a topic branch without pushing to `main`.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol

import numpy as np
from pydantic import BaseModel, ConfigDict

from devops_cli.config.constants import (
    CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES,
    CONST_ROADMAP_DECISION_POINT_FIT_MIN_PER_LABEL,
    CONST_ROADMAP_FIT_CLAMP_RATIO,
    CONST_ROADMAP_FIT_SOFT_VALUE_MIN_RUNS,
    CONST_ROADMAP_FIT_SOFT_VALUE_QUANTILE,
    CONST_ROADMAP_FIT_WIDENED_WINDOW_DAYS,
    CONST_ROADMAP_FIT_WINDOW_DAYS,
)
from devops_cli.exceptions import GitHubNotFoundError, ValidationError
from devops_cli.roadmap.decision_fit import (
    CutScore,
    FitCase,
    evaluate_cuts,
    fit_cuts,
    halves,
)
from devops_cli.roadmap.decision_point import (
    DecisionRecord,
    Join,
    Mode,
    OutcomeRecord,
    join,
    parse_record,
)
from devops_cli.roadmap.decision_step import Cut, Thresholds
from devops_cli.roadmap.decision_table import FIT_BAR_POINTS
from devops_cli.roadmap.job_grade import JobGrade, wilson_interval
from devops_cli.roadmap.soft_cap_defaults import (
    SOFT_CAP_DEFAULTS_FILE,
    SoftCapDefaults,
    SoftCapEntry,
)
from devops_cli.roadmap.steps.grade_check import DailyGradeSnapshot, evaluate_held_grade

if TYPE_CHECKING:
    from devops_cli.github.client import GitHubClient
    from devops_cli.github.session import GitHubSession

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

_HELD_GRADES: Final[frozenset[JobGrade]] = frozenset(
    {JobGrade.ACCEPTABLE, JobGrade.WELL, JobGrade.CHECK_MEASURE}
)
_FILE_MODE: Final[str] = "100644"


@dataclass(frozen=True)
class SoftRun:
    """One measured run observation for a soft-cap signal."""

    value: float
    cap_stopped: bool = False


@dataclass(frozen=True)
class SoftFitResult:
    """Result of fitting one soft-cap signal."""

    signal: str
    value: float
    source: str
    n: int
    window_days: int
    clamped: bool = False
    proposed_ceiling: float | None = None
    changed: bool = False


@dataclass(frozen=True)
class CutFitResult:
    """Result of fitting cuts for one decision point."""

    point: str
    thresholds: Thresholds
    source: str
    n: int
    window_days: int
    halves_passed: bool
    changed: bool
    clamped_lost: int | None = None


@dataclass(frozen=True)
class CodeOutcome:
    """Aggregated repair counts for one refusal reason code."""

    code: str
    fixes: int
    attempts: int


class FixRateEntry(BaseModel):
    """Refitted per-code Wilson rate stored under `report.fix_rates`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    fixes: int
    attempts: int
    point: float
    lower: float
    upper: float


@dataclass(frozen=True)
class JobOutcomeData:
    """Measured daily grade snapshots, decision/outcome records, and soft-cap observations."""

    daily_snapshots: Sequence[DailyGradeSnapshot] = ()
    attempts: int = 0
    successes: int = 0
    first_pass: int | None = None
    decisions_14d: Sequence[DecisionRecord] = ()
    outcomes_14d: Sequence[OutcomeRecord] = ()
    decisions_28d: Sequence[DecisionRecord] = ()
    outcomes_28d: Sequence[OutcomeRecord] = ()
    soft_runs: Mapping[str, Sequence[SoftRun]] = field(default_factory=dict)
    code_outcomes: Sequence[CodeOutcome] = ()
    point_jobs: Sequence[str] = ()


@dataclass(frozen=True)
class OutcomeFitReport:
    """Summary returned by a weekly Phase B fit run."""

    pull_number: int | None
    proposed_ceilings: dict[str, float]
    point_modes: dict[str, Mode]
    cut_results: dict[str, CutFitResult]
    soft_results: dict[str, SoftFitResult]
    fix_rates: dict[str, FixRateEntry]
    held_jobs: tuple[str, ...]
    unheld_jobs: tuple[str, ...]


class PullWriter(Protocol):
    """Pull-request writer used to deliver updated cuts and defaults files."""

    def open_pull(
        self,
        *,
        branch: str,
        base: str,
        title: str,
        body: str,
        files: dict[str, str],
    ) -> int:
        """Commit `files` on `branch` from `base` and open or update a pull request."""
        ...


class GitHubPullWriter:
    """Writes changed JSON files to a topic branch via Git Trees and opens a draft PR."""

    def __init__(self, session: GitHubSession, client: GitHubClient, repo: str) -> None:
        self._session = session
        self._client = client
        self._repo = repo

    def open_pull(
        self,
        *,
        branch: str,
        base: str,
        title: str,
        body: str,
        files: dict[str, str],
    ) -> int:
        """Push one commit onto `branch` (never `base`) and create a draft pull request."""
        if branch == base:
            raise ValidationError(
                f"Refusing to push outcome fit changes directly to base branch {base}"
            )
        ref_data = self._session.rest("GET", f"/repos/{self._repo}/git/ref/heads/{base}")
        base_sha = str(ref_data["object"]["sha"])
        base_commit = self._session.rest("GET", f"/repos/{self._repo}/git/commits/{base_sha}")
        tree_sha = str(base_commit["tree"]["sha"])
        if files:
            tree = self._session.rest(
                "POST",
                f"/repos/{self._repo}/git/trees",
                body={
                    "base_tree": tree_sha,
                    "tree": [
                        {"path": path, "mode": _FILE_MODE, "type": "blob", "content": content}
                        for path, content in sorted(files.items())
                    ],
                },
            )
            tree_sha = str(tree["sha"])
        created = self._session.rest(
            "POST",
            f"/repos/{self._repo}/git/commits",
            body={"message": title, "tree": tree_sha, "parents": [base_sha]},
        )
        head_sha = str(created["sha"])
        existing_open = self._client.find_open_pull(self._repo, head=branch, base=base)
        if existing_open is not None:
            self._session.rest(
                "PATCH",
                f"/repos/{self._repo}/git/refs/heads/{branch}",
                body={"sha": head_sha, "force": True},
            )
            self._client.update_pull(self._repo, existing_open.number, title=title, body=body)
            return existing_open.number
        try:
            self._session.rest("GET", f"/repos/{self._repo}/git/ref/heads/{branch}")
            self._session.rest(
                "PATCH",
                f"/repos/{self._repo}/git/refs/heads/{branch}",
                body={"sha": head_sha, "force": True},
            )
        except GitHubNotFoundError:
            self._session.rest(
                "POST",
                f"/repos/{self._repo}/git/refs",
                body={"ref": f"refs/heads/{branch}", "sha": head_sha},
            )
        pull = self._client.create_draft_pull(
            self._repo, title=title, body=body, head=branch, base=base
        )
        return pull.number


def join_log_lines(decision_lines: Sequence[str], outcome_lines: Sequence[str]) -> Join:
    """Parse decision and outcome log lines and join each decision with its outcome by id."""
    decisions: list[DecisionRecord] = []
    outcomes: list[OutcomeRecord] = []
    for line in decision_lines:
        parsed = parse_record(line.strip())
        if isinstance(parsed, DecisionRecord):
            decisions.append(parsed)
    for line in outcome_lines:
        parsed = parse_record(line.strip())
        if isinstance(parsed, OutcomeRecord):
            outcomes.append(parsed)
    return join(decisions, outcomes)


def select_window_records(
    decisions_14d: Sequence[DecisionRecord],
    outcomes_14d: Sequence[OutcomeRecord],
    decisions_28d: Sequence[DecisionRecord] = (),
    outcomes_28d: Sequence[OutcomeRecord] = (),
) -> tuple[int, Sequence[DecisionRecord], Sequence[OutcomeRecord]]:
    """Select 14-day window unless labelled outcomes are below 30 and 28-day records exist."""
    joined_14 = join(decisions_14d, outcomes_14d)
    if (
        len(joined_14.cases) < CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES
        and decisions_28d
        and outcomes_28d
    ):
        logger.info(
            "outcome_fit window=28d reason=few_samples_14d labelled_14d=%d",
            len(joined_14.cases),
        )
        return CONST_ROADMAP_FIT_WIDENED_WINDOW_DAYS, decisions_28d, outcomes_28d
    return CONST_ROADMAP_FIT_WINDOW_DAYS, decisions_14d, outcomes_14d


def _log_signal(
    signal: str, *, value: float, source: str, n: int, window_days: int, clamped: bool = False
) -> None:
    """Emit one structured signal line holding value, source, n, and window."""
    logger.info(
        "outcome_fit signal=%s value=%.4f source=%s n=%d window=%dd clamped=%s",
        signal,
        value,
        source,
        n,
        window_days,
        str(clamped).lower(),
    )


def _clamp_value(previous: float, raw: float, *, name: str) -> tuple[float, bool]:
    """Clamp `raw` to within 25% of `previous` and log when clamped."""
    if previous <= 0:
        return round(raw, 4), False
    low = previous * (1.0 - CONST_ROADMAP_FIT_CLAMP_RATIO)
    high = previous * (1.0 + CONST_ROADMAP_FIT_CLAMP_RATIO)
    if raw > high:
        clamped = round(high, 4)
        logger.info(
            "outcome_fit clamped signal=%s previous=%.4f raw=%.4f clamped=%.4f",
            name,
            previous,
            raw,
            clamped,
        )
        return clamped, True
    if raw < low:
        clamped = round(low, 4)
        logger.info(
            "outcome_fit clamped signal=%s previous=%.4f raw=%.4f clamped=%.4f",
            name,
            previous,
            raw,
            clamped,
        )
        return clamped, True
    return round(raw, 4), False


def _default_bar(score: CutScore) -> bool:
    """Default ADR 0044 held-out half bar: zero missed must-run cases."""
    return score.lost == 0


def _check_swapped_halves(
    fit_cases: Sequence[FitCase], bar_fn: Callable[[CutScore], bool]
) -> tuple[bool, CutScore, CutScore]:
    """Fit on one fixed half and check the bar on the other, repeated with halves swapped."""
    by_name = {case.name: case for case in fit_cases}
    strata = {case.name: ("1" if case.must_run else "0") for case in fit_cases}
    first_names, second_names = halves(sorted(by_name), strata, seed=0)
    first_cases = [by_name[name] for name in first_names]
    second_cases = [by_name[name] for name in second_names]
    score_b = evaluate_cuts(second_cases, fit_cuts(first_cases))
    score_a = evaluate_cuts(first_cases, fit_cuts(second_cases))
    passed = bar_fn(score_b) and bar_fn(score_a)
    return passed, score_a, score_b


def _keep_default_cuts(
    point_name: str,
    previous_thresholds: Thresholds,
    *,
    n: int,
    window_days: int,
    halves_passed: bool,
    clamped_lost: int | None = None,
) -> CutFitResult:
    for q_name, cut in previous_thresholds.cuts.items():
        source = "pinned" if (previous_thresholds.pinned or cut.pinned) else "default"
        _log_signal(
            f"{point_name}.{q_name}.continue_below",
            value=cut.continue_below,
            source=source,
            n=n,
            window_days=window_days,
        )
    return CutFitResult(
        point=point_name,
        thresholds=previous_thresholds,
        source="default",
        n=n,
        window_days=window_days,
        halves_passed=halves_passed,
        changed=False,
        clamped_lost=clamped_lost,
    )


def _clamp_cuts(
    point_name: str,
    previous_thresholds: Thresholds,
    raw_cuts: Mapping[str, Cut],
) -> tuple[dict[str, Cut], list[tuple[str, float, str, bool]], bool]:
    """Clamp the raw cuts toward the previous cuts and collect one signal line per signal."""
    updated_cuts: dict[str, Cut] = {}
    signal_lines: list[tuple[str, float, str, bool]] = []
    changed = False
    for q_name, new_cut in raw_cuts.items():
        prev_cut = previous_thresholds.cuts.get(q_name)
        if prev_cut is not None and prev_cut.pinned:
            updated_cuts[q_name] = prev_cut
            signal_lines.append(
                (f"{point_name}.{q_name}.continue_below", prev_cut.continue_below, "pinned", False)
            )
            continue
        prev_cont = prev_cut.continue_below if prev_cut is not None else new_cut.continue_below
        prev_flag = prev_cut.flag_at if prev_cut is not None else new_cut.flag_at
        cont, c_clamped = _clamp_value(
            prev_cont, new_cut.continue_below, name=f"{point_name}.{q_name}.continue_below"
        )
        flag, _f_clamped = _clamp_value(
            prev_flag, new_cut.flag_at, name=f"{point_name}.{q_name}.flag_at"
        )
        cont = max(0.0, min(1.0, cont))
        flag = max(cont, min(1.0, flag))
        updated = Cut(continue_below=cont, flag_at=flag, pinned=False)
        if prev_cut is None or updated != prev_cut:
            changed = True
        updated_cuts[q_name] = updated
        signal_lines.append((f"{point_name}.{q_name}.continue_below", cont, "fitted", c_clamped))
    return updated_cuts, signal_lines, changed


def _loses_no_more(
    score: CutScore,
    fit_cases: Sequence[FitCase],
    previous_cuts: Mapping[str, Cut],
    updated_cuts: Mapping[str, Cut],
) -> bool:
    """Whether the refused `updated_cuts`, with their `score`, lose no more than `previous_cuts`:
    not more cases that must run and not more of their weight. False when the two hold other
    questions: no case can score a question that the records do not answer, and a question that the
    point removed must not come back (#11556)."""
    if previous_cuts and previous_cuts.keys() != updated_cuts.keys():
        return False
    previous = evaluate_cuts(fit_cases, previous_cuts)
    return score.lost <= previous.lost and score.lost_weight <= previous.lost_weight


def fit_point_cuts(
    point_name: str,
    previous_thresholds: Thresholds,
    decisions: Sequence[DecisionRecord],
    outcomes: Sequence[OutcomeRecord],
    *,
    window_days: int = CONST_ROADMAP_FIT_WINDOW_DAYS,
    bar_fn: Callable[[CutScore], bool] | None = None,
    today: date | None = None,
) -> CutFitResult:
    """Fit cuts for one decision point enforcing sample floors, halves bar, clamp, and pins."""
    point_decisions = [d for d in decisions if d.point == point_name]
    point_outcomes = [o for o in outcomes if o.point == point_name]
    fit_cases = join(point_decisions, point_outcomes).fit_cases()
    n = len(fit_cases)

    if previous_thresholds.pinned or (
        previous_thresholds.cuts and all(c.pinned for c in previous_thresholds.cuts.values())
    ):
        for q_name, cut in previous_thresholds.cuts.items():
            _log_signal(
                f"{point_name}.{q_name}.continue_below",
                value=cut.continue_below,
                source="pinned",
                n=n,
                window_days=window_days,
            )
        return CutFitResult(
            point=point_name,
            thresholds=previous_thresholds,
            source="pinned",
            n=n,
            window_days=window_days,
            halves_passed=True,
            changed=False,
        )

    pos = sum(1 for c in fit_cases if c.must_run)
    neg = n - pos
    if (
        n < CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES
        or pos < CONST_ROADMAP_DECISION_POINT_FIT_MIN_PER_LABEL
        or neg < CONST_ROADMAP_DECISION_POINT_FIT_MIN_PER_LABEL
    ):
        return _keep_default_cuts(
            point_name,
            previous_thresholds,
            n=n,
            window_days=window_days,
            halves_passed=False,
        )

    checker = bar_fn or _default_bar
    halves_ok, score_a, score_b = _check_swapped_halves(fit_cases, checker)
    logger.info(
        "outcome_fit held_out point=%s halves_passed=%s half_a_lost=%d half_b_lost=%d",
        point_name,
        str(halves_ok).lower(),
        score_a.lost,
        score_b.lost,
    )
    if not halves_ok:
        return _keep_default_cuts(
            point_name,
            previous_thresholds,
            n=n,
            window_days=window_days,
            halves_passed=False,
        )

    raw_cuts = fit_cuts(fit_cases)
    updated_cuts, signal_lines, changed = _clamp_cuts(point_name, previous_thresholds, raw_cuts)

    def _write_fitted_cuts(*, halves_passed: bool, clamped_lost: int | None = None) -> CutFitResult:
        for signal, value, source, clamped in signal_lines:
            _log_signal(
                signal,
                value=value,
                source=source,
                n=n,
                window_days=window_days,
                clamped=clamped,
            )
        fit_day = (today or datetime.now(UTC).date()).isoformat()
        next_thresholds = Thresholds(
            step=previous_thresholds.step,
            model=previous_thresholds.model,
            fitted=fit_day if changed else previous_thresholds.fitted,
            cases=n,
            cuts=updated_cuts,
            pinned=previous_thresholds.pinned,
            report={
                **dict(previous_thresholds.report),
                "label_counts": {"must_run": pos, "continue": neg},
                "halves_passed": halves_passed,
                "window_days": window_days,
                "source": "fitted",
            },
        )
        return CutFitResult(
            point=point_name,
            thresholds=next_thresholds,
            source="fitted",
            n=n,
            window_days=window_days,
            halves_passed=halves_passed,
            changed=changed,
            clamped_lost=clamped_lost,
        )

    clamped_score = evaluate_cuts(fit_cases, updated_cuts)
    if not checker(clamped_score):
        logger.info(
            "outcome_fit clamped_bar point=%s halves_passed=false lost=%d cases=%d",
            point_name,
            clamped_score.lost,
            clamped_score.cases,
        )
        if not _loses_no_more(clamped_score, fit_cases, previous_thresholds.cuts, updated_cuts):
            return _keep_default_cuts(
                point_name,
                previous_thresholds,
                n=n,
                window_days=window_days,
                halves_passed=False,
                clamped_lost=clamped_score.lost,
            )
        return _write_fitted_cuts(halves_passed=False, clamped_lost=clamped_score.lost)
    return _write_fitted_cuts(halves_passed=True)


def fit_soft_value(
    entry: SoftCapEntry,
    runs: Sequence[SoftRun],
    *,
    window_days: int = CONST_ROADMAP_FIT_WINDOW_DAYS,
) -> SoftFitResult:
    """Fit one 0.95 soft-cap quantile with `SurvfuncRight` censoring cap-stopped runs."""
    n = len(runs)
    if entry.pinned:
        _log_signal(
            entry.signal,
            value=entry.value,
            source="pinned",
            n=n,
            window_days=window_days,
        )
        return SoftFitResult(
            signal=entry.signal,
            value=entry.value,
            source="pinned",
            n=n,
            window_days=window_days,
        )

    uncensored_count = sum(1 for r in runs if not r.cap_stopped)
    if n < CONST_ROADMAP_FIT_SOFT_VALUE_MIN_RUNS or uncensored_count == 0:
        _log_signal(
            entry.signal,
            value=entry.value,
            source="default",
            n=n,
            window_days=window_days,
        )
        return SoftFitResult(
            signal=entry.signal,
            value=entry.value,
            source="default",
            n=n,
            window_days=window_days,
        )

    from statsmodels.duration.survfunc import SurvfuncRight

    values = np.array([float(r.value) for r in runs], dtype=float)
    status = np.array([0 if r.cap_stopped else 1 for r in runs], dtype=int)
    sf = SurvfuncRight(values, status)
    quantile_raw = float(sf.quantile(CONST_ROADMAP_FIT_SOFT_VALUE_QUANTILE))
    if math.isnan(quantile_raw):
        quantile_raw = float(np.max(values))

    clamped_val, clamped = _clamp_value(entry.value, quantile_raw, name=entry.signal)
    proposed_ceiling: float | None = None
    output_val = clamped_val
    if clamped_val > entry.ceiling:
        proposed_ceiling = clamped_val
        output_val = entry.ceiling
        logger.info(
            "outcome_fit ceiling_reached signal=%s ceiling=%.4f proposed=%.4f",
            entry.signal,
            entry.ceiling,
            proposed_ceiling,
        )

    _log_signal(
        entry.signal,
        value=output_val,
        source="fitted",
        n=n,
        window_days=window_days,
        clamped=clamped,
    )
    changed = not math.isclose(output_val, entry.value, rel_tol=0.0, abs_tol=1e-9)
    return SoftFitResult(
        signal=entry.signal,
        value=output_val,
        source="fitted",
        n=n,
        window_days=window_days,
        clamped=clamped,
        proposed_ceiling=proposed_ceiling,
        changed=changed,
    )


def refit_fix_rates(outcomes: Sequence[CodeOutcome]) -> dict[str, FixRateEntry]:
    """Refit each per-code fix rate solely via `job_grade.wilson_interval`."""
    entries: dict[str, FixRateEntry] = {}
    for outcome in outcomes:
        interval = wilson_interval(outcome.fixes, outcome.attempts)
        if interval is None:
            continue
        point = round(outcome.fixes / outcome.attempts, 2)
        entries[outcome.code] = FixRateEntry(
            code=outcome.code,
            fixes=outcome.fixes,
            attempts=outcome.attempts,
            point=point,
            lower=round(interval[0], 2),
            upper=round(interval[1], 2),
        )
    return entries


def held_grade_for_job(snapshots: Sequence[DailyGradeSnapshot]) -> tuple[bool, JobGrade]:
    """Evaluate 80% hold gate across 3 daily checks in a row via `evaluate_held_grade` (#9117)."""
    grade = evaluate_held_grade(snapshots)
    return grade in _HELD_GRADES, grade


def _refused_state(result: CutFitResult) -> str:
    """What the fit did with the refused clamped cuts of `result`. The settings refuse mode `on`
    for a point of `FIT_BAR_POINTS` with such a file, and a command that loads them then stops."""
    if not result.changed:
        return "previous cuts kept"
    written = "cut written with halves_passed=false"
    if result.point not in FIT_BAR_POINTS:
        return written
    return (
        f"{written}. Mode `on` refuses this file: if the point runs in `on`, take it out of `on` "
        "before the merge"
    )


def _build_pr_body(
    *,
    repo: str,
    held_jobs: Sequence[str],
    unheld_jobs: Sequence[str],
    cut_results: Mapping[str, CutFitResult],
    soft_results: Mapping[str, SoftFitResult],
    proposed_ceilings: Mapping[str, float],
) -> str:
    lines = [
        f"Weekly Phase B outcome fit for `{repo}`.",
        "",
        f"- **Held jobs (>=80%)**: {', '.join(held_jobs) or 'none'}",
        f"- **Under hold (<80%)**: {', '.join(unheld_jobs) or 'none'}",
    ]
    changed_cuts = [r for r in cut_results.values() if r.changed]
    if changed_cuts:
        lines.append("")
        lines.append("### Updated cuts")
        for res in changed_cuts:
            lines.append(
                f"- `{res.point}`: n={res.n}, window={res.window_days}d, source={res.source}"
            )
    refused_cuts = [r for r in cut_results.values() if r.clamped_lost is not None]
    if refused_cuts:
        lines.append("")
        lines.append("### Refused clamped cuts")
        for res in refused_cuts:
            lines.append(
                f"- `{res.point}`: lost={res.clamped_lost}, n={res.n}, {_refused_state(res)}"
            )
    changed_soft = [r for r in soft_results.values() if r.changed]
    if changed_soft:
        lines.append("")
        lines.append("### Updated soft values")
        for s_res in changed_soft:
            lines.append(
                f"- `{s_res.signal}`: value={s_res.value}, n={s_res.n}, window={s_res.window_days}d"
            )
    if proposed_ceilings:
        lines.append("")
        lines.append("### Proposed hard ceiling increases (reviewed repository ceiling kept)")
        for signal, proposed in sorted(proposed_ceilings.items()):
            lines.append(f"- `{signal}`: propose ceiling {proposed}")
    return "\n".join(lines) + "\n"


def _repo_rel(path: Path) -> str:
    """Path string relative to repository tree when available."""
    parts = path.parts
    if "src" in parts:
        idx = parts.index("src")
        return "/".join(parts[idx:])
    return path.name


def _fit_held_job_data(
    job_name: str,
    data: JobOutcomeData,
    defaults: SoftCapDefaults,
    cuts_paths: Mapping[str, Path],
    cut_results: dict[str, CutFitResult],
    soft_results: dict[str, SoftFitResult],
    point_modes: dict[str, Mode],
    proposed_ceilings: dict[str, float],
    changed_files: dict[str, str],
    now: datetime,
    write_files: bool = True,
) -> tuple[SoftCapDefaults, bool]:
    """Fit cuts and soft-cap signals for one job holding 80%."""
    window_days, decs, outs = select_window_records(
        data.decisions_14d,
        data.outcomes_14d,
        data.decisions_28d,
        data.outcomes_28d,
    )
    for point_name in data.point_jobs:
        point_modes[point_name] = Mode.ON
        path = cuts_paths.get(point_name)
        if path is None or not path.is_file():
            continue
        prev = Thresholds.load(path)
        res = fit_point_cuts(
            point_name,
            prev,
            decs,
            outs,
            window_days=window_days,
            today=now.date(),
        )
        cut_results[point_name] = res
        if res.changed:
            text = res.thresholds.model_dump_json(indent=2) + "\n"
            if write_files:
                path.write_text(text, encoding="utf-8")
            changed_files[_repo_rel(path)] = text

    updated_signals = dict(defaults.signals)
    soft_changed = False
    for signal_name, entry in defaults.signals.items():
        if entry.job != job_name:
            continue
        runs = data.soft_runs.get(signal_name, ())
        res_soft = fit_soft_value(entry, runs, window_days=window_days)
        soft_results[signal_name] = res_soft
        if res_soft.proposed_ceiling is not None:
            proposed_ceilings[signal_name] = res_soft.proposed_ceiling
        if res_soft.changed:
            updated_signals[signal_name] = entry.model_copy(
                update={"value": res_soft.value, "source": res_soft.source}
            )
            soft_changed = True
    return SoftCapDefaults(signals=updated_signals), soft_changed


def run_weekly_outcome_fit(
    *,
    jobs: Mapping[str, JobOutcomeData],
    soft_cap_defaults_path: Path = SOFT_CAP_DEFAULTS_FILE,
    cuts_paths: Mapping[str, Path] | None = None,
    pull_writer: PullWriter | None = None,
    repo: str = "dan-petty/devops-cli",
    base_branch: str = "main",
    now: datetime | None = None,
    write_files: bool = True,
) -> OutcomeFitReport:
    """Run one weekly Phase B fit across jobs holding 80% and propose updates via draft PR."""
    moment = now or datetime.now(UTC)
    resolved_cuts = cuts_paths if cuts_paths is not None else {}
    defaults = SoftCapDefaults.model_validate_json(
        soft_cap_defaults_path.read_text(encoding="utf-8")
    )

    cut_results: dict[str, CutFitResult] = {}
    soft_results: dict[str, SoftFitResult] = {}
    point_modes: dict[str, Mode] = {}
    proposed_ceilings: dict[str, float] = {}
    all_code_outcomes: list[CodeOutcome] = []
    held_jobs: list[str] = []
    unheld_jobs: list[str] = []
    changed_files: dict[str, str] = {}
    defaults_changed = False

    for job_name, data in jobs.items():
        held, grade = held_grade_for_job(data.daily_snapshots)
        if not held:
            unheld_jobs.append(job_name)
            logger.info(
                "outcome_fit job=%s grade=%s under 80%% hold; skipping fit and pull request",
                job_name,
                grade.value,
            )
            for point_name in data.point_jobs:
                point_modes[point_name] = Mode.RULE
            continue

        held_jobs.append(job_name)
        defaults, job_soft_changed = _fit_held_job_data(
            job_name,
            data,
            defaults,
            resolved_cuts,
            cut_results,
            soft_results,
            point_modes,
            proposed_ceilings,
            changed_files,
            moment,
            write_files=write_files,
        )
        defaults_changed = defaults_changed or job_soft_changed
        all_code_outcomes.extend(data.code_outcomes)

    fix_rates = refit_fix_rates(all_code_outcomes)
    alt_path = resolved_cuts.get("alternatives.reply_fixable")
    if fix_rates and alt_path is not None and alt_path.is_file():
        import json

        alt_data = json.loads(alt_path.read_text(encoding="utf-8"))
        alt_report = dict(alt_data.get("report") or {})
        serialized_rates = {code: entry.model_dump() for code, entry in sorted(fix_rates.items())}
        if alt_report.get("fix_rates") != serialized_rates:
            alt_report["fix_rates"] = serialized_rates
            alt_data["report"] = alt_report
            alt_text = json.dumps(alt_data, indent=2) + "\n"
            if write_files:
                alt_path.write_text(alt_text, encoding="utf-8")
            changed_files[_repo_rel(alt_path)] = alt_text

    if defaults_changed:
        defaults_text = defaults.model_dump_json(indent=2) + "\n"
        if write_files:
            soft_cap_defaults_path.write_text(defaults_text, encoding="utf-8")
        changed_files[_repo_rel(soft_cap_defaults_path)] = defaults_text

    pull_number: int | None = None
    if pull_writer is not None and held_jobs and (changed_files or proposed_ceilings):
        branch = f"chore/outcome-fit-{moment.date().isoformat()}"
        title = (
            f"chore(roadmap): update outcome-fit cuts and soft caps ({moment.date().isoformat()})"
        )
        body = _build_pr_body(
            repo=repo,
            held_jobs=held_jobs,
            unheld_jobs=unheld_jobs,
            cut_results=cut_results,
            soft_results=soft_results,
            proposed_ceilings=proposed_ceilings,
        )
        pull_number = pull_writer.open_pull(
            branch=branch,
            base=base_branch,
            title=title,
            body=body,
            files=changed_files,
        )

    return OutcomeFitReport(
        pull_number=pull_number,
        proposed_ceilings=proposed_ceilings,
        point_modes=point_modes,
        cut_results=cut_results,
        soft_results=soft_results,
        fix_rates=fix_rates,
        held_jobs=tuple(held_jobs),
        unheld_jobs=tuple(unheld_jobs),
    )


__all__ = [
    "SOFT_CAP_DEFAULTS_FILE",
    "CodeOutcome",
    "CutFitResult",
    "FixRateEntry",
    "GitHubPullWriter",
    "JobOutcomeData",
    "OutcomeFitReport",
    "PullWriter",
    "SoftCapDefaults",
    "SoftCapEntry",
    "SoftFitResult",
    "SoftRun",
    "fit_point_cuts",
    "fit_soft_value",
    "held_grade_for_job",
    "join_log_lines",
    "refit_fix_rates",
    "run_weekly_outcome_fit",
    "select_window_records",
]
