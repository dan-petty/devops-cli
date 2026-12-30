"""One result line for each attempt of a roadmap job (#4845).

Only a roadmap job that holds 80% success gets smaller caps for cost (`docs/roadmap/job-success.md`,
`docs/guidelines/agentic-jobs.md`). The counters of the jobs give no common ratio, and a metric label
cannot hold the counts of each attempt. So each job logs one line for each attempt, and a Loki
`count_over_time` query counts the lines:

    roadmap job result: job=<job> repo=<owner/repo> item=#<n> result=<result> success=<bool>
    class=<class> infra=<bool> <count>=<n> ... version=<version>

`success` is true when the result is the intended result of the job (`SUCCESS_RESULTS`), and
`infra` is true when the failure class is a cut of the infrastructure, not a fault of the job
(`INFRA_CLASSES`). The counts follow in the order that the job gives them, and the version of
devops-cli ends the line, so a query can compare two images.

A line holds no text of an issue, of a model or of a log. Each value is a number or a name of
the job, and a name that holds another character than a letter, a digit, `_`, `-` or `.` is
written as `other`. A run with no repository writes `repo=none`, and a candidate of intake that is
not an issue yet writes `item=none`.

The Service logs the line as JSON, with the line in `message` (`server/json_logs.py`). A command
that a Job pod runs writes the line, and the round lines of the attempt, to stderr in the same
JSON form in `job_lines_to_stderr` (#5363, #5556, #8410). The OpenTelemetry logging handler sends `INFO` records
of this module to the collector (#5169).
"""

from __future__ import annotations

import json
import logging
import re
import sys
import time
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from enum import StrEnum
from statistics import median
from types import MappingProxyType
from typing import TYPE_CHECKING, Annotated, Final

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt

from devops_cli import __version__
from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_REFERENCE_LINKS_LOGGER,
    CONST_ROADMAP_SIZE_OPTIONS,
)
from devops_cli.roadmap.failure import FailureClass

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import Item

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


LINE_PREFIX: Final = "roadmap job result:"
# The streams of the result lines (`docs/roadmap/job-success.md`), by the container of each unit
# that writes them. Each reader of the lines takes this selector.
# - `main` is the container of an Argo template. The scheduled steps (#9542) and the pods of stage,
#   refine, alternatives and intake write their lines there. The sweep writes there the lines of
#   the rows that run in its process: `retitle`, and the results of the ended implement, fix-checks
#   and fix-conflict Jobs (#11250).
# - `prepare` and `publish` are phases of a phased Job (#6814), such as docs-audit (#8889) and
#   infra-apply (#9286). `judge` is the review phase of the refine unit, which writes the
#   `refine_judge` lines (#10265). It runs no shell and no test.
# - `service` is the Service, and `stage` is the stage Job with one container (#4559).
# The containers `agent` and `runner`, and the other pods that run a coding agent, stay out: their
# logs hold the output of tests, which can hold copies of result lines. So the `failed` line of
# docs-audit from `agent`, when a check tool fails, does not count. A stream that OpenTelemetry
# exports has no label `namespace`, so no line counts twice (#5556).
RESULT_LINE_SELECTOR: Final = (
    '{namespace="devops", container=~"service|stage|prepare|judge|publish|main"}'
)
# The base of each query that reads the result lines, also on the dashboard: the Service logs a
# line as JSON with the line in `message`, and a Job pod does the same. `json` gives the
# message. The fallback keeps an old plain line readable: it gets an error label, which `drop`
# removes so that Loki does not refuse the query. `line_format` then gives the message, or the
# full line, and the filter keeps only a line that starts with the prefix: a line that the field
# parse does not match still counts. The Loki recording rules in
# `k8s/devops/monitoring/loki-rules-values.yaml` use the same pipeline (#8901).
RESULT_LINES: Final = (
    f'{RESULT_LINE_SELECTOR} |= "{LINE_PREFIX}" | json message '
    "| drop __error__, __error_details__ "
    '| line_format "{{ or .message __line__ }}" '
    f'|~ "^{LINE_PREFIX} "'
)
PIPELINE_VERSION: Final[int] = 1
# The loggers of the lines of an attempt: one line for each review round and gate return, the
# progress line of each review (`round_log`), the result line (this module), the line of each
# verified link of the reference step (#10261), and the decision and outcome records of a decision
# point, which hold no text of an item (ADR 0044). The agent runner logs the traceback of a crash
# that its report ends, so no other code writes it to the log of the pod (#11674). The decisions and
# the verdicts of the project brain hold ids and reasons only (#11736,
# #11723).
_LINE_LOGGERS: Final[tuple[str, ...]] = (
    "devops_cli.roadmap.attempt_evaluation",
    "devops_cli.roadmap.round_log",
    __name__,
    CONST_ROADMAP_ALTERNATIVES_REFERENCE_LINKS_LOGGER,
    "devops_cli.roadmap.decision_point",
    "devops_cli.roadmap.phases.agent",
    "devops_cli.roadmap.brain",
)
_JOB_LINES_ACTIVE: ContextVar[bool] = ContextVar("job_lines_active", default=False)

# A name that a line may hold: an enum value, a class name or a count name of the job.
_NAME: Final = re.compile(r"[A-Za-z0-9_.-]{1,64}")
NAME_CHARSET_PATTERN: Final = _NAME.pattern
JOB_RESULTS_MARKER: Final = "JOB_RESULTS"
# Served model, gateway route, and playbook names may contain `:` or `/` up to 128 chars (#5176, #8500).
_MODEL_NAME: Final = re.compile(r"[A-Za-z0-9_.:/-]{1,128}")
_MODEL_NAME_FIELDS: Final[frozenset[str]] = frozenset({"model", "route", "playbook"})
# A repository name as GitHub gives it.
_REPO: Final = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
_OTHER: Final = "other"
_NONE: Final = "none"
_TEXT_NONE: Final = "-"


