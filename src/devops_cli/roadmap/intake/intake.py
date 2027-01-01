"""`devops roadmap intake`: the single way new work becomes an item (#742).

A candidate is an open issue that holds no `priority/*` label, or a candidate that is not an
issue yet (`NewCandidate`), which `--title` and `--body-file` and the Python entry point
`intake_candidate` take. An item is an issue that holds a `priority/*` label (ADR 0042). Intake
plans every candidate before it writes anything, model calls included, so a model gateway that
does not answer (`ModelGatewayUnreachableError`) leaves GitHub as it was.

**Possible duplicates.** A candidate is compared with every item, open or closed, and every
issue closed as not planned, plus the candidates this run placed before it; a new candidate is
also compared with the open agent issues that hold no Priority. An issue that has sub-issues is
compared with no candidate. Its sub-issues deliver it, one pull request each (AGENTS.md rule 1), so no
candidate asks for its change. A new candidate is not compared with the issue its source links,
such as the issue it splits, nor with that issue's sub-issues, the other parts of the split
(#1985, #2265). Each text is embedded once, and the model judges the candidate against its
nearest `DEFAULT_ROADMAP_INTAKE_SHORTLIST` items, by cosine similarity. A duplicate asks for the
same change as its original: the same result and acceptance criteria, so that the delivery of
one delivers the other. A shared theme, goal, umbrella or file does not make a duplicate
(#1755). The model names an original only with the change both ask for (`shared_change`). An
original named with no shared change is not a possible duplicate: intake names it as related.
The model can also name a related item that asks for a different change, such as an umbrella, a
sibling or a neighbour (`related_to`).

The model's verdict is a flag, never an action (#2218). Intake places a possible duplicate as
it places any candidate, files a new one, and closes no issue. The report and the reason
comment name the possible original and the change the model says both ask for, and the comment
links it, so that a person, or refine, closes a real duplicate. A related item is named the
same way. An issue whose timeline shows a duplicate close that a person reversed by reopening
it skips the check. A new candidate whose title and body are those of an open issue with no
Priority, which a run that stopped after filing leaves, is that issue: intake places it and
files nothing. A new candidate whose text holds what looks like a secret is refused before it
reaches a model or GitHub.

**The labels of the title.** The Conventional Commit title is the only source of the type and
the scope (#2715). `fix(security): ...` gets `type/bug` and `scope/security`
(`CONST_ROADMAP_COMMIT_TYPE_LABELS` maps each type). A scope that `.github/labels.yml` does not
declare gets no label, and the reason comment names the label to add. A label the issue holds
stays.

**The proposal.** The model returns a type, urgency facts (`priority_facts`, each with a
criterion key and a quote from the candidate text), a fallback Priority, Value and Effort, each
with a one-line reason, and optionally one piece of evidence. Code uses its type only for a
title with no Conventional Commit type. The types it may pick are the
`type/*` labels `.github/labels.yml` declares, `type/epic` aside; a run reads the file at its
first candidate, before any timeline read or model call, and stops with a `ConfigurationError`
naming the repository when the file is missing or declares none (#1358). The candidate's text
is untrusted: code checks every value against its list, a `duplicate_of` outside the shortlist
is rejected, and a proposal with a value off its list, or an answer that never fits the
schema, is skipped.
Code checks each urgency fact against the title, the full body and (for blocker criteria) the
blocked issues under a Dependencies heading and their priorities in the store. Confirmed evidence
(`RoadmapStore.evidence_holds`, verbatim in the text or attached by the caller, from an
agent-filed item or an author with write access) grants P0. A model P0 without a checked P0 fact
or confirmed evidence caps at P1; a model P1 without a checked P1 fact caps at P2.
The comment shows each of the model's reasons as inline code, so no `#N` or `@name` in it links
or notifies.

**Placement.** Intake puts every new item in the backlog and sets no milestone. A person
plans the milestones. A milestone the issue already has stands.

**Writes**, in order, with Priority last, which makes the candidate an item: file the issue (a
new candidate only), link it as a sub-issue when `--source` is an issue of the repository, add a
`type/*` label when it has none, set each of Status (New), Value and Effort that the issue holds
no label for, leave one reason comment carrying `CONST_ROADMAP_INTAKE_REASON_MARKER` unless one
is there, then set Priority. The comment gives only the facts that the labels do not show
(#4836): a scope with no label, the Priority reason when the final Priority is not P2-Medium or
when the proposal cites evidence, names an urgency fact or is capped from P0 or P1, and the
possible original or the related item. With no such fact, intake posts
none. A new candidate gets every label and the job record of its fields in its one
`create_issue` request. An existing candidate gets Status, Value and Effort in one
`RoadmapStore.set_fields` request after one read (#4452). The Status label of an existing
candidate therefore skips the read-back of the one Status writer (`status_sync.write_status`), so
a label that GitHub loses waits for the next run. The Priority keeps its own `set_field`, last. A
label a person set stays, and the job record never claims it (ADR 0042); a person's change
between the plan and the write stops that write.

A run that stops part-way leaves an open issue with no Priority, a candidate, and the next run
decides it again: it writes only the fields the issue holds no label for, and no second reason
comment. Intake writes to no issue but the candidate and its parent sub-issue link, and closes none.

**Jev in shadow** (#4395, #5275). With `intake.proposal` set to `shadow` under
`roadmap.decisions`, the model also asks Jev the same fields after it checks the triage reply,
and `IntakeDecision.shadow` holds the observation as a mark. The placement writes the mark
`intake.jev_shadow` in the same write as the Priority. The proposal, the labels and the flags
stay those of the triage model.

**Dry run, plan, confirm** (the dry-run rule of #412). `dry_run_intake` makes no request, to
GitHub or a model: it returns an `IntakePlan` marked `dry_run`, with no decision, that holds
the requests a run makes, in order, with placeholders for what a read gives
(`intake_requests`). `plan_intake` makes the reads and the model calls and writes nothing; the
command reports what it spent. `apply_intake` makes the writes.

**A limit** (#1360). With `limit`, a run decides at most that many candidates and leaves the
rest for a later run, so a burst of new issues never holds back the jobs after it. The fresh
candidates come first, oldest (lowest number) first: those never decided, and those edited
since a run left them undecided. The others follow, longest waiting first. `waiting` says which
candidates were decided before, and when: the Service keeps it as an `IntakeRecord`, beside
`schedule.json`; `devops roadmap intake --limit` keeps none, so it takes the oldest candidates
first.

**Agent candidates.** A new candidate comes from an agent unless its caller says a person
filed it (`Filer`). An agent's is filed with the `source/agent` label, a person's with none.
Intake files every new candidate, a possible duplicate too.
"""

from __future__ import annotations

import logging
import string
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from functools import cached_property
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field
from pydantic import ValidationError as InvalidLabelsError

from devops_cli.config.constants import (
    CONST_MAX_ERROR_DETAIL_LENGTH,
    CONST_ROADMAP_CRITICAL_PRIORITY,
    CONST_ROADMAP_EVIDENCE_PATTERNS,
    CONST_ROADMAP_INTAKE_FIXED_WINDOW_DAYS,
    CONST_ROADMAP_INTAKE_REASON_MARKER,
    CONST_ROADMAP_LABELS_PATH,
    CONST_ROADMAP_MODEL_PRIORITIES,
    CONST_ROADMAP_P0_PRIORITY,
    CONST_ROADMAP_P1_PRIORITY,
    CONST_ROADMAP_P2_PRIORITY,
    CONST_ROADMAP_SCOPE_LABEL_PREFIX,
    CONST_ROADMAP_SIZE_OPTIONS,
    CONST_ROADMAP_SOURCE_AGENT_LABEL,
    CONST_ROADMAP_TASK_SCOPES,
    CONST_ROADMAP_TASK_TYPE,
    CONST_ROADMAP_TRUSTED_AUTHORS,
    CONST_ROADMAP_TYPE_LABEL_PREFIX,
)
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_INTAKE_EXCERPT_CHARS,
    DEFAULT_ROADMAP_INTAKE_REASON_CHARS,
    DEFAULT_ROADMAP_INTAKE_SHORTLIST,
    DEFAULT_ROADMAP_INTAKE_TEXT_CHARS,
)
from devops_cli.core.passthrough import record_intake_flagged_issue
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.git import (
    GitHubFileNotFoundError,
    GitHubNotAnIssueError,
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnauthenticatedError,
)
from devops_cli.exceptions.roadmap import RoadmapIntakeError, RoadmapItemChangedError
from devops_cli.exceptions.security import SecurityError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import issue_references, text_of_a_person
from devops_cli.roadmap.commit_title import (
    commit_scope,
    commit_summary,
    commit_type,
    corrected_title,
    unlisted_type,
)
from devops_cli.roadmap.failure import FailureClass, StepName, failure_class_of, retry_after
from devops_cli.roadmap.intake.intake_flag import DuplicateFlag, recorded_flag, shares_path
from devops_cli.roadmap.intake.intake_model import (
    IntakeModel,
    ModelEvidence,
    ModelProposal,
    Neighbour,
    ObservingModel,
    ProposalRequest,
    UnusableProposalError,
    candidate_fallback_count,
    clear_fallback_count,
)
from devops_cli.roadmap.intake.intake_requests import Spend, planned_requests
from devops_cli.roadmap.intake.priority import (
    CheckedFacts,
    PriorityFact,
    check_facts,
    compute_priority,
    mask_body_issue_refs,
)
from devops_cli.roadmap.intake.timing import IntakeTiming
from devops_cli.roadmap.job_result import RoadmapJob, attempt_context, log_job_result
from devops_cli.roadmap.nearest import embedding_text, nearest
from devops_cli.roadmap.pull_form import SUMMARY_MAX_CHARS, summary_length
from devops_cli.roadmap.retitle import skip_hash
from devops_cli.roadmap.status_sync import StatusFacts, derive_status
from devops_cli.roadmap.steps.retitle import (
    RULE_MISSING_TYPE,
    RULE_TITLE_LENGTH,
    has_title_fault,
    parse_faults,
)
from devops_cli.roadmap.stores.store import (
    Candidate,
    ChangeKind,
    CloseReason,
    Closure,
    CommentJob,
    CommentKind,
    CommentTarget,
    Evidence,
    EvidenceKind,
    GitHubState,
    IntakeReads,
    IntakeRecordKey,
    IssueRecord,
    Item,
    ItemField,
    JobComment,
    JobRecord,
    RetitleRecordKey,
    RoadmapStore,
    encode_job_record,
    field_label,
    is_onboarding_issue,
    item_of,
    roadmap_issues,
    select_items,
    with_record,
)
from devops_cli.roadmap.stores.store import (
    select_candidates as _store_select_candidates,
)
from devops_cli.roadmap.title_labels import (
    commit_type_for_label,
    declared_label_specs,
    title_labels,
)
from devops_cli.roadmap.workflow_labels import WORKFLOW_TYPE_LABELS
from devops_cli.security.sanitizer import redact_text
from devops_cli.telemetry.instruments import (
    ROADMAP_INTAKE_CANDIDATES_TOTAL,
    ROADMAP_RETITLE_FIX_LAG_SECONDS,
    ROADMAP_RETITLE_FIXES_TOTAL,
    emit,
)

logger = logging.getLogger(__name__)


class Filer(StrEnum):
    """Who files a new candidate: an agent's is labeled `source/agent`, a person's is not."""

    AGENT = "agent"
    PERSON = "person"


class Outcome(StrEnum):
    """What intake does with a candidate."""

    PLACE = "place"
    SKIP = "skip"


