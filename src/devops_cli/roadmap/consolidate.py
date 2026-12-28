"""`devops roadmap consolidate` (#3740): a plan of proposed groups of open items that share a
root cause.

The shortlists of `consolidate_shortlist.py` give the candidates. A judge (`consolidate_judge.py`)
proposes a group for each shortlist and tries to refute it. **A model verdict only flags.** The
run writes a local plan and no GitHub change: it never closes, merges, relabels or moves an item.
The only write is `decline_group`, one mark in the job record of the anchor of a group.

**Rules in code.** The judge's answer is cut down by `settle`, whatever the judge says:

- An anchor or a member outside the shortlist is dropped, and so is a started item (status In
  Progress or In Review) as a member. A started item is an anchor only for a `link-only` group.
- An item with a milestone is never merged, never made a child and never closed with its anchor.
  No job writes a milestone (the store has no method to set one), so a person set it. The item may
  be an anchor or a link.
- Only a kept group has a non-link action; a weakened group is `link-only`, and a dropped group
  is not in the plan. An action that the shape does not allow becomes `link`.
- A cited `#N` must be an issue of the repository, and a cited `path:line` a line of the file at
  the recorded commit. A citation that fails is dropped and recorded.

**Memory.** A group id follows the members (`group_id`). A decline stores the id in the job record
of the anchor. A group with an id that is declined, a group whose members all link to the anchor
already, and a member that a person reopened after a close as a duplicate of the anchor are not
proposed. The plan keeps the judgement of each shortlist under the hash of its case, so a rerun
over the same case makes no model call and marks its groups `carried`. Each judged shortlist is
saved to `<date>.progress.json` at once. The plan `<date>.json` is written when every shortlist is
done, so a gateway that does not answer leaves no plan and keeps the work.
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Final, Protocol

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from devops_cli.ai.client.models import StructuredOutputValidationError
from devops_cli.config.constants import (
    CONST_GH_ISSUE_STATE_REASON_REOPENED,
    CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS,
    CONST_ROADMAP_CONSOLIDATE_DIR,
    CONST_ROADMAP_CONSOLIDATE_MARGIN_SECONDS,
    CONST_ROADMAP_CONSOLIDATE_RUN_BUDGET_SECONDS,
    CONST_ROADMAP_STATUS_IN_PROGRESS,
    CONST_ROADMAP_STATUS_IN_REVIEW,
)
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD,
    DEFAULT_ROADMAP_CONSOLIDATE_JUDGED,
    DEFAULT_ROADMAP_CONSOLIDATE_TEXT_CHARS,
)
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.validation import ValidationError as InvalidInputError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.lang import MESSAGES
from devops_cli.output.file_writer import write_json_file
from devops_cli.roadmap.body_hash import text_of_a_person
from devops_cli.roadmap.consolidate_judge import (
    Action,
    CaseItem,
    CaseMember,
    Citation,
    Judgement,
    MemberVerdict,
    Refutation,
    Shape,
    ShortlistCase,
    ShortlistJudge,
)
from devops_cli.roadmap.consolidate_shortlist import (
    Member,
    Shortlist,
    Signal,
    consolidation_groups,
)
from devops_cli.roadmap.failure import FailureClass, StepName, failure_class_of
from devops_cli.roadmap.stores.store import (
    ChangeKind,
    CloseReason,
    ConsolidateRecordKey,
    GitHubState,
    IssueRecord,
    RoadmapStore,
)

logger = logging.getLogger(__name__)

_STARTED: Final[frozenset[str]] = frozenset(
    {CONST_ROADMAP_STATUS_IN_PROGRESS, CONST_ROADMAP_STATUS_IN_REVIEW}
)
# The actions a shape allows besides `link`.
_ALLOWED: Final[dict[Shape, frozenset[Action]]] = {
    Shape.MERGE: frozenset({Action.MERGE}),
    Shape.PARENT: frozenset({Action.CHILD}),
    Shape.CLOSE: frozenset({Action.CLOSE_WHEN_ANCHOR_MERGES}),
    Shape.LINK_ONLY: frozenset(),
}
_PLAN_FILE_PATTERN: Final[str] = "????-??-??.json"
_ID_HEX: Final[int] = 8


# ── The plan ──


class Source(Protocol):
    """The files of one commit of the repository: the edge of `git show <sha>:<path>`."""

    @property
    def sha(self) -> str | None:
        """The commit, once a file was read; None before."""

    def read(self, path: str) -> str | None:
        """The text of `path` at the commit, or None when there is no such file."""


class GitSource:
    """The files of `ref` in the clone `checkout` of `repo`, read with `git show <sha>:<path>`. The
    commit is resolved on the first read and recorded. A clone of another repository, a ref that
    does not resolve and a missing file all read as no file, so a cited path then fails."""

    def __init__(self, checkout: Path, repo: str, ref: str | None = None) -> None:
        self._checkout = checkout
        self._repo = repo
        self._ref = ref
        self._sha: str | None = None
        self._usable: bool | None = None

    @property
    def sha(self) -> str | None:
        return self._sha

    def _resolve(self) -> bool:
        from devops_cli.core.repo import get_repo_origin_name
        from devops_cli.exceptions import GitOperationError
        from devops_cli.roadmap.clone_git import default_branch, git

        if self._usable is None:
            operation = "roadmap.consolidate.source"
            origin = get_repo_origin_name(self._checkout)
            self._usable = origin is not None and origin.lower() == self._repo.lower()
            if self._usable:
                try:
                    ref = (
                        self._ref or f"origin/{default_branch(self._checkout, operation=operation)}"
                    )
                    self._sha = git(
                        self._checkout,
                        "rev-parse",
                        "--verify",
                        f"{ref}^{{commit}}",
                        operation=operation,
                    )
                except GitOperationError as exc:
                    logger.warning("The ref of the cited files does not resolve: %s", exc)
                    self._usable = False
            else:
                logger.warning(
                    "%s is no clone of %s, so cited files read as missing.",
                    self._checkout,
                    self._repo,
                )
        return self._usable

    def read(self, path: str) -> str | None:
        from devops_cli.exceptions import GitOperationError
        from devops_cli.roadmap.clone_git import git

        if not self._resolve():
            return None
        try:
            return git(
                self._checkout, "show", f"{self._sha}:{path}", operation="roadmap.consolidate.show"
            )
        except GitOperationError:
            return None


@dataclass(frozen=True)
class Edges:
    """What a run reaches beyond the store: the judge, the embedder and the files of the
    commit."""

    judge: ShortlistJudge
    embed: Callable[[Sequence[str]], list[list[float]]]
    source: Source


class GroupMember(BaseModel):
    """A member of a group: what a later apply does with it, why, and the evidence: what tools
    found, then what the judge cited and code confirmed."""

    model_config = ConfigDict(frozen=True)

    number: int
    action: Action
    reason: str
    evidence: tuple[str, ...] = ()


class Group(BaseModel):
    """A proposed group. `verdict` is that of the refutation (kept or weakened). `carried` says
    that the plan of an earlier run held the group too. `rejected` lists the citations that code
    dropped."""

    model_config = ConfigDict(frozen=True)

    id: str
    anchor: int
    shape: Shape
    theme: str
    root_cause: str
    members: tuple[GroupMember, ...]
    consistency_gained: str
    risks: tuple[str, ...] = ()
    confidence: float
    verdict: Refutation
    reasons: tuple[str, ...] = ()
    carried: bool = False
    rejected: tuple[str, ...] = ()


class PendingClose(BaseModel):
    """A member to close when its anchor merges: listed until the anchor is closed as completed."""

    model_config = ConfigDict(frozen=True)

    member: int
    anchor: int
    group: str


class Failure(BaseModel):
    """A shortlist that could not be judged: the step, the class of the failure and its text."""

    model_config = ConfigDict(frozen=True)

    anchor: int
    step: StepName
    failure_class: FailureClass
    error: str


class LeftOut(BaseModel):
    """A shortlist whose group is not in the plan, and why: the group id when there is one."""

    model_config = ConfigDict(frozen=True)

    anchor: int
    group: str | None = None
    reason: str


class Judged(BaseModel):
    """The judgement of one case, kept under the digest of the case."""

    model_config = ConfigDict(frozen=True)

    digest: str
    judgement: Judgement


class Plan(BaseModel):
    """The plan of a run. `judged` is the record of the model output; a dry run holds the
    requests of a run in `requests` and is no file."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    repo: str
    day: date
    sha: str | None = None
    groups: tuple[Group, ...] = ()
    pending_closes: tuple[PendingClose, ...] = ()
    failures: tuple[Failure, ...] = ()
    left_out: tuple[LeftOut, ...] = ()
    judged: tuple[Judged, ...] = ()
    unjudged: int = 0
    spent_usd: float = 0.0
    spend_exceeded: bool = False
    budget_exceeded: bool = False
    dry_run: bool = Field(default=False, exclude=True)
    requests: tuple[PlannedRequest, ...] = Field(default=(), exclude=True)
    write_requests: tuple[PlannedRequest, ...] = Field(default=(), exclude=True)

    @property
    def new_groups(self) -> tuple[Group, ...]:
        """The groups that no earlier plan held."""
        return tuple(group for group in self.groups if not group.carried)