class RoadmapJob(StrEnum):
    """A roadmap job that logs one result line for each attempt. `REFINE_JUDGE` is the review of
    the proposal of refine for an item that a bot opened (`refine_judge`). `FIX_CHECKS` is the
    fix-checks Job that the watch row starts, which the Service reports when it ends (#5027).
    `REVIEW` is the step that gives a bot pull request its verdict (#5969). `CODE_REVIEW` is one
    session of
    `devops review` on a pull request, a branch or a path (#5170); its name is not `review`, which
    the verdict step holds. `DOCS_AUDIT` and `PAGES_HEALTH` are the runs of the two finding steps
    of the docs CronWorkflows, one line for each repository (#8889)."""

    STAGE = "stage"
    IMPLEMENT = "implement"
    REFINE = "refine"
    REFINE_JUDGE = "refine_judge"
    ALTERNATIVES = "alternatives"
    INTAKE = "intake"
    FIX_CHECKS = "fix_checks"
    FIX_CONFLICT = "fix_conflict"
    RETITLE = "retitle"
    REVIEW = "review"
    JEV = "jev"
    CODE_REVIEW = "code_review"
    GRADE_CHECK = "grade_check"
    INFRA_APPLY = "infra_apply"
    INFRA_PLAN = "infra_plan"
    DOCS_AUDIT = "docs_audit"
    PAGES_HEALTH = "pages_health"
    BRAIN_DAILY = "brain_daily"


class InfraApplyResult(StrEnum):
    """Outcomes written on the `infra_apply` result line (#8500)."""

    APPLIED = "applied"
    FAILED = "failed"


class InfraPlanResult(StrEnum):
    """Outcomes written on the `infra_plan` result line of each publish (#10277)."""

    PLANNED = "planned"
    FAILED = "failed"


class FindingStepResult(StrEnum):
    """Outcomes written on the `docs_audit` and `pages_health` result lines (#8889): `planned` when
    the run may not write (mode `plan`, or no `--confirm`), `synced` when it may write and intake
    filed each issue that the run planned, `partial` when intake filed fewer, and `failed` when an
    error stopped the run."""

    SYNCED = "synced"
    PLANNED = "planned"
    PARTIAL = "partial"
    FAILED = "failed"


class GradeCheckResult(StrEnum):
    """Outcomes written on the `grade_check` step result line (#5173)."""

    CHECKED = "checked"
    FAILED = "failed"


class JevResult(StrEnum):
    """Outcomes written by Jev decision requests on the `jev` job result line (#5171)."""

    DECIDED = "decided"
    FAILED_OPEN = "failed_open"


class BrainDailyResult(StrEnum):
    """Outcomes written on the `brain_daily` result line (#9640): `applied` in mode `on`,
    `planned` in mode `plan`, and `failed` when a step fails."""

    APPLIED = "applied"
    PLANNED = "planned"
    FAILED = "failed"


class CodeReviewResult(StrEnum):
    """How one session of `devops review` ended (#5170): `completed` when each file of the target
    was reviewed and the report was written, `partial` when a file failed and the report was still
    written, `failed` when the session wrote no report."""

    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


# The intended result of each job (owner rule 2026-11-11): a stage attempt opens a plan pull
# request, an implement attempt opens or updates its draft pull request with the final title and
# body (#6559: the watch row and the fix-checks Jobs take the draft to ready), a refine attempt
# sets the next step of the item, the review approves, the alternatives check writes a verdict,
# intake places the candidate, and retitle shortens or keeps the title. A fix-checks Job pushes a
# repair or marks its repaired draft ready (#5027). A review attempt gives the pull request one
# verdict (#5969); an attempt that waits for its checks, or that a guard skips, writes no line, and
# a scheduled run that `--skip-if-paused` stops during a maintenance pause writes no line either
# (#8979). Each value is a member of the result enum of its job.
SUCCESS_RESULTS: Final[Mapping[RoadmapJob, frozenset[str]]] = MappingProxyType(
    {
        RoadmapJob.STAGE: frozenset({"staged"}),
        RoadmapJob.IMPLEMENT: frozenset({"drafted"}),
        # Each next step of refine that is a wait is a success: `alternatives` waits on the
        # verdict of the alternatives row (#2951), and `edit` on a body edit, because the body
        # stops the design. `retry` and `failed` are failures of the job (#6037).
        RoadmapJob.REFINE: frozenset(
            {
                "ready",
                "person",
                "agent",
                "split",
                "blocked",
                "date",
                "alternatives",
                "edit",
                "cannot_build",
            }
        ),
        RoadmapJob.REFINE_JUDGE: frozenset({"approved"}),
        RoadmapJob.ALTERNATIVES: frozenset(
            {"covers", "partly", "none", "not-applicable", "rejected", "in-use"}
        ),
        RoadmapJob.INTAKE: frozenset({"placed", "duplicate"}),
        RoadmapJob.FIX_CHECKS: frozenset({"repaired", "rebased", "ready"}),
        RoadmapJob.FIX_CONFLICT: frozenset({"resolved", "no_conflict"}),
        RoadmapJob.RETITLE: frozenset({"fault", "clear", "skipped"}),
        RoadmapJob.REVIEW: frozenset({"judged"}),
        RoadmapJob.JEV: frozenset({JevResult.DECIDED.value}),
        RoadmapJob.CODE_REVIEW: frozenset({CodeReviewResult.COMPLETED.value}),
        RoadmapJob.GRADE_CHECK: frozenset({GradeCheckResult.CHECKED.value}),
        RoadmapJob.INFRA_APPLY: frozenset({InfraApplyResult.APPLIED.value}),
        RoadmapJob.INFRA_PLAN: frozenset({InfraPlanResult.PLANNED.value}),
        RoadmapJob.DOCS_AUDIT: frozenset(
            {FindingStepResult.SYNCED.value, FindingStepResult.PLANNED.value}
        ),
        RoadmapJob.PAGES_HEALTH: frozenset(
            {FindingStepResult.SYNCED.value, FindingStepResult.PLANNED.value}
        ),
        RoadmapJob.BRAIN_DAILY: frozenset(
            {BrainDailyResult.APPLIED.value, BrainDailyResult.PLANNED.value}
        ),
    }
)