@dataclass(frozen=True)
class NewCandidate:
    """A candidate that is not an issue yet: its title and body, the link it came from, the
    evidence its caller attaches, who files it, and any issue numbers to exclude from comparison."""

    title: str
    body: str
    source: str | None = None
    evidence: tuple[Evidence, ...] = ()
    filed_by: Filer = Filer.AGENT
    apart: frozenset[int] = frozenset()

    def filed_body(self) -> str:
        """The body the issue is filed with: the candidate's, then a `Source:` line under a
        `## Source` heading (#6451). The heading ends a Dependencies section of the same or a lower
        level, and the line opens with a word, so a bare `#N` never sits in a paragraph that a
        level-1 Dependencies section holds."""
        if not self.source:
            return self.body
        return f"{self.body}\n\n## Source\n\nSource: {self.source}"

    def filed_bodies(self) -> tuple[str, ...]:
        """Each body that an issue filed for this candidate can hold: the one of `filed_body`, and
        the one from before #6451, which ends with a `Source:` line and no heading. A run that
        stopped after filing before the release still finds its issue when it tries again."""
        if not self.source:
            return (self.body,)
        return (self.filed_body(), f"{self.body}\n\nSource: {self.source}")

    def refuse_secrets(self) -> None:
        """Raise when the title, body or source holds what looks like a secret: the text would
        reach the model and a public issue."""
        for part, text in (("title", self.title), ("body", self.body), ("source", self.source)):
            if text and redact_text(text) != text:
                raise SecurityError(MESSAGES.roadmap.intake_secret.format(part=part))

    def refuse_long_summary(self) -> None:
        """Raise `ValidationError` when the title has a Conventional Commit type and a summary
        over `SUMMARY_MAX_CHARS` (#3486). Every job that takes the item later leaves it out for
        that, so it is refused before it is an issue. The message names the length and the
        limit."""
        if commit_type(self.title) is None:
            return
        length = summary_length(commit_summary(self.title))
        if length > SUMMARY_MAX_CHARS:
            raise ValidationError(
                MESSAGES.pr.form_summary_long.format(length=length, limit=SUMMARY_MAX_CHARS),
                field="title",
            )

    def refuse_task_scope(self) -> None:
        """Raise `ValidationError` when the title has the type `task` and a scope that is not in
        `CONST_ROADMAP_TASK_SCOPES` (#10722). A task with no scope is accepted."""
        scope = commit_scope(self.title)
        if commit_type(self.title) == CONST_ROADMAP_TASK_TYPE and (
            scope is not None and scope not in CONST_ROADMAP_TASK_SCOPES
        ):
            raise ValidationError(
                MESSAGES.roadmap.intake_task_scope.format(
                    scope=scope, scopes=", ".join(CONST_ROADMAP_TASK_SCOPES)
                ),
                field="title",
            )

    def refuse_invalid_signals(self) -> None:
        """Raise `ValidationError` when any `devops-signal` line breaks the signal schema (#5219)."""
        from devops_cli.roadmap.signal_link import scan_signal_links

        scanned = scan_signal_links(self.body)
        if not scanned.invalid:
            return
        first = scanned.invalid[0]
        raise ValidationError(
            f"Invalid devops-signal line on line {first.line} ({first.error}): {first.raw}",
            field="signal",
        )


@dataclass(frozen=True)
class Subject:
    """One candidate intake decides about: an issue carries its `item`, the issue as an Item
    with the fields its labels hold, and a new candidate that is not an issue yet its `new`."""

    title: str
    body: str
    number: int | None = None
    labels: tuple[str, ...] = ()
    milestone: str | None = None
    author_association: str | None = None
    updated_at: datetime | None = None
    item: Item | None = None
    new: NewCandidate | None = None
    sub_issues: int = 0

    @property
    def name(self) -> str:
        if self.number is None:
            return MESSAGES.roadmap.intake_new.format(title=self.title)
        return MESSAGES.roadmap.intake_issue.format(number=self.number, title=self.title)

    @property
    def text(self) -> str:
        return embedding_text(self.title, self.body)

    @property
    def type_label(self) -> str | None:
        return next(
            (lb for lb in self.labels if lb.startswith(CONST_ROADMAP_TYPE_LABEL_PREFIX)), None
        )

    @property
    def scope_label(self) -> str | None:
        return next(
            (lb for lb in self.labels if lb.startswith(CONST_ROADMAP_SCOPE_LABEL_PREFIX)), None
        )

    @property
    def agent(self) -> bool:
        """Whether an agent filed it: a new candidate its caller did not mark as a person's, or
        an issue labeled `source/agent`."""
        if self.new is not None:
            return self.new.filed_by is Filer.AGENT
        return CONST_ROADMAP_SOURCE_AGENT_LABEL in self.labels

    def cites(self, value: str) -> bool:
        """Whether `value` is a whole word of the title or the whole body, a link's path
        segments included."""
        words = f"{self.title}\n{self.body}".split()
        return value in {
            part.strip(string.punctuation) for word in words for part in word.split("/")
        }

    @property
    def evidence_trusted(self) -> bool:
        """Whether confirmed evidence in the text earns P0: agent-filed or an author with write access."""
        return self.agent or self.author_association in CONST_ROADMAP_TRUSTED_AUTHORS


@dataclass(frozen=True)
class Proposal:
    """The model's proposal once code has checked it."""

    type: str
    priority: str
    priority_reason: str
    value: str
    effort: str
    facts: tuple[PriorityFact, ...] = ()
    evidence: Evidence | None = None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Placement:
    """The milestone a candidate stays in (None for the backlog), and the comment's words for it."""

    milestone: str | None
    text: str


@dataclass(frozen=True)
class IntakeDecision:
    """What intake does with one candidate, and every write it makes for it.

    `shown` is the type, Priority, Value and Effort the item ends with, for the report.
    `reasons` holds the reason comment's lines: each fact the labels do not show, with its
    reason (#4836). `possible_duplicate` is the item the model names as asking for the same
    change, with `duplicate_reason`, for a person to judge (#2218). `related` is the item a
    placed candidate is related to but does not duplicate, with `related_reason` (#1755).
    `shadow` is the mark of the shadow observation of Jev, which the placement records in the job
    record of the issue (#4395). `flag` is the flag `intake.duplicate_of` that the placement
    records when the model names a fix that landed before as the same change (#5509).
    """

    subject: Subject
    outcome: Outcome
    reason: str = ""
    possible_duplicate: int | None = None
    duplicate_reason: str = ""
    related: int | None = None
    related_reason: str = ""
    labels: tuple[str, ...] = ()
    placement: Placement | None = None
    fields: tuple[tuple[ItemField, str], ...] = ()
    priority: str | None = None
    comment: str | None = None
    filing_labels: tuple[str, ...] = ()
    shown: tuple[str, str, str, str] = ("", "", "", "")
    notes: tuple[str, ...] = ()
    reasons: tuple[tuple[str, str, str], ...] = ()
    parent: int | None = None
    shadow: str | None = None
    flag: DuplicateFlag | None = None
    fallbacks: int = 0
    tokens: int = 0
    retitle_title: str | None = None

    @property
    def has_writes(self) -> bool:
        return self.outcome is Outcome.PLACE

    def writes(self) -> list[str]:
        """Each write, in the order intake makes it. A new candidate names its labels and the
        record of its fields in the one create request, and an existing one names its fields in
        one request (#4452)."""
        texts = MESSAGES.roadmap
        fields = dict(self.fields)
        labels = [
            *self.filing_labels,
            *self.labels,
            *(field_label(field, value) for field, value in self.fields),
        ]
        filing = ", ".join(labels) or texts.intake_no_labels
        planned = (
            []
            if self.subject.number is not None
            else [texts.intake_write_file.format(labels=filing)]
        )
        if self.parent is not None:
            planned.append(texts.intake_write_sub_issue.format(parent=self.parent))
        if self.subject.number is not None:
            planned += [texts.intake_write_label.format(label=label) for label in self.labels]
            if fields:
                planned.append(
                    texts.intake_write_fields.format(
                        fields=", ".join(
                            texts.intake_write_field.format(field=f.value, value=v)
                            for f, v in fields.items()
                        )
                    )
                )
        planned += [texts.intake_write_comment] if self.comment else []
        planned.append(
            texts.intake_write_field.format(field=ItemField.PRIORITY.value, value=self.priority)
        )
        return planned


@dataclass(frozen=True)
class TitleFix:
    """One placed open item whose title intake rewrites from its `retitle.fault` mark (#5507)."""

    item: Item
    title: str
    updated_at: datetime


@dataclass(frozen=True)
class IntakePlan:
    """A decision for each candidate, and the asked-for issues that are not candidates; with
    `spend`, the requests the planning run made.

    With a `limit`, `left` holds the candidates the run left for a later one, in the order a
    later run takes them, and `fresh_left` whether a fresh one is among them: never decided, or
    edited since it was. A run over `issues` with a `waiting` record sets `others_fresh` when a
    candidate it was not asked for is fresh. `held` holds the candidates the run left out because
    their last placement failed less than the wait of the failure class ago (#4061).

    A dry run (`dry_run`) made no request, so it has no decision: `requests` holds the reads
    and model calls a run makes, in order, and `writes` those `--confirm` adds.
    """

    decisions: tuple[IntakeDecision, ...]
    missing: tuple[int, ...] = ()
    limit: int | None = None
    left: tuple[int, ...] = ()
    fresh_left: bool = False
    others_fresh: bool = False
    held: tuple[int, ...] = ()
    spend: Spend | None = None
    dry_run: bool = False
    requests: tuple[PlannedRequest, ...] = ()
    writes: tuple[PlannedRequest, ...] = ()
    timing: IntakeTiming | None = field(default=None, compare=False)
    title_fixes: tuple[TitleFix, ...] = ()
    reopened: tuple[Item, ...] = ()
    now: datetime | None = field(default=None, compare=False)

    @property
    def has_writes(self) -> bool:
        return any(decision.has_writes for decision in self.decisions) or bool(self.title_fixes)

    @property
    def queue(self) -> int:
        """The candidates of the run: those it decided, those it left for a later run and those
        it held. The intake row of the Service records it as its queue (#5470)."""
        return len(self.decisions) + len(self.left) + len(self.held)


@dataclass(frozen=True)
class PlacementFailure:
    """A candidate intake skipped because one of its writes failed: its issue number, None for
    a new candidate never filed, its title and the error: its class and its masked text
    (#1443, #3651), and `failure_class`, the class of the error by the one table (#4061)."""

    number: int | None
    title: str
    error: str
    failure_class: FailureClass
    filed: bool = False
    step: str | None = None

    @property
    def name(self) -> str:
        """How messages name the candidate: its number, or its full title when it has none."""
        if self.number is not None:
            return f"#{self.number}"
        return MESSAGES.roadmap.intake_failed_new.format(title=self.title)


@dataclass(frozen=True)
class IntakeApplied:
    """What a run wrote: items placed, and the issues it filed. `failed` names each candidate
    a failed write made it skip (#1443)."""

    placed: int = 0
    filed: tuple[int, ...] = ()
    failed: tuple[PlacementFailure, ...] = ()


@dataclass(frozen=True)
class CandidateOutcome:
    """The entry point's answer: the plan, the candidate's decision, and the issue filed for it
    or, when a run that stopped after filing left that issue, the issue intake placed."""

    plan: IntakePlan
    decision: IntakeDecision
    number: int | None


class PendingPlacement(BaseModel):
    """The placement computed for a decided candidate, kept until GitHub accepts its labels
    (#4565)."""

    model_config = ConfigDict(frozen=True)

    labels: tuple[str, ...] = ()
    fields: tuple[tuple[ItemField, str], ...] = ()
    priority: str | None = None
    comment: str | None = None
    parent: int | None = None
    retitle_title: str | None = None


class Waiting(BaseModel):
    """A candidate a run decided that is still a candidate: the issue's `updated_at` then, when it
    was decided, whether GitHub accepted its placement (`placed`), and the pending placement to
    replay without a model call when a run stopped before placing it (#4565)."""

    model_config = ConfigDict(frozen=True)

    updated_at: datetime | None
    decided_at: datetime
    placed: bool = True
    placement: PendingPlacement | None = None


def _waiting_for_decision(decision: IntakeDecision, now: datetime) -> Waiting:
    if decision.has_writes and decision.subject.number is not None:
        return Waiting(
            updated_at=decision.subject.updated_at,
            decided_at=now,
            placed=False,
            placement=PendingPlacement(
                labels=decision.labels,
                fields=decision.fields,
                priority=decision.priority,
                comment=decision.comment,
                parent=decision.parent,
                retitle_title=decision.retitle_title,
            ),
        )
    return Waiting(updated_at=decision.subject.updated_at, decided_at=now)


