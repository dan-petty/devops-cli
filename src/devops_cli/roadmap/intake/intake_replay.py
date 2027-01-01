"""One intake plan whose model calls run where no request goes to GitHub (#10265, ADR 0061).

`plan_intake` reads the roadmap, asks the model, and reads the roadmap again for what the reply
names. A unit in phases holds the model key and the App key in different containers, so it makes
the plan in three steps, each with `plan_intake` itself:

1. `IntakeSnapshot.read` keeps each read before the first model call.
2. `ask_model` plans on the snapshot with the model, and keeps only what the model answered.
3. `replayed_plan` plans on the snapshot with those answers, and makes the reads that depend on
   the answers with the live store. This plan is the one that the unit writes.
"""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import TYPE_CHECKING, Any, Final

from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.exceptions.security import SecurityError
from devops_cli.roadmap.intake.intake import IntakePlan, NewCandidate, Outcome, plan_intake
from devops_cli.roadmap.intake.intake_model import (
    IntakeModel,
    ModelProposal,
    ObservingModel,
    ProposalRequest,
    UnusableProposalError,
    candidate_fallback_count,
    publish_fallback_count,
)
from devops_cli.roadmap.nearest import nearest
from devops_cli.roadmap.stores.store import Closure, IssueComment, IssueRecord

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import Evidence, IntakeReads

_NO_REPLY: Final = "The model phase gave no intake reply for this deferred part"


class _ReadsDoneError(Exception):
    """Ends the plan of `IntakeSnapshot.read` at its first model call."""


class _NoModel:
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise _ReadsDoneError

    def propose(self, request: ProposalRequest) -> ModelProposal:
        raise _ReadsDoneError


@dataclass
class IntakeSnapshot:
    """What `plan_intake` reads of a repository before its first model call."""

    listed: list[IssueRecord] = field(default_factory=list)
    fixed: list[IssueRecord] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)
    timelines: dict[int, list[Closure]] = field(default_factory=dict)

    def read(self, store: IntakeReads, candidate: NewCandidate, *, repo: str) -> None:
        """Keep the reads of the plan of `candidate`. One snapshot serves each candidate of `repo`.
        A candidate with a text that looks like a secret reads nothing, and the later steps refuse
        it in the same way."""
        reads = _Reads(self, store, keep=True)
        with suppress(_ReadsDoneError, SecurityError):
            plan_intake(reads, repo=repo, model=_NoModel(), new=candidate)


@dataclass(frozen=True)
class _Reads:
    """The reads of one plan. With `keep`, each read before the model goes to `live` and into the
    snapshot, else it comes from the snapshot. A read that depends on the answer of the model goes
    to `live`, and with no `live` it finds nothing: that plan keeps only the answers."""

    snapshot: IntakeSnapshot
    live: IntakeReads | None
    keep: bool = False

    def issues(self) -> list[IssueRecord]:
        if self.keep and self.live is not None:
            self.snapshot.listed = self.live.issues()
        return self.snapshot.listed

    def fixed_before(self, since: datetime) -> list[IssueRecord]:
        if self.keep and self.live is not None:
            self.snapshot.fixed = self.live.fixed_before(since)
        return self.snapshot.fixed

    def repository_file(self, path: str, *, ref: str | None = None) -> str:
        if self.keep and self.live is not None:
            self.snapshot.files[path] = self.live.repository_file(path, ref=ref)
        return self.snapshot.files[path]

    def closures(self, number: int) -> list[Closure]:
        if self.keep and self.live is not None:
            self.snapshot.timelines[number] = self.live.closures(number)
        return self.snapshot.timelines.get(number, [])

    def comments_on(self, number: int) -> list[IssueComment]:
        return [] if self.live is None else self.live.comments_on(number)

    def evidence_holds(self, evidence: Evidence) -> bool:
        return self.live is not None and self.live.evidence_holds(evidence)

    def pull_paths(self, number: int) -> tuple[str, ...]:
        return () if self.live is None else self.live.pull_paths(number)