class BrainArm(StrEnum):
    """What a stage or implement run got of the project brain (#9695): `DIGEST`, the digest of its
    repository, or `HOLDOUT`, no digest, as the base of the measure."""

    DIGEST = "digest"
    HOLDOUT = "holdout"


class JobBrain(BaseModel):
    """What the result line of a stage or implement run holds of the project brain (#9695): the arm,
    the ids of the entries that the digest gave to the agent, the count of those that the agent
    flagged as wrong, the count of proposals that the store did not take in time, and the count of
    proposals files that were refused. It holds no text of an entry. The record of an item keeps it
    for the row that writes the line of an implement Job."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    arm: BrainArm
    exposed: tuple[Annotated[str, Field(pattern=f"^{NAME_CHARSET_PATTERN}$")], ...] = ()
    wrong_flags: NonNegativeInt = 0
    unsent: NonNegativeInt = 0
    dropped: NonNegativeInt = 0

    def fields(self) -> list[str]:
        """The fields of the result line. The ids are one JSON list with no space."""
        ids = json.dumps(self.exposed, separators=(",", ":"))
        return [
            f"brain_arm={self.arm.value}",
            f"brain_exposed_count={len(self.exposed)}",
            f"brain_wrong_flags={self.wrong_flags}",
            f"brain_unsent={self.unsent}",
            f"brain_dropped={self.dropped}",
            f"brain_exposed={ids}",
        ]


_JOB_BRAIN: ContextVar[JobBrain | None] = ContextVar("job_brain", default=None)


@contextmanager
def job_brain(brain: JobBrain | None) -> Iterator[None]:
    """Add the fields of `brain` to each result line that the block writes; None adds none."""
    token = _JOB_BRAIN.set(brain)
    try:
        yield
    finally:
        _JOB_BRAIN.reset(token)


@dataclass(frozen=True)
class CountLimit:
    """A count of the result line and the most that a first-pass attempt has of it."""

    count: str
    most: int


# A first-pass attempt is a success with no fix round (owner rule 2026-11-12, #5165, #5168). These
# jobs write the counts of their fix rounds on the line, so a count over its limit is a fix round.
FIRST_PASS: Final[Mapping[RoadmapJob, tuple[CountLimit, ...]]] = MappingProxyType(
    {
        RoadmapJob.STAGE: (CountLimit("plan_calls", 1),),
        RoadmapJob.IMPLEMENT: (CountLimit("repair_rounds", 0),),
        RoadmapJob.REFINE: (CountLimit("tries", 1),),
        RoadmapJob.REFINE_JUDGE: (
            CountLimit("round", 1),
            CountLimit("findings", 0),
        ),
        RoadmapJob.ALTERNATIVES: (CountLimit("returns", 0),),
        RoadmapJob.INTAKE: (CountLimit("fallbacks", 0),),
        RoadmapJob.FIX_CHECKS: (CountLimit("fix_checks_attempt", 1),),
        RoadmapJob.FIX_CONFLICT: (CountLimit("fix_conflict_attempt", 1),),
        RoadmapJob.JEV: (CountLimit("retries", 0),),
        RoadmapJob.CODE_REVIEW: (CountLimit("chunk_retries", 0), CountLimit("fallbacks", 0)),
        RoadmapJob.INFRA_APPLY: (CountLimit("retries", 0),),
    }
)


def is_first_pass(job: RoadmapJob, result: str, counts: Mapping[str, int]) -> bool:
    """Whether an attempt succeeded with no fix round (owner rule 2026-11-12, #5165, #5168)."""
    if result not in SUCCESS_RESULTS.get(job, frozenset()):
        return False
    if job == RoadmapJob.STAGE and "plan_calls" not in counts:
        return False
    limits = FIRST_PASS.get(job, ())
    for limit in limits:
        if counts.get(limit.count, 0) > limit.most:
            return False
    return True


# The failure classes that a cut of the infrastructure gives: the model provider, the CI or the
# cluster, the network to GitHub (#12219), the memory of a pod, a used budget, and a provider key
# that reached its spend limit (#6821). The ratio of the dashboard counts them as
# failures and shows their share apart. The job grade (`roadmap/job_grade.py`) leaves them out of
# its ratio, because the action of a grade is for the job.
INFRA_CLASSES: Final[frozenset[FailureClass]] = frozenset(
    {
        FailureClass.PROVIDER,
        FailureClass.CI_INFRA,
        FailureClass.NETWORK,
        FailureClass.OOM,
        FailureClass.LIMIT_REACHED,
        FailureClass.SPEND_LIMIT,
        FailureClass.UNSCHEDULABLE,
    }
)

# The name on the `stopped` line that the watch row writes when it stops the item of a delivery
# draft (`implement`, #8183) or of a plan draft (`stage`, #11558). The Job of the draft wrote
# `drafted` or `staged` before, so the job grade report reads the name and counts the two lines as
# one delivery or one plan (`roadmap/job_grade_report.py`).
WATCH_STOP: Final[Mapping[str, str]] = MappingProxyType({"row": "watch"})
# Jobs whose result lines record `effort=` right after `first_pass=` (#6008).
EFFORT_JOBS: Final[frozenset[RoadmapJob]] = frozenset({RoadmapJob.STAGE, RoadmapJob.IMPLEMENT})
_EFFORT_VALUES: Final[frozenset[str]] = frozenset(
    option.casefold() for option in CONST_ROADMAP_SIZE_OPTIONS
)
_EFFORT_LABEL_PREFIX: Final = "effort/"


def _name(value: str) -> str:
    return value if _NAME.fullmatch(value) else _OTHER


def _effort(value: str | None) -> str:
    if not value:
        return _NONE
    clean = value.strip().casefold()
    return clean if clean in _EFFORT_VALUES else _NONE


def item_effort(item: Item | None) -> str:
    """Normalized effort (`low`, `medium`, `high`, or `none`) from `item` at attempt time (#6008)."""
    if item is None:
        return _NONE
    if (direct := _effort(item.effort)) != _NONE:
        return direct
    for label in item.labels:
        if label.casefold().startswith(_EFFORT_LABEL_PREFIX):
            if (from_label := _effort(label[len(_EFFORT_LABEL_PREFIX) :])) != _NONE:
                return from_label
    return _NONE


def _model_name(value: str) -> str:
    return value if _MODEL_NAME.fullmatch(value) else _OTHER


def _item(item: int | None) -> str:
    return _NONE if item is None else f"#{item}"


@dataclass
class AttemptContext:
    """Tallies efficiency, model, input token, and tool error metrics across an attempt (#5168, #5176, #5179)."""

    start_time: float
    model_calls: int = 0
    tokens: int = 0
    cost_usd_micros: int = 0
    gh_requests: int = 0
    tool_calls: int = 0
    tool_errors: int = 0
    tool_error_counts: dict[str, int] = field(default_factory=dict)
    tool_class_counts: dict[str, dict[str, int]] = field(default_factory=dict)
    model_request_counts: dict[str, int] = field(default_factory=dict)
    model_routes: dict[str, str] = field(default_factory=dict)
    input_token_samples: list[int] = field(default_factory=list)
    trial: str | None = None
    fallback_model: str | None = None
    current_band: str | None = None
    candidate_band: str | None = None

    @property
    def seconds(self) -> int:
        return max(round(time.perf_counter() - self.start_time), 0)

    def shifted(self, now: float) -> AttemptContext:
        """This tally on the clock that shows `now` when the clock of its `start_time` shows 0. A
        phase of a unit gives its tally to the next one with a start before 0 (`paused`)."""
        return replace(self, start_time=self.start_time + now)

    def paused(self) -> AttemptContext:
        """This tally for the next phase of the unit, which has another clock (#10265)."""
        return self.shifted(-time.perf_counter())

    def joined(self, *runs: AttemptContext) -> AttemptContext:
        """This `paused` tally with those of `runs`, which worked at the same time after it: the
        counts add up, and `seconds` counts the longest run (#11390). It copies each container in
        one step, so a run that still works changes nothing of the result and does not break it."""
        parts = (self, *runs)
        errors: Counter[str] = Counter()
        requests: Counter[str] = Counter()
        classes: dict[str, Counter[str]] = {}
        for part in parts:
            errors.update(dict(part.tool_error_counts))
            requests.update(dict(part.model_request_counts))
            for tool, by_class in dict(part.tool_class_counts).items():
                classes.setdefault(tool, Counter()).update(dict(by_class))
        trial = next((part for part in parts if part.trial), self)
        return AttemptContext(
            start_time=self.start_time + min((run.start_time for run in runs), default=0.0),
            model_calls=sum(part.model_calls for part in parts),
            tokens=sum(part.tokens for part in parts),
            cost_usd_micros=sum(part.cost_usd_micros for part in parts),
            gh_requests=sum(part.gh_requests for part in parts),
            tool_calls=sum(part.tool_calls for part in parts),
            tool_errors=sum(part.tool_errors for part in parts),
            tool_error_counts=dict(errors),
            tool_class_counts={tool: dict(counts) for tool, counts in classes.items()},
            model_request_counts=dict(requests),
            model_routes={k: v for part in parts for k, v in dict(part.model_routes).items()},
            input_token_samples=[n for part in parts for n in list(part.input_token_samples)],
            trial=trial.trial,
            fallback_model=trial.fallback_model,
            current_band=trial.current_band,
            candidate_band=trial.candidate_band,
        )

    def record_model(
        self,
        tokens: int,
        cost_usd: float,
        *,
        model: str | None = None,
        route: str | None = None,
        input_tokens: int | None = None,
        samples: Sequence[tuple[str | None, str | None, int | None]] | None = None,
    ) -> None:
        self.model_calls += 1
        self.tokens += max(int(tokens), 0)
        self.cost_usd_micros += max(round(cost_usd * 1_000_000), 0)
        entries: Sequence[tuple[str | None, str | None, int | None]] = (
            samples
            if samples is not None
            else (
                [(model, route, input_tokens)]
                if (model is not None or route is not None or input_tokens is not None)
                else ()
            )
        )
        for sample_model, sample_route, sample_input in entries:
            if sample_input is not None:
                self.input_token_samples.append(max(int(sample_input), 0))
            clean_route = sample_route.strip() if sample_route else ""
            served = (sample_model.strip() if sample_model else "") or clean_route
            if served:
                self.model_request_counts[served] = self.model_request_counts.get(served, 0) + 1
                if clean_route:
                    self.model_routes[served] = clean_route

    def primary_model(self) -> str:
        """Served model that answered the most requests (alphabetical on ties), or `none`."""
        if not self.model_request_counts:
            return _NONE
        return min(self.model_request_counts.items(), key=lambda entry: (-entry[1], entry[0]))[0]

    def primary_route(self) -> str:
        """Gateway route paired with `primary_model()`, or `none`."""
        primary = self.primary_model()
        if primary == _NONE:
            return _NONE
        return self.model_routes.get(primary, _NONE)

    def input_tokens_p50(self) -> int | None:
        if not self.input_token_samples:
            return None
        return round(median(self.input_token_samples))

    def input_tokens_max(self) -> int | None:
        if not self.input_token_samples:
            return None
        return max(self.input_token_samples)

    def record_gh(self) -> None:
        self.gh_requests += 1

    def record_tool(self, tool: str, *, error_class: str = _NONE) -> None:
        """Record one tool call and optional non-`none` error class for the active attempt."""
        self.tool_calls += 1
        clean_cls = _name(str(error_class))
        if clean_cls != _NONE:
            self.tool_errors += 1
            clean_tool = _name(tool)
            self.tool_error_counts[clean_tool] = self.tool_error_counts.get(clean_tool, 0) + 1
            classes = self.tool_class_counts.setdefault(clean_tool, {})
            classes[clean_cls] = classes.get(clean_cls, 0) + 1

    def tool_error_top(self) -> str:
        """Name of the tool with the most errors in this attempt, or `none`."""
        if not self.tool_error_counts:
            return _NONE
        return min(self.tool_error_counts.items(), key=lambda entry: (-entry[1], entry[0]))[0]

    def tool_error_class(self) -> str:
        """Most frequent error class of `tool_error_top`, or `none`."""
        top = self.tool_error_top()
        if top == _NONE or top not in self.tool_class_counts:
            return _NONE
        return min(self.tool_class_counts[top].items(), key=lambda entry: (-entry[1], entry[0]))[0]

    def counts(self) -> dict[str, int]:
        out = {
            "model_calls": self.model_calls,
            "tokens": self.tokens,
            "seconds": self.seconds,
            "cost_usd_micros": self.cost_usd_micros,
            "gh_requests": self.gh_requests,
            "tool_calls": self.tool_calls,
            "tool_errors": self.tool_errors,
        }
        if self.model_request_counts:
            out["models"] = len(self.model_request_counts)
        if (p50 := self.input_tokens_p50()) is not None:
            out["input_tokens_p50"] = p50
        if (maximum := self.input_tokens_max()) is not None:
            out["input_tokens_max"] = maximum
        return out

    def record_trial(
        self,
        trial: str,
        *,
        model: str | None = None,
        current_band: str | None = None,
        candidate_band: str | None = None,
    ) -> None:
        """Attach active trial metadata and fallback model name to the attempt context (#5177)."""
        self.trial = trial
        if model:
            self.fallback_model = model
        if current_band is not None:
            self.current_band = current_band
        if candidate_band is not None:
            self.candidate_band = candidate_band

    def names(self) -> dict[str, str]:
        out = {
            "tool_error_top": self.tool_error_top(),
            "tool_error_class": self.tool_error_class(),
        }
        if self.model_request_counts:
            out["model"] = self.primary_model()
            out["route"] = self.primary_route()
        elif self.fallback_model:
            out["model"] = self.fallback_model
        if self.trial:
            out["trial"] = self.trial
        if self.current_band:
            out["current_band"] = self.current_band
        if self.candidate_band:
            out["candidate_band"] = self.candidate_band
        return out


_ATTEMPT_CONTEXT: ContextVar[AttemptContext | None] = ContextVar(
    "roadmap_attempt_context", default=None
)


@contextmanager
def attempt_context(earlier: AttemptContext | None = None) -> Iterator[AttemptContext]:
    """Open an attempt context that tallies model calls, tokens, cost, and GitHub requests. With
    `earlier`, the `paused` tally of an earlier phase of the unit, it adds to that tally."""
    now = time.perf_counter()
    ctx = AttemptContext(start_time=now) if earlier is None else earlier.shifted(now)
    token = _ATTEMPT_CONTEXT.set(ctx)
    try:
        yield ctx
    finally:
        _ATTEMPT_CONTEXT.reset(token)


def record_attempt_ai(
    tokens: int,
    cost_usd: float,
    *,
    model: str | None = None,
    route: str | None = None,
    input_tokens: int | None = None,
    samples: Sequence[tuple[str | None, str | None, int | None]] | None = None,
) -> None:
    """Add model call stats to the active attempt context, if one is open."""
    ctx = _ATTEMPT_CONTEXT.get()
    if ctx is not None:
        ctx.record_model(
            tokens,
            cost_usd,
            model=model,
            route=route,
            input_tokens=input_tokens,
            samples=samples,
        )


def record_attempt_gh() -> None:
    """Add one GitHub request to the active attempt context, if one is open."""
    ctx = _ATTEMPT_CONTEXT.get()
    if ctx is not None:
        ctx.record_gh()


def record_attempt_tool(tool: str, *, error_class: str = _NONE) -> None:
    """Add one tool call to the active attempt context, if one is open (#5179)."""
    ctx = _ATTEMPT_CONTEXT.get()
    if ctx is not None:
        ctx.record_tool(tool, error_class=error_class)


def record_attempt_trial(
    trial: str,
    *,
    model: str | None = None,
    current_band: str | None = None,
    candidate_band: str | None = None,
) -> None:
    """Attach active model-trial metadata to the open attempt context (#5177)."""
    ctx = _ATTEMPT_CONTEXT.get()
    if ctx is not None:
        ctx.record_trial(
            trial,
            model=model,
            current_band=current_band,
            candidate_band=candidate_band,
        )


def _clean_tool_counts(
    raw: Mapping[int, Mapping[str, int]] | None,
) -> dict[str, dict[str, int]]:
    """Sanitize run-indexed tool-call counts for structured logging with zero tool arguments."""
    if not raw:
        return {}
    cleaned: dict[str, dict[str, int]] = {}
    for run_key, tool_map in sorted(raw.items(), key=lambda entry: int(entry[0])):
        sanitized = {
            _name(str(tool_name)): max(int(count), 0)
            for tool_name, count in sorted(tool_map.items())
            if count > 0
        }
        if sanitized:
            cleaned[str(int(run_key))] = sanitized
    return cleaned


def stop_names(step: str | None, error: str | None) -> dict[str, str]:
    """The names of a `stopped` line of implement (#9275): the key of the step of the stop and the
    class name of its error, or `none` for a stop that the runner did not record. A query of Loki
    groups the stops by them."""
    return {"step": step or _NONE, "error": error or _NONE}


def log_job_result(
    job: RoadmapJob,
    repo: str,
    item: int | None,
    result: str,
    *,
    failure: FailureClass | None = None,
    counts: Mapping[str, int] | None = None,
    names: Mapping[str, str] | None = None,
    tool_counts_by_run: Mapping[int, Mapping[str, int]] | None = None,
    unit: str | None = None,
    effort: str | None = None,
    engine: str | None = None,
) -> None:
    """Log the one result line of an attempt of `job` on `item`. `result` is a value of the
    result enum of the job, `failure` the class of its failure, `counts` the numbers of the
    attempt, `names` the other fixed names of the attempt, such as the code of a refused reply,
    and `unit` the pod unit name (`-` when omitted). A count below 0 is written as 0."""
    all_counts: dict[str, int] = {}
    all_names: dict[str, str] = {}
    ctx = _ATTEMPT_CONTEXT.get()
    if ctx is not None:
        all_counts.update(ctx.counts())
        all_names.update(ctx.names())
    if counts:
        all_counts.update(counts)
    if names:
        all_names.update(names)

    success = result in SUCCESS_RESULTS[job]
    first_pass = is_first_pass(job, result, all_counts)
    cleaned_tools = _clean_tool_counts(tool_counts_by_run)

    fields = [
        f"job={job.value}",
        f"repo={repo if _REPO.fullmatch(repo) else _NONE}",
        f"item={_item(item)}",
        f"result={_name(result)}",
        f"success={str(success).lower()}",
        f"class={failure.value if failure else _NONE}",
        f"infra={str(failure in INFRA_CLASSES).lower()}",
        f"first_pass={str(first_pass).lower()}",
    ]
    if job in EFFORT_JOBS:
        fields.append(f"effort={_effort(effort)}")
    fields += [f"{_name(key)}={max(int(value), 0)}" for key, value in all_counts.items()]
    fields += [
        f"{_name(key)}={(_model_name if key in _MODEL_NAME_FIELDS else _name)(value)}"
        for key, value in all_names.items()
    ]
    if cleaned_tools:
        fields.append(
            f"tool_calls={json.dumps(cleaned_tools, separators=(',', ':'), sort_keys=True)}"
        )
    if (brain := _JOB_BRAIN.get()) is not None:
        fields += brain.fields()
    fields.append(f"pipeline={PIPELINE_VERSION}")
    fields.append(f"unit={_name(unit) if unit else _TEXT_NONE}")
    fields.append(f"version={__version__}")
    if engine is not None:
        fields.append(f"engine={_name(engine)}")
    extra = {"tool_calls": cleaned_tools} if cleaned_tools else None
    logger.info("%s %s", LINE_PREFIX, " ".join(fields), extra=extra)


def log_job_line(message: str, *, level: int = logging.INFO) -> None:
    """Write a redacted status or error message to the job result logger (#8573).

    Inside `job_lines_to_stderr`, logs on `logger` (`devops_cli.roadmap.job_result`) so stderr
    receives single-line JSON with `level` and `time`. Outside a job log context, falls back to
    Rich output (`print_error` for `logging.ERROR` and above, `print_info` otherwise).
    """
    from devops_cli.security.sanitizer import redact_text

    redacted = redact_text(message)
    if _JOB_LINES_ACTIVE.get():
        logger.log(level, "%s", redacted)
        return
    from devops_cli.output import print_error, print_info

    if level >= logging.ERROR:
        print_error(redacted, safe=True)
    else:
        print_info(redacted, safe=True)


@contextmanager
def job_lines_to_stderr() -> Iterator[None]:
    """Write the `INFO` lines of the round log, `log_job_line` messages, and the result lines to
    stderr as JSON, in the form of the Service lines, while the block runs: each line has its time
    and its level (#8410, #8573). Also routes `logging.lastResort` through `JsonLogFormatter`
    while active so telemetry fallback warnings carry a level and a time."""
    from devops_cli.server.json_logs import JsonLogFormatter
    from devops_cli.telemetry.logging_bridge import TraceCorrelationFilter
    from devops_cli.telemetry.repo_context import RepoContextFilter

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonLogFormatter())
    handler.addFilter(TraceCorrelationFilter())
    handler.addFilter(RepoContextFilter())
    last_resort = logging.StreamHandler(sys.stderr)
    last_resort.setLevel(logging.WARNING)
    last_resort.setFormatter(JsonLogFormatter())
    last_resort.addFilter(TraceCorrelationFilter())
    last_resort.addFilter(RepoContextFilter())
    previous_last_resort = logging.lastResort
    logging.lastResort = last_resort
    loggers = [logging.getLogger(name) for name in _LINE_LOGGERS]
    levels = [each.level for each in loggers]
    for each in loggers:
        each.addHandler(handler)
        each.setLevel(logging.INFO)
    token = _JOB_LINES_ACTIVE.set(True)
    try:
        yield
    finally:
        _JOB_LINES_ACTIVE.reset(token)
        logging.lastResort = previous_last_resort
        for each, level in zip(loggers, levels, strict=True):
            each.removeHandler(handler)
            each.setLevel(level)