class _Progress(BaseModel):
    """The judgements of the shortlists done so far in a run that is not finished."""

    repo: str
    judged: tuple[Judged, ...] = ()


def group_id(anchor: int, members: Iterable[int]) -> str:
    """The id of a group: its anchor and a hash of its members, so that a change of members is a
    new group."""
    joined = ",".join(str(number) for number in sorted(members))
    return f"g{anchor}-{hashlib.sha256(joined.encode()).hexdigest()[:_ID_HEX]}"


def plan_path(directory: Path, day: date) -> Path:
    """The plan of `day` in the data directory `directory`."""
    return directory / CONST_ROADMAP_CONSOLIDATE_DIR / f"{day.isoformat()}.json"


def _progress_path(directory: Path, day: date) -> Path:
    return directory / CONST_ROADMAP_CONSOLIDATE_DIR / f"{day.isoformat()}.progress.json"


def read_plan(path: Path) -> Plan:
    """The plan in `path`. A file that is no plan raises `pydantic.ValidationError`."""
    return Plan.model_validate_json(path.read_text(encoding="utf-8"))


def last_plan(directory: Path, repo: str) -> Plan | None:
    """The newest plan of `repo` that the data directory holds, or None. A file that can't be
    read is logged and skipped."""
    folder = directory / CONST_ROADMAP_CONSOLIDATE_DIR
    for path in sorted(folder.glob(_PLAN_FILE_PATTERN), reverse=True):
        try:
            plan = read_plan(path)
        except (OSError, ValidationError) as exc:
            logger.warning("The plan %s can't be read, so it is skipped: %s", path, exc)
            continue
        if plan.repo == repo:
            return plan
    return None


