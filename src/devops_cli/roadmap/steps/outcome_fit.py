"""Weekly outcome-fit step: read Loki grade snapshots and decision records, run fit (#9117)."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Final
from urllib.parse import urlencode

from devops_cli.config.constants import (
    CONST_ROADMAP_FIT_WIDENED_WINDOW_DAYS,
    CONST_ROADMAP_FIT_WINDOW_DAYS,
)
from devops_cli.config.settings import load_settings
from devops_cli.dry_run import PlannedRequest
from devops_cli.github.session import get_github_session
from devops_cli.k8s.logql import parse_logql_query, read_loki_window, resolve_loki_url
from devops_cli.roadmap.decision_point import (
    DECISION_PREFIX,
    DecisionRecord,
    OutcomeRecord,
    parse_record,
)
from devops_cli.roadmap.decision_registry import REGISTRY
from devops_cli.roadmap.outcome_fit import (
    GitHubPullWriter,
    JobOutcomeData,
    PullWriter,
    run_weekly_outcome_fit,
)
from devops_cli.roadmap.request_plan import planned_session_read
from devops_cli.roadmap.soft_cap_defaults import SOFT_CAP_DEFAULTS_FILE
from devops_cli.roadmap.steps.grade_check import fetch_daily_snapshots

if TYPE_CHECKING:
    from devops_cli.github.session import GitHubSession

_DECISION_LOGQL: Final[str] = '{namespace="devops"} |= "decision "'
_DECISION_SLICE: Final[timedelta] = timedelta(days=1)
_DECISION_QUERY_TIMEOUT_SECONDS: Final[float] = 30.0


@dataclass(frozen=True)
class OutcomeFitStepResult:
    """Result of one `devops roadmap step outcome-fit` invocation (#9117)."""

    repo: str
    loki_url: str
    held_jobs: tuple[str, ...] = ()
    unheld_jobs: tuple[str, ...] = ()
    pull_number: int | None = None
    proposed_ceilings: Mapping[str, float] | None = None
    changed_cuts: tuple[str, ...] = ()
    changed_soft: tuple[str, ...] = ()
    dry_run: bool = False
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()

    def to_json(self) -> str:
        """Return one compact JSON result line."""
        return json.dumps(
            {
                "repo": self.repo,
                "loki_url": self.loki_url,
                "held_jobs": list(self.held_jobs),
                "unheld_jobs": list(self.unheld_jobs),
                "pull_number": self.pull_number,
                "proposed_ceilings": dict(self.proposed_ceilings or {}),
                "changed_cuts": list(self.changed_cuts),
                "changed_soft": list(self.changed_soft),
                "dry_run": self.dry_run,
            },
            sort_keys=True,
        )


def _registry_cuts_paths() -> dict[str, Path]:
    """Return `{point_name: cuts_path}` for every registered decision point with a cuts file."""
    paths: dict[str, Path] = {}
    for name in REGISTRY.names:
        point = REGISTRY.point(name)
        if point.cuts is not None:
            paths[name] = point.cuts
    return paths


def _points_by_job() -> dict[str, tuple[str, ...]]:
    """Group registered decision point names by their `<area>` job prefix."""
    grouped: dict[str, list[str]] = {}
    for name in REGISTRY.names:
        area = name.split(".", 1)[0]
        grouped.setdefault(area, []).append(name)
    return {job: tuple(names) for job, names in grouped.items()}


def _extract_decision_text(raw_line: str) -> str:
    """Extract the message field from a JSON Loki line, else return the stripped raw line."""
    text = raw_line.strip()
    if text.startswith("{"):
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return text
        if isinstance(payload, dict):
            msg = payload.get("message")
            if isinstance(msg, str):
                return msg.strip()
    return text


def _read_decision_records(
    loki_url: str, *, start: datetime, end: datetime
) -> tuple[list[tuple[int, DecisionRecord]], list[tuple[int, OutcomeRecord]]]:
    """Read timestamped decision and outcome records from Loki in 1-day slices (#11186, #4843)."""
    decisions: list[tuple[int, DecisionRecord]] = []
    outcomes: list[tuple[int, OutcomeRecord]] = []
    query = parse_logql_query(_DECISION_LOGQL)
    slice_start = start
    seen: set[tuple[str, str]] = set()
    while slice_start < end:
        slice_end = min(slice_start + _DECISION_SLICE, end)
        for entry in read_loki_window(
            query,
            loki_url,
            start=slice_start,
            end=slice_end,
            timeout=_DECISION_QUERY_TIMEOUT_SECONDS,
        ):
            key = (entry.timestamp, entry.line)
            if key in seen:
                continue
            seen.add(key)
            text = _extract_decision_text(entry.line)
            if DECISION_PREFIX not in text:
                continue
            ts_ns = int(entry.timestamp) if entry.timestamp.isdigit() else 0
            parsed = parse_record(text[text.index(DECISION_PREFIX) :])
            if isinstance(parsed, DecisionRecord):
                decisions.append((ts_ns, parsed))
            elif isinstance(parsed, OutcomeRecord):
                outcomes.append((ts_ns, parsed))
        slice_start = slice_end
    return decisions, outcomes


def fetch_outcome_fit_jobs(
    repo: str, loki_url: str, *, now: datetime | None = None
) -> dict[str, JobOutcomeData]:
    """Read daily grade snapshots and 14d/28d decision records from Loki for `repo` (#9117)."""
    at = now or datetime.now(UTC)
    snapshots = fetch_daily_snapshots(repo, loki_url, now=at)
    start_28d = at - timedelta(days=CONST_ROADMAP_FIT_WIDENED_WINDOW_DAYS)
    cutoff_14d_ns = int((at - timedelta(days=CONST_ROADMAP_FIT_WINDOW_DAYS)).timestamp() * 1e9)
    ts_dec_28d, ts_out_28d = _read_decision_records(loki_url, start=start_28d, end=at)
    decisions_28d = [rec for _, rec in ts_dec_28d]
    outcomes_28d = [rec for _, rec in ts_out_28d]
    decisions_14d = [rec for ts, rec in ts_dec_28d if ts >= cutoff_14d_ns]
    outcomes_14d = [rec for ts, rec in ts_out_28d if ts >= cutoff_14d_ns]
    points_map = _points_by_job()
    return {
        job: JobOutcomeData(
            daily_snapshots=snaps,
            decisions_14d=decisions_14d,
            outcomes_14d=outcomes_14d,
            decisions_28d=decisions_28d,
            outcomes_28d=outcomes_28d,
            point_jobs=points_map.get(job, ()),
        )
        for job, snaps in sorted(snapshots.items())
    }


def dry_run_outcome_fit(repo: str, *, loki_url: str | None = None) -> OutcomeFitStepResult:
    """Return planned `outcome-fit` Loki reads and GitHub draft-PR requests without network calls."""
    resolved_loki = (
        str(loki_url or load_settings().loki.url or "http://loki.example.invalid:3100")
        .strip()
        .rstrip("/")
    )
    reads: list[PlannedRequest] = [
        PlannedRequest(
            method="GET",
            target=f"{resolved_loki}/loki/api/v1/query?{urlencode({'query': 'counts_7d'})}",
        ),
        PlannedRequest(
            method="GET",
            target=f"{resolved_loki}/loki/api/v1/query_range?{urlencode({'query': _DECISION_LOGQL})}",
        ),
        planned_session_read(
            f"/repos/{repo}/git/ref/heads/main",
            f"git/ref/heads/main (base branch of {repo})",
        ),
    ]
    writes: list[PlannedRequest] = [
        PlannedRequest(method="POST", target=f"/repos/{repo}/pulls"),
    ]
    return OutcomeFitStepResult(
        repo=repo,
        loki_url=resolved_loki,
        dry_run=True,
        requests=tuple(reads),
        write_requests=tuple(writes),
    )


def run_outcome_fit(
    repo: str,
    *,
    loki_url: str | None = None,
    confirm: bool = False,
    dry_run: bool = False,
    jobs: Mapping[str, JobOutcomeData] | None = None,
    loki_reader: Callable[[str, str, datetime], Mapping[str, JobOutcomeData]] | None = None,
    pull_writer: PullWriter | None = None,
    soft_cap_defaults_path: Path | None = None,
    cuts_paths: Mapping[str, Path] | None = None,
    session: GitHubSession | None = None,
    now: datetime | None = None,
) -> OutcomeFitStepResult:
    """Run one weekly outcome-fit step for `repo`; open a draft PR only with `confirm=True`."""
    if dry_run:
        return dry_run_outcome_fit(repo, loki_url=loki_url)

    moment = now or datetime.now(UTC)
    resolved_loki = loki_url or ("" if jobs is not None else resolve_loki_url())
    if jobs is not None:
        loaded_jobs = jobs
    elif loki_reader is not None:
        loaded_jobs = loki_reader(repo, resolved_loki, moment)
    else:
        loaded_jobs = fetch_outcome_fit_jobs(repo, resolved_loki, now=moment)

    active_writer: PullWriter | None = None
    if confirm:
        if pull_writer is not None:
            active_writer = pull_writer
        else:
            active_session = session or get_github_session()
            active_writer = GitHubPullWriter(active_session, active_session.client, repo)

    report = run_weekly_outcome_fit(
        jobs=loaded_jobs,
        soft_cap_defaults_path=(
            SOFT_CAP_DEFAULTS_FILE if soft_cap_defaults_path is None else soft_cap_defaults_path
        ),
        cuts_paths=_registry_cuts_paths() if cuts_paths is None else cuts_paths,
        pull_writer=active_writer,
        repo=repo,
        now=moment,
        write_files=confirm,
    )
    return OutcomeFitStepResult(
        repo=repo,
        loki_url=resolved_loki,
        held_jobs=report.held_jobs,
        unheld_jobs=report.unheld_jobs,
        pull_number=report.pull_number,
        proposed_ceilings=report.proposed_ceilings,
        changed_cuts=tuple(sorted(k for k, v in report.cut_results.items() if v.changed)),
        changed_soft=tuple(sorted(k for k, v in report.soft_results.items() if v.changed)),
    )


__all__ = [
    "OutcomeFitStepResult",
    "dry_run_outcome_fit",
    "fetch_outcome_fit_jobs",
    "run_outcome_fit",
]
