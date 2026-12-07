"""Shared agent-or-person classification for post-merge and post-release steps (#8455).

Both `refine` and `resolve_answer` import this module so the rule that separates
`Pending an agent after the release` (post-release live proofs and live reads that a command runs)
from `Pending a person after the merge` (merges and owner-only steps) stays single-sourced.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Final

from devops_cli.roadmap.owner_steps import owner_class_of

POST_MERGE_PERSON_CRITERION: Final[str] = "Pending a person after the merge"
POST_RELEASE_AGENT_CRITERION: Final[str] = "Pending an agent after the release"

_PERSON_STEP_PREFIX: Final[re.Pattern[str]] = re.compile(
    r"^pending\s+(?:a\s+)?person(?:\s+after\s+the\s+merge)?\s*:\s*",
    re.IGNORECASE,
)
_POST_MERGE_PREBUILD_WORDS: Final[re.Pattern[str]] = re.compile(
    r"\b(?:secret|repository setting|host|config\.yaml|deploy key|disk|hardware|rotate|spend limit|drain)\b",
    re.IGNORECASE,
)
_POST_MERGE_QUESTION_PREFIX: Final[re.Pattern[str]] = re.compile(r"\b(?:who|when)\b", re.IGNORECASE)
_POST_MERGE_MERGE_VERB: Final[re.Pattern[str]] = re.compile(r"\bmerg(?:e|es)\b", re.IGNORECASE)
_POST_MERGE_TARGET: Final[re.Pattern[str]] = re.compile(
    r"\b(?:pull request|pr|record|adr|change|draft)\b",
    re.IGNORECASE,
)
_POST_RELEASE_CHECK: Final[re.Pattern[str]] = re.compile(
    r"\b(?:confirms?|proves?|runs?|verifies?|checks?|reads?)\b",
    re.IGNORECASE,
)
_POST_RELEASE_SUBJECT: Final[re.Pattern[str]] = re.compile(
    r"\b(?:live\s+(?:proof|keys?|check|read|metrics?|logs?|traces?)|proof|check|dashboards?)\b",
    re.IGNORECASE,
)
_POST_RELEASE_TIMING: Final[re.Pattern[str]] = re.compile(
    r"\bafter\s+(?:the\s+)?(?:merge\s+and\s+(?:the\s+)?)?(?:merge|release)\b",
    re.IGNORECASE,
)
_COMMAND_SPAN: Final[re.Pattern[str]] = re.compile(r"`([^`]+)`")
_DEVOPS_COMMAND: Final[re.Pattern[str]] = re.compile(
    r"\b(?:uv\s+run\s+)?devops(?:\s+[a-z0-9-]+)+",
    re.IGNORECASE,
)
_TEMPO_WORDS: Final[re.Pattern[str]] = re.compile(
    r"\b(?:tempo|telemetry\s+profile)\b", re.IGNORECASE
)


class PostMergeStepKind(StrEnum):
    """Whether a post-merge step belongs to an agent or stays with a person."""

    PERSON = "person"
    AGENT = "agent"


def post_merge_step_kind(question: str, answer: str = "") -> PostMergeStepKind | None:
    """Classify a `person` or `P_STEP` text as `AGENT`, `PERSON`, or `None` (pre-build)."""
    if _POST_MERGE_PREBUILD_WORDS.search(question):
        return None
    has_prefix = bool(_POST_MERGE_QUESTION_PREFIX.search(question)) or bool(
        _PERSON_STEP_PREFIX.match(question.strip())
    )
    if _POST_MERGE_MERGE_VERB.search(question) and _POST_MERGE_TARGET.search(question):
        return PostMergeStepKind.PERSON if has_prefix else None
    combined = f"{question} {answer}".strip()
    is_live_proof = bool(
        _POST_RELEASE_CHECK.search(question) and _POST_RELEASE_SUBJECT.search(question)
    )
    has_command = bool(_DEVOPS_COMMAND.search(combined))
    is_resolved_step = bool(_PERSON_STEP_PREFIX.match(question.strip()))
    if (is_live_proof or has_command) and (
        _POST_RELEASE_TIMING.search(combined) or is_resolved_step
    ):
        if owner_class_of(question) is not None or owner_class_of(answer) is not None:
            return PostMergeStepKind.PERSON
        return PostMergeStepKind.AGENT
    return None


def post_merge_criterion_text(text: str) -> str:
    """Render a resolved `P_STEP` text with `Pending an agent after the release` or `Pending a person after the merge`."""
    cleaned = _PERSON_STEP_PREFIX.sub("", text).strip()
    kind = post_merge_step_kind(text)
    heading = (
        POST_RELEASE_AGENT_CRITERION
        if kind is PostMergeStepKind.AGENT
        else POST_MERGE_PERSON_CRITERION
    )
    return f"{heading}: {cleaned}"


def extract_agent_command(answer: str, question: str = "") -> str:
    """Return the read/verification command from `answer` (or `question`) when present."""
    for source in (answer, question):
        if span := _COMMAND_SPAN.search(source):
            return span.group(1).strip()
        if cmd := _DEVOPS_COMMAND.search(source):
            return cmd.group(0).strip()
    return " ".join(answer.split()) or " ".join(question.split())


def agent_retention_days(text: str) -> int:
    """Retention window in days for observability live proofs (7 for Tempo, 30 for others)."""
    return 7 if _TEMPO_WORDS.search(text) else 30


def agent_release_criterion_fields(answer: str, question: str = "") -> tuple[str, str, str, str]:
    """Return `(requirement, scenario, when, then)` for `Pending an agent after the release`."""
    command = extract_agent_command(answer, question)
    days = agent_retention_days(f"{question} {answer}")
    requirement = (
        f"After the release (earliest start: the release; latest start: {days} days after the "
        f"release), an agent MUST run `{command}` to verify the live proof."
    )
    scenario = "Post-release agent live proof"
    when = "the release is published and live"
    then = f"an agent runs `{command}` before the {days}-day retention window expires and records the result"
    return requirement, scenario, when, then
