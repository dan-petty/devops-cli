"""The data of a project review, `data.json` (#4686, #4692): its window, each fact with its source
and section, the disagreements of the catalog and the reads of the collection.

A fact holds its section, its value, its unit, the size of its sample (`n`), the reader that gave
it, the exact query, the time of the read and how the read ended. A fact that has no value says
why in `reason`. The JSON Schema of `ReviewData` is the exported schema of `data.json`, and the
command writes it beside the data as `data.schema.json`.
"""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, model_validator

from devops_cli.ai.client.structured import StructuredReply
from devops_cli.lang import MESSAGES

SCHEMA_VERSION: Final = 2
DATA_FILENAME: Final = "data.json"
SCHEMA_FILENAME: Final = "data.schema.json"
STAGE_SLO: Final = "roadmap-service/stage"


class WindowKind(StrEnum):
    """What the person named: two version tags, one ISO week, or two times."""

    VERSION = "version"
    WEEK = "week"
    PERIOD = "period"


class FactStatus(StrEnum):
    """How the read of a fact ended."""

    OK = "ok"
    EXPIRED = "expired"
    SKIPPED = "skipped"
    ERROR = "error"


class ReviewWindow(BaseModel):
    """The half-open window of a review: the base commit and the start time are out, and the head
    commit and the end time are in."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: WindowKind = Field(description="Two version tags, one ISO week, or two times.")
    id: str = Field(description="The id of the window, safe for a URL and a key.")
    base_sha: str = Field(description="The base commit. Its changes are out of the window.")
    head_sha: str = Field(description="The head commit. Its changes are in the window.")
    start: AwareDatetime = Field(description="The start time, in UTC. It is out of the window.")
    end: AwareDatetime = Field(description="The end time, in UTC. It is in the window.")
    previous_id: str | None = Field(
        description="The id of the window before, of the same kind and length, or null."
    )


class Fact(BaseModel):
    """One fact of the window, with where and when it was read."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(
        description=(
            "The id of the fact, as `<source>.<name>`; `functional.change` names its kind "
            "there and its fallback source in `source`."
        )
    )
    section: str = Field(description="The section of the review: `changes` for a git fact.")
    value: JsonValue = Field(description="The value: a number, a mapping or a list of rows.")
    unit: str = Field(description="The unit of the value.")
    n: int | None = Field(description="The number of items that give the value, or null.")
    source: str = Field(
        description=(
            "The reader: `git`, `lizard`, `functional`, `changelog`, `subjects`, "
            "`pull_requests`, `listing`, `github`, `github_runs`, `prometheus`, `loki` or "
            "`openspec`."
        )
    )
    query: str = Field(description="The exact command or query that the reader ran.")
    definition: str = Field(description="What the value counts.")
    read_at: AwareDatetime = Field(description="The time of the read.")
    status: FactStatus = Field(description="How the read ended.")
    reason: str = Field(default="", description="Why a fact that is not ok has no value.")

    @model_validator(mode="after")
    def _reason_when_not_ok(self) -> Self:
        if self.status is not FactStatus.OK and not self.reason:
            raise ValueError(MESSAGES.roadmap.review_fact_needs_reason.format(status=self.status))
        return self


class Disagreement(BaseModel):
    """Two facts of the catalog that must agree and do not: their relative difference is more
    than the tolerance of the pair."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(description="The id of the pair in the catalog.")
    left: str = Field(description="The id of the first fact.")
    right: str = Field(description="The id of the second fact.")
    left_value: float = Field(description="The value of the first fact.")
    right_value: float = Field(description="The value of the second fact.")
    difference: float = Field(description="|left - right| / max(|left|, |right|).")
    tolerance: float = Field(description="The largest relative difference of an agreement.")
    definition: str = Field(description="Why the two facts must agree.")


class Collection(BaseModel):
    """What the readers of the catalog asked for, and how long the collection took."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    reads: dict[str, int] = Field(
        default_factory=dict,
        description="The pages or queries that each reader kind asked for; a retry is not one.",
    )
    seconds: float = Field(default=0.0, description="The seconds of the catalog collection.")


