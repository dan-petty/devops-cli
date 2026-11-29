"""The report of the Jev shadow records of intake (#4395).

`devops roadmap eval jev --from-shadow` reads every issue of the repository. An issue whose job
record holds the mark `intake.jev_shadow` (`ShadowObservation`) was proposed while the setting
`roadmap.intake.jev` was `shadow`. The report joins the mark with the labels the issue holds now,
its final labels, and gives for each field:

- how often Jev and the triage model agree;
- how often each one equals the final label, and how often only one of them does;
- how often Jev equals the final label in each band of its probability, which is the data for
  the cuts of a later step (ADR 0044 rule 4).

For the duplicate it counts the flags of each model against the issues that GitHub shows closed
as a duplicate. The report makes no model request.

The final label is a weak truth. Intake writes the triage label, and a person who sees a wrong
label changes it, but a person who does not look leaves it. So "the triage model is right" counts
every label that stayed, and the columns "only Jev" and "only triage" are the ones to read.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

from devops_cli.config.constants import CONST_ROADMAP_TYPE_LABEL_PREFIX
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.decision_fit import halves
from devops_cli.roadmap.explain import trace_totals
from devops_cli.roadmap.implement.implement_trace import decode
from devops_cli.roadmap.intake.intake_jev import JevField
from devops_cli.roadmap.intake.intake_jev_shadow import ShadowAnswer, ShadowObservation
from devops_cli.roadmap.stores.store import (
    GitHubState,
    ImplementRecordKey,
    IntakeRecordKey,
    IssueRecord,
    item_of,
)

if TYPE_CHECKING:
    from devops_cli.github.client import CompareFiles, PullRequest

LABEL_FIELDS = (JevField.TYPE, JevField.PRIORITY, JevField.VALUE, JevField.EFFORT)
# The bands of the probability of a Jev answer: the lower end is in the band, the upper is not.
BANDS: tuple[tuple[float, float], ...] = ((0.0, 0.6), (0.6, 0.75), (0.75, 0.9), (0.9, 1.01))
_DUPLICATE_REASON = "duplicate"
EFFORT_SIGNAL_EDGES = Path(__file__).with_name("effort_signal_edges.json")
EFFORT_SIGNAL_MIN_CASES = 100
EFFORT_SIGNAL_DEFAULT_SEED = 5274


class ClosingPullCompareClient(Protocol):
    """GitHub client surface for closing-PR changed-lines signal reads (#5274)."""

    def get_closing_pull(self, repo: str, number: int) -> int | None: ...

    def get_pull(self, repo: str, number: int) -> PullRequest: ...

    def get_compare_files(self, repo: str, base: str, head: str) -> CompareFiles: ...


class EffortSignalEdges(BaseModel):
    """Saved 33rd/67th percentile effort-signal band edges with provenance (#5274)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    step: str = "intake.effort_signal"
    model: str = "changed_lines"
    fitted: str
    cases: int
    split: str = "halves"
    seed: int = EFFORT_SIGNAL_DEFAULT_SEED
    low_edge: float
    high_edge: float


def load_effort_signal_edges(path: Path = EFFORT_SIGNAL_EDGES) -> EffortSignalEdges:
    """Load saved effort-signal band edges from JSON."""
    return EffortSignalEdges.model_validate(json.loads(path.read_text(encoding="utf-8")))


def save_effort_signal_edges(edges: EffortSignalEdges, path: Path = EFFORT_SIGNAL_EDGES) -> None:
    """Persist fitted effort-signal band edges as JSON data."""
    path.write_text(json.dumps(edges.model_dump(), indent=2) + "\n", encoding="utf-8")


@dataclass(frozen=True)
class Observed:
    """An issue with a shadow record: the observation, the final labels and whether GitHub shows
    the issue closed as a duplicate."""

    number: int
    observation: ShadowObservation
    final: Mapping[str, str | None]
    closed_duplicate: bool
    state: GitHubState = GitHubState.OPEN
    trace_seconds: float | None = None


@dataclass(frozen=True)
class EffortSignalEntry:
    """Per-item closing-PR effort signal joined with Jev and triage effort answers (#5274)."""

    number: int
    changed_lines: int
    changed_files: int
    trace_seconds: float | None
    jev_effort: str
    jev_probability: float
    triage_effort: str
    signal_band: str


@dataclass(frozen=True)
class EffortHalfScore:
    """Fit edges on one half and evaluate Jev and triage match on the held-out half."""

    fit_label: str
    test_label: str
    cases: int
    low_edge: float
    high_edge: float
    jev_right: int
    triage_right: int


@dataclass
class EffortStats:
    """Accuracy of Jev and triage effort answers against the merged-PR changed-lines signal."""

    signals: int = 0
    no_signal: int = 0
    jev_right: int = 0
    triage_right: int = 0
    low_edge: float = 0.0
    high_edge: float = 0.0
    bands: list[list[int]] = field(default_factory=lambda: [[0, 0] for _ in BANDS])
    halves: tuple[EffortHalfScore, EffortHalfScore] | None = None
    entries: tuple[EffortSignalEntry, ...] = ()
    fitted_edges: EffortSignalEdges | None = None


@dataclass
class FieldStats:
    """The counts of one label field. `records` holds the records with this field. The counts that
    follow it hold only the records whose issue has a final label for the field."""

    records: int = 0
    agree: int = 0
    judged: int = 0
    jev_right: int = 0
    triage_right: int = 0
    only_jev: int = 0
    only_triage: int = 0
    bands: list[list[int]] = field(default_factory=lambda: [[0, 0] for _ in BANDS])


@dataclass
class DuplicateStats:
    """The flags of the duplicate field against the issues closed as a duplicate."""

    records: int = 0
    jev_flags: int = 0
    triage_flags: int = 0
    both_flags: int = 0
    closed: int = 0
    jev_flags_closed: int = 0
    triage_flags_closed: int = 0


@dataclass(frozen=True)
class ShadowReport:
    """The numbers of the report."""

    issues: int
    unreadable: int
    first: datetime | None
    last: datetime | None
    fields: Mapping[str, FieldStats]
    duplicate: DuplicateStats
    effort: EffortStats | None = None


def _final_labels(issue: IssueRecord) -> dict[str, str | None]:
    item = item_of(issue)
    kind = next(
        (label for label in issue.labels if label.startswith(CONST_ROADMAP_TYPE_LABEL_PREFIX)),
        None,
    )
    return {
        JevField.TYPE: kind,
        JevField.PRIORITY: item.priority,
        JevField.VALUE: item.value,
        JevField.EFFORT: item.effort,
    }


def _closed_duplicate(issue: IssueRecord) -> bool:
    return issue.state is GitHubState.CLOSED and issue.state_reason == _DUPLICATE_REASON


def _trace_seconds(issue: IssueRecord) -> float | None:
    raw = issue.job_record.get(ImplementRecordKey.TRACE)
    return trace_totals(decode(raw)).seconds_total if raw else None


def observed_issues(issues: Iterable[IssueRecord]) -> tuple[list[Observed], int]:
    """The issues that hold a shadow record, oldest first, and the count of marks that cannot be
    read. A pull request has no record."""
    found: list[Observed] = []
    unreadable = 0
    for issue in sorted(issues, key=lambda each: each.number):
        mark = issue.job_record.get(IntakeRecordKey.JEV_SHADOW)
        if issue.pull_request or not mark:
            continue
        try:
            observation = ShadowObservation.from_mark(mark)
        except ValidationError:
            unreadable += 1
            continue
        found.append(
            Observed(
                issue.number,
                observation,
                _final_labels(issue),
                _closed_duplicate(issue),
                state=issue.state,
                trace_seconds=_trace_seconds(issue),
            )
        )
    return found, unreadable


def _band(probability: float) -> int:
    return next(i for i, (low, high) in enumerate(BANDS) if low <= probability < high)


def _count_label(stats: FieldStats, answer: ShadowAnswer, final: str | None) -> None:
    stats.records += 1
    stats.agree += answer.agrees
    if final is None:
        return
    jev_right, triage_right = answer.jev == final, answer.triage == final
    stats.judged += 1
    stats.jev_right += jev_right
    stats.triage_right += triage_right
    stats.only_jev += jev_right and not triage_right
    stats.only_triage += triage_right and not jev_right
    band = stats.bands[_band(answer.probability)]
    band[0] += 1
    band[1] += jev_right


def _count_duplicate(stats: DuplicateStats, answer: ShadowAnswer, closed: bool) -> None:
    jev, triage = bool(answer.jev), bool(answer.triage)
    stats.records += 1
    stats.jev_flags += jev
    stats.triage_flags += triage
    stats.both_flags += jev and triage
    stats.closed += closed
    stats.jev_flags_closed += jev and closed
    stats.triage_flags_closed += triage and closed


def _closing_pr_compare(
    client: ClosingPullCompareClient, repo: str, number: int
) -> tuple[int, int] | None:
    pull_number = client.get_closing_pull(repo, number)
    if pull_number is None:
        return None
    pull = client.get_pull(repo, pull_number)
    if not pull.merged:
        return None
    compared = client.get_compare_files(repo, pull.base.ref, pull.head.sha)
    if compared.truncated:
        return None
    return sum(file.changes for file in compared.files), len(compared.files)


def _percentile(values: Sequence[int], quantile: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    pos = quantile * (len(ordered) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (pos - lo) * (ordered[hi] - ordered[lo])


def _fit_edges(lines: Sequence[int]) -> tuple[float, float]:
    return round(_percentile(lines, 0.33), 2), round(_percentile(lines, 0.67), 2)


def _band_for_lines(lines: int, low_edge: float, high_edge: float) -> str:
    if lines <= low_edge:
        return "Low"
    if lines <= high_edge:
        return "Medium"
    return "High"


@dataclass(frozen=True)
class _RawEffortSignal:
    number: int
    changed_lines: int
    changed_files: int
    trace_seconds: float | None
    answer: ShadowAnswer


def _classify_signals(
    items: Sequence[_RawEffortSignal], low_edge: float, high_edge: float
) -> tuple[int, int, list[list[int]], tuple[EffortSignalEntry, ...]]:
    jev_right = 0
    triage_right = 0
    bands = [[0, 0] for _ in BANDS]
    entries: list[EffortSignalEntry] = []
    for item in items:
        signal_band = _band_for_lines(item.changed_lines, low_edge, high_edge)
        j_hit = item.answer.jev == signal_band
        t_hit = item.answer.triage == signal_band
        jev_right += j_hit
        triage_right += t_hit
        band = bands[_band(item.answer.probability)]
        band[0] += 1
        band[1] += j_hit
        entries.append(
            EffortSignalEntry(
                number=item.number,
                changed_lines=item.changed_lines,
                changed_files=item.changed_files,
                trace_seconds=item.trace_seconds,
                jev_effort=item.answer.jev,
                jev_probability=item.answer.probability,
                triage_effort=item.answer.triage,
                signal_band=signal_band,
            )
        )
    return jev_right, triage_right, bands, tuple(entries)


def _eval_half(
    fit_label: str,
    test_label: str,
    fit_items: Sequence[_RawEffortSignal],
    test_items: Sequence[_RawEffortSignal],
) -> EffortHalfScore:
    low_edge, high_edge = _fit_edges([item.changed_lines for item in fit_items])
    jev_right, triage_right, _, _ = _classify_signals(test_items, low_edge, high_edge)
    return EffortHalfScore(
        fit_label=fit_label,
        test_label=test_label,
        cases=len(test_items),
        low_edge=low_edge,
        high_edge=high_edge,
        jev_right=jev_right,
        triage_right=triage_right,
    )


def _effort_stats(
    observed: Sequence[Observed],
    *,
    repo: str | None,
    client: ClosingPullCompareClient | None,
    edges: EffortSignalEdges | None,
    seed: int,
) -> EffortStats | None:
    if client is None or not repo:
        return None
    raw_signals: list[_RawEffortSignal] = []
    no_signal = 0
    for each in observed:
        answer = each.observation.answers.get(JevField.EFFORT.value)
        if answer is None:
            continue
        compare = (
            _closing_pr_compare(client, repo, each.number)
            if each.state is GitHubState.CLOSED
            else None
        )
        if compare is None:
            no_signal += 1
            continue
        changed_lines, changed_files = compare
        raw_signals.append(
            _RawEffortSignal(
                number=each.number,
                changed_lines=changed_lines,
                changed_files=changed_files,
                trace_seconds=each.trace_seconds,
                answer=answer,
            )
        )
    if not raw_signals:
        return EffortStats(no_signal=no_signal)

    halves_pair: tuple[EffortHalfScore, EffortHalfScore] | None = None
    fitted_edges: EffortSignalEdges | None = None
    if edges is not None:
        low_edge, high_edge = edges.low_edge, edges.high_edge
    else:
        low_edge, high_edge = _fit_edges([item.changed_lines for item in raw_signals])
        if len(raw_signals) >= 2:
            by_num = {str(item.number): item for item in raw_signals}
            names = [str(item.number) for item in raw_signals]
            a_names, b_names = halves(names, dict.fromkeys(names, "signal"), seed=seed)
            half_a = [by_num[n] for n in a_names]
            half_b = [by_num[n] for n in b_names]
            halves_pair = (
                _eval_half("half_a", "half_b", half_a, half_b),
                _eval_half("half_b", "half_a", half_b, half_a),
            )
        fitted_edges = EffortSignalEdges(
            fitted=datetime.now(UTC).date().isoformat(),
            cases=len(raw_signals),
            seed=seed,
            low_edge=low_edge,
            high_edge=high_edge,
        )

    jev_right, triage_right, bands, entries = _classify_signals(raw_signals, low_edge, high_edge)
    return EffortStats(
        signals=len(raw_signals),
        no_signal=no_signal,
        jev_right=jev_right,
        triage_right=triage_right,
        low_edge=low_edge,
        high_edge=high_edge,
        bands=bands,
        halves=halves_pair,
        entries=entries,
        fitted_edges=fitted_edges,
    )


def report_of(
    issues: Iterable[IssueRecord],
    *,
    repo: str | None = None,
    client: ClosingPullCompareClient | None = None,
    edges: EffortSignalEdges | None = None,
    seed: int = EFFORT_SIGNAL_DEFAULT_SEED,
) -> ShadowReport:
    """The report for the shadow records of `issues`."""
    observed, unreadable = observed_issues(issues)
    fields = {name.value: FieldStats() for name in LABEL_FIELDS}
    duplicate = DuplicateStats()
    for each in observed:
        for name in LABEL_FIELDS:
            answer = each.observation.answers.get(name.value)
            if answer is not None:
                _count_label(fields[name.value], answer, each.final[name])
        flag = each.observation.answers.get(JevField.DUPLICATE.value)
        if flag is not None:
            _count_duplicate(duplicate, flag, each.closed_duplicate)
    times = [each.observation.at for each in observed]
    effort = _effort_stats(observed, repo=repo, client=client, edges=edges, seed=seed)
    return ShadowReport(
        issues=len(observed),
        unreadable=unreadable,
        first=min(times, default=None),
        last=max(times, default=None),
        fields=fields,
        duplicate=duplicate,
        effort=effort,
    )


def _ratio(count: int, total: int) -> str:
    return f"{count}/{total}"


def _band_name(low: float, high: float) -> str:
    return MESSAGES.roadmap.jev_shadow_band.format(low=low, high=min(high, 1.0))


def _render_effort_section(effort: EffortStats) -> list[str]:
    lines = [
        "",
        "## Effort signal (merged closing PR changed lines)",
        (
            "Bar (written before the data): Jev Effort goes further only if it matches the "
            f"signal band at least as often as triage on at least {EFFORT_SIGNAL_MIN_CASES} "
            "closed items with a signal."
        ),
    ]
    if effort.signals < EFFORT_SIGNAL_MIN_CASES:
        lines.append(
            f"Bar status: not met ({effort.signals}/{EFFORT_SIGNAL_MIN_CASES} closed item(s) with "
            "a signal); below 100, do not promote Jev Effort."
        )
    elif effort.jev_right >= effort.triage_right:
        lines.append(
            f"Bar status: met ({effort.signals} signal item(s); "
            f"Jev {effort.jev_right}/{effort.signals} >= triage {effort.triage_right}/{effort.signals})."
        )
    else:
        lines.append(
            f"Bar status: not met (Jev {effort.jev_right}/{effort.signals} < "
            f"triage {effort.triage_right}/{effort.signals})."
        )
    lines.append(
        f"- Signal items: {effort.signals}, no signal: {effort.no_signal}, "
        f"edges Low <= {effort.low_edge:g} < Medium <= {effort.high_edge:g} < High"
    )
    if effort.signals:
        total_files = sum(e.changed_files for e in effort.entries)
        traces = [e.trace_seconds for e in effort.entries if e.trace_seconds is not None]
        trace_part = (
            f", trace seconds: {sum(traces):.1f}s across {len(traces)} item(s)"
            if traces
            else ", trace seconds: none recorded"
        )
        lines.append(
            f"- Accuracy vs signal band: Jev {_ratio(effort.jev_right, effort.signals)}, "
            f"triage {_ratio(effort.triage_right, effort.signals)} "
            f"(changed files total: {total_files}{trace_part})"
        )
        cells = " | ".join(
            f"{_band_name(low, high)} {_ratio(right, total)}"
            for (low, high), (total, right) in zip(BANDS, effort.bands, strict=True)
        )
        lines.append(f"- Jev match by probability band: {cells}")
    if effort.halves is not None:
        for half in effort.halves:
            lines.append(
                f"- Split {half.fit_label} -> {half.test_label} ({half.cases} cases, "
                f"edges {half.low_edge:g}/{half.high_edge:g}): "
                f"Jev {_ratio(half.jev_right, half.cases)}, "
                f"triage {_ratio(half.triage_right, half.cases)}"
            )
    return lines


def render_report(report: ShadowReport) -> str:
    """The text of the report. With no record, it says so and names how a record starts."""
    texts = MESSAGES.roadmap
    if report.issues == 0:
        return texts.jev_shadow_none.format(unreadable=report.unreadable) + "\n"
    lines = [
        texts.jev_shadow_title.format(
            issues=report.issues,
            unreadable=report.unreadable,
            first=report.first.date() if report.first else "-",
            last=report.last.date() if report.last else "-",
        ),
        texts.jev_shadow_caveat,
        "",
        texts.jev_shadow_fields_title,
    ]
    for name in LABEL_FIELDS:
        stats = report.fields[name.value]
        lines.append(
            texts.jev_shadow_fields_row.format(
                field=name.value,
                records=stats.records,
                agree=_ratio(stats.agree, stats.records),
                jev=_ratio(stats.jev_right, stats.judged),
                triage=_ratio(stats.triage_right, stats.judged),
                only_jev=stats.only_jev,
                only_triage=stats.only_triage,
            )
        )
    lines += ["", texts.jev_shadow_bands_title]
    for name in LABEL_FIELDS:
        cells = " | ".join(
            f"{_band_name(low, high)} {_ratio(right, total)}"
            for (low, high), (total, right) in zip(
                BANDS, report.fields[name.value].bands, strict=True
            )
        )
        lines.append(texts.jev_shadow_bands_row.format(field=name.value, cells=cells))
    dup = report.duplicate
    lines += [
        "",
        texts.jev_shadow_duplicate.format(
            records=dup.records,
            jev=dup.jev_flags,
            triage=dup.triage_flags,
            both=dup.both_flags,
            closed=dup.closed,
            jev_closed=dup.jev_flags_closed,
            triage_closed=dup.triage_flags_closed,
        ),
    ]
    if report.effort is not None:
        lines += _render_effort_section(report.effort)
    return "\n".join(lines) + "\n"


__all__ = [
    "BANDS",
    "EFFORT_SIGNAL_DEFAULT_SEED",
    "EFFORT_SIGNAL_EDGES",
    "EFFORT_SIGNAL_MIN_CASES",
    "ClosingPullCompareClient",
    "DuplicateStats",
    "EffortHalfScore",
    "EffortSignalEdges",
    "EffortSignalEntry",
    "EffortStats",
    "FieldStats",
    "Observed",
    "ShadowReport",
    "load_effort_signal_edges",
    "observed_issues",
    "render_report",
    "report_of",
    "save_effort_signal_edges",
]