@dataclass
class IntakeAnswers:
    """What the model answered for one plan: the place of each compared issue by its distance to
    the candidate, the nearest first, the proposal or why the reply was no proposal, the mark of an
    observing model, and the counts that the plan reports."""

    places: list[int] = field(default_factory=list)
    proposal: ModelProposal | None = None
    unusable: str | None = None
    observed: str | None = None
    fallbacks: int = 0
    tokens: int = 0


@dataclass
class _Asking:
    """`model`, with each answer kept in `answers`."""

    model: IntakeModel
    answers: IntakeAnswers = field(default_factory=IntakeAnswers)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = self.model.embed(texts)
        ranked = nearest(vectors[-1], list(enumerate(vectors[:-1])), len(vectors))
        places = {index: place for place, index in enumerate(ranked)}
        self.answers.places = [places[index] for index in range(len(ranked))]
        return vectors

    def propose(self, request: ProposalRequest) -> ModelProposal:
        try:
            raw = self.model.propose(request)
        except UnusableProposalError as exc:
            self.answers.unusable = str(exc)
            raise
        self.answers.fallbacks = candidate_fallback_count()
        self.answers.proposal = ModelProposal.model_validate(raw.model_dump())
        return raw

    def observe(
        self, request: ProposalRequest, triage: ModelProposal, duplicate: int | None
    ) -> str | None:
        if isinstance(self.model, ObservingModel):
            self.answers.observed = self.model.observe(request, triage, duplicate)
        return self.answers.observed


@dataclass(frozen=True)
class _Answered:
    """The model that gives the kept `answers`. Its vectors only keep the order of the places."""

    answers: IntakeAnswers

    @property
    def fallbacks(self) -> int:
        return self.answers.fallbacks

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        places = self.answers.places
        if sorted(places) != list(range(len(texts) - 1)):
            raise PhaseOutputError(_NO_REPLY)
        cosines = [1 - place / (len(places) + 1) for place in places]
        return [*([cosine, (1 - cosine**2) ** 0.5] for cosine in cosines), [1.0, 0.0]]

    def propose(self, request: ProposalRequest) -> ModelProposal:
        if self.answers.unusable is not None:
            raise UnusableProposalError(self.answers.unusable)
        if self.answers.proposal is None:
            raise PhaseOutputError(_NO_REPLY)
        publish_fallback_count(self.answers.fallbacks)
        return self.answers.proposal

    def observe(self, *_: Any) -> str | None:
        return self.answers.observed


def ask_model(
    snapshot: IntakeSnapshot, candidate: NewCandidate, *, repo: str, model: IntakeModel
) -> tuple[IntakeAnswers, bool]:
    """Ask `model` for the plan of `candidate`, and give its answers and whether intake can place
    the candidate. It sends no request to GitHub."""
    asking = _Asking(model)
    try:
        plan = plan_intake(_Reads(snapshot, None), repo=repo, model=asking, new=candidate)
    except SecurityError:
        return asking.answers, False
    asking.answers.tokens = sum(decision.tokens for decision in plan.decisions)
    return asking.answers, all(each.outcome is Outcome.PLACE for each in plan.decisions)


def replayed_plan(
    store: IntakeReads,
    snapshot: IntakeSnapshot,
    candidate: NewCandidate,
    answers: IntakeAnswers,
    *,
    repo: str,
) -> IntakePlan:
    """The plan of `candidate` with the kept `answers`: it asks no model."""
    plan = plan_intake(_Reads(snapshot, store), repo=repo, model=_Answered(answers), new=candidate)
    decisions = tuple(replace(each, tokens=answers.tokens) for each in plan.decisions)
    return replace(plan, decisions=decisions)


__all__ = ["IntakeAnswers", "IntakeSnapshot", "ask_model", "replayed_plan"]
