"""Offline evaluation of intake's Priority derivation on the 17 regression cases (#9557).

Each case holds a title and body, the recorded Priority, the corrected Priority, any blocked-issue
priorities under Dependencies, and any evidence GitHub confirms. The 13 cases of
`dan-petty/devops-cli` hold the text as filed, the Priority from GitHub and the Priority after an
agent check. The 4 cases of `example/platform` are invented, and the `about` text of the file says
what their priorities mean. `evaluate_priorities` seeds a read-only `PriorityRoadmap` for each case,
plans intake as an agent-filed `NewCandidate` with no write, and scores the run Priority against the
corrected Priority using `pydantic_evals`.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from importlib.resources import files
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, TypeAdapter

from devops_cli.ai.pydantic_ai_bridge import managed_thread_event_loop
from devops_cli.config.constants import (
    CONST_ROADMAP_CRITICAL_PRIORITY,
    CONST_ROADMAP_LABELS_PATH,
)
from devops_cli.exceptions.git import GitHubFileNotFoundError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.intake.intake import Filer, NewCandidate, plan_intake
from devops_cli.roadmap.intake.intake_model import IntakeModel
from devops_cli.roadmap.stores.store import (
    Closure,
    Evidence,
    IssueComment,
    IssueRecord,
    ItemField,
    field_label,
)

PRIORITY_CASES = files("devops_cli.roadmap").joinpath("intake_priority_cases.json")
PRIORITY_EVAL_MIN_MATCHES: Final[int] = 13
PRIORITY_EVAL_REQUIRED_P0: Final[tuple[str, ...]] = (
    "dan-petty/devops-cli#9468",
    "dan-petty/devops-cli#9478",
    "dan-petty/devops-cli#9502",
)
_DATASET_NAME = "intake_priorities"


class CaseFact(BaseModel):
    """One urgency fact recorded in a priority evaluation case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    criterion: str
    quote: str


class CaseEvidence(BaseModel):
    """One evidence entry recorded in a priority evaluation case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: str
    value: str


class BlockedPriority(BaseModel):
    """One blocked own-repository issue and its recorded Priority label."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    number: int
    priority: str


class PriorityCase(BaseModel):
    """One case of `intake_priority_cases.json`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    repository: str
    number: int
    title: str
    body: str
    model_priority: str
    model_facts: tuple[CaseFact, ...] = ()
    model_evidence: CaseEvidence | None = None
    recorded_priority: str
    corrected_priority: str
    blocked_priorities: tuple[BlockedPriority, ...] = ()
    confirmed_evidence: tuple[CaseEvidence, ...] = ()

    @property
    def name(self) -> str:
        return f"{self.repository}#{self.number}"


@dataclass(frozen=True)
class PriorityCaseResult:
    """The result of evaluating one priority case."""

    name: str
    recorded: str
    corrected: str
    run: str | None
    error: str = ""

    @property
    def matched(self) -> bool:
        return not self.error and self.run == self.corrected


@dataclass(frozen=True)
class PriorityScore:
    """Aggregate score across all evaluated priority cases."""

    results: tuple[PriorityCaseResult, ...]
    min_matches: int = PRIORITY_EVAL_MIN_MATCHES
    required_p0: tuple[str, ...] = PRIORITY_EVAL_REQUIRED_P0

    @property
    def matched(self) -> int:
        return sum(result.matched for result in self.results)

    @property
    def failed(self) -> int:
        return sum(bool(result.error) for result in self.results)

    @property
    def passed(self) -> bool:
        if self.failed > 0 or self.matched < self.min_matches:
            return False
        by_name = {result.name: result for result in self.results}
        return all(
            by_name[name].run == CONST_ROADMAP_CRITICAL_PRIORITY
            for name in self.required_p0
            if name in by_name
        )


def load_priority_cases() -> list[PriorityCase]:
    """Load and validate the 17 priority evaluation cases shipped with the package."""
    raw = json.loads(PRIORITY_CASES.read_text(encoding="utf-8"))["cases"]
    return TypeAdapter(list[PriorityCase]).validate_python(raw)


@dataclass(frozen=True)
class PriorityRoadmap:
    """Read-only seeded `IntakeReads` for one priority evaluation case."""

    case: PriorityCase
    labels: str

    def issues(self) -> list[IssueRecord]:
        """One open `IssueRecord` per blocked-priority entry of the case."""
        return [
            IssueRecord(
                id=entry.number,
                number=entry.number,
                title=f"Blocked issue #{entry.number}",
                url=f"https://github.com/{self.case.repository}/issues/{entry.number}",
                body="",
                labels=(field_label(ItemField.PRIORITY, entry.priority),),
                author_association="OWNER",
            )
            for entry in self.case.blocked_priorities
        ]

    def repository_file(self, path: str, *, ref: str | None = None) -> str:
        """Return the checkout's `.github/labels.yml` and raise for any other file."""
        if path != CONST_ROADMAP_LABELS_PATH:
            raise GitHubFileNotFoundError(
                f"{self.case.repository} has no {path} on {ref or 'its default branch'}.",
                operation="roadmap.read",
                details={"path": path, "ref": ref or ""},
            )
        return self.labels

    def closures(self, number: int) -> list[Closure]:
        return []

    def comments_on(self, number: int) -> list[IssueComment]:
        return []

    def evidence_holds(self, evidence: Evidence) -> bool:
        return any(
            entry.kind == evidence.kind.value and entry.value == evidence.value
            for entry in self.case.confirmed_evidence
        )

    def fixed_before(self, since: datetime) -> list[IssueRecord]:
        return []

    def pull_paths(self, number: int) -> tuple[str, ...]:
        return ()