@dataclass(frozen=True)
class JobResultContract:
    """Contract row describing how one roadmap job writes result lines (#5534)."""

    job: RoadmapJob
    source: str
    results: str
    counts_and_names: str
    intended_notes: str = ""


_BRAIN_FIELDS: Final[str] = (
    "The line of a run whose `publish` phase ran holds what it got of the project brain (#9695): "
    "`brain_arm` (`digest` or `holdout`), `brain_exposed_count`, `brain_wrong_flags`, "
    "`brain_unsent` (proposals that the store did not take), `brain_dropped` (proposals files "
    "that were refused) and `brain_exposed`, the ids of the entries of its digest as one JSON list."
)
JOB_RESULTS: Final[tuple[JobResultContract, ...]] = (
    JobResultContract(
        job=RoadmapJob.STAGE,
        source="Each item tried by a stage Job or round; check-in writer or recovered failed end.",
        results="`staged`, `needs_split`, `failed`, `degenerate`, `stopped`",
        counts_and_names=(
            "`attempt` (when checked out), `plan_calls`, `model_calls`, `tokens`, `seconds`, "
            "`plan` (pull number on `staged`), and `pull` with `row=watch` on a `stopped` line "
            "that the watch row writes for a plan draft (#11558). "
            "`model_calls` is the count of the model requests of the agent run, and an attempt "
            "with no such count leaves it out (#8205). A request that fails before any output is "
            "not counted, as the spend ledger does not count it. The check of a plan has its own "
            "log line (`The check of the plan ended`), and its model calls and its cost are not "
            "in this line (#12055). The agent run of the three-container Job "
            "is one plan call, whatever its count of model requests, so a staged attempt with no "
            "fix round is a first pass. An attempt that starts from a kept plan has no "
            "`plan_calls` (#5166). The line of an agent run that the spend ledger counted holds "
            "`cost_usd_micros`, `models`, `input_tokens_p50`, `input_tokens_max`, `model` and "
            "`route`, as the line of refine does; a run with no counted request has none of them "
            "(#9645). " + _BRAIN_FIELDS
        ),
    ),
    JobResultContract(
        job=RoadmapJob.IMPLEMENT,
        source="Each runner Job reported by the implement row (or `watch` stop on stale drafts).",
        results="`drafted`, `yielded`, `stopped`",
        counts_and_names=(
            "`attempt` (when checked out), `repair_rounds`, `tokens`, `seconds`, `pull` "
            "(`row=watch` on stop). "
            "A `stopped` line names `step` (the key of the step, such as `pull_request`) and "
            "`error` (the class name of the error), or `none` for a stop that the runner did not "
            "record (#9275). When the runner counted the cost of the run, the line also holds "
            "`cost_usd_micros`, next to `models`, `input_tokens_p50`, `input_tokens_max`, "
            "`model` and `route` (#9645). " + _BRAIN_FIELDS
        ),
    ),
    JobResultContract(
        job=RoadmapJob.REFINE,
        source="Each item processed by a refine round (first key refusal logs `error` and stops).",
        results="Next step of the item or `error`",
        counts_and_names=(
            "`attempt` (when checked out), `tries`; `failed_<n>` for failed form/gate checks on job "
            "failure; `branch_runs` (proposal runs of the item, #11390), and above 1 also "
            "`usable_runs` (proposals that passed the checks) and `late_runs` (runs that reached "
            "their time limit: the line lacks the tokens of their open model call)"
        ),
    ),
    JobResultContract(
        job=RoadmapJob.REFINE_JUDGE,
        source="Each model review of a bot-opened Ready proposal.",
        results="`approved`, `refused`",
        counts_and_names=(
            "`round`, `findings`, `body_hash`; `finding` (the rule of the first open finding on "
            "`refused`, #9899)"
        ),
        intended_notes="each verdict that holds (before a `status/planned` or `status/new` reset)",
    ),
    JobResultContract(
        job=RoadmapJob.ALTERNATIVES,
        source="Each written check or failed alternatives check.",
        results="Verdict, `refused`, or `failed`",
        counts_and_names="`attempt` (when checked out), `searches`, `returns`, `reason`",
    ),
    JobResultContract(
        job=RoadmapJob.INTAKE,
        source="Each candidate written by an intake round.",
        results="`placed`, `duplicate`, `skipped`, `failed`",
        counts_and_names="`attempt` (when checked out), `fallbacks`",
    ),
    JobResultContract(
        job=RoadmapJob.FIX_CHECKS,
        source="Each finished fix-checks Job reported by the watch row.",
        results="`repaired`, `rebased`, `ready`, `stopped`, `skipped`, `wait`, `failed`, `none`, `error`, `deadline`",
        counts_and_names=(
            "`attempt`, `fix_checks_attempt`, `seconds`, `end` (the reason of the condition of the Job, or its state). "
            "The class of a failure is the key `class` of the result line of the step: "
            "`provider` for an agent run that a model call error ended, `limit_reached` for an "
            "agent run that used its limit, `conflict` for a rebase that stopped on a conflict "
            "and else `ci_infra`, and `ci_infra` for `wait`. The watch row gives no class for a "
            "key `class` that names no value of `FailureClass`. A Job with no result line gets "
            "the class of its end: `timeout` for `deadline`, no class for `error`, and the class "
            "of its pod end for `none`, as for `implement` (#8188)."
        ),
    ),
    JobResultContract(
        job=RoadmapJob.FIX_CONFLICT,
        source="Each finished fix-conflict Job reported by the watch row.",
        results="`resolved`, `no_conflict`, `refused`, `stopped`, `failed`, `none`, `error`, `deadline`",
        counts_and_names="`attempt`, `fix_conflict_attempt`, `seconds`, `end`",
    ),
    JobResultContract(
        job=RoadmapJob.RETITLE,
        source="Each item that `devops roadmap step retitle` checks (#5168, #5507).",
        results="`fault`, `clear`, `skipped`",
        counts_and_names="none",
        intended_notes="all three outcomes of the rule sweep are successes",
    ),
    JobResultContract(
        job=RoadmapJob.REVIEW,
        source="Each `review` step call that records a verdict or fails a model call.",
        results="`judged`, `failed`",
        counts_and_names="`round`, `model_calls`; `kind`, `mode`, `verdict`, `source`",
    ),
    JobResultContract(
        job=RoadmapJob.JEV,
        source="Each Jev decision request from a decision point or `ask-jev`.",
        results="`decided`, `failed_open`",
        counts_and_names="`retries`; `point`, `answer`",
    ),
    JobResultContract(
        job=RoadmapJob.CODE_REVIEW,
        source="Each non-dry-run `devops review` session on a PR, branch, or path.",
        results="`completed`, `partial`, `failed`",
        counts_and_names="`files`, `findings`, `chunk_retries`, `fallbacks`",
    ),
    JobResultContract(
        job=RoadmapJob.GRADE_CHECK,
        source=(
            "Each repository run of `devops roadmap step grade-check`; a run that skips for a "
            "pause with `--skip-if-paused` writes no line (#8979)."
        ),
        results="`checked`, `failed`",
        counts_and_names="none",
    ),
    JobResultContract(
        job=RoadmapJob.INFRA_APPLY,
        source=(
            "Each apply run of `devops infra apply`, or the `publish` phase of its runner Job "
            "(#9286)."
        ),
        results="`applied`, `failed`",
        counts_and_names="`hosts`, `changed`, `retries`, `seconds`, `playbook`",
    ),
    JobResultContract(
        job=RoadmapJob.INFRA_PLAN,
        source=(
            "Each run of `devops roadmap step infra-plan` that posts the plan comment, or the "
            "`publish` phase of its runner Job (#9286)."
        ),
        results="`planned`, `failed`",
        counts_and_names="`playbook`",
    ),
    JobResultContract(
        job=RoadmapJob.DOCS_AUDIT,
        source=(
            "Each repository run of `devops roadmap step docs-audit`, or the `publish` phase of "
            "its runner Job; a phase that an error stops writes `failed`, mode `off` writes no "
            "line (#8889), and a run that skips for a pause with `--skip-if-paused` writes no line "
            "(#8979). The grade reads the line of a scheduled run (container `main`) and "
            "of the `prepare` and `publish` phases, not the `failed` line of an `agent` phase "
            "(#9542)."
        ),
        results="`synced`, `planned`, `partial`, `failed`",
        counts_and_names="`groups`, `filed`, `edited`, `closed`",
    ),
    JobResultContract(
        job=RoadmapJob.PAGES_HEALTH,
        source=(
            "Each repository run of `devops roadmap step pages-health`; mode `off` writes no line "
            "(#8889), and a run that skips for a pause with `--skip-if-paused` writes no line "
            "(#8979). The grade reads the line from the container `main` (#9542)."
        ),
        results="`synced`, `planned`, `partial`, `failed`",
        counts_and_names="`groups`, `filed`, `edited`, `closed`",
    ),
    JobResultContract(
        job=RoadmapJob.BRAIN_DAILY,
        source=(
            "Each repository run of `devops roadmap brain daily` (#9640); a run in mode `off` "
            "writes no line."
        ),
        results="`applied`, `planned`, `failed`",
        counts_and_names=(
            "`proposals_accepted`, `proposals_refused`, `entries_scored`, `cases_recorded`"
        ),
    ),
)