class Failed(BaseModel):
    """A candidate whose last placement failed (#4061): the step, the class of the failure, the
    count of failures in a row, and when the last one was. The wait of the class
    (`retry_after`) runs from `failed_at`."""

    model_config = ConfigDict(frozen=True)

    step: StepName
    failure_class: FailureClass
    count: int
    failed_at: datetime


class IntakeRecord(BaseModel):
    """What the Service's intake keeps between rounds (#1360): each candidate it decided that is
    still one, by number, whether a fresh candidate is left, which makes intake due at the
    next poll, and each candidate whose placement failed, which intake leaves out until the wait
    of the failure class has passed (#4061). `newest` is the number of the newest issue that an
    intake round saw: a newer issue makes intake due at the next poll (#4540). A record file from
    before `failed` or `newest` loads with none."""

    model_config = ConfigDict(frozen=True)

    pending: bool = False
    waiting: dict[int, Waiting] = Field(default_factory=dict)
    failed: dict[int, Failed] = Field(default_factory=dict)
    newest: int | None = None

    def after(
        self,
        plan: IntakePlan,
        now: datetime,
        *,
        newest: int | None = None,
        kept_placed: Collection[int] = (),
    ) -> IntakeRecord:
        """The record once `plan`'s candidates are decided, at `now`: those it decided, placed
        or not, and those it left or held that waited before. A candidate that is one no more
        drops out at the next run, which no longer lists it; one whose placement raised is decided
        again after the fresh ones, unless that placement had already written to it, which makes
        it fresh once. The failures of the candidates that the plan names stay, and the others
        drop out. The record keeps the higher of its own newest issue and `newest`, the newest
        issue when the round started."""
        decided = {
            decision.subject.number: _waiting_for_decision(decision, now)
            for decision in plan.decisions
            if decision.subject.number is not None
        }
        kept_waiting = (*plan.left, *plan.held, *kept_placed)
        kept = {number: self.waiting[number] for number in kept_waiting if number in self.waiting}
        known = {*decided, *kept_waiting}
        failed = {number: entry for number, entry in self.failed.items() if number in known}
        seen = max((n for n in (self.newest, newest) if n is not None), default=None)
        return IntakeRecord(
            pending=plan.fresh_left, waiting=kept | decided, failed=failed, newest=seen
        )

    def merged(self, plan: IntakePlan, now: datetime) -> IntakeRecord:
        """The record once a scoped run decided `plan`'s candidates, at `now` (ADR 0077): it adds
        or replaces their entries and keeps every other entry. Intake stays due when it was, or
        when the run saw a fresh candidate it was not asked for, so a scoped run never hides a
        candidate that a lost delivery left for the poll. It keeps the newest issue as it was,
        so an issue that opened before the scoped one, and whose delivery was lost, still makes
        intake due (#4540)."""
        decided = {
            decision.subject.number: _waiting_for_decision(decision, now)
            for decision in plan.decisions
            if decision.subject.number is not None
        }
        return IntakeRecord(
            pending=self.pending or plan.others_fresh,
            waiting={**self.waiting, **decided},
            failed=self.failed,
            newest=self.newest,
        )

    def settled(self, plan: IntakePlan, applied: IntakeApplied, now: datetime) -> IntakeRecord:
        """The record once `plan` is applied (#4061): a candidate that the plan decided has no
        failure any more, and each placement that failed adds one with the count of the failures
        in a row plus 1. A failure of an issue that has no number (a new candidate) has no entry."""
        decided = {
            decision.subject.number
            for decision in plan.decisions
            if decision.subject.number is not None
        }
        waiting = dict(self.waiting)
        for number in decided:
            entry = waiting.get(number)
            if entry is not None and not entry.placed:
                waiting[number] = Waiting(
                    updated_at=entry.updated_at,
                    decided_at=entry.decided_at,
                    placed=True,
                    placement=None,
                )
        failed = {number: entry for number, entry in self.failed.items() if number not in decided}
        for failure in applied.failed:
            if failure.number is None:
                continue
            before = self.failed.get(failure.number)
            failed[failure.number] = Failed(
                step=StepName.PLACE,
                failure_class=failure.failure_class,
                count=(before.count if before else 0) + 1,
                failed_at=now,
            )
        return self.model_copy(update={"waiting": waiting, "failed": failed})

    def mark_placed(self, number: int) -> IntakeRecord:
        """Return a copy with candidate `number` marked placed and its pending placement cleared."""
        entry = self.waiting.get(number)
        if entry is None or entry.placed:
            return self
        waiting = dict(self.waiting)
        waiting[number] = Waiting(
            updated_at=entry.updated_at,
            decided_at=entry.decided_at,
            placed=True,
            placement=None,
        )
        return self.model_copy(update={"waiting": waiting})