def _progress(directory: Path, day: date, repo: str) -> tuple[Judged, ...]:
    path = _progress_path(directory, day)
    if not path.is_file():
        return ()
    try:
        held = _Progress.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as exc:
        logger.warning("The progress file %s can't be read, so it is skipped: %s", path, exc)
        return ()
    return held.judged if held.repo == repo else ()


def _write(path: Path, model: BaseModel) -> None:
    write_json_file(path, model.model_dump(mode="json"), atomic=True)


# ── The judgements of `valkey-roadmap` ──


def judged_key(repo_ref: RepoRef, digest: str) -> str:
    """The `valkey-roadmap` key of the judgement of the case `digest`."""
    return repo_ref.valkey_key("brain-judged", digest)


def held_judged(tier: Any, repo_ref: RepoRef, digest: str) -> Judged | None:
    """The judgement of the case `digest` that `tier` holds, or None.

    No tier, a miss, a value of another shape and a store that does not answer all give None, so
    the case is judged as before (ADR 0071 item 4).
    """
    read = getattr(tier, "get", None)
    if not callable(read):
        return None
    try:
        raw = read(judged_key(repo_ref, digest))
    except ValkeyError as exc:
        logger.warning("The judgement of %s is not read, so the case is judged: %s", digest, exc)
        return None
    if raw is None:
        return None
    try:
        return Judged.model_validate_json(raw)
    except ValidationError as exc:
        logger.warning("The judgement of %s has another shape: %s", digest, exc)
        return None


