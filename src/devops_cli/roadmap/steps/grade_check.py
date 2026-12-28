"""The `grade-check` roadmap step: hold grades on daily snapshots and reconcile one issue per workflow (#5173).

The CronWorkflow runs the step every 6 hours. Each run builds one 7-day snapshot for each of 14 days,
so a run counts a day once, and a run that finds no change writes no comment and no update (#10829).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from urllib.parse import urlencode

from devops_cli.config.constants import (
    CONST_ISSUE_STATE_OPEN,
    CONST_ROADMAP_GRADE_CHECK_TEXT_END_MARKER,
    CONST_ROADMAP_GRADE_CHECK_TEXT_START_MARKER,
    CONST_ROADMAP_LABELS_PATH,
)
from devops_cli.config.defaults import RowMode
from devops_cli.config.settings import load_settings
from devops_cli.core.repo import find_repo_root
from devops_cli.dry_run import PlannedRequest
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.github.client import GitHubClient, IssueSearchHit
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.session import GitHubSession, get_github_session
from devops_cli.k8s.logql import query_loki_metrics, resolve_loki_url
from devops_cli.prometheus.prometheus_plans import plan_prometheus_query_range
from devops_cli.roadmap.body_hash import close_open_block, replace_marked_text
from devops_cli.roadmap.finding_issues import _file_via_intake
from devops_cli.roadmap.intake.intake import CandidateOutcome, Filer, NewCandidate
from devops_cli.roadmap.job_grade import (
    GRADE_POLICIES,
    MIN_ATTEMPTS,
    GradeWindow,
    JobGrade,
    grade_policy,
    measure_grade,
    share,
    wilson_interval,
)
from devops_cli.roadmap.job_grade_report import (
    BASELINE_RESOURCES,
    ITEM_FIELDS,
    RESULT_LINES,
    GradeQueryKind,
    HistoryBaseline,
    _query_count_split,
    _utc_stamp,
    daily_range,
    plan_prometheus_baseline_query,
    read_prometheus_daily_baselines,
)
from devops_cli.roadmap.job_result import (
    GradeCheckResult,
    RoadmapJob,
    log_job_line,
    log_job_result,
)
from devops_cli.roadmap.pull_labels import checkout_labels
from devops_cli.roadmap.request_plan import planned_session_read
from devops_cli.roadmap.stores.comment_registry import CommentJob, CommentKind, JobComment
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.roadmap.stores.store import CloseReason, RoadmapStore, get_roadmap_store

logger = logging.getLogger(__name__)

_JOB_NAME: Final[str] = "grade-check"
GRADE_ISSUE_MARKER: Final[str] = "devops-job-grade"
_DAILY_CHECKS: Final[int] = 14
_ENTRY_CHECKS: Final[int] = 3
_CLOSE_CHECKS: Final[int] = 7
# The triggers of an issue, with each resource of `BASELINE_RESOURCES` for an efficiency issue.
_TRIGGER_100: Final[str] = "grade_100"
_TRIGGER_DROP: Final[str] = "drop"

_FLOOR_GRADES: Final[tuple[tuple[float, JobGrade], ...]] = tuple(
    (policy.floor, policy.grade)
    for policy in GRADE_POLICIES
    if policy.floor is not None and policy.floor >= 0.60
)
_EIGHTY_OR_BETTER: Final[frozenset[JobGrade]] = frozenset(
    {JobGrade.CHECK_MEASURE, JobGrade.WELL, JobGrade.ACCEPTABLE}
)
_GRADE_RANK: Final[dict[JobGrade, int]] = {
    JobGrade.TOO_FEW: 0,
    JobGrade.COIN_FLIP: 1,
    JobGrade.INEFFECTIVE: 2,
    JobGrade.DEGRADED: 3,
    JobGrade.ACCEPTABLE: 4,
    JobGrade.WELL: 5,
    JobGrade.CHECK_MEASURE: 6,
}

_MARKER_RE: Final[re.Pattern[str]] = re.compile(
    rf"<!--\s*{re.escape(GRADE_ISSUE_MARKER)}:\s*v[12]\s+"
    r"job=(?P<job>\S+)\s+repo=(?P<repo>\S+)\s+"
    r"key=(?P<key>[0-9a-f]{64})\s+grade=(?P<grade>\S+)\s+"
    r"classes=(?P<classes>[0-9a-f]{64})(?:\s+trigger=(?P<trigger>\S+))?\s*-->"
)


@dataclass(frozen=True)
class DailyGradeSnapshot:
    """One daily 7-day evaluation of a workflow's result lines."""

    day: datetime
    attempts: int
    successes: int
    first_pass: int = 0
    ratio: float | None = None
    lower: float | None = None
    upper: float | None = None


@dataclass(frozen=True)
class FailureClassSample:
    """One top non-infra failure class with count and up to three sample items."""

    failure_class: str
    count: int
    sample_items: tuple[int, ...] = ()


@dataclass(frozen=True)
class WorkflowGradeHistory:
    """14-day held-grade series and 28-day efficiency baseline for one workflow and repo."""

    job: str
    repo: str
    snapshots: tuple[DailyGradeSnapshot, ...]
    top_classes: tuple[FailureClassSample, ...] = ()
    tokens_per_success: float | None = None
    seconds_per_success: float | None = None
    baseline: HistoryBaseline | None = None
    daily_baselines: tuple[tuple[datetime, HistoryBaseline], ...] = ()


