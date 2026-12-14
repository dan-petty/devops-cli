"""Urgency facts and Priority derivation for `devops roadmap intake` (#9557).

Intake asks the model for urgency facts (`criterion`, `quote`) alongside a fallback Priority.
Code checks each fact against the full title and body (and, for `blocks_p0` / `blocks_p1`, the
blocked issues under a Dependencies heading and their recorded priorities in the store), then
derives the Priority from the passing facts, confirmed evidence, and the model fallback.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

from devops_cli.config.constants import (
    CONST_ROADMAP_CRITICAL_PRIORITY,
    CONST_ROADMAP_P1_PRIORITY,
    CONST_ROADMAP_P2_PRIORITY,
    CONST_ROADMAP_P3_PRIORITY,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import issue_references
from devops_cli.roadmap.stores.store import IssueRecord, field_values


class _IssueReader(Protocol):
    """Minimal store seam needed to read blocked issue priorities."""

    def issues(self) -> Sequence[IssueRecord]: ...


# Criterion keys in the reply schema and the Priority each criterion supports.
PRIORITY_FACT_CRITERIA: Final[dict[str, str]] = {
    "user_facing_problem": CONST_ROADMAP_CRITICAL_PRIORITY,
    "data_corruption": CONST_ROADMAP_CRITICAL_PRIORITY,
    "slo_violation": CONST_ROADMAP_CRITICAL_PRIORITY,
    "live_critical_security": CONST_ROADMAP_CRITICAL_PRIORITY,
    "service_jobs_fail": CONST_ROADMAP_CRITICAL_PRIORITY,
    "blocks_p0": CONST_ROADMAP_CRITICAL_PRIORITY,
    "ci_fails": CONST_ROADMAP_CRITICAL_PRIORITY,
    "ci_slow": CONST_ROADMAP_CRITICAL_PRIORITY,
    "error_rate_degradation": CONST_ROADMAP_P1_PRIORITY,
    "retries": CONST_ROADMAP_P1_PRIORITY,
    "ai_spend": CONST_ROADMAP_P1_PRIORITY,
    "blocks_p1": CONST_ROADMAP_P1_PRIORITY,
    "live_high_security": CONST_ROADMAP_P1_PRIORITY,
}
PRIORITY_FACT_KEYS: Final[tuple[str, ...]] = tuple(PRIORITY_FACT_CRITERIA)

_BLOCKER_CRITERIA: Final[frozenset[str]] = frozenset({"blocks_p0", "blocks_p1"})
_PRIORITY_RANK: Final[dict[str, int]] = {
    CONST_ROADMAP_CRITICAL_PRIORITY: 0,
    CONST_ROADMAP_P1_PRIORITY: 1,
    CONST_ROADMAP_P2_PRIORITY: 2,
    CONST_ROADMAP_P3_PRIORITY: 3,
}
_ISSUE_REF_TOKEN_RE: Final[re.Pattern[str]] = re.compile(r"(?<![A-Za-z0-9_/-])#([1-9]\d*)\b")


@dataclass(frozen=True)
class PriorityFact:
    """One urgency fact the model proposed: a criterion key and a quote from the candidate."""

    criterion: str
    quote: str


@dataclass(frozen=True)
class RefusedFact:
    """One urgency fact that code refused, with its refusal reason."""

    fact: PriorityFact
    reason: str


@dataclass(frozen=True)
class CheckedFacts:
    """The result of checking every urgency fact of a proposal."""

    passed: tuple[PriorityFact, ...] = ()
    refused: tuple[RefusedFact, ...] = ()


def mask_body_issue_refs(text: str, body_refs: Collection[int]) -> str:
    """Replace each `#N` that appears in `body_refs` with `an issue`."""
    if not body_refs:
        return text
    return _ISSUE_REF_TOKEN_RE.sub(
        lambda match: "an issue" if int(match.group(1)) in body_refs else match.group(0),
        text,
    )


def _blocked_issue_priorities(body: str, store: _IssueReader) -> dict[int, str]:
    """Map each own-repository issue number blocked under Dependencies to its Priority label."""
    from devops_cli.roadmap.refine.refine import body_blocks, own_blockers

    blocked = set(own_blockers(body_blocks(body)))
    if not blocked:
        return {}
    priorities: dict[int, str] = {}
    for issue in store.issues():
        if issue.number not in blocked:
            continue
        priority = field_values(issue.labels, {}).get("priority")
        if priority:
            priorities[issue.number] = priority
    return priorities


def _blocker_holds(
    fact: PriorityFact,
    blocked_priorities: dict[int, str],
) -> bool:
    """Whether a blocked own-repository issue matches or exceeds the criterion's Priority."""
    if not blocked_priorities:
        return False
    needed_rank = _PRIORITY_RANK[PRIORITY_FACT_CRITERIA[fact.criterion]]
    quoted = issue_references(fact.quote)
    numbers = (set(quoted) & set(blocked_priorities)) if quoted else set(blocked_priorities)
    return any(_PRIORITY_RANK.get(blocked_priorities[num], 99) <= needed_rank for num in numbers)


def check_facts(
    facts: Sequence[PriorityFact],
    *,
    title: str,
    body: str,
    store: _IssueReader,
) -> CheckedFacts:
    """Check each fact's quote against `title`/`body` and any blocker fact against `store`."""
    if not facts:
        return CheckedFacts()
    haystack = f"{title}\n{body}"
    blocked_priorities: dict[int, str] | None = None
    passed: list[PriorityFact] = []
    refused: list[RefusedFact] = []
    for fact in facts:
        if not fact.quote or fact.quote not in haystack:
            refused.append(
                RefusedFact(fact=fact, reason=MESSAGES.roadmap.intake_fact_refused_quote)
            )
            continue
        if fact.criterion in _BLOCKER_CRITERIA:
            if blocked_priorities is None:
                blocked_priorities = _blocked_issue_priorities(body, store)
            if not _blocker_holds(fact, blocked_priorities):
                refused.append(
                    RefusedFact(fact=fact, reason=MESSAGES.roadmap.intake_fact_refused_blocker)
                )
                continue
        passed.append(fact)
    return CheckedFacts(passed=tuple(passed), refused=tuple(refused))


def compute_priority(
    checked: CheckedFacts,
    *,
    model_priority: str,
    evidence_confirmed: bool,
) -> tuple[str, str]:
    """Derive `(priority, cap_reason)` from checked facts, confirmed evidence, and fallback."""
    if any(
        PRIORITY_FACT_CRITERIA[fact.criterion] == CONST_ROADMAP_CRITICAL_PRIORITY
        for fact in checked.passed
    ):
        return CONST_ROADMAP_CRITICAL_PRIORITY, ""
    if evidence_confirmed:
        return CONST_ROADMAP_CRITICAL_PRIORITY, ""
    if any(
        PRIORITY_FACT_CRITERIA[fact.criterion] == CONST_ROADMAP_P1_PRIORITY
        for fact in checked.passed
    ):
        return CONST_ROADMAP_P1_PRIORITY, ""
    if model_priority == CONST_ROADMAP_CRITICAL_PRIORITY:
        return CONST_ROADMAP_P1_PRIORITY, MESSAGES.roadmap.intake_priority_capped_p0
    if model_priority == CONST_ROADMAP_P1_PRIORITY:
        return CONST_ROADMAP_P2_PRIORITY, MESSAGES.roadmap.intake_priority_capped_p1
    return model_priority, ""