def keep_judged(tier: Any, repo_ref: RepoRef, judged: Judged) -> bool:
    """Keep `judged` under the digest of its case for `CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS`.

    ADR 0047 rule 5 gives each key of `valkey-roadmap` a TTL. The 45 days cover the 10-day window
    of #4624 with margin, and a changed case is a new digest.
    """
    write = getattr(tier, "set", None)
    if not callable(write):
        return False
    try:
        return bool(
            write(
                judged_key(repo_ref, judged.digest),
                judged.model_dump_json(),
                ex=CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS,
            )
        )
    except ValkeyError as exc:
        logger.warning("The judgement of %s can't be kept: %s", judged.digest, exc)
        return False


def edges_for(target: str, ref: str | None = None) -> Edges:
    """The edges of a run over the checkout in the current folder: the gateway judge, the gateway
    embedder and the files of `ref` of `target`."""
    from devops_cli.roadmap.consolidate_judge import build_consolidate_models

    judge, embedder = build_consolidate_models()
    return Edges(judge=judge, embed=embedder.embed, source=GitSource(Path.cwd(), target, ref))


# ── The board ──


@dataclass(frozen=True)
class _Board:
    """What the rules read of the repository: the issues, the started items, and the issues with
    a milestone, which a person set."""

    issues: dict[int, IssueRecord]
    started: frozenset[int]
    planned: frozenset[int]


def _was_reopened(store: RoadmapStore, board: _Board, member: int, anchor: int) -> bool:
    """Whether someone reopened `member` after a close as a duplicate of `anchor`. A close as a
    duplicate that names no issue counts for every anchor. Only an issue that GitHub marks as
    reopened reads its timeline."""
    if board.issues[member].state_reason != CONST_GH_ISSUE_STATE_REASON_REOPENED:
        return False
    closed = False
    for closure in store.closures(member):
        if closure.kind is ChangeKind.CLOSED:
            closed = closure.reason == CloseReason.DUPLICATE.value and closure.duplicate_of in (
                None,
                anchor,
            )
        elif closure.kind is ChangeKind.REOPENED and closed:
            return True
    return False


def _tool_evidence(member: Member) -> tuple[str, ...]:
    return tuple(f"{e.signal.value}: {e.detail}" for e in member.evidence)


def _linked(member: Member) -> bool:
    return any(e.signal is Signal.LINK for e in member.evidence)


def _item(issue: IssueRecord) -> CaseItem:
    text = text_of_a_person(issue.body)[:DEFAULT_ROADMAP_CONSOLIDATE_TEXT_CHARS]
    return CaseItem(number=issue.number, title=issue.title, text=text)


def _case(shortlist: Shortlist, kept: Sequence[Member], board: _Board) -> ShortlistCase:
    members = tuple(
        CaseMember(
            **_item(board.issues[m.number]).model_dump(),
            evidence=_tool_evidence(m),
            protected=m.number in board.planned,
        )
        for m in kept
    )
    return ShortlistCase(
        anchor=_item(board.issues[shortlist.anchor]),
        members=members,
        anchor_started=shortlist.anchor in board.started,
    )


# ── The rules ──


def _citation_holds(citation: Citation, board: _Board, source: Source) -> bool:
    if citation.issue is not None:
        return citation.issue in board.issues
    path = citation.path or ""
    if path.startswith("/") or ".." in path.split("/"):
        return False
    text = source.read(path)
    return text is not None and 1 <= (citation.line or 0) <= len(text.splitlines())


def _action(verdict: MemberVerdict, shape: Shape, *, link_only: bool, protected: bool) -> Action:
    """The action of a member after the rules: a link when the group is link-only, when the shape
    does not allow the action, or when the item has a milestone."""
    if link_only or verdict.action not in _ALLOWED[shape] or protected:
        return Action.LINK
    return verdict.action


