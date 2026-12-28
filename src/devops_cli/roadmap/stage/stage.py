"""`devops roadmap stage`: a Ready item becomes Staged (#2654).

The job turns each item that a label filter names into a branch `<type>/<issue>-<slug>` at the
fetched default branch, with the OpenSpec change `openspec/changes/<issue>-<slug>/` written from
the refined body, one commit by the identity of the session, and a draft pull request whose title
is `docs(spec): plan #<issue> <summary>` (a plan is no fix: #2714) and whose body starts with
`Plans #<issue>`. The job never changes the item's Status. The staged
branch and the draft are the record. The job does not mark the draft ready: the row `watch`
of the Service does, when the checks of the draft have passed.

**Selection.** `--filter family=value` is repeatable over the label families `status`,
`priority`, `type`, `value` and `effort`. The values of one family are alternatives, and the
families all apply. With no `--filter` the job takes the filter of the setting
`roadmap.stage.filter`, by default every Ready item. It leaves out an item
that is not Ready, whatever the filter says: a `status` filter can only narrow the Ready items.
It also leaves out an item that an agent or a person claimed with an `owner/*` label (#2910), every item of a repository whose default branch holds no `openspec/config.yaml` (`uses_openspec`, #4629), an item with the label `needs-split`, a tracker (sub-issues or the label `type/epic`), an item whose author has no write access
(the model reads the body), an item whose "Dependencies" section names an open issue, a held item
(`worktree_add.issue_holder`, which also counts a stray local branch of the new name with a commit
that `origin` lacks; a draft plan that fails a check is repaired by `fix-checks`), an item whose plan a person rejected until its text or a file that the reason names changes (`stage_rejected`, #3503), an item whose plan is already on the default branch or whose
change is archived there (`planned.read_planned_changes`, one read of the tree for the round), an
item whose title gives no branch name or whose summary is over `SUMMARY_MAX_CHARS` units (#3369), an item whose text looks like a secret, an item whose last plan or write failed less than
the wait of its failure class ago (`RETRY_AFTER`; its record holds `stage.failed_at`,
`stage.failed_error`, `stage.failed_step` and `stage.failed_class`, #3493, #4056), and an item whose
record holds `stage.needs_split` made with the file cap of now (`stage.file_cap`): a stop under
another measure does not count. A run takes at most `--limit`
items, highest priority first. A stage Job (`--job-item`) takes the one item it names when that
item is open and Ready, and keeps every rule of the round.

**Refused plans.** The job counts the `plan_defect` and `plan_unreadable` failures of an item on the same body
(`stage.plan_defects`, #4491, #5214). The failure that reaches `roadmap.stage.plan_defect_limit` (#5440)
returns the item to New with one comment that lists the problems of the last plan, so the model
lane goes to the other Ready items. A body edit starts a new count, and a failure of another
class leaves the count as it is.

**Plan.** The stage Job plans one item in three phases (`stage_job_phases`): `prepare` reads the
round and the item, `agent` runs the coding agent in a work folder, and `publish` checks the
patch of the agent and writes the plan with `StageWriter`. This module holds the reads of the
round (`read_stage_round`, `select_stageable`), the types of a plan (`StagedChange`, `StagePlan`)
and the writes (`StageWriter`, `write_each`). It makes no model call. A model call that fails
ends its item; rejected credentials stop the run.

**Rejected plans.** Before it selects, the job reads the plan pull request of each staged New or
Ready item (`stage_rejected.closed_plans`). One that closed with no merge is a rejected plan. The
write deletes the staged branch when only the session identity wrote to it, posts the reason on the
issue, and records `stage.rejected`. It returns the item to New, unless the same run stages the item
again (`_reject_plan`).

**Why.** `--why` adds to the plan the open items that the filter does not name, under their own
heading, each with the family it misses (`StageFilter.mismatch`). They are not "left out": no rule
of the job judged them. `devops roadmap explain` gives the reason of one issue (#2911).
"""

from __future__ import annotations

import logging
import shutil
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from functools import cache, cached_property, partial
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal, NamedTuple, Protocol

if TYPE_CHECKING:
    from devops_cli.roadmap.attempt_evaluation import RunFacts