def render_job_results_block() -> str:
    """Render the generated `JOB_RESULTS` contract section for `docs/roadmap/job-success.md`."""
    jobs_list = ", ".join(f"`{job.value}`" for job in RoadmapJob)
    infra_list = ", ".join(
        f"`{cls.value}`" for cls in sorted(INFRA_CLASSES, key=lambda item: item.value)
    )
    first_pass_parts = []
    for job, limits in FIRST_PASS.items():
        rules = ", ".join(f"`{limit.count}` <= `{limit.most}`" for limit in limits)
        first_pass_parts.append(f"`{job.value}` ({rules})")
    first_pass_text = ", ".join(first_pass_parts)

    effort_jobs = ", ".join(
        f"`{job.value}`" for job in sorted(EFFORT_JOBS, key=lambda item: item.value)
    )
    effort_values = "|".join([*sorted(_EFFORT_VALUES), _NONE])

    lines = [
        "Each roadmap job writes one line for each attempt:",
        "",
        "```text",
        f"{LINE_PREFIX} job=<job> repo=<owner/repo> item=#<n> result=<result> "
        "success=<true|false> class=<class> infra=<true|false> first_pass=<true|false> "
        f"[effort=<{effort_values}>] "
        f"<count>=<n> ... pipeline={PIPELINE_VERSION} unit=<unit|-> version=<version>",
        "```",
        "",
        f"- **`job`**: {jobs_list}.",
        "- **`success`**: `true` when `result` is in `SUCCESS_RESULTS[job]` (Intended result below).",
        "- **`class`**: failure class from `roadmap/failure.py`, or `none`.",
        f"- **`infra`**: `true` when `class` is in `INFRA_CLASSES` ({infra_list}).",
        f"- **`first_pass`**: `true` when intended result and rule holds ({first_pass_text}).",
        f"- **`effort`**: `{effort_values}` on {effort_jobs} lines (#6008), read from the `effort/*` label of the item at the attempt.",
        f"- **`pipeline`**: `PIPELINE_VERSION` (`{PIPELINE_VERSION}`), independent of release version.",
        f"- **Name charset**: values match `{NAME_CHARSET_PATTERN}` else `{_OTHER}`.",
        "",
        "| Job | Where the line comes from | Results | Intended result | Counts and names |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for entry in JOB_RESULTS:
        intended = ", ".join(f"`{value}`" for value in sorted(SUCCESS_RESULTS[entry.job]))
        if entry.intended_notes:
            intended = f"{intended} ({entry.intended_notes})"
        lines.append(
            f"| `{entry.job.value}` | {entry.source} | {entry.results} | "
            f"{intended} | {entry.counts_and_names} |"
        )
    return "\n".join(lines)


__all__ = [
    "EFFORT_JOBS",
    "FIRST_PASS",
    "INFRA_CLASSES",
    "JOB_RESULTS",
    "JOB_RESULTS_MARKER",
    "LINE_PREFIX",
    "NAME_CHARSET_PATTERN",
    "PIPELINE_VERSION",
    "RESULT_LINES",
    "RESULT_LINE_SELECTOR",
    "SUCCESS_RESULTS",
    "WATCH_STOP",
    "AttemptContext",
    "BrainArm",
    "CodeReviewResult",
    "CountLimit",
    "FindingStepResult",
    "GradeCheckResult",
    "InfraApplyResult",
    "InfraPlanResult",
    "JevResult",
    "JobBrain",
    "JobResultContract",
    "RoadmapJob",
    "attempt_context",
    "is_first_pass",
    "item_effort",
    "job_brain",
    "job_lines_to_stderr",
    "log_job_line",
    "log_job_result",
    "record_attempt_ai",
    "record_attempt_gh",
    "record_attempt_tool",
    "record_attempt_trial",
    "render_job_results_block",
    "stop_names",
]