class _InvalidProposal(ValueError):
    """A proposal with a value off its list."""

    def __init__(self, message: str, problems: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.problems = problems


# ── Reading the roadmap ───────────────────────────────────────────────────────


@dataclass
class _Run:
    """What one run reads once, from `repo`'s `store`: every issue, and the items by number."""

    store: IntakeReads
    repo: str
    model: IntakeModel
    ref: str | None
    issues: list[IssueRecord]
    items: dict[int, Item]
    timing: IntakeTiming = field(default_factory=IntakeTiming)
    fixed: list[IssueRecord] = field(default_factory=list)
    now: datetime = field(default_factory=lambda: datetime.now(UTC))

    @cached_property
    def descriptions(self) -> dict[str, str]:
        """The workflow labels of the package and the labels `.github/labels.yml` declares, each
        name with its description (#4652). A file that is missing or is no label specs is a
        configuration error naming the repository; any other failed read stays GitHub's error
        (#1358)."""
        path, texts = CONST_ROADMAP_LABELS_PATH, MESSAGES.roadmap
        where = {
            "repo": self.repo,
            "path": path,
            "ref": self.ref or texts.intake_placeholder_default_branch,
        }
        try:
            text = self.store.repository_file(path, ref=self.ref)
            specs = declared_label_specs(text)
        except GitHubFileNotFoundError as exc:
            missing = texts.intake_labels_missing.format(**where)
            raise ConfigurationError(missing, details={"path": path}) from exc
        except (yaml.YAMLError, InvalidLabelsError) as exc:
            unreadable = texts.intake_labels_unreadable.format(**where, error=str(exc)[:200])
            raise ConfigurationError(unreadable, details={"path": path}) from exc
        return {spec.name: spec.description for spec in specs}

    @property
    def declared(self) -> tuple[str, ...]:
        """The names of the workflow labels and of the labels `.github/labels.yml` declares."""
        return tuple(self.descriptions)

    @property
    def types(self) -> tuple[str, ...]:
        """The `type/*` labels of the package, `type/epic` aside (#4652)."""
        return WORKFLOW_TYPE_LABELS

    @cached_property
    def scopes(self) -> frozenset[str]:
        """The `scope/*` labels the file declares."""
        return frozenset(
            name for name in self.declared if name.startswith(CONST_ROADMAP_SCOPE_LABEL_PREFIX)
        )


@dataclass(frozen=True)
class _TitleLabels:
    """The labels the Conventional Commit title of a candidate gives (#2715): its `type/*` label,
    its `scope/*` label, and the reason line of a scope that has no label."""

    type_label: str | None = None
    scope_label: str | None = None
    lines: tuple[tuple[str, str, str], ...] = ()


def _title_labels(subject: Subject, run: _Run) -> _TitleLabels:
    """The type and scope labels the title of `subject` gives. A type with no declared label
    gives none, and the model picks it. A scope with no declared label gives none, and one line
    names the label to add: the labels cannot show it (#4836)."""
    found = title_labels(subject.title, run.declared)
    if not found.undeclared_scope:
        return _TitleLabels(found.type_label, found.scope_label)
    undeclared = MESSAGES.roadmap.intake_scope_undeclared.format(
        scope=commit_scope(subject.title),
        path=CONST_ROADMAP_LABELS_PATH,
        label=found.undeclared_scope,
    )
    line = ("Scope", "none", undeclared)
    return _TitleLabels(found.type_label, found.scope_label, (line,))


def _needs_type(subject: Subject, run: _Run) -> bool:
    """Whether the model must give the type: neither the issue nor its title gives one."""
    return subject.type_label is None and _title_labels(subject, run).type_label is None


def _subject(issue: IssueRecord) -> Subject:
    return Subject(
        title=issue.title,
        body=issue.body,
        number=issue.number,
        labels=issue.labels,
        milestone=issue.milestone,
        author_association=issue.author_association,
        updated_at=issue.updated_at,
        item=item_of(issue),
        sub_issues=issue.sub_issues,
    )


def _new_subject(run: _Run, new: NewCandidate) -> Subject:
    """The subject of a new candidate: the candidate issue that holds the title and body that
    intake files for it, which a run that stopped after filing leaves, or else the candidate
    itself, to file (#2218). The body of the issue can have each form of `filed_bodies`, so a
    retry finds an issue filed before #6451."""
    bodies = new.filed_bodies()
    for issue in run.issues:
        if _is_candidate(issue, run) and issue.title == new.title and issue.body in bodies:
            return replace(_subject(issue), new=new)
    return Subject(title=new.title, body=new.filed_body(), new=new)


def _is_candidate(issue: IssueRecord, run: _Run) -> bool:
    """Whether `issue` is a candidate: open and not yet a roadmap item."""
    return issue.state is GitHubState.OPEN and issue.number not in run.items


def select_candidates(store: IntakeReads) -> list[Candidate]:
    """Return open unplaced intake candidates of `store`."""
    return list(_store_select_candidates(store.issues()))


def _subjects(
    run: _Run, issues: Collection[int], new: NewCandidate | None
) -> tuple[list[Subject], tuple[int, ...], list[Subject]]:
    """The candidates this run decides, by number, the asked-for numbers that are none, and the
    candidates it was not asked for."""
    if new is not None:
        return [_new_subject(run, new)], (), []
    found = [_subject(issue) for issue in run.issues if _is_candidate(issue, run)]
    if not issues:
        return found, (), []
    chosen = [subject for subject in found if subject.number in issues]
    others = [subject for subject in found if subject.number not in issues]
    return chosen, tuple(sorted(set(issues) - {subject.number for subject in chosen})), others


def _held(
    subjects: Sequence[Subject], failed: Mapping[int, Failed], now: datetime | None
) -> tuple[int, ...]:
    """The numbers of the candidates whose placement failed less than the wait of the failure
    class before `now` (#4061). The wait comes from the one table (`retry_after`)."""
    if now is None:
        return ()
    waits = (
        (subject.number, failed[subject.number])
        for subject in subjects
        if subject.number is not None and subject.number in failed
    )
    return tuple(
        number
        for number, entry in waits
        if entry.failed_at + retry_after(entry.failure_class) > now
    )


def _fresh(subject: Subject, waiting: Mapping[int, Waiting]) -> bool:
    """Whether `subject` is fresh: never decided, or edited since it was."""
    before = waiting.get(subject.number or 0)
    return before is None or before.updated_at != subject.updated_at


@dataclass(frozen=True)
class _Queue:
    """The candidates a limited run decides, those it leaves, and whether a fresh one is left."""

    decided: list[Subject]
    left: tuple[int, ...]
    fresh_left: bool


def _queue(subjects: Sequence[Subject], waiting: Mapping[int, Waiting], limit: int) -> _Queue:
    """The first `limit` candidates: the fresh ones, never decided or edited since they were,
    oldest (lowest number) first, then the others, longest waiting first."""

    renewed = sorted((s for s in subjects if _fresh(s, waiting)), key=lambda s: s.number or 0)
    waited = sorted(
        (s for s in subjects if not _fresh(s, waiting)),
        key=lambda s: waiting[s.number or 0].decided_at,
    )
    ordered = renewed + waited
    left = tuple(subject.number for subject in ordered[limit:] if subject.number is not None)
    return _Queue(ordered[:limit], left, len(renewed) > limit)


# ── The duplicate check ───────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Entry:
    """An item, a not-planned issue or an open agent candidate, that a candidate is compared
    with; `done` when it is a completed issue."""

    number: int | None
    title: str
    body: str
    state: str
    done: bool = False
    fixed: bool = False
    pull_request: bool = False

    @property
    def text(self) -> str:
        return embedding_text(self.title, self.body)

    def neighbour(self, number: int) -> Neighbour:
        """The entry as the model sees it, under `number`, the issue number the shortlist holds it
        by."""
        excerpt = self.body[:DEFAULT_ROADMAP_INTAKE_EXCERPT_CHARS]
        return Neighbour(number=number, title=self.title, state=self.state, excerpt=excerpt)


def _is_done(issue: IssueRecord) -> bool:
    """Whether `issue` is done: closed, and not as not planned. A closed issue is done, so no
    label holds Done (ADR 0042)."""
    return issue.state is GitHubState.CLOSED and issue.state_reason != CloseReason.NOT_PLANNED


def _compared(issue: IssueRecord, run: _Run, *, agent_candidates: bool) -> bool:
    """Whether a candidate is compared with `issue`: an item, an issue closed as not planned,
    and with `agent_candidates` an open agent issue that is a candidate. An issue that has
    sub-issues is none of them: its sub-issues deliver it (#1985)."""
    if issue.sub_issues:
        return False
    if issue.number in run.items:
        return True
    if issue.state is GitHubState.CLOSED:
        return issue.state_reason == CloseReason.NOT_PLANNED
    return agent_candidates and CONST_ROADMAP_SOURCE_AGENT_LABEL in issue.labels


def _comparison(run: _Run, *, agent_candidates: bool) -> list[_Entry]:
    """Every item, open or closed, and every issue closed as not planned; with
    `agent_candidates`, for a new candidate, also the open agent candidates. Each entry holds the
    text that a person wrote, without the block of the alternatives job and the section of refine,
    as the consolidation job compares it: the text of a job is no sign of a duplicate (#6195)."""
    entries = [
        _Entry(
            issue.number,
            issue.title,
            text_of_a_person(issue.body).strip(),
            issue.state.value,
            done=_is_done(issue),
        )
        for issue in run.issues
        if _compared(issue, run, agent_candidates=agent_candidates)
    ]
    known = {entry.number for entry in entries}
    return entries + [
        _Entry(
            issue.number,
            issue.title,
            text_of_a_person(issue.body).strip(),
            issue.state.value,
            fixed=True,
            pull_request=issue.pull_request,
        )
        for issue in run.fixed
        if issue.number not in known and not issue.sub_issues
    ]


def source_parent_number(repo: str, source: str | None) -> int | None:
    """The issue number of `repo` that `source` names, or None when it names another
    repository or is not an issue link."""
    if not source:
        return None
    trimmed = source.strip()
    if trimmed.lstrip("#").isdigit():
        return int(trimmed.lstrip("#"))
    parsed = urlsplit(trimmed)
    if parsed.netloc and parsed.netloc != "github.com":
        return None
    path = parsed.path if parsed.path.startswith("/") else f"/{parsed.path}"
    prefix = f"/{repo.strip('/')}/issues/"
    if path.startswith(prefix):
        tail = path.removeprefix(prefix)
        if tail.isdigit():
            return int(tail)
    return None


def _source_issue(run: _Run, subject: Subject) -> int | None:
    """The issue of the repository that a new candidate's source links, such as the issue it
    splits: the issue whose GitHub link is the source with no query or fragment, so a link to
    one of its comments names it too (#1985)."""
    source = subject.new.source if subject.new is not None else None
    parent = source_parent_number(run.repo, source)
    if parent is None:
        return None
    return next((issue.number for issue in run.issues if issue.number == parent), None)


def _apart(run: _Run, subject: Subject) -> set[int]:
    """The issues a candidate is compared with none of: itself, the issue its source links,
    that issue's sub-issues, and any explicit `apart` numbers of a new candidate (#1985, #2265,
    #6198)."""
    source = _source_issue(run, subject)
    siblings = [] if source is None else [i.number for i in run.issues if i.parent == source]
    explicit = () if subject.new is None else subject.new.apart
    return {
        number for number in (subject.number, source, *siblings, *explicit) if number is not None
    }


def _with_regression_reference(subject: Subject, entry: _Entry) -> Subject:
    """Add a regression reference to the candidate's body when it matches a Done item."""
    ref = f"regression of #{entry.number}"
    if ref in subject.body:
        return subject
    body = f"{subject.body}\n\n{ref}" if subject.body else ref
    return replace(subject, body=body)


def _reopened_after_duplicate(closures: Sequence[Closure]) -> bool:
    """Whether a person reopened the issue after a duplicate close, which their decision overrules."""
    closed_as_duplicate = False
    for closure in closures:
        if closure.kind is ChangeKind.CLOSED and closure.reason == CloseReason.DUPLICATE:
            closed_as_duplicate = True
        elif closure.kind is ChangeKind.REOPENED and closed_as_duplicate:
            return True
    return False


def _checked(run: _Run, subject: Subject) -> bool:
    """Whether the candidate goes through the duplicate check: every candidate does, unless a
    person reopened it after a duplicate close."""
    return subject.number is None or not _reopened_after_duplicate(
        run.store.closures(subject.number)
    )


def _line(text: str) -> str:
    """A model's reason as one short line of inline code, so a `#N` in it links no issue and an
    `@name` notifies no one; its own backticks become quotes so it can't leave the code."""
    line = " ".join(text.replace("`", "'").split())[:DEFAULT_ROADMAP_INTAKE_REASON_CHARS]
    return f"`{line}`" if line else ""


def _named_number(value: int | str | None) -> int | None:
    """The issue number the model named, as a number or as text such as `#740`."""
    if isinstance(value, int):
        return value
    digits = (value or "").strip().removeprefix("#")
    return int(digits) if digits.isdecimal() else None


# ── Checking the proposal ─────────────────────────────────────────────────────


def _choice(name: str, value: str, choices: Sequence[str], problems: list[str]) -> str:
    if value not in choices:
        problems.append(
            MESSAGES.roadmap.intake_invalid_value.format(
                field=name, value=value[:64], choices=", ".join(choices)
            )
        )
    return value


def _priority_choice(value: str, problems: list[str], notes: list[str]) -> str:
    """The model's priority; normalizes bare P0 to P0-Critical and defaults empty to P2-Medium."""
    if not value:
        return CONST_ROADMAP_P2_PRIORITY
    if value == CONST_ROADMAP_P0_PRIORITY:
        value = CONST_ROADMAP_CRITICAL_PRIORITY
    return _choice("priority", value, CONST_ROADMAP_MODEL_PRIORITIES, problems)


def _evidence(raw: ModelEvidence | None, notes: list[str]) -> Evidence | None:
    """The model's evidence, when its kind is known and its value has that kind's shape."""
    if raw is None or not (raw.kind or raw.value):
        return None
    pattern = CONST_ROADMAP_EVIDENCE_PATTERNS.get(raw.kind)
    if pattern is None or pattern.fullmatch(raw.value) is None:
        notes.append(
            MESSAGES.roadmap.intake_note_evidence_dropped.format(
                kind=raw.kind[:32], value=raw.value[:64]
            )
        )
        return None
    return Evidence(kind=EvidenceKind(raw.kind), value=raw.value)


def validate_proposal(raw: ModelProposal, types: Sequence[str], *, needs_type: bool) -> Proposal:
    """The proposal once every value is on its list; raises `_InvalidProposal` otherwise."""
    problems: list[str] = []
    notes: list[str] = []
    proposal = Proposal(
        type=_choice("type", raw.type, types, problems) if needs_type else raw.type,
        priority=_priority_choice(raw.priority, problems, notes),
        priority_reason=_line(raw.priority_reason),
        value=_choice("value", raw.value, CONST_ROADMAP_SIZE_OPTIONS, problems),
        effort=_choice("effort", raw.effort, CONST_ROADMAP_SIZE_OPTIONS, problems),
        facts=tuple(PriorityFact(criterion=f.criterion, quote=f.quote) for f in raw.priority_facts),
        evidence=_evidence(raw.evidence, notes),
        notes=tuple(notes),
    )
    if problems:
        raise _InvalidProposal(
            MESSAGES.roadmap.intake_invalid.format(problems="; ".join(problems)),
            problems=tuple(problems),
        )
    return proposal


@dataclass(frozen=True)
class _Judgement:
    """What the model's reply says of the shortlist once code has read it: the possible original
    of a duplicate, or the item a candidate is related to, with its reason, and a note for each
    number code did not take (#1755, #2218)."""

    possible_duplicate: int | None = None
    related: int | None = None
    reason: str = ""
    notes: tuple[str, ...] = ()
    fixed: bool = False
    pull_request: bool = False


def _related(
    raw: ModelProposal, shortlist: Mapping[int, _Entry], notes: tuple[str, ...] = ()
) -> _Judgement:
    """The item the model named as related, when it is on the shortlist."""
    named = _named_number(raw.related_to)
    if named is None:
        return _Judgement(notes=notes)
    if named not in shortlist:
        rejected = MESSAGES.roadmap.intake_note_related_rejected.format(number=named)
        return _Judgement(notes=(*notes, rejected))
    return _Judgement(related=named, reason=_line(raw.related_reason), notes=notes)


def _judge(
    raw: ModelProposal, shortlist: Mapping[int, _Entry], subject: Subject
) -> tuple[_Judgement, Subject]:
    """The possible original or related item the reply names, and the candidate, with a
    reference to the Done item it names as the original. An original named with no change both
    items ask for is a related item, not a possible original."""
    named = _named_number(raw.duplicate_of)
    if named is None or named not in shortlist:
        return _related(raw, shortlist, _rejected(named)), subject
    entry = shortlist[named]
    if entry.done:
        return _related(raw, shortlist), _with_regression_reference(subject, entry)
    change, said = _line(raw.shared_change), _line(raw.duplicate_reason)
    if not change:
        unnamed = MESSAGES.roadmap.intake_note_no_shared_change.format(number=named)
        related = _Judgement(related=named, reason=said, notes=(unnamed,))
        return related, subject
    reason = MESSAGES.roadmap.intake_duplicate_reason.format(change=change, reason=said)
    judged = _Judgement(
        possible_duplicate=named,
        reason=reason.strip(),
        fixed=entry.fixed,
        pull_request=entry.pull_request,
    )
    return judged, subject


def _subject_retitle_fault(item: Item | None) -> str:
    if item is None:
        return ""
    value = item.job_record.get(RetitleRecordKey.FAULT)
    return str(value) if isinstance(value, str) else ""


def _current_retitle_fault(item: Item) -> str:
    """The `retitle.fault` of a placed item, when its `retitle.checked` mark is the hash of the
    item's current title, body and `stage.pr` mark. A mark for an older title waits for the next
    retitle pass, so a person's new title is not rewritten (#5627)."""
    if item.job_record.get(RetitleRecordKey.CHECKED) != skip_hash(item):
        return ""
    return _subject_retitle_fault(item)


def _candidate_retitle_fault(item: Item | None) -> str:
    """The `retitle.fault` of a candidate: `missing_type` stays only when its `retitle.checked`
    mark matches the current item, so a person edit after the mark is not rewritten (#12357)."""
    fault_str = _subject_retitle_fault(item)
    if RULE_MISSING_TYPE not in parse_faults(fault_str):
        return fault_str
    current = _current_retitle_fault(item) if item is not None else ""
    if RULE_MISSING_TYPE in parse_faults(current):
        return fault_str
    return ",".join(part for part in parse_faults(fault_str) if part != RULE_MISSING_TYPE)


def _lowered_first_word(text: str) -> str:
    """`text` with the first letter of its first word in lower case, when that word has one
    capital letter at its start and at least two letters (`The`, `Intake`). A word such as `SLO`,
    `GitHub` or `A11y` stays as it is (#12357)."""
    word, _, rest = text.partition(" ")
    if len(word) >= 2 and word.isalpha() and word[0].isupper() and word[1:].islower():
        return f"{word[0].lower()}{word[1:]}{' ' + rest if rest else ''}"
    return text


def _label_starting(labels: Sequence[str], prefix: str) -> str | None:
    """The first label of `labels` that starts with `prefix`, or None."""
    return next((label for label in labels if label.startswith(prefix)), None)


def _missing_type_title(current_title: str, raw_summary: str, labels: Sequence[str]) -> str | None:
    """A title with the type and the scope of the `type/*` and `scope/*` labels of `labels`, or
    None when a label gives no usable type (#12357). The summary is the old title when it fits,
    else the cleaned `raw_summary`."""
    kind = commit_type_for_label(_label_starting(labels, CONST_ROADMAP_TYPE_LABEL_PREFIX))
    if kind is None:
        return None
    scope_label = _label_starting(labels, CONST_ROADMAP_SCOPE_LABEL_PREFIX)
    scope = scope_label[len(CONST_ROADMAP_SCOPE_LABEL_PREFIX) :].strip() if scope_label else ""
    old = current_title.strip()
    if summary_length(old) <= SUMMARY_MAX_CHARS:
        summary = old
    else:
        summary = " ".join(raw_summary.split())
        if not summary or summary_length(summary) > SUMMARY_MAX_CHARS:
            return None
    head = f"{kind}({scope})" if scope else kind
    return f"{head}: {_lowered_first_word(summary)}"


def _rewritten_title(
    current_title: str,
    raw_summary: str,
    fault_str: str,
    labels: Sequence[str] = (),
) -> str | None:
    """Compute a valid Conventional Commit title from `fault_str`, `raw_summary` and the `labels`
    of the item, or None."""
    if not has_title_fault(fault_str):
        return None
    faults = parse_faults(fault_str)
    if RULE_MISSING_TYPE in faults:
        if commit_type(current_title) is not None or unlisted_type(current_title) is not None:
            return None
        candidate_title = _missing_type_title(current_title, raw_summary, labels)
        if candidate_title is None:
            return None
    else:
        base = corrected_title(current_title) or current_title
        head = base.partition(":")[0]
        if RULE_TITLE_LENGTH in faults:
            clean_summary = " ".join(raw_summary.split())
            if not clean_summary or summary_length(clean_summary) > SUMMARY_MAX_CHARS:
                return None
            candidate_title = f"{head}: {clean_summary}"
        else:
            candidate_title = base
    if (
        candidate_title == current_title
        or commit_type(candidate_title) is None
        or summary_length(commit_summary(candidate_title)) > SUMMARY_MAX_CHARS
    ):
        return None
    return candidate_title


def _resolve_raw(
    raw: ModelProposal,
    types: Sequence[str],
    shortlist: Mapping[int, _Entry],
    subject: Subject,
    *,
    needs_type: bool,
) -> tuple[_Judgement, Proposal, Subject]:
    """The reply's judgement, and its proposal once checked."""
    judgement, subject = _judge(raw, shortlist, subject)
    return judgement, validate_proposal(raw, types, needs_type=needs_type), subject


def _kind_name(evidence: Evidence) -> str:
    return evidence.kind.value.replace("_", " ")


def _p0_refusal(store: IntakeReads, subject: Subject, evidence: Evidence) -> str | None:
    """Why the evidence does not set P0, or None when it does."""
    attached = subject.new is not None and evidence in subject.new.evidence
    if not attached and not subject.cites(evidence.value):
        return MESSAGES.roadmap.intake_why_not_verbatim
    if not (attached or subject.evidence_trusted):
        return MESSAGES.roadmap.intake_why_untrusted
    if not store.evidence_holds(evidence):
        return MESSAGES.roadmap.intake_why_unconfirmed[evidence.kind.value]
    return None


def _fact_reason_parts(
    proposal: Proposal,
    subject: Subject,
    store: IntakeReads,
) -> tuple[CheckedFacts, list[str]]:
    checked = check_facts(proposal.facts, title=subject.title, body=subject.body, store=store)
    if not proposal.facts:
        return checked, ([proposal.priority_reason] if proposal.priority_reason else [])
    body_refs = set(issue_references(subject.body))
    parts: list[str] = []
    for fact in checked.passed:
        quote = _line(mask_body_issue_refs(fact.quote, body_refs))
        parts.append(
            MESSAGES.roadmap.intake_fact_checked.format(criterion=fact.criterion, quote=quote)
        )
    for refused in checked.refused:
        masked_quote = _line(mask_body_issue_refs(refused.fact.quote, body_refs))
        if masked_quote:
            parts.append(
                MESSAGES.roadmap.intake_fact_refused.format(
                    criterion=refused.fact.criterion,
                    quote=masked_quote,
                    why=refused.reason,
                )
            )
        else:
            parts.append(
                MESSAGES.roadmap.intake_fact_refused_empty_quote.format(
                    criterion=refused.fact.criterion,
                    why=refused.reason,
                )
            )
    return checked, parts


def _priority(store: IntakeReads, subject: Subject, proposal: Proposal) -> tuple[str, str]:
    """The Priority intake sets, and its reason."""
    checked, parts = _fact_reason_parts(proposal, subject, store)
    evidence = proposal.evidence
    evidence_confirmed = False
    if evidence is not None:
        why = _p0_refusal(store, subject, evidence)
        named = {"kind": _kind_name(evidence), "value": evidence.value}
        if why is None:
            evidence_confirmed = True
            parts.append(MESSAGES.roadmap.intake_p0_granted.format(**named))
        else:
            parts.append(MESSAGES.roadmap.intake_p0_refused.format(why=why, **named))
    priority, cap_reason = compute_priority(
        checked,
        model_priority=proposal.priority,
        evidence_confirmed=evidence_confirmed,
    )
    if cap_reason:
        parts.append(cap_reason)
    return priority, " ".join(parts).strip()


# ── Placement ─────────────────────────────────────────────────────────────────


def _to_backlog(reason: str) -> Placement:
    return Placement(None, MESSAGES.roadmap.intake_placement_backlog.format(reason=reason))


def _kept(milestone: str, reason: str) -> Placement:
    return Placement(
        milestone,
        MESSAGES.roadmap.intake_placement_kept.format(milestone=milestone, reason=reason),
    )


def _placement(subject: Subject) -> Placement:
    """Where the candidate stays: the milestone it has, or the backlog. Intake sets none."""
    if subject.milestone is None:
        return _to_backlog(MESSAGES.roadmap.intake_reason_backlog)
    reason = MESSAGES.roadmap.intake_reason_person.format(milestone=subject.milestone)
    return _kept(subject.milestone, reason)


# ── Deciding ──────────────────────────────────────────────────────────────────


def _filing_labels(subject: Subject) -> tuple[str, ...]:
    """The labels a new candidate is filed with: `source/agent` when an agent files it."""
    if subject.new is None or not subject.agent:
        return ()
    return (CONST_ROADMAP_SOURCE_AGENT_LABEL,)


def _reason_lines(
    proposal: Proposal,
    priority: tuple[str, str],
    judgement: _Judgement,
    title: _TitleLabels,
    body: str = "",
) -> tuple[tuple[str, str, str], ...]:
    """The facts of the reason comment that the labels do not show (#4836), each with its name
    and reason: a scope with no label, the Priority reason when the final Priority is not
    P2-Medium or when the proposal cites evidence, names an urgency fact or is capped from P0 or
    P1 (without repeating the label value, #6198, #9557), then the possible original or any
    related item whose number the body does not already reference (#6198)."""
    lines = list(title.lines)
    show_priority = (
        priority[0] != CONST_ROADMAP_P2_PRIORITY
        or proposal.evidence is not None
        or bool(proposal.facts)
        or proposal.priority in (CONST_ROADMAP_CRITICAL_PRIORITY, CONST_ROADMAP_P1_PRIORITY)
    )
    if priority[1] and show_priority:
        lines.append((ItemField.PRIORITY.value, "", priority[1]))
    texts = MESSAGES.roadmap
    if judgement.possible_duplicate is not None:
        original = texts.intake_possible_duplicate_value.format(number=judgement.possible_duplicate)
        why = texts.intake_possible_duplicate_reason.format(reason=judgement.reason)
        lines.append((texts.intake_possible_duplicate_field, original, why))
    if judgement.related is not None and judgement.related not in issue_references(body):
        related = texts.intake_related_value.format(number=judgement.related)
        lines.append((texts.intake_related_field, related, judgement.reason))
    return tuple(lines)


def _comment(lines: Sequence[tuple[str, str, str]]) -> str:
    """The reason comment: one line for each fact, with its reason. A line with no value states
    its field and reason; a line with no reason ends at its value."""
    rendered = "\n".join(
        (
            MESSAGES.roadmap.intake_comment_field_reason.format(field=name, reason=reason)
            if not value
            else MESSAGES.roadmap.intake_comment_field.format(
                field=name, value=value, reason=reason
            )
        ).rstrip()
        for name, value, reason in lines
    )
    return MESSAGES.roadmap.intake_comment.format(
        marker=CONST_ROADMAP_INTAKE_REASON_MARKER, fields=rendered
    )


def _has_comment(store: IntakeReads, subject: Subject, marker: str) -> bool:
    """Whether intake already left the comment `marker` marks on the candidate."""
    return subject.number is not None and any(
        marker in comment.body for comment in store.comments_on(subject.number)
    )


# A filed item waits for refine: its Status is New.
_FILED = StatusFacts(needs_refine=True)


def _fields(subject: Subject, proposal: Proposal) -> tuple[tuple[ItemField, str], ...]:
    """Status, Value and Effort, those the issue holds no label for: a person's stay."""
    wanted = (
        (ItemField.STATUS, derive_status(_FILED)),
        (ItemField.VALUE, proposal.value),
        (ItemField.EFFORT, proposal.effort),
    )
    item = subject.item
    return tuple((f, v) for f, v in wanted if item is None or item.field_value(f) is None)


def _shown(
    subject: Subject, type_label: str, priority: str, proposal: Proposal
) -> tuple[str, str, str, str]:
    item = subject.item
    value = (item.value if item else None) or proposal.value
    effort = (item.effort if item else None) or proposal.effort
    return (type_label, priority, value, effort)


def _rejected(named: int | None) -> tuple[str, ...]:
    """The note for an original the model named outside the shortlist."""
    if named is None:
        return ()
    return (MESSAGES.roadmap.intake_note_duplicate_rejected.format(number=named),)


def _share_tokens(total: int, checked: Sequence[bool]) -> list[int]:
    """Split `total` batch tokens evenly across checked candidates, giving any remainder to the
    first checked candidate and `0` to unchecked ones (#7150)."""
    count = sum(checked)
    if count == 0:
        return [0] * len(checked)
    each, remainder = divmod(total, count)
    first = True
    shares: list[int] = []
    for is_checked in checked:
        if not is_checked:
            shares.append(0)
        elif first:
            shares.append(each + remainder)
            first = False
        else:
            shares.append(each)
    return shares


@dataclass
class _IntakePlanner:
    """Decides each candidate in turn; one it places joins the comparison set. With
    `agent_candidates`, for a new candidate, the open agent candidates join it too."""

    run: _Run
    agent_candidates: bool = False
    entries: list[_Entry] = field(default_factory=list)
    vectors: list[list[float]] = field(default_factory=list)

    def decide_all(self, subjects: Sequence[Subject]) -> Iterator[IntakeDecision]:
        """Each candidate's decision, in turn. A run with a candidate reads `.github/labels.yml`
        first, so a file it can't use stops it before any timeline read or model call (#1358).
        A placed candidate that has sub-issues does not join the comparison set (#1985)."""
        if not subjects:
            return
        with self.run.timing.phase("read", self.run.repo):
            _ = self.run.descriptions
            kept_subjects: list[Subject] = []
            checked: list[bool] = []
            for subject in subjects:
                try:
                    is_checked = _checked(self.run, subject)
                except GitHubNotAnIssueError as gone:
                    gone.require_issue(subject.number)
                    continue
                kept_subjects.append(subject)
                checked.append(is_checked)
        if not kept_subjects:
            return
        own, embed_shares = self._embed(kept_subjects, checked)
        for subject, vector, embed_tokens in zip(kept_subjects, own, embed_shares, strict=True):
            try:
                with attempt_context() as triage_ctx:
                    decision = self._decide(subject, vector)
            except GitHubNotAnIssueError as gone:
                gone.require_issue(subject.number)
                continue
            decision = replace(decision, tokens=embed_tokens + triage_ctx.tokens)
            joins = decision.outcome is Outcome.PLACE and not subject.sub_issues
            if joins and vector is not None:
                self.entries.append(_Entry(subject.number, subject.title, subject.body, "open"))
                self.vectors.append(vector)
            yield decision

    def _embed(
        self, subjects: Sequence[Subject], checked: Sequence[bool]
    ) -> tuple[list[list[float] | None], list[int]]:
        """Embed the comparison set and the checked candidates in one call, or nothing at all."""
        if not any(checked):
            return [None] * len(subjects), [0] * len(subjects)
        with self.run.timing.phase("parse", self.run.repo):
            self.entries = _comparison(self.run, agent_candidates=self.agent_candidates)
            texts = [entry.text for entry in self.entries]
            texts += [
                subject.text for subject, check in zip(subjects, checked, strict=True) if check
            ]
        with self.run.timing.phase("embed", self.run.repo), attempt_context() as embed_ctx:
            vectors = self.run.model.embed(texts)
        self.vectors = vectors[: len(self.entries)]
        own = iter(vectors[len(self.entries) :])
        return (
            [next(own) if check else None for check in checked],
            _share_tokens(embed_ctx.tokens, checked),
        )

    def _shortlist(self, vector: list[float] | None, apart: Collection[int]) -> list[_Entry]:
        """The comparison entries other than those `apart` names, nearest first, at most
        `DEFAULT_ROADMAP_INTAKE_SHORTLIST` of them."""
        if vector is None:
            return []
        candidates = [
            (index, self.vectors[index])
            for index, entry in enumerate(self.entries)
            if entry.number is not None and entry.number not in apart
        ]
        closest = nearest(vector, candidates, DEFAULT_ROADMAP_INTAKE_SHORTLIST)
        return [self.entries[index] for index in closest]

    def _decide(self, subject: Subject, vector: list[float] | None) -> IntakeDecision:
        """The candidate's decision, compared with neither itself, nor the issue its source
        links, nor that issue's sub-issues (#1985, #2265)."""
        with self.run.timing.phase("neighbour", self.run.repo):
            shortlist = self._shortlist(vector, _apart(self.run, subject))
        fault_str = _candidate_retitle_fault(subject.item)
        request = ProposalRequest(
            title=subject.title,
            body=subject.body[:DEFAULT_ROADMAP_INTAKE_TEXT_CHARS],
            shortlist=tuple(
                entry.neighbour(number)
                for entry in shortlist
                if (number := entry.number) is not None
            ),
            types=self.run.types,
            needs_type=_needs_type(subject, self.run),
            type_notes=tuple((name, self.run.descriptions[name]) for name in self.run.types),
            retitle_fault=fault_str if has_title_fault(fault_str) else "",
        )
        return self._propose(subject, request, shortlist)

    def _propose(
        self,
        subject: Subject,
        request: ProposalRequest,
        shortlist: list[_Entry],
    ) -> IntakeDecision:
        shortlist_entries = {entry.number: entry for entry in shortlist if entry.number is not None}
        try:
            with self.run.timing.phase("model", self.run.repo):
                clear_fallback_count()
                raw = self.run.model.propose(request)
            with self.run.timing.phase("parse", self.run.repo):
                judgement, proposal, subject = _resolve_raw(
                    raw, self.run.types, shortlist_entries, subject, needs_type=request.needs_type
                )
        except (UnusableProposalError, _InvalidProposal) as exc:
            return self._skipped(subject, str(exc), ())
        judgement = self._checked_paths(subject, judgement)
        shadow = _shadow_mark(self.run.model, request, raw, judgement)
        retitle_title = _rewritten_title(
            subject.title, raw.title_summary, request.retitle_fault, subject.labels
        )
        return self._place(subject, proposal, judgement, shadow, retitle_title=retitle_title)

    def fix_placed_titles(self, placed_items: Sequence[Item]) -> tuple[TitleFix, ...]:
        """Plan title rewrites for open placed items that carry a title-rule `retitle.fault`."""
        fixes: list[TitleFix] = []
        for item in placed_items:
            fault_str = _current_retitle_fault(item)
            if not has_title_fault(fault_str):
                continue
            if item.is_tracker and RULE_MISSING_TYPE in parse_faults(fault_str):
                continue
            new_title = _rewritten_title(item.title, "", fault_str, item.labels)
            if new_title is None:
                request = ProposalRequest(
                    title=item.title,
                    body=item.body[:DEFAULT_ROADMAP_INTAKE_TEXT_CHARS],
                    shortlist=(),
                    types=self.run.types,
                    needs_type=False,
                    type_notes=tuple(
                        (name, self.run.descriptions[name]) for name in self.run.types
                    ),
                    retitle_fault=fault_str,
                )
                try:
                    with self.run.timing.phase("model", self.run.repo):
                        raw = self.run.model.propose(request)
                except UnusableProposalError:
                    continue
                new_title = _rewritten_title(item.title, raw.title_summary, fault_str, item.labels)
            if new_title is not None:
                fixes.append(
                    TitleFix(
                        item=item,
                        title=new_title,
                        updated_at=item.updated_at or self.run.now,
                    )
                )
        return tuple(fixes)

    def _checked_paths(self, subject: Subject, judgement: _Judgement) -> _Judgement:
        """A merged pull request flags only when it changed a path that the candidate names
        (#5509). Else the verdict stays a possible duplicate with no flag."""
        named = judgement.possible_duplicate
        if named is None or not (judgement.fixed and judgement.pull_request):
            return judgement
        changed = self.run.store.pull_paths(named)
        if shares_path(f"{subject.title}\n{subject.body}", changed):
            return judgement
        note = MESSAGES.roadmap.intake_note_no_shared_path.format(number=named)
        return replace(judgement, fixed=False, notes=(*judgement.notes, note))

    def _flag(self, subject: Subject, judgement: _Judgement) -> DuplicateFlag | None:
        """The flag to record for the candidate: the one it holds already for the same fix, so a
        new read does not restart the hold, else a flag of now."""
        named = judgement.possible_duplicate
        if named is None or not judgement.fixed:
            return None
        held = recorded_flag(subject.item) if subject.item is not None else None
        if held is not None and held.number == named:
            return held
        return DuplicateFlag(number=named, time=self.run.now)

    def _skipped(self, subject: Subject, reason: str, notes: tuple[str, ...]) -> IntakeDecision:
        """A candidate with no usable proposal: nothing is written."""
        return IntakeDecision(subject, Outcome.SKIP, reason=reason, notes=notes)

    def _place(
        self,
        subject: Subject,
        proposal: Proposal,
        judgement: _Judgement,
        shadow: str | None,
        *,
        retitle_title: str | None = None,
    ) -> IntakeDecision:
        title = _title_labels(subject, self.run)
        type_label = subject.type_label or title.type_label or proposal.type
        priority = _priority(self.run.store, subject, proposal)
        placement = _placement(subject)
        fields = _fields(subject, proposal)
        added = None if subject.type_label else type_label
        scope_added = title.scope_label if subject.scope_label is None else None
        lines = _reason_lines(proposal, priority, judgement, title, body=subject.body)
        comment = (
            None
            if not lines
            or _has_comment(self.run.store, subject, CONST_ROADMAP_INTAKE_REASON_MARKER)
            else _comment(lines)
        )
        parent = _source_issue(self.run, subject) if subject.number is None else None
        return IntakeDecision(
            subject,
            Outcome.PLACE,
            labels=tuple(label for label in (added, scope_added) if label),
            placement=placement,
            fields=fields,
            priority=priority[0],
            comment=comment,
            filing_labels=_filing_labels(subject),
            shown=_shown(subject, type_label, priority[0], proposal),
            notes=judgement.notes + proposal.notes,
            reasons=lines,
            possible_duplicate=judgement.possible_duplicate,
            duplicate_reason=judgement.reason if judgement.possible_duplicate is not None else "",
            related=judgement.related,
            related_reason=judgement.reason if judgement.related is not None else "",
            parent=parent,
            shadow=shadow,
            flag=self._flag(subject, judgement),
            fallbacks=candidate_fallback_count(),
            retitle_title=retitle_title,
        )


def _shadow_mark(
    model: IntakeModel, request: ProposalRequest, raw: ModelProposal, judgement: _Judgement
) -> str | None:
    """The mark of the shadow observation of Jev for a candidate whose triage reply is `raw`, or
    None when the model observes nothing (#4395). The observation changes no value of the
    proposal."""
    if not isinstance(model, ObservingModel):
        return None
    return model.observe(request, raw, judgement.possible_duplicate)


def plan_intake(
    store: IntakeReads,
    *,
    repo: str,
    model: IntakeModel,
    ref: str | None = None,
    issues: Collection[int] = (),
    new: NewCandidate | None = None,
    limit: int | None = None,
    waiting: Mapping[int, Waiting] | None = None,
    failed: Mapping[int, Failed] | None = None,
    now: datetime | None = None,
    timing: IntakeTiming | None = None,
) -> IntakePlan:
    """Decide every candidate of `repo`, whose roadmap `store` reads, or only `issues`, or only
    the `new` candidate, writing nothing; with `limit`, at most that many, fresh ones first, by
    what `waiting` says was decided before. A candidate whose placement failed, by `failed`, less
    than the wait of its failure class before `now` is left out before any model call, and its
    number is in `held` (#4061). The run reads only the issues of `roadmap_issues`, so an issue of
    a bot of `roadmap.skip_authors` is no candidate and no item to compare with (#6038). It
    compares no candidate with the onboarding issue of the Service, open or closed (#8469).

    A `new` candidate whose text looks like it holds a secret raises `SecurityError` first.
    """
    active_timing = timing if timing is not None else IntakeTiming()
    if new is not None:
        new.refuse_secrets()
        new.refuse_invalid_signals()
    at = now or datetime.now(UTC)
    with active_timing.phase("read", repo):
        raw_issues = store.issues()
        fixed = [
            issue
            for issue in store.fixed_before(
                at - timedelta(days=CONST_ROADMAP_INTAKE_FIXED_WINDOW_DAYS)
            )
            if not is_onboarding_issue(issue)
        ]
    with active_timing.phase("parse", repo):
        listed = roadmap_issues(raw_issues)
        run = _Run(
            store=store,
            repo=repo,
            model=model,
            ref=ref,
            issues=listed,
            items={item.number: item for item in select_items(listed)},
            timing=active_timing,
            fixed=fixed,
            now=at,
        )
        subjects, missing, others = _subjects(run, issues, new)
        held = _held(subjects, failed or {}, now)
        subjects = [subject for subject in subjects if subject.number not in held]
        others = [subject for subject in others if subject.number not in held]
        queue = (
            _Queue(subjects, (), False) if limit is None else _queue(subjects, waiting or {}, limit)
        )
    planner = _IntakePlanner(run, agent_candidates=new is not None)
    decisions = tuple(planner.decide_all(queue.decided))
    placed_with_faults: list[Item] = []
    if new is None:
        placed_with_faults = sorted(
            (
                item
                for item in run.items.values()
                if item.state is GitHubState.OPEN
                and has_title_fault(_current_retitle_fault(item))
                and (not issues or item.number in issues)
                and item.number not in held
            ),
            key=lambda item: item.number,
        )
        if limit is not None:
            placed_with_faults = placed_with_faults[: max(0, limit - len(queue.decided))]
    title_fixes = planner.fix_placed_titles(placed_with_faults)
    reopened: tuple[Item, ...] = ()
    if new is None:
        reopened = tuple(
            sorted(
                (
                    item
                    for item in run.items.values()
                    if item.state is GitHubState.OPEN
                    and item.status is None
                    and item.owner is None
                    and (not issues or item.number in issues)
                    and item.number not in held
                ),
                key=lambda item: item.number,
            )
        )
    return IntakePlan(
        decisions=decisions,
        missing=missing,
        limit=limit,
        left=queue.left,
        fresh_left=queue.fresh_left,
        others_fresh=waiting is not None and any(_fresh(other, waiting) for other in others),
        held=held,
        timing=active_timing,
        title_fixes=title_fixes,
        reopened=reopened,
        now=at,
    )


def dry_run_intake(
    repo: str,
    *,
    ref: str | None = None,
    issues: Collection[int] = (),
    new: NewCandidate | None = None,
    limit: int | None = None,
    full: bool = False,
) -> IntakePlan:
    """The plan a dry run returns: no request made, the requests a run on `repo` over every
    candidate, only `issues`, or only the `new` candidate makes, in order, with placeholders for
    what a read gives; with `limit`, its per-candidate requests say they are for that many, and
    with `full`, the run reads the whole listing. A `new` candidate whose text looks like it
    holds a secret raises `SecurityError`, as it does for a run."""
    each = new is None and not issues
    if new is not None:
        new.refuse_secrets()
        new.refuse_invalid_signals()
        subjects = [MESSAGES.roadmap.intake_new.format(title=new.title)]
    elif issues:
        subjects = [f"#{number}" for number in sorted(set(issues))]
    else:
        subjects = [MESSAGES.roadmap.intake_placeholder_each]
    source_parent = source_parent_number(repo, new.source) if new is not None else None
    reads, writes = planned_requests(
        subjects,
        repo=repo,
        ref=ref,
        new=new is not None,
        each=each,
        limit=limit,
        parent=source_parent,
        full=full,
    )
    return IntakePlan(decisions=(), limit=limit, dry_run=True, requests=reads, writes=writes)


# ── Writing ───────────────────────────────────────────────────────────────────


def _lacks(decision: IntakeDecision, part: str) -> RoadmapIntakeError:
    """The error for a decision that has no `part`, which the writes or the report need."""
    return RoadmapIntakeError(
        MESSAGES.roadmap.intake_decision_lacks.format(subject=decision.subject.name, part=part)
    )


def _placement_target(
    store: RoadmapStore,
    decision: IntakeDecision,
    on_filed: Callable[[int], None] | None = None,
) -> tuple[int, Item]:
    """The issue a placement writes to and its Item: the subject's, or, for a new candidate, the
    issue filed for it. A new candidate goes in one `create_issue` request that carries every
    label and the job record of its fields, so intake sends no label write and no field write for
    it (#4452). An issue's subject without its Item is refused before any write."""
    subject = decision.subject
    if subject.number is None:
        labels = (
            *decision.filing_labels,
            *decision.labels,
            *(field_label(item_field, value) for item_field, value in decision.fields),
        )
        body = with_record(
            subject.body,
            encode_job_record({}, dict(decision.fields)) if decision.fields else None,
        )
        filed = store.create_issue(subject.title, body, labels=labels)
        if on_filed is not None:
            on_filed(filed.number)
        return filed.number, item_of(filed)
    if subject.item is None:
        raise _lacks(decision, "item")
    return subject.number, subject.item


def _placement_marks(
    decision: IntakeDecision,
) -> JobRecord:
    marks: JobRecord = {}
    if decision.shadow:
        marks[IntakeRecordKey.JEV_SHADOW] = decision.shadow
    if decision.flag is not None:
        marks[IntakeRecordKey.DUPLICATE_OF] = decision.flag.encoded()
    if decision.retitle_title is not None:
        marks[RetitleRecordKey.FAULT] = None
        marks[RetitleRecordKey.CHECKED] = None
    return marks


def _record_failed_check_in(
    store: RoadmapStore, number: int, unit: str | None, exc: BaseException
) -> None:
    from devops_cli.exceptions import ServiceStoppingError

    if isinstance(
        exc,
        (
            GitHubNotAnIssueError,
            GitHubRateLimitError,
            GitHubUnauthenticatedError,
            ServiceStoppingError,
        ),
    ):
        return
    from devops_cli.roadmap.checkout import CheckoutJob, check_in

    check_in(store, number, CheckoutJob.INTAKE, unit=unit, result="failed")


def _write_placement_updates(
    store: RoadmapStore, decision: IntakeDecision, number: int, item: Item
) -> None:
    """Write parent link, labels, fields, and reason comment for a placement."""
    if decision.parent is not None:
        store.add_sub_issue(decision.parent, number)
    if decision.subject.number is not None:
        for label in decision.labels:
            store.label_issue(number, label)
        if decision.fields:
            store.set_fields(item, dict(decision.fields))
    if decision.comment:
        store.job_comment(
            CommentTarget.issue(number),
            JobComment(
                job=CommentJob.INTAKE,
                key=f"intake-{number}",
                kind=CommentKind.EVENT,
                body=decision.comment,
            ),
        )
    if (
        decision.possible_duplicate is None
        and decision.parent is None
        and decision.subject.number is not None
    ):
        from devops_cli.roadmap.alert_links import link_matching_alert_cause

        link_matching_alert_cause(
            store,
            number=number,
            body=decision.subject.body,
            created_at=getattr(decision.subject, "created_at", None),
        )


def _apply_placement(
    store: RoadmapStore,
    decision: IntakeDecision,
    *,
    repo: str = "",
    on_filed: Callable[[int], None] | None = None,
    on_attempt: Callable[[int], None] | None = None,
) -> int:
    """Make one placement's writes in order, Priority last, and return the issue's number. A
    decision that lacks its Priority or its Item is refused before the first write. A new
    candidate takes no label write and no field write, and an existing one writes its fields in
    one `set_fields` request (#4452)."""
    from devops_cli.roadmap.checkout import (
        CheckoutJob,
        check_out_with_attempt,
        end_write_check_in,
    )

    priority = decision.priority
    if priority is None:
        raise _lacks(decision, "Priority")
    number, item = _placement_target(store, decision, on_filed=on_filed)
    if decision.subject.number is not None:
        unit, attempt = check_out_with_attempt(
            store, number, CheckoutJob.INTAKE, repo=repo, item=item
        )
        if attempt is not None and on_attempt is not None:
            on_attempt(attempt)
    else:
        unit = None
    try:
        _write_placement_updates(store, decision, number, item)
        marks = _placement_marks(decision)
        checkin = end_write_check_in(store, number, CheckoutJob.INTAKE, unit=unit, result="placed")
        all_marks = {**marks, **checkin}
        store.set_field(item, ItemField.PRIORITY, priority, marks=all_marks or None)
        if decision.retitle_title is not None and decision.subject.number is not None:
            store.set_title(number, decision.retitle_title)
    except Exception as exc:
        _record_failed_check_in(store, number, unit, exc)
        raise
    return number


def apply_pending_placements(
    store: RoadmapStore,
    record: IntakeRecord,
    *,
    repo: str = "",
) -> tuple[IntakeRecord, IntakeApplied]:
    """Replay any decided entries in `record` whose `placed` flag is clear before calling the
    intake model, so a retry after an interrupted run places them with no model call (#4565)."""
    pending_entries = [
        (number, entry)
        for number, entry in sorted(record.waiting.items())
        if not entry.placed and entry.placement is not None and number not in record.failed
    ]
    if not pending_entries:
        return record, IntakeApplied()
    open_issues = {
        issue.number: issue for issue in store.issues() if issue.state is GitHubState.OPEN
    }
    decisions: list[IntakeDecision] = []
    updated = record
    for number, entry in pending_entries:
        placement = entry.placement
        issue = open_issues.get(number)
        if placement is None or issue is None:
            updated = updated.mark_placed(number)
            continue
        item = item_of(issue)
        if item.priority is not None:
            updated = updated.mark_placed(number)
            continue
        subject = Subject(
            number=item.number,
            title=item.title,
            body=item.body,
            labels=item.labels,
            item=item,
            updated_at=entry.updated_at,
        )
        decisions.append(
            IntakeDecision(
                subject=subject,
                outcome=Outcome.PLACE,
                labels=placement.labels,
                fields=placement.fields,
                priority=placement.priority,
                comment=placement.comment,
                parent=placement.parent,
                retitle_title=placement.retitle_title,
            )
        )
    if not decisions:
        return updated, IntakeApplied()
    plan = IntakePlan(decisions=tuple(decisions))
    applied = apply_intake(store, plan, repo=repo)
    failed_numbers = {f.number for f in applied.failed if f.number is not None}
    for decision in decisions:
        num = decision.subject.number
        if num is not None and num not in failed_numbers:
            updated = updated.mark_placed(num)
    return updated, applied


def _apply_decision(
    store: RoadmapStore,
    decision: IntakeDecision,
    *,
    repo: str = "",
    on_filed: Callable[[int], None] | None = None,
    on_attempt: Callable[[int], None] | None = None,
) -> IntakeApplied:
    """One candidate's writes, and what they wrote."""
    if decision.outcome is not Outcome.PLACE:
        return IntakeApplied()
    number = _apply_placement(store, decision, repo=repo, on_filed=on_filed, on_attempt=on_attempt)
    return IntakeApplied(
        placed=1,
        filed=() if decision.subject.number else (number,),
    )


class CandidateResult(StrEnum):
    """The result of one candidate in `devops_cli_roadmap_intake_candidates_total` (#4067). A
    candidate that intake places and that the model flags as a possible duplicate is `duplicate`:
    the verdict only flags, and intake still places it."""

    PLACED = "placed"
    DUPLICATE = "duplicate"
    SKIPPED = "skipped"
    FAILED = "failed"


def start_candidate_counts(repo: str) -> None:
    """Add 0 for each result of `repo`, so the four series exist before the first candidate and a
    rate or an increase query finds them."""
    for result in CandidateResult:
        emit(ROADMAP_INTAKE_CANDIDATES_TOTAL, 0, {"repo": repo, "result": result.value})


def _count_candidate(
    repo: str,
    result: CandidateResult,
    number: int | None,
    failure: FailureClass | None = None,
    *,
    logged: bool = True,
    fallbacks: int = 0,
    tokens: int = 0,
    attempt: int | None = None,
) -> None:
    """Count the result of one candidate, and log its result line (#4845) unless `logged` is
    False."""
    from devops_cli.roadmap.checkout import attempt_count

    emit(ROADMAP_INTAKE_CANDIDATES_TOTAL, 1, {"repo": repo, "result": result.value})
    if logged:
        log_job_result(
            RoadmapJob.INTAKE,
            repo,
            number,
            result.value,
            failure=failure,
            counts={**attempt_count(attempt), "fallbacks": fallbacks, "tokens": tokens},
        )


def _written_result(decision: IntakeDecision) -> CandidateResult:
    """The result of a candidate whose writes were made: skipped when intake decided to skip it."""
    if decision.outcome is not Outcome.PLACE:
        return CandidateResult.SKIPPED
    if decision.possible_duplicate is not None:
        return CandidateResult.DUPLICATE
    return CandidateResult.PLACED


def _failed_placement(
    subject: Subject,
    exc: GitHubOperationError,
    *,
    filed_number: int | None = None,
) -> PlacementFailure:
    """Record `subject` as skipped for its failed write, with the error's class and its masked,
    bounded text: the status code and the message of GitHub (#3651)."""
    reason = redact_text(str(exc))[:CONST_MAX_ERROR_DETAIL_LENGTH]
    failure = PlacementFailure(
        subject.number if filed_number is None else filed_number,
        subject.title,
        f"{type(exc).__name__}: {reason}",
        failure_class_of(exc),
        filed=filed_number is not None,
        step=str((exc.details or {}).get("operation") or "roadmap.write"),
    )
    logger.warning(MESSAGES.roadmap.intake_skipped.format(name=failure.name, error=failure.error))
    return failure


def _record_failed_candidate(
    decision: IntakeDecision,
    exc: GitHubOperationError,
    *,
    repo: str,
    filed_here: list[int],
    failed: list[PlacementFailure],
    extra_filed: list[int],
    attempt: int | None = None,
) -> None:
    """Append a failed candidate entry and record any newly filed issue number."""
    filed_num = filed_here[0] if filed_here else None
    if filed_num is not None:
        extra_filed.append(filed_num)
    failure = _failed_placement(decision.subject, exc, filed_number=filed_num)
    failed.append(failure)
    _count_candidate(
        repo,
        CandidateResult.FAILED,
        filed_num or decision.subject.number,
        failure.failure_class,
        fallbacks=decision.fallbacks,
        tokens=decision.tokens,
        attempt=attempt,
    )


def _reconcile_changed_candidate(
    store: RoadmapStore,
    decision: IntakeDecision,
    *,
    repo: str,
    filed_here: list[int],
    written: list[IntakeApplied],
    extra_filed: list[int],
) -> None:
    """Re-read a newly filed issue on `RoadmapItemChangedError` in case another writer placed it."""
    number = decision.subject.number
    target_num = filed_here[0] if filed_here else number
    # Fresh read: see whether another writer placed the issue after the error.
    external_item = store.item(filed_here[0], fresh=True) if number is None and filed_here else None
    if external_item is not None and external_item.priority is not None:
        written.append(
            IntakeApplied(
                placed=1,
                filed=() if target_num is None else (target_num,),
            )
        )
        _count_candidate(
            repo,
            CandidateResult.PLACED,
            target_num,
            fallbacks=decision.fallbacks,
            tokens=decision.tokens,
        )
        return
    if number is None and filed_here:
        extra_filed.append(filed_here[0])
    logger.info(MESSAGES.roadmap.intake_item_changed.format(name=decision.subject.name))
    _count_candidate(repo, CandidateResult.SKIPPED, target_num, logged=False)


def _emit_title_fix_metrics(repo: str, reference_now: datetime, edited_at: datetime) -> None:
    emit(ROADMAP_RETITLE_FIXES_TOTAL, 1, {"repo": repo})
    emit(
        ROADMAP_RETITLE_FIX_LAG_SECONDS,
        max(0.0, (reference_now - edited_at).total_seconds()),
        {"repo": repo},
    )


def _apply_title_fixes(
    store: RoadmapStore,
    plan: IntakePlan,
    *,
    repo: str,
    timing: IntakeTiming,
    failed: list[PlacementFailure],
) -> None:
    ref_now = plan.now or datetime.now(UTC)
    for fix in plan.title_fixes:
        try:
            with timing.phase("write", repo):
                store.set_marks(
                    fix.item,
                    {RetitleRecordKey.FAULT: None, RetitleRecordKey.CHECKED: None},
                )
                store.set_title(fix.item.number, fix.title)
        except GitHubRateLimitError, GitHubUnauthenticatedError:
            raise
        except (GitHubNotAnIssueError, RoadmapItemChangedError, GitHubOperationError) as exc:
            failed.append(
                PlacementFailure(
                    fix.item.number,
                    fix.item.title,
                    f"{type(exc).__name__}: {redact_text(str(exc))[:CONST_MAX_ERROR_DETAIL_LENGTH]}",
                    failure_class_of(exc),
                )
            )
        else:
            _emit_title_fix_metrics(repo, ref_now, fix.updated_at)


def _record_candidate_success(
    plan: IntakePlan,
    decision: IntakeDecision,
    applied: IntakeApplied,
    *,
    repo: str,
    written: list[IntakeApplied],
    attempt: int | None = None,
) -> None:
    written.append(applied)
    if decision.retitle_title is not None:
        ref_now = plan.now or datetime.now(UTC)
        _emit_title_fix_metrics(repo, ref_now, decision.subject.updated_at or ref_now)
    number = decision.subject.number
    filed = number if number is not None else next(iter(applied.filed), None)
    if filed is not None and decision.possible_duplicate is not None:
        record_intake_flagged_issue(filed)
    _count_candidate(
        repo,
        _written_result(decision),
        filed,
        fallbacks=decision.fallbacks,
        tokens=decision.tokens,
        attempt=attempt,
    )


def apply_intake(
    store: RoadmapStore,
    plan: IntakePlan,
    *,
    repo: str,
    timing: IntakeTiming | None = None,
    on_filed: Callable[[int], None] | None = None,
) -> IntakeApplied:
    """Make the plan's writes, one candidate at a time. A candidate whose write fails is
    skipped and named in `failed`, and the others are still written (#1443). An Item that a
    person changed since the plan is refused before any write: it is no failure, the next plan
    decides the candidate again (#4042). A rate limit or a token GitHub refuses stops the round,
    since every later write would be refused too (#983). Each candidate adds 1 to
    `devops_cli_roadmap_intake_candidates_total` for `repo` under its result (#4067), and logs
    one result line with the number of its issue (#4845); the candidate whose write ends the
    round counts nothing. A changed Item counts as `skipped` and logs no result line unless
    another writer already placed it with `priority/*` (#4873)."""
    active_timing = timing or plan.timing or IntakeTiming()
    written: list[IntakeApplied] = []
    failed: list[PlacementFailure] = []
    extra_filed: list[int] = []
    for decision in plan.decisions:
        number = decision.subject.number
        filed_here: list[int] = []
        attempt_here: list[int] = []

        def _record_filed(created_number: int, *, _holder: list[int] = filed_here) -> None:
            _holder.append(created_number)
            if on_filed is not None:
                on_filed(created_number)

        try:
            with active_timing.phase("write", repo):
                applied = _apply_decision(
                    store,
                    decision,
                    repo=repo,
                    on_filed=_record_filed,
                    on_attempt=attempt_here.append,
                )
        except GitHubRateLimitError, GitHubUnauthenticatedError:
            raise
        except GitHubNotAnIssueError as gone:
            if number is None or gone.number != number:
                _record_failed_candidate(
                    decision,
                    gone,
                    repo=repo,
                    filed_here=filed_here,
                    failed=failed,
                    extra_filed=extra_filed,
                    attempt=attempt_here[-1] if attempt_here else None,
                )
        except RoadmapItemChangedError:
            _reconcile_changed_candidate(
                store,
                decision,
                repo=repo,
                filed_here=filed_here,
                written=written,
                extra_filed=extra_filed,
            )
        except GitHubOperationError as exc:
            _record_failed_candidate(
                decision,
                exc,
                repo=repo,
                filed_here=filed_here,
                failed=failed,
                extra_filed=extra_filed,
                attempt=attempt_here[-1] if attempt_here else None,
            )
        else:
            _record_candidate_success(
                plan,
                decision,
                applied,
                repo=repo,
                written=written,
                attempt=attempt_here[-1] if attempt_here else None,
            )
    _apply_title_fixes(store, plan, repo=repo, timing=active_timing, failed=failed)
    return IntakeApplied(
        placed=sum(each.placed for each in written),
        filed=tuple(number for each in written for number in each.filed) + tuple(extra_filed),
        failed=tuple(failed),
    )


def raise_for_failed_placements(applied: IntakeApplied) -> None:
    """Fail a round in which any candidate's write failed, once the others are written: the
    error names each skipped candidate with its error's class and masked text (#1443, #3651)."""
    if not applied.failed:
        return
    texts = MESSAGES.roadmap
    filed_failures = [f for f in applied.failed if f.filed and f.number is not None]
    other_failures = [f for f in applied.failed if not f.filed or f.number is None]
    parts: list[str] = []
    if filed_failures:
        parts.extend(
            texts.intake_failed_after_filing.format(
                number=f.number,
                step=f.step or "roadmap.write",
                error=f.error,
            )
            for f in filed_failures
        )
    if other_failures:
        items = ", ".join(
            texts.intake_failed_item.format(name=f.name, error=f.error) for f in other_failures
        )
        parts.append(texts.intake_failed.format(count=len(other_failures), items=items))
    raise RoadmapIntakeError(
        "; ".join(parts),
        failed_items=[failure.number for failure in applied.failed if failure.number is not None],
    )


def intake_candidate(
    store: RoadmapStore,
    candidate: NewCandidate,
    *,
    repo: str,
    model: IntakeModel,
    ref: str | None = None,
    confirm: bool = False,
) -> CandidateOutcome:
    """The entry point discovery (#745) and the review hand-off call: decide one candidate that
    is not an issue yet, and with `confirm` file and place it, or place the issue that a stopped
    run filed for it."""
    plan = plan_intake(store, repo=repo, model=model, ref=ref, new=candidate)
    (decision,) = plan.decisions
    applied = apply_intake(store, plan, repo=repo) if confirm else None
    if applied is not None:
        raise_for_failed_placements(applied)
    number = applied.filed[0] if applied and applied.filed else None
    if applied is not None and number is None and decision.outcome is Outcome.PLACE:
        number = decision.subject.number
    return CandidateOutcome(plan=plan, decision=decision, number=number)


# ── The report ────────────────────────────────────────────────────────────────


def _decision_lines(decision: IntakeDecision) -> list[str]:
    texts = MESSAGES.roadmap
    subject = decision.subject.name
    if decision.outcome is Outcome.SKIP:
        return [texts.intake_skip_line.format(subject=subject, reason=decision.reason)]
    if decision.placement is None:
        raise _lacks(decision, "placement")
    kind, priority, value, effort = decision.shown
    placed = texts.intake_place_line.format(
        subject=subject,
        type=kind,
        priority=priority,
        value=value,
        effort=effort,
        placement=decision.placement.text,
    )
    lines = [placed]
    if decision.possible_duplicate is not None:
        possible = texts.intake_possible_duplicate_line.format(
            number=decision.possible_duplicate, reason=decision.duplicate_reason
        )
        lines.append(possible.rstrip())
    if decision.related is not None:
        related = texts.intake_related_line.format(
            number=decision.related, reason=decision.related_reason
        )
        lines.append(related.rstrip())
    return lines


def render_intake_dry_run(plan: IntakePlan, *, repo: str) -> None:
    """Print a dry run's report: the requests a run makes, numbered in order, then the writes
    `--confirm` adds, each command as it would run."""
    texts = MESSAGES.roadmap
    heading = "\n\n".join([texts.intake_title.format(repo=repo), texts.intake_dry_run])
    render_request_plan(heading, plan.requests, described=True)
    notes = texts.plan_dry_run_notes
    render_request_plan(texts.intake_dry_run_writes, plan.writes, notes, described=True)


def render_intake(plan: IntakePlan, *, repo: str) -> str:
    """The run's report: each candidate, its writes and notes, and what the run spent. A dry
    run prints through `render_intake_dry_run`."""
    texts = MESSAGES.roadmap
    lines = [texts.intake_title.format(repo=repo), ""]
    if not plan.decisions and not plan.missing:
        lines.append(texts.intake_nothing)
    for decision in plan.decisions:
        lines += _decision_lines(decision)
        if decision.has_writes:
            lines.append(texts.intake_writes.format(writes="; ".join(decision.writes())))
        lines += [texts.intake_note.format(note=note) for note in decision.notes]
    lines += [texts.intake_not_candidate.format(number=number) for number in plan.missing]
    left = ", ".join(f"#{number}" for number in plan.left)
    lines += [texts.intake_left.format(limit=plan.limit, left=left)] if plan.left else []
    lines += ["", plan.spend.render()] if plan.spend is not None else []
    return "\n".join(lines) + "\n"


__all__ = [
    "CandidateOutcome",
    "Failed",
    "Filer",
    "IntakeApplied",
    "IntakeDecision",
    "IntakePlan",
    "IntakeRecord",
    "NewCandidate",
    "Outcome",
    "Placement",
    "PlacementFailure",
    "Proposal",
    "Subject",
    "Waiting",
    "apply_intake",
    "dry_run_intake",
    "intake_candidate",
    "plan_intake",
    "raise_for_failed_placements",
    "render_intake",
    "render_intake_dry_run",
    "validate_proposal",
]