@dataclass(frozen=True)
class WorkflowSignalReport:
    """Recorded Prometheus limit and efficiency signals reported for one workflow (#5174)."""

    job: str
    repo: str
    under_normal: bool = False
    efficiency_metrics: tuple[str, ...] = ()
    pchart_lower: float | None = None
    baseline_ratio: float | None = None


@dataclass(frozen=True)
class GradeCheckMarker:
    """Decoded `<!-- devops-job-grade: ... -->` HTML marker from an issue body. `trigger` is why the
    step filed the issue: `drop`, `grade_100` or a resource of `BASELINE_RESOURCES` (#11520)."""

    job: str
    repo: str
    key_hash: str
    grade: str
    classes_hash: str
    trigger: str


@dataclass(frozen=True)
class PlannedGradeCreate:
    """One workflow grade issue queued for `intake_candidate`."""

    job: str
    repo: str
    trigger: str
    candidate: NewCandidate
    marker: GradeCheckMarker


@dataclass(frozen=True)
class PlannedGradeEdit:
    """One issue body update when held grade or top failure classes changed."""

    number: int
    job: str
    repo: str
    body: str
    marker: GradeCheckMarker
    own_text: str = ""


@dataclass(frozen=True)
class PlannedGradeClose:
    """One completed close on a sustained 80+ grade or on the held grade `too few`."""

    number: int
    job: str
    repo: str
    comment: str
    reason: str = CloseReason.COMPLETED


@dataclass(frozen=True)
class GradeCheckStepResult:
    """Output of running or dry-running `grade-check` for one repository."""

    repo: str
    mode: RowMode
    loki_url: str
    creates: tuple[PlannedGradeCreate, ...] = ()
    edits: tuple[PlannedGradeEdit, ...] = ()
    closes: tuple[PlannedGradeClose, ...] = ()
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()
    filed: tuple[tuple[str, int], ...] = ()
    edited: tuple[int, ...] = ()
    closed: tuple[int, ...] = ()
    signals: tuple[WorkflowSignalReport, ...] = ()
    baselines: int = 0
    dry_run: bool = False

    def to_json(self) -> str:
        """Render machine-readable step result summary as compact JSON."""
        payload = {
            "job": RoadmapJob.GRADE_CHECK.value,
            "repo": self.repo,
            "mode": self.mode,
            "dry_run": self.dry_run,
            "creates": [c.candidate.title for c in self.creates],
            "edits": [e.number for e in self.edits],
            "closes": [c.number for c in self.closes],
            "filed_issues": [number for _, number in self.filed],
            "edited_issues": list(self.edited),
            "closed_issues": list(self.closed),
            "baselines": self.baselines,
            "signals": [
                {
                    "job": sig.job,
                    "repo": sig.repo,
                    "under_normal": sig.under_normal,
                    "efficiency_metrics": list(sig.efficiency_metrics),
                }
                for sig in self.signals
            ],
        }
        return json.dumps(payload, separators=(",", ":"))


