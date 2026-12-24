"""Single registry and enum of roadmap job comments (#6200)."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final
from urllib.parse import quote, unquote

from devops_cli.config.constants import (
    CONST_AI_REVIEW_COMMENT_MARKER,
    CONST_AI_REVIEW_HEAD_MARKER,
    CONST_PR_EVIDENCE_MARKER,
    CONST_PR_REVIEW_RECORD_MARKER,
    CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER,
    CONST_ROADMAP_CONSOLIDATE_COMMENT_MARKER,
    CONST_ROADMAP_DRAFT_READINESS_MARKER,
    CONST_ROADMAP_FINDING_ISSUES_COMMENT_MARKER,
    CONST_ROADMAP_FIX_CHECKS_COMMENT_MARKER,
    CONST_ROADMAP_FIX_PLAN_COMMENT_MARKER,
    CONST_ROADMAP_GRADE_CHECK_COMMENT_MARKER,
    CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
    CONST_ROADMAP_IMPLEMENT_RUN_KEY_MARKER,
    CONST_ROADMAP_IMPLEMENT_RUN_MARKER,
    CONST_ROADMAP_INCIDENT_COMMENT_MARKER,
    CONST_ROADMAP_INFRA_APPLY_FAILURE_MARKER,
    CONST_ROADMAP_INFRA_APPLY_MARKER,
    CONST_ROADMAP_INFRA_PLAN_MARKER,
    CONST_ROADMAP_INHERIT_COMMENT_MARKER,
    CONST_ROADMAP_INTAKE_REASON_MARKER,
    CONST_ROADMAP_JOB_KEY_PREFIX,
    CONST_ROADMAP_ONBOARD_ISSUE_MARKER,
    CONST_ROADMAP_PLAN_DRIFT_MARKER,
    CONST_ROADMAP_PR_CONFLICTS_MARKER,
    CONST_ROADMAP_PRE_MERGE_MARKER,
    CONST_ROADMAP_PROJECT_REVIEW_COMMENT_MARKER,
    CONST_ROADMAP_REFINE_COMMENT_MARKER,
    CONST_ROADMAP_REFINE_OUTSIDE_MARKER,
    CONST_ROADMAP_RELEASE_MARKER,
    CONST_ROADMAP_RESOLVE_COMMENT_MARKER,
    CONST_ROADMAP_RETITLE_COMMENT_MARKER,
    CONST_ROADMAP_REVIEW_COMMENT_MARKER,
    CONST_ROADMAP_REVIEW_KEY_MARKER,
    CONST_ROADMAP_SPLIT_COMMENT_MARKER,
    CONST_ROADMAP_STAGE_COMMENT_MARKER,
    CONST_ROADMAP_STAGE_REJECTED_MARKER,
    CONST_ROADMAP_TASK_COMMENT_MARKER,
    CONST_ROADMAP_WATCH_MARKER,
    CONST_ROADMAP_WATCH_PERSON_BRANCH_MARKER,
)


class CommentJob(StrEnum):
    """Every roadmap and pull-request job that posts or edits comments (#6200)."""

    RETITLE = "retitle"
    REFINE = "refine"
    REFINE_OUTSIDE = "refine_outside"
    ALTERNATIVES = "alternatives"
    INTAKE = "intake"
    STAGE = "stage"
    STAGE_REJECTED = "stage_rejected"
    PLAN_DRIFT = "plan_drift"
    IMPLEMENT = "implement"
    IMPLEMENT_RUN = "implement_run"
    FIX_PLAN = "fix_plan"
    FIX_CHECKS = "fix_checks"
    PR_CONFLICTS = "pr_conflicts"
    PRE_MERGE = "pre_merge"
    DRAFT_READINESS = "draft_readiness"
    WATCH_PERSON_BRANCH = "watch_person_branch"
    WATCH = "watch"
    RELEASE = "release"
    REVIEW = "review"
    AI_REVIEW = "ai_review"
    RESOLVE = "resolve"
    SPLIT = "split"
    INFRA_APPLY = "infra_apply"
    INFRA_PLAN = "infra_plan"
    PR_EVIDENCE = "pr_evidence"
    PR_REVIEW_RECORD = "pr_review_record"
    ONBOARD = "onboard"
    CONSOLIDATE = "consolidate"
    INCIDENT = "incident"
    FINDING_ISSUES = "finding_issues"
    GRADE_CHECK = "grade_check"
    INHERIT = "inherit"
    PROJECT_REVIEW = "project_review"
    TASK = "task"


class CommentKind(StrEnum):
    """Whether a job comment edits one state comment in place (`state`) or appends on changed facts (`event`)."""

    STATE = "state"
    EVENT = "event"


@dataclass(frozen=True)
class CommentTarget:
    """Issue or pull request target for `RoadmapStore.job_comment` (#6200)."""

    number: int
    is_pull_request: bool = False

    @classmethod
    def issue(cls, number: int) -> CommentTarget:
        return cls(number=number, is_pull_request=False)

    @classmethod
    def pull_request(cls, number: int) -> CommentTarget:
        return cls(number=number, is_pull_request=True)


def pull_request_target(number: int) -> CommentTarget:
    """Create a pull request `CommentTarget` for `number`."""
    return CommentTarget(number=number, is_pull_request=True)


@dataclass(frozen=True)
class JobComment:
    """A job comment request written by the single store/client writer (#6200).

    `merge` takes the state comment that the writer found and returns the new body, for
    a comment that keeps what it already holds. `body` is the text of a new comment (#11191).
    """

    job: CommentJob
    key: str
    kind: CommentKind = CommentKind.EVENT
    body: str = ""
    facts: Mapping[str, Any] = field(default_factory=dict)
    allow_repeat: bool = False
    merge: Callable[[Any], str] | None = None


@dataclass(frozen=True)
class CommentSpec:
    """Registry definition for one `CommentJob`."""

    job: CommentJob
    marker: str
    row: str
    legacy_prefixes: tuple[str, ...] = ()


@dataclass(frozen=True)
class ParsedKeyLine:
    """Parsed metadata from a hidden registry key line."""

    job: CommentJob
    kind: CommentKind
    key: str
    facts_hash: str | None = None


_RELEASE_LEGACY_MARKER: Final = "<!-- devops roadmap release -->"

_SPECS: Final[tuple[CommentSpec, ...]] = (
    CommentSpec(CommentJob.RETITLE, CONST_ROADMAP_RETITLE_COMMENT_MARKER, "retitle"),
    CommentSpec(CommentJob.REFINE, CONST_ROADMAP_REFINE_COMMENT_MARKER, "refine"),
    CommentSpec(CommentJob.REFINE_OUTSIDE, CONST_ROADMAP_REFINE_OUTSIDE_MARKER, "refine"),
    CommentSpec(CommentJob.ALTERNATIVES, CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER, "alternatives"),
    CommentSpec(CommentJob.INTAKE, CONST_ROADMAP_INTAKE_REASON_MARKER, "intake"),
    CommentSpec(CommentJob.STAGE, CONST_ROADMAP_STAGE_COMMENT_MARKER, "stage"),
    CommentSpec(CommentJob.STAGE_REJECTED, CONST_ROADMAP_STAGE_REJECTED_MARKER, "stage"),
    CommentSpec(CommentJob.PLAN_DRIFT, CONST_ROADMAP_PLAN_DRIFT_MARKER, "stage"),
    CommentSpec(CommentJob.IMPLEMENT, CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER, "implement"),
    CommentSpec(
        CommentJob.IMPLEMENT_RUN,
        CONST_ROADMAP_IMPLEMENT_RUN_MARKER,
        "implement",
        legacy_prefixes=("<!-- devops roadmap implement run:",),
    ),
    CommentSpec(CommentJob.FIX_PLAN, CONST_ROADMAP_FIX_PLAN_COMMENT_MARKER, "fix_plan"),
    CommentSpec(CommentJob.FIX_CHECKS, CONST_ROADMAP_FIX_CHECKS_COMMENT_MARKER, "fix_checks"),
    CommentSpec(CommentJob.PR_CONFLICTS, CONST_ROADMAP_PR_CONFLICTS_MARKER, "watch"),
    CommentSpec(CommentJob.PRE_MERGE, CONST_ROADMAP_PRE_MERGE_MARKER, "watch"),
    CommentSpec(CommentJob.DRAFT_READINESS, CONST_ROADMAP_DRAFT_READINESS_MARKER, "watch"),
    CommentSpec(CommentJob.WATCH_PERSON_BRANCH, CONST_ROADMAP_WATCH_PERSON_BRANCH_MARKER, "watch"),
    CommentSpec(CommentJob.WATCH, CONST_ROADMAP_WATCH_MARKER, "watch"),
    CommentSpec(
        CommentJob.RELEASE,
        _RELEASE_LEGACY_MARKER,
        "watch",
        legacy_prefixes=("<!-- devops roadmap release ",),
    ),
    CommentSpec(
        CommentJob.REVIEW,
        CONST_ROADMAP_REVIEW_COMMENT_MARKER,
        "review",
        legacy_prefixes=("<!-- devops roadmap review:",),
    ),
    CommentSpec(
        CommentJob.AI_REVIEW,
        CONST_AI_REVIEW_COMMENT_MARKER,
        "review",
        legacy_prefixes=("<!-- devops review pr:",),
    ),
    CommentSpec(CommentJob.RESOLVE, CONST_ROADMAP_RESOLVE_COMMENT_MARKER, "resolve"),
    CommentSpec(CommentJob.SPLIT, CONST_ROADMAP_SPLIT_COMMENT_MARKER, "split"),
    CommentSpec(
        CommentJob.INFRA_APPLY,
        CONST_ROADMAP_INFRA_APPLY_MARKER,
        "fix_checks",
        legacy_prefixes=("<!-- devops roadmap infra-apply failure:",),
    ),
    CommentSpec(CommentJob.INFRA_PLAN, CONST_ROADMAP_INFRA_PLAN_MARKER, "fix_checks"),
    CommentSpec(CommentJob.PR_EVIDENCE, CONST_PR_EVIDENCE_MARKER, "watch"),
    CommentSpec(CommentJob.PR_REVIEW_RECORD, CONST_PR_REVIEW_RECORD_MARKER, "review"),
    CommentSpec(CommentJob.ONBOARD, CONST_ROADMAP_ONBOARD_ISSUE_MARKER, "stage"),
    CommentSpec(CommentJob.CONSOLIDATE, CONST_ROADMAP_CONSOLIDATE_COMMENT_MARKER, "stage"),
    CommentSpec(CommentJob.INCIDENT, CONST_ROADMAP_INCIDENT_COMMENT_MARKER, "watch"),
    CommentSpec(CommentJob.FINDING_ISSUES, CONST_ROADMAP_FINDING_ISSUES_COMMENT_MARKER, "resolve"),
    CommentSpec(CommentJob.GRADE_CHECK, CONST_ROADMAP_GRADE_CHECK_COMMENT_MARKER, "watch"),
    CommentSpec(CommentJob.INHERIT, CONST_ROADMAP_INHERIT_COMMENT_MARKER, "stage"),
    CommentSpec(CommentJob.TASK, CONST_ROADMAP_TASK_COMMENT_MARKER, "task"),
    CommentSpec(
        CommentJob.PROJECT_REVIEW,
        CONST_ROADMAP_PROJECT_REVIEW_COMMENT_MARKER,
        "review",
        legacy_prefixes=("<!-- devops-project-review window=",),
    ),
)

COMMENT_REGISTRY: Final[Mapping[CommentJob, CommentSpec]] = MappingProxyType(
    {spec.job: spec for spec in _SPECS}
)
JOB_COMMENT_MARKERS: Final[tuple[str, ...]] = tuple(spec.marker for spec in _SPECS)
COMMENT_JOBS: Final[tuple[tuple[str, str], ...]] = tuple((spec.marker, spec.row) for spec in _SPECS)

_MARKER_TO_SPEC: Final[dict[str, CommentSpec]] = {spec.marker: spec for spec in _SPECS}
_KEY_LINE_RE: Final = re.compile(
    rf"^{re.escape(CONST_ROADMAP_JOB_KEY_PREFIX)}"
    r"job=(?P<job>[a-z0-9_]+) kind=(?P<kind>state|event) key=(?P<key>\S+)"
    r"(?: hash=(?P<hash>[0-9a-f]{64}))? -->$"
)


def encode_key(key: str) -> str:
    """Encode `key` losslessly into a whitespace-free token safe inside HTML comments."""
    encoded = quote(key, safe="_.:/#")
    return encoded.replace("--", "%2D%2D")


def decode_key(token: str) -> str:
    """Decode a token produced by `encode_key`."""
    return unquote(token)


def sorted_facts_hash(facts: Mapping[str, Any]) -> str:
    """Compute SHA-256 over canonical sorted JSON of `facts` (#6200)."""
    payload = json.dumps(
        dict(facts), sort_keys=True, ensure_ascii=True, separators=(",", ":"), default=str
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def format_key_line(
    job: CommentJob,
    kind: CommentKind,
    key: str,
    *,
    facts_hash: str | None = None,
) -> str:
    """Render the trailing hidden registry key line for `(job, kind, key)`."""
    base = f"{CONST_ROADMAP_JOB_KEY_PREFIX}job={job.value} kind={kind.value} key={encode_key(key)}"
    if facts_hash is not None:
        base += f" hash={facts_hash}"
    return f"{base} -->"


def parse_key_line(body: str) -> ParsedKeyLine | None:
    """Parse the trailing (or standalone) hidden key line in `body`, or None."""
    for raw in reversed(body.splitlines()):
        stripped = raw.strip()
        if not stripped:
            continue
        match = _KEY_LINE_RE.fullmatch(stripped)
        if match is None:
            continue
        try:
            job = CommentJob(match.group("job"))
            kind = CommentKind(match.group("kind"))
        except ValueError:
            return None
        return ParsedKeyLine(
            job=job,
            kind=kind,
            key=decode_key(match.group("key")),
            facts_hash=match.group("hash"),
        )
    return None


def _match_header_line(line: str) -> CommentSpec | None:
    if spec := _MARKER_TO_SPEC.get(line):
        return spec
    for spec in _SPECS:
        if any(line.startswith(prefix) and line.endswith("-->") for prefix in spec.legacy_prefixes):
            return spec
    return None


def classify_comment_job(body: str) -> CommentSpec | None:
    """Classify `body` using its registry key line or leading standalone marker lines.

    Inline marker text inside prose paragraphs never matches (#6200).
    """
    if parsed := parse_key_line(body):
        return COMMENT_REGISTRY[parsed.job]
    for raw in body.splitlines():
        stripped = raw.strip()
        if not stripped:
            continue
        if not (stripped.startswith("<!--") and stripped.endswith("-->")):
            break
        if spec := _match_header_line(stripped):
            return spec
    return None


def is_registered_job_comment(body: str) -> bool:
    """Whether `body` is a comment written by a registered job (#6200)."""
    return classify_comment_job(body) is not None


def release_marker(tag: str, kind: str) -> str:
    """Format the registered marker line for release `tag` and pass `kind`."""
    return CONST_ROADMAP_RELEASE_MARKER.format(tag=tag, kind=kind)


def implement_run_marker(run: str) -> str:
    """Format the registered marker line for implement `run`."""
    return CONST_ROADMAP_IMPLEMENT_RUN_KEY_MARKER.format(run=run)


def review_key_marker(key: str) -> str:
    """Format the registered marker line for roadmap review `key`."""
    return CONST_ROADMAP_REVIEW_KEY_MARKER.format(key=key)


def ai_review_head_marker(head: str) -> str:
    """Format the registered marker line for AI PR review of commit `head`."""
    return CONST_AI_REVIEW_HEAD_MARKER.format(head=head)


def infra_apply_failure_marker(repo: str, host: str) -> str:
    """Format the registered marker line for infra-apply failure tracking."""
    return CONST_ROADMAP_INFRA_APPLY_FAILURE_MARKER.format(repo=repo, host=host)


__all__ = [
    "COMMENT_JOBS",
    "COMMENT_REGISTRY",
    "JOB_COMMENT_MARKERS",
    "CommentJob",
    "CommentKind",
    "CommentSpec",
    "CommentTarget",
    "JobComment",
    "ParsedKeyLine",
    "ai_review_head_marker",
    "classify_comment_job",
    "decode_key",
    "encode_key",
    "format_key_line",
    "implement_run_marker",
    "infra_apply_failure_marker",
    "is_registered_job_comment",
    "parse_key_line",
    "pull_request_target",
    "release_marker",
    "review_key_marker",
    "sorted_facts_hash",
]