def evaluate_priorities(
    cases: Sequence[PriorityCase],
    model: IntakeModel,
    labels: str,
) -> PriorityScore:
    """Evaluate intake's Priority derivation on `cases` using `pydantic_evals`."""
    from pydantic_evals import Case, Dataset
    from pydantic_evals.evaluators import EqualsExpected

    by_name = {case.name: case for case in cases}

    def task(name: str) -> str:
        case = by_name[name]
        with managed_thread_event_loop():
            roadmap = PriorityRoadmap(case=case, labels=labels)
            candidate = NewCandidate(title=case.title, body=case.body, filed_by=Filer.AGENT)
            plan = plan_intake(roadmap, repo=case.repository, model=model, new=candidate)
            (decision,) = plan.decisions
            return decision.priority or ""

    dataset: Dataset[str, str, None] = Dataset(
        name=_DATASET_NAME,
        cases=[
            Case(name=case.name, inputs=case.name, expected_output=case.corrected_priority)
            for case in cases
        ],
        evaluators=[EqualsExpected()],
    )
    report: Any = dataset.evaluate_sync(task, max_concurrency=1, progress=False)
    ran = {
        case.name: PriorityCaseResult(
            name=case.name,
            recorded=by_name[case.name].recorded_priority,
            corrected=by_name[case.name].corrected_priority,
            run=case.output or None,
        )
        for case in report.cases
    }
    failed = {
        failure.name: PriorityCaseResult(
            name=failure.name,
            recorded=by_name[failure.name].recorded_priority,
            corrected=by_name[failure.name].corrected_priority,
            run=None,
            error=failure.error_message,
        )
        for failure in report.failures
    }
    return PriorityScore(results=tuple({**ran, **failed}[case.name] for case in cases))


def _priority_line(result: PriorityCaseResult) -> str:
    texts = MESSAGES.roadmap
    if result.error:
        return texts.intake_eval_error.format(name=result.name, error=result.error)
    status = "match" if result.matched else "MISS"
    return texts.intake_eval_priority_case.format(
        status=status,
        name=result.name,
        recorded=result.recorded,
        corrected=result.corrected,
        run=result.run or "none",
    )


def render_priority_score(score: PriorityScore, *, model: str, gateway: str, spend: str) -> str:
    """Format the priority evaluation report."""
    texts = MESSAGES.roadmap
    cases = len(score.results)
    lines = [
        texts.intake_eval_priority_title.format(cases=cases, model=model, gateway=gateway),
        "",
    ]
    lines += [_priority_line(result) for result in score.results]
    lines += [
        "",
        texts.intake_eval_priority_summary.format(
            matched=score.matched, cases=cases, bar=score.min_matches
        ),
        "",
        spend,
    ]
    return "\n".join(lines) + "\n"


def render_priority_dry_run(cases: Sequence[PriorityCase], *, gateway: str) -> str:
    """List each case and its one planned `intake` call without sending any request."""
    texts = MESSAGES.roadmap
    lines = [texts.intake_eval_dry_run.format(gateway=gateway), ""]
    lines += [f"- {case.name}: 1 intake call" for case in cases]
    lines += ["", texts.intake_eval_dry_run_calls.format(calls=len(cases))]
    return "\n".join(lines) + "\n"


__all__ = [
    "PRIORITY_CASES",
    "PRIORITY_EVAL_MIN_MATCHES",
    "PRIORITY_EVAL_REQUIRED_P0",
    "BlockedPriority",
    "CaseEvidence",
    "CaseFact",
    "PriorityCase",
    "PriorityCaseResult",
    "PriorityRoadmap",
    "PriorityScore",
    "evaluate_priorities",
    "load_priority_cases",
    "render_priority_dry_run",
    "render_priority_score",
]