class RepoReadiness(BaseModel):
    """The production readiness facts of one repository (#5537)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    repo: str = Field(description="The repository, as owner/name.")
    ref: str | None = Field(default=None, description="The branch or ref evaluated, or null.")
    facts: list[Fact] = Field(
        default_factory=list,
        description="The readiness facts of the repository in guideline order.",
    )


SloStatus = Literal["met", "at risk", "breached", "low sample"]


class QueriedNumber(BaseModel):
    """An SRE number alongside the PromQL query that backs it (#4714)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    value: float = Field(description="The numeric SRE value.")
    query: str = Field(description="The PromQL query for this value.")


class SloRow(BaseModel):
    """One row of the SLO table over the review window (#4714)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    slo: str = Field(description="SLO identifier (`<service>/<name>`).")
    service: str = Field(description="Service name from the Sloth spec.")
    name: str = Field(description="SLO name from the Sloth spec.")
    sli_definition: str = Field(description="Plain description of good vs. valid events.")
    objective: float = Field(description="Objective ratio in `(0, 1]`.")
    events: QueriedNumber = Field(description="Total valid events in the window.")
    bad_events: QueriedNumber = Field(description="Bad events in the window.")
    sli: QueriedNumber | None = Field(default=None, description="SLI ratio over the window.")
    budget: QueriedNumber = Field(description="Allowed bad events `(1 - objective) * events`.")
    budget_used: QueriedNumber = Field(
        description="Fraction of error budget consumed (`bad_events / budget`)."
    )
    budget_left: QueriedNumber = Field(description="Fraction of error budget remaining.")
    burn_rate: QueriedNumber | None = Field(
        default=None, description="Window burn rate (`error_ratio / (1 - objective)`)."
    )
    max_1h_burn_rate: QueriedNumber | None = Field(
        default=None, description="Maximum 1 h burn rate seen across the window."
    )
    status: SloStatus = Field(
        description="Status word: `met`, `at risk`, `breached`, or `low sample`."
    )

    @property
    def budget_reading(self) -> float | None:
        """The budget that is left. With no event the SLO has no SLI, and the full budget that the
        calculation gives is no reading."""
        return self.budget_left.value if self.sli is not None else None


class IncidentImpact(BaseModel):
    """Measured SLO impact recorded in an incident section (#4714)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    slo: str | None = Field(default=None, description="Primary affected SLO, when applicable.")
    sli: QueriedNumber | None = Field(default=None, description="SLI across the incident window.")
    budget_used: QueriedNumber | None = Field(
        default=None, description="Fraction of error budget consumed."
    )


class IncidentTimelineEntry(BaseModel):
    """One row of a T10 postmortem timeline table (`Time (UTC)`, `Event`) (#4714)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    time_utc: str = Field(description="UTC timestamp matching `YYYY-MM-DDTHH:MM:SSZ`.")
    event: str = Field(description="Description of the event.")
    source: str = Field(
        description="Origin: `alert`, `release`, `k8s_commit`, `revert`, or `error_log`."
    )


class IncidentActionItem(BaseModel):
    """One row of a T10 postmortem action-items table (#4714)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    item: str = Field(description="Action description.")
    type: str = Field(description="Prevent, detect, mitigate, or document.")
    owner_role: str = Field(description="Role responsible for completing the item.")
    issue: str = Field(description="Linked GitHub issue reference (`#<n>`) or intake candidate.")
    state: str = Field(description="Current item state, e.g. `open`.")


class IncidentSection(BaseModel):
    """Postmortem-style incident section triggered during the review window (#4714)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    summary: str = Field(description="Concise incident summary naming active triggers.")
    triggers: list[str] = Field(description="Triggers that fired.")
    impact: IncidentImpact = Field(description="SLI and budget impact.")
    timeline: list[IncidentTimelineEntry] = Field(
        default_factory=list, description="Chronological UTC timeline."
    )
    root_cause: str = Field(description="Observed or inferred root cause.")
    action_items: list[IncidentActionItem] = Field(
        default_factory=list, description="T10 follow-up action items."
    )
    error_log_reason: str | None = Field(
        default=None,
        description=(
            "Why the timeline holds no Loki error line: the review has no namespace to read, or "
            "the read of the namespace labels failed (#10852)."
        ),
    )


class ProjectNamespaces(BaseModel):
    """The namespaces of one review, resolved once before its first fact (#10853): the names of
    `roadmap.project_review.namespaces`, else the namespaces that carry the labels of the
    repository. With no names, `error` or `reason` tells why. The default holds no namespace, so
    a read with it reads no namespace."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    names: tuple[str, ...] = Field(default=(), description="The namespaces that the review reads.")
    error: str | None = Field(
        default=None, description="The error of the failed read of the namespace labels (#10854)."
    )
    reason: str | None = Field(default=None, description="Why the review has no namespace to read.")

    @model_validator(mode="after")
    def _one_state(self) -> Self:
        """Names, an error or a reason: never two of them."""
        if sum((bool(self.names), self.error is not None, self.reason is not None)) > 1:
            raise ValueError(MESSAGES.roadmap.review_namespaces_two_states)
        return self

    def missing(self, repo: str) -> str:
        """Why the review of `repo` reads no namespace: the error of the read, else the reason."""
        return self.error or self.reason or MESSAGES.roadmap.review_no_namespace.format(repo=repo)


GoldenSignalName = Literal["latency", "traffic", "errors", "saturation"]
ToilCategoryKey = Literal["waiting_items", "hand_steps", "retry_commands", "other"]


class LatencyPercentiles(BaseModel):
    """Latency percentiles with DESIGN C9 sample-size guards (`n < 100` omits p99, `n < 20` omits p95) (#7350)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    n: int = Field(description="Number of successful latency samples in the window.")
    p50: QueriedNumber | None = Field(default=None, description="50th percentile latency (s).")
    p95: QueriedNumber | None = Field(
        default=None, description="95th percentile latency (s), omitted when n < 20."
    )
    p95_reason: str = Field(default="", description="Reason when p95 is omitted.")
    p99: QueriedNumber | None = Field(
        default=None, description="99th percentile latency (s), omitted when n < 100."
    )
    p99_reason: str = Field(default="", description="Reason when p99 is omitted.")


class GoldenSignalFact(BaseModel):
    """One golden-signal fact of the Service in DESIGN C12(d) order (#7350)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    signal: GoldenSignalName = Field(
        description="Signal name: latency, traffic, errors, or saturation."
    )
    unit: str = Field(description="DESIGN C4/C12(d) unit: s, reqps, or percentunit.")
    source: str = Field(default="prometheus", description="Data source name.")
    query: str = Field(description="PromQL query naming {repo} and the review window.")
    value: float | None = Field(default=None, description="Scalar value (p50 for latency).")
    latency: LatencyPercentiles | None = Field(
        default=None, description="p50/p95/p99 breakdown when signal is latency."
    )
    reason: str = Field(default="", description="Reason when value is unavailable.")


class CapacityFact(BaseModel):
    """One Service capacity fact with use, request, limit lines and text headroom (DESIGN C12 f, #7350)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    resource: Literal["memory", "cpu"] = Field(description="Resource name: memory or cpu.")
    unit: str = Field(description="DESIGN C4 unit: bytes or short.")
    source: str = Field(default="prometheus", description="Data source name.")
    use: QueriedNumber | None = Field(default=None, description="Resource use over the window.")
    request: QueriedNumber | None = Field(default=None, description="Sum of container requests.")
    limit: QueriedNumber | None = Field(default=None, description="Sum of container limits.")
    headroom: str = Field(description="Human-readable headroom summary text.")


class ToilCategoryCount(BaseModel):
    """One weekly toil category count with explicit source and missing reason (never 0 when missing, #7350)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    category: ToilCategoryKey = Field(description="Toil category key.")
    label: str = Field(description="Display label (`Other` for other).")
    source: str = Field(description="Source that supplies this count.")
    count: int | None = Field(default=None, description="Observed count, or null when missing.")
    hours: float | None = Field(
        default=None, description="Estimated hours (`count * toil_minutes / 60`), or null."
    )
    reason: str = Field(default="", description="Reason when count or hours is missing.")


class ToilWeek(BaseModel):
    """One weekly stacked column of toil counts and estimated hours from zero (DESIGN C12 e, #7350)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    week: str = Field(description="ISO week label (`YYYY-Www`).")
    start_utc: str = Field(description="Week slice start (UTC).")
    end_utc: str = Field(description="Week slice end (UTC).")
    baseline: float = Field(
        default=0.0, description="Zero baseline for stacked columns (DESIGN C5/C12 e)."
    )
    categories: list[ToilCategoryCount] = Field(
        default_factory=list,
        description="Three tracked categories plus Other, in fixed order.",
    )
    total_hours: float | None = Field(
        default=None, description="Labeled sum of estimated category hours, or null when unset."
    )
    total_label: str = Field(default="", description="Formatted total label for the column.")
    estimate_label: str = Field(
        default="Estimate", description="Explicit projection/estimate label (DESIGN C12)."
    )
    hours_reason: str = Field(default="", description="Reason when hours cannot be computed.")


class ToilReview(BaseModel):
    """Weekly toil counts and estimated hours over the review window (#7350)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source: str = Field(
        default="github_and_inbox",
        description="Combined sources: devops roadmap inbox, listing pending_person_count, and trusted implement: retry comments.",
    )
    toil_minutes: float | None = Field(
        default=None, description="Configured `roadmap.project_review.toil_minutes`, or null."
    )
    hours_reason: str = Field(
        default="", description="Reason when `roadmap.project_review.toil_minutes` is unset."
    )
    estimate_label: str = Field(
        default="Estimate", description="Projection/estimate label for toil hours."
    )
    weeks: list[ToilWeek] = Field(default_factory=list, description="Weekly toil columns.")


class AlertSilenceFact(BaseModel):
    """One alert series evaluated against Alertmanager silences (#7350)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    alertname: str = Field(description="Alert name.")
    severity: str = Field(default="", description="Alert severity label.")
    firing_minutes: float = Field(description="Longest contiguous firing run in minutes.")
    uncovered_minutes: float = Field(
        description="Minutes of that run not covered by matching silences."
    )
    silence_ids: list[str] = Field(
        default_factory=list, description="IDs of matching Alertmanager silences."
    )
    triggered: bool = Field(description="Whether uncovered firing minutes met the trigger.")
    source: str = Field(
        default="prometheus_and_alertmanager", description="Source of alert evaluation."
    )


class SilenceReadFact(BaseModel):
    """Status and source of the Alertmanager silence read (`GET /api/v2/silences`) (#7350)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: FactStatus = Field(description="`ok`, `skipped`, or `error`.")
    source: str = Field(default="alertmanager", description="Data source name.")
    query: str = Field(
        default="GET /api/v2/silences", description="Endpoint path with no host name."
    )
    count: int | None = Field(default=None, description="Number of silences returned, or null.")
    reason: str = Field(default="", description="Reason when status is skipped or error.")


class SreReview(BaseModel):
    """Structured SLO table, 7-day stage SLI, golden signals, capacity, toil, silences, and optional incident section (#4714, #7350)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    slos: list[SloRow] = Field(default_factory=list, description="Evaluated SLO table rows.")
    unmeasured_slos: list[str] = Field(
        default_factory=list,
        description="Name of each SLO whose queries gave no series over the review window.",
    )
    stage_sli: QueriedNumber | None = Field(
        default=None, description="Stage SLI over the review window."
    )
    golden_signals: list[GoldenSignalFact] = Field(
        default_factory=list,
        description="Service golden signals in DESIGN C12(d) order: latency, traffic, errors, saturation.",
    )
    capacity: list[CapacityFact] = Field(
        default_factory=list,
        description="Service capacity facts (use, request, limit, headroom) for memory and cpu.",
    )
    toil: ToilReview | None = Field(
        default=None, description="Weekly toil counts and estimated hours (DESIGN C12 e)."
    )
    silences: SilenceReadFact | None = Field(
        default=None, description="Alertmanager silence read status and source."
    )
    alerts: list[AlertSilenceFact] = Field(
        default_factory=list,
        description="Evaluated alert runs with matching silence IDs and uncovered minutes.",
    )
    incident: IncidentSection | None = Field(
        default=None, description="Incident section when at least one trigger fires."
    )


class Statement(StructuredReply):
    """One structured statement emitted by the project review narrative model (#4726)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(description="Prose containing zero digits; numbers come from cited facts.")
    fact_ids: list[str] = Field(
        default_factory=list, description="Fact identifiers cited from `ReviewData.facts`."
    )
    issue_refs: list[int] = Field(
        default_factory=list, description="Issue numbers referenced in the review window."
    )


NarrativeKind = Literal["functional_change", "lead", "incident"]
NarrativeSource = Literal["model", "fallback"]


class NarrativeParagraph(BaseModel):
    """One rendered paragraph of the project review narrative (#4726)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: NarrativeKind = Field(description="Paragraph role: functional_change, lead, or incident.")
    text: str = Field(description="Final rendered prose including verified numbers and labels.")
    statements: list[Statement] = Field(
        default_factory=list, description="Structured model statements backing the paragraph."
    )
    source: NarrativeSource = Field(description="Whether prose came from the model or fallback.")
    model_name: str = Field(default="", description="Configured model name when source is model.")


class ReviewNarrative(BaseModel):
    """Validated narrative section for `ReviewData` (#4726)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    paragraphs: list[NarrativeParagraph] = Field(default_factory=list)
    result: NarrativeSource = Field(description="Overall outcome: model or fallback.")
    model_name: str = Field(default="")
    estimated_cost_usd: float = Field(default=0.0)


class SelfImprovementReview(BaseModel):
    """Self-improvement loop grades, usage friction, effects, owner decisions, and limits (#5219)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    expired: bool = Field(
        default=False, description="True when retention expired without cached data."
    )
    expired_reason: str = Field(default="", description="Reason why live history expired.")
    grades: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Workflow grade rows (N.1)."
    )
    previous_grades: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Previous-window grade rows."
    )
    failure_modes: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Leading failure classes and linked items (N.2)."
    )
    signal_links: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Parsed valid `devops-signal` links."
    )
    invalid_signal_lines: list[dict[str, JsonValue]] = Field(
        default_factory=list,
        description="Invalid `devops-signal` lines recorded with issue numbers.",
    )
    loop_coverage: float | None = Field(
        default=None, description="Fraction of closed fix/perf items carrying a signal link."
    )
    effects: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Evaluated and stored intervention effect rows (N.3/N.7)."
    )
    usage_rate_series: list[dict[str, JsonValue]] = Field(
        default_factory=list,
        description="Daily usage errors per 1k commands and tool error ratios.",
    )
    usage_ranked: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Ranked CLI usage errors and proposal candidates (N.4)."
    )
    efficiency_rows: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Efficiency metrics for workflows graded >= 80 (N.5)."
    )
    tier_candidates: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Model tier escalation/demotion candidates (N.6)."
    )
    config_changes: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="ConfigMap, ADR, and config-effect change rows (N.7)."
    )
    owner_decisions: list[dict[str, JsonValue]] = Field(
        default_factory=list,
        description="Open owner decisions, `worse`/`check the measure`, `devops-study` (N.8).",
    )
    config_limits: list[dict[str, JsonValue]] = Field(
        default_factory=list,
        description="Live ConfigMap limits compared to model defaults & bounds (N.9).",
    )
    coverage_rows: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Oldest result line and covered hours per workflow (N.9)."
    )
    candidates: list[dict[str, JsonValue]] = Field(
        default_factory=list,
        description="Intake candidates emitted to data.json without filing (#5219 section 7).",
    )
    before_bins_by_item: dict[str, list[dict[str, JsonValue]]] = Field(
        default_factory=dict,
        description="Stored before-side bin counts keyed by `<item>:<kind>:<label>`.",
    )
    probe_errors: list[dict[str, JsonValue]] = Field(
        default_factory=list,
        description="Error entry of each failed self-improvement probe read (#10908).",
    )
    interventions_not_read: bool = Field(
        default=False,
        description="True when no listing snapshot existed, so the interventions were not read.",
    )


class CiWorkflowStat(BaseModel):
    """Per-workflow CI/CD success and duration stats vs. the historical baseline."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(description="GitHub Actions workflow display name.")
    runs: int = Field(default=0, description="Completed runs in the current window.")
    succeeded: int = Field(default=0, description="Successful runs in the current window.")
    failed: int = Field(default=0, description="Failed or timed-out runs in the current window.")
    cancelled: int = Field(default=0, description="Cancelled runs in the current window.")
    success_rate: float | None = Field(default=None, description="Window success ratio in [0, 1].")
    avg_duration_s: float | None = Field(default=None, description="Window mean duration (s).")
    median_duration_s: float | None = Field(default=None, description="Window median duration (s).")
    hist_runs: int = Field(default=0, description="Completed runs in the historical baseline.")
    hist_success_rate: float | None = Field(
        default=None, description="Historical baseline success ratio in [0, 1]."
    )
    hist_avg_duration_s: float | None = Field(
        default=None, description="Historical baseline mean duration (s)."
    )


class CiDailyPoint(BaseModel):
    """One UTC calendar day of CI/CD run counts, success rate, and mean duration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    date: str = Field(description="UTC date `YYYY-MM-DD`.")
    runs: int = Field(default=0, description="Completed runs on this date.")
    succeeded: int = Field(default=0, description="Successful runs on this date.")
    failed: int = Field(default=0, description="Failed or timed-out runs on this date.")
    success_rate: float | None = Field(default=None, description="Daily success ratio in [0, 1].")
    avg_duration_s: float | None = Field(default=None, description="Daily mean duration (s).")


class CiCdReview(BaseModel):
    """CI/CD workflow success and duration compared against a trailing historical baseline."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    total_runs: int = Field(default=0, description="Completed runs in the review window.")
    succeeded: int = Field(default=0, description="Successful runs in the review window.")
    failed: int = Field(default=0, description="Failed or timed-out runs in the review window.")
    cancelled: int = Field(default=0, description="Cancelled runs in the review window.")
    success_rate: float | None = Field(default=None, description="Window success ratio in [0, 1].")
    avg_duration_s: float | None = Field(default=None, description="Window mean duration (s).")
    median_duration_s: float | None = Field(default=None, description="Window median duration (s).")
    p95_duration_s: float | None = Field(default=None, description="Window p95 duration (s).")
    hist_days: int = Field(default=28, description="Trailing historical baseline span in days.")
    hist_total_runs: int = Field(default=0, description="Completed runs in the baseline span.")
    hist_success_rate: float | None = Field(
        default=None, description="Historical baseline success ratio in [0, 1]."
    )
    hist_avg_duration_s: float | None = Field(
        default=None, description="Historical baseline mean duration (s)."
    )
    hist_median_duration_s: float | None = Field(
        default=None, description="Historical baseline median duration (s)."
    )
    workflows: list[CiWorkflowStat] = Field(
        default_factory=list, description="Per-workflow breakdown sorted by run volume."
    )
    daily: list[CiDailyPoint] = Field(
        default_factory=list, description="Daily CI/CD trend across the review window."
    )
    status: FactStatus = Field(default=FactStatus.OK, description="Collection status.")
    reason: str = Field(default="", description="Reason when collection was skipped or errored.")


class SloHistoryDelta(BaseModel):
    """Comparison of one SLO against the previous window and historical average."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    slo: str = Field(description="SLO identifier (`<service>/<name>`).")
    service: str = Field(description="Service name.")
    name: str = Field(description="SLO name.")
    objective: float = Field(description="SLO objective ratio in (0, 1].")
    current_sli: float | None = Field(default=None, description="Current window SLI ratio.")
    prev_sli: float | None = Field(default=None, description="Previous window SLI ratio.")
    hist_avg_sli: float | None = Field(default=None, description="Historical average SLI ratio.")
    current_budget_left: float | None = Field(default=None, description="Current budget left.")
    prev_budget_left: float | None = Field(default=None, description="Previous budget left.")
    hist_avg_budget_left: float | None = Field(
        default=None, description="Historical average budget left."
    )
    current_burn_rate: float | None = Field(default=None, description="Current burn rate.")
    prev_burn_rate: float | None = Field(default=None, description="Previous burn rate.")
    hist_avg_burn_rate: float | None = Field(
        default=None, description="Historical average burn rate."
    )
    current_status: str = Field(default="", description="Current SLO status.")
    prev_status: str = Field(default="", description="Previous SLO status.")


class MetricTrendPoint(BaseModel):
    """One window point in a multi-window metric series."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    window_id: str = Field(description="Review window identifier.")
    value: float = Field(description="Numeric metric value in that window.")


class MetricHistoryDelta(BaseModel):
    """Comparison of one numeric metric against the previous window and historical average."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    fact_id: str = Field(description="Fact identifier.")
    section: str = Field(description="Report section identifier.")
    unit: str = Field(description="Metric unit.")
    current: float = Field(description="Current window numeric value.")
    previous: float | None = Field(default=None, description="Previous window numeric value.")
    hist_avg: float | None = Field(
        default=None, description="Historical average across prior windows."
    )
    series: list[MetricTrendPoint] = Field(
        default_factory=list, description="Chronological multi-window series ending at current."
    )


class ReviewHistory(BaseModel):
    """Historical comparison computed from prior review windows for the same repository."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    prior_windows: list[str] = Field(
        default_factory=list, description="Prior window IDs included in the historical baseline."
    )
    previous_window_id: str | None = Field(
        default=None, description="Most recent prior window ID before this window."
    )
    sre_deltas: list[SloHistoryDelta] = Field(
        default_factory=list, description="SLO changes vs. previous window and historical average."
    )
    metric_deltas: list[MetricHistoryDelta] = Field(
        default_factory=list, description="Key metric changes vs. previous and historical average."
    )


class ReviewData(BaseModel):
    """The contents of `data.json`."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int = Field(default=SCHEMA_VERSION, description="The version of this schema.")
    repo: str = Field(description="The repository, as owner/name.")
    window: ReviewWindow = Field(description="The window of the review.")
    facts: list[Fact] = Field(
        description=(
            "The git facts, `functional.change` when no OpenSpec fact is ok, then the facts of "
            "the catalog in the catalog order."
        )
    )
    disagreements: list[Disagreement] = Field(
        default_factory=list, description="The pairs of facts of the catalog that disagree."
    )
    collection: Collection = Field(
        default_factory=Collection, description="The reads of the catalog collection."
    )
    readiness: list[RepoReadiness] = Field(
        default_factory=list,
        description="The production readiness facts of the public repositories in settings.",
    )
    sre: SreReview | None = Field(
        default=None,
        description="Sloth SLO rows, stage SLI, and incident section when SRE metrics or triggers run.",
    )
    narrative: ReviewNarrative | None = Field(
        default=None,
        description="Validated model-written or data-only fallback narrative paragraphs (#4726).",
    )
    self_improvement: SelfImprovementReview | None = Field(
        default=None,
        description="Self-improvement grades, fix effects, friction, owner decisions, and limits (#5219).",
    )
    ci_cd: CiCdReview | None = Field(
        default=None,
        description="CI/CD workflow success and duration compared against a historical baseline.",
    )
    history: ReviewHistory | None = Field(
        default=None,
        description="SRE and metric deltas compared against prior review windows.",
    )


def write_review(data: ReviewData, folder: Path) -> Path:
    """Write `data.json` and its JSON Schema into `folder`, and give the path of `data.json`."""
    folder.mkdir(parents=True, exist_ok=True)
    schema = json.dumps(ReviewData.model_json_schema(), indent=2) + "\n"
    (folder / SCHEMA_FILENAME).write_text(schema, encoding="utf-8")
    target = folder / DATA_FILENAME
    target.write_text(data.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return target