from devops_cli.ai.client.models import (
    AIClientError,
    StructuredOutputValidationError,
)
from devops_cli.ai.client.structured import StructuredReply
from devops_cli.config.commands import BIN_OPENSPEC
from devops_cli.config.constants import (
    CONST_CI_WORKFLOW_FILE,
    CONST_GIT_MAIN_BRANCH,
    CONST_OPENSPEC_CONFIG_PATH,
    CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS,
    CONST_ROADMAP_PLANNED_LIMIT_PRIORITIES,
    CONST_ROADMAP_PRIORITY_VALUES,
    CONST_ROADMAP_STAGE_COMMENT_MARKER,
    CONST_ROADMAP_STAGE_REFUSED_PROBLEM_MAX_CHARS,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.config.defaults import DEFAULT_CI_JOB_TIME_RUNS
from devops_cli.config.settings import load_settings
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import (
    DevOpsCLIError,
    GitHubNotAnIssueError,
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnauthenticatedError,
    GitOperationError,
    RoadmapStageDegenerateError,
    RoadmapStageError,
    ServiceStoppingError,
    SharedStateUnavailableError,
    ToolExecutionError,
)
from devops_cli.git.branch_form import branch_name, issue_of_branch
from devops_cli.git.worktree_add import (
    issue_holder,
    read_remote_heads,
    remote_branches,
    remote_tips,
)
from devops_cli.github.client import CreatedPull
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.openspec.project import uses_openspec
from devops_cli.openspec.tool import OpenSpecTool, isolated_openspec
from devops_cli.roadmap.agent_run import body_error_text
from devops_cli.roadmap.body_hash import body_hashes, hash_text, without_alternatives
from devops_cli.roadmap.claim import claimed_by
from devops_cli.roadmap.clone_git import branch_authors, default_branch, git
from devops_cli.roadmap.commit_title import commit_summary, commit_type, unlisted_type_reason
from devops_cli.roadmap.dependencies import BlockerReads, open_blockers, open_dependency
from devops_cli.roadmap.failure import (
    FailureClass,
    StepName,
    failure_class_of,
    retry_after,
    violation_summary,
)
from devops_cli.roadmap.implement.record_clear import run_clear_marks
from devops_cli.roadmap.intake.intake_flag import flag_holds
from devops_cli.roadmap.job_result import RoadmapJob, item_effort, log_job_result
from devops_cli.roadmap.plan_read import (
    tree_files,
)
from devops_cli.roadmap.planned import (
    PlannedChanges,
    planned_count,
    planned_limit_priorities,
    read_planned_changes,
)
from devops_cli.roadmap.pull_form import (
    SUMMARY_MAX_CHARS,
    summary_length,
)
from devops_cli.roadmap.pull_labels import add_pull_labels, read_title_labels
from devops_cli.roadmap.refine.refine import (
    DependencyGraph,
    NextStep,
    inspect_checkout,
    recorded_blockers,
    refs_text,
)
from devops_cli.roadmap.refine.refine_investigation import task_window
from devops_cli.roadmap.return_item import apply_return, plan_return
from devops_cli.roadmap.stage.plan_state import event_key, state_text, write_state
from devops_cli.roadmap.stage.stage_change import safe_text
from devops_cli.roadmap.stage.stage_filter import split_filter_entry
from devops_cli.roadmap.stage.stage_left_out import LeftOutKind
from devops_cli.roadmap.stage.stage_pending import PendingStage, orphan_mark
from devops_cli.roadmap.stage.stage_phases import delete_plan_branch, push_plan
from devops_cli.roadmap.stage.stage_rejected import (
    ReadFailure,
    RejectedPlan,
    closed_plans,
    hold_reason,
    recorded_rejection,
    staged_plans,
)
from devops_cli.roadmap.stage.stage_size import (
    SizeBucket,
    item_class_of,
    plan_size,
)
from devops_cli.roadmap.stage.stage_time import (
    check_job_time,
    job_time_failure,
    job_time_premise,
)
from devops_cli.roadmap.step_metrics import observe_step
from devops_cli.roadmap.stores.comment_registry import classify_comment_job
from devops_cli.roadmap.stores.store import (
    STAGE_PLAN_KEYS,
    STAGE_REMOVAL_KEYS,
    CloseReason,
    CommentJob,
    CommentKind,
    CommentTarget,
    GitHubState,
    Item,
    ItemTree,
    JobComment,
    OpenPull,
    RefineRecordKey,
    RoadmapStore,
    StageRecordKey,
    no_item_reason,
)
from devops_cli.roadmap.trust import is_approved, is_trusted
from devops_cli.security.sanitizer import mask_secrets, redact_text
from devops_cli.telemetry.instruments import (
    ROADMAP_STAGE_TOTAL,
    emit,
)

logger = logging.getLogger(__name__)


# The row of the step seconds that this job sends (#4066).
_ROW = "stage"

# ── The filter ────────────────────────────────────────────────────────────────

_NEEDS_SPLIT_LABEL: Final[str] = "needs-split"
# The words of a title's summary that make the slug of the branch.
_SLUG_WORDS: Final[int] = 6


@dataclass(frozen=True)
class StageFilter:
    """The labels an item must hold: for each family, one of the labels of its alternatives."""

    families: Mapping[str, frozenset[str]]

    def _missed(self, item: Item) -> tuple[str, frozenset[str]] | None:
        """The first family, in the order of the filter, of which `item` holds no label."""
        return next(
            (
                (family, wanted)
                for family, wanted in self.families.items()
                if wanted.isdisjoint(item.labels)
            ),
            None,
        )

    def matches(self, item: Item) -> bool:
        """Whether `item` holds a label of every family of the filter."""
        return self._missed(item) is None

    def entries(self) -> tuple[str, ...]:
        """The `family=value` entries of the filter: in the order of its families, with the values
        of one family sorted."""
        return tuple(
            f"{family}={value}"
            for family, labels in self.families.items()
            for value in sorted(label.removeprefix(f"{family}/") for label in labels)
        )

    def mismatch(self, item: Item) -> str | None:
        """The reason the filter does not name `item`: the family it misses, the values the filter
        takes and the value the item has. None when the filter names the item (#2911)."""
        missed = self._missed(item)
        if missed is None:
            return None
        family, wanted = missed
        prefix = f"{family}/"
        have = [label.removeprefix(prefix) for label in item.labels if label.startswith(prefix)]
        return MESSAGES.roadmap.item_left_filter.format(
            family=family,
            wanted=" or ".join(sorted(label.removeprefix(prefix) for label in wanted)),
            have=", ".join(have) or MESSAGES.roadmap.stage_status_none,
        )


def parse_filters(options: Iterable[str], defaults: Sequence[str] | None = None) -> StageFilter:
    """The filter that the `family=value` options give. With none, the `defaults` when the caller
    gives them (the job that implements the items gives its own), else the filter of the setting
    `roadmap.stage.filter`.

    A value is the label's name after the family: `priority=p1-high` is the label
    `priority/p1-high`. A family outside the label families, and an option that is not
    `family=value`, raise `ValidationError`.
    """
    families: dict[str, set[str]] = {}
    wanted = tuple(options) or tuple(
        load_settings().roadmap.stage.filter if defaults is None else defaults
    )
    for option in wanted:
        family, value = split_filter_entry(option)
        families.setdefault(family, set()).add(f"{family}/{value}")
    return StageFilter({family: frozenset(labels) for family, labels in families.items()})


# ── The branch of an item ─────────────────────────────────────────────────────


@dataclass(frozen=True)
class StageTarget:
    """An item to stage with the type and the slug of its branch."""

    item: Item
    type_: str
    slug: str

    @property
    def change(self) -> str:
        """The name of the change folder: `<issue>-<slug>`."""
        return f"{self.item.number}-{self.slug}"

    @property
    def branch(self) -> str:
        """The branch: `<type>/<issue>-<slug>`."""
        return branch_name(self.item.number, self.type_, self.slug)


def _slug_of(title: str) -> str:
    """The slug of `title`'s summary: its first words of ASCII letters and digits, lower case,
    joined by hyphens. It is empty when the summary holds no such word."""
    summary = title.partition(":")[2].lower()
    words = "".join(ch if ch.isascii() and ch.isalnum() else " " for ch in summary).split()
    return "-".join(words[:_SLUG_WORDS])


# ── The selection ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class LeftOut:
    """An issue the job did not stage, and why. `title` is empty for an issue that is no item.
    `kind` names the rule that left the stage item out, as the metric names it (#4521); it is a
    name of `reason`, so two items compare by their text only."""

    number: int
    reason: str
    title: str = ""
    kind: LeftOutKind = field(default=LeftOutKind.OTHER, compare=False)


@dataclass(frozen=True)
class Walk[T]:
    """What a walk over the items that a filter names found: the items taken, the items left out
    with their reasons, and the numbers of the items that pass every rule but come after the
    limit."""

    taken: tuple[T, ...] = ()
    left_out: tuple[LeftOut, ...] = ()
    beyond: tuple[int, ...] = ()


def walk_named[T](
    named: Iterable[Item],
    judge: Callable[[Item], T | str],
    limit: int,
    *,
    probe: int | None = None,
    probes: Collection[int] = (),
) -> Walk[T]:
    """Judge `named`, in order, until `limit` items are taken; both jobs select this way. A judge
    gives the target of an item it takes, or the reason it leaves the item out. After the limit the
    walk judges no item, except the item numbered `probe` (`devops roadmap explain`, #2911) and the
    items numbered in `probes` (the stalled-item throttle check, #10771): each such item is left
    out with its reason, or is `beyond` when it passes every rule."""
    wanted = {*probes, *((probe,) if probe is not None else ())}
    taken: list[T] = []
    left_out: list[LeftOut] = []
    beyond: list[int] = []
    for item in named:
        full = len(taken) >= limit
        if full and item.number not in wanted:
            if not wanted:
                break
            continue
        try:
            verdict = judge(item)
        except GitHubNotAnIssueError as gone:
            gone.require_issue(item.number)
            continue
        if isinstance(verdict, str):
            left_out.append(LeftOut(item.number, verdict, item.title))
        elif full:
            beyond.append(item.number)
        else:
            taken.append(verdict)
    return Walk(tuple(taken), tuple(left_out), tuple(beyond))


def _open_items(store: RoadmapStore) -> list[Item]:
    """The open items, highest priority first."""
    return sorted(store.open_items(), key=priority_order)


def named_items(store: RoadmapStore, filters: StageFilter) -> list[Item]:
    """The open items that `filters` names, highest priority first."""
    return [item for item in _open_items(store) if filters.matches(item)]


@dataclass(frozen=True)
class PlannedQueue:
    """The Planned items that wait for a delivery (#3487): how many there are, and the count at
    which the job plans only a P0 or P1 item."""

    count: int
    limit: int

    @property
    def full(self) -> bool:
        return self.count >= self.limit


def unmatched_items(store: RoadmapStore, filters: StageFilter) -> tuple[LeftOut, ...]:
    """The open items that `filters` does not name, each with the family it misses (`--why`)."""
    return tuple(
        LeftOut(item.number, why, item.title)
        for item in _open_items(store)
        if (why := filters.mismatch(item)) is not None
    )


@dataclass(frozen=True)
class StageSelection:
    """The items one run stages, and those it leaves out with their reasons. `beyond` holds the
    numbers of the items that pass every rule but come after the limit (see `walk_named`).
    `queue` counts the open items that the filter names, before the rules of each item and the
    limit: the queue of the stage row (#5470). The selection of the item of a stage Job has none."""

    selected: tuple[StageTarget, ...] = ()
    left_out: tuple[LeftOut, ...] = ()
    beyond: tuple[int, ...] = ()
    queue: int = 0


class _Judge:
    """Decides, for one item, whether the job may stage it. The checks run from the cheapest to
    the dearest: the labels and the text first, then the issues it depends on, then the git
    holders."""

    def __init__(
        self,
        store: RoadmapStore,
        holder_of: Callable[[int, str], str | None],
        planned: PlannedChanges,
        queue: PlannedQueue,
        now: datetime,
        rejected: Mapping[int, RejectedPlan],
        missing: tuple[str, ...] = (),
        busy: Mapping[int, str] | None = None,
        job: str | None = None,
    ) -> None:
        self._store = store
        self._holder_of = holder_of
        self._planned = planned
        self._queue = queue
        self._now = now
        self._rejected_now = rejected
        self._missing = missing
        self._busy = busy or {}
        self._job = job

    def target(self, item: Item) -> StageTarget:
        """The target of `item`."""
        return _target_of(item)

    def reason(self, item: Item) -> tuple[LeftOutKind, str] | None:
        """The kind and the text of the reason the job leaves `item` out, or None when it may
        stage it."""
        kind = LeftOutKind
        checks: list[tuple[LeftOutKind, Callable[[Item], str | None]]] = [
            (kind.NOT_READY, self._not_ready),
            (kind.CLAIMED, self._claimed),
            (kind.NO_OPENSPEC, self._no_openspec),
            (kind.NEEDS_SPLIT, self._needs_split),
            (kind.TRACKER, self._tracker),
            (kind.TASK, self._task),
            (kind.AUTHOR, self._author),
            (kind.UNJUDGED, self._unjudged),
            (kind.TITLE_TYPE, self._title_type),
            (kind.TITLE_LONG, self._title_long),
            (kind.TITLE_SLUG, self._title_slug),
            (kind.DEPENDENCY, self._dependency),
            (kind.BLOCKED, self._recorded_blocker),
            (kind.PLANNED, self._planned_on_default),
            (kind.REJECTED, self._rejected),
            (kind.RECORDED_SPLIT, self._recorded_split),
            (kind.FAILED_LATELY, self._failed_lately),
            (kind.FLAGGED, self._flagged),
            (kind.HELD, self._held),
            (kind.STAGE_JOB, self._stage_job),
            (kind.REDACTED, self._secret),
            (kind.QUEUE_FULL, self._queue_full),
        ]
        return next(
            ((name, why) for name, check in checks if (why := check(item)) is not None), None
        )

    def _not_ready(self, item: Item) -> str | None:
        if item.status == CONST_ROADMAP_STATUS_READY:
            return None
        texts = MESSAGES.roadmap
        return texts.stage_left_not_ready.format(status=item.status or texts.stage_status_none)

    def _claimed(self, item: Item) -> str | None:
        """An agent or a person holds the item (#2910): the Service takes no claimed item."""
        owner = claimed_by(item)
        return None if owner is None else MESSAGES.roadmap.item_left_claimed.format(owner=owner)

    def _no_openspec(self, _item: Item) -> str | None:
        """The default branch holds no `openspec/config.yaml` (#4629): a plan is an OpenSpec change,
        so the job holds every item until onboarding adds the file."""
        if CONST_OPENSPEC_CONFIG_PATH not in self._missing:
            return None
        return MESSAGES.roadmap.stage_left_no_openspec.format(
            path=CONST_OPENSPEC_CONFIG_PATH, branch=self._planned.default
        )

    def _needs_split(self, item: Item) -> str | None:
        return (
            MESSAGES.roadmap.stage_left_needs_split if _NEEDS_SPLIT_LABEL in item.labels else None
        )

    def _tracker(self, item: Item) -> str | None:
        """A tracker has open sub-issues or the label `type/epic`: its sub-issues deliver it, so no
        plan of its own makes sense (#1985). `Item.is_tracker` holds the one test of it (#3703)."""
        return MESSAGES.roadmap.stage_left_tracker if item.is_tracker else None

    def _task(self, item: Item) -> str | None:
        """A task has the label `type/task`: no code is written for it, so no plan is (#10722)."""
        return MESSAGES.roadmap.stage_left_task if item.is_task else None

    def _author(self, item: Item) -> str | None:
        """An account that the jobs do not trust opened the item (#3502)."""
        texts = MESSAGES.roadmap
        if is_trusted(item):
            return None
        return texts.stage_left_author.format(
            author=item.author_login or texts.refine_author_unknown,
            association=item.author_association or texts.refine_author_unknown,
        )

    def _unjudged(self, item: Item) -> str | None:
        """A bot opened the item and no review of refine approved it (#3502)."""
        return None if is_approved(item) else MESSAGES.roadmap.stage_left_unjudged

    def _title_type(self, item: Item) -> str | None:
        """A title with no type of `CONST_BRANCH_TYPES`: the reason names an unlisted type and what
        makes it right (#4508)."""
        if commit_type(item.title) is not None:
            return None
        return unlisted_type_reason(item.title) or MESSAGES.roadmap.stage_left_title_type

    def _title_long(self, item: Item) -> str | None:
        return long_title_reason(item.title)

    def _title_slug(self, item: Item) -> str | None:
        return None if _slug_of(item.title) else MESSAGES.roadmap.stage_left_title_slug

    @cached_property
    def _items(self) -> list[Item]:
        """Every Item, open and closed, read once for the titles that a body names (#4803)."""
        return self._store.items()

    @cached_property
    def _graph(self) -> DependencyGraph:
        """The dependency graph of the items, built once for the selection, on the first item that
        has an open dependency (#6516)."""
        return DependencyGraph.of(self._items)

    @cached_property
    def _reads(self) -> BlockerReads:
        """The state of each blocker of another `service.repos` repository, read once for the
        selection (#6519)."""
        return BlockerReads()

    def _dependency(self, item: Item) -> str | None:
        """An open issue that the Dependencies section of the body names as a blocker `#N` (#2654,
        #6451), as `owner/name#N` of another `service.repos` repository (#6519), or by its quoted
        title (#4803), from the shared check (#4009)."""
        return open_dependency(
            item, self._store, self._items, graph=lambda: self._graph, reads=self._reads
        )

    def _recorded_blocker(self, item: Item) -> str | None:
        """An open item that the record of a refine round or of the stage job names as the blocker
        of `item` (#3418), also when the record names `owner/name#N` of another `service.repos`
        repository (#6519). A closed blocker holds nothing back, so it is no reason to leave out.
        The rule of the jobs decides the blockers (#6450): a parent tracker is none, and another
        tracker gives its open sub-issues."""
        open_numbers = {it.number for it in self._items if it.state is GitHubState.OPEN}
        tree = ItemTree.of(self._items)
        blockers = open_blockers(
            item,
            recorded_blockers(item, service_repos=self._reads.service_repos),
            lambda n: tree.item(n) if n in open_numbers else None,
            tree,
            reads=self._reads,
        )
        if not blockers:
            return None
        return MESSAGES.roadmap.stage_left_blocked.format(issues=refs_text(blockers))

    def _planned_on_default(self, item: Item) -> str | None:
        """The plan is on the default branch, or its change is archived there (#2714). The folder
        matches by the issue number, so a slug that differs from the title does not matter."""
        texts = MESSAGES.roadmap
        if (folder := self._planned.active.get(item.number)) is not None:
            return texts.stage_left_planned.format(branch=self._planned.default, folder=folder)
        if (folder := self._planned.archived.get(item.number)) is not None:
            return texts.stage_left_archived.format(branch=self._planned.default, folder=folder)
        return None

    def _rejected(self, item: Item) -> str | None:
        """A person closed the plan pull request of the item with no merge, and neither the text
        of the item nor a file that the reason names changed since (#3503). The rejections that
        the same run found count, as the job has not written their record yet."""
        rejected = self._rejected_now.get(item.number) or recorded_rejection(item)
        return None if rejected is None else hold_reason(self._store, item, rejected)

    def _held(self, item: Item) -> str | None:
        """A branch of origin holds the item (`worktree_add.issue_holder`)."""
        return self._holder_of(item.number, _target_of(item).branch)

    def _flagged(self, item: Item) -> str | None:
        """Intake flagged the item as fixed before (#5509): the job leaves it out for the days of
        the hold, counted from the flag. A person who names the item overrules the hold."""
        flag = flag_holds(item, self._now)
        if flag is None:
            return None
        return MESSAGES.roadmap.stage_left_flagged.format(number=flag.number)

    def _stage_job(self, item: Item) -> str | None:
        """A stage Job works on the item (#4559): the list of the Jobs of the Service shows one
        that runs, or the check-out of the item names a Job that is not the Job of this pod. The
        Job list is the lock."""
        held = self._busy.get(item.number) or item.job_record.get(StageRecordKey.JOB)
        if held is None or held == self._job:
            return None
        return MESSAGES.roadmap.stage_left_stage_job.format(job=held)

    def _secret(self, item: Item) -> str | None:
        looks_secret = any(redact_text(text) != text for text in (item.title, item.body))
        return MESSAGES.roadmap.stage_left_secret if looks_secret else None

    def _queue_full(self, item: Item) -> str | None:
        """The queue of Planned items is at its limit (#3487): the job plans only a P0 or P1 item
        (#3692)."""
        if not self._queue.full or item.priority in CONST_ROADMAP_PLANNED_LIMIT_PRIORITIES:
            return None
        return MESSAGES.roadmap.stage_left_planned_limit.format(
            count=self._queue.count,
            limit=self._queue.limit,
            priorities=planned_limit_priorities(),
        )

    def _failed_lately(self, item: Item) -> str | None:
        """The last plan or write of the item failed less than the wait of its failure class ago (#3493). The
        job takes the other items and takes this one again when the delay has passed. A record
        whose time is no time holds the item for no time."""
        if self._job is not None and item.job_record.get(StageRecordKey.JOB) == self._job:
            return None
        recorded = item.job_record.get(StageRecordKey.FAILED_AT)
        if not recorded:
            return None
        try:
            failed_at = datetime.fromisoformat(recorded)
        except ValueError:
            logger.warning("The failure time recorded on #%d is not a time.", item.number)
            return None
        until = failed_at + retry_after(item.job_record.get(StageRecordKey.FAILED_CLASS))
        if until <= self._now:
            return None
        return MESSAGES.roadmap.stage_left_failed_lately.format(
            error=item.job_record.get(StageRecordKey.FAILED_ERROR) or "unknown",
            until=until.astimezone(UTC).strftime("%Y-%m-%d %H:%M"),
        )

    def _recorded_split(self, item: Item) -> str | None:
        detail = item.job_record.get(StageRecordKey.NEEDS_SPLIT)
        cap = item.job_record.get(StageRecordKey.FILE_CAP)
        if not detail or cap != str(CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS):
            return None
        return MESSAGES.roadmap.stage_left_recorded_split.format(detail=detail, number=item.number)


def long_title_reason(title: str) -> str | None:
    """The reason a job leaves out an item whose `title` has a summary over `SUMMARY_MAX_CHARS`
    (#3486), or None. The stage job and the implement job both judge a title with it, before they
    make a model request; `intake` shortens such a title after `devops roadmap step retitle` marks it."""
    length = summary_length(commit_summary(title))
    if length <= SUMMARY_MAX_CHARS:
        return None
    return MESSAGES.roadmap.stage_left_title_long.format(length=length, limit=SUMMARY_MAX_CHARS)


def _target_of(item: Item) -> StageTarget:
    """The target of an item whose title gives a branch name (`_Judge._title`)."""
    return StageTarget(item, commit_type(item.title) or "", _slug_of(item.title))


def priority_order(item: Item) -> tuple[int, int]:
    """The sort key of an item: highest priority first, then the lowest number (#3481)."""
    values = CONST_ROADMAP_PRIORITY_VALUES
    rank = values.index(item.priority) if item.priority in values else len(values)
    return rank, item.number


def _named_item(judge: _Judge, store: RoadmapStore, number: int) -> StageSelection:
    """The selection of one item: the item when it is open and Ready, else why not. A stage Job
    (`--job-item`) keeps every rule of the round (#5483)."""
    texts = MESSAGES.roadmap
    item = store.item(number)
    why: tuple[LeftOutKind, str] | None
    if item is None:
        why = (LeftOutKind.NOT_ITEM, no_item_reason(store.issue(number)))
    elif item.state is not GitHubState.OPEN:
        why = (LeftOutKind.CLOSED, texts.item_left_closed)
    else:
        why = judge.reason(item)
    if item is not None and why is None:
        return StageSelection(selected=(judge.target(item),))
    kind, text = why or (LeftOutKind.OTHER, "")
    return StageSelection(left_out=(LeftOut(number, text, item.title if item else "", kind),))


def select_stageable(
    store: RoadmapStore,
    *,
    filters: StageFilter,
    holder_of: Callable[[int, str], str | None],
    planned: PlannedChanges,
    limit: int,
    planned_limit: int,
    item_number: int | None = None,
    probe: int | None = None,
    probes: Collection[int] = (),
    now: datetime | None = None,
    rejected: Mapping[int, RejectedPlan] | None = None,
    missing: tuple[str, ...] = (),
    busy: Mapping[int, str] | None = None,
    job: str | None = None,
) -> StageSelection:
    """The items to stage, up to `limit`, and those the filter names that the job leaves out.

    `holder_of` tells who holds an issue and its new `branch` (`worktree_add.issue_holder`), or None. `planned` holds
    the change folders of the default branch (#2714). With `item_number` the filter and the limit
    do not apply. `probe` is the issue that `walk_named` judges also after the limit, and `probes`
    are the issues that the walk judges there too (#2911, #10771). With
    `planned_limit` Planned items or more, the job takes only a P0 or P1 item (#3487, #3692). An
    item that failed less than the wait of its failure class before `now` waits (#3493, #4060). An
    item whose plan a person rejected waits for a change of its text or of a file that the reason
    names; `rejected` holds the rejections of this run that the record does not hold yet (#3503).
    `missing` holds the project files that the default branch lacks: with no
    `openspec/config.yaml` the job takes no item (#4629). The item of `item_number` keeps every
    rule of a round, as a stage Job selects it (#5483). `busy` names the stage Job of each item
    that a Job works on, and `job` is the stage Job of this pod: an item that another stage Job
    works on stays out (#4559).
    """
    opened = _open_items(store)
    judge = _Judge(
        store,
        holder_of,
        planned,
        PlannedQueue(planned_count(opened), planned_limit),
        now or datetime.now(UTC),
        rejected or {},
        missing,
        busy,
        job,
    )
    if item_number is not None:
        return _named_item(judge, store, item_number)

    kinds: dict[int, LeftOutKind] = {}

    def verdict(item: Item) -> StageTarget | str:
        why = judge.reason(item)
        if why is None:
            return judge.target(item)
        kinds[item.number], text = why
        return text

    matched = [item for item in opened if filters.matches(item)]
    walked = walk_named(matched, verdict, limit, probe=probe, probes=probes)
    left_out = tuple(replace(left, kind=kinds[left.number]) for left in walked.left_out)
    return StageSelection(walked.taken, left_out, walked.beyond, len(matched))


# ── The plan of one item ──────────────────────────────────────────────────────


@dataclass(frozen=True)
class StagedChange:
    """A change ready to write: the target, the title and the body of its draft pull request, the
    files by path from the repository root, and whether `openspec validate` ran on it."""

    target: StageTarget
    title: str
    body: str
    files: Mapping[str, str]
    validated: bool


@dataclass(frozen=True)
class Blocked:
    """An item whose premise cites a path that an open plan creates (#3418). The job returns it
    to New with `blockers` in its record, and plans no change for it. `paths` are the cited paths
    that those plans create."""

    target: StageTarget
    blockers: tuple[int, ...]
    paths: tuple[str, ...]


@dataclass(frozen=True)
class FalsePremise:
    """An item whose premise is false. `finder` names what found it: the probe of the `body`, which
    says that a class field is absent while the staging commit defines it (#3406), the `plan` of
    the item (#10318), or the `triage`, which recorded its reason (#11696). The job returns the
    item to New with `evidence` in its comment, records the next step, and writes no plan for it."""

    target: StageTarget
    evidence: tuple[str, ...]
    finder: Literal["body", "plan", "triage"] = "body"


@dataclass(frozen=True)
class QuietAlert:
    """An alert issue whose alert is not firing and that a merged fix names (#10319). The job
    closes it as completed with a comment, and plans no change for it. `changes` are the merged
    fixes since the issue was filed that name the alert."""

    target: StageTarget
    alert: str
    changes: tuple[str, ...] = ()


@dataclass(frozen=True)
class StageAttempt:
    """The counts of one item that a round tried (#4845): the plan calls that the attempt made to
    the model, the input and output tokens of the runs, and the seconds of the plan. An attempt
    that starts from a kept plan has no count of plan calls (None): the line leaves `plan_calls`
    out and does not write 0 (#5166). `model_calls` is the count of the model requests of the agent
    run that got a response; an attempt with no such count (None) leaves it out of the line too
    (#8205)."""

    number: int
    plan_calls: int | None = 0
    model_calls: int | None = None
    tokens: int = 0
    seconds: int = 0
    attempt: int | None = None
    effort: str | None = None
    engine: str | None = None
    # The usage that the spend ledger tallied for the agent run, with the names of the result line
    # of refine. An attempt with no tallied request leaves each of them None, and the line then
    # holds none of them (#9645).
    cost_usd_micros: int | None = None
    models: int | None = None
    input_tokens_p50: int | None = None
    input_tokens_max: int | None = None
    model: str | None = None
    route: str | None = None
    open_findings: int | None = field(default=None, compare=False, repr=False)
    phase_seconds: Mapping[str, float] = field(default_factory=dict, compare=False, repr=False)
    facts: RunFacts | None = field(default=None, compare=False, repr=False)

    def counts(self) -> dict[str, int]:
        """The counts of the result line, in its order, with no `plan_calls` or `model_calls` when
        it is None."""
        attempt_entry = (
            {"attempt": self.attempt} if self.attempt is not None and self.attempt > 0 else {}
        )
        plan_calls = {} if self.plan_calls is None else {"plan_calls": self.plan_calls}
        model_calls = {} if self.model_calls is None else {"model_calls": self.model_calls}
        usage = {
            key: value
            for key in ("cost_usd_micros", "models", "input_tokens_p50", "input_tokens_max")
            if (value := getattr(self, key)) is not None
        }
        return {
            **attempt_entry,
            **plan_calls,
            **model_calls,
            "tokens": self.tokens,
            "seconds": self.seconds,
            **usage,
        }

    def names(self) -> dict[str, str]:
        """The `model` and `route` names of the result line, with none that the run did not give."""
        return {
            key: value for key in ("model", "route") if (value := getattr(self, key)) is not None
        }


@dataclass(frozen=True)
class StageFailure:
    """An item the job could not plan or write: the class of the error and why, never the model's
    text. `item` is the item itself, when the job read it, so that the job records the failure in
    the job record of the item (#3493). `failure_class` comes from the type of the error, and
    `step` names the step that failed (#4056). `degenerate` is true for an item whose plan reply was
    a placeholder in every text, which the metric counts apart from a failure (#4204). `problems`
    holds the problem of each reply of the plan that the checks refused, masked and cut as the
    refused-reply file keeps it: the return at the limit of refused plans quotes them (#4491).
    `stopped_by_checks` is true when the checks refused the last reply, so `reason` only repeats
    the last problem."""

    number: int
    title: str
    error: str
    reason: str = ""
    item: Item | None = field(default=None, compare=False, repr=False)
    failure_class: FailureClass = field(kw_only=True)
    step: StepName = field(kw_only=True)
    degenerate: bool = field(default=False, kw_only=True)
    problems: tuple[str, ...] = field(default=(), kw_only=True, compare=False, repr=False)
    stopped_by_checks: bool = field(default=False, kw_only=True, compare=False, repr=False)


@dataclass(frozen=True)
class Removal:
    """The staged branch of a closed item that only the session's identity wrote to: the job
    closes its draft pull request and deletes it, or, when `gone`, only clears the record. With
    `orphan`, the item is open and holds the intent mark of the job and no pull request (#4051):
    the writer finds the draft by its branch. `tip` is the commit that the read judged: the delete
    leases it, so a commit that someone pushed since keeps the branch (#5026). With
    `keep_record`, the item is open and at work: the writer deletes the branch only, and a later
    round can still judge the closed plan when the item goes back to Ready (#11716)."""

    item: Item
    branch: str
    pull: int | None
    gone: bool = False
    orphan: bool = False
    keep_record: bool = False
    tip: str = ""

    @property
    def number(self) -> int:
        """The number of the closed item."""
        return self.item.number


@dataclass(frozen=True)
class Rejection:
    """The plan pull request of an item that a person closed with no merge (#3503): the record to
    write, the comment that holds the reason, and the staged `branch` to delete with the commit
    `branch_sha` that the job judged, or None when the branch is gone or another author wrote to
    it."""

    item: Item
    plan: RejectedPlan
    comment: str
    branch: str | None = None
    branch_sha: str = ""

    @property
    def number(self) -> int:
        """The number of the item."""
        return self.item.number


@dataclass(frozen=True)
class KeptBranch:
    """The staged branch of a closed item that the job keeps, and why."""

    number: int
    branch: str
    reason: str


@dataclass(frozen=True)
class StagePlan:
    """What a run does: the changes ready to write, the items that failed, and the issues left out
    with their reasons. `missing` holds the project
    files that the default branch lacks, which onboarding adds (#4629). `attempts` holds the
    counts of each item that the planner tried (#4845). `queue` is the queue of the selection
    (`StageSelection.queue`, #5470). `resets` holds the items whose body holds a record that was
    written for another issue (`foreign_record`): the writer replaces each such record with one
    write (#7347)."""

    repo: str
    sha: str = ""
    ready: tuple[StagedChange, ...] = ()
    failed: tuple[StageFailure, ...] = ()
    left_out: tuple[LeftOut, ...] = ()
    removals: tuple[Removal, ...] = ()
    kept: tuple[KeptBranch, ...] = ()
    dry_run: bool = False
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()
    planned: PlannedChanges | None = None
    unmatched: tuple[LeftOut, ...] = ()
    blocked: tuple[Blocked, ...] = ()
    premise: tuple[FalsePremise, ...] = ()
    closed: tuple[QuietAlert, ...] = ()
    rejections: tuple[Rejection, ...] = ()
    missing: tuple[str, ...] = ()
    attempts: tuple[StageAttempt, ...] = ()
    queue: int = 0
    resets: tuple[Item, ...] = ()


def _stage_error(message: str, target: StageTarget) -> RoadmapStageError:
    return RoadmapStageError(message, failed_items=[target.item.number])


class StageClient(Protocol):
    """What the stage job needs of `LLMClient`: one structured call."""

    def chat_structured[M: StructuredReply](
        self, system: str, prompt: str, schema: type[M], *, max_retries: int
    ) -> M: ...


@contextmanager
def openspec_tool() -> Iterator[OpenSpecTool | None]:
    """The pinned OpenSpec under its own configuration, or None when `openspec` is not on PATH."""
    if shutil.which(BIN_OPENSPEC) is None:
        yield None
        return
    with isolated_openspec() as tool:
        yield tool


def _time_premise_of(repo: str | None) -> Callable[[StageTarget], FalsePremise | None] | None:
    """The CI job-time premise of an item (#4026): a check before the planner call that returns
    the item to New with the evidence when the item's own limit is below the mean of the job's
    last runs. A read of the job time is a GitHub read, so its error records the `ci_infra`
    failure of the item through `_failure_of`."""
    if repo is None:
        return None

    from devops_cli.exceptions.git import GitHubWorkflowNotFoundError
    from devops_cli.github.session import get_github_session

    def premise_of(target: StageTarget) -> FalsePremise | None:
        premise = job_time_premise(target.item.body)
        if premise is None:
            return None
        try:
            report = check_job_time(
                get_github_session().client,
                repo,
                workflow=CONST_CI_WORKFLOW_FILE,
                branch=CONST_GIT_MAIN_BRANCH,
                job=premise.check,
                wanted=DEFAULT_CI_JOB_TIME_RUNS,
                limit_seconds=premise.limit_seconds,
            )
        except GitHubWorkflowNotFoundError:
            # With no such workflow there are no runs, so the limit cannot be checked (#10496).
            logger.info(
                "%s has no %s: the job-time limit of #%d is not checked",
                repo,
                CONST_CI_WORKFLOW_FILE,
                target.item.number,
            )
            return None
        failure = job_time_failure(premise, report)
        return None if failure is None else FalsePremise(target, (failure,))

    return premise_of


def _failure_of(
    target: StageTarget,
    exc: AIClientError | GitHubOperationError | RoadmapStageError | ToolExecutionError,
    refused: Sequence[str] = (),
    *,
    stopped_by_checks: bool = False,
) -> StageFailure:
    """The failure that `exc` made of the item. A model's error says its class and the count of
    schema violations, never the reply. A failed model call says its error code, its HTTP status
    or timeout and its message, with each quoted part hidden (#4338). `refused` is the problem of
    each reply that the checks refused, which the failure keeps masked and cut, and
    `stopped_by_checks` says that the refusal of the last one is `exc` (#4491)."""
    if isinstance(exc, StructuredOutputValidationError):
        reason = violation_summary(exc)
    elif isinstance(exc, AIClientError):
        reason = _call_reason(exc)
        logger.warning(
            MESSAGES.roadmap.stage_model_call_log,
            target.item.number,
            type(exc).__name__,
            exc.error_code,
            exc.status,
            exc.timed_out,
        )
    else:
        reason = mask_secrets(str(exc))
    problems = tuple(
        mask_secrets(problem)[:CONST_ROADMAP_STAGE_REFUSED_PROBLEM_MAX_CHARS] for problem in refused
    )
    return StageFailure(
        target.item.number,
        target.item.title,
        type(exc).__name__,
        reason,
        target.item,
        failure_class=failure_class_of(exc),
        step=StepName.PLAN,
        degenerate=isinstance(exc, RoadmapStageDegenerateError),
        problems=problems,
        stopped_by_checks=stopped_by_checks,
    )


def _call_reason(exc: AIClientError) -> str:
    """Why a model call failed: the error code with the HTTP status or the timeout, then the
    message of the error. A provider can echo text of the model in its message, so
    `body_error_text` hides each quoted part (#4338)."""
    detail = body_error_text(str(exc))
    return (
        MESSAGES.roadmap.stage_model_call_failed.format(reason=exc.reason, detail=detail)
        if detail
        else exc.reason
    )


# The errors of the plan of one item that fail the item, not the run (`_plan_each`). A refused key
# of the provider (`AICredentialsError`) still stops the run.
ITEM_ERRORS: Final = (AIClientError, GitHubOperationError, RoadmapStageError, ToolExecutionError)


def item_left(exc: Exception, item: Item) -> bool:
    """Whether `exc` says that `item` is no issue of the repository now (#7337): the store raised
    `GitHubNotAnIssueError` for its number, dropped its record and logged it. The job leaves such
    an item out with no failure, no failure class and no failure mark. An error for another
    number is an error of the item."""
    return isinstance(exc, GitHubNotAnIssueError) and exc.number == item.number


def item_failure(
    target: StageTarget,
    exc: AIClientError | GitHubOperationError | RoadmapStageError | ToolExecutionError,
) -> StageFailure:
    """The failure of `target` that `exc`, an error of `ITEM_ERRORS`, makes before any plan call,
    as `_plan_each` makes it of an error of the plan. `prepare` of the stage Job makes the reads of
    the planner, so their errors fail the item there (#6705)."""
    return _failure_of(target, exc)


def job_time_decision(repo: str, target: StageTarget) -> FalsePremise | StageFailure | None:
    """The result that the CI job-time premise of `target` gives before any plan call (#4026): a
    false premise, the failure of its GitHub read, or None when the item goes on to its plan.
    `prepare` of the stage Job reads it, because the agent phase holds no GitHub credential
    (#6705)."""
    premise_of = _time_premise_of(repo)
    if premise_of is None:
        return None
    try:
        return premise_of(target)
    except GitHubOperationError as exc:
        return _failure_of(target, exc)


def _pull_of(item: Item) -> int | None:
    """The number of the draft pull request that the item's record holds, if it is a number."""
    recorded = item.job_record.get(StageRecordKey.PR) or ""
    return int(recorded) if recorded.isdigit() else None


def foreign_commits(source: Path, branch: str) -> int:
    """How many commits `origin/<branch>` holds past the default branch whose author is not the
    identity the clone commits as. A clean merge by a person is not counted (#3392)."""
    own = _git(source, "config", "user.name")
    authors = branch_authors(source, branch, operation=_GIT_OPERATION)
    return sum(1 for author in authors if author != own)


def _reconcile(
    store: RoadmapStore, source: Path, remote_heads: str, only: int | None = None
) -> tuple[tuple[Removal, ...], tuple[KeptBranch, ...]]:
    """Judge the staged branch of each closed item whose record holds one: removed when the
    branch is gone or every commit past the default branch is the clone identity's or a clean
    merge by a person, else kept. With `only`, a stage Job judges that item and no other. A
    recorded branch that does not name the item is no staged branch of it (#7347)."""
    tips = remote_tips(remote_heads)
    pushed = set(tips)
    removals: list[Removal] = []
    kept: list[KeptBranch] = []
    for item in _items_of(store, only):
        branch = item.job_record.get(StageRecordKey.BRANCH)
        if item.state is not GitHubState.CLOSED or not branch:
            continue
        if issue_of_branch(branch) != item.number:
            continue
        pull = _pull_of(item)
        if branch not in pushed:
            removals.append(Removal(item, branch, pull, gone=True))
        elif (foreign := foreign_commits(source, branch)) == 0:
            removals.append(Removal(item, branch, pull, tip=tips[branch]))
        else:
            reason = MESSAGES.roadmap.stage_kept_reason.format(count=foreign)
            kept.append(KeptBranch(item.number, branch, reason))
    return tuple(removals), tuple(kept)


def _orphans(
    store: RoadmapStore,
    source: Path,
    remote_heads: str,
    now: datetime,
    *,
    only: int | None = None,
    job: str | None = None,
) -> tuple[tuple[Removal, ...], tuple[KeptBranch, ...]]:
    """Judge the orphan of each open item that holds the intent mark `stage.pending` and no
    pull request, when the mark is old enough (#4051). The branch is the one the mark names. It is
    removed when it is gone or every commit past the default branch is the clone identity's, else
    kept. A pushed branch with no mark is never judged. With `only`, a stage Job judges that item
    and no other; the mark of an item that the check-out gives to the Job `job` is judged at any
    age, because no other run publishes that item (#5483)."""
    tips = remote_tips(remote_heads)
    pushed = set(tips)
    removals: list[Removal] = []
    kept: list[KeptBranch] = []
    for item in _items_of(store, only):
        mark = orphan_mark(item, now, job=job)
        if (pending := mark) is None:
            continue
        branch = pending.branch
        if branch not in pushed:
            removals.append(Removal(item, branch, None, gone=True, orphan=True))
        elif (foreign := foreign_commits(source, branch)) == 0:
            removals.append(Removal(item, branch, None, orphan=True, tip=tips[branch]))
        else:
            reason = MESSAGES.roadmap.stage_kept_reason.format(count=foreign)
            kept.append(KeptBranch(item.number, branch, reason))
    return tuple(removals), tuple(kept)


def _items_of(store: RoadmapStore, only: int | None) -> list[Item]:
    """Every item of the store, or the item `only` alone when it exists."""
    if only is None:
        return store.items()
    found = store.item(only)
    return [] if found is None else [found]


def _own_orphans(removals: Iterable[Removal], job: str | None) -> list[str]:
    """The branches of the orphans in `removals` whose item the check-out gives to the Job `job`.
    The writer removes them before the plan, so the selection of the same run does not hold the
    item by them (#5483)."""
    return [
        removal.branch
        for removal in removals
        if removal.orphan
        and job is not None
        and removal.item.job_record.get(StageRecordKey.JOB) == job
    ]


class Rejections(NamedTuple):
    """The plans that a person closed with no merge, the staged branches that the job keeps for
    them, and the items whose plan pull request could not be read."""

    found: tuple[Rejection, ...] = ()
    kept: tuple[KeptBranch, ...] = ()
    failures: tuple[ReadFailure, ...] = ()


def _rejections(
    store: RoadmapStore,
    repo: str,
    source: Path,
    heads: str,
    planned: PlannedChanges,
    item_number: int | None,
) -> Rejections:
    """Find the staged plans that a person closed with no merge (#3503). The staged branch goes
    with the rule of a closed item: it is deleted when every commit past the default branch is the
    identity of the session's or a clean merge by a person, and kept when another author wrote to
    it. The job deletes it only while it ends at the commit judged here. The read writes nothing."""
    pushed = set(remote_branches(heads))
    staged = staged_plans(store.items(), planned, item_number)
    read = closed_plans(store, repo, staged, stop=(*STOP_THE_RUN, GitHubRateLimitError))
    tracked_paths: frozenset[str] | None = None
    found: list[Rejection] = []
    kept: list[KeptBranch] = []
    for closed in read.closed:
        if tracked_paths is None:
            tracked_paths = frozenset(
                tree_files(source, f"origin/{planned.default}", operation=_GIT_OPERATION)
            )
        plan, comment = closed.rejection(tracked_paths)
        branch = closed.item.job_record.get(StageRecordKey.BRANCH) or ""
        delete, tip = None, ""
        if branch in pushed:
            if (foreign := foreign_commits(source, branch)) == 0:
                delete, tip = branch, _git(source, "rev-parse", f"origin/{branch}")
            else:
                reason = MESSAGES.roadmap.stage_kept_reason.format(count=foreign)
                kept.append(KeptBranch(closed.item.number, branch, reason))
        found.append(Rejection(closed.item, plan, comment, delete, tip))
    return Rejections(tuple(found), tuple(kept), read.failures)


def _resumable_branches(
    store: RoadmapStore, source: Path, heads: str, job: str | None = None
) -> list[str]:
    """The branches on origin for open Ready items where only the App wrote and this job may resume (#5499)."""
    from devops_cli.git.branch_form import parse_branch

    pushed = set(remote_branches(heads))
    resumable: list[str] = []
    for item in store.items():
        if item.state is not GitHubState.OPEN or item.status != CONST_ROADMAP_STATUS_READY:
            continue
        checkout = item.job_record.get(StageRecordKey.JOB)
        if checkout is not None and checkout != job:
            continue
        if not item.job_record.get(StageRecordKey.PENDING):
            continue
        for branch in pushed:
            parts = parse_branch(branch)
            if parts is not None and parts.issue == item.number:
                if foreign_commits(source, branch) == 0:
                    resumable.append(branch)
    return resumable


def _heads_after(heads: str, deleted_branches: Iterable[str | None]) -> str:
    """The heads of `origin` (`git ls-remote --heads`) without the branches that the writes of the
    run delete: the branches of the rejections and of the own orphans of a stage Job. An item whose
    branch the run deletes is no more held by it, so a run can stage the item at once."""
    deleted = {branch for branch in deleted_branches if branch is not None}
    return "\n".join(
        line for line in heads.splitlines() if not deleted.intersection(remote_branches(line))
    )


class StageRead(NamedTuple):
    """What the stage job reads before it asks the model: the commit of the default branch, the
    heads of `origin`, the plans on the default branch, the selection, and the project files that
    the default branch lacks (#4629)."""

    sha: str
    heads: str
    planned: PlannedChanges
    selection: StageSelection
    missing: tuple[str, ...]


def read_stage_selection(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path,
    filters: StageFilter,
    limit: int,
    planned_limit: int,
    item_number: int | None = None,
    probe: int | None = None,
    probes: Collection[int] = (),
    heads: str | None = None,
    planned: PlannedChanges | None = None,
    now: datetime | None = None,
    rejected: Mapping[int, RejectedPlan] | None = None,
    busy: Mapping[int, str] | None = None,
    job: str | None = None,
) -> StageRead:
    """Select the items to stage in the clone `source`, with no model call and no write to git or
    to GitHub. `prepare` and `devops roadmap explain` read the selection through this one
    function. A caller that read the heads of `origin` or the plans already passes them in, so
    that a command that judges both jobs reads each once. The staged commit is the default branch
    of `origin` after the fetch, not the HEAD of the clone (#3301). A staged commit with no
    `openspec/config.yaml` holds every item, and the read names the file as missing (#4629)."""
    inspect_checkout(source, repo)  # refuses a clone whose origin is not `repo`
    heads = read_remote_heads(source) if heads is None else heads
    planned = read_planned_changes(source, operation=_GIT_OPERATION) if planned is None else planned
    sha = _git(source, "rev-parse", f"origin/{planned.default}")
    openspec = uses_openspec(source, sha, operation=_GIT_OPERATION)
    missing = () if openspec else (CONST_OPENSPEC_CONFIG_PATH,)
    selection = select_stageable(
        store,
        filters=filters,
        holder_of=lambda issue, branch: issue_holder(source, issue, heads, branch),
        planned=planned,
        item_number=item_number,
        limit=limit,
        planned_limit=planned_limit,
        probe=probe,
        probes=probes,
        now=now,
        rejected=rejected,
        missing=missing,
        busy=busy,
        job=job,
    )
    return StageRead(sha, heads, planned, selection, missing)


@dataclass(frozen=True)
class StageRound:
    """What a stage round reads before its first write (#4559): the plan with the cleanup and the
    reasons of the items left out, the plans on the default branch, and the selected targets.
    The stage row of the Service submits a stage Job for each target."""

    plan: StagePlan
    planned: PlannedChanges
    selected: tuple[StageTarget, ...]


def read_stage_round(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path,
    filters: StageFilter,
    limit: int,
    item_number: int | None = None,
    why: bool = False,
    now: datetime | None = None,
    job: str | None = None,
    busy: Mapping[int, str] | None = None,
    cleanup: bool = True,
) -> StageRound:
    """The reads of a stage round, with no model call and no write: the plans that a person
    closed with no merge, the staged branches of closed items, the orphans, the items whose body
    holds a record that was written for another issue, and the selection of up to `limit` items.
    The writer of the round then replaces those records, and removes and rejects what the plan
    holds.

    `item_number`, `job` and `why` are those of the stage Job. `busy` names the stage Job
    of each item that a Job works on, which the selection leaves out. With `cleanup` false, the
    round reads no rejection, no closed item and no orphan: the cleanup row of the Service reads
    them (`steps/cleanup.py`, #5026), and the stage row of the Service plans only. The stage Job
    keeps `cleanup` true for its own item, whose rejection and orphan the Job judges before it
    plans (#5483)."""
    inspect_checkout(source, repo)  # refuses a clone whose origin is not `repo`
    heads = read_remote_heads(source)
    planned = read_planned_changes(source, operation=_GIT_OPERATION)
    rejections = Rejections()
    removals: tuple[Removal, ...] = ()
    kept: tuple[KeptBranch, ...] = ()
    orphans: tuple[Removal, ...] = ()
    orphans_kept: tuple[KeptBranch, ...] = ()
    if cleanup:
        rejections = _rejections(store, repo, source, heads, planned, item_number)
        heads = _heads_after(heads, (found.branch for found in rejections.found))
        removals, kept = _reconcile(store, source, heads, item_number)
        orphans, orphans_kept = _orphans(
            store, source, heads, now or datetime.now(UTC), only=item_number, job=job
        )
    resets = tuple(item for item in _items_of(store, item_number) if item.foreign_record)
    settings = load_settings().roadmap.stage
    with observe_step(repo, _ROW, StepName.SELECT):
        sha, _, planned, selection, missing = read_stage_selection(
            store,
            repo=repo,
            source=source,
            filters=filters,
            limit=limit,
            planned_limit=settings.planned_limit,
            item_number=item_number,
            heads=_heads_after(
                heads,
                (
                    *_own_orphans(orphans, job),
                    *_resumable_branches(store, source, heads, job=job),
                ),
            ),
            planned=planned,
            now=now,
            rejected={found.number: found.plan for found in rejections.found},
            busy=busy,
            job=job,
        )
    unmatched = unmatched_items(store, filters) if why and item_number is None else ()
    plan = StagePlan(
        repo,
        sha,
        left_out=selection.left_out,
        removals=(*removals, *orphans),
        kept=(*kept, *orphans_kept, *rejections.kept),
        planned=planned,
        unmatched=unmatched,
        failed=tuple(write_failure(f.item, f.error) for f in rejections.failures),
        rejections=rejections.found,
        missing=missing,
        queue=selection.queue,
        resets=resets,
    )
    return StageRound(plan, planned, selection.selected)


class CleanupRead(NamedTuple):
    """What the cleanup row reads (#5026): the plan with the removals, the kept branches and the
    rejections, and the orphans that a live unit holds, which the row leaves alone."""

    plan: StagePlan
    live: tuple[Removal, ...]


def read_cleanup_round(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path,
    heads: str,
    planned: PlannedChanges,
    now: datetime,
) -> CleanupRead:
    """The reads of the cleanup row, with no model call and no write: the plans that a person
    closed with no merge, the staged branches of closed items, and the orphans. `heads` and
    `planned` are the reads of the caller. An orphan whose item holds the check-out of a stage Job
    is live: that Job can publish it, so the plan leaves it out (#5026). The stage Job judges its
    own orphan at any age."""
    rejections = _rejections(store, repo, source, heads, planned, None)
    heads = _heads_after(heads, (found.branch for found in rejections.found))
    removals, kept = _reconcile(store, source, heads)
    orphans, orphans_kept = _orphans(store, source, heads, now)
    live = tuple(o for o in orphans if o.item.job_record.get(StageRecordKey.JOB))
    plan = StagePlan(
        repo,
        _git(source, "rev-parse", f"origin/{planned.default}"),
        removals=(*removals, *(o for o in orphans if o not in live)),
        kept=(*kept, *orphans_kept, *rejections.kept),
        planned=planned,
        failed=tuple(write_failure(f.item, f.error) for f in rejections.failures),
        rejections=rejections.found,
    )
    return CleanupRead(plan, live)


# ── The writes ────────────────────────────────────────────────────────────────

_GIT_OPERATION: Final[str] = "roadmap.stage"


@dataclass(frozen=True)
class StageApplied:
    """What a run wrote: the items it staged, and the items whose writes failed."""

    staged: tuple[int, ...] = ()
    failed: tuple[StageFailure, ...] = ()
    removed: tuple[int, ...] = ()
    returned: tuple[int, ...] = ()
    rejected: tuple[int, ...] = ()
    pulls: tuple[tuple[int, int], ...] = ()
    closed: tuple[int, ...] = ()


def _git(cwd: Path, *args: str) -> str:
    """The output of `git <args>` in `cwd` for the stage job."""
    return git(cwd, *args, operation=_GIT_OPERATION)


def _open_pull(repo: str, source: Path, change: StagedChange, sha: str) -> CreatedPull:
    """The draft pull request of the branch that the job pushed at `sha`. When GitHub does not
    make it, the branch goes from `origin`, from the repository that the push went to, so no
    remote branch stays without an open pull request (#6710)."""
    branch = change.target.branch
    try:
        from devops_cli.roadmap.steps.open import OpenRequest, open_or_update

        res = open_or_update(
            OpenRequest(
                repo=repo,
                head=branch,
                base=default_branch(source, operation=_GIT_OPERATION),
                title=change.title,
                body=change.body,
                kind="plan",
                lookup_existing=False,
                reviewers=(RepoRef(repo).owner,),
            )
        )
        return CreatedPull(number=res.number, html_url=res.html_url, labels=res.labels)
    except DevOpsCLIError:
        delete_plan_branch(repo, branch, sha)
        raise


def _label_pull(store: RoadmapStore, pull_number: int, title: str) -> str:
    """Add the labels of `title` to draft pull request `pull_number`. A refused label gives a
    failure note for the comment. Rejected credentials stop the run."""
    try:
        given = read_title_labels(store, title, ref=None)
        add_pull_labels(store, pull_number, given.labels)
    except GitHubUnauthenticatedError:
        raise
    except GitHubOperationError as exc:
        return MESSAGES.roadmap.stage_comment_labels_failed.format(pull=pull_number, error=exc)
    return ""


class PlanPush(Protocol):
    """The push of the plan commit of one item: `push_plan`, or the push of `publish` of the stage
    Job on its phases, which checks the new tree before it pushes (#6705)."""

    def __call__(
        self,
        repo: str,
        *,
        issue: int,
        branch: str,
        files: Mapping[str, str],
        staged: str,
        message: str,
        identity: tuple[str, str],
    ) -> str: ...


def _stage_one(
    store: RoadmapStore,
    repo: str,
    source: Path,
    base: str,
    change: StagedChange,
    now: datetime,
    push: PlanPush = push_plan,
) -> int:
    """Push the plan commit and open the draft of one item, then record them, write the plan-state
    comment of the draft and post the comment of the run (#6197). The plan is written on the
    staged commit `base` (#3301) and goes onto the tip of the default branch as one commit, which
    the phases of `stage_phases` write and push from a new repository (#6704). The Status of the
    item stays as it is. The intent mark `stage.pending` goes first, before the push, so that a later round finds the branch if the record write fails
    or the worker dies (#4051); the record clears it."""
    target = change.target
    store.set_marks(
        target.item,
        {StageRecordKey.PENDING: PendingStage(branch=target.branch, time=now).record},
    )
    number = target.item.number
    sha = push(
        repo,
        issue=number,
        branch=target.branch,
        files=change.files,
        staged=base,
        message=f"{change.title}\n\nPlans #{number}.",
        identity=(_git(source, "config", "user.name"), _git(source, "config", "user.email")),
    )
    pull = _open_pull(repo, source, change, sha)
    store.set_marks(
        target.item,
        {
            StageRecordKey.BRANCH: target.branch,
            StageRecordKey.PR: str(pull.number),
            StageRecordKey.SHA: sha,
            StageRecordKey.TEXT_HASH: body_hashes(target.item.body)[0],
            StageRecordKey.NEEDS_SPLIT: None,
            StageRecordKey.FILE_CAP: None,
            StageRecordKey.FAILED_AT: None,
            StageRecordKey.FAILED_ERROR: None,
            StageRecordKey.FAILED_DETAIL: None,
            StageRecordKey.FAILED_STEP: None,
            StageRecordKey.FAILED_CLASS: None,
            StageRecordKey.PLAN_DEFECTS: None,
            StageRecordKey.PLAN_DEFECTS_BODY: None,
            StageRecordKey.REJECTED: None,
            StageRecordKey.PENDING: None,
            StageRecordKey.SIZE: plan_size(change.files).record,
        },
    )
    label_note = _label_pull(store, pull.number, change.title)
    number = target.item.number
    write_state(store, repo, number, pull.number, state_text(target.branch, pull.number))
    unvalidated = "" if change.validated else MESSAGES.roadmap.stage_comment_not_validated
    store.job_comment(
        CommentTarget.issue(number),
        JobComment(
            job=CommentJob.STAGE,
            key=f"event-{pull.number}",
            kind=CommentKind.EVENT,
            body=MESSAGES.roadmap.stage_comment_event.format(
                marker=CONST_ROADMAP_STAGE_COMMENT_MARKER,
                key=event_key(pull.number),
                pull=pull.number,
                notes=f"{unvalidated}{label_note}",
            ),
        ),
    )
    return pull.number


def write_failure(item: Item, exc: DevOpsCLIError) -> StageFailure:
    """The failure of a write: the error's class and its message, credentials masked."""
    return StageFailure(
        item.number,
        item.title,
        type(exc).__name__,
        mask_secrets(str(exc)),
        item,
        failure_class=failure_class_of(exc),
        step=StepName.APPLY,
    )


def _remove_staged(store: RoadmapStore, repo: str, source: Path, removal: Removal) -> None:
    """Close the draft of a closed item and delete its branch, then clear the keys of the plan of
    the item but its failure ledger (`STAGE_REMOVAL_KEYS`), which keeps the check-out of a stage
    Job, the failure marks, the count toward the split and the free evictions (#4559). A branch
    that is gone needs only the record cleared. The draft is the pull request that the writer
    found with the branch as its head (`StageWriter._remove`, #7347). Under #5499 and #6668, an
    App-only branch of an open Ready orphan is kept with its `stage.pending` mark so the stage
    pipeline can resume on it. The branch of a removal with `keep_record` goes, and the record
    stays (#11716)."""
    kept_orphan = (
        not removal.gone and removal.orphan and removal.item.status == CONST_ROADMAP_STATUS_READY
    )
    if not removal.gone:
        if removal.pull is not None:
            get_github_session().client.close_pull(repo, removal.pull)
        if not kept_orphan:
            _delete_rejected_branch(source, removal.branch, removal.tip)
    if removal.keep_record:
        return
    cleared = (
        tuple(key for key in STAGE_REMOVAL_KEYS if key is not StageRecordKey.PENDING)
        if kept_orphan
        else STAGE_REMOVAL_KEYS
    )
    store.set_marks(removal.item, dict.fromkeys(cleared))


def _delete_rejected_branch(source: Path, branch: str, tip: str) -> None:
    """Delete `branch` of `origin` while it ends at `tip`, the commit that the plan judged. A
    commit that someone pushed since keeps the branch: the lease refuses the delete, and the job
    goes on with the rest of the rejection (#3503). A refused delete with the branch at `tip` is a
    real failure and stops the item."""
    try:
        ref = f"refs/heads/{branch}"
        _git(source, "push", f"--force-with-lease={ref}:{tip}", "origin", f":{ref}")
    except GitOperationError:
        remote = _git(source, "ls-remote", "--heads", "origin", f"refs/heads/{branch}").split()
        if remote and remote[0] == tip:
            raise
        if remote:
            logger.warning("The branch %s changed after the plan judged it, so it stays.", branch)


def _reject_plan(
    store: RoadmapStore,
    source: Path,
    rejection: Rejection,
    *,
    staged: bool,
    repo: str = "",
) -> None:
    """Write a rejected plan (#3503): delete the staged branch, post the comment with the reason,
    then record the rejection and clear every other key of the plan (`STAGE_PLAN_KEYS`), which
    keeps the check-out of a stage Job. The branch goes first and the
    comment second, so a failed write never leaves a record that no one was told about, and the
    next run tries the whole rejection again. The item returns to New, unless the same run stages
    it (`staged`): then its Status stays as it is."""
    if rejection.branch is not None:
        _delete_rejected_branch(source, rejection.branch, rejection.branch_sha)
    marks = (
        dict.fromkeys(STAGE_PLAN_KEYS)
        | run_clear_marks(rejection.item)
        | {StageRecordKey.REJECTED: rejection.plan.record}
    )
    if staged:
        spec = classify_comment_job(rejection.comment)
        store.job_comment(
            CommentTarget.issue(rejection.number),
            JobComment(
                job=spec.job if spec is not None else CommentJob.STAGE,
                key=f"reject-{rejection.number}",
                kind=CommentKind.EVENT,
                body=rejection.comment,
            ),
        )
        store.set_marks(rejection.item, marks)
    else:
        target_repo = repo or getattr(store, "repo", getattr(store, "_repo", ""))
        apply_return(
            store,
            plan_return(
                store,
                rejection.number,
                rejection.comment,
                target_repo,
                marks=marks,
            ),
        )


# The errors that stop a run and not only its item: each later item would get the same error.
STOP_THE_RUN: Final[tuple[type[DevOpsCLIError], ...]] = (
    GitHubUnauthenticatedError,
    ServiceStoppingError,
    SharedStateUnavailableError,
)


def write_each(
    writes: Iterable[tuple[Item, Callable[[], None]]],
    done: list[int],
    failed: list[StageFailure],
    *,
    also_stop: tuple[type[DevOpsCLIError], ...] = (),
) -> None:
    """Run each write. A write that fails adds a `StageFailure` and the next write still runs.
    Rejected GitHub credentials, the stop of the Service (#2753) and an outage of `valkey-roadmap`
    (#11128) stop the run, and so does each class in `also_stop`. The row `watch` runs its pull requests the same way (#2865).
    An item that is no issue of the repository now is left out: its write is neither done nor
    failed, and the store dropped its record and logged it (#7337)."""
    stop = (*STOP_THE_RUN, *also_stop)
    for item, write in writes:
        try:
            write()
        except stop:
            raise
        except GitHubNotAnIssueError as gone:
            if gone.number != item.number:
                failed.append(write_failure(item, gone))
        except DevOpsCLIError as exc:
            failed.append(write_failure(item, exc))
        else:
            done.append(item.number)


def _return_blocked(store: RoadmapStore, blocked: Blocked, *, repo: str = "") -> None:
    """Return the item to New with its open blockers in `refine.blocked_by`, and say why in a
    comment (#3418). Refine waits on that record until each blocker closes, and the stage
    selection leaves the item out meanwhile."""
    texts = MESSAGES.roadmap
    item = blocked.target.item
    issues = ", ".join(f"#{number}" for number in blocked.blockers)
    paths = ", ".join(f"`{path}`" for path in blocked.paths)
    comment = (
        f"{CONST_ROADMAP_STAGE_COMMENT_MARKER}\n\n"
        f"{texts.stage_returned_blocked.format(issues=issues, paths=paths)}"
    )
    marks = {
        RefineRecordKey.BLOCKED_BY: ",".join(str(number) for number in blocked.blockers),
        RefineRecordKey.NEXT_STEP: NextStep.BLOCKED.value,
    }
    target_repo = repo or getattr(store, "repo", getattr(store, "_repo", ""))
    apply_return(
        store,
        plan_return(
            store,
            item.number,
            comment,
            target_repo,
            marks=marks,
        ),
    )


def _return_premise(store: RoadmapStore, premise: FalsePremise, *, repo: str = "") -> None:
    """Return the item to New with the evidence of its false premise in a comment, and record the
    next step (#3406, #3416, #10318)."""
    texts = MESSAGES.roadmap
    item = premise.target.item
    template = {
        "body": texts.stage_returned_premise,
        "plan": texts.stage_returned_plan_premise,
        "triage": texts.stage_returned_triage_premise,
    }[premise.finder]
    comment_text = template.format(evidence=" ".join(premise.evidence))
    next_step = NextStep.EDIT.value
    comment = f"{CONST_ROADMAP_STAGE_COMMENT_MARKER}\n\n{comment_text}"
    target_repo = repo or getattr(store, "repo", getattr(store, "_repo", ""))
    apply_return(
        store,
        plan_return(
            store,
            item.number,
            comment,
            target_repo,
            marks={RefineRecordKey.NEXT_STEP: next_step},
        ),
    )


def _close_quiet_alert(store: RoadmapStore, quiet: QuietAlert) -> None:
    """Close the alert issue `quiet` as completed, with the merged fixes that name the alert
    since the issue was filed (#10319). The job plans no change for it."""
    texts = MESSAGES.roadmap
    changes = "\n".join(f"- {safe_text(mask_secrets(change))}" for change in quiet.changes)
    comment = f"{CONST_ROADMAP_STAGE_COMMENT_MARKER}\n\n" + texts.stage_closed_quiet_alert.format(
        alert=quiet.alert, changes=changes
    )
    store.close(quiet.target.item.number, CloseReason.COMPLETED, comment=comment)
    logger.info(
        texts.stage_closed_quiet_alert_log,
        quiet.target.item.number,
        quiet.alert,
        len(quiet.changes),
    )


def _record_failures(
    store: RoadmapStore,
    failures: Sequence[StageFailure],
    now: datetime,
    *,
    repo: str = "",
) -> None:
    """Record each failure in the job record of its item: the time, the type of the error (#3493),
    the step and the failure class (#4056), in one write. The item waits for the wait of its class, and the job goes on with the others. A
    `plan_defect` or `plan_unreadable` failure also writes its count on the body (#4491, #5214), and the failure that reaches
    `roadmap.stage.plan_defect_limit` returns the item to New in place of that write. A
    write that fails here is no failure of an item: it ends the run, and the round counts it."""
    limit = load_settings().roadmap.stage.plan_defect_limit
    for failure in failures:
        item = failure.item
        if item is None:
            continue
        marks: dict[StageRecordKey, str | None] = {
            StageRecordKey.FAILED_AT: now.isoformat(),
            StageRecordKey.FAILED_ERROR: failure.error,
            StageRecordKey.FAILED_DETAIL: failure.reason or None,
            StageRecordKey.FAILED_STEP: failure.step.value,
            StageRecordKey.FAILED_CLASS: failure.failure_class.value,
        }
        try:
            if failure.failure_class not in (
                FailureClass.PLAN_DEFECT,
                FailureClass.PLAN_UNREADABLE,
            ):
                store.set_marks(item, marks)
                continue
            count, body = plan_defects(item)
            if count >= limit:
                _return_plan_defects(store, item, failure, count, marks, limit, repo=repo)
                continue
            marks |= {
                StageRecordKey.PLAN_DEFECTS: str(count),
                StageRecordKey.PLAN_DEFECTS_BODY: body,
            }
            store.set_marks(item, marks)
        except GitHubNotAnIssueError as gone:
            gone.require_issue(item.number)
            continue


def plan_body_hash(item: Item) -> str:
    """The hash of the body of `item` that its plans come from (#4491): the body without the block
    of the alternatives job, so only an edit of a person or of refine changes it. The stage row
    names a stage Job by it (#4559)."""
    return hash_text(without_alternatives(item.body))


def plan_defects(item: Item) -> tuple[int, str]:
    """The count of the failures of `item` that count toward `roadmap.stage.plan_defect_limit`,
    with one more, and the hash of the body that they failed on (#4491): the `plan_defect`
    and `plan_unreadable` failures, and the ends of a stage Job that count (#4559, #5214). An edit of the body starts a new
    count. A count that is no number counts as none."""
    body = plan_body_hash(item)
    record = item.job_record
    if record.get(StageRecordKey.PLAN_DEFECTS_BODY) != body:
        return 1, body
    recorded = record.get(StageRecordKey.PLAN_DEFECTS) or ""
    return (int(recorded) if recorded.isdecimal() else 0) + 1, body


def _return_plan_defects(
    store: RoadmapStore,
    item: Item,
    failure: StageFailure,
    count: int,
    marks: Mapping[StageRecordKey, str | None],
    limit: int,
    *,
    repo: str = "",
) -> None:
    """Return `item` to New after its `count`th refused plan on the same body, at `limit`
    (#4491, #5440): post the problems of the last plan in order, then set New with the failure `marks`
    and no count. The problems are those of the refused replies, and then the reason of the
    failure, unless the checks refused the last reply and the reason only repeats its problem. The
    comment goes first, so a failed write never leaves a return that no one was told about. Refine
    gives the comment to its model when it looks at the item again (#3483)."""
    texts = MESSAGES.roadmap
    problems = failure.problems
    if not (failure.stopped_by_checks and problems):
        problems = (*problems, failure.reason or failure.error)
    comment = (
        f"{CONST_ROADMAP_STAGE_COMMENT_MARKER}\n\n"
        + texts.stage_returned_plan_defects.format(
            count=count,
            limit=limit,
            problems="\n".join(f"- {safe_text(problem)}" for problem in problems),
        )
    )
    target_repo = repo or getattr(store, "repo", getattr(store, "_repo", ""))
    apply_return(
        store,
        plan_return(
            store,
            item.number,
            comment,
            target_repo,
            marks={
                **marks,
                StageRecordKey.PLAN_DEFECTS: None,
                StageRecordKey.PLAN_DEFECTS_BODY: None,
            },
        ),
    )
    logger.info(
        texts.stage_returned_plan_defects_log,
        item.number,
        count,
        limit,
    )


class StageWriter:
    """The writes of one stage round, made when each item is done (#4034).

    The stage Job calls `begin` once, and `settle` for the selected item as soon as the item is
    planned. A stop of the Service then ends the round and loses at most the item in progress.
    `begin` removes the staged branches of closed items and writes the rejected plans of the items
    the round does not select (#3503): these need no model. `settle` writes the rejection of a
    selected item between its plan and its publish, then the result of the item, and reads the
    moved paths of the item just before its publish. A write that fails stops its item, and the
    others go on. Each error of `STOP_THE_RUN` stops the run, and it is no failed item. Each item
    that failed, in the plan or in a write, gets the time and the error class in its job record, and
    the job leaves it for the wait of its failure class (#3493, #4060). When the stop of the Service
    ends the run, the failures before it are recorded first (#2753).
    """

    def __init__(
        self,
        store: RoadmapStore,
        source: Path | str,
        *,
        now: datetime | None = None,
        repo: str = "",
        push: PlanPush = push_plan,
    ):
        self._store = store
        self._source = Path(source)
        self._now = now
        self._repo = repo
        self._push = push
        self._sha = ""
        self._rejections: dict[int, Rejection] = {}
        self._removed: list[int] = []
        self._rejected: list[int] = []
        self._returned: list[int] = []
        self._staged: list[int] = []
        self._failed: list[StageFailure] = []
        self._closed: list[int] = []
        self._pulls: dict[int, int] = {}

    def applied(self) -> StageApplied:
        """What the round wrote so far."""
        return StageApplied(
            staged=tuple(self._staged),
            failed=tuple(self._failed),
            removed=tuple(self._removed),
            returned=tuple(self._returned),
            rejected=tuple(self._rejected),
            pulls=tuple(sorted(self._pulls.items())),
            closed=tuple(self._closed),
        )

    def begin(self, plan: StagePlan, selected: Collection[int]) -> None:
        """Write what needs no model: the record resets, the removals, the rejections of the items
        outside `selected` and the failures that `plan` holds. A rejection of a selected item
        waits for its plan. A reset is one write with no mark: the store replaces a record that
        was written for another issue, so the body holds no key of it after the round (#7347)."""
        self._repo, self._sha = plan.repo, plan.sha
        self._rejections = {r.number: r for r in plan.rejections if r.number in selected}
        drafts = cache(self._open_pulls)
        reset: list[int] = []
        with self._recording(plan.failed):
            write_each(
                [(item, partial(self._store.set_marks, item, {})) for item in plan.resets],
                reset,
                self._failed,
            )
            for number in reset:
                logger.info(MESSAGES.roadmap.stage_reset_log, plan.repo, number)
            write_each(
                [(r.item, partial(self._remove, plan.repo, r, drafts)) for r in plan.removals],
                self._removed,
                self._failed,
            )
            write_each(
                [
                    (
                        r.item,
                        partial(
                            _reject_plan,
                            self._store,
                            self._source,
                            r,
                            staged=False,
                            repo=self._repo,
                        ),
                    )
                    for r in plan.rejections
                    if r.number not in selected
                ],
                self._rejected,
                self._failed,
            )

    def resume(self, plan: StagePlan, selected: Collection[int], begun: StageApplied) -> None:
        """Take up the round of `plan` that `begin` started in another process, which wrote
        `begun`, so that `settle` writes the results of `selected` (#6705). It writes nothing:
        `publish` of the stage Job calls it after `prepare` called `begin`."""
        self._repo, self._sha = plan.repo, plan.sha
        self._rejections = {r.number: r for r in plan.rejections if r.number in selected}
        self._removed = list(begun.removed)
        self._rejected = list(begun.rejected)
        self._failed = list(begun.failed)
        self._pulls = dict(begun.pulls)

    def _open_pulls(self) -> tuple[OpenPull, ...]:
        """The open pull requests of the repository: one read for the round."""
        return tuple(self._store.open_pulls())

    def _remove(
        self, repo: str, removal: Removal, drafts: Callable[[], Sequence[OpenPull]]
    ) -> None:
        """Remove a staged branch. Its draft is an open pull request whose head branch is the
        branch of the removal, found in the one read of the open pull requests. The draft of an
        orphan is not in the record, so it is the first such pull request (#4051). A recorded
        number names the draft only when that pull request has the branch as its head (#7347)."""
        if not removal.gone:
            heads = [pull.number for pull in drafts() if pull.head_ref == removal.branch]
            if removal.orphan:
                removal = replace(removal, pull=heads[0] if heads else None)
            elif removal.pull not in heads:
                removal = replace(removal, pull=None)
        _remove_staged(self._store, repo, self._source, removal)

    def settle(
        self,
        target: StageTarget,
        result: StagedChange | Blocked | FalsePremise | QuietAlert | StageFailure,
    ) -> None:
        """Write the result of one selected item: its rejection, if a person rejected its plan,
        then the branch and the draft pull request of a change, the return
        for open blockers, the return for a false premise, the close of a quiet alert that a merged
        fix names, or the record of a failure."""
        with self._recording((result,) if isinstance(result, StageFailure) else ()):
            try:
                self._settle(target.item, result)
            except GitHubNotAnIssueError as gone:
                gone.require_issue(target.item.number)

    def _settle(
        self,
        item: Item,
        result: StagedChange | Blocked | FalsePremise | QuietAlert | StageFailure,
    ) -> None:
        store, source = self._store, self._source
        if (rejection := self._rejections.pop(item.number, None)) is not None:
            staged = isinstance(result, StagedChange)
            write_each(
                [
                    (
                        item,
                        partial(
                            _reject_plan,
                            store,
                            source,
                            rejection,
                            staged=staged,
                            repo=self._repo,
                        ),
                    )
                ],
                self._rejected,
                self._failed,
            )
        if isinstance(result, StagedChange):
            write_each([(item, partial(self._stage, result))], self._staged, self._failed)
        elif isinstance(result, Blocked):
            write_each(
                [(item, partial(_return_blocked, store, result, repo=self._repo))],
                self._returned,
                self._failed,
            )
        elif isinstance(result, FalsePremise):
            write_each(
                [(item, partial(_return_premise, store, result, repo=self._repo))],
                self._returned,
                self._failed,
            )
        elif isinstance(result, QuietAlert):
            write_each(
                [(item, partial(_close_quiet_alert, store, result))],
                self._closed,
                self._failed,
            )

    def _stage(self, change: StagedChange) -> None:
        with observe_step(self._repo, _ROW, StepName.APPLY):
            now = self._now or datetime.now(UTC)
            pull_number = _stage_one(
                self._store, self._repo, self._source, self._sha, change, now, self._push
            )
        self._pulls[change.target.item.number] = pull_number

    @contextmanager
    def _recording(self, planned: Iterable[StageFailure]) -> Iterator[None]:
        """Record the failures of the plan and the failures of the writes made in the block. The
        stop of the Service leaves its own write undone, so the failures that came before are
        recorded first and the stop goes on (#2753). Rejected credentials
        and an outage of `valkey-roadmap` record nothing."""
        mark = len(self._failed)
        try:
            yield
        except ServiceStoppingError:
            self._record(planned, mark)
            raise
        self._record(planned, mark)

    def _record(self, planned: Iterable[StageFailure], mark: int) -> None:
        _record_failures(
            self._store,
            [*planned, *self._failed[mark:]],
            self._now or datetime.now(UTC),
            repo=self._repo,
        )


class StageResult(StrEnum):
    """How a run handled an item, as `devops_cli_roadmap_stage_total` labels it. The watch row
    logs `stopped` when it stops the item of a plan draft whose review fix rounds are used up
    (#11558)."""

    STAGED = "staged"
    FAILED = "failed"
    DEGENERATE = "degenerate"
    SKIPPED = "skipped"
    STOPPED = "stopped"


def stage_results(plan: StagePlan, applied: StageApplied) -> dict[int, StageResult]:
    """The result of each item a run handled, by issue number. A write that failed moves its item
    from staged to failed, so an item has one result (#2659)."""
    results = dict.fromkeys((left.number for left in plan.left_out), StageResult.SKIPPED)
    results |= dict.fromkeys(applied.staged, StageResult.STAGED)
    results |= dict.fromkeys(applied.returned, StageResult.SKIPPED)
    results |= dict.fromkeys(applied.rejected, StageResult.SKIPPED)
    results |= dict.fromkeys(applied.closed, StageResult.SKIPPED)
    results |= {
        failure.number: StageResult.DEGENERATE if failure.degenerate else StageResult.FAILED
        for failure in (*plan.failed, *applied.failed)
    }
    return results


def skipped_kinds(plan: StagePlan, applied: StageApplied) -> dict[int, LeftOutKind]:
    """The kind of the reason of each item that `stage_results` counts as skipped (#4521): the
    kind of the selection, or the write that returned, rejected or closed the item."""
    kinds = {left.number: left.kind for left in plan.left_out}
    kinds |= dict.fromkeys(applied.returned, LeftOutKind.RETURNED)
    kinds |= dict.fromkeys(applied.rejected, LeftOutKind.REJECTED)
    kinds |= dict.fromkeys(applied.closed, LeftOutKind.CLOSED)
    return {
        number: kinds.get(number, LeftOutKind.OTHER)
        for number, result in stage_results(plan, applied).items()
        if result is StageResult.SKIPPED
    }


def _result_metadata(
    plan: StagePlan, applied: StageApplied
) -> tuple[dict[int, str], dict[int, SizeBucket]]:
    """Item titles and staged plan size buckets for items reported by `emit_stage_results`."""
    titles: dict[int, str] = {}
    for item in plan.left_out:
        if item.title:
            titles[item.number] = item.title
    titles |= _settled_titles(plan)
    for rejection in plan.rejections:
        titles[rejection.number] = rejection.item.title
    for removal in plan.removals:
        titles[removal.number] = removal.item.title
    for failure in (*plan.failed, *applied.failed):
        if failure.title:
            titles[failure.number] = failure.title
    buckets: dict[int, SizeBucket] = {}
    for change in plan.ready:
        number = change.target.item.number
        titles[number] = change.target.item.title
        buckets[number] = plan_size(change.files).bucket
    return titles, buckets


def _settled_titles(plan: StagePlan) -> dict[int, str]:
    """The titles of the items that the plan blocked, returned for a premise or closed: each of
    them names its target."""
    items = [blocked.target.item for blocked in plan.blocked]
    items += [premise.target.item for premise in plan.premise]
    items += [closed.target.item for closed in plan.closed]
    return {item.number: item.title for item in items}


def emit_stage_results(
    plan: StagePlan,
    applied: StageApplied,
    repo: str = "",
    *,
    attempt_lines: bool = True,
    unit: str | None = None,
) -> None:
    """Add 1 to `devops_cli_roadmap_stage_total` for each item of a run that wrote, by repository,
    result, reason kind, `size_bucket` and `item_class` (#2659, #3069, #4521, #4815). A plan with
    no write counts nothing. Each item that the round tried, all but the skipped ones, logs one
    result line with its counts (#4845). With `attempt_lines` False, the caller logs these lines
    later with `log_stage_attempts`, as the stage Job does after its check-in (#5556). `unit` is
    the name of the Job that ran the attempts, for the field `unit` of their lines (#6260)."""
    results = stage_results(plan, applied)
    kinds = skipped_kinds(plan, applied)
    titles, staged_buckets = _result_metadata(plan, applied)
    for number, result in results.items():
        kind = kinds.get(number, LeftOutKind.NONE)
        bucket = (
            staged_buckets.get(number, SizeBucket.NONE)
            if result is StageResult.STAGED
            else SizeBucket.NONE
        )
        emit(
            ROADMAP_STAGE_TOTAL,
            1,
            {
                "result": result.value,
                "reason": kind.value,
                "repo": repo,
                "size_bucket": bucket.value,
                "item_class": item_class_of(titles.get(number, "")),
            },
        )
    if attempt_lines:
        _log_attempts(plan, applied, results, repo, unit)


def log_stage_attempts(
    plan: StagePlan,
    applied: StageApplied,
    repo: str = "",
    unit: str | None = None,
    *,
    attempt: int | None = None,
) -> None:
    """Log the result line of each item that the run tried, all but the skipped ones (#4845). With
    `unit`, each line names the Job that ran the attempts (#6260)."""
    _log_attempts(plan, applied, stage_results(plan, applied), repo, unit, attempt=attempt)


def _log_attempts(
    plan: StagePlan,
    applied: StageApplied,
    results: Mapping[int, StageResult],
    repo: str,
    unit: str | None = None,
    *,
    attempt: int | None = None,
) -> None:
    """Log the result line of each item that the round tried, by item number. The class
    is the class of the failure of the item; an item staged with an open finding has a defect of
    its plan (#3264)."""
    classes = {failure.number: failure.failure_class for failure in (*plan.failed, *applied.failed)}
    attempts = {entry.number: entry for entry in plan.attempts}
    pulls = dict(applied.pulls)
    efforts = _plan_efforts(plan, applied)
    for number, result in sorted(results.items()):
        if result is StageResult.SKIPPED:
            continue
        failure = classes.get(number)
        if failure is None and result is StageResult.FAILED:
            failure = FailureClass.PLAN_DEFECT
        attempt_obj = attempts.get(number, StageAttempt(number))
        counts = dict(attempt_obj.counts())
        if attempt is not None and attempt > 0 and "attempt" not in counts:
            counts = {"attempt": attempt, **counts}
        if result is StageResult.STAGED and number in pulls:
            counts["plan"] = pulls[number]
        log_job_result(
            RoadmapJob.STAGE,
            repo,
            number,
            result.value,
            failure=failure,
            counts=counts,
            names=attempt_obj.names() or None,
            effort=attempt_obj.effort if attempt_obj.effort is not None else efforts.get(number),
            engine=attempt_obj.engine,
            unit=unit,
        )
        _maybe_evaluate_stage_attempt(
            repo=repo,
            number=number,
            success=result is StageResult.STAGED,
            attempt_data=attempt_obj,
            context_tokens=counts.get("context_before"),
            attempt=counts.get("attempt"),
        )


def _maybe_evaluate_stage_attempt(
    *,
    repo: str,
    number: int,
    success: bool,
    attempt_data: StageAttempt,
    context_tokens: int | None,
    attempt: int | None = None,
) -> None:
    """Run optional post-attempt evaluation for a stage attempt when configured (#5525)."""
    from devops_cli.config.defaults import EvaluateMode
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap.attempt_evaluation import PhaseFact, build_run_facts, evaluate_attempt

    stage_cfg = load_settings().roadmap.stage
    if stage_cfg.evaluate is EvaluateMode.OFF:
        return
    phases = [
        PhaseFact(name=name, seconds=float(seconds))
        for name, seconds in attempt_data.phase_seconds.items()
    ]
    if attempt_data.facts is not None:
        facts = attempt_data.facts
        if not facts.phases and phases:
            facts = facts.model_copy(update={"phases": phases})
    else:
        facts = build_run_facts(
            phases=phases,
            context_tokens=context_tokens,
            open_findings=attempt_data.open_findings,
        )
    evaluate_attempt(
        job=RoadmapJob.STAGE,
        repo=repo,
        item=number,
        attempt=attempt or 1,
        success=success,
        mode=stage_cfg.evaluate,
        sample_share=stage_cfg.evaluate_sample,
        facts=facts,
    )


def _plan_efforts(plan: StagePlan, applied: StageApplied) -> dict[int, str]:
    """Best-effort item effort lookup from items held inside `plan` and `applied` (#6008)."""
    efforts: dict[int, str] = {}
    for target in (
        *(blocked.target for blocked in plan.blocked),
        *(premise.target for premise in plan.premise),
        *(change.target for change in plan.ready),
    ):
        efforts[target.item.number] = item_effort(target.item)
    for rejection in plan.rejections:
        efforts[rejection.number] = item_effort(rejection.item)
    for removal in plan.removals:
        efforts[removal.number] = item_effort(removal.item)
    for failure in (*plan.failed, *applied.failed):
        if failure.item is not None:
            efforts[failure.number] = item_effort(failure.item)
    return efforts


# ── The report ────────────────────────────────────────────────────────────────


def _section(heading: str, lines: Sequence[str]) -> list[str]:
    return ["", heading, *lines] if lines else []


def render_stage_plan(plan: StagePlan) -> str:
    """The plan as the report of the command: the items to stage, those left out and those that
    failed, and the staged branches to remove or to keep."""
    texts = MESSAGES.roadmap
    lines = [texts.stage_title.format(repo=plan.repo)]
    if plan.sha:
        lines.append(texts.stage_staged_commit.format(sha=plan.sha))
    if CONST_OPENSPEC_CONFIG_PATH in plan.missing and plan.planned is not None:
        lines.append(
            texts.stage_left_no_openspec.format(
                path=CONST_OPENSPEC_CONFIG_PATH, branch=plan.planned.default
            )
        )
    ready = [
        texts.stage_ready_line.format(
            number=c.target.item.number,
            title=c.target.item.title,
            branch=c.target.branch,
            note="" if c.validated else texts.stage_unvalidated,
        )
        for c in plan.ready
    ]
    left = [
        texts.stage_left_line.format(number=x.number, title=x.title, reason=x.reason)
        for x in plan.left_out
    ]
    failed = [
        texts.stage_failed_line.format(
            number=f.number,
            title=f.title,
            error=f.error,
            reason=f": {f.reason}" if f.reason else "",
        )
        for f in plan.failed
    ]
    removals = [
        texts.stage_removal_line.format(
            number=r.number, branch=r.branch, note=texts.stage_removal_gone if r.gone else ""
        )
        for r in plan.removals
    ]
    kept = [
        texts.stage_kept_line.format(number=k.number, branch=k.branch, reason=k.reason)
        for k in plan.kept
    ]
    resets = [texts.stage_reset_line.format(number=item.number) for item in plan.resets]
    rejected = [
        texts.stage_rejected_line.format(
            number=r.number,
            pull=r.plan.pull,
            note=texts.stage_rejected_deletes.format(branch=r.branch) if r.branch else "",
        )
        for r in plan.rejections
    ]
    lines += _section(texts.stage_heading_ready, ready)
    lines += _section(texts.stage_heading_left, left)
    lines += _section(
        texts.item_heading_unmatched,
        [
            texts.stage_left_line.format(number=x.number, title=x.title, reason=x.reason)
            for x in plan.unmatched
        ],
    )
    returned = [
        texts.stage_returned_line.format(
            number=b.target.item.number,
            title=b.target.item.title,
            issues=", ".join(f"#{number}" for number in b.blockers),
        )
        for b in plan.blocked
    ]
    returned += [
        {
            "body": texts.stage_returned_premise_line,
            "plan": texts.stage_returned_plan_premise_line,
            "triage": texts.stage_returned_triage_premise_line,
        }[p.finder].format(number=p.target.item.number, title=p.target.item.title)
        for p in plan.premise
    ]
    closed = [
        texts.stage_closed_line.format(
            number=c.target.item.number, title=c.target.item.title, alert=c.alert
        )
        for c in plan.closed
    ]
    lines += _section(texts.stage_heading_returned, returned)
    lines += _section(texts.stage_heading_closed, closed)
    lines += _section(texts.stage_heading_rejected, rejected)
    lines += _section(texts.stage_heading_failed, failed)
    lines += _section(texts.stage_heading_removals, removals)
    lines += _section(texts.stage_heading_kept, kept)
    lines += _section(texts.stage_heading_resets, resets)
    if not (
        ready or left or failed or removals or kept or returned or closed or rejected or resets
    ):
        lines += ["", texts.stage_nothing]
    return "\n".join(lines)


def raise_for_failed(failures: Sequence[StageFailure], *, summary: str | None = None) -> None:
    """Fail the run after the other items are written, naming each item that failed with the
    class of its error. The message holds no text of the model. `summary` is the message with
    `{count}` and `{items}`; the stage job's own by default."""
    if not failures:
        return
    texts = MESSAGES.roadmap
    items = ", ".join(
        texts.stage_failed_item.format(
            number=f.number, error=f.error, reason=f": {f.reason}" if f.reason else ""
        )
        for f in failures
    )
    raise RoadmapStageError(
        (summary or texts.stage_failed).format(count=len(failures), items=items),
        failed_items=[f.number for f in failures],
    )


__all__ = [
    "ITEM_ERRORS",
    "CleanupRead",
    "KeptBranch",
    "LeftOut",
    "PlanPush",
    "PlannedQueue",
    "QuietAlert",
    "Rejection",
    "Removal",
    "StageApplied",
    "StageFailure",
    "StageFilter",
    "StagePlan",
    "StageRead",
    "StageResult",
    "StageRound",
    "StageSelection",
    "StageTarget",
    "StageWriter",
    "StagedChange",
    "Walk",
    "emit_stage_results",
    "foreign_commits",
    "item_failure",
    "item_left",
    "job_time_decision",
    "log_stage_attempts",
    "named_items",
    "openspec_tool",
    "parse_filters",
    "plan_body_hash",
    "plan_defects",
    "priority_order",
    "raise_for_failed",
    "read_cleanup_round",
    "read_stage_round",
    "read_stage_selection",
    "render_stage_plan",
    "select_stageable",
    "skipped_kinds",
    "stage_results",
    "task_window",
    "unmatched_items",
    "walk_named",
    "write_each",
    "write_failure",
]