def _settle(
    shortlist: Shortlist,
    kept: Sequence[Member],
    judgement: Judgement,
    board: _Board,
    source: Source,
) -> Group | None:
    """The group that the rules leave of `judgement`, or None. `kept` are the members of the
    shortlist that the judge saw."""
    anchor = judgement.anchor
    allowed = {shortlist.anchor, *(m.number for m in kept)}
    if judgement.verdict is Refutation.DROPPED or anchor not in allowed:
        return None
    tools = {m.number: _tool_evidence(m) for m in kept}
    link_only = (
        judgement.verdict is Refutation.WEAKENED
        or judgement.shape is Shape.LINK_ONLY
        or anchor in board.started
    )
    members: dict[int, GroupMember] = {}
    rejected: list[str] = []
    for verdict in judgement.members:
        number = verdict.number
        if number == anchor or number not in allowed or number in members:
            continue
        if number in board.started:
            continue
        cited: list[str] = []
        for citation in verdict.citations:
            if _citation_holds(citation, board, source):
                cited.append(citation.text)
            else:
                rejected.append(
                    MESSAGES.roadmap.consolidate_rejected.format(text=citation.text, member=number)
                )
        action = _action(
            verdict, judgement.shape, link_only=link_only, protected=number in board.planned
        )
        members[number] = GroupMember(
            number=number,
            action=action,
            reason=verdict.reason,
            evidence=(*tools.get(number, ()), *cited),
        )
    if not members:
        return None
    shaped = (
        judgement.shape
        if any(m.action is not Action.LINK for m in members.values())
        else Shape.LINK_ONLY
    )
    return Group(
        id=group_id(anchor, members),
        anchor=anchor,
        shape=shaped,
        theme=judgement.theme,
        root_cause=judgement.root_cause,
        members=tuple(members[n] for n in sorted(members)),
        consistency_gained=judgement.consistency_gained,
        risks=judgement.risks,
        confidence=judgement.confidence,
        verdict=judgement.verdict,
        reasons=judgement.reasons,
        rejected=tuple(rejected),
    )


def _all_linked(shortlist: Shortlist, group: Group) -> bool:
    """Whether every member of `group` links to the anchor already, by the evidence of tools."""
    if group.anchor != shortlist.anchor:
        return False
    linked = {m.number for m in shortlist.members if _linked(m)}
    return all(member.number in linked for member in group.members)


# ── The run ──


def _order(lists: Sequence[Shortlist]) -> list[Shortlist]:
    """The shortlists with the strongest evidence first, so a limit keeps the likeliest groups."""
    return sorted(
        lists, key=lambda s: (tuple(-w for w in max(m.weight for m in s.members)), s.anchor)
    )


def _declined(record: str | None) -> frozenset[str]:
    return frozenset(part for part in (record or "").split(",") if part)


def _pending(
    groups: Sequence[Group], earlier: Plan | None, board: _Board
) -> tuple[PendingClose, ...]:
    """The closes that wait for an anchor: those of the groups, and those of the earlier plan whose
    anchor is open and whose member is open."""
    found: dict[tuple[int, int], PendingClose] = {}
    for group in groups:
        for member in group.members:
            if member.action is Action.CLOSE_WHEN_ANCHOR_MERGES:
                found[member.number, group.anchor] = PendingClose(
                    member=member.number, anchor=group.anchor, group=group.id
                )
    for held in earlier.pending_closes if earlier is not None else ():
        anchor_issue = board.issues.get(held.anchor)
        member_issue = board.issues.get(held.member)
        if (
            anchor_issue is not None
            and member_issue is not None
            and anchor_issue.state is GitHubState.OPEN
            and member_issue.state is GitHubState.OPEN
        ):
            found.setdefault((held.member, held.anchor), held)
    return tuple(found[key] for key in sorted(found))


@dataclass
class _ConsolidateContext:
    store: RoadmapStore
    edges: Edges
    repo: str
    repo_ref: RepoRef
    directory: Path
    today: date
    board: _Board
    items: dict[int, Any]
    earlier: Plan | None
    previous: set[str]
    remembered: dict[str, Judged]
    texts: Any
    cap: int
    deadline: float
    clock: Callable[[], float]
    tier: Any = None
    cap_usd: float | None = None
    call_cost_usd: float = DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD


@dataclass
class _ConsolidateState:
    calls: int = 0
    unjudged: int = 0
    spent_usd: float = 0.0
    spend_exceeded: bool = False
    budget_exceeded: bool = False
    used: dict[str, Judged] = field(default_factory=dict)
    groups: list[Group] = field(default_factory=list)
    failures: list[Failure] = field(default_factory=list)
    left_out: list[LeftOut] = field(default_factory=list)


def _filter_kept_members(
    store: RoadmapStore,
    board: _Board,
    shortlist: Shortlist,
) -> list[Member]:
    """Return shortlist members that are not started and not reopened."""
    return [
        m
        for m in shortlist.members
        if m.number not in board.started
        and not _was_reopened(store, board, m.number, shortlist.anchor)
    ]