def grade_issue_key(repo: str, job: str) -> str:
    """Return canonical sha256 digest identifying one workflow in one repository."""
    payload = json.dumps([repo, job], separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def classes_digest(classes: Sequence[FailureClassSample]) -> str:
    """Return canonical sha256 digest of top failure classes and sample counts."""
    rows = [[item.failure_class, item.count, list(item.sample_items)] for item in classes]
    payload = json.dumps(rows, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def format_grade_marker(
    *,
    job: str,
    repo: str,
    key_hash: str,
    grade: JobGrade | str,
    classes_hash: str,
    trigger: str,
) -> str:
    """Format the hidden HTML comment marker stored inside each grade-check issue body."""
    grade_val = grade.value if isinstance(grade, JobGrade) else grade
    return (
        f"<!-- {GRADE_ISSUE_MARKER}: v2 job={job} repo={repo} key={key_hash} "
        f"grade={grade_val} classes={classes_hash} trigger={trigger} -->"
    )


def parse_grade_marker(body: str) -> GradeCheckMarker | None:
    """Extract `GradeCheckMarker` from an issue body, if present. A `v1` marker holds no trigger.
    Its grade gives `grade_100` or `drop`, so no rule of an efficiency issue applies (#11520)."""
    match = _MARKER_RE.search(body)
    if match is None:
        return None
    untold = _TRIGGER_100 if match.group("grade") == JobGrade.CHECK_MEASURE else _TRIGGER_DROP
    return GradeCheckMarker(
        job=match.group("job"),
        repo=match.group("repo"),
        key_hash=match.group("key"),
        grade=match.group("grade"),
        classes_hash=match.group("classes"),
        trigger=match.group("trigger") or untold,
    )


def _apply_held_exit(
    snap: DailyGradeSnapshot, held_100: bool, held_floors: dict[JobGrade, bool], held_below_60: bool
) -> tuple[bool, bool]:
    if snap.attempts <= 0:
        return held_100, held_below_60
    next_100 = False if (held_100 and snap.first_pass < snap.attempts) else held_100
    for floor, grade in _FLOOR_GRADES:
        if held_floors[grade] and snap.upper is not None and snap.upper < floor:
            held_floors[grade] = False
    next_below_60 = False if (snap.ratio is not None and snap.ratio >= 0.60) else held_below_60
    return next_100, next_below_60


def _apply_held_entry(
    window: Sequence[DailyGradeSnapshot],
    held_100: bool,
    held_floors: dict[JobGrade, bool],
    held_below_60: bool,
) -> tuple[bool, bool]:
    if not all(item.attempts >= MIN_ATTEMPTS for item in window):
        return held_100, held_below_60
    next_100 = True if all(item.first_pass == item.attempts for item in window) else held_100
    for floor, grade in _FLOOR_GRADES:
        if all(item.ratio is not None and item.ratio >= floor for item in window):
            held_floors[grade] = True
    next_below_60 = True if not any(held_floors.values()) else held_below_60
    return next_100, next_below_60


def evaluate_held_grade(snapshots: Sequence[DailyGradeSnapshot]) -> JobGrade:
    """Evaluate held grade using 3-check entry (>=30 attempts) and Wilson upper-bound exit (#5173)."""
    if not snapshots:
        return JobGrade.TOO_FEW
    ordered = sorted(snapshots, key=lambda item: item.day)
    held_100 = False
    held_floors: dict[JobGrade, bool] = {grade: False for _, grade in _FLOOR_GRADES}
    held_below_60 = False

    for idx, snap in enumerate(ordered):
        held_100, held_below_60 = _apply_held_exit(snap, held_100, held_floors, held_below_60)
        if idx + 1 >= _ENTRY_CHECKS:
            window = ordered[idx + 1 - _ENTRY_CHECKS : idx + 1]
            held_100, held_below_60 = _apply_held_entry(
                window, held_100, held_floors, held_below_60
            )

    if held_100:
        return JobGrade.CHECK_MEASURE
    for _, grade in _FLOOR_GRADES:
        if held_floors[grade]:
            return grade
    return JobGrade.COIN_FLIP if held_below_60 else JobGrade.TOO_FEW


def _holds_80_plus_for_close(snapshots: Sequence[DailyGradeSnapshot]) -> bool:
    ordered = sorted(snapshots, key=lambda item: item.day)
    if len(ordered) < _CLOSE_CHECKS:
        return False
    return all(
        evaluate_held_grade(ordered[:end]) in _EIGHTY_OR_BETTER
        for end in range(len(ordered) - _CLOSE_CHECKS + 1, len(ordered) + 1)
    )


def _area_scope(job: str) -> str:
    default_scope = "review" if job == RoadmapJob.CODE_REVIEW.value else "roadmap"
    try:
        labels_file = find_repo_root() / CONST_ROADMAP_LABELS_PATH
        if labels_file.is_file():
            declared = {
                name.removeprefix("scope/")
                for name in checkout_labels(labels_file)
                if name.startswith("scope/")
            }
            if default_scope in declared:
                return default_scope
    except OSError:
        pass
    return default_scope


def _efficiency_triggers(history: WorkflowGradeHistory, current: JobGrade) -> tuple[str, ...]:
    if history.baseline is None or current not in {JobGrade.ACCEPTABLE, JobGrade.WELL}:
        return ()
    return history.baseline.efficiency_exceeded()


def _render_title(history: WorkflowGradeHistory, trigger: str, current: JobGrade) -> str:
    scope = _area_scope(history.job)
    latest = max(history.snapshots, key=lambda item: item.day)
    pct = round((latest.ratio or 0.0) * 100)
    if trigger == _TRIGGER_100:
        return f"test({scope}): check the {history.job} measure at 100% first pass"
    if trigger in BASELINE_RESOURCES:
        return f"perf({scope}): cut the {history.job} {trigger} for each success"
    return f"fix({scope}): raise the {history.job} success from {pct}% at grade {current.value}"


def _render_body(
    history: WorkflowGradeHistory,
    current: JobGrade,
    marker: GradeCheckMarker,
) -> str:
    latest = max(history.snapshots, key=lambda item: item.day)
    policy = grade_policy(current)
    lower_txt = f"{latest.lower:.4f}" if latest.lower is not None else "n/a"
    upper_txt = f"{latest.upper:.4f}" if latest.upper is not None else "n/a"
    ratio_txt = f"{latest.ratio:.4f}" if latest.ratio is not None else "n/a"
    marker_text = format_grade_marker(
        job=marker.job,
        repo=marker.repo,
        key_hash=marker.key_hash,
        grade=marker.grade,
        classes_hash=marker.classes_hash,
        trigger=marker.trigger,
    )
    lines = [
        marker_text,
        "",
        f"Workflow `{history.job}` in `{history.repo}` holds grade `{current.value}` ({policy.name}).",
        "",
        "### Measures",
        "",
        f"- **Held grade**: `{current.value}`",
        f"- **Attempts (`n`)**: `{latest.attempts}` (`successes={latest.successes}`, `first_pass={latest.first_pass}`)",
        f"- **Ratio (`p`)**: `{ratio_txt}`",
        f"- **Wilson 95% interval**: `[{lower_txt}, {upper_txt}]`",
        f"- **Owner action**: {policy.action}",
    ]
    if history.top_classes:
        lines.extend(["", "### Top failure classes", ""])
        for item in history.top_classes[:3]:
            samples = ", ".join(f"#{num}" for num in item.sample_items[:3]) or "none"
            lines.append(f"- `{item.failure_class}`: `{item.count}` attempt(s) (items: {samples})")
    if current in _EIGHTY_OR_BETTER:
        lines.extend(["", "### Efficiency (grade 80+)", ""])
        base = history.baseline or HistoryBaseline()
        for resource, digits, mean in (
            ("tokens", 0, history.tokens_per_success),
            ("seconds", 1, history.seconds_per_success),
        ):
            medians = (getattr(base, f"{resource}_median_{span}") for span in ("7d", "28d"))
            now_txt, base_txt, mean_txt = (
                f"{value:.{digits}f}" if value is not None else "n/a" for value in (*medians, mean)
            )
            lines.append(
                f"- **{resource.capitalize()} per success**: 7d median `{now_txt}` "
                f"(28d median: `{base_txt}`, 7d mean: `{mean_txt}`)"
            )
    if history.baseline is not None:
        under_normal = history.baseline.is_under_normal(latest.ratio)
        eff_metrics = history.baseline.efficiency_exceeded()
        if under_normal or eff_metrics:
            lines.extend(["", "### Signals", ""])
            if under_normal:
                lower_val = (
                    f"{history.baseline.pchart_lower_7d:.4f}"
                    if history.baseline.pchart_lower_7d is not None
                    else "n/a"
                )
                base_val = (
                    f"{history.baseline.baseline_ratio_28d:.4f}"
                    if history.baseline.baseline_ratio_28d is not None
                    else "n/a"
                )
                lines.append(
                    f"- **Signal**: under its own normal (`p={ratio_txt}` < lower limit "
                    f"`{lower_val}` on 28d baseline `{base_val}`)"
                )
            if eff_metrics:
                lines.append(f"- **Efficiency signal**: `{', '.join(eff_metrics)}`")
    text = close_open_block("\n".join(lines)).rstrip()
    return (
        f"{CONST_ROADMAP_GRADE_CHECK_TEXT_START_MARKER}\n"
        f"{text}\n\n"
        f"{CONST_ROADMAP_GRADE_CHECK_TEXT_END_MARKER}"
    )


def _snapshot_from_loki(
    repo: str, loki_url: str, day_end: datetime, repo_ref: RepoRef
) -> dict[str, tuple[int, int, int]]:
    from devops_cli.roadmap.job_grade_report import GradeWindow, _first_passes

    span = int(GradeWindow.D7.span.total_seconds())
    counts_res = _query_count_split(
        GradeQueryKind.COUNTS,
        span,
        repo_ref,
        loki_url,
        end=day_end,
        duration_text=GradeWindow.D7.value,
        eval_at=_utc_stamp(day_end),
    )
    fp_res = _query_count_split(
        GradeQueryKind.FIRST_PASSES,
        span,
        repo_ref,
        loki_url,
        end=day_end,
        duration_text=GradeWindow.D7.value,
        eval_at=_utc_stamp(day_end),
    )
    attempts_by_job: dict[str, int] = {}
    success_by_job: dict[str, int] = {}
    for series in counts_res.series:
        labels = series.labels
        if (
            labels.get("infra") == "true"
            or (labels.get("repo") or "").casefold() != repo.casefold()
        ):
            continue
        job = str(labels.get("roadmap_job") or "")
        if not job:
            continue
        count = int(float(series.value or 0))
        attempts_by_job[job] = attempts_by_job.get(job, 0) + count
        if labels.get("success") == "true":
            success_by_job[job] = success_by_job.get(job, 0) + count
    fp_by_job = {
        job: count
        for (job, s_repo), count in _first_passes(fp_res).items()
        if (s_repo or "").casefold() == repo.casefold()
    }
    return {
        job: (attempts_by_job[job], success_by_job.get(job, 0), fp_by_job.get(job, 0))
        for job in attempts_by_job
    }


def _sample_items_for_class(
    job: str, repo: str, failure_class: str, loki_url: str, end: datetime
) -> tuple[int, ...]:
    expr = (
        f"sum by (item) (count_over_time({RESULT_LINES} "
        f"| regexp `{ITEM_FIELDS}` "
        f'| roadmap_job="{job}" | repo="{repo}" | infra="false" | failure_class="{failure_class}" '
        f"| keep item [{GradeWindow.D7.value}]))"
    )
    result = query_loki_metrics([expr], loki_url, at=_utc_stamp(end))[0]
    counts: dict[int, int] = {}
    for series in result.series:
        raw_item = series.labels.get("item", "")
        if raw_item.isdigit():
            item_num = int(raw_item)
            counts[item_num] = counts.get(item_num, 0) + int(float(series.value or 0))
    return tuple(item for item, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:3])


def _efficiency_per_success(
    repo_ref: RepoRef, repo: str, loki_url: str, end: datetime, duration: str
) -> dict[str, tuple[float | None, float | None]]:
    from devops_cli.roadmap.job_grade_report import _query_expr

    tok_expr = _query_expr(GradeQueryKind.TOKENS_SUM, duration, repo_ref)
    sec_expr = _query_expr(GradeQueryKind.SECONDS_SUM, duration, repo_ref)
    stamp = _utc_stamp(end)
    tok_res, sec_res = (
        query_loki_metrics([tok_expr], loki_url, at=stamp)[0],
        query_loki_metrics([sec_expr], loki_url, at=stamp)[0],
    )
    # The counts keep the label `version`, so their series grow with each release (#10435).
    cnt_res = _query_count_split(
        GradeQueryKind.COUNTS,
        int(GradeWindow(duration).span.total_seconds()),
        repo_ref,
        loki_url,
        end=end,
        duration_text=duration,
        eval_at=stamp,
    )
    succ: dict[str, int] = {}
    for s in cnt_res.series:
        if (
            (s.labels.get("repo") or "").casefold() == repo.casefold()
            and s.labels.get("infra") != "true"
            and s.labels.get("success") == "true"
        ):
            j = str(s.labels.get("roadmap_job") or "")
            succ[j] = succ.get(j, 0) + int(float(s.value or 0))
    tok_totals: dict[str, float] = {}
    for s in tok_res.series:
        if (s.labels.get("repo") or "").casefold() == repo.casefold():
            j = str(s.labels.get("roadmap_job") or "")
            tok_totals[j] = tok_totals.get(j, 0.0) + float(s.value or 0)
    sec_totals: dict[str, float] = {}
    for s in sec_res.series:
        if (s.labels.get("repo") or "").casefold() == repo.casefold():
            j = str(s.labels.get("roadmap_job") or "")
            sec_totals[j] = sec_totals.get(j, 0.0) + float(s.value or 0)
    out: dict[str, tuple[float | None, float | None]] = {}
    for j, cnt in succ.items():
        if cnt <= 0:
            continue
        tok = tok_totals[j] / cnt if j in tok_totals else None
        sec = sec_totals[j] / cnt if j in sec_totals else None
        out[j] = (tok, sec)
    return out


def _top_classes_by_job(
    repo: str, repo_ref: RepoRef, loki_url: str, at: datetime
) -> dict[str, tuple[FailureClassSample, ...]]:
    classes_res = _query_count_split(
        GradeQueryKind.CLASSES,
        int(GradeWindow.D7.span.total_seconds()),
        repo_ref,
        loki_url,
        end=at,
        duration_text=GradeWindow.D7.value,
        eval_at=_utc_stamp(at),
    )
    counts_by_job: dict[str, dict[str, int]] = {}
    for series in classes_res.series:
        labels = series.labels
        if (
            labels.get("infra") == "true"
            or (labels.get("repo") or "").casefold() != repo.casefold()
        ):
            continue
        job = str(labels.get("roadmap_job") or "")
        cls = str(labels.get("failure_class") or "none")
        if job and cls != "none":
            bucket = counts_by_job.setdefault(job, {})
            bucket[cls] = bucket.get(cls, 0) + int(float(series.value or 0))
    return {
        job: tuple(
            FailureClassSample(
                failure_class=cls,
                count=cnt,
                sample_items=_sample_items_for_class(job, repo, cls, loki_url, at),
            )
            for cls, cnt in sorted(class_map.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        )
        for job, class_map in counts_by_job.items()
    }


def fetch_daily_snapshots(
    repo: str, loki_url: str, *, now: datetime | None = None
) -> dict[str, tuple[DailyGradeSnapshot, ...]]:
    """Read 14 daily 7-day grade snapshots per job from Loki result lines (#5173, #9117)."""
    at = now or datetime.now(UTC)
    repo_ref = RepoRef(repo)
    per_job_snaps: dict[str, list[DailyGradeSnapshot]] = {}
    for offset in range(_DAILY_CHECKS - 1, -1, -1):
        day_end = at - timedelta(days=offset)
        for job, (att, succ, fp) in _snapshot_from_loki(repo, loki_url, day_end, repo_ref).items():
            interval = wilson_interval(succ, att)
            measured = measure_grade(attempts=att, successes=succ, first_pass=fp)
            per_job_snaps.setdefault(job, []).append(
                DailyGradeSnapshot(
                    day=day_end,
                    attempts=att,
                    successes=succ,
                    first_pass=fp,
                    ratio=share(succ, att),
                    lower=interval[0] if interval is not None else measured.lower,
                    upper=interval[1] if interval is not None else measured.upper,
                )
            )
    return {job: tuple(snaps) for job, snaps in per_job_snaps.items()}


def _read_daily_baselines(
    repo_ref: RepoRef, prometheus_url: str | None, end: datetime
) -> dict[tuple[str, str], dict[datetime, HistoryBaseline]]:
    """The recorded 28-day baselines of the repository at each daily check up to `end`. A run that
    finds none at `end` says so in one line, because the efficiency and under-normal signals then
    stay silent (#11401)."""
    url = prometheus_url or load_settings().prometheus.url
    found = (
        read_prometheus_daily_baselines(url, repo=repo_ref, end=end, days=_DAILY_CHECKS)
        if url
        else {}
    )
    baselines = {key: dict(checks) for key, checks in found.items()}
    if not any(end in checks for checks in baselines.values()):
        cause = "Prometheus gives no series" if url else "prometheus.url is not set"
        log_job_line(
            f"grade-check reads no 28-day baseline for {repo_ref.display}: {cause}",
            level=logging.WARNING,
        )
    return baselines


def fetch_grade_histories(
    repo: str, loki_url: str, *, prometheus_url: str | None = None, now: datetime | None = None
) -> tuple[WorkflowGradeHistory, ...]:
    """Read 14 daily 7-day snapshots, top failure classes, current 7d efficiency from Loki, and
    recorded 28-day baselines/limits from Prometheus (#5173, #5174)."""
    # Prometheus gives the time of a sample in whole seconds, as the two requests name them.
    at = (now or datetime.now(UTC)).replace(microsecond=0)
    repo_ref = RepoRef(repo)
    per_job_snaps = fetch_daily_snapshots(repo, loki_url, now=at)

    classes_by_job = _top_classes_by_job(repo, repo_ref, loki_url, at)
    current_eff = _efficiency_per_success(repo_ref, repo, loki_url, at, GradeWindow.D7.value)
    baselines = _read_daily_baselines(repo_ref, prometheus_url, at)

    histories: list[WorkflowGradeHistory] = []
    for job in sorted(per_job_snaps):
        checks = baselines.get((job, repo.casefold()), {})
        histories.append(
            WorkflowGradeHistory(
                job=job,
                repo=repo,
                snapshots=tuple(per_job_snaps[job]),
                top_classes=classes_by_job.get(job, ()),
                tokens_per_success=current_eff.get(job, (None, None))[0],
                seconds_per_success=current_eff.get(job, (None, None))[1],
                baseline=checks.get(at),
                daily_baselines=tuple(checks.items()),
            )
        )
    return tuple(histories)


def _index_open_grade_issues(
    hits: Sequence[IssueSearchHit],
) -> dict[str, tuple[IssueSearchHit, GradeCheckMarker]]:
    by_key: dict[str, tuple[IssueSearchHit, GradeCheckMarker]] = {}
    for hit in hits:
        if hit.state != CONST_ISSUE_STATE_OPEN:
            continue
        marker = parse_grade_marker(hit.body or "")
        if marker is not None:
            by_key.setdefault(marker.key_hash, (hit, marker))
    return by_key


def _index_closed_issues(hits: Sequence[IssueSearchHit]) -> dict[tuple[str, str], datetime]:
    """The newest close time of the issues of each workflow key and trigger. An issue at grade 100
    is a check of the measure (#11399), but for an efficiency issue, which keeps its resource
    (#11520)."""
    closed: dict[tuple[str, str], datetime] = {}
    for hit in hits:
        marker = parse_grade_marker(hit.body or "")
        if marker is None or hit.closed_at is None:
            continue
        measured = marker.trigger not in BASELINE_RESOURCES and (
            marker.grade == JobGrade.CHECK_MEASURE.value
        )
        key = marker.key_hash, _TRIGGER_100 if measured else marker.trigger
        closed[key] = max(hit.closed_at, closed.get(key, hit.closed_at))
    return closed


def _left_100_since(
    closed_at: datetime, snapshots: Sequence[DailyGradeSnapshot], previous: JobGrade
) -> bool:
    """Whether the workflow left grade 100 in a daily check after `closed_at`: the check missed a
    first pass, or the check before the newest one held another grade (`previous`)."""
    later = [snap for snap in snapshots if snap.day > closed_at]
    if any(snap.first_pass < snap.attempts for snap in later):
        return True
    return len(later) > 1 and previous != JobGrade.CHECK_MEASURE


def _was_under_limit_since(
    closed_at: datetime, resource: str, checks: Sequence[tuple[datetime, HistoryBaseline]]
) -> bool:
    """Whether the median of `resource` was not over its limit in the last daily check before
    `closed_at` or in a later one. A check with no record of the resource proves nothing."""
    start = max((day for day, _ in checks if day <= closed_at), default=closed_at)
    return any(day >= start and base.over_limit(resource) is False for day, base in checks)


def _is_covered(
    trigger: str, closed_at: datetime | None, history: WorkflowGradeHistory, previous: JobGrade
) -> bool:
    """Whether the closed issue of `trigger` still covers its cause, so the run files no new one:
    the workflow kept grade 100 (#11399), or the resource stayed over its limit (#11520)."""
    if closed_at is None or trigger == _TRIGGER_DROP:
        return False
    if trigger == _TRIGGER_100:
        return not _left_100_since(closed_at, history.snapshots, previous)
    return not _was_under_limit_since(closed_at, trigger, history.daily_baselines)


def _plan_existing_issue(
    history: WorkflowGradeHistory,
    hit: IssueSearchHit,
    prev_marker: GradeCheckMarker,
    current: JobGrade,
    marker: GradeCheckMarker,
) -> tuple[PlannedGradeEdit | None, PlannedGradeClose | None]:
    if prev_marker.trigger in BASELINE_RESOURCES:
        if history.baseline is None:
            return None, None  # Nothing shows whether the resource is over its limit (#11520).
        can_close = history.baseline.over_limit(prev_marker.trigger) is False
    else:
        can_close = prev_marker.grade != JobGrade.CHECK_MEASURE.value
    if current == JobGrade.TOO_FEW:
        return None, PlannedGradeClose(
            number=hit.number,
            job=history.job,
            repo=history.repo,
            comment=(
                f"Closing because the held grade of `{history.job}` is now `too few`. "
                f"A grade needs {_ENTRY_CHECKS} daily checks in a row with {MIN_ATTEMPTS} "
                "attempts or more. A later drop or grade `100` files a new issue."
            ),
        )
    if (
        can_close
        and not _efficiency_triggers(history, current)
        and _holds_80_plus_for_close(history.snapshots)
    ):
        return None, PlannedGradeClose(
            number=hit.number,
            job=history.job,
            repo=history.repo,
            comment=(
                f"Closing after 7 consecutive daily checks holding grade `80` or better "
                f"for `{history.job}`."
            ),
        )
    if prev_marker.grade != current.value or prev_marker.classes_hash != marker.classes_hash:
        own_text = _render_body(history, current, marker)
        return (
            PlannedGradeEdit(
                number=hit.number,
                job=history.job,
                repo=history.repo,
                body=replace_marked_text(
                    hit.body or "",
                    own_text,
                    start_marker=CONST_ROADMAP_GRADE_CHECK_TEXT_START_MARKER,
                    end_marker=CONST_ROADMAP_GRADE_CHECK_TEXT_END_MARKER,
                ),
                marker=marker,
                own_text=own_text,
            ),
            None,
        )
    return None, None


def _new_issue_triggers(
    history: WorkflowGradeHistory, previous: JobGrade, current: JobGrade
) -> tuple[str, ...]:
    if current == JobGrade.CHECK_MEASURE:
        return (_TRIGGER_100,)
    if _GRADE_RANK[previous] > _GRADE_RANK[current] and current != JobGrade.TOO_FEW:
        return (_TRIGGER_DROP,)
    return _efficiency_triggers(history, current)


def _plan_workflow_actions(
    histories: Sequence[WorkflowGradeHistory],
    open_by_key: Mapping[str, tuple[IssueSearchHit, GradeCheckMarker]],
    closed_at: Mapping[tuple[str, str], datetime],
) -> tuple[list[PlannedGradeCreate], list[PlannedGradeEdit], list[PlannedGradeClose]]:
    creates: list[PlannedGradeCreate] = []
    edits: list[PlannedGradeEdit] = []
    closes: list[PlannedGradeClose] = []

    for history in histories:
        if not history.snapshots:
            continue
        key_hash = grade_issue_key(history.repo, history.job)
        current = evaluate_held_grade(history.snapshots)
        previous = evaluate_held_grade(history.snapshots[:-1])
        existing = open_by_key.get(key_hash)
        trigger = (
            existing[1].trigger
            if existing is not None
            else next(
                (
                    name
                    for name in _new_issue_triggers(history, previous, current)
                    if not _is_covered(name, closed_at.get((key_hash, name)), history, previous)
                ),
                None,
            )
        )
        if trigger is None:
            continue
        marker = GradeCheckMarker(
            job=history.job,
            repo=history.repo,
            key_hash=key_hash,
            grade=current.value,
            classes_hash=classes_digest(history.top_classes),
            trigger=trigger,
        )
        if existing is not None:
            hit, prev_marker = existing
            edit, close = _plan_existing_issue(history, hit, prev_marker, current, marker)
            if edit is not None:
                edits.append(edit)
            if close is not None:
                closes.append(close)
            continue
        creates.append(
            PlannedGradeCreate(
                job=history.job,
                repo=history.repo,
                trigger=trigger,
                candidate=NewCandidate(
                    title=_render_title(history, trigger, current),
                    body=_render_body(history, current, marker),
                    filed_by=Filer.AGENT,
                ),
                marker=marker,
            )
        )

    return creates, edits, closes


def dry_run_grade_check(
    repo: str,
    *,
    mode: RowMode | None = None,
    loki_url: str | None = None,
    prometheus_url: str | None = None,
) -> GradeCheckStepResult:
    """Return planned `grade-check` Loki, Prometheus, and GitHub requests without network calls."""
    active_mode: RowMode = mode or load_settings().roadmap.grade_check.mode
    resolved_loki = (
        str(loki_url or load_settings().loki.url or "http://loki.example.invalid:3100")
        .strip()
        .rstrip("/")
    )
    if active_mode == "off":
        return GradeCheckStepResult(
            repo=repo, mode=active_mode, loki_url=resolved_loki, dry_run=True
        )

    query_q = f'"{GRADE_ISSUE_MARKER}" in:body is:issue repo:{repo}'
    loki_target = f"{resolved_loki}/loki/api/v1/query?{urlencode({'query': 'counts_7d'})}"
    reads: list[PlannedRequest] = [
        PlannedRequest(method="GET", target=loki_target),
    ]
    resolved_prom = prometheus_url or load_settings().prometheus.url
    if resolved_prom:
        reads.extend(
            plan_prometheus_query_range(
                str(resolved_prom).strip().rstrip("/"),
                plan_prometheus_baseline_query(RepoRef(repo)),
                **daily_range(datetime.now(UTC), _DAILY_CHECKS),
            )
        )
    reads.append(
        planned_session_read(
            f"/search/issues?{urlencode({'q': query_q, 'per_page': 100, 'page': 1})}",
            f"search/issues (grade-check issues in {repo})",
        )
    )
    return GradeCheckStepResult(
        repo=repo,
        mode=active_mode,
        loki_url=resolved_loki,
        requests=tuple(reads),
        dry_run=True,
    )


def _collect_workflow_signals(
    histories: Sequence[WorkflowGradeHistory],
) -> tuple[WorkflowSignalReport, ...]:
    reports: list[WorkflowSignalReport] = []
    for history in histories:
        if history.baseline is None or not history.snapshots:
            continue
        latest = max(history.snapshots, key=lambda item: item.day)
        under_normal = history.baseline.is_under_normal(latest.ratio)
        eff_metrics = history.baseline.efficiency_exceeded()
        if under_normal or eff_metrics:
            reports.append(
                WorkflowSignalReport(
                    job=history.job,
                    repo=history.repo,
                    under_normal=under_normal,
                    efficiency_metrics=eff_metrics,
                    pchart_lower=history.baseline.pchart_lower_7d,
                    baseline_ratio=history.baseline.baseline_ratio_28d,
                )
            )
    return tuple(reports)


def _log_planned_actions(
    creates: Sequence[PlannedGradeCreate],
    edits: Sequence[PlannedGradeEdit],
    closes: Sequence[PlannedGradeClose],
    signals: Sequence[WorkflowSignalReport] = (),
) -> None:
    """Emit structured log lines for all planned grade-check mutations and recorded signals."""
    for c in creates:
        logger.info("grade-check planned create (%s): %s", c.trigger, c.candidate.title)
    for e in edits:
        logger.info("grade-check planned edit #%d (%s)", e.number, e.job)
    for cl in closes:
        logger.info("grade-check planned close #%d (%s)", cl.number, cl.job)
    for sig in signals:
        if sig.under_normal:
            logger.info(
                "grade-check signal (%s): under its own normal (lower=%s, baseline=%s)",
                sig.job,
                sig.pchart_lower,
                sig.baseline_ratio,
            )
        if sig.efficiency_metrics:
            logger.info(
                "grade-check signal (%s): efficiency (%s)",
                sig.job,
                ", ".join(sig.efficiency_metrics),
            )


def _apply_grade_actions(
    repo: str,
    gh_client: GitHubClient,
    *,
    creates: Sequence[PlannedGradeCreate],
    edits: Sequence[PlannedGradeEdit],
    closes: Sequence[PlannedGradeClose],
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None,
    store: RoadmapStore | None = None,
) -> tuple[tuple[tuple[str, int], ...], tuple[int, ...], tuple[int, ...]]:
    """Execute planned edits, closes, and intake filings against GitHub."""
    edited: list[int] = []
    if edits:
        body_store = store or get_roadmap_store(repo)
        for e in edits:
            live = body_store.read_issue_body(e.number)
            body_store.write_issue_body(
                e.number,
                replace_marked_text(
                    live,
                    e.own_text,
                    start_marker=CONST_ROADMAP_GRADE_CHECK_TEXT_START_MARKER,
                    end_marker=CONST_ROADMAP_GRADE_CHECK_TEXT_END_MARKER,
                ),
            )
            edited.append(e.number)
    closed: list[int] = []
    for cl in closes:
        post_client_job_comment(
            repo,
            cl.number,
            JobComment(
                job=CommentJob.GRADE_CHECK,
                key=cl.job,
                kind=CommentKind.EVENT,
                body=cl.comment,
            ),
            client=gh_client,
        )
        gh_client.close_issue(repo, cl.number, reason=cl.reason)
        closed.append(cl.number)
    filed: list[tuple[str, int]] = []
    for c in creates:
        number = _file_via_intake(c.candidate, repo=repo, store=store, model=None, filer=filer)
        if number is not None:
            filed.append((c.job, number))
    return tuple(filed), tuple(edited), tuple(closed)


def run_grade_check(
    repo: str,
    *,
    loki_url: str | None = None,
    prometheus_url: str | None = None,
    mode: RowMode | None = None,
    confirm: bool = False,
    dry_run: bool = False,
    histories: Sequence[WorkflowGradeHistory] | None = None,
    session: GitHubSession | None = None,
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None = None,
    now: datetime | None = None,
    store: RoadmapStore | None = None,
) -> GradeCheckStepResult:
    """Evaluate held grades for workflows in `repo` and reconcile one issue each (#5173)."""
    active_mode: RowMode = mode or load_settings().roadmap.grade_check.mode
    if active_mode == "off":
        log_job_result(RoadmapJob.GRADE_CHECK, repo, None, GradeCheckResult.CHECKED.value)
        return GradeCheckStepResult(repo=repo, mode=active_mode, loki_url=loki_url or "")
    if dry_run:
        return dry_run_grade_check(
            repo, mode=active_mode, loki_url=loki_url, prometheus_url=prometheus_url
        )

    try:
        resolved_loki = loki_url or resolve_loki_url()
        gh_client: GitHubClient = (session or get_github_session()).client
        workflow_histories = (
            tuple(histories)
            if histories is not None
            else fetch_grade_histories(repo, resolved_loki, prometheus_url=prometheus_url, now=now)
        )
        hits = gh_client.search_issue_bodies(repo, GRADE_ISSUE_MARKER)
        creates, edits, closes = _plan_workflow_actions(
            workflow_histories, _index_open_grade_issues(hits), _index_closed_issues(hits)
        )
        signals = _collect_workflow_signals(workflow_histories)
        _log_planned_actions(creates, edits, closes, signals)

        filed: tuple[tuple[str, int], ...] = ()
        edited: tuple[int, ...] = ()
        closed: tuple[int, ...] = ()
        if active_mode == "on" and confirm:
            filed, edited, closed = _apply_grade_actions(
                repo,
                gh_client,
                creates=creates,
                edits=edits,
                closes=closes,
                filer=filer,
                store=store,
            )
    except DevOpsCLIError:
        log_job_result(RoadmapJob.GRADE_CHECK, repo, None, GradeCheckResult.FAILED.value)
        raise

    log_job_result(RoadmapJob.GRADE_CHECK, repo, None, GradeCheckResult.CHECKED.value)
    return GradeCheckStepResult(
        repo=repo,
        mode=active_mode,
        loki_url=resolved_loki,
        creates=tuple(creates),
        edits=tuple(edits),
        closes=tuple(closes),
        filed=filed,
        edited=edited,
        closed=closed,
        signals=signals,
        baselines=sum(history.baseline is not None for history in workflow_histories),
    )


__all__ = [
    "GRADE_ISSUE_MARKER",
    "DailyGradeSnapshot",
    "FailureClassSample",
    "GradeCheckMarker",
    "GradeCheckStepResult",
    "PlannedGradeClose",
    "PlannedGradeCreate",
    "PlannedGradeEdit",
    "WorkflowGradeHistory",
    "WorkflowSignalReport",
    "classes_digest",
    "dry_run_grade_check",
    "evaluate_held_grade",
    "fetch_daily_snapshots",
    "fetch_grade_histories",
    "format_grade_marker",
    "grade_issue_key",
    "parse_grade_marker",
    "run_grade_check",
]
