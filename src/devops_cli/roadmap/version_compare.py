"""Release-regression comparison and `--since-version` grading (#5175)."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from statistics import median
from typing import Final

from pydantic import BaseModel, ConfigDict
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import test_proportions_2indep

from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.logql import execute_loki_query, parse_logql_query
from devops_cli.roadmap.job_grade import (
    MIN_ATTEMPTS,
    GradeMeasure,
    measure_grade,
    share,
)
from devops_cli.roadmap.job_result import LINE_PREFIX, RoadmapJob, is_first_pass

_ALPHA: Final[float] = 0.05
_MIN_EFFICIENCY_SUCCESSES: Final[int] = 10
_LOKI_PAGE_LIMIT: Final[int] = 5000
_EPOCH_ZERO_CUTOFF: Final[int] = 1_000_000_000_000
_WINDOW_SPAN: Final[timedelta] = timedelta(days=7)
_SELECTOR: Final[str] = '{namespace="devops", container=~"service|stage|prepare|publish"}'
_PAIR_RE: Final[re.Pattern[str]] = re.compile(r"([a-z_]+)=([^\s]+)")


class VersionAttempt(BaseModel):
    """One parsed roadmap job attempt carrying its release version (#5175)."""

    model_config = ConfigDict(frozen=True)

    job: str
    repo: str
    version: str
    at: datetime
    success: bool
    infra: bool = False
    first_pass: bool | None = None
    tokens: int = 0
    seconds: float = 0.0


class VersionComparison(BaseModel):
    """Statistical comparison between pre-merge and post-release attempts (#5175)."""

    model_config = ConfigDict(frozen=True)

    target_version: str
    before_attempts: int
    after_attempts: int
    before_ratio: float | None = None
    after_ratio: float | None = None
    success_p_value: float | None = None
    success_signal: bool = False
    tokens_p_value: float | None = None
    seconds_p_value: float | None = None
    efficiency_signals: tuple[str, ...] = ()
    too_few: bool = False


class SinceVersionReport(BaseModel):
    """Combined comparison and aggregate grade since a target version (#5175)."""

    model_config = ConfigDict(frozen=True)

    target_version: str
    repo: str | None = None
    aggregate_measure: GradeMeasure
    all_attempts: int
    infra_attempts: int
    infra_share: float | None = None
    comparison: VersionComparison


def _parse_loki_timestamp(raw: str) -> datetime:
    ns = int(raw)
    seconds = ns / 1_000_000_000 if ns >= _EPOCH_ZERO_CUTOFF else float(ns)
    return datetime.fromtimestamp(seconds, tz=UTC)


def _to_ns(moment: datetime) -> int:
    return int(moment.astimezone(UTC).timestamp() * 1_000_000_000)


def _extract_pairs(raw_line: str) -> dict[str, str]:
    line = raw_line
    try:
        decoded = json.loads(raw_line)
        if isinstance(decoded, dict) and isinstance(decoded.get("message"), str):
            line = decoded["message"]
    except ValueError:
        pass
    if not line.startswith(LINE_PREFIX):
        return {}
    return dict(_PAIR_RE.findall(line))


def _parse_int(raw: str | None) -> int:
    if raw is None:
        return 0
    try:
        return int(float(raw))
    except ValueError:
        return 0


def _parse_attempt(raw_ts: str, raw_line: str) -> VersionAttempt | None:
    fields = _extract_pairs(raw_line)
    job = fields.get("job", "")
    repo = fields.get("repo", "")
    version = fields.get("version", "")
    if not job or not repo or not version or repo == "none":
        return None
    counts = {k: _parse_int(v) for k, v in fields.items() if v.lstrip("-").isdigit()}
    fp: bool | None = None
    if job in RoadmapJob:
        fp = is_first_pass(RoadmapJob(job), fields.get("result", ""), counts)
    elif fields.get("first_pass") == "true":
        fp = True
    elif fields.get("first_pass") == "false":
        fp = False
    return VersionAttempt(
        job=job,
        repo=repo,
        version=version,
        at=_parse_loki_timestamp(raw_ts),
        success=fields.get("success") == "true",
        infra=fields.get("infra") == "true",
        first_pass=fp,
        tokens=_parse_int(fields.get("tokens")),
        seconds=float(fields.get("seconds") or 0.0),
    )


def read_result_lines(
    loki_url: str,
    *,
    start: datetime,
    end: datetime,
    repo: RepoRef | None = None,
    job: str | None = None,
    limit: int = _LOKI_PAGE_LIMIT,
) -> list[VersionAttempt]:
    """Read all pages of result lines from Loki `/loki/api/v1/query_range` (#5175)."""
    query = f'{_SELECTOR} |= "{LINE_PREFIX}"'
    if job:
        query += f" |~ `job={re.escape(job)} `"
    if repo is not None:
        query += f" |~ `repo={re.escape(repo.display)} `"
    logql = parse_logql_query(query)

    start_ns = _to_ns(start)
    cursor_end_ns = _to_ns(end)
    seen: set[tuple[str, str]] = set()
    attempts: list[VersionAttempt] = []
    prev_oldest_ns: int | None = None

    while cursor_end_ns >= start_ns:
        page = execute_loki_query(
            logql,
            loki_url=loki_url,
            limit=limit,
            start=str(start_ns),
            end=str(cursor_end_ns),
        )
        if not page.entries:
            break
        oldest_ns = min(int(entry.timestamp) for entry in page.entries)
        for entry in page.entries:
            key = (entry.timestamp, entry.line)
            if key in seen:
                continue
            seen.add(key)
            if parsed := _parse_attempt(entry.timestamp, entry.line):
                attempts.append(parsed)
        if len(page.entries) < limit or prev_oldest_ns == oldest_ns:
            break
        prev_oldest_ns = oldest_ns
        cursor_end_ns = oldest_ns - 1

    attempts.sort(key=lambda item: item.at)
    return attempts


def split_version_windows(
    attempts: Sequence[VersionAttempt],
    *,
    target_version: str,
    merge_at: datetime,
    now: datetime | None = None,
) -> tuple[list[VersionAttempt], list[VersionAttempt]]:
    """Split attempts into `[merge_at - 7d, merge_at)` and `[first_line_at, min(now, first + 7d)]`."""
    version_lines = [a.at for a in attempts if a.version == target_version]
    if not version_lines:
        return [], []
    first_line = min(version_lines)
    before_start = merge_at - _WINDOW_SPAN
    after_end = min(now or datetime.now(UTC), first_line + _WINDOW_SPAN)
    before = [a for a in attempts if before_start <= a.at < merge_at]
    after = [a for a in attempts if first_line <= a.at <= after_end]
    return before, after


def _efficiency_resource_pvalue(
    before: Sequence[VersionAttempt],
    after: Sequence[VersionAttempt],
    attr: str,
) -> float | None:
    b_succ = [a for a in before if a.success]
    a_succ = [a for a in after if a.success]
    if len(b_succ) < _MIN_EFFICIENCY_SUCCESSES or len(a_succ) < _MIN_EFFICIENCY_SUCCESSES:
        return None
    b_vals = [float(getattr(a, attr)) for a in b_succ]
    a_vals = [float(getattr(a, attr)) for a in a_succ]

    b_fail_total = sum(float(getattr(a, attr)) for a in before if not a.success)
    a_fail_total = sum(float(getattr(a, attr)) for a in after if not a.success)
    b_loaded = [v + b_fail_total / len(b_succ) for v in b_vals]
    a_loaded = [v + a_fail_total / len(a_succ) for v in a_vals]

    best_p: float | None = None
    for a_sample, b_sample in ((a_vals, b_vals), (a_loaded, b_loaded)):
        if median(a_sample) <= median(b_sample):
            continue
        res = stats.mannwhitneyu(a_sample, b_sample, alternative="greater")
        pval = float(res.pvalue)
        if pval < _ALPHA and (best_p is None or pval < best_p):
            best_p = pval
    return best_p


def compare_version(
    before: Sequence[VersionAttempt],
    after: Sequence[VersionAttempt],
    *,
    target_version: str,
) -> VersionComparison:
    """Run two-proportion score and Mann-Whitney U tests across before and after windows."""
    b_non_infra = [a for a in before if not a.infra]
    a_non_infra = [a for a in after if not a.infra]
    n_b, n_a = len(b_non_infra), len(a_non_infra)
    b_ratio = share(sum(1 for a in b_non_infra if a.success), n_b)
    a_ratio = share(sum(1 for a in a_non_infra if a.success), n_a)

    too_few = n_b < MIN_ATTEMPTS or n_a < MIN_ATTEMPTS
    success_p: float | None = None
    success_sig = False
    if not too_few and b_ratio is not None and a_ratio is not None:
        s_b = sum(1 for a in b_non_infra if a.success)
        s_a = sum(1 for a in a_non_infra if a.success)
        _, raw_p = test_proportions_2indep(
            s_a, n_a, s_b, n_b, method="score", alternative="smaller"
        )
        success_p = float(raw_p)
        success_sig = success_p < _ALPHA and a_ratio < b_ratio

    tok_p = _efficiency_resource_pvalue(b_non_infra, a_non_infra, "tokens")
    sec_p = _efficiency_resource_pvalue(b_non_infra, a_non_infra, "seconds")
    eff_signals = tuple(
        name for name, pval in (("tokens", tok_p), ("seconds", sec_p)) if pval is not None
    )
    return VersionComparison(
        target_version=target_version,
        before_attempts=n_b,
        after_attempts=n_a,
        before_ratio=b_ratio,
        after_ratio=a_ratio,
        success_p_value=success_p,
        success_signal=success_sig,
        tokens_p_value=tok_p,
        seconds_p_value=sec_p,
        efficiency_signals=eff_signals,
        too_few=too_few,
    )


def apply_benjamini_hochberg(p_values: Sequence[float], *, alpha: float = _ALPHA) -> list[bool]:
    """Apply Benjamini-Hochberg FDR control and return per-comparison rejection flags."""
    if not p_values:
        return []
    rejected, _, _, _ = multipletests(list(p_values), alpha=alpha, method="fdr_bh")
    return [bool(flag) for flag in rejected]


def build_since_version_report(
    attempts: Sequence[VersionAttempt],
    *,
    target_version: str,
    repo: RepoRef | None = None,
    merge_at: datetime | None = None,
    now: datetime | None = None,
) -> SinceVersionReport:
    """Compute aggregate grade from the first line of `target_version` plus before/after compare."""
    at = now or datetime.now(UTC)
    version_lines = [a.at for a in attempts if a.version == target_version]
    if version_lines:
        first_line = min(version_lines)
        after_end = min(at, first_line + _WINDOW_SPAN)
        since_attempts = [a for a in attempts if first_line <= a.at <= after_end]
        ref_merge = merge_at or first_line
        before = [a for a in attempts if (ref_merge - _WINDOW_SPAN) <= a.at < ref_merge]
    else:
        since_attempts = []
        before = list(attempts)

    non_infra = [a for a in since_attempts if not a.infra]
    infra_count = len(since_attempts) - len(non_infra)
    successes = sum(1 for a in non_infra if a.success)
    fp_values = [a.first_pass for a in non_infra]
    first_pass = (
        sum(1 for v in fp_values if v is True)
        if fp_values and all(v is not None for v in fp_values)
        else None
    )
    measure = measure_grade(
        attempts=len(non_infra),
        successes=successes,
        first_pass=first_pass,
    )
    comp = compare_version(before, since_attempts, target_version=target_version)
    return SinceVersionReport(
        target_version=target_version,
        repo=repo.display if repo is not None else None,
        aggregate_measure=measure,
        all_attempts=len(since_attempts),
        infra_attempts=infra_count,
        infra_share=share(infra_count, len(since_attempts)),
        comparison=comp,
    )


def render_since_version_report(report: SinceVersionReport) -> str:
    """Render concise CLI text for `--since-version` output (#5175)."""
    m = report.aggregate_measure
    if m.attempts < MIN_ATTEMPTS:
        agg_line = (
            f"  Aggregate (<=7d): attempts={m.attempts}, successes={m.successes}, "
            f"grade={m.grade.value}, infra_share={f'{report.infra_share:.2f}' if report.infra_share is not None else 'n/a'}"
        )
    else:
        agg_line = (
            f"  Aggregate (<=7d): attempts={m.attempts}, successes={m.successes}, "
            f"p={f'{m.ratio:.2f}' if m.ratio is not None else 'n/a'}, "
            f"interval={f'[{m.lower:.2f}, {m.upper:.2f}]' if m.lower is not None and m.upper is not None else 'n/a'}, "
            f"grade={m.grade.value}, infra_share={f'{report.infra_share:.2f}' if report.infra_share is not None else 'n/a'}"
        )
    lines = [
        f"Since version {report.target_version}" + (f" ({report.repo})" if report.repo else ""),
        agg_line,
    ]
    comp = report.comparison
    if comp.too_few:
        lines.append(
            f"  Compare: too few attempts (before={comp.before_attempts}, after={comp.after_attempts})."
        )
    else:
        sig = "regression" if comp.success_signal else "no regression"
        lines.append(
            f"  Compare: before={comp.before_attempts}, after={comp.after_attempts}, "
            f"p-value={f'{comp.success_p_value:.4f}' if comp.success_p_value is not None else 'n/a'} ({sig})."
        )
    if comp.efficiency_signals:
        lines.append(f"  Efficiency signal: {', '.join(comp.efficiency_signals)}.")
    return "\n".join(lines) + "\n"


__all__ = [
    "SinceVersionReport",
    "VersionAttempt",
    "VersionComparison",
    "apply_benjamini_hochberg",
    "build_since_version_report",
    "compare_version",
    "read_result_lines",
    "render_since_version_report",
    "split_version_windows",
]