def _call_judge(
    judge: Any,
    case: ShortlistCase,
    anchor: int,
    deadline: float,
    clock: Callable[[], float],
) -> tuple[Judgement | None, Failure | None, bool]:
    """Call the judge for a shortlist case, returning (judgement, failure, is_timeout)."""
    try:
        try:
            judgement = judge.judge(case, deadline=deadline, clock=clock)
        except TypeError:
            judgement = judge.judge(case)
        return judgement, None, judgement is None
    except StructuredOutputValidationError as exc:
        failure = Failure(
            anchor=anchor,
            step=StepName.JUDGE,
            failure_class=failure_class_of(exc),
            error=str(exc)[:300],
        )
        return None, failure, False
    except TimeoutError, httpx2.TimeoutException:
        return None, None, True


def _judge_shortlist(
    edges: Edges,
    case: ShortlistCase,
    anchor: int,
    deadline: float,
    clock: Callable[[], float],
) -> tuple[Judged | None, Failure | None, bool]:
    """Execute judgement for an unremembered case."""
    judgement, failure, is_timeout = _call_judge(edges.judge, case, anchor, deadline, clock)
    if failure is not None:
        return None, failure, False
    if is_timeout:
        near_deadline = clock() >= deadline or (
            deadline - clock() <= CONST_ROADMAP_CONSOLIDATE_MARGIN_SECONDS
        )
        return None, None, near_deadline
    if judgement is None:
        return None, None, False
    return Judged(digest=case.digest, judgement=judgement), None, False


def _obtain_judged(
    shortlist: Shortlist,
    case: ShortlistCase,
    state: _ConsolidateState,
    ctx: _ConsolidateContext,
) -> Judged | None:
    """Return the judged case, or None if skipped/budget exceeded/failed."""
    found = ctx.remembered.get(case.digest)
    if found is not None:
        return found
    held = held_judged(ctx.tier, ctx.repo_ref, case.digest)
    if held is not None:
        ctx.remembered[case.digest] = held
        return held
    if ctx.clock() >= ctx.deadline:
        state.budget_exceeded = True
        state.unjudged += 1
        return None
    if state.calls >= ctx.cap:
        state.unjudged += 1
        return None
    if ctx.cap_usd is not None and state.spent_usd + ctx.call_cost_usd > ctx.cap_usd:
        state.spend_exceeded = True
        state.unjudged += 1
        return None
    state.calls += 1
    state.spent_usd += ctx.call_cost_usd
    found, failure, budget_exhausted = _judge_shortlist(
        ctx.edges, case, shortlist.anchor, ctx.deadline, ctx.clock
    )
    if failure is not None:
        state.failures.append(failure)
        return None
    if found is None:
        if budget_exhausted:
            state.budget_exceeded = True
        state.unjudged += 1
        return None
    ctx.remembered[case.digest] = found
    keep_judged(ctx.tier, ctx.repo_ref, found)
    _write(
        _progress_path(ctx.directory, ctx.today),
        _Progress(repo=ctx.repo, judged=tuple(ctx.remembered.values())),
    )
    return found


def _settle_group(
    shortlist: Shortlist,
    kept: list[Member],
    found: Judged,
    board: _Board,
    edges: Edges,
    items: dict[int, Any],
    texts: Any,
    previous: set[str],
) -> tuple[Group | None, LeftOut | None]:
    """Settle the judged shortlist into a group or a left_out entry."""
    group = _settle(shortlist, kept, found.judgement, board, edges.source)
    if group is None:
        dropped = found.judgement.verdict is Refutation.DROPPED
        reason = texts.consolidate_left_refuted if dropped else texts.consolidate_left_rules
        return None, LeftOut(anchor=shortlist.anchor, reason=reason)
    declined = _declined(items[group.anchor].job_record.get(ConsolidateRecordKey.DECLINED))
    if _all_linked(shortlist, group) or group.id in declined:
        reason = (
            texts.consolidate_left_declined
            if group.id in declined
            else texts.consolidate_left_linked
        )
        return None, LeftOut(anchor=group.anchor, group=group.id, reason=reason)
    return group.model_copy(update={"carried": group.id in previous}), None


