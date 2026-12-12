"""Grade `stage` by plan outcomes and failed implement tokens (#5603).

Reads existing result lines (`roadmap job result`) and bot pull request states/verdicts
without invoking any LLM.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict, Field

from devops_cli.k8s.logql import execute_loki_query, parse_logql_query
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.job_result import LINE_PREFIX, RoadmapJob
from devops_cli.roadmap.pr_verdict import (
    BotPull,
    ForgeOutcome,
    PullState,
    Verdict,
    forge_outcome,
)

if TYPE_CHECKING:
    from devops_cli.github.repo_ref import RepoRef
    from devops_cli.roadmap.job_grade import GradeWindow

_PAIR_RE: Final[re.Pattern[str]] = re.compile(r"([a-z_]+)=([^\s]+)")
_EPOCH_ZERO_CUTOFF: Final = 1_000_000_000_000
_LOKI_LINE_LIMIT: Final = 5000
# Not `RESULT_LINE_SELECTOR`: this reader takes only the lines `job=stage` and `job=implement`.
# Only the containers `stage` and `service` write them. The container `main` writes the scheduled
# steps, so it holds no such line (#9542).
_SELECTOR: Final = '{namespace="devops", container=~"service|stage|prepare|publish"}'
_RESULT_LINES_BASE: Final = (
    f'{_SELECTOR} |= "{LINE_PREFIX}" | json message '
    "| drop __error__, __error_details__ "
    '| line_format "{{ or .message __line__ }}" '
    f'|~ "^{LINE_PREFIX} "'
)

PLAN_FAILURE_CLASSES: Final[frozenset[str]] = frozenset(
    {
        FailureClass.OUTSIDE_PLAN.value,
        FailureClass.PLAN_DEFECT.value,
        FailureClass.TESTS_LOST.value,
    }
)


class PlanOutcomeStatus(StrEnum):
    """Buildability outcome of one staged plan pull request."""

    SUCCESS = "success"
    FAILURE = "failure"
    OPEN = "open"


class PlanFailureReason(StrEnum):
    """Reason a staged plan failed before or during implementation."""

    PLAN_NEEDS_FIX = "plan_needs_fix"
    PLAN_DISCARDED = "plan_discarded"
    PLAN_CLOSED = "plan_closed"
    OUTSIDE_PLAN = FailureClass.OUTSIDE_PLAN.value
    PLAN_DEFECT = FailureClass.PLAN_DEFECT.value
    TESTS_LOST = FailureClass.TESTS_LOST.value


_VERDICT_FAILURE_REASONS: Final[Mapping[Verdict, PlanFailureReason]] = {
    Verdict.NEEDS_FIX: PlanFailureReason.PLAN_NEEDS_FIX,
    Verdict.DISCARD_PLAN: PlanFailureReason.PLAN_DISCARDED,
}


class StagePlanAttempt(BaseModel):
    """One `job=stage result=staged` attempt naming its plan pull request."""

    model_config = ConfigDict(frozen=True)

    repo: str = Field(description="Repository in `owner/name` form")
    item: int = Field(description="Roadmap issue number")
    plan: int = Field(description="Plan pull request number")
    at: datetime = Field(description="Timestamp of the stage result line")
    engine: str | None = Field(default=None, description="Stage harness engine (`coder` or `kilo`)")


class ImplementAttemptLine(BaseModel):
    """One `job=implement` result line (`drafted` or `stopped`)."""

    model_config = ConfigDict(frozen=True)

    repo: str = Field(description="Repository in `owner/name` form")
    item: int = Field(description="Roadmap issue number")
    result: str = Field(description="Implement attempt result (`drafted`, `stopped`, ...)")
    at: datetime = Field(description="Timestamp of the implement result line")
    pull: int | None = Field(default=None, description="Delivery pull request number")
    failure_class: str | None = Field(default=None, description="Failure class if stopped")
    tokens: int = Field(default=0, description="Total tokens consumed by this attempt")


class PlanOutcome(BaseModel):
    """Classified outcome for one unique staged plan pull request."""

    model_config = ConfigDict(frozen=True)

    repo: str = Field(description="Repository in `owner/name` form")
    item: int = Field(description="Roadmap issue number")
    plan: int = Field(description="Plan pull request number")
    status: PlanOutcomeStatus = Field(
        description="Buildability outcome (`success`, `failure`, `open`)"
    )
    reason: str | None = Field(default=None, description="Failure reason if failed")
    tokens: int = Field(default=0, description="Sum of failed implement tokens for this plan")
    delivery_pull: int | None = Field(default=None, description="Successful delivery PR if merged")


class PlanOutcomeSummary(BaseModel):
    """Plan funnel counts and failed implement tokens for one stage workflow row."""

    model_config = ConfigDict(frozen=True)

    attempts: int = Field(description="Total `result=staged` stage attempts")
    plan_pull_requests: int = Field(description="Unique staged plan pull requests")
    plans_that_build: int = Field(description="Plans whose delivery succeeded without failures")
    failures: int = Field(description="Failed plans (label, close, or plan-class implement stop)")
    open: int = Field(description="Plans with no outcome signal yet")
    tokens: int = Field(default=0, description="Sum of failed implement tokens across failed plans")


def stage_plan_query(window: GradeWindow, repo: RepoRef | None = None) -> str:
    """Build a LogQL instant query capturing `plan` and grouping stage counts `by (plan)`."""
    pipeline = f"{_RESULT_LINES_BASE} | regexp `^{LINE_PREFIX} job=(?P<roadmap_job>\\S+) repo=(?P<repo>\\S+) `"
    if repo is not None:
        pipeline += f" | repo=~`(?i){re.escape(repo.display)}`"
    pipeline += r' | roadmap_job="stage" | regexp ` plan=(?P<plan>\S+)` | keep plan'
    return f"sum by (plan) (count_over_time({pipeline} [{window.value}]))"


def _parse_int(value: str | None) -> int | None:
    if not value:
        return None
    stripped = value.lstrip("#")
    return int(stripped) if stripped.isdigit() else None


def _join_latest_stage_by_plan(
    stage_attempts: Sequence[StagePlanAttempt],
    implement_lines: Sequence[ImplementAttemptLine],
) -> dict[tuple[str, int], list[ImplementAttemptLine]]:
    stages_by_item: dict[tuple[str, int], list[StagePlanAttempt]] = defaultdict(list)
    for attempt in stage_attempts:
        stages_by_item[(attempt.repo.casefold(), attempt.item)].append(attempt)
    for items in stages_by_item.values():
        items.sort(key=lambda entry: entry.at)

    joined: dict[tuple[str, int], list[ImplementAttemptLine]] = defaultdict(list)
    for impl in implement_lines:
        candidates = [
            stage
            for stage in stages_by_item.get((impl.repo.casefold(), impl.item), ())
            if stage.at <= impl.at
        ]
        if candidates:
            latest = candidates[-1]
            joined[(latest.repo.casefold(), latest.plan)].append(impl)
    return joined


def _plan_failure_reason(plan_pull: BotPull | None) -> str | None:
    if plan_pull is None:
        return None
    if plan_pull.verdict is not None:
        reason = _VERDICT_FAILURE_REASONS.get(plan_pull.verdict)
        if reason is not None:
            return reason.value
    if plan_pull.state is PullState.CLOSED:
        return PlanFailureReason.PLAN_CLOSED.value
    return None


def _classify_one_plan(
    latest_stage: StagePlanAttempt,
    impls: Sequence[ImplementAttemptLine],
    pulls_by_key: Mapping[tuple[str, int], BotPull],
) -> PlanOutcome:
    repo_key = latest_stage.repo.casefold()
    plan_pull = pulls_by_key.get((repo_key, latest_stage.plan))
    pr_failure = _plan_failure_reason(plan_pull)

    plan_stops = [
        line
        for line in impls
        if line.result == "stopped" and line.failure_class in PLAN_FAILURE_CLASSES
    ]
    failed_tokens = sum(line.tokens for line in plan_stops)
    if pr_failure is not None:
        return PlanOutcome(
            repo=latest_stage.repo,
            item=latest_stage.item,
            plan=latest_stage.plan,
            status=PlanOutcomeStatus.FAILURE,
            reason=pr_failure,
            tokens=failed_tokens,
        )
    if plan_stops:
        return PlanOutcome(
            repo=latest_stage.repo,
            item=latest_stage.item,
            plan=latest_stage.plan,
            status=PlanOutcomeStatus.FAILURE,
            reason=plan_stops[-1].failure_class,
            tokens=failed_tokens,
        )
    for line in sorted(impls, key=lambda entry: entry.at, reverse=True):
        if line.result == "drafted" and line.pull is not None:
            delivery = pulls_by_key.get((repo_key, line.pull))
            if delivery is not None and forge_outcome(delivery) is ForgeOutcome.SUCCESS:
                return PlanOutcome(
                    repo=latest_stage.repo,
                    item=latest_stage.item,
                    plan=latest_stage.plan,
                    status=PlanOutcomeStatus.SUCCESS,
                    delivery_pull=line.pull,
                )
    return PlanOutcome(
        repo=latest_stage.repo,
        item=latest_stage.item,
        plan=latest_stage.plan,
        status=PlanOutcomeStatus.OPEN,
    )


def plan_outcome(
    stage_attempts: Sequence[StagePlanAttempt],
    implement_lines: Sequence[ImplementAttemptLine],
    pulls: Sequence[BotPull],
) -> list[PlanOutcome]:
    """Classify each unique staged plan pull request as success, failure, or open."""
    latest_by_plan: dict[tuple[str, int], StagePlanAttempt] = {}
    for attempt in sorted(stage_attempts, key=lambda entry: entry.at):
        latest_by_plan[(attempt.repo.casefold(), attempt.plan)] = attempt

    joined_impls = _join_latest_stage_by_plan(stage_attempts, implement_lines)
    pulls_by_key = {(pull.repo.casefold(), pull.number): pull for pull in pulls}
    return [
        _classify_one_plan(stage, joined_impls.get(key, ()), pulls_by_key)
        for key, stage in latest_by_plan.items()
    ]


def plan_funnel(
    stage_attempts: Sequence[StagePlanAttempt],
    outcomes: Sequence[PlanOutcome],
) -> PlanOutcomeSummary:
    """Aggregate stage attempts and plan outcomes into a stage funnel summary."""
    built = sum(1 for item in outcomes if item.status is PlanOutcomeStatus.SUCCESS)
    failed = sum(1 for item in outcomes if item.status is PlanOutcomeStatus.FAILURE)
    open_count = sum(1 for item in outcomes if item.status is PlanOutcomeStatus.OPEN)
    failed_tokens = sum(
        item.tokens for item in outcomes if item.status is PlanOutcomeStatus.FAILURE
    )
    return PlanOutcomeSummary(
        attempts=len(stage_attempts),
        plan_pull_requests=len(outcomes),
        plans_that_build=built,
        failures=failed,
        open=open_count,
        tokens=failed_tokens,
    )


def plan_outcomes_by_repo(
    stage_attempts: Sequence[StagePlanAttempt],
    implement_lines: Sequence[ImplementAttemptLine],
    pulls: Sequence[BotPull],
) -> dict[str, PlanOutcomeSummary]:
    """Compute `PlanOutcomeSummary` per repository key (`repo.casefold()`)."""
    attempts_by_repo: dict[str, list[StagePlanAttempt]] = defaultdict(list)
    for attempt in stage_attempts:
        attempts_by_repo[attempt.repo.casefold()].append(attempt)

    outcomes_by_repo: dict[str, list[PlanOutcome]] = defaultdict(list)
    for item in plan_outcome(stage_attempts, implement_lines, pulls):
        outcomes_by_repo[item.repo.casefold()].append(item)

    return {
        repo_key: plan_funnel(repo_attempts, outcomes_by_repo.get(repo_key, ()))
        for repo_key, repo_attempts in attempts_by_repo.items()
    }


def plan_outcomes_by_repo_and_engine(
    stage_attempts: Sequence[StagePlanAttempt],
    implement_lines: Sequence[ImplementAttemptLine],
    pulls: Sequence[BotPull],
) -> dict[tuple[str, str], PlanOutcomeSummary]:
    """Compute `PlanOutcomeSummary` per `(repo.casefold(), engine)` pair (#7269)."""
    attempts_by_key: dict[tuple[str, str], list[StagePlanAttempt]] = defaultdict(list)
    engine_by_plan: dict[tuple[str, int], str] = {}
    for attempt in sorted(stage_attempts, key=lambda entry: entry.at):
        if attempt.engine is None:
            continue
        repo_key = attempt.repo.casefold()
        engine_key = attempt.engine.casefold()
        attempts_by_key[(repo_key, engine_key)].append(attempt)
        engine_by_plan[(repo_key, attempt.plan)] = engine_key

    outcomes_by_key: dict[tuple[str, str], list[PlanOutcome]] = defaultdict(list)
    for item in plan_outcome(stage_attempts, implement_lines, pulls):
        repo_key = item.repo.casefold()
        matched_engine = engine_by_plan.get((repo_key, item.plan))
        if matched_engine is not None:
            outcomes_by_key[(repo_key, matched_engine)].append(item)

    return {
        key: plan_funnel(group_attempts, outcomes_by_key.get(key, ()))
        for key, group_attempts in attempts_by_key.items()
    }


def _parse_loki_timestamp(raw: str) -> datetime:
    ns = int(raw)
    seconds = ns / 1_000_000_000 if ns >= _EPOCH_ZERO_CUTOFF else float(ns)
    return datetime.fromtimestamp(seconds, tz=UTC)


def _extract_fields(raw_line: str) -> dict[str, str]:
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


def _parse_result_entry(
    raw_ts: str,
    raw_line: str,
    stages: list[StagePlanAttempt],
    impls: list[ImplementAttemptLine],
) -> None:
    fields = _extract_fields(raw_line)
    if not fields:
        return
    repo = fields.get("repo", "")
    item = _parse_int(fields.get("item"))
    job = fields.get("job")
    if not repo or repo == "none" or item is None:
        return
    at = _parse_loki_timestamp(raw_ts)
    if job == RoadmapJob.STAGE.value and fields.get("result") == "staged":
        plan_num = _parse_int(fields.get("plan"))
        if plan_num is not None:
            stages.append(
                StagePlanAttempt(
                    repo=repo,
                    item=item,
                    plan=plan_num,
                    at=at,
                    engine=fields.get("engine"),
                )
            )
    elif job == RoadmapJob.IMPLEMENT.value:
        impls.append(
            ImplementAttemptLine(
                repo=repo,
                item=item,
                result=fields.get("result", ""),
                at=at,
                pull=_parse_int(fields.get("pull")),
                failure_class=fields.get("class"),
                tokens=_parse_int(fields.get("tokens")) or 0,
            )
        )


def read_plan_attempt_lines(
    window: GradeWindow,
    repo: RepoRef | None,
    loki_url: str,
    *,
    end: datetime,
) -> tuple[list[StagePlanAttempt], list[ImplementAttemptLine]]:
    """Read staged `stage` lines and `implement` lines from Loki over `window`."""
    query = f'{_SELECTOR} |= "{LINE_PREFIX}" | regexp ` job=(?P<roadmap_job>stage|implement) `'
    if repo is not None:
        query += f" |~ `repo={re.escape(repo.display)} `"
    start = end - window.span
    result = execute_loki_query(
        parse_logql_query(query),
        loki_url=loki_url,
        limit=_LOKI_LINE_LIMIT,
        start=str(int(start.timestamp() * 1_000_000_000)),
        end=str(int(end.timestamp() * 1_000_000_000)),
    )
    stages: list[StagePlanAttempt] = []
    impls: list[ImplementAttemptLine] = []
    for entry in result.entries:
        _parse_result_entry(entry.timestamp, entry.line, stages, impls)
    return stages, impls


__all__ = [
    "PLAN_FAILURE_CLASSES",
    "ImplementAttemptLine",
    "PlanFailureReason",
    "PlanOutcome",
    "PlanOutcomeStatus",
    "PlanOutcomeSummary",
    "StagePlanAttempt",
    "plan_funnel",
    "plan_outcome",
    "plan_outcomes_by_repo",
    "plan_outcomes_by_repo_and_engine",
    "read_plan_attempt_lines",
    "stage_plan_query",
]
