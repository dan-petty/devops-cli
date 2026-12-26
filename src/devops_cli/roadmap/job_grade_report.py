"""The job grade report: the grade of each roadmap workflow from its result lines in Loki (#5165).

Each roadmap job logs one result line for each attempt (`roadmap/job_result.py`). The report reads
the lines with LogQL metric instant queries, so no line limit applies, and gives for each workflow
and repository: the attempts, `p`, the Wilson interval, the grade and its range
(`roadmap/job_grade.py`), the all-attempts ratio and the infrastructure share, the first-pass
ratio, the top failure classes, the action of the grade, the efficiency measures, the versions with
`_MIN_VERSION_ATTEMPTS` attempts or more, and the trend of 24 h and 6 h with two signals:

- broken: in 6 h, `_BROKEN_ATTEMPTS` attempts or more and no success;
- infrastructure: in 24 h, `_INFRA_ATTEMPTS` attempts or more and an infrastructure share over
  `_INFRA_SHARE`.

A plan of the queries (`plan_grade_queries`) is the dry run of the report: it sends no request.

For stage and implement the report also gives the verdicts of the pull requests that the bot of
`service.github_app.slug` opened in the window, and their score (`roadmap/pr_verdict.py`, #5968),
beside the attempt ratio. With no slug there is no bot, and the report reads no verdict.

The implement Job ends at its draft and logs `drafted` with the number of the draft in `pull`
(#6559), so its line is the hand-off and not the outcome. The report scores the `drafted` lines of
each pull request once, by the forge state of that pull request, from the same search of the bot
pull requests: a pull request that merged, or that is open and out of draft, is a success; one that
closed with no merge is a failure; a draft has no outcome yet, so its lines stay out of the
attempts and count in `drafts_pending`. With n lines on one pull request, a success counts 1
success and n - 1 failures, and a failure n failures. A line with no `pull` takes the forge state
of the newest delivery of its item. The window grade, its first passes and its efficiency per
success take this score. The versions and the trend count the
lines as written, and with no bot the report reads no delivery, so a `drafted` line counts as its
line says.

The watch row logs a `stopped` line with the name of `WATCH_STOP` when it stops the item of a draft
(#8183). The Job of that draft logged `drafted`, so one delivery has two lines. The stop is the
outcome of that hand-off: for each such stop line the report takes one `drafted` line of the same
pull request out of the attempts, and the stop line counts as written. The watch row also logs a
`stopped` line of `stage` for the plan draft that it stops (#11558). The stage Job logged `staged`
with the pull request in `plan`, so for each such stop line the report takes one `staged` line of
the same repository, item and plan out of the window attempts, successes and first passes, and the
stop line counts as written.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict, Field

from devops_cli.ai.spend.pricing import is_local_tier
from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions import ServiceRequestError
from devops_cli.exceptions.git import GitHubUnreadError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.http.egress import EgressLevel
from devops_cli.k8s.logql import query_loki_metrics
from devops_cli.lang import MESSAGES
from devops_cli.models.prometheus import PrometheusQueryResult, PrometheusSeries
from devops_cli.prometheus.client import PrometheusClient
from devops_cli.roadmap.attempt_evaluation import EVALUATION_LINE_PREFIX
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.jev_eval import read_last_jev_eval_score
from devops_cli.roadmap.job_grade import (
    MIN_ATTEMPTS,
    EfficiencyWork,
    GradeMeasure,
    GradeWindow,
    JobGrade,
    grade_policy,
    measure_grade,
    share,
)
from devops_cli.roadmap.job_result import (
    FIRST_PASS,
    LINE_PREFIX,
    RESULT_LINE_SELECTOR,
    RESULT_LINES,
    WATCH_STOP,
    RoadmapJob,
)
from devops_cli.roadmap.judge_verdict import (
    JudgeOutcomeRead,
    JudgeVerdictSummary,
    read_judge_outcomes,
    resolve_judge_outcomes,
    summarize_judge_verdicts,
)
from devops_cli.roadmap.plan_outcome import (
    PlanOutcomeSummary,
    plan_funnel,
    plan_outcome,
    plan_outcomes_by_repo,
    plan_outcomes_by_repo_and_engine,
    read_plan_attempt_lines,
    stage_plan_query,
)
from devops_cli.roadmap.pr_verdict import (
    KIND_JOBS,
    BotPull,
    ForgeOutcome,
    PullKind,
    Verdict,
    VerdictGrade,
    forge_outcome,
    grade_verdicts,
    read_bot_pulls,
    verdict_search,
)

if TYPE_CHECKING:
    from devops_cli.roadmap.pr_verdict import GraphQLReads


class GradeQueryKind(StrEnum):
    """One metric query of the report."""

    COUNTS = "counts"
    CLASSES = "classes"
    FIRST_PASSES = "first_passes"
    TOKENS_P50 = "tokens_p50"
    TOKENS_P90 = "tokens_p90"
    TOKENS_MAX = "tokens_max"
    TOKENS_SUM = "tokens_sum"
    SECONDS_P50 = "seconds_p50"
    SECONDS_P90 = "seconds_p90"
    SECONDS_MAX = "seconds_max"
    SECONDS_SUM = "seconds_sum"
    DRAFTED = "drafted"
    WATCH_STOPS = "watch_stops"
    STAGED = "staged"
    STAGE_WATCH_STOPS = "stage_watch_stops"
    TOOL_CALLS = "tool_calls"
    TOOL_ERRORS = "tool_errors"
    FAILED_CHECKS = "failed_checks"
    EVALUATION_CAUSES = "causes"


class ModelQueryKind(StrEnum):
    """Per-model metric instant queries enabled by `--by-model` (#5176)."""

    COUNTS = "model_counts"
    CLASSES = "model_classes"
    FIRST_PASSES = "model_first_passes"
    INPUT_TOKENS_P50 = "model_input_tokens_p50"
    INPUT_TOKENS_P90 = "model_input_tokens_p90"
    SECONDS_SUM = "model_seconds_sum"
    COST_SUM = "model_cost_sum"


class EffortQueryKind(StrEnum):
    """Per-effort metric instant queries enabled by `--by effort` (#6008)."""

    COUNTS = "effort_counts"


class BranchRunQueryKind(StrEnum):
    """Metric instant queries for each value of `branch_runs`, enabled by `--by branch_runs`
    (#11390)."""

    COUNTS = "branch_run_counts"
    COST_SUM = "branch_run_cost_sum"


class EngineQueryKind(StrEnum):
    """Per-engine metric instant queries for comparing stage harnesses (#7269)."""

    COUNTS = "engine_counts"
    FIRST_PASSES = "engine_first_passes"
    TOKENS_SUM = "engine_tokens_sum"
    SECONDS_SUM = "engine_seconds_sum"


class GradeBy(StrEnum):
    """Grouping dimension for `devops roadmap eval grades --by` (#6008)."""

    EFFORT = "effort"
    BRANCH_RUNS = "branch_runs"


class GradeSignal(StrEnum):
    """A signal beside the grade: broken, infra, under its own normal, or efficiency (#5174)."""

    BROKEN = "broken"
    INFRA = "infra"
    UNDER_NORMAL = "under_normal"
    EFFICIENCY = "efficiency"


COLD_START_EFFICIENCY_RISE_RATIO: Final[float] = 1.25
BASELINE_RESOURCES: Final[tuple[str, ...]] = ("tokens", "seconds", "cost")
_BASELINE_FLOAT_FIELDS: Final[dict[str, str]] = {
    "devops_cli:job_success_ratio:ratio28d": "baseline_ratio_28d",
    "devops_cli:job_success_pchart_lower:ratio7d": "pchart_lower_7d",
    "devops_cli:job_tokens_per_success:median7d": "tokens_median_7d",
    "devops_cli:job_tokens_per_success:median28d": "tokens_median_28d",
    "devops_cli:job_tokens_per_success:p90_28d": "tokens_p90_28d",
    "devops_cli:job_seconds_per_success:median7d": "seconds_median_7d",
    "devops_cli:job_seconds_per_success:median28d": "seconds_median_28d",
    "devops_cli:job_seconds_per_success:p90_28d": "seconds_p90_28d",
    "devops_cli:job_cost_usd_micros_per_success:median7d": "cost_median_7d",
    "devops_cli:job_cost_usd_micros_per_success:median28d": "cost_median_28d",
    "devops_cli:job_cost_usd_micros_per_success:p90_28d": "cost_p90_28d",
}
_BASELINE_BOOL_FIELDS: Final[dict[str, str]] = {
    "devops_cli:job_baseline_ready:bool": "ready",
    "devops_cli:job_under_normal:bool7d": "under_normal",
    "devops_cli:job_tokens_efficiency_signal:bool7d": "tokens_signal",
    "devops_cli:job_seconds_efficiency_signal:bool7d": "seconds_signal",
    "devops_cli:job_cost_usd_micros_efficiency_signal:bool7d": "cost_signal",
}
_BASELINE_METRIC_RE: Final[str] = (
    "devops_cli:job_(baseline_ready:bool|success_ratio:ratio28d|success_pchart_lower:ratio7d"
    "|under_normal:bool7d|(tokens|seconds|cost_usd_micros)_per_success:(median7d|median28d|p90_28d)"
    "|(tokens|seconds|cost_usd_micros)_efficiency_signal:bool7d)"
)


class HistoryBaseline(BaseModel):
    """28-day Prometheus baseline limits and efficiency targets for one workflow and repo (#5174)."""

    model_config = ConfigDict(frozen=True)

    ready: bool = Field(
        default=False, description="True once 28d and >=100 baseline attempts exist"
    )
    baseline_ratio_28d: float | None = Field(default=None, description="28-day success ratio p̄")
    pchart_lower_7d: float | None = Field(
        default=None, description="Binomial lower limit p - 3*sqrt(p(1 - p)/n)"
    )
    under_normal: bool | None = Field(
        default=None, description="Recorded Prometheus signal for 7d ratio below lower limit"
    )
    tokens_median_7d: float | None = None
    tokens_median_28d: float | None = None
    tokens_p90_28d: float | None = None
    tokens_signal: bool | None = None
    seconds_median_7d: float | None = None
    seconds_median_28d: float | None = None
    seconds_p90_28d: float | None = None
    seconds_signal: bool | None = None
    cost_median_7d: float | None = None
    cost_median_28d: float | None = None
    cost_p90_28d: float | None = None
    cost_signal: bool | None = None

    def is_under_normal(self, current_ratio: float | None) -> bool:
        """Whether 7-day success ratio falls below the ready 28-day p-chart lower limit."""
        if not self.ready:
            return False
        if self.under_normal is not None:
            return self.under_normal
        return (
            self.pchart_lower_7d is not None
            and current_ratio is not None
            and current_ratio < self.pchart_lower_7d
        )

    def over_limit(self, resource: str) -> bool | None:
        """Whether the 7-day median of `resource` is over its limit: the 28-day p90 (ready), or 25%
        above the 28-day median (cold start). None when the records do not say it: the recorded
        signal is 0 also for a week with no success. A mean is no input: a few large attempts
        raise it (#11401)."""
        signal = getattr(self, f"{resource}_signal") if self.ready else None
        median = getattr(self, f"{resource}_median_7d")
        if signal:
            return True
        if median is None:
            return None
        if signal is not None:
            return False
        if self.ready:
            p90 = getattr(self, f"{resource}_p90_28d")
            return None if p90 is None else median > p90
        base = getattr(self, f"{resource}_median_28d")
        return median >= base * COLD_START_EFFICIENCY_RISE_RATIO if base else None

    def efficiency_exceeded(self) -> tuple[str, ...]:
        """The resources whose 7-day median is over its limit."""
        return tuple(name for name in BASELINE_RESOURCES if self.over_limit(name))


@dataclass(frozen=True)
class GradeQuery:
    """One LogQL instant query of the report and the window that it counts."""

    kind: GradeQueryKind | ModelQueryKind | EffortQueryKind | BranchRunQueryKind | EngineQueryKind
    window: GradeWindow
    expr: str

    @property
    def key(self) -> str:
        """The name of the query: `<kind>@<window>`."""
        return f"{self.kind}@{self.window}"


TREND_WINDOWS: Final = (GradeWindow.H24, GradeWindow.H6)
_EFFORT_ORDER: Final[tuple[str, ...]] = ("low", "medium", "high", "none")
_VALID_EFFORTS: Final[frozenset[str]] = frozenset(_EFFORT_ORDER)
# The job that reads its setting `branch_runs` (#11390).
_BRANCH_RUNS_JOB: Final = RoadmapJob.REFINE
TOP_CLASSES: Final = 3
MIN_VERSION_ATTEMPTS: Final = 10
BROKEN_ATTEMPTS: Final = 5
_MIN_EVALUATION_ATTEMPTS: Final = 5
INFRA_ATTEMPTS: Final = 10
INFRA_SHARE: Final = 0.20

# The fixed fields of a result line, and its version (and optional engine) at the end.
_FIELDS: Final = (
    rf"^{LINE_PREFIX} job=(?P<roadmap_job>\S+) repo=(?P<repo>\S+) item=\S+ "
    r"result=(?P<result>\S+) success=(?P<success>\S+) class=(?P<failure_class>\S+) "
    r"infra=(?P<infra>\S+) .*version=(?P<version>\S+)(?:\s+engine=(?P<engine>\S+))?$"
)
# The fields of a line with its item, for the `drafted` lines of implement (#6559) and the
# item cohort funnel (#5494).
ITEM_FIELDS: Final = _FIELDS.replace(r"item=\S+ ", r"item=#?(?P<item>[0-9]+) ")
_EVALUATION_FIELDS: Final = (
    rf"^{EVALUATION_LINE_PREFIX} job=(?P<roadmap_job>\S+) repo=(?P<repo>\S+) "
    r".* outcome=ok .* cause=(?P<cause>\S+)"
)
_ITEM_FIELDS: Final = ITEM_FIELDS
_KEY: Final = "roadmap_job, repo"
# The counts of each efficiency query: the count of the line and the LogQL of the range.
_EFFICIENCY: Final[Mapping[GradeQueryKind, tuple[str, str]]] = {
    GradeQueryKind.TOKENS_P50: ("tokens", "quantile_over_time(0.5, {lines} [{window}]) by ({key})"),
    GradeQueryKind.TOKENS_P90: ("tokens", "quantile_over_time(0.9, {lines} [{window}]) by ({key})"),
    GradeQueryKind.TOKENS_MAX: ("tokens", "max_over_time({lines} [{window}]) by ({key})"),
    GradeQueryKind.TOKENS_SUM: ("tokens", "sum by ({key}) (sum_over_time({lines} [{window}]))"),
    GradeQueryKind.SECONDS_P50: (
        "seconds",
        "quantile_over_time(0.5, {lines} [{window}]) by ({key})",
    ),
    GradeQueryKind.SECONDS_P90: (
        "seconds",
        "quantile_over_time(0.9, {lines} [{window}]) by ({key})",
    ),
    GradeQueryKind.SECONDS_MAX: ("seconds", "max_over_time({lines} [{window}]) by ({key})"),
    GradeQueryKind.SECONDS_SUM: ("seconds", "sum by ({key}) (sum_over_time({lines} [{window}]))"),
}
_FIRST_PASS_KEEP: Final = f"{_KEY}, first_pass"
_DRAFTED_KEEP: Final = "repo, item, pull, first_pass"
# The `stopped` lines of implement that the watch row wrote (#8183), by their pull request.
_WATCH_STOP_KEEP: Final = "repo, item, pull"
_WATCH_STOP_FILTER: Final = " ".join(f"{name}={value}" for name, value in WATCH_STOP.items())
# The `staged` lines of stage, by their plan (#11558), and the `stopped` lines of stage that the
# watch row wrote for a plan draft (#11558), by their pull request.
_STAGED_KEEP: Final = "repo, item, plan, first_pass"
_STAGE_WATCH_STOP_KEEP: Final = "repo, item, pull"
_COUNT_KINDS: Final = frozenset(
    {
        GradeQueryKind.COUNTS,
        GradeQueryKind.CLASSES,
        GradeQueryKind.FAILED_CHECKS,
        GradeQueryKind.FIRST_PASSES,
        GradeQueryKind.DRAFTED,
        GradeQueryKind.WATCH_STOPS,
        GradeQueryKind.STAGED,
        GradeQueryKind.STAGE_WATCH_STOPS,
        GradeQueryKind.TOOL_CALLS,
        GradeQueryKind.TOOL_ERRORS,
        GradeQueryKind.EVALUATION_CAUSES,
    }
)
_TOP_FAILING_TOOLS: Final = 3
_UNDER_EIGHTY_GRADES: Final = frozenset(
    {JobGrade.DEGRADED, JobGrade.INEFFECTIVE, JobGrade.COIN_FLIP}
)
_SERIES_LIMIT_ERROR: Final = "maximum number of series"
_MIN_SPLIT_SECONDS: Final = 3600
_HTTP_BAD_REQUEST: Final = 400

# Tier recommendation constants (#5176, owner rules 2026-11-07 / 2026-11-11 / 2026-11-16).
_MODEL_KEY: Final = "roadmap_job, model, route"
_LOCAL_GRADES: Final = frozenset({JobGrade.WELL, JobGrade.CHECK_MEASURE})
_LOCAL_WINDOW_SHARE: Final = 0.50
_CAPABILITY_SHARE_MIN: Final = 0.50
_CAPABILITY_CLASSES: Final[frozenset[str]] = frozenset(
    {
        FailureClass.PLAN_DEFECT.value,
        FailureClass.TEST.value,
        FailureClass.LINT.value,
        FailureClass.TYPES.value,
        FailureClass.NO_CHANGE_IN_FIX.value,
        FailureClass.TESTS_LOST.value,
        FailureClass.OUTSIDE_PLAN.value,
        FailureClass.PARSER.value,
    }
)
# Owner hold recorded in SECURITY.md item 13 (2026-11-11): start no Sonnet trial until lifted.
_HELD_FRONTIER_MODEL: Final = "claude-sonnet-5-5"
_HELD_FRONTIER_DATE: Final = "2026-11-11"
_WORKFLOW_TASK: Final[Mapping[str, str]] = {
    RoadmapJob.STAGE.value: "stage",
    RoadmapJob.IMPLEMENT.value: "implement",
    RoadmapJob.REFINE.value: "refine",
    RoadmapJob.REFINE_JUDGE.value: "refine_review",
    RoadmapJob.ALTERNATIVES.value: "alternatives",
    RoadmapJob.INTAKE.value: "intake",
    RoadmapJob.FIX_CHECKS.value: "fix_checks",
    RoadmapJob.RETITLE.value: "retitle",
    RoadmapJob.REVIEW.value: "review",
    RoadmapJob.CODE_REVIEW.value: "analysis",
}

type _Key = tuple[str, str | None]
type _ModelKey = tuple[str, str, str | None]
# One delivery: the repository in lower case, the item and the pull request.
type _Delivery = tuple[str, int, int]


class ClassCount(BaseModel):
    """A failure class and the attempts that it ended."""

    model_config = ConfigDict(frozen=True)

    failure_class: str = Field(description="The class of `roadmap/failure.py`, or `none`")
    attempts: int = Field(description="Attempts with no infrastructure cut that it ended")


class FailedCheckCount(BaseModel):
    """Count of `refine` failure lines for one `failed_1` check name (#8197)."""

    model_config = ConfigDict(frozen=True)

    check: str = Field(description="Value of `failed_1`, e.g. `missing_source` or a form part")
    attempts: int = Field(description="Attempts with `infra=false` recording this `failed_1`")


class ToolErrorClassCount(BaseModel):
    """One closed tool error class and its error count (#5179)."""

    model_config = ConfigDict(frozen=True)

    error_class: str = Field(description="Closed `ToolErrorClass` name")
    errors: int = Field(description="Tool errors of this class")


class ToolErrorRate(BaseModel):
    """Tool error rate and error class breakdown for one tool (#5179)."""

    model_config = ConfigDict(frozen=True)

    tool: str = Field(description="Tool name")
    errors: int = Field(description="Total errors attributed to this tool")
    tool_calls: int = Field(description="Total tool calls in the scope")
    rate: float | None = Field(description="errors / tool_calls; None when tool_calls is 0")
    error_classes: list[ToolErrorClassCount] = Field(
        default_factory=list, description="Error counts grouped by closed error_class"
    )
    attempt_classes: list[ClassCount] = Field(
        default_factory=list,
        description="Attempt failure classes that occurred with errors on this tool",
    )


class Efficiency(BaseModel):
    """Tokens and seconds of the attempts of a workflow (owner direction 2026-11-12)."""

    model_config = ConfigDict(frozen=True)

    tokens_p50: float | None = Field(description="Median tokens of an attempt")
    tokens_p90: float | None = Field(description="p90 of the tokens of an attempt")
    tokens_max: float | None = Field(description="Most tokens of one attempt")
    tokens_per_success: float | None = Field(
        description="Tokens of all attempts / successes; None with no success"
    )
    seconds_p50: float | None = Field(description="Median seconds of an attempt")
    seconds_p90: float | None = Field(description="p90 of the seconds of an attempt")
    seconds_max: float | None = Field(description="Most seconds of one attempt")
    seconds_per_success: float | None = Field(
        description="Seconds of all attempts / successes; None with no success"
    )
    work: EfficiencyWork = Field(description="Optimize from grade 80 up, else report only")


class VersionGrade(BaseModel):
    """The measure of the attempts of one devops-cli version."""

    model_config = ConfigDict(frozen=True)

    version: str = Field(description="The devops-cli version that wrote the lines")
    measure: GradeMeasure = Field(description="Ratio, interval and grades of the version")
    all_attempts: int = Field(description="All attempts, infrastructure cuts included")
    infra_attempts: int = Field(description="Attempts that an infrastructure cut ended")
    infra_share: float | None = Field(description="Infrastructure cuts / all attempts")
    tool_calls: int = Field(default=0, description="Total tool calls logged for this version")
    tool_errors: int = Field(default=0, description="Total tool errors logged for this version")
    tool_error_rate: float | None = Field(
        default=None, description="tool_errors / tool_calls; None when tool_calls is 0"
    )
    tool_rates: list[ToolErrorRate] = Field(
        default_factory=list, description="Per-tool error rates for this version"
    )


class EffortGrade(BaseModel):
    """The measure of one item effort of a workflow and repository (#6008)."""

    model_config = ConfigDict(frozen=True)

    effort: str = Field(description="The item effort (`low`, `medium`, `high`, or `none`)")
    measure: GradeMeasure = Field(description="Ratio, interval and grades of the effort")
    all_attempts: int = Field(description="All attempts, infrastructure cuts included")
    infra_attempts: int = Field(description="Attempts that an infrastructure cut ended")
    infra_share: float | None = Field(description="Infrastructure cuts / all attempts")


class BranchRunGrade(BaseModel):
    """The measure of one value of `branch_runs` of a workflow and repository (#11390)."""

    model_config = ConfigDict(frozen=True)

    branch_runs: int = Field(description="The proposal runs of each attempt")
    measure: GradeMeasure = Field(description="Ratio, interval and grades of the value")
    all_attempts: int = Field(description="All attempts, infrastructure cuts included")
    infra_attempts: int = Field(description="Attempts that an infrastructure cut ended")
    cost_usd: float = Field(description="USD cost of all attempts, each with all of its runs")
    cost_per_success: float | None = Field(description="Total USD cost / successes")


class EngineGrade(BaseModel):
    """Per-engine grade and efficiency measures for stage harness comparisons (#7269)."""

    model_config = ConfigDict(frozen=True)

    engine: str = Field(description="Stage harness engine name (`coder` or `kilo`)")
    measure: GradeMeasure = Field(description="Ratio, interval, and grades of the engine")
    all_attempts: int = Field(description="All attempts, infrastructure cuts included")
    infra_attempts: int = Field(description="Attempts ended by infrastructure cuts")
    infra_share: float | None = Field(description="Infrastructure cuts / all attempts")
    first_pass_ratio: float | None = Field(description="First passes / attempts")
    plans_that_build: int | None = Field(
        default=None, description="Plans whose delivery succeeded, when verdicts are read"
    )
    tokens_per_success: float | None = Field(
        default=None, description="Tokens of all attempts / successes; None with no success"
    )
    seconds_per_success: float | None = Field(
        default=None, description="Seconds of all attempts / successes; None with no success"
    )


class WindowGrade(BaseModel):
    """The measure of a workflow in a trend window."""

    model_config = ConfigDict(frozen=True)

    window: GradeWindow = Field(description="The trend window")
    measure: GradeMeasure = Field(description="Ratio, interval and grades in the window")
    all_attempts: int = Field(description="All attempts, infrastructure cuts included")
    infra_share: float | None = Field(description="Infrastructure cuts / all attempts")


class CauseShare(BaseModel):
    """Share of evaluated attempts assigned to one cause (#5525)."""

    model_config = ConfigDict(frozen=True)

    cause: str = Field(description="Sanitized cause answer from the evaluation step")
    count: int = Field(description="Evaluated attempts assigned this cause")
    share: float = Field(description="Share of evaluated attempts for this job")


class WorkflowGrade(BaseModel):
    """The report of one workflow and repository."""

    model_config = ConfigDict(frozen=True)

    job: str = Field(description="The roadmap job of the lines")
    repo: str | None = Field(description="The repository; None for a job with no line")
    measure: GradeMeasure = Field(description="Ratio, interval and grades of the window")
    all_attempts: int = Field(description="All attempts, infrastructure cuts included")
    all_ratio: float | None = Field(description="Successes / all attempts")
    infra_attempts: int = Field(description="Attempts that an infrastructure cut ended")
    infra_share: float | None = Field(description="Infrastructure cuts / all attempts")
    first_pass_ratio: float | None = Field(
        description="First passes / attempts; None when the line has no counts for the rule"
    )
    top_classes: list[ClassCount] = Field(description="The largest failure classes")
    failed_checks: list[FailedCheckCount] = Field(
        default_factory=list,
        description="Unbounded `failed_1` counts for `refine` failures with `infra=false` (#8197)",
    )
    action: str = Field(description="The owner action of the grade")
    efficiency: Efficiency | None = Field(description="None for a job with no tokens on its line")
    versions: list[VersionGrade] = Field(description="Versions with 10 attempts or more")
    trend: list[WindowGrade] = Field(description="The measure in 24 h and in 6 h")
    signals: list[GradeSignal] = Field(
        description="Broken in 6 h, infra in 24 h, under_normal or efficiency vs 28 d history"
    )
    history_baseline: HistoryBaseline | None = Field(
        default=None,
        description="Recorded 28-day baseline and p-chart limits when Prometheus was read",
    )
    efficiency_signals: list[str] = Field(
        default_factory=list,
        description="Resources whose 7-day median exceeds 28-day p90 (or cold-start +25%)",
    )
    verdicts: VerdictGrade | None = Field(
        default=None,
        description="The verdicts of the bot pull requests of stage or implement; None for "
        "another job, or when the report read no verdict",
    )
    drafts_pending: int | None = Field(
        default=None,
        description="Implement attempts that ended at a delivery that is still a draft, out of the "
        "attempts until it merges, is ready or closes; None for another job, or when the report "
        "read no pull request",
    )
    tool_calls: int = Field(default=0, description="Total tool calls logged in the window")
    tool_errors: int = Field(default=0, description="Total tool errors logged in the window")
    tool_error_rate: float | None = Field(
        default=None, description="tool_errors / tool_calls; None when tool_calls is 0"
    )
    tool_rates: list[ToolErrorRate] = Field(
        default_factory=list, description="Tool error rates by tool for this workflow"
    )
    top_failing_tools: list[ToolErrorRate] = Field(
        default_factory=list,
        description="Top 3 failing tools with error classes and attempt classes when grade < 80",
    )
    judge_verdicts: JudgeVerdictSummary | None = Field(
        default=None,
        description="Resolved verdict summary for `refine_judge`, or None",
    )
    jev_score: float | None = Field(
        default=None,
        description="Last stored Jev comparison score (0-1) for `jev`, or None (#6397)",
    )
    plan_outcome: PlanOutcomeSummary | None = Field(
        default=None,
        description="Plan outcome funnel and failed implement tokens for `stage`, or None",
    )
    efforts: list[EffortGrade] = Field(
        default_factory=list,
        description="Per-effort rows for this workflow and repository when `--by effort` is set",
    )
    branch_runs: list[BranchRunGrade] = Field(
        default_factory=list,
        description="One row for each value of `branch_runs` when `--by branch_runs` is set",
    )
    engines: list[EngineGrade] = Field(
        default_factory=list,
        description="Per-engine rows when result lines record `engine=` (#7269)",
    )
    cause_shares: list[CauseShare] = Field(
        default_factory=list,
        description="Cause shares when at least 5 attempts were evaluated (#5525)",
    )


class ModelRecommendation(BaseModel):
    """Local or frontier tier recommendation and supporting evidence (#5176)."""

    model_config = ConfigDict(frozen=True)

    label: str = Field(
        description="Recommendation (`local candidate`, `frontier candidate`, or held text)"
    )
    attempts: int = Field(description="Attempts with `infra=false` supporting this choice")
    lower: float | None = Field(description="Lower bound of the Wilson 95% interval")
    upper: float | None = Field(description="Upper bound of the Wilson 95% interval")
    top_classes: list[ClassCount] = Field(description="Top non-infra failure classes")
    context_window: int = Field(description="Context window of the workflow task in tokens")
    held_by_owner: bool = Field(
        default=False, description="True when the model is under the owner hold"
    )


class ModelGrade(BaseModel):
    """Per-model grade, context-size percentiles, efficiency, and tier recommendation (#5176)."""

    model_config = ConfigDict(frozen=True)

    job: str = Field(description="Workflow name (`RoadmapJob`)")
    model: str = Field(description="Served model name that answered most requests")
    route: str | None = Field(description="Gateway route name, or None when absent")
    hosted: bool = Field(description="True for hosted routes, False for local routes")
    context_window: int = Field(description="Context window of the workflow's task in tokens")
    measure: GradeMeasure = Field(description="Attempts, successes, p, Wilson interval, and grade")
    first_pass_ratio: float | None = Field(
        description="First passes / attempts; None when the workflow has no first-pass rule"
    )
    top_classes: list[ClassCount] = Field(description="Top 3 non-infra failure classes")
    input_tokens_p50: float | None = Field(description="Median of `input_tokens_max`")
    input_tokens_p90: float | None = Field(description="90th percentile of `input_tokens_max`")
    seconds_per_success: float | None = Field(description="Total seconds / successes")
    cost_per_success: float | None = Field(description="Total USD cost / successes")
    recommendation: ModelRecommendation | None = Field(
        default=None, description="Local or frontier tier candidate with evidence, or None"
    )


class GradeReport(BaseModel):
    """The job grade report of one window."""

    model_config = ConfigDict(frozen=True)

    window: GradeWindow = Field(description="The window of the grade")
    repo: str | None = Field(description="The repository of `--repo`; None for all")
    loki_url: str = Field(description="The Loki that the queries read")
    workflows: list[WorkflowGrade] = Field(description="One row for each workflow and repository")
    models: list[ModelGrade] = Field(
        default_factory=list,
        description="Per-model rows with context size and tier recommendations when `--by-model` is set",
    )
    verdict_bot: str | None = Field(
        default=None,
        description="The bot whose pull requests gave the verdicts; None when the report read no "
        "verdict, as with no `service.github_app.slug`",
    )
    verdict_partial_score: float | None = Field(
        default=None, description="The score of needs fix, `roadmap.verdict_partial_score`"
    )
    verdict_error: str | None = Field(
        default=None,
        description="Reason the GitHub verdict read failed, or None when verdicts were read or "
        "no bot is set",
    )
    evaluation_causes: dict[str, list[CauseShare]] = Field(
        default_factory=dict,
        description="Evaluation cause shares for jobs with 5 or more evaluated attempts (#5525)",
    )


@dataclass(frozen=True)
class VerdictRead:
    """The pull requests of the bot in the window, with their first verdicts, and the score of
    needs fix."""

    bot: str
    partial_score: float
    pulls: Sequence[BotPull]
    # The start of the window: a pull request opened before it gives a forge outcome and no
    # verdict (#6559). None counts each pull request.
    opened_since: datetime | None = None

    def grade(self, job: str, repo: str | None) -> VerdictGrade | None:
        """The verdicts of the pull requests of `job` in `repo` that the bot opened in the window;
        None for a job that opens no pull request."""
        if job not in (RoadmapJob.STAGE, RoadmapJob.IMPLEMENT):
            return None
        since = self.opened_since
        pulls = [
            pull
            for pull in self.pulls
            if KIND_JOBS[pull.kind] == job
            and pull.repo.casefold() == (repo or "").casefold()
            and (since is None or pull.created is None or pull.created >= since)
        ]
        return grade_verdicts(
            RoadmapJob(job),
            [pull.verdict for pull in pulls if pull.unscored is None],
            partial_score=self.partial_score,
            unscored=sum(pull.unscored is not None for pull in pulls),
        )

    def keys(self) -> set[tuple[str, str | None]]:
        """The job and the repository of each pull request that the bot opened in the window, as
        `grade` counts them: a pull request opened before it gives only a forge outcome (#6559)."""
        since = self.opened_since
        return {
            (KIND_JOBS[pull.kind].value, pull.repo)
            for pull in self.pulls
            if since is None or pull.created is None or pull.created >= since
        }

    def pull(self, repo: str, number: int) -> BotPull | None:
        """The pull request `number` of `repo`, or None when the search did not find it."""
        return next(
            (
                pull
                for pull in self.pulls
                if pull.number == number and pull.repo.casefold() == repo.casefold()
            ),
            None,
        )

    def delivery(self, repo: str, item: int) -> BotPull | None:
        """The newest delivery of `item` in `repo`, or None when the search found none."""
        found = [
            pull
            for pull in self.pulls
            if pull.kind is PullKind.DELIVERY
            and pull.item == item
            and pull.repo.casefold() == repo.casefold()
        ]
        return max(found, key=lambda pull: pull.number) if found else None


def _evaluation_lines(repo: RepoRef | None) -> str:
    """Log pipeline selecting successful `roadmap job evaluation:` lines with causes (#5525)."""
    pipeline = (
        f'{RESULT_LINE_SELECTOR} |= "{EVALUATION_LINE_PREFIX}" | json message '
        "| drop __error__, __error_details__ "
        '| line_format "{{ or .message __line__ }}" '
        f'|~ "^{EVALUATION_LINE_PREFIX} " '
        '|~ " outcome=ok " |~ " cause=\\\\S+" '
        f"| regexp `{_EVALUATION_FIELDS}`"
    )
    if repo is not None:
        pipeline += f" | repo=~`(?i){re.escape(repo.display)}`"
    return pipeline


def _lines(repo: RepoRef | None, fields: str = _FIELDS) -> str:
    """The log pipeline of the result lines, with the fields `fields` as labels."""
    pipeline = f"{RESULT_LINES} | regexp `{fields}`"
    if repo is not None:
        pipeline += f" | repo=~`(?i){re.escape(repo.display)}`"
    return pipeline


def count_label(count: str) -> str:
    """The LogQL regexp stage that extracts numeric count `count` from a result line."""
    return f"| regexp ` {count}=(?P<{count}>[0-9]+) `"


def _count_label(count: str) -> str:
    return count_label(count)


def _item_result_query_expr(
    kind: GradeQueryKind, duration: str, repo: RepoRef | None
) -> str | None:
    """The item result queries of implement and stage, or None for another kind."""
    match kind:
        case GradeQueryKind.DRAFTED:
            return (
                f"sum by ({_DRAFTED_KEEP}) (count_over_time("
                f'{_lines(repo, _ITEM_FIELDS)} | roadmap_job="{RoadmapJob.IMPLEMENT}" '
                f'| result="drafted" '
                f'| infra="false" '
                r"| regexp ` first_pass=(?P<first_pass>\S+) ` "
                f"{_count_label('pull')} "
                f"| keep {_DRAFTED_KEEP} [{duration}]))"
            )
        case GradeQueryKind.WATCH_STOPS:
            return (
                f"sum by ({_WATCH_STOP_KEEP}) (count_over_time("
                f'{_lines(repo, _ITEM_FIELDS)} | roadmap_job="{RoadmapJob.IMPLEMENT}" '
                f'| result="stopped" |= " {_WATCH_STOP_FILTER} " {_count_label("pull")} '
                f"| keep {_WATCH_STOP_KEEP} [{duration}]))"
            )
        case GradeQueryKind.STAGED:
            return (
                f"sum by ({_STAGED_KEEP}) (count_over_time("
                f'{_lines(repo, _ITEM_FIELDS)} | roadmap_job="{RoadmapJob.STAGE}" '
                f'| result="staged" | infra="false" '
                r"| regexp ` first_pass=(?P<first_pass>\S+) ` "
                f"{_count_label('plan')} "
                f"| keep {_STAGED_KEEP} [{duration}]))"
            )
        case GradeQueryKind.STAGE_WATCH_STOPS:
            return (
                f"sum by ({_STAGE_WATCH_STOP_KEEP}) (count_over_time("
                f'{_lines(repo, _ITEM_FIELDS)} | roadmap_job="{RoadmapJob.STAGE}" '
                f'| result="stopped" |= " {_WATCH_STOP_FILTER} " {_count_label("pull")} '
                f"| keep {_STAGE_WATCH_STOP_KEEP} [{duration}]))"
            )
        case _:
            return None


def _query_expr(kind: GradeQueryKind, duration: str, repo: RepoRef | None) -> str:
    """Build the LogQL metric expression for `kind` over `duration`, retaining only used labels."""
    if (item_expr := _item_result_query_expr(kind, duration, repo)) is not None:
        return item_expr
    lines = _lines(repo)
    match kind:
        case GradeQueryKind.COUNTS:
            keep = f"{_KEY}, version, success, infra"
            return f"sum by ({keep}) (count_over_time({lines} | keep {keep} [{duration}]))"
        case GradeQueryKind.CLASSES:
            by = f"{_KEY}, failure_class"
            return (
                f"sum by ({by}) (count_over_time("
                f'{lines} | success="false" | infra="false" | keep {by}, success, infra [{duration}]))'
            )
        case GradeQueryKind.FAILED_CHECKS:
            by = f"{_KEY}, failed_1"
            return (
                f"sum by ({by}) (count_over_time("
                f'{lines} | roadmap_job="{RoadmapJob.REFINE}" | success="false" | infra="false" '
                r'|= " failed_1=" | regexp ` failed_1=(?P<failed_1>\S+) ` '
                f"| keep {by}, success, infra [{duration}]))"
            )
        case GradeQueryKind.FIRST_PASSES:
            return (
                f"sum by ({_FIRST_PASS_KEEP}) (count_over_time("
                f'{lines} | success="true" | infra="false" '
                r'| regexp ` first_pass=(?P<first_pass>\S+) ` | first_pass="true" '
                f"| keep {_FIRST_PASS_KEEP} [{duration}]))"
            )
        case GradeQueryKind.TOOL_CALLS:
            keep = f"{_KEY}, version"
            return (
                f"sum by ({keep}) (sum_over_time("
                f'{lines} |~ " tool_calls=[0-9]+ " {_count_label("tool_calls")} '
                f"| keep {keep}, tool_calls | unwrap tool_calls [{duration}]))"
            )
        case GradeQueryKind.TOOL_ERRORS:
            keep = f"{_KEY}, version, tool_error_top, tool_error_class, failure_class"
            return (
                f"sum by ({keep}) (sum_over_time("
                f'{lines} |~ " tool_errors=[1-9][0-9]* " {_count_label("tool_errors")} '
                r"| regexp ` tool_error_top=(?P<tool_error_top>\S+)` "
                r"| regexp ` tool_error_class=(?P<tool_error_class>\S+)` "
                f"| keep {keep}, tool_errors | unwrap tool_errors [{duration}]))"
            )
        case GradeQueryKind.EVALUATION_CAUSES:
            elines = _evaluation_lines(repo)
            by = f"{_KEY}, cause"
            return f"sum by ({by}) (count_over_time({elines} | keep {by} [{duration}]))"
        case _:
            count, template = _EFFICIENCY[kind]
            unwrapped = (
                f'{lines} |~ " {count}=[0-9]+ " {_count_label(count)} '
                f"| keep {_KEY}, {count} | unwrap {count}"
            )
            return template.format(lines=unwrapped, window=duration, key=_KEY)


def _model_lines(repo: RepoRef | None) -> str:
    """LogQL pipeline selecting lines with a recorded `model=` field (#5176)."""
    return (
        f'{_lines(repo)} |~ " model=\\\\S+ " '
        r"| regexp ` model=(?P<model>\S+)` | regexp ` route=(?P<route>\S+)`"
    )


def _model_query_expr(kind: ModelQueryKind, duration: str, repo: RepoRef | None) -> str:
    """Build LogQL expression for per-model `ModelQueryKind` over `duration` (#5176)."""
    mlines = _model_lines(repo)
    match kind:
        case ModelQueryKind.COUNTS:
            keep = f"{_MODEL_KEY}, success, infra"
            return f"sum by ({keep}) (count_over_time({mlines} | keep {keep} [{duration}]))"
        case ModelQueryKind.CLASSES:
            by = f"{_MODEL_KEY}, failure_class"
            return (
                f"sum by ({by}) (count_over_time("
                f'{mlines} | success="false" | infra="false" | keep {by}, success, infra [{duration}]))'
            )
        case ModelQueryKind.FIRST_PASSES:
            by = f"{_MODEL_KEY}, first_pass"
            return (
                f"sum by ({by}) (count_over_time("
                f'{mlines} | success="true" | infra="false" '
                r"| regexp ` first_pass=(?P<first_pass>\S+) ` "
                f"| keep {by} [{duration}]))"
            )
        case ModelQueryKind.INPUT_TOKENS_P50 | ModelQueryKind.INPUT_TOKENS_P90:
            q = "0.5" if kind is ModelQueryKind.INPUT_TOKENS_P50 else "0.9"
            unwrapped = (
                f'{mlines} |~ " input_tokens_max=[0-9]+ " {_count_label("input_tokens_max")} '
                f"| keep {_MODEL_KEY}, input_tokens_max | unwrap input_tokens_max"
            )
            return f"quantile_over_time({q}, {unwrapped} [{duration}]) by ({_MODEL_KEY})"
        case ModelQueryKind.SECONDS_SUM:
            unwrapped = (
                f'{mlines} |~ " seconds=[0-9]+ " {_count_label("seconds")} '
                f"| keep {_MODEL_KEY}, seconds | unwrap seconds"
            )
            return f"sum by ({_MODEL_KEY}) (sum_over_time({unwrapped} [{duration}]))"
        case ModelQueryKind.COST_SUM:
            unwrapped = (
                f'{mlines} |~ " cost_usd_micros=[0-9]+ " {_count_label("cost_usd_micros")} '
                f"| keep {_MODEL_KEY}, cost_usd_micros | unwrap cost_usd_micros"
            )
            return f"sum by ({_MODEL_KEY}) (sum_over_time({unwrapped} [{duration}]))"


def _effort_query_expr(duration: str, repo: RepoRef | None) -> str:
    """Build LogQL count query grouped by optional `effort=` field (#6008)."""
    lines = f"{_lines(repo)} | regexp ` effort=(?P<effort>\\S+) `"
    keep = f"{_KEY}, effort, success, infra"
    return f"sum by ({keep}) (count_over_time({lines} | keep {keep} [{duration}]))"


def _branch_run_query_expr(kind: BranchRunQueryKind, duration: str, repo: RepoRef | None) -> str:
    """Build LogQL expression for `kind`, grouped by the optional field `branch_runs` (#11390)."""
    lines = f'{_lines(repo)} | roadmap_job="{_BRANCH_RUNS_JOB}"'
    key = f"{_KEY}, branch_runs"
    if kind is BranchRunQueryKind.COUNTS:
        keep = f"{key}, success, infra"
        counted = f"{lines} {_count_label('branch_runs')} | keep {keep}"
        return f"sum by ({keep}) (count_over_time({counted} [{duration}]))"
    unwrapped = (
        f'{lines} |~ " cost_usd_micros=[0-9]+ " {_count_label("branch_runs")} '
        f"{_count_label('cost_usd_micros')} | keep {key}, cost_usd_micros | unwrap cost_usd_micros"
    )
    return f"sum by ({key}) (sum_over_time({unwrapped} [{duration}]))"


def _engine_lines(repo: RepoRef | None) -> str:
    """LogQL pipeline selecting lines with a recorded `engine=` field (#7269)."""
    return f'{_lines(repo)} |~ " engine=\\\\S+" | regexp ` engine=(?P<engine>\\S+)`'


def _engine_query_expr(kind: EngineQueryKind, duration: str, repo: RepoRef | None) -> str:
    """Build LogQL expression for per-engine `EngineQueryKind` over `duration` (#7269)."""
    elines = _engine_lines(repo)
    engine_key = f"{_KEY}, engine"
    match kind:
        case EngineQueryKind.COUNTS:
            keep = f"{engine_key}, success, infra"
            return f"sum by ({keep}) (count_over_time({elines} | keep {keep} [{duration}]))"
        case EngineQueryKind.FIRST_PASSES:
            keep = f"{engine_key}, first_pass"
            return (
                f"sum by ({keep}) (count_over_time("
                f'{elines} | success="true" | infra="false" '
                r'| regexp ` first_pass=(?P<first_pass>\S+) ` | first_pass="true" '
                f"| keep {keep} [{duration}]))"
            )
        case EngineQueryKind.TOKENS_SUM:
            unwrapped = (
                f'{elines} |~ " tokens=[0-9]+ " {_count_label("tokens")} '
                f"| keep {engine_key}, tokens | unwrap tokens"
            )
            return f"sum by ({engine_key}) (sum_over_time({unwrapped} [{duration}]))"
        case EngineQueryKind.SECONDS_SUM:
            unwrapped = (
                f'{elines} |~ " seconds=[0-9]+ " {_count_label("seconds")} '
                f"| keep {engine_key}, seconds | unwrap seconds"
            )
            return f"sum by ({engine_key}) (sum_over_time({unwrapped} [{duration}]))"


def _query_expr_for(
    kind: GradeQueryKind | EffortQueryKind | BranchRunQueryKind | EngineQueryKind,
    duration: str,
    repo: RepoRef | None,
) -> str:
    if isinstance(kind, EffortQueryKind):
        return _effort_query_expr(duration, repo)
    if isinstance(kind, BranchRunQueryKind):
        return _branch_run_query_expr(kind, duration, repo)
    if isinstance(kind, EngineQueryKind):
        return _engine_query_expr(kind, duration, repo)
    return _query_expr(kind, duration, repo)


def _query(kind: GradeQueryKind, window: GradeWindow, repo: RepoRef | None) -> GradeQuery:
    return GradeQuery(kind, window, _query_expr(kind, window.value, repo))


def plan_grade_queries(
    window: GradeWindow,
    repo: RepoRef | None = None,
    *,
    by_model: bool = False,
    by_effort: bool = False,
    by_branch_runs: bool = False,
    window_range: str | None = None,
) -> tuple[GradeQuery, ...]:
    """The queries of the report of `window`: each measure in `window`, the trend counts, and the
    queries of each model, effort or `branch_runs` value when enabled (#5165, #5176, #6008, #7269,
    #11390)."""
    duration = window_range or window.value
    queries: list[GradeQuery] = [
        GradeQuery(kind, window, _query_expr(kind, duration, repo)) for kind in GradeQueryKind
    ]
    queries += [
        GradeQuery(kind, window, _engine_query_expr(kind, duration, repo))
        for kind in EngineQueryKind
    ]
    queries += [
        _query(GradeQueryKind.COUNTS, trend, repo) for trend in TREND_WINDOWS if trend != window
    ]
    if by_model:
        queries += [
            GradeQuery(kind, window, _model_query_expr(kind, duration, repo))
            for kind in ModelQueryKind
        ]
    if by_effort:
        queries.append(
            GradeQuery(EffortQueryKind.COUNTS, window, _effort_query_expr(duration, repo))
        )
    if by_branch_runs:
        queries += [
            GradeQuery(kind, window, _branch_run_query_expr(kind, duration, repo))
            for kind in BranchRunQueryKind
        ]
    return tuple(queries)


@dataclass
class _Counts:
    """The attempts of one workflow and repository in one window."""

    attempts: int = 0
    successes: int = 0
    infra: int = 0
    all_successes: int = 0

    def add(self, labels: Mapping[str, str], lines: int) -> None:
        infra = labels.get("infra") == "true"
        success = labels.get("success") == "true"
        self.infra += lines if infra else 0
        self.all_successes += lines if success else 0
        self.attempts += 0 if infra else lines
        self.successes += lines if success and not infra else 0

    @property
    def all_attempts(self) -> int:
        return self.attempts + self.infra


def _key(labels: Mapping[str, str]) -> _Key:
    return labels.get("roadmap_job", ""), labels.get("repo")


def _number(value: str) -> float:
    return float(value) if value else 0.0


def _counts(answer: PrometheusQueryResult) -> dict[_Key, _Counts]:
    counts: dict[_Key, _Counts] = defaultdict(_Counts)
    for series in answer.series:
        counts[_key(series.labels)].add(series.labels, round(_number(series.value)))
    return counts


def _versions(answer: PrometheusQueryResult) -> dict[_Key, dict[str, _Counts]]:
    versions: dict[_Key, dict[str, _Counts]] = defaultdict(lambda: defaultdict(_Counts))
    for series in answer.series:
        version = series.labels.get("version", "")
        versions[_key(series.labels)][version].add(series.labels, round(_number(series.value)))
    return versions


def _classes(answer: PrometheusQueryResult) -> dict[_Key, list[ClassCount]]:
    counted: dict[_Key, Counter[str]] = defaultdict(Counter)
    for series in answer.series:
        counted[_key(series.labels)][series.labels.get("failure_class", "")] += round(
            _number(series.value)
        )
    return {
        key: [
            ClassCount(failure_class=name, attempts=attempts)
            for name, attempts in sorted(classes.items(), key=lambda item: (-item[1], item[0]))[
                :TOP_CLASSES
            ]
        ]
        for key, classes in counted.items()
    }


def _failed_checks(answer: PrometheusQueryResult) -> dict[_Key, list[FailedCheckCount]]:
    """Count every `failed_1` value per `(job, repo)` without capping (#8197)."""
    counted: dict[_Key, Counter[str]] = defaultdict(Counter)
    for series in answer.series:
        check = series.labels.get("failed_1", "")
        if check:
            counted[_key(series.labels)][check] += round(_number(series.value))
    return {
        key: [
            FailedCheckCount(check=name, attempts=attempts)
            for name, attempts in sorted(checks.items(), key=lambda item: (-item[1], item[0]))
        ]
        for key, checks in counted.items()
    }


def _first_passes(answer: PrometheusQueryResult) -> Counter[_Key]:
    passes: Counter[_Key] = Counter()
    for series in answer.series:
        job = series.labels.get("roadmap_job", "")
        if _has_model_first_pass_rule(job) and series.labels.get("first_pass") == "true":
            passes[_key(series.labels)] += round(_number(series.value))
    return passes


def _by_key(answer: PrometheusQueryResult) -> dict[_Key, float]:
    return {_key(series.labels): _number(series.value) for series in answer.series}


def _efficiency(
    key: _Key,
    answers: Mapping[GradeQueryKind, dict[_Key, float]],
    successes: int,
    work: EfficiencyWork,
) -> Efficiency | None:
    if not any(key in answers[kind] for kind in _EFFICIENCY):
        return None
    values = {kind: answers[kind].get(key) for kind in _EFFICIENCY}
    return Efficiency(
        tokens_p50=values[GradeQueryKind.TOKENS_P50],
        tokens_p90=values[GradeQueryKind.TOKENS_P90],
        tokens_max=values[GradeQueryKind.TOKENS_MAX],
        tokens_per_success=_per_success(values[GradeQueryKind.TOKENS_SUM], successes),
        seconds_p50=values[GradeQueryKind.SECONDS_P50],
        seconds_p90=values[GradeQueryKind.SECONDS_P90],
        seconds_max=values[GradeQueryKind.SECONDS_MAX],
        seconds_per_success=_per_success(values[GradeQueryKind.SECONDS_SUM], successes),
        work=work,
    )


def _per_success(total: float | None, successes: int) -> float | None:
    """The sum of all attempts over the successes, to 1 decimal; None with no success."""
    return round(total / successes, 1) if total is not None and successes else None


def _window_grade(window: GradeWindow, counts: _Counts) -> WindowGrade:
    return WindowGrade(
        window=window,
        measure=measure_grade(
            attempts=counts.attempts, successes=counts.successes, first_pass=None
        ),
        all_attempts=counts.all_attempts,
        infra_share=share(counts.infra, counts.all_attempts),
    )


def _signals(
    trend: Mapping[GradeWindow, _Counts],
    *,
    under_normal: bool = False,
    efficiency_breaches: Sequence[str] = (),
) -> list[GradeSignal]:
    broken = trend[GradeWindow.H6]
    infra = trend[GradeWindow.H24]
    signals = []
    if broken.attempts >= BROKEN_ATTEMPTS and broken.successes == 0:
        signals.append(GradeSignal.BROKEN)
    if infra.all_attempts >= INFRA_ATTEMPTS and infra.infra / infra.all_attempts > INFRA_SHARE:
        signals.append(GradeSignal.INFRA)
    if under_normal:
        signals.append(GradeSignal.UNDER_NORMAL)
    if efficiency_breaches:
        signals.append(GradeSignal.EFFICIENCY)
    return signals


def plan_prometheus_baseline_query(repo: RepoRef | None = None) -> str:
    """Return the single PromQL instant selector reading recorded baseline series (#5174)."""
    repo_match = f', repo="{repo.display}"' if repo is not None else ""
    return f'{{__name__=~"{_BASELINE_METRIC_RE}"{repo_match}}}'


def parse_prometheus_baselines(
    result: PrometheusQueryResult,
) -> dict[tuple[str, str], HistoryBaseline]:
    """Parse recorded 28-day baseline and efficiency series into keyed `HistoryBaseline` records."""
    fields_by_key: dict[tuple[str, str], dict[str, object]] = defaultdict(dict)
    for series in result.series:
        job = series.labels.get("roadmap_job", "")
        if not job:
            continue
        name = series.labels.get("__name__", "")
        folded_key = (job, (series.labels.get("repo") or "").casefold())
        numeric = _number(series.value)
        if field_name := _BASELINE_FLOAT_FIELDS.get(name):
            fields_by_key[folded_key][field_name] = numeric
        elif bool_name := _BASELINE_BOOL_FIELDS.get(name):
            fields_by_key[folded_key][bool_name] = numeric >= 0.5
    return {key: HistoryBaseline.model_validate(fields) for key, fields in fields_by_key.items()}


def read_prometheus_baselines(
    prometheus_url: str, *, repo: RepoRef | None = None
) -> dict[tuple[str, str], HistoryBaseline]:
    """Query recorded 28-day baseline limits and efficiency targets from Prometheus (#5174)."""
    expr = plan_prometheus_baseline_query(repo)
    with PrometheusClient(prometheus_url, EgressLevel.PRIVATE) as client:
        payload = client.query(expr)
    return parse_prometheus_baselines(PrometheusQueryResult.from_instant_response(payload))


def daily_range(end: datetime, days: int) -> dict[str, str]:
    """The range of a Prometheus query with one sample a day, `days` samples up to `end`."""
    return {
        "start": _utc_stamp(end - timedelta(days=days - 1)),
        "end": _utc_stamp(end),
        "step": "1d",
    }


def read_prometheus_daily_baselines(
    prometheus_url: str, *, repo: RepoRef, end: datetime, days: int
) -> dict[tuple[str, str], tuple[tuple[datetime, HistoryBaseline], ...]]:
    """The recorded baselines at `days` daily checks, the oldest first and the last one at `end`,
    from one range query (#11520). A check with no recorded series has no entry."""
    with PrometheusClient(prometheus_url, EgressLevel.PRIVATE) as client:
        payload = client.query_range(plan_prometheus_baseline_query(repo), **daily_range(end, days))
    checks: dict[float, list[PrometheusSeries]] = defaultdict(list)
    for series in PrometheusQueryResult.from_range_response(payload).series:
        for stamp, value in series.values:
            checks[stamp].append(PrometheusSeries(labels=series.labels, value=value))
    found: dict[tuple[str, str], list[tuple[datetime, HistoryBaseline]]] = defaultdict(list)
    for stamp, sampled in sorted(checks.items()):
        day = datetime.fromtimestamp(stamp, UTC)
        baselines = parse_prometheus_baselines(
            PrometheusQueryResult(status="success", series=sampled)
        )
        for key, baseline in baselines.items():
            found[key].append((day, baseline))
    return {key: tuple(entries) for key, entries in found.items()}


@dataclass(frozen=True)
class _Drafted:
    """The `drafted` lines of implement on one item: the count, the pull request that the lines
    name (None for a line written before the field), and whether they had no repair round, so a
    success of theirs is a first pass."""

    repo: str
    item: int
    lines: int
    first_pass: bool
    pull: int | None = None


@dataclass(frozen=True)
class _Staged:
    """The `staged` lines of stage on one item: the count, the plan pull request that the lines
    name (#11558), and whether they had no repair round, so a success of theirs is a first pass."""

    repo: str
    item: int
    plan: int | None
    lines: int
    first_pass: bool


@dataclass(frozen=True)
class _ToolErrorEntry:
    version: str
    tool: str
    error_class: str
    failure_class: str
    count: int


@dataclass(frozen=True)
class _Answers:
    """The parsed answers of the queries of one report."""

    window: GradeWindow
    counts: Mapping[GradeWindow, dict[_Key, _Counts]]
    versions: dict[_Key, dict[str, _Counts]]
    classes: dict[_Key, list[ClassCount]]
    failed_checks: dict[_Key, list[FailedCheckCount]]
    first_passes: Counter[_Key]
    efficiency: Mapping[GradeQueryKind, dict[_Key, float]]
    drafted: list[_Drafted]
    watch_stops: Counter[_Delivery]
    staged: list[_Staged]
    stage_watch_stops: Counter[_Delivery]
    tool_calls: dict[_Key, dict[str, int]]
    tool_errors: dict[_Key, list[_ToolErrorEntry]]
    evaluation_causes: dict[_Key, list[CauseShare]]


def _evaluation_causes(answer: PrometheusQueryResult) -> dict[_Key, list[CauseShare]]:
    """Aggregate evaluation causes per job+repo when >= 5 evaluated attempts exist (#5525)."""
    counted: dict[_Key, Counter[str]] = defaultdict(Counter)
    for series in answer.series:
        cause = series.labels.get("cause", "")
        count = round(_number(series.value))
        if cause and count > 0:
            counted[_key(series.labels)][cause] += count
    out: dict[_Key, list[CauseShare]] = {}
    for key, causes in counted.items():
        total = sum(causes.values())
        if total < _MIN_EVALUATION_ATTEMPTS:
            continue
        out[key] = [
            CauseShare(cause=name, count=cnt, share=round(cnt / total, 4))
            for name, cnt in sorted(causes.items(), key=lambda item: (-item[1], item[0]))
        ]
    return out


def _drafted(answer: PrometheusQueryResult) -> list[_Drafted]:
    return [
        _Drafted(
            repo=series.labels.get("repo", ""),
            item=int(series.labels["item"]),
            lines=round(_number(series.value)),
            first_pass=series.labels.get("first_pass") == "true",
            pull=int(series.labels["pull"]) if series.labels.get("pull", "").isdigit() else None,
        )
        for series in answer.series
        if series.labels.get("item", "").isdigit()
    ]


def _watch_stops(answer: PrometheusQueryResult) -> Counter[_Delivery]:
    """The count of the `stopped` lines that the watch row wrote for each pull request (#8183,
    #11558)."""
    stops: Counter[_Delivery] = Counter()
    for series in answer.series:
        labels = series.labels
        if labels.get("item", "").isdigit() and labels.get("pull", "").isdigit():
            delivery = labels.get("repo", "").casefold(), int(labels["item"]), int(labels["pull"])
            stops[delivery] += round(_number(series.value))
    return stops


def _staged(answer: PrometheusQueryResult) -> list[_Staged]:
    """The `staged` lines of stage with the plan pull request of each line (#11558)."""
    return [
        _Staged(
            repo=series.labels.get("repo", ""),
            item=int(series.labels["item"]),
            plan=(int(series.labels["plan"]) if series.labels.get("plan", "").isdigit() else None),
            lines=round(_number(series.value)),
            first_pass=series.labels.get("first_pass") == "true",
        )
        for series in answer.series
        if series.labels.get("item", "").isdigit()
    ]


@dataclass(frozen=True)
class _StageLinked:
    """The `staged` lines that a stage watch-row stop counts in its place (#11558): all of them and
    the first passes among them."""

    removed: int = 0
    removed_first_pass: int = 0


def _link_stage(
    staged: Sequence[_Staged], stops: Mapping[_Delivery, int], repo: str | None
) -> _StageLinked:
    """Take one `staged` line of `repo`, item and plan out of the attempts for each stage
    watch-row stop of that plan, capped by the `staged` lines of the plan (#11558)."""
    linked = _StageLinked()
    folded = (repo or "").casefold()
    by_plan: defaultdict[tuple[int, int], list[_Staged]] = defaultdict(list)
    for lines in staged:
        if lines.repo.casefold() != folded or lines.plan is None:
            continue
        by_plan[lines.item, lines.plan].append(lines)
    for (item, plan), group in by_plan.items():
        count = sum(lines.lines for lines in group)
        taken = min(stops.get((folded, item, plan), 0), count)
        first_lines = sum(lines.lines for lines in group if lines.first_pass)
        linked = _StageLinked(
            removed=linked.removed + taken,
            removed_first_pass=linked.removed_first_pass + min(taken, first_lines),
        )
    return linked


@dataclass
class _Linked:
    """The forge outcome of the `drafted` lines of one repository (#6559): the lines whose
    delivery succeeded, failed or is a draft, the lines that a stop line of the watch row counts
    in their place (#8183), and the first passes among the successes and among all the lines."""

    successes: int = 0
    failures: int = 0
    pending: int = 0
    stopped: int = 0
    first_successes: int = 0
    first_lines: int = 0


def _link(
    drafted: Sequence[_Drafted],
    stops: Mapping[_Delivery, int],
    repo: str | None,
    verdicts: VerdictRead,
) -> _Linked:
    """Score the `drafted` lines of `repo` by their forge outcome (#6559). The lines that name one
    pull request are scored once, by that pull request and its stops of the watch row
    (`_score_pull`). A line written before the field takes the outcome of the newest delivery of
    its item."""
    linked = _Linked()
    by_pull: defaultdict[tuple[int, int], list[_Drafted]] = defaultdict(list)
    for lines in drafted:
        if lines.repo.casefold() != (repo or "").casefold():
            continue
        if lines.pull is not None:
            by_pull[lines.item, lines.pull].append(lines)
            continue
        pull = verdicts.delivery(lines.repo, lines.item)
        outcome = forge_outcome(pull) if pull is not None else None
        linked.first_lines += lines.lines if lines.first_pass else 0
        if outcome is ForgeOutcome.SUCCESS:
            linked.successes += lines.lines
            linked.first_successes += lines.lines if lines.first_pass else 0
        elif outcome is ForgeOutcome.FAILURE:
            linked.failures += lines.lines
        else:
            linked.pending += lines.lines
    for (item, number), group in by_pull.items():
        stopped = stops.get(((repo or "").casefold(), item, number), 0)
        _score_pull(linked, group, verdicts.pull(group[0].repo, number), stopped)
    return linked


def _score_pull(
    linked: _Linked, group: Sequence[_Drafted], pull: BotPull | None, stops: int = 0
) -> None:
    """Score the `drafted` lines of one pull request once. Each of the `stops` stop lines of the
    watch row is the outcome of one hand-off, so it takes one `drafted` line out of the attempts
    (#8183). The n lines that stay take the forge outcome: a success counts 1 success and n - 1
    failures, because an earlier Job of the same pull request did not reach the outcome alone; a
    failure counts n failures; a draft, or a pull request that the search did not find, keeps the
    n lines pending. The success is a first pass only for one line with no repair round and no
    stop."""
    count = sum(lines.lines for lines in group)
    linked.first_lines += sum(lines.lines for lines in group if lines.first_pass)
    stopped = min(stops, count)
    linked.stopped += stopped
    left = count - stopped
    if not left:
        return
    outcome = forge_outcome(pull) if pull is not None else None
    if outcome is ForgeOutcome.SUCCESS:
        linked.successes += 1
        linked.failures += left - 1
        linked.first_successes += 1 if count == 1 and group[0].first_pass else 0
    elif outcome is ForgeOutcome.FAILURE:
        linked.failures += left
    else:
        linked.pending += left


def _forge_counts(counts: _Counts, linked: _Linked) -> _Counts:
    """`counts` with each `drafted` line scored by its forge outcome: a draft leaves the attempts,
    a failed delivery takes its success back, and a line that a stop line of the watch row counts
    in its place leaves the attempts (#8183)."""
    taken_back = linked.failures + linked.pending + linked.stopped
    return _Counts(
        attempts=counts.attempts - linked.pending - linked.stopped,
        successes=counts.successes - taken_back,
        infra=counts.infra,
        all_successes=counts.all_successes - taken_back,
    )


def _tool_call_totals(answer: PrometheusQueryResult) -> dict[_Key, dict[str, int]]:
    totals: dict[_Key, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for series in answer.series:
        totals[_key(series.labels)][series.labels.get("version", "")] += round(
            _number(series.value)
        )
    return totals


def _tool_error_rows(answer: PrometheusQueryResult) -> dict[_Key, list[_ToolErrorEntry]]:
    rows: dict[_Key, list[_ToolErrorEntry]] = defaultdict(list)
    for series in answer.series:
        tool = series.labels.get("tool_error_top", "")
        count = round(_number(series.value))
        if not tool or tool == "none" or count <= 0:
            continue
        rows[_key(series.labels)].append(
            _ToolErrorEntry(
                version=series.labels.get("version", ""),
                tool=tool,
                error_class=series.labels.get("tool_error_class", "") or "none",
                failure_class=series.labels.get("failure_class", "") or "none",
                count=count,
            )
        )
    return rows


def _tool_rates_for(total_calls: int, entries: Sequence[_ToolErrorEntry]) -> list[ToolErrorRate]:
    by_tool: dict[str, list[_ToolErrorEntry]] = defaultdict(list)
    for entry in entries:
        by_tool[entry.tool].append(entry)
    rates: list[ToolErrorRate] = []
    for tool, tool_entries in by_tool.items():
        errors = sum(e.count for e in tool_entries)
        err_cls: Counter[str] = Counter()
        att_cls: Counter[str] = Counter()
        for entry in tool_entries:
            err_cls[entry.error_class] += entry.count
            att_cls[entry.failure_class] += entry.count
        non_none_err = {k: v for k, v in err_cls.items() if k != "none"} or dict(err_cls)
        non_none_att = {k: v for k, v in att_cls.items() if k != "none"} or dict(att_cls)
        rates.append(
            ToolErrorRate(
                tool=tool,
                errors=errors,
                tool_calls=total_calls,
                rate=share(errors, total_calls),
                error_classes=[
                    ToolErrorClassCount(error_class=name, errors=cnt)
                    for name, cnt in sorted(
                        non_none_err.items(), key=lambda item: (-item[1], item[0])
                    )
                ],
                attempt_classes=[
                    ClassCount(failure_class=name, attempts=cnt)
                    for name, cnt in sorted(
                        non_none_att.items(), key=lambda item: (-item[1], item[0])
                    )
                ],
            )
        )
    return sorted(rates, key=lambda item: (-item.errors, item.tool))


def _parse(window: GradeWindow, answers: Mapping[str, PrometheusQueryResult]) -> _Answers:
    def answer(kind: GradeQueryKind, at: GradeWindow = window) -> PrometheusQueryResult:
        return answers.get(f"{kind}@{at}") or PrometheusQueryResult(status="success", series=[])

    return _Answers(
        window=window,
        counts={at: _counts(answer(GradeQueryKind.COUNTS, at)) for at in {window, *TREND_WINDOWS}},
        versions=_versions(answer(GradeQueryKind.COUNTS)),
        classes=_classes(answer(GradeQueryKind.CLASSES)),
        failed_checks=_failed_checks(answer(GradeQueryKind.FAILED_CHECKS)),
        first_passes=_first_passes(answer(GradeQueryKind.FIRST_PASSES)),
        efficiency={kind: _by_key(answer(kind)) for kind in _EFFICIENCY},
        drafted=_drafted(answer(GradeQueryKind.DRAFTED)),
        watch_stops=_watch_stops(answer(GradeQueryKind.WATCH_STOPS)),
        staged=_staged(answer(GradeQueryKind.STAGED)),
        stage_watch_stops=_watch_stops(answer(GradeQueryKind.STAGE_WATCH_STOPS)),
        tool_calls=_tool_call_totals(answer(GradeQueryKind.TOOL_CALLS)),
        tool_errors=_tool_error_rows(answer(GradeQueryKind.TOOL_ERRORS)),
        evaluation_causes=_evaluation_causes(answer(GradeQueryKind.EVALUATION_CAUSES)),
    )


def _version_grade(
    version: str,
    version_counts: _Counts,
    tool_calls: int,
    entries: Sequence[_ToolErrorEntry],
) -> VersionGrade:
    errors = sum(e.count for e in entries)
    return VersionGrade(
        version=version,
        measure=measure_grade(
            attempts=version_counts.attempts,
            successes=version_counts.successes,
            first_pass=None,
        ),
        all_attempts=version_counts.all_attempts,
        infra_attempts=version_counts.infra,
        infra_share=share(version_counts.infra, version_counts.all_attempts),
        tool_calls=tool_calls,
        tool_errors=errors,
        tool_error_rate=share(errors, tool_calls),
        tool_rates=_tool_rates_for(tool_calls, entries),
    )


def _judge_row_grade(
    repo: str | None,
    counts: _Counts,
    first_pass: int | None,
    judge_outcomes: JudgeOutcomeRead | None,
) -> tuple[GradeMeasure, JudgeVerdictSummary | None]:
    """Compute held-verdict measure and summary for `refine_judge` when outcomes were read."""
    if judge_outcomes is None:
        measure = measure_grade(
            attempts=counts.attempts, successes=counts.successes, first_pass=first_pass
        )
        return measure, None
    target_repo = (repo or "").casefold()
    records = [rec for rec in judge_outcomes.records if (rec.repo or "").casefold() == target_repo]
    if not records:
        measure = measure_grade(
            attempts=counts.attempts, successes=counts.successes, first_pass=first_pass
        )
        return measure, None
    events = [ev for ev in judge_outcomes.label_events if (ev.repo or "").casefold() == target_repo]
    summary = summarize_judge_verdicts(resolve_judge_outcomes(records, events))
    measure = measure_grade(
        attempts=counts.attempts or len(records),
        successes=summary.held,
        first_pass=first_pass,
        ratio_attempts=summary.held + summary.not_held,
    )
    return measure, summary


def _workflow(
    key: _Key,
    parsed: _Answers,
    verdicts: VerdictRead | None,
    judge_outcomes: JudgeOutcomeRead | None = None,
    plan_outcomes: Mapping[str, PlanOutcomeSummary] | None = None,
    efforts: Sequence[EffortGrade] = (),
    branch_runs: Sequence[BranchRunGrade] = (),
    engines: Sequence[EngineGrade] = (),
    baseline: HistoryBaseline | None = None,
    jev_score: float | None = None,
) -> WorkflowGrade:
    job, repo = key
    counts = parsed.counts[parsed.window].get(key, _Counts())
    first_pass = parsed.first_passes[key] if _has_model_first_pass_rule(job) else None
    pending: int | None = None
    judge_summary: JudgeVerdictSummary | None = None
    if job == RoadmapJob.IMPLEMENT and verdicts is not None:
        linked = _link(parsed.drafted, parsed.watch_stops, repo, verdicts)
        counts = _forge_counts(counts, linked)
        pending = linked.pending
        if first_pass is not None:
            first_pass += linked.first_successes - linked.first_lines
    if job == RoadmapJob.STAGE:
        stage_linked = _link_stage(parsed.staged, parsed.stage_watch_stops, repo)
        counts = _Counts(
            attempts=counts.attempts - stage_linked.removed,
            successes=counts.successes - stage_linked.removed,
            infra=counts.infra,
            all_successes=counts.all_successes - stage_linked.removed,
        )
        if first_pass is not None:
            first_pass -= stage_linked.removed_first_pass
    if job == RoadmapJob.REFINE_JUDGE:
        measure, judge_summary = _judge_row_grade(repo, counts, first_pass, judge_outcomes)
    else:
        measure = measure_grade(
            attempts=counts.attempts, successes=counts.successes, first_pass=first_pass
        )
    policy = grade_policy(measure.grade)
    trend = {at: parsed.counts[at].get(key, _Counts()) for at in TREND_WINDOWS}
    calls_by_ver = parsed.tool_calls.get(key, {})
    key_entries = parsed.tool_errors.get(key, [])
    total_calls = sum(calls_by_ver.values())
    total_errors = sum(e.count for e in key_entries)
    tool_rates = _tool_rates_for(total_calls, key_entries)
    top_failing = tool_rates[:_TOP_FAILING_TOOLS] if measure.grade in _UNDER_EIGHTY_GRADES else []
    eff = _efficiency(key, parsed.efficiency, counts.all_successes, policy.efficiency)
    under_normal = baseline.is_under_normal(measure.ratio) if baseline is not None else False
    eff_breaches = list(baseline.efficiency_exceeded()) if baseline is not None else []
    return WorkflowGrade(
        job=job,
        repo=repo,
        measure=measure,
        all_attempts=counts.all_attempts,
        all_ratio=share(counts.all_successes, counts.all_attempts),
        infra_attempts=counts.infra,
        infra_share=share(counts.infra, counts.all_attempts),
        first_pass_ratio=share(first_pass, counts.attempts) if first_pass is not None else None,
        top_classes=parsed.classes.get(key, []),
        failed_checks=parsed.failed_checks.get(key, []) if job == RoadmapJob.REFINE else [],
        action=policy.action,
        efficiency=eff,
        versions=[
            _version_grade(
                version,
                version_counts,
                calls_by_ver.get(version, 0),
                [e for e in key_entries if e.version == version],
            )
            for version, version_counts in sorted(parsed.versions.get(key, {}).items())
            if version_counts.all_attempts >= MIN_VERSION_ATTEMPTS
        ],
        trend=[_window_grade(at, trend[at]) for at in TREND_WINDOWS],
        signals=_signals(trend, under_normal=under_normal, efficiency_breaches=eff_breaches),
        history_baseline=baseline,
        efficiency_signals=eff_breaches,
        verdicts=verdicts.grade(job, repo) if verdicts is not None else None,
        drafts_pending=pending,
        tool_calls=total_calls,
        tool_errors=total_errors,
        tool_error_rate=share(total_errors, total_calls),
        tool_rates=tool_rates,
        top_failing_tools=top_failing,
        judge_verdicts=judge_summary,
        jev_score=jev_score if job == RoadmapJob.JEV else None,
        plan_outcome=(
            plan_outcomes.get((repo or "").casefold())
            if job == RoadmapJob.STAGE and plan_outcomes is not None
            else None
        ),
        efforts=list(efforts),
        branch_runs=list(branch_runs),
        engines=list(engines),
        cause_shares=parsed.evaluation_causes.get(key, []),
    )


def _job_order(job: str) -> tuple[int, str]:
    """The jobs in the order of `RoadmapJob`, then a name that is no job."""
    jobs = list(RoadmapJob)
    return (jobs.index(RoadmapJob(job)), job) if job in RoadmapJob else (len(jobs), job)


def _row_keys(
    parsed: _Answers,
    repo: RepoRef | None,
    verdicts: VerdictRead | None,
    judge_outcomes: JudgeOutcomeRead | None = None,
) -> list[_Key]:
    """Each workflow and repository with a line in a window or a bot pull request, and one row
    with no repository (or with `--repo`) for each job that has neither. A repository that Loki
    and GitHub spell in another case gives one row, with the spelling of Loki."""
    seen = {key for window_counts in parsed.counts.values() for key in window_counts}
    if verdicts is not None:
        spelled = {(job, (name or "").casefold()) for job, name in seen}
        seen |= {
            (job, name)
            for job, name in verdicts.keys()
            if (job, (name or "").casefold()) not in spelled
        }
    if judge_outcomes is not None:
        spelled = {(job, (name or "").casefold()) for job, name in seen}
        seen |= {
            (RoadmapJob.REFINE_JUDGE.value, rec.repo)
            for rec in judge_outcomes.records
            if (RoadmapJob.REFINE_JUDGE.value, (rec.repo or "").casefold()) not in spelled
        }
    jobs = {job for job, _ in seen}
    empty = repo.display if repo is not None else None
    seen |= {(job.value, empty) for job in RoadmapJob if job.value not in jobs}
    return sorted(seen, key=lambda key: (_job_order(key[0]), key[1] or ""))


def _model_key(labels: Mapping[str, str]) -> _ModelKey:
    raw_route = labels.get("route", "")
    route = None if not raw_route or raw_route in ("none", "-") else raw_route
    return labels.get("roadmap_job", ""), labels.get("model", ""), route


def _is_hosted_route(route: str | None, model: str) -> bool:
    target = route if route and route not in ("none", "-") else model
    return bool(target) and not is_local_tier(target)


def _is_held_frontier(model: str, route: str | None) -> bool:
    for candidate in (model, route or ""):
        if candidate == _HELD_FRONTIER_MODEL or candidate.endswith(f"/{_HELD_FRONTIER_MODEL}"):
            return True
    return False


def _model_counts(answer: PrometheusQueryResult) -> dict[_ModelKey, _Counts]:
    counts: dict[_ModelKey, _Counts] = defaultdict(_Counts)
    for series in answer.series:
        counts[_model_key(series.labels)].add(series.labels, round(_number(series.value)))
    return counts


def _model_classes(answer: PrometheusQueryResult) -> dict[_ModelKey, dict[str, int]]:
    counted: dict[_ModelKey, dict[str, int]] = defaultdict(dict)
    for series in answer.series:
        key = _model_key(series.labels)
        cls = series.labels.get("failure_class", "")
        if cls and cls != "none":
            bucket = counted[key]
            bucket[cls] = bucket.get(cls, 0) + round(_number(series.value))
    return counted


def _has_model_first_pass_rule(job: str) -> bool:
    return job in RoadmapJob and RoadmapJob(job) in FIRST_PASS


def _model_first_passes(answer: PrometheusQueryResult) -> Counter[_ModelKey]:
    passes: Counter[_ModelKey] = Counter()
    for series in answer.series:
        job = series.labels.get("roadmap_job", "")
        if _has_model_first_pass_rule(job) and series.labels.get("first_pass") == "true":
            passes[_model_key(series.labels)] += round(_number(series.value))
    return passes


def _model_metric(answer: PrometheusQueryResult) -> dict[_ModelKey, float]:
    return {_model_key(series.labels): _number(series.value) for series in answer.series}


def _recommend_model_tier(
    model: str,
    route: str | None,
    *,
    hosted: bool,
    context_window: int,
    measure: GradeMeasure,
    input_tokens_p90: float | None,
    class_counts: Mapping[str, int],
    top_classes: list[ClassCount],
) -> ModelRecommendation | None:
    if measure.attempts < MIN_ATTEMPTS:
        return None
    if (
        measure.grade in _LOCAL_GRADES
        and hosted
        and input_tokens_p90 is not None
        and context_window > 0
        and input_tokens_p90 <= context_window * _LOCAL_WINDOW_SHARE
    ):
        return ModelRecommendation(
            label="local candidate",
            attempts=measure.attempts,
            lower=measure.lower,
            upper=measure.upper,
            top_classes=top_classes,
            context_window=context_window,
            held_by_owner=False,
        )
    non_infra_failures = max(measure.attempts - measure.successes, sum(class_counts.values()))
    if measure.grade in _UNDER_EIGHTY_GRADES and non_infra_failures > 0:
        cap_failures = sum(
            count for cls, count in class_counts.items() if cls in _CAPABILITY_CLASSES
        )
        if cap_failures / non_infra_failures >= _CAPABILITY_SHARE_MIN:
            held = _is_held_frontier(model, route)
            label = "frontier candidate, held by the owner" if held else "frontier candidate"
            return ModelRecommendation(
                label=label,
                attempts=measure.attempts,
                lower=measure.lower,
                upper=measure.upper,
                top_classes=top_classes,
                context_window=context_window,
                held_by_owner=held,
            )
    return None


def _build_model_rows(
    window: GradeWindow, answers: Mapping[str, PrometheusQueryResult], settings: Settings
) -> list[ModelGrade]:
    def answer(kind: ModelQueryKind) -> PrometheusQueryResult:
        return answers.get(f"{kind}@{window}") or PrometheusQueryResult(status="success", series=[])

    counts_map = _model_counts(answer(ModelQueryKind.COUNTS))
    if not counts_map:
        return []
    classes_map = _model_classes(answer(ModelQueryKind.CLASSES))
    first_passes_map = _model_first_passes(answer(ModelQueryKind.FIRST_PASSES))
    p50_map = _model_metric(answer(ModelQueryKind.INPUT_TOKENS_P50))
    p90_map = _model_metric(answer(ModelQueryKind.INPUT_TOKENS_P90))
    sec_sum_map = _model_metric(answer(ModelQueryKind.SECONDS_SUM))
    cost_sum_map = _model_metric(answer(ModelQueryKind.COST_SUM))

    rows: list[ModelGrade] = []
    for key in sorted(counts_map, key=lambda k: (_job_order(k[0]), k[1], k[2] or "")):
        job, model, route = key
        counts = counts_map[key]
        first_pass = first_passes_map[key] if _has_model_first_pass_rule(job) else None
        measure = measure_grade(
            attempts=counts.attempts, successes=counts.successes, first_pass=first_pass
        )
        hosted = _is_hosted_route(route, model)
        task = _WORKFLOW_TASK.get(job, job)
        context_window = int(settings.ai.for_task(task).context_window)
        raw_classes = classes_map.get(key, {})
        top_classes = [
            ClassCount(failure_class=name, attempts=attempts)
            for name, attempts in sorted(raw_classes.items(), key=lambda item: (-item[1], item[0]))[
                :TOP_CLASSES
            ]
        ]
        p50 = p50_map.get(key)
        p90 = p90_map.get(key)
        sec_per_ok = _per_success(sec_sum_map.get(key), measure.successes)
        raw_cost_micros = cost_sum_map.get(key)
        cost_per_ok = (
            round((raw_cost_micros / 1_000_000) / measure.successes, 6)
            if raw_cost_micros is not None and measure.successes
            else None
        )
        rec = _recommend_model_tier(
            model,
            route,
            hosted=hosted,
            context_window=context_window,
            measure=measure,
            input_tokens_p90=p90,
            class_counts=raw_classes,
            top_classes=top_classes,
        )
        rows.append(
            ModelGrade(
                job=job,
                model=model,
                route=route,
                hosted=hosted,
                context_window=context_window,
                measure=measure,
                first_pass_ratio=share(first_pass, measure.attempts)
                if first_pass is not None
                else None,
                top_classes=top_classes,
                input_tokens_p50=p50,
                input_tokens_p90=p90,
                seconds_per_success=sec_per_ok,
                cost_per_success=cost_per_ok,
                recommendation=rec,
            )
        )
    return rows


def _effort_order(effort: str) -> tuple[int, str]:
    return (
        (_EFFORT_ORDER.index(effort), effort)
        if effort in _EFFORT_ORDER
        else (len(_EFFORT_ORDER), effort)
    )


def _effort_counts(answer: PrometheusQueryResult) -> dict[_Key, dict[str, _Counts]]:
    grouped: dict[_Key, dict[str, _Counts]] = defaultdict(lambda: defaultdict(_Counts))
    for series in answer.series:
        raw = (series.labels.get("effort") or "").strip().casefold()
        effort = raw if raw in _VALID_EFFORTS else "none"
        grouped[_key(series.labels)][effort].add(series.labels, round(_number(series.value)))
    return grouped


def _build_effort_grades(counts_by_effort: Mapping[str, _Counts]) -> list[EffortGrade]:
    rows: list[EffortGrade] = []
    for effort in sorted(counts_by_effort, key=_effort_order):
        counts = counts_by_effort[effort]
        if counts.all_attempts == 0:
            continue
        rows.append(
            EffortGrade(
                effort=effort,
                measure=measure_grade(
                    attempts=counts.attempts, successes=counts.successes, first_pass=None
                ),
                all_attempts=counts.all_attempts,
                infra_attempts=counts.infra,
                infra_share=share(counts.infra, counts.all_attempts),
            )
        )
    return rows


def _branch_runs_of(labels: Mapping[str, str]) -> int:
    """The value of `branch_runs` of a series. A line without the field had one run (#11390)."""
    return int(labels.get("branch_runs") or 1)


def _branch_run_grade(runs: int, counts: _Counts, cost_usd: float) -> BranchRunGrade:
    successes = counts.all_successes
    return BranchRunGrade(
        branch_runs=runs,
        measure=measure_grade(
            attempts=counts.attempts, successes=counts.successes, first_pass=None
        ),
        all_attempts=counts.all_attempts,
        infra_attempts=counts.infra,
        cost_usd=cost_usd,
        cost_per_success=cost_usd / successes if successes else None,
    )


def _branch_run_grades(
    window: GradeWindow, answers: Mapping[str, PrometheusQueryResult]
) -> dict[_Key, list[BranchRunGrade]]:
    """The grade of each value of `branch_runs`, or no grade when no query asked for it."""
    counts: dict[_Key, dict[int, _Counts]] = defaultdict(lambda: defaultdict(_Counts))
    costs: dict[_Key, Counter[int]] = defaultdict(Counter)
    empty = PrometheusQueryResult(status="success", series=[])
    for series in answers.get(f"{BranchRunQueryKind.COUNTS}@{window}", empty).series:
        runs = _branch_runs_of(series.labels)
        counts[_key(series.labels)][runs].add(series.labels, round(_number(series.value)))
    for series in answers.get(f"{BranchRunQueryKind.COST_SUM}@{window}", empty).series:
        costs[_key(series.labels)][_branch_runs_of(series.labels)] += round(_number(series.value))
    return {
        key: [
            _branch_run_grade(runs, of_runs, costs[key][runs] / 1_000_000)
            for runs, of_runs in sorted(by_runs.items())
            if of_runs.all_attempts
        ]
        for key, by_runs in counts.items()
    }


def _engine_counts(answer: PrometheusQueryResult) -> dict[_Key, dict[str, _Counts]]:
    grouped: dict[_Key, dict[str, _Counts]] = defaultdict(lambda: defaultdict(_Counts))
    for series in answer.series:
        engine = (series.labels.get("engine") or "").strip().casefold()
        if engine:
            grouped[_key(series.labels)][engine].add(series.labels, round(_number(series.value)))
    return grouped


def _engine_first_passes(answer: PrometheusQueryResult) -> dict[_Key, Counter[str]]:
    passes: dict[_Key, Counter[str]] = defaultdict(Counter)
    for series in answer.series:
        engine = (series.labels.get("engine") or "").strip().casefold()
        job = series.labels.get("roadmap_job", "")
        if engine and _has_model_first_pass_rule(job) and series.labels.get("first_pass") == "true":
            passes[_key(series.labels)][engine] += round(_number(series.value))
    return passes


def _engine_metric_totals(answer: PrometheusQueryResult) -> dict[_Key, dict[str, float]]:
    totals: dict[_Key, dict[str, float]] = defaultdict(dict)
    for series in answer.series:
        engine = (series.labels.get("engine") or "").strip().casefold()
        if engine:
            key = _key(series.labels)
            totals[key][engine] = totals[key].get(engine, 0.0) + _number(series.value)
    return totals


def _build_engine_grades(
    counts_by_engine: Mapping[str, _Counts],
    first_passes: Mapping[str, int],
    tokens_by_engine: Mapping[str, float],
    seconds_by_engine: Mapping[str, float],
    repo: str | None,
    plan_outcomes_by_engine: Mapping[tuple[str, str], PlanOutcomeSummary] | None,
) -> list[EngineGrade]:
    rows: list[EngineGrade] = []
    repo_key = (repo or "").casefold()
    for engine in sorted(counts_by_engine):
        counts = counts_by_engine[engine]
        if counts.all_attempts == 0:
            continue
        fp = first_passes.get(engine, 0)
        summary = (
            plan_outcomes_by_engine.get((repo_key, engine))
            if plan_outcomes_by_engine is not None
            else None
        )
        rows.append(
            EngineGrade(
                engine=engine,
                measure=measure_grade(
                    attempts=counts.attempts,
                    successes=counts.successes,
                    first_pass=fp,
                ),
                all_attempts=counts.all_attempts,
                infra_attempts=counts.infra,
                infra_share=share(counts.infra, counts.all_attempts),
                first_pass_ratio=share(fp, counts.attempts),
                plans_that_build=summary.plans_that_build if summary is not None else None,
                tokens_per_success=_per_success(tokens_by_engine.get(engine), counts.all_successes),
                seconds_per_success=_per_success(
                    seconds_by_engine.get(engine), counts.all_successes
                ),
            )
        )
    return rows


def build_grade_report(
    window: GradeWindow,
    repo: RepoRef | None,
    loki_url: str,
    answers: Mapping[str, PrometheusQueryResult],
    verdicts: VerdictRead | None = None,
    *,
    verdict_error: str | None = None,
    judge_outcomes: JudgeOutcomeRead | None = None,
    plan_outcomes: Mapping[str, PlanOutcomeSummary] | None = None,
    plan_outcomes_by_engine: Mapping[tuple[str, str], PlanOutcomeSummary] | None = None,
    by_model: bool = False,
    by_effort: bool = False,
    baselines: Mapping[tuple[str, str], HistoryBaseline] | None = None,
) -> GradeReport:
    """The report from the answer of each planned query, by the key of the query, and the
    verdicts of the bot pull requests when the report read them."""
    parsed = _parse(window, answers)
    keys = _row_keys(parsed, repo, verdicts, judge_outcomes)
    folded_plan_outcomes = (
        {k.casefold(): v for k, v in plan_outcomes.items()} if plan_outcomes is not None else None
    )
    folded_engine_outcomes = (
        {(r.casefold(), e.casefold()): v for (r, e), v in plan_outcomes_by_engine.items()}
        if plan_outcomes_by_engine is not None
        else None
    )
    settings = load_settings() if by_model else None
    model_rows = _build_model_rows(window, answers, settings) if settings is not None else []
    efforts_by_key = (
        _effort_counts(
            answers.get(f"{EffortQueryKind.COUNTS}@{window}")
            or PrometheusQueryResult(status="success", series=[])
        )
        if by_effort
        else {}
    )
    branch_runs_by_key = _branch_run_grades(window, answers)
    engines_by_key = _engine_counts(
        answers.get(f"{EngineQueryKind.COUNTS}@{window}")
        or PrometheusQueryResult(status="success", series=[])
    )
    engine_fp = _engine_first_passes(
        answers.get(f"{EngineQueryKind.FIRST_PASSES}@{window}")
        or PrometheusQueryResult(status="success", series=[])
    )
    engine_tokens = _engine_metric_totals(
        answers.get(f"{EngineQueryKind.TOKENS_SUM}@{window}")
        or PrometheusQueryResult(status="success", series=[])
    )
    engine_seconds = _engine_metric_totals(
        answers.get(f"{EngineQueryKind.SECONDS_SUM}@{window}")
        or PrometheusQueryResult(status="success", series=[])
    )
    last_jev = read_last_jev_eval_score()
    jev_score = last_jev.score if last_jev is not None else None
    workflow_rows = [
        _workflow(
            key,
            parsed,
            verdicts,
            judge_outcomes,
            folded_plan_outcomes,
            efforts=_build_effort_grades(efforts_by_key.get(key, {})),
            branch_runs=branch_runs_by_key.get(key, ()),
            engines=_build_engine_grades(
                engines_by_key.get(key, {}),
                engine_fp.get(key, {}),
                engine_tokens.get(key, {}),
                engine_seconds.get(key, {}),
                key[1],
                folded_engine_outcomes,
            ),
            baseline=(
                baselines.get((key[0], (key[1] or "").casefold()))
                if baselines is not None
                else None
            ),
            jev_score=jev_score,
        )
        for key in keys
    ]
    return GradeReport(
        window=window,
        repo=repo.display if repo is not None else None,
        loki_url=loki_url,
        workflows=workflow_rows,
        models=model_rows,
        verdict_bot=verdicts.bot if verdicts is not None else None,
        verdict_partial_score=verdicts.partial_score if verdicts is not None else None,
        verdict_error=verdict_error,
        evaluation_causes={
            row.job if row.repo is None else f"{row.job} {row.repo}": row.cause_shares
            for row in workflow_rows
            if row.cause_shares
        },
    )


def plan_verdict_search(
    window: GradeWindow, repo: RepoRef | None, now: datetime | None = None
) -> str | None:
    """The GitHub search of the bot pull requests of the window; None with no
    `service.github_app.slug`, as then there is no bot."""
    slug = load_settings().service.github_app.slug
    if not slug:
        return None
    return verdict_search(window, repo, slug, now or datetime.now(UTC))


def _read_verdicts(search: str, since: datetime) -> VerdictRead:
    """The bot pull requests that `search` finds, read through the GitHub session. The verdicts
    count the pull requests opened at `since` or later."""
    from devops_cli.github.session import get_github_session

    settings = load_settings()
    return VerdictRead(
        bot=settings.service.github_app.bot_login or "",
        partial_score=settings.roadmap.verdict_partial_score,
        pulls=read_bot_pulls(get_github_session().client, search),
        opened_since=since,
    )


def _format_duration(seconds: int) -> str:
    """Format `seconds` as an integer LogQL range duration."""
    if seconds % 3600 == 0:
        return f"{seconds // 3600}h"
    if seconds % 60 == 0:
        return f"{seconds // 60}m"
    return f"{seconds}s"


def _utc_stamp(moment: datetime) -> str:
    """Format `moment` as RFC 3339 UTC for Loki's `time` parameter."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_series_limit(exc: ServiceRequestError) -> bool:
    """Whether `exc` reports Loki's HTTP 400 series-count limit."""
    return exc.status_code == _HTTP_BAD_REQUEST and _SERIES_LIMIT_ERROR in str(exc).casefold()


def _sum_query_results(
    left: PrometheusQueryResult, right: PrometheusQueryResult
) -> PrometheusQueryResult:
    """Sum two disjoint count query vectors by series label set."""
    totals: dict[tuple[tuple[str, str], ...], float] = defaultdict(float)
    labels_by_key: dict[tuple[tuple[str, str], ...], dict[str, str]] = {}
    for part in (left, right):
        for series in part.series:
            key = tuple(sorted(series.labels.items()))
            labels_by_key.setdefault(key, dict(series.labels))
            totals[key] += _number(series.value)
    merged = [
        PrometheusSeries(
            labels=labels_by_key[key],
            value=str(int(total)) if total.is_integer() else repr(total),
        )
        for key, total in totals.items()
    ]
    return PrometheusQueryResult(status=left.status, series=merged)


def _query_count_split(
    kind: GradeQueryKind | EffortQueryKind | EngineQueryKind,
    span_seconds: int,
    repo: RepoRef | None,
    loki_url: str,
    *,
    end: datetime,
    duration_text: str | None = None,
    eval_at: str | None = None,
) -> PrometheusQueryResult:
    """Run a count query, recursively halving its window down to `1h` on series-limit 400s."""
    expr = _query_expr_for(kind, duration_text or _format_duration(span_seconds), repo)
    try:
        return query_loki_metrics([expr], loki_url, at=eval_at)[0]
    except ServiceRequestError as exc:
        left_seconds = span_seconds // 2
        right_seconds = span_seconds - left_seconds
        if (
            not _is_series_limit(exc)
            or left_seconds < _MIN_SPLIT_SECONDS
            or right_seconds < _MIN_SPLIT_SECONDS
        ):
            raise
        first_end = end - timedelta(seconds=right_seconds)
        first = _query_count_split(
            kind, left_seconds, repo, loki_url, end=first_end, eval_at=_utc_stamp(first_end)
        )
        second = _query_count_split(
            kind, right_seconds, repo, loki_url, end=end, eval_at=_utc_stamp(end)
        )
        return _sum_query_results(first, second)


def _query_all(
    queries: Sequence[GradeQuery], repo: RepoRef | None, loki_url: str, *, end: datetime
) -> dict[str, PrometheusQueryResult]:
    """Execute planned grade queries, splitting rejected count queries by half-window."""
    answers: dict[str, PrometheusQueryResult] = {}
    for query in queries:
        if (
            isinstance(query.kind, EffortQueryKind)
            or (
                isinstance(query.kind, EngineQueryKind)
                and query.kind in (EngineQueryKind.COUNTS, EngineQueryKind.FIRST_PASSES)
            )
            or (isinstance(query.kind, GradeQueryKind) and query.kind in _COUNT_KINDS)
        ):
            span_seconds = int(query.window.span.total_seconds())
            answers[query.key] = _query_count_split(
                query.kind,
                span_seconds,
                repo,
                loki_url,
                end=end,
                duration_text=query.window.value,
            )
        else:
            answers[query.key] = query_loki_metrics([query.expr], loki_url)[0]
    return answers


def _has_judge_attempts(window: GradeWindow, answers: Mapping[str, PrometheusQueryResult]) -> bool:
    parsed = _parse(window, answers)
    return any(
        job == RoadmapJob.REFINE_JUDGE and counts.all_attempts > 0
        for (job, _), counts in parsed.counts[window].items()
    )


def _has_stage_attempts(window: GradeWindow, answers: Mapping[str, PrometheusQueryResult]) -> bool:
    parsed = _parse(window, answers)
    return any(
        job == RoadmapJob.STAGE and counts.all_attempts > 0
        for (job, _), counts in parsed.counts[window].items()
    )


def grade_report(
    window: GradeWindow,
    repo: RepoRef | None,
    loki_url: str,
    *,
    now: datetime | None = None,
    reads: GraphQLReads | None = None,
    by_model: bool = False,
    by_effort: bool = False,
    by_branch_runs: bool = False,
    prometheus_url: str | None = None,
) -> GradeReport:
    """Send the planned queries to Loki, read the verdicts of the bot pull requests from GitHub
    when a bot is set, and build the report."""
    at = now or datetime.now(UTC)
    queries = plan_grade_queries(
        window, repo, by_model=by_model, by_effort=by_effort, by_branch_runs=by_branch_runs
    )
    answers = _query_all(queries, repo, loki_url, end=at)
    search = plan_verdict_search(window, repo, at)
    verdicts: VerdictRead | None = None
    verdict_error: str | None = None
    if search is not None:
        try:
            verdicts = _read_verdicts(search, at - window.span)
        except GitHubUnreadError as exc:
            verdict_error = str(exc)
    judge_outcomes: JudgeOutcomeRead | None = None
    if _has_judge_attempts(window, answers):
        try:
            judge_outcomes = read_judge_outcomes(
                window.span,
                repo,
                loki_url,
                end=at,
                selector=RESULT_LINE_SELECTOR,
                line_prefix=LINE_PREFIX,
                reads=reads,
            )
        except GitHubUnreadError as exc:
            if verdict_error is None:
                verdict_error = str(exc)
    plan_outcomes: dict[str, PlanOutcomeSummary] | None = None
    engine_plan_outcomes: dict[tuple[str, str], PlanOutcomeSummary] | None = None
    if verdicts is not None and _has_stage_attempts(window, answers):
        stages, impls = read_plan_attempt_lines(window, repo, loki_url, end=at)
        plan_outcomes = plan_outcomes_by_repo(stages, impls, verdicts.pulls)
        engine_plan_outcomes = plan_outcomes_by_repo_and_engine(stages, impls, verdicts.pulls)
    resolved_prom = prometheus_url or load_settings().prometheus.url
    baselines = read_prometheus_baselines(resolved_prom, repo=repo) if resolved_prom else None
    return build_grade_report(
        window,
        repo,
        loki_url,
        answers,
        verdicts,
        verdict_error=verdict_error,
        judge_outcomes=judge_outcomes,
        plan_outcomes=plan_outcomes,
        plan_outcomes_by_engine=engine_plan_outcomes,
        by_model=by_model,
        by_effort=by_effort,
        baselines=baselines,
    )


def _number_text(value: float | None) -> str:
    return MESSAGES.roadmap.grades_none if value is None else f"{value:,.0f}"


def _ratio_text(value: float | None) -> str:
    return MESSAGES.roadmap.grades_none if value is None else f"{value:.2f}"


def _interval_text(measure: GradeMeasure) -> str:
    if measure.lower is None or measure.upper is None:
        return MESSAGES.roadmap.grades_none
    return f"[{measure.lower:.2f}, {measure.upper:.2f}]"


def _range_text(measure: GradeMeasure) -> str:
    if measure.range_low is None or measure.range_high is None:
        return MESSAGES.roadmap.grades_none
    return f"{measure.range_low}–{measure.range_high}"


def _trend_text(trend: WindowGrade) -> str:
    return f"{trend.measure.successes}/{trend.measure.attempts}"


def _jev_score_text(row: WorkflowGrade) -> str:
    if row.job != RoadmapJob.JEV:
        return MESSAGES.roadmap.grades_none
    if row.jev_score is None:
        return MESSAGES.roadmap.grades_none_word
    return f"{row.jev_score:.2f}"


def _cells(row: WorkflowGrade) -> list[str]:
    measure = row.measure
    return [
        row.job,
        row.repo or MESSAGES.roadmap.grades_none,
        str(measure.attempts),
        str(measure.successes),
        _ratio_text(measure.ratio),
        _interval_text(measure),
        str(measure.grade),
        _jev_score_text(row),
        str(measure.point_grade or MESSAGES.roadmap.grades_none),
        _range_text(measure),
        _ratio_text(row.first_pass_ratio),
        _ratio_text(row.infra_share),
        *(_trend_text(trend) for trend in row.trend),
    ]


def _table(rows: Sequence[list[str]]) -> list[str]:
    widths = [max(len(row[column]) for row in rows) for column in range(len(rows[0]))]
    return [
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    ]


def _efficiency_text(efficiency: Efficiency) -> str:
    return MESSAGES.roadmap.grades_efficiency.format(
        work=efficiency.work,
        tokens_p50=_number_text(efficiency.tokens_p50),
        tokens_p90=_number_text(efficiency.tokens_p90),
        tokens_max=_number_text(efficiency.tokens_max),
        tokens_success=_number_text(efficiency.tokens_per_success),
        seconds_p50=_number_text(efficiency.seconds_p50),
        seconds_p90=_number_text(efficiency.seconds_p90),
        seconds_max=_number_text(efficiency.seconds_max),
        seconds_success=_number_text(efficiency.seconds_per_success),
    )


def _version_detail_lines(version: VersionGrade) -> list[str]:
    texts = MESSAGES.roadmap
    lines = [
        texts.grades_version.format(
            version=version.version,
            successes=version.measure.successes,
            attempts=version.measure.attempts,
            ratio=_ratio_text(version.measure.ratio),
            interval=_interval_text(version.measure),
            all_attempts=version.all_attempts,
            infra=version.infra_attempts,
            infra_share=_ratio_text(version.infra_share),
        )
    ]
    if version.tool_rates:
        vrates = ", ".join(
            f"{item.tool} {_ratio_text(item.rate)} ({item.errors}/{item.tool_calls})"
            for item in version.tool_rates
        )
        lines.append(texts.grades_version_tool_rates.format(version=version.version, rates=vrates))
    return lines


def _top_failing_tools_line(top_failing_tools: Sequence[ToolErrorRate]) -> str:
    parts: list[str] = []
    for item in top_failing_tools:
        err_cls = ", ".join(f"{c.error_class} {c.errors}" for c in item.error_classes) or "none"
        att_cls = (
            ", ".join(f"{c.failure_class} {c.attempts}" for c in item.attempt_classes) or "none"
        )
        parts.append(f"{item.tool} {item.errors} ({err_cls}; failure classes: {att_cls})")
    return MESSAGES.roadmap.grades_failing_tools.format(tools="; ".join(parts))


def _plan_outcome_line(po: PlanOutcomeSummary) -> str:
    return MESSAGES.roadmap.grades_plan_outcome.format(
        built=po.plans_that_build,
        decided=po.plans_that_build + po.failures,
        attempts=po.attempts,
        prs=po.plan_pull_requests,
        failures=po.failures,
        open=po.open,
        tokens=po.tokens,
    )


def _cause_shares_lines(cause_shares: Sequence[CauseShare]) -> list[str]:
    if not cause_shares:
        return []
    causes = ", ".join(f"{item.cause} {item.share:.2f} ({item.count})" for item in cause_shares)
    return [MESSAGES.roadmap.grades_causes.format(causes=causes)]


def _signal_lines(row: WorkflowGrade) -> list[str]:
    texts = MESSAGES.roadmap
    signal_texts = {
        GradeSignal.BROKEN: texts.grades_signal_broken.format(attempts=BROKEN_ATTEMPTS),
        GradeSignal.INFRA: texts.grades_signal_infra.format(
            share=INFRA_SHARE, attempts=INFRA_ATTEMPTS
        ),
        GradeSignal.UNDER_NORMAL: texts.grades_signal_under_normal.format(
            ratio=_ratio_text(row.measure.ratio),
            limit=_ratio_text(
                row.history_baseline.pchart_lower_7d if row.history_baseline else None
            ),
            baseline=_ratio_text(
                row.history_baseline.baseline_ratio_28d if row.history_baseline else None
            ),
        ),
        GradeSignal.EFFICIENCY: texts.grades_signal_efficiency.format(
            metrics=", ".join(row.efficiency_signals) or "resources",
            detail=(
                "7 d median exceeds 28 d p90."
                if row.history_baseline and row.history_baseline.ready
                else "7 d median is 25% or more above the 28 d median."
            ),
        ),
    }
    return [signal_texts[signal] for signal in row.signals]


def _failure_detail_lines(row: WorkflowGrade) -> list[str]:
    texts = MESSAGES.roadmap
    lines: list[str] = []
    if row.tool_rates:
        rates = ", ".join(
            f"{item.tool} {_ratio_text(item.rate)} ({item.errors}/{item.tool_calls})"
            for item in row.tool_rates
        )
        lines.append(texts.grades_tool_rates.format(rates=rates))
    if row.top_failing_tools:
        lines.append(_top_failing_tools_line(row.top_failing_tools))
    if row.top_classes:
        classes = ", ".join(f"{item.failure_class} {item.attempts}" for item in row.top_classes)
        lines.append(texts.grades_classes.format(classes=classes))
    if row.failed_checks:
        checks = ", ".join(f"{item.check} {item.attempts}" for item in row.failed_checks)
        lines.append(texts.grades_failed_checks.format(checks=checks))
    lines.extend(_cause_shares_lines(row.cause_shares))
    return lines


def _details(row: WorkflowGrade) -> list[str]:
    texts = MESSAGES.roadmap
    lines = [
        texts.grades_row.format(
            job=row.job,
            repo=row.repo or texts.grades_none,
            grade=row.measure.grade,
            name=grade_policy(row.measure.grade).name,
            action=row.action,
        ),
        *_failure_detail_lines(row),
    ]
    if row.all_attempts:
        lines.append(
            texts.grades_all_attempts.format(
                attempts=row.all_attempts,
                ratio=_ratio_text(row.all_ratio),
                infra=row.infra_attempts,
            )
        )
    if row.drafts_pending:
        lines.append(texts.grades_drafts_pending.format(drafts=row.drafts_pending))
    if row.judge_verdicts is not None:
        lines.append(
            texts.grades_judge_verdicts.format(
                approved=row.judge_verdicts.approved,
                refused=row.judge_verdicts.refused,
                held=row.judge_verdicts.held,
                not_held=row.judge_verdicts.not_held,
                open=row.judge_verdicts.open,
            )
        )
    if row.plan_outcome is not None:
        lines.append(_plan_outcome_line(row.plan_outcome))
    for version in row.versions:
        lines.extend(_version_detail_lines(version))
    if row.efficiency is not None:
        lines.append(_efficiency_text(row.efficiency))
    lines.extend(_signal_lines(row))
    return lines


def _model_section(report: GradeReport) -> list[str]:
    if not report.models:
        return []
    texts = MESSAGES.roadmap
    header = [
        texts.grades_column_job,
        texts.grades_column_model,
        texts.grades_column_route,
        texts.grades_column_tier,
        texts.grades_column_window,
        texts.grades_column_attempts,
        texts.grades_column_ratio,
        texts.grades_column_interval,
        texts.grades_column_first_pass,
        texts.grades_column_input_p50,
        texts.grades_column_input_p90,
        texts.grades_column_sec_success,
        texts.grades_column_cost_success,
        texts.grades_column_recommendation,
    ]
    rows: list[list[str]] = []
    rec_lines: list[str] = []
    for row in report.models:
        rec_label = row.recommendation.label if row.recommendation else texts.grades_none
        rows.append(
            [
                row.job,
                row.model,
                row.route or texts.grades_none,
                texts.grades_tier_hosted if row.hosted else texts.grades_tier_local,
                str(row.context_window),
                str(row.measure.attempts),
                _ratio_text(row.measure.ratio),
                _interval_text(row.measure),
                _ratio_text(row.first_pass_ratio),
                _number_text(row.input_tokens_p50),
                _number_text(row.input_tokens_p90),
                texts.grades_none
                if row.seconds_per_success is None
                else f"{row.seconds_per_success:.1f}",
                texts.grades_none
                if row.cost_per_success is None
                else f"${row.cost_per_success:.4f}",
                rec_label,
            ]
        )
        if row.recommendation is not None:
            cls_text = (
                ", ".join(f"{c.failure_class} {c.attempts}" for c in row.recommendation.top_classes)
                or texts.grades_none
            )
            rec_lines.append(
                texts.grades_model_recommendation.format(
                    job=row.job,
                    model=row.model,
                    label=row.recommendation.label,
                    attempts=row.recommendation.attempts,
                    interval=_interval_text(row.measure),
                    window=row.recommendation.context_window,
                    classes=cls_text,
                )
            )
    title = texts.grades_models_title.format(window=report.window)
    out = ["", title, "", *_table([header, *rows])]
    if rec_lines:
        out += ["", *rec_lines]
    return out


def _effort_section(report: GradeReport) -> list[str]:
    effort_rows = [(row.job, row.repo, entry) for row in report.workflows for entry in row.efforts]
    if not effort_rows:
        return []
    texts = MESSAGES.roadmap
    header = [
        texts.grades_column_job,
        texts.grades_column_repo,
        texts.grades_column_effort,
        texts.grades_column_attempts,
        texts.grades_column_successes,
        texts.grades_column_ratio,
        texts.grades_column_interval,
    ]
    table_rows = [
        [
            job,
            repo or texts.grades_none,
            entry.effort,
            str(entry.measure.attempts),
            str(entry.measure.successes),
            _ratio_text(entry.measure.ratio),
            _interval_text(entry.measure),
        ]
        for job, repo, entry in effort_rows
    ]
    title = texts.grades_efforts_title.format(window=report.window)
    return ["", title, "", *_table([header, *table_rows])]


def _branch_runs_section(report: GradeReport) -> list[str]:
    rows = [(row.job, row.repo, entry) for row in report.workflows for entry in row.branch_runs]
    if not rows:
        return []
    texts = MESSAGES.roadmap
    header = [
        texts.grades_column_job,
        texts.grades_column_repo,
        texts.grades_column_branch_runs,
        texts.grades_column_attempts,
        texts.grades_column_successes,
        texts.grades_column_ratio,
        texts.grades_column_interval,
        texts.grades_column_cost,
        texts.grades_column_cost_success,
    ]
    table_rows = [
        [
            job,
            repo or texts.grades_none,
            str(entry.branch_runs),
            str(entry.measure.attempts),
            str(entry.measure.successes),
            _ratio_text(entry.measure.ratio),
            _interval_text(entry.measure),
            f"${entry.cost_usd:.4f}",
            texts.grades_none
            if entry.cost_per_success is None
            else f"${entry.cost_per_success:.4f}",
        ]
        for job, repo, entry in rows
    ]
    title = texts.grades_branch_runs_title.format(window=report.window)
    return ["", title, "", *_table([header, *table_rows])]


def _engine_section(report: GradeReport) -> list[str]:
    engine_rows = [(row.job, row.repo, entry) for row in report.workflows for entry in row.engines]
    if not engine_rows:
        return []
    texts = MESSAGES.roadmap
    header = [
        texts.grades_column_job,
        texts.grades_column_repo,
        texts.grades_column_engine,
        texts.grades_column_grade,
        texts.grades_column_attempts,
        texts.grades_column_successes,
        texts.grades_column_ratio,
        texts.grades_column_interval,
        texts.grades_column_first_pass,
        texts.grades_column_plans_build,
        texts.grades_column_tokens_success,
        texts.grades_column_sec_success,
        texts.grades_column_infra,
    ]
    table_rows = [
        [
            job,
            repo or texts.grades_none,
            entry.engine,
            str(entry.measure.grade),
            str(entry.measure.attempts),
            str(entry.measure.successes),
            _ratio_text(entry.measure.ratio),
            _interval_text(entry.measure),
            _ratio_text(entry.first_pass_ratio),
            (
                str(entry.plans_that_build)
                if entry.plans_that_build is not None
                else texts.grades_none
            ),
            _number_text(entry.tokens_per_success),
            _number_text(entry.seconds_per_success),
            _ratio_text(entry.infra_share),
        ]
        for job, repo, entry in engine_rows
    ]
    title = texts.grades_engines_title.format(window=report.window)
    return ["", title, "", *_table([header, *table_rows])]


def render_grade_report(report: GradeReport) -> str:
    """The report as text: one table line for each workflow and repository, then the details of
    each row that has attempts."""
    texts = MESSAGES.roadmap
    header = [
        texts.grades_column_job,
        texts.grades_column_repo,
        texts.grades_column_attempts,
        texts.grades_column_successes,
        texts.grades_column_ratio,
        texts.grades_column_interval,
        texts.grades_column_grade,
        texts.grades_column_score,
        texts.grades_column_point,
        texts.grades_column_range,
        texts.grades_column_first_pass,
        texts.grades_column_infra,
        *(texts.grades_column_trend.format(window=window) for window in TREND_WINDOWS),
    ]
    lines = [
        texts.grades_title.format(
            window=report.window,
            repo=report.repo or texts.grades_all_repos,
            url=report.loki_url,
        ),
        "",
        *_table([header, *(_cells(row) for row in report.workflows)]),
    ]
    for row in report.workflows:
        if (
            row.all_attempts
            or any(trend.all_attempts for trend in row.trend)
            or row.judge_verdicts is not None
            or row.plan_outcome is not None
        ):
            lines += ["", *_details(row)]
    lines += _effort_section(report)
    lines += _branch_runs_section(report)
    lines += _engine_section(report)
    lines += _model_section(report)
    lines += _verdict_lines(report)
    return "\n".join(lines) + "\n"


def _verdict_cell(grade: VerdictGrade, verdict: Verdict) -> str:
    return f"{grade.counts[verdict]} ({_ratio_text(grade.shares[verdict])})"


def _verdict_lines(report: GradeReport) -> list[str]:
    """The verdicts of the bot pull requests: one table line for each stage and implement row,
    with the attempt ratio `p` of the row beside the verdict score."""
    texts = MESSAGES.roadmap
    if report.verdict_error is not None:
        return ["", texts.grades_verdicts_error.format(reason=report.verdict_error)]
    if report.verdict_bot is None:
        return ["", texts.grades_verdicts_unread]
    header = [
        texts.grades_column_job,
        texts.grades_column_repo,
        texts.grades_column_ratio,
        texts.grades_column_pulls,
        texts.grades_column_open,
        texts.grades_column_unscored,
        texts.grades_column_mergeable,
        texts.grades_column_needs_fix,
        texts.grades_column_discard_plan,
        texts.grades_column_discard_implementation,
        texts.grades_column_issue_changed,
        texts.grades_column_score,
    ]
    rows = [
        [
            row.job,
            row.repo or texts.grades_none,
            _ratio_text(row.measure.ratio),
            str(row.verdicts.pulls),
            str(row.verdicts.open),
            str(row.verdicts.unscored),
            *(_verdict_cell(row.verdicts, verdict) for verdict in Verdict),
            _ratio_text(row.verdicts.score),
        ]
        for row in report.workflows
        if row.verdicts is not None
    ]
    title = texts.grades_verdicts_title.format(
        bot=report.verdict_bot, window=report.window, partial=report.verdict_partial_score
    )
    return ["", title, "", *_table([header, *rows])]


__all__ = [
    "BROKEN_ATTEMPTS",
    "INFRA_ATTEMPTS",
    "INFRA_SHARE",
    "ITEM_FIELDS",
    "MIN_VERSION_ATTEMPTS",
    "RESULT_LINES",
    "RESULT_LINE_SELECTOR",
    "TOP_CLASSES",
    "TREND_WINDOWS",
    "BranchRunGrade",
    "BranchRunQueryKind",
    "CauseShare",
    "ClassCount",
    "Efficiency",
    "EffortGrade",
    "EffortQueryKind",
    "EngineGrade",
    "EngineQueryKind",
    "FailedCheckCount",
    "GradeBy",
    "GradeQuery",
    "GradeQueryKind",
    "GradeReport",
    "GradeSignal",
    "GradeWindow",
    "HistoryBaseline",
    "ModelGrade",
    "ModelQueryKind",
    "ModelRecommendation",
    "PlanOutcomeSummary",
    "ToolErrorClassCount",
    "ToolErrorRate",
    "VerdictRead",
    "VersionGrade",
    "WindowGrade",
    "WorkflowGrade",
    "build_grade_report",
    "count_label",
    "grade_report",
    "parse_prometheus_baselines",
    "plan_funnel",
    "plan_grade_queries",
    "plan_outcome",
    "plan_prometheus_baseline_query",
    "plan_verdict_search",
    "read_prometheus_baselines",
    "render_grade_report",
    "stage_plan_query",
]