def _process_shortlist(
    shortlist: Shortlist,
    state: _ConsolidateState,
    ctx: _ConsolidateContext,
) -> None:
    kept = _filter_kept_members(ctx.store, ctx.board, shortlist)
    if not kept:
        return
    if all(_linked(m) for m in kept):
        state.left_out.append(
            LeftOut(anchor=shortlist.anchor, reason=ctx.texts.consolidate_left_linked)
        )
        return

    case = _case(shortlist, kept, ctx.board)
    found = _obtain_judged(shortlist, case, state, ctx)
    if found is None:
        return

    state.used[case.digest] = found
    group, left = _settle_group(
        shortlist, kept, found, ctx.board, ctx.edges, ctx.items, ctx.texts, ctx.previous
    )
    if left is not None:
        state.left_out.append(left)
    elif group is not None:
        state.groups.append(group)


def run_consolidate(
    store: RoadmapStore,
    edges: Edges,
    *,
    repo: str,
    directory: Path,
    today: date,
    limit: int | None = None,
    budget: float | None = None,
    clock: Callable[[], float] | None = None,
    tier: Any = None,
    cap_usd: float | None = None,
    call_cost_usd: float = DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD,
) -> Plan:
    """Judge the shortlists of the open items and write the plan. It writes no GitHub change.

    At most `limit` shortlists (`DEFAULT_ROADMAP_CONSOLIDATE_JUDGED` by default) go to the judge;
    one whose case was judged before costs no call and does not count. The run budget stops new
    judgements when it ends, counts remaining shortlists unjudged and writes the plan (#4856). The
    progress file holds each judgement as soon as it is made; the plan file is written when the run
    ends. A judge that raises `ModelGatewayUnreachableError` ends the run with no plan.

    `tier` is `valkey-roadmap`: the judgement of each case is read there before a model call and
    kept there with a TTL, so a pod that lost its files judges no case twice (#6596). A run with no
    tier keeps the behaviour of the local files only. `cap_usd` stops the judge before the next call
    would pass the ceiling of the run.
    """
    actual_clock = clock or time.monotonic
    actual_budget = budget if budget is not None else CONST_ROADMAP_CONSOLIDATE_RUN_BUDGET_SECONDS
    cap = DEFAULT_ROADMAP_CONSOLIDATE_JUDGED if limit is None else limit
    lists = consolidation_groups(store, edges.embed)
    items = {item.number: item for item in store.open_items()}
    issues = {issue.number: issue for issue in store.issues()}
    board = _Board(
        issues=issues,
        started=frozenset(n for n, item in items.items() if item.status in _STARTED),
        planned=frozenset(n for n, issue in issues.items() if issue.milestone),
    )
    earlier = last_plan(directory, repo)
    remembered = {
        judged.digest: judged
        for judged in (*(earlier.judged if earlier else ()), *_progress(directory, today, repo))
    }
    previous = {group.id for group in earlier.groups} if earlier else set()

    ctx = _ConsolidateContext(
        store=store,
        edges=edges,
        repo=repo,
        repo_ref=RepoRef(repo),
        directory=directory,
        today=today,
        board=board,
        items=items,
        earlier=earlier,
        previous=previous,
        remembered=remembered,
        texts=MESSAGES.roadmap,
        cap=cap,
        deadline=actual_clock() + actual_budget,
        clock=actual_clock,
        tier=tier,
        cap_usd=cap_usd,
        call_cost_usd=call_cost_usd,
    )
    state = _ConsolidateState()

    for shortlist in _order(lists):
        _process_shortlist(shortlist, state, ctx)

    plan = Plan(
        repo=repo,
        day=today,
        sha=edges.source.sha,
        groups=tuple(state.groups),
        pending_closes=_pending(state.groups, earlier, board),
        failures=tuple(state.failures),
        left_out=tuple(state.left_out),
        judged=tuple(state.used.values()),
        unjudged=state.unjudged,
        spent_usd=state.spent_usd,
        spend_exceeded=state.spend_exceeded,
        budget_exceeded=state.budget_exceeded,
    )
    _write(plan_path(directory, today), plan)
    _progress_path(directory, today).unlink(missing_ok=True)
    return plan


# ── Decline ──


@dataclass(frozen=True)
class Decline:
    """A decline: the group, its anchor, and whether the job record was written."""

    group: str
    anchor: int
    written: bool


def decline_group(
    store: RoadmapStore, group: str, *, repo: str, directory: Path, confirm: bool
) -> Decline:
    """Record that a person declined `group` of the last plan, in the job record of its anchor.
    With no `confirm` it writes nothing. This is the only write of the job."""
    plan = last_plan(directory, repo)
    found = next((g for g in plan.groups if g.id == group), None) if plan else None
    if found is None:
        raise InvalidInputError(
            MESSAGES.roadmap.consolidate_decline_unknown.format(group=group), field="decline"
        )
    item = store.item(found.anchor)
    if item is None:
        raise InvalidInputError(
            MESSAGES.roadmap.consolidate_decline_no_item.format(anchor=found.anchor),
            field="decline",
        )
    if confirm:
        held = _declined(item.job_record.get(ConsolidateRecordKey.DECLINED))
        store.set_marks(item, {ConsolidateRecordKey.DECLINED: ",".join(sorted({*held, group}))})
    return Decline(group=group, anchor=found.anchor, written=confirm)


# ── Dry run and output ──


def dry_run_consolidate(
    repo: str, *, today: date, limit: int | None = None, decline: str | None = None
) -> Plan:
    """The plan a dry run returns, having made no request."""
    from devops_cli.roadmap.request_plan import consolidate_requests

    reads, writes = consolidate_requests(repo, limit=limit, decline=decline)
    return Plan(repo=repo, day=today, dry_run=True, requests=reads, write_requests=writes)


def render_plan(plan: Plan) -> str:
    """The summary of a plan: each group with its members and actions, the pending closes, the
    failures, and the counts."""
    texts = MESSAGES.roadmap
    lines = [texts.consolidate_title.format(repo=plan.repo, day=plan.day.isoformat())]
    if not plan.groups:
        lines.append(texts.consolidate_none)
    for group in plan.groups:
        lines.append(
            texts.consolidate_group.format(
                id=group.id,
                shape=group.shape.value,
                anchor=group.anchor,
                verdict=group.verdict.value,
                confidence=group.confidence,
                theme=group.theme,
                status=texts.consolidate_carried if group.carried else texts.consolidate_new,
            )
        )
        lines.append(texts.consolidate_cause.format(cause=group.root_cause))
        lines += [
            texts.consolidate_member.format(number=m.number, action=m.action.value, reason=m.reason)
            for m in group.members
        ]
        lines += [texts.consolidate_rejection.format(text=text) for text in group.rejected]
    if plan.pending_closes:
        lines.append(texts.consolidate_pending_heading)
        lines += [
            texts.consolidate_pending.format(member=p.member, anchor=p.anchor)
            for p in plan.pending_closes
        ]
    if plan.left_out:
        lines.append(texts.consolidate_left_heading)
        lines += [
            texts.consolidate_left.format(
                anchor=o.anchor, group=f" {o.group}" if o.group else "", reason=o.reason
            )
            for o in plan.left_out
        ]
    if plan.failures:
        lines.append(texts.consolidate_failures_heading)
        lines += [
            texts.consolidate_failure.format(
                anchor=f.anchor, step=f.step.value, klass=f.failure_class.value, error=f.error
            )
            for f in plan.failures
        ]
    lines.append(
        texts.consolidate_counts.format(
            groups=len(plan.groups), new=len(plan.new_groups), unjudged=plan.unjudged
        )
    )
    return "\n".join(lines)


def check_consolidate_timeout_chain(
    request_timeout: float, run_budget: float, tool_limit: float
) -> None:
    """Verify that request timeout is below run budget, and run budget is below tool limit (#4856)."""
    if request_timeout >= run_budget:
        raise AssertionError(
            f"request timeout ({request_timeout}s) is not below run budget ({run_budget}s)"
        )
    if run_budget >= tool_limit:
        raise AssertionError(f"run budget ({run_budget}s) is not below tool limit ({tool_limit}s)")


__all__ = [
    "Decline",
    "Edges",
    "Failure",
    "GitSource",
    "Group",
    "GroupMember",
    "Judged",
    "LeftOut",
    "PendingClose",
    "Plan",
    "Source",
    "check_consolidate_timeout_chain",
    "decline_group",
    "dry_run_consolidate",
    "edges_for",
    "group_id",
    "held_judged",
    "judged_key",
    "keep_judged",
    "last_plan",
    "plan_path",
    "read_plan",
    "render_plan",
    "run_consolidate",
]
