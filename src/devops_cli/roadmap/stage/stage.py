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
that `origin` lacks) unless its one draft pull request fails the plan check with no unresolved review
thread, its branch at the commit of `stage.sha` with commits of the App alone and no path outside the
change folder, and the job has not re-staged the plan of the same text (`stage_held.may_replace`,
#3387), an item whose plan a person rejected until its text or a file that the reason names changes (`stage_rejected`, #3503), an item whose plan is already on the default branch or whose
change is archived there (`planned.read_planned_changes`, one read of the tree for the round), an
item whose title gives no branch name or whose summary is over `SUMMARY_MAX_CHARS` units (#3369), an item whose text looks like a secret, an item whose last plan or write failed less than
the wait of its failure class ago (`RETRY_AFTER`; its record holds `stage.failed_at`,
`stage.failed_error`, `stage.failed_step` and `stage.failed_class`, #3493, #4056), and an item whose
record holds `stage.needs_split` made with the file cap of now (`stage.file_cap`): a stop under
another measure does not count. A run takes at most `--limit`
items, highest priority first. `--item` takes the one item it names when that item is open and
Ready.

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
from typing import Final, NamedTuple, Protocol

from pydantic import BaseModel

from devops_cli.ai.client.models import (
    AIClientError,
    StructuredOutputValidationError,
)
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
    CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN,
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
    RoadmapPlanReadBackError,
    RoadmapStageDegenerateError,
    RoadmapStageError,
    RoadmapTimeBudgetError,
    ServiceStoppingError,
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
from devops_cli.roadmap.agent_run import (
    RunTrace,
    ToolCallRecord,
    body_error_text,
)
from devops_cli.roadmap.body_hash import body_hashes, hash_text, without_alternatives
from devops_cli.roadmap.claim import claimed_by
from devops_cli.roadmap.clone_git import branch_authors, default_branch, git
from devops_cli.roadmap.commit_title import commit_summary, commit_type, unlisted_type_reason
from devops_cli.roadmap.dependencies import open_blockers, open_dependency
from devops_cli.roadmap.digest_clears import has_digest_clear
from devops_cli.roadmap.failure import FailureClass, StepName, failure_class_of, retry_after
from devops_cli.roadmap.implement.record_clear import run_clear_marks
from devops_cli.roadmap.intake.intake_flag import flag_holds
from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
from devops_cli.roadmap.owner_question import OwnerQuestion, QuestionOption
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
)
from devops_cli.roadmap.refine.refine_investigation import task_window
from devops_cli.roadmap.return_item import apply_return, plan_return
from devops_cli.roadmap.stage.plan_state import (
    event_key,
    groups_section,
    state_text,
    write_state,
)
from devops_cli.roadmap.stage.stage_change import (
    MeasuredGroup,
    StageProposal,
    safe_text,
)
from devops_cli.roadmap.stage.stage_filter import split_filter_entry
from devops_cli.roadmap.stage.stage_held import (
    DraftRead,
    held_draft,
    may_replace,
    restage_record,
    restaged_now,
)
from devops_cli.roadmap.stage.stage_left_out import LeftOutKind, log_left_out
from devops_cli.roadmap.stage.stage_moved import MovedPath, moved_paths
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
from devops_cli.roadmap.stage.stage_removal_references import scan_removal_references
from devops_cli.roadmap.stage.stage_time import job_time_failure, job_time_premise
from devops_cli.roadmap.stage.stage_verify import (
    Finding,
    findings_section,
)
from devops_cli.roadmap.step_metrics import observe_step
from devops_cli.roadmap.stores.store import (
    STAGE_PLAN_KEYS,
    STAGE_REMOVAL_KEYS,
    GitHubState,
    Item,
    ItemTree,
    OpenPull,
    OwnerQuestionRecordKey,
    RefineRecordKey,
    RoadmapStore,
    StageRecordKey,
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
    """An item to stage with the type and the slug of its branch. `replace_pull` is the draft pull
    request whose plan the job replaces on the branch of the item (#3387), or None for a new
    branch."""

    item: Item
    type_: str
    slug: str
    replace_pull: int | None = None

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
    `kind` names the rule that left the stage item out, as the metric and the log line name it
    (#4521); it is a name of `reason`, so two items compare by their text only."""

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
) -> Walk[T]:
    """Judge `named`, in order, until `limit` items are taken; both jobs select this way. A judge
    gives the target of an item it takes, or the reason it leaves the item out. After the limit the
    walk judges no item, except the item numbered `probe` (`devops roadmap explain`, #2911): that
    item is left out with its reason, or is `beyond` when it passes every rule."""
    taken: list[T] = []
    left_out: list[LeftOut] = []
    beyond: list[int] = []
    for item in named:
        full = len(taken) >= limit
        if full and item.number != probe:
            if probe is None:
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
    return sorted(
        (item for item in store.items() if item.state is GitHubState.OPEN), key=priority_order
    )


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
    limit: the queue of the stage row (#5470). The selection of a named item has none."""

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
        draft_of: Callable[[Item], DraftRead | None] | None = None,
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
        self._draft_of = draft_of
        self._draft_reads: dict[int, DraftRead | None] = {}

    def draft_read(self, item: Item) -> DraftRead | None:
        """The facts of the one draft pull request of `item`, read once for the selection (#3387)."""
        if self._draft_of is None:
            return None
        if item.number not in self._draft_reads:
            self._draft_reads[item.number] = self._draft_of(item)
        return self._draft_reads[item.number]

    def target(self, item: Item) -> StageTarget:
        """The target of `item`, with the draft pull request that the job replaces (#3387)."""
        read = self.draft_read(item)
        return replace(
            _target_of(item),
            replace_pull=read.pull if read is not None and may_replace(read) else None,
        )

    def reason(self, item: Item, *, named: bool) -> tuple[LeftOutKind, str] | None:
        """The kind and the text of the reason the job leaves `item` out, or None when it may
        stage it. A person who names the item (`--item`) overrules the record of an earlier
        split."""
        kind = LeftOutKind
        checks: list[tuple[LeftOutKind, Callable[[Item], str | None]]] = [
            (kind.NOT_READY, self._not_ready),
            (kind.CLAIMED, self._claimed),
            (kind.NO_OPENSPEC, self._no_openspec),
            (kind.NEEDS_SPLIT, self._needs_split),
            (kind.TRACKER, self._tracker),
            (kind.AUTHOR, self._author),
            (kind.UNJUDGED, self._unjudged),
            (kind.TITLE_TYPE, self._title_type),
            (kind.TITLE_LONG, self._title_long),
            (kind.TITLE_SLUG, self._title_slug),
            (kind.DEPENDENCY, self._dependency),
            (kind.BLOCKED, self._recorded_blocker),
            (kind.PLANNED, self._planned_on_default),
            *([] if named else [(kind.REJECTED, self._rejected)]),
            *(
                []
                if named
                else [
                    (kind.RECORDED_SPLIT, self._recorded_split),
                    (kind.FAILED_LATELY, self._failed_lately),
                    (kind.FLAGGED, self._flagged),
                ]
            ),
            (kind.HELD, self._held),
            (kind.STAGE_JOB, self._stage_job),
            (kind.REDACTED, self._secret),
        ]
        if not named:
            checks += [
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
        so the job holds every item until onboarding adds the file. `--item` does not overrule
        this hold."""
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
        `devops roadmap retitle` does for it (#4508)."""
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

    def _dependency(self, item: Item) -> str | None:
        """An open issue that the Dependencies section of the body names as a blocker `#N` (#2654,
        #6451) or by its quoted title (#4803), from the shared check (#4009)."""
        return open_dependency(item, self._store, self._items, graph=lambda: self._graph)

    def _recorded_blocker(self, item: Item) -> str | None:
        """An open item that the record of a refine round or of the stage job names as the blocker
        of `item` (#3418). A closed blocker holds nothing back, so it is no reason to leave out.
        The rule of the jobs decides the blockers (#6450): a parent tracker is none, and another
        tracker gives its open sub-issues."""
        open_numbers = {it.number for it in self._items if it.state is GitHubState.OPEN}
        tree = ItemTree.of(self._items)
        blockers = open_blockers(
            item,
            recorded_blockers(item),
            lambda n: tree.item(n) if n in open_numbers else None,
            tree,
        )
        if not blockers:
            return None
        return MESSAGES.roadmap.stage_left_blocked.format(
            issues=", ".join(f"#{number}" for number in blockers)
        )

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
        """A branch of origin holds the item (`worktree_add.issue_holder`), unless the job replaces
        its own draft plan that fails the plan check (#3387). A plan that the job re-staged once
        stays held, and the reason names the failed plan check."""
        reason = self._holder_of(item.number, _target_of(item).branch)
        if reason is None:
            return None
        read = self.draft_read(item)
        if may_replace(read):
            return None
        if restaged_now(item) and read is not None and read.problems:
            return MESSAGES.roadmap.plan_check_failed.format(count=len(read.problems))
        return reason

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
        Job list is the lock, so a person's `--item` keeps the rule too."""
        held = self._busy.get(item.number) or item.job_record.get(StageRecordKey.JOB)
        if held is None or held == self._job:
            return None
        return MESSAGES.roadmap.stage_left_stage_job.format(job=held)

    def _secret(self, item: Item) -> str | None:
        looks_secret = any(redact_text(text) != text for text in (item.title, item.body))
        return MESSAGES.roadmap.stage_left_secret if looks_secret else None

    def _queue_full(self, item: Item) -> str | None:
        """The queue of Planned items is at its limit (#3487): the job plans only a P0 or P1 item
        (#3692). `--item` overrules it, as it overrules a recorded split."""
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
    make a model request; `devops roadmap retitle` shortens such a title."""
    length = summary_length(commit_summary(title))
    if length <= SUMMARY_MAX_CHARS:
        return None
    return MESSAGES.roadmap.stage_left_title_long.format(length=length, limit=SUMMARY_MAX_CHARS)


def _target_of(item: Item) -> StageTarget:
    """The target of an item whose title gives a branch name (`_Judge._title`)."""
    return StageTarget(item, commit_type(item.title) or "", _slug_of(item.title))


def priority_order(item: Item) -> tuple[int, bool, int]:
    """The sort key of an item: highest priority first, then an item with no digest clear before
    an item with one (#3481), then the lowest number. Priority comes first, so a retried item of a
    higher priority still goes before a new item of a lower priority."""
    values = CONST_ROADMAP_PRIORITY_VALUES
    rank = values.index(item.priority) if item.priority in values else len(values)
    return rank, has_digest_clear(item), item.number


def _named_item(
    judge: _Judge, store: RoadmapStore, number: int, *, named: bool = True
) -> StageSelection:
    """The selection of one item: the item when it is open and Ready, else why not. A person who
    names the item (`--item`, `named`) overrules the rules that only a round keeps; a stage Job
    (`--job-item`) keeps every rule of the round (#5483)."""
    texts = MESSAGES.roadmap
    item = store.item(number)
    why: tuple[LeftOutKind, str] | None
    if item is None:
        why = (LeftOutKind.NOT_ITEM, texts.item_left_not_item)
    elif item.state is not GitHubState.OPEN:
        why = (LeftOutKind.CLOSED, texts.item_left_closed)
    else:
        why = judge.reason(item, named=named)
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
    now: datetime | None = None,
    rejected: Mapping[int, RejectedPlan] | None = None,
    missing: tuple[str, ...] = (),
    named: bool = True,
    busy: Mapping[int, str] | None = None,
    job: str | None = None,
    draft_of: Callable[[Item], DraftRead | None] | None = None,
) -> StageSelection:
    """The items to stage, up to `limit`, and those the filter names that the job leaves out.

    `holder_of` tells who holds an issue and its new `branch` (`worktree_add.issue_holder`), or None. `planned` holds
    the change folders of the default branch (#2714). With `item_number` the filter and the limit
    do not apply. `probe` is the issue that `walk_named` judges also after the limit. With
    `planned_limit` Planned items or more, the job takes only a P0 or P1 item (#3487, #3692). An
    item that failed less than the wait of its failure class before `now` waits (#3493, #4060). An
    item whose plan a person rejected waits for a change of its text or of a file that the reason
    names; `rejected` holds the rejections of this run that the record does not hold yet (#3503).
    `missing` holds the project files that the default branch lacks: with no
    `openspec/config.yaml` the job takes no item (#4629). With `named` false, the item of
    `item_number` keeps every rule of a round, as a stage Job selects it (#5483). `busy` names
    the stage Job of each item that a Job works on, and `job` is the stage Job of this pod: an
    item that another stage Job works on stays out (#4559). `draft_of` reads the facts of the one
    draft pull request of a held item, so that the job stages the item again when the draft plan
    fails the plan check (#3387); with None, every held item stays out.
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
        draft_of,
    )
    if item_number is not None:
        return _named_item(judge, store, item_number, named=named)

    kinds: dict[int, LeftOutKind] = {}

    def verdict(item: Item) -> StageTarget | str:
        why = judge.reason(item, named=False)
        if why is None:
            return judge.target(item)
        kinds[item.number], text = why
        return text

    matched = [item for item in opened if filters.matches(item)]
    walked = walk_named(matched, verdict, limit, probe=probe)
    left_out = tuple(replace(left, kind=kinds[left.number]) for left in walked.left_out)
    return StageSelection(walked.taken, left_out, walked.beyond, len(matched))


# ── The plan of one item ──────────────────────────────────────────────────────


@dataclass(frozen=True)
class StagedChange:
    """A change ready to write: the target, the title and the body of its draft pull request, the
    files by path from the repository root, the measure of each task group, whether
    `openspec validate` ran on it (it does not without the binary), the budget of the run, and
    what the plan runs and the review runs of the toolbox did (#3037, #3039). The trace is empty
    for an item planned with one call and no review. `proposal` is the plan that the files render. `findings` are the points that each model
    review of the plan raised in each repair round (#3153, #3039): the comment lists them.
    `open_findings` are the findings of the last review that keep the draft open (#3264); they
    are a part of `findings`."""

    target: StageTarget
    title: str
    body: str
    files: Mapping[str, str]
    groups: tuple[MeasuredGroup, ...]
    validated: bool
    budget: int
    proposal: StageProposal
    trace: RunTrace = field(default_factory=RunTrace)
    findings: tuple[Finding, ...] = ()
    open_findings: tuple[Finding, ...] = ()
    pulls_requests: int = 0
    warnings: tuple[str, ...] = ()
    # The comments of the item that the plan request held whole, which the comment of the staged
    # item names (#6167).
    comments: tuple[str, ...] = ()


@dataclass(frozen=True)
class OverBudget:
    """An item with a task group over the budget after the split: a person decides."""

    target: StageTarget
    groups: tuple[MeasuredGroup, ...]
    budget: int

    @property
    def worst(self) -> MeasuredGroup:
        """The first group over the budget."""
        return next(group for group in self.groups if group.tokens > self.budget)


@dataclass(frozen=True)
class Blocked:
    """An item whose premise cites a path that an open plan creates (#3418). The job returns it
    to New with `blockers` in its record, and plans no change for it. `paths` are the cited paths
    that those plans create."""

    target: StageTarget
    blockers: tuple[int, ...]
    paths: tuple[str, ...]


class PremiseKind(StrEnum):
    ABSENT_FIELD = "absent_field"
    MISSING_CHECK = "missing_check"


@dataclass(frozen=True)
class FalsePremise:
    """An item whose body says that a class field is absent while the staging commit defines it
    (#3406), or whose plan says a call site runs no check that the staging commit defines (#3416).
    The job returns it to New with the probe `evidence` as its comment, records the next step, and
    plans no change for it."""

    target: StageTarget
    evidence: tuple[str, ...]
    kind: PremiseKind = PremiseKind.ABSENT_FIELD


@dataclass(frozen=True)
class StageAttempt:
    """The counts of one item that a round tried (#4845): the plan calls that the attempt made to
    the model, the review runs of the model, the replies that the checks sent back, the input and
    output tokens of the runs, and the seconds of the plan. The planner counts each plan call
    itself, so a client with no trace counts its calls too. An attempt that starts from a kept
    plan has no count of plan calls (None), also when the checks refuse the kept plan and the
    attempt asks for a new plan: an earlier attempt made the first calls, so the line leaves
    `plan_calls` out and does not write 0 (#5166). A review run of a client with no trace counts
    no run and no token."""

    number: int
    plan_calls: int | None = 0
    gate_returns: int = 0
    verify_rounds: int = 0
    tokens: int = 0
    seconds: int = 0

    def counts(self) -> dict[str, int]:
        """The counts of the result line, in its order, with no `plan_calls` when it is None."""
        plan_calls = {} if self.plan_calls is None else {"plan_calls": self.plan_calls}
        return {
            **plan_calls,
            "gate_returns": self.gate_returns,
            "verify_rounds": self.verify_rounds,
            "tokens": self.tokens,
            "seconds": self.seconds,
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
    leases it, so a commit that someone pushed since keeps the branch (#5026)."""

    item: Item
    branch: str
    pull: int | None
    gone: bool = False
    orphan: bool = False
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
    """What a run does: the changes ready to write, the items stopped on a group over the budget,
    the items that failed, and the issues left out with their reasons. `missing` holds the project
    files that the default branch lacks, which onboarding adds (#4629). `attempts` holds the
    counts of each item that the planner tried (#4845). `queue` is the queue of the selection
    (`StageSelection.queue`, #5470). `resets` holds the items whose body holds a record that was
    written for another issue (`foreign_record`): the writer replaces each such record with one
    write (#7347)."""

    repo: str
    sha: str = ""
    budget: int = 0
    ready: tuple[StagedChange, ...] = ()
    over_budget: tuple[OverBudget, ...] = ()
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
    rejections: tuple[Rejection, ...] = ()
    missing: tuple[str, ...] = ()
    attempts: tuple[StageAttempt, ...] = ()
    queue: int = 0
    resets: tuple[Item, ...] = ()


def _stage_error(message: str, target: StageTarget) -> RoadmapStageError:
    return RoadmapStageError(message, failed_items=[target.item.number])


def _check_removal_references(
    source: Path, target: StageTarget, files: Mapping[str, str]
) -> tuple[str, ...]:
    """Scan `source` for removed entity references, raise on test references, return source warnings."""
    scan = scan_removal_references(source, files)
    if scan.has_test_failures:
        lines = [
            MESSAGES.roadmap.stage_problem_unhandled_test_reference.format(path=p, name=name)
            for name, paths in sorted(scan.unhandled_tests.items())
            for p in sorted(paths)
        ]
        raise _stage_error(" ".join(lines), target)
    return tuple(
        MESSAGES.roadmap.stage_problem_unhandled_test_reference.format(path=p, name=name)
        for name, paths in sorted(scan.unhandled_sources.items())
        for p in sorted(paths)
    )


class StageClient(Protocol):
    """What the stage job needs of `LLMClient`: one structured call."""

    def chat_structured[M: BaseModel](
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

    from devops_cli.ci.job_time import check_job_time
    from devops_cli.github.session import get_github_session

    def premise_of(target: StageTarget) -> FalsePremise | None:
        premise = job_time_premise(target.item.body)
        if premise is None:
            return None
        last: GitHubOperationError | None = None
        report = None
        for _ in range(2):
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
                break
            except GitHubOperationError as exc:
                last = exc
        if report is None:
            raise last if last is not None else GitHubOperationError("the job-time read failed")
        failure = job_time_failure(premise, report)
        return None if failure is None else FalsePremise(target, (failure,))

    return premise_of


def violation_summary(exc: StructuredOutputValidationError) -> str:
    """The text of a schema failure for a failure line or a log: the count of violations, the stop
    reason and at most `CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN` violations (#4269). Their texts are
    masked and cut when `ViolationText` makes them, and the text holds no value of the reply."""
    text = MESSAGES.roadmap.stage_violations.format(count=exc.violations)
    if exc.stop_reason:
        text += MESSAGES.roadmap.stage_violations_stop.format(reason=exc.stop_reason)
    lines = [
        MESSAGES.roadmap.stage_violation_line.format(
            loc=detail.loc, type=detail.type, message=detail.message
        )
        for detail in exc.violation_texts[:CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN]
    ]
    if lines:
        text += MESSAGES.roadmap.stage_violations_first.format(
            lines=MESSAGES.roadmap.stage_violation_separator.join(lines)
        )
    return text


def _failure_of(
    target: StageTarget,
    exc: AIClientError
    | GitHubOperationError
    | RoadmapStageError
    | RoadmapTimeBudgetError
    | ToolExecutionError,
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
    problems = (
        exc.problems
        if isinstance(exc, RoadmapPlanReadBackError)
        else tuple(
            mask_secrets(problem)[:CONST_ROADMAP_STAGE_REFUSED_PROBLEM_MAX_CHARS]
            for problem in refused
        )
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
    read = closed_plans(store, repo, staged, stop=(*_STOP_THE_RUN, GitHubRateLimitError))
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


def _held_draft_of(repo: str, source: Path, default: str) -> Callable[[Item], DraftRead | None]:
    """The read of the one draft pull request of a held item (#3387). A read that GitHub refuses
    holds the item as it did before: the job replaces a draft only when it proves that its plan
    fails, and a failure to read the draft is no proof. An unauthenticated session and a broken
    quota still stop the run."""

    def read(item: Item) -> DraftRead | None:
        try:
            return held_draft(item, repo=repo, source=source, default=default)
        except GitHubRateLimitError, GitHubUnauthenticatedError:
            raise
        except GitHubOperationError as exc:
            logger.warning("The draft of #%d could not be read: %s", item.number, exc)
            return None

    return read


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
    heads: str | None = None,
    planned: PlannedChanges | None = None,
    now: datetime | None = None,
    rejected: Mapping[int, RejectedPlan] | None = None,
    named: bool = True,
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
        now=now,
        rejected=rejected,
        missing=missing,
        named=named,
        busy=busy,
        job=job,
        draft_of=_held_draft_of(repo, source, planned.default),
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
    named: bool = True,
    job: str | None = None,
    busy: Mapping[int, str] | None = None,
    cleanup: bool = True,
) -> StageRound:
    """The reads of a stage round, with no model call and no write: the plans that a person
    closed with no merge, the staged branches of closed items, the orphans, the items whose body
    holds a record that was written for another issue, and the selection of up to `limit` items.
    The writer of the round then replaces those records, and removes and rejects what the plan
    holds.

    `named`, `item_number`, `job` and `why` are those of the stage Job. `busy` names the stage Job
    of each item that a Job works on, which the selection leaves out. With `cleanup` false, the
    round reads no rejection, no closed item and no orphan: the cleanup row of the Service reads
    them (`steps/cleanup.py`, #5026), and the stage row of the Service plans only. The stage Job
    keeps `cleanup` true for its own item, whose rejection and orphan the Job judges before it
    plans (#5483)."""
    inspect_checkout(source, repo)  # refuses a clone whose origin is not `repo`
    heads = read_remote_heads(source)
    planned = read_planned_changes(source, operation=_GIT_OPERATION)
    only = None if named else item_number
    rejections = Rejections()
    removals: tuple[Removal, ...] = ()
    kept: tuple[KeptBranch, ...] = ()
    orphans: tuple[Removal, ...] = ()
    orphans_kept: tuple[KeptBranch, ...] = ()
    if cleanup:
        rejections = _rejections(store, repo, source, heads, planned, item_number)
        heads = _heads_after(heads, (found.branch for found in rejections.found))
        removals, kept = _reconcile(store, source, heads, only)
        orphans, orphans_kept = _orphans(
            store, source, heads, now or datetime.now(UTC), only=only, job=job
        )
    resets = tuple(item for item in _items_of(store, only) if item.foreign_record)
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
            named=named,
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
        failed=tuple(_write_failure(f.item, f.error) for f in rejections.failures),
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
        failed=tuple(_write_failure(f.item, f.error) for f in rejections.failures),
        rejections=rejections.found,
    )
    return CleanupRead(plan, live)


# ── The writes ────────────────────────────────────────────────────────────────

_GIT_OPERATION: Final[str] = "roadmap.stage"


@dataclass(frozen=True)
class StageApplied:
    """What a run wrote: the items it staged, the items it stopped on a group over the budget, and
    the items whose writes failed."""

    staged: tuple[int, ...] = ()
    stopped: tuple[int, ...] = ()
    failed: tuple[StageFailure, ...] = ()
    removed: tuple[int, ...] = ()
    returned: tuple[int, ...] = ()
    rejected: tuple[int, ...] = ()
    pulls: tuple[tuple[int, int], ...] = ()


def _git(cwd: Path, *args: str) -> str:
    """The output of `git <args>` in `cwd` for the stage job."""
    return git(cwd, *args, operation=_GIT_OPERATION)


def _lease(target: StageTarget) -> str | None:
    """The lease of the push of the plan commit. A re-stage takes over the pushed branch, so its
    push needs the commit that `stage.sha` records: a commit that a person or the fix-plan step
    pushed after the job read the branch refuses the push, and keeps the branch (#3387). Any other
    plan takes the tip that `prepare` finds (None)."""
    if target.replace_pull is None:
        return None
    recorded = target.item.job_record.get(StageRecordKey.SHA)
    if not recorded:
        raise _stage_error(
            MESSAGES.roadmap.stage_restage_no_sha.format(number=target.item.number), target
        )
    return recorded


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


def _update_pull(repo: str, pull: int, change: StagedChange) -> CreatedPull:
    """Set the title and the body of the draft pull request `pull` that the job replaces, and give
    it back with the labels it holds, so that the label steps judge the draft as the job made it
    (#3387). The job opens no second pull request, and a refused update keeps the branch, which
    holds the plan that a person may have read."""
    client = get_github_session().client
    labels = client.get_pull_status(repo, pull).labels
    client.update_pull(repo, pull, title=change.title, body=change.body)
    return CreatedPull(number=pull, html_url="", labels=labels)


def _published_pull(repo: str, source: Path, change: StagedChange, sha: str) -> CreatedPull:
    """The draft pull request of the pushed branch: the one that the target names, which the job
    updates, or a new draft (#3387)."""
    replaced = change.target.replace_pull
    if replaced is None:
        return _open_pull(repo, source, change, sha)
    return _update_pull(repo, replaced, change)


def _grouped_run_calls(trace: RunTrace) -> str:
    """Format `trace.tool_calls` grouped by run index and row (#5460)."""
    texts = MESSAGES.roadmap
    grouped: dict[int, tuple[str, list[ToolCallRecord]]] = {}
    for call in trace.tool_calls:
        if call.run_index not in grouped:
            grouped[call.run_index] = (call.row or "plan", [])
        grouped[call.run_index][1].append(call)
    sections: list[str] = []
    call_number = 0
    for run_index, (row, group_calls) in grouped.items():
        lines = []
        for call in group_calls:
            call_number += 1
            lines.append(
                texts.stage_comment_call.format(
                    index=call_number,
                    name=call.name,
                    argument=call.argument.replace("`", "'"),
                )
            )
        sections.append(
            texts.stage_comment_run_group.format(
                run_index=run_index, row=row, calls="\n".join(lines)
            )
        )
    return texts.stage_comment_calls.format(calls="\n\n".join(sections))


def run_report(trace: RunTrace) -> str:
    """The report of the plan runs of an item: the counts, each tool call grouped by run in order,
    and one line of the calls and the empty answers of each tool (#3240, #5460). It is empty for
    an item that was planned with one call, which made no run of the toolbox."""
    if not trace.requests:
        return ""
    texts = MESSAGES.roadmap
    if trace.tool_calls:
        listed = _grouped_run_calls(trace)
    else:
        listed = texts.stage_comment_no_calls.format(
            offered=sum(1 for tools in trace.offered if tools), requests=len(trace.offered)
        )
    counts = ", ".join(
        texts.stage_comment_tool_count.format(name=name, calls=made, empty=empty)
        for name, (made, empty) in trace.tool_counts().items()
    )
    return texts.stage_comment_run.format(
        requests=trace.requests,
        input_tokens=trace.input_tokens,
        output_tokens=trace.output_tokens,
        calls=listed,
    ) + (texts.stage_comment_tool_counts.format(counts=counts) if counts else "")


def _named_paths(change: StagedChange) -> list[str]:
    """The paths that the plan of `change` names: the reads and the changes of each group, once
    each, in the order of the groups (#3309)."""
    return list(
        dict.fromkeys(
            path
            for measured in change.groups
            for path in (*measured.group.reads, *measured.group.changes)
        )
    )


def _moved_section(moved: Sequence[MovedPath]) -> str:
    """The section of the comment that lists the named paths that the default branch changed after
    the base commit of the plan, each with its commits (#3309). It is empty when no path moved."""
    if not moved:
        return ""
    texts = MESSAGES.roadmap
    lines = "\n".join(
        texts.stage_comment_moved_path.format(
            path=entry.path, commits="; ".join(safe_text(commit) for commit in entry.commits)
        )
        for entry in moved
    )
    return f"{texts.stage_comment_moved}{lines}"


def _moved_for(checkout: Path, sha: str, change: StagedChange) -> tuple[MovedPath, ...]:
    """The named paths of `change` that the default branch changed after the base commit `sha`
    (#3309). The default branch is fetched for each item, just before its publish, so the
    comparison holds a commit that landed during the plans of the earlier items. A run with no
    base commit to compare reads no git."""
    if not sha:
        return ()
    default = default_branch(checkout, operation=_GIT_OPERATION)
    _git(checkout, "fetch", "-q", "origin", default)
    return tuple(moved_paths(checkout, sha, f"origin/{default}", _named_paths(change)))


def _warnings_section(warnings: Sequence[str]) -> str:
    """The section of the comment that lists warnings, or empty text for none (#3324)."""
    if not warnings:
        return ""
    lines = "\n".join(f"- {w}" for w in warnings)
    return MESSAGES.roadmap.stage_comment_warnings.format(warnings=lines)


def _notes(change: StagedChange, moved: Sequence[MovedPath] = ()) -> str:
    """The notes of the comment of a stage run: the facts of the run only (#6197). The named paths
    that moved first, then the report of the plan runs, the read of the open pull requests, the
    comments of the item that the request held whole, a validation that did not run, and the
    warnings (#3309, #3252, #6167). The plan-state comment holds the groups and the findings."""
    unvalidated = "" if change.validated else MESSAGES.roadmap.stage_comment_not_validated
    read = (
        MESSAGES.roadmap.stage_comment_overlaps.format(requests=change.pulls_requests)
        if change.pulls_requests
        else ""
    )
    if change.comments:
        read += MESSAGES.roadmap.stage_comment_item_comments.format(
            names=", ".join(change.comments)
        )
    warnings = _warnings_section(change.warnings)
    return _moved_section(moved) + run_report(change.trace) + read + unvalidated + warnings


def plan_state_text(change: StagedChange, pull: int) -> str:
    """The plan-state comment of `change` on its draft pull request `pull` (#6197): the branch,
    the groups with their tokens, the open findings of the last review, and every other finding of
    each review round as advice (#3264, #3153)."""
    advisory = tuple(finding for finding in change.findings if finding not in change.open_findings)
    return state_text(
        change.target.branch,
        pull,
        groups=groups_section(change.budget, change.groups),
        open_findings=change.open_findings,
        advisory=findings_section(advisory),
    )


def _restage_note(change: StagedChange) -> str:
    """The line of the comment that names the draft pull request whose plan the job replaced
    (#3387). It is empty for a branch that the job made."""
    replaced = change.target.replace_pull
    if replaced is None:
        return ""
    return MESSAGES.roadmap.stage_comment_restaged.format(pull=replaced)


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
        lease: str | None,
        identity: tuple[str, str],
    ) -> str: ...


def _stage_one(
    store: RoadmapStore,
    repo: str,
    source: Path,
    base: str,
    change: StagedChange,
    moved: Sequence[MovedPath],
    now: datetime,
    push: PlanPush = push_plan,
) -> int:
    """Push the plan commit and open the draft of one item, then record them, write the plan-state
    comment of the draft and post the comment of the run (#6197). The plan is written on the
    staged commit `base` (#3301) and goes onto the tip of the default branch as one commit, which
    the phases of `stage_phases` write and push from a new repository (#6704). A target that names
    a draft pull request replaces the plan of that draft on its branch: the job edits the state
    comment of that draft, and the comment of the run names the draft (#3387). The Status of the
    item stays as it is. `moved` is the named paths that the default branch changed after `base`
    (#3309). The intent mark `stage.pending`
    goes first, before the push, so that a later round finds the branch if the record write fails
    or the worker dies (#4051); the record clears it."""
    target = change.target
    source_warnings = _check_removal_references(source, target, change.files)
    if source_warnings:
        combined = tuple(dict.fromkeys((*change.warnings, *source_warnings)))
        change = replace(change, warnings=combined)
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
        lease=_lease(target),
        identity=(_git(source, "config", "user.name"), _git(source, "config", "user.email")),
    )
    pull = _published_pull(repo, source, change, sha)
    store.set_marks(
        target.item,
        {
            StageRecordKey.BRANCH: target.branch,
            StageRecordKey.PR: str(pull.number),
            StageRecordKey.SHA: sha,
            StageRecordKey.TEXT_HASH: body_hashes(target.item.body)[0],
            StageRecordKey.RESTAGE: (
                restage_record(target.item, pull.number)
                if target.replace_pull is not None
                else None
            ),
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
        },
    )
    label_note = _label_pull(store, pull.number, change.title)
    number = target.item.number
    write_state(store, repo, number, pull.number, plan_state_text(change, pull.number))
    store.comment(
        number,
        MESSAGES.roadmap.stage_comment_event.format(
            marker=CONST_ROADMAP_STAGE_COMMENT_MARKER,
            key=event_key(pull.number),
            pull=pull.number,
            notes=f"{_notes(change, moved)}{_restage_note(change)}{label_note}",
        ),
    )
    return pull.number


def _budget_question(stopped: OverBudget, worst: MeasuredGroup) -> OwnerQuestion:
    """The one owner question of a stop on the budget (#3077): split the group that is over it or
    raise the budget of the step, with the group and its tokens as the evidence."""
    texts = MESSAGES.roadmap
    title = safe_text(worst.group.title)
    return OwnerQuestion(
        marker=CONST_ROADMAP_STAGE_COMMENT_MARKER,
        question=texts.stage_owner_question.format(
            title=title, tokens=worst.tokens, budget=stopped.budget
        ),
        options=tuple(
            QuestionOption(text=text, result=result)
            for text, result in texts.stage_owner_question_options.items()
        ),
        recommendation=texts.stage_owner_question_recommendation,
        evidence=(
            texts.stage_owner_question_evidence.format(
                title=title, tokens=worst.tokens, url=stopped.target.item.url
            ),
        ),
    )


def _stop_on_budget(store: RoadmapStore, stopped: OverBudget) -> None:
    """Ask the owner whether to split the group that is still over the budget or raise its budget,
    then record the question: the job leaves the item alone until a person answers. The frame is
    the one comment of the stop, so the step asks one question and ends (#3077). The comment goes
    first, so a failed write never leaves a record that no one was told about."""
    worst = stopped.worst
    texts = MESSAGES.roadmap
    number = stopped.target.item.number
    question = _budget_question(stopped, worst)
    store.comment(number, question.render())
    store.set_marks(
        stopped.target.item,
        {
            StageRecordKey.NEEDS_SPLIT: texts.stage_needs_split_group.format(
                title=worst.group.title, tokens=worst.tokens
            ),
            StageRecordKey.FILE_CAP: str(CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS),
            StageRecordKey.FAILED_AT: None,
            StageRecordKey.FAILED_ERROR: None,
            StageRecordKey.FAILED_DETAIL: None,
            StageRecordKey.FAILED_STEP: None,
            StageRecordKey.FAILED_CLASS: None,
            StageRecordKey.PENDING: None,
            OwnerQuestionRecordKey.HASH: question.hash,
            OwnerQuestionRecordKey.TEXT: question.question,
            OwnerQuestionRecordKey.ANSWER: None,
        },
    )


def _write_failure(item: Item, exc: DevOpsCLIError) -> StageFailure:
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
    pipeline can resume on it."""
    kept_orphan = (
        not removal.gone and removal.orphan and removal.item.status == CONST_ROADMAP_STATUS_READY
    )
    if not removal.gone:
        if removal.pull is not None:
            get_github_session().client.close_pull(repo, removal.pull)
        if not kept_orphan:
            _delete_rejected_branch(source, removal.branch, removal.tip)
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
        store.comment(rejection.number, rejection.comment)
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


_STOP_THE_RUN: tuple[type[DevOpsCLIError], ...] = (GitHubUnauthenticatedError, ServiceStoppingError)


def write_each(
    writes: Iterable[tuple[Item, Callable[[], None]]],
    done: list[int],
    failed: list[StageFailure],
    *,
    also_stop: tuple[type[DevOpsCLIError], ...] = (),
) -> None:
    """Run each write. A write that fails adds a `StageFailure` and the next write still runs.
    Rejected GitHub credentials and the stop of the Service stop the run (#2753), and so does
    each class in `also_stop`. The row `watch` runs its pull requests the same way (#2865).
    An item that is no issue of the repository now is left out: its write is neither done nor
    failed, and the store dropped its record and logged it (#7337)."""
    stop = (*_STOP_THE_RUN, *also_stop)
    for item, write in writes:
        try:
            write()
        except stop:
            raise
        except GitHubNotAnIssueError as gone:
            if gone.number != item.number:
                failed.append(_write_failure(item, gone))
        except DevOpsCLIError as exc:
            failed.append(_write_failure(item, exc))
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
    """Return the item to New with the probe evidence in a comment, and record the next step (#3406,
    #3416). The body says that a class field is absent, or the plan claims a check that the staging
    commit defines."""
    texts = MESSAGES.roadmap
    item = premise.target.item
    if premise.kind == PremiseKind.MISSING_CHECK:
        comment_text = texts.stage_returned_claim.format(evidence=" ".join(premise.evidence))
        next_step = NextStep.RETRY.value
    else:
        comment_text = texts.stage_returned_premise.format(evidence=" ".join(premise.evidence))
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
    others go on; rejected GitHub credentials stop the run. Each item that failed, in the plan or
    in a write, gets the time and the error class in its job record, and the job leaves it for
    the wait of its failure class (#3493, #4060). The stop of the Service stops the run too, but it is
    no failed item: the failures before it are recorded, and the run ends with the stop (#2753).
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
        self._stopped: list[int] = []
        self._failed: list[StageFailure] = []
        self._pulls: dict[int, int] = {}

    def applied(self) -> StageApplied:
        """What the round wrote so far."""
        return StageApplied(
            tuple(self._staged),
            tuple(self._stopped),
            tuple(self._failed),
            tuple(self._removed),
            tuple(self._returned),
            tuple(self._rejected),
            tuple(sorted(self._pulls.items())),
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
        result: StagedChange | OverBudget | Blocked | FalsePremise | StageFailure,
    ) -> None:
        """Write the result of one selected item: its rejection, if a person rejected its plan,
        then the branch and the draft pull request of a change, the stop on the budget, the return
        for open blockers, the return for a false premise, or the record of a failure."""
        with self._recording((result,) if isinstance(result, StageFailure) else ()):
            try:
                self._settle(target.item, result)
            except GitHubNotAnIssueError as gone:
                gone.require_issue(target.item.number)

    def _settle(
        self,
        item: Item,
        result: StagedChange | OverBudget | Blocked | FalsePremise | StageFailure,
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
        elif isinstance(result, OverBudget):
            write_each(
                [(item, partial(_stop_on_budget, store, result))], self._stopped, self._failed
            )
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

    def _stage(self, change: StagedChange) -> None:
        with observe_step(self._repo, _ROW, StepName.APPLY):
            moved = _moved_for(self._source, self._sha, change)
            now = self._now or datetime.now(UTC)
            pull_number = _stage_one(
                self._store, self._repo, self._source, self._sha, change, moved, now, self._push
            )
        self._pulls[change.target.item.number] = pull_number

    @contextmanager
    def _recording(self, planned: Iterable[StageFailure]) -> Iterator[None]:
        """Record the failures of the plan and the failures of the writes made in the block. The
        stop of the Service leaves its own write undone, so the failures that came before are
        recorded first and the stop goes on (#2753). Rejected credentials record nothing."""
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
    """How a run handled an item, as `devops_cli_roadmap_stage_total` labels it."""

    STAGED = "staged"
    NEEDS_SPLIT = "needs_split"
    FAILED = "failed"
    DEGENERATE = "degenerate"
    SKIPPED = "skipped"


def stage_results(plan: StagePlan, applied: StageApplied) -> dict[int, StageResult]:
    """The result of each item a run handled, by issue number. A write that failed moves its item
    from staged or needs_split to failed, so an item has one result (#2659). An item staged with
    an open finding is a failed attempt, so the round counts no staged plan (#3264)."""
    results = dict.fromkeys((left.number for left in plan.left_out), StageResult.SKIPPED)
    results |= dict.fromkeys(applied.staged, StageResult.STAGED)
    results |= dict.fromkeys(applied.stopped, StageResult.NEEDS_SPLIT)
    results |= dict.fromkeys(applied.returned, StageResult.SKIPPED)
    results |= dict.fromkeys(applied.rejected, StageResult.SKIPPED)
    results |= {
        failure.number: StageResult.DEGENERATE if failure.degenerate else StageResult.FAILED
        for failure in (*plan.failed, *applied.failed)
    }
    open_items = {change.target.item.number for change in plan.ready if change.open_findings}
    results |= dict.fromkeys(
        (number for number in applied.staged if number in open_items), StageResult.FAILED
    )
    return results


def skipped_reasons(plan: StagePlan, applied: StageApplied) -> dict[int, tuple[LeftOutKind, str]]:
    """The kind and the text of the reason of each item that `stage_results` counts as skipped
    (#4521): the reason of the selection, or the write that returned or rejected the item."""
    reasons = {left.number: (left.kind, left.reason) for left in plan.left_out}
    reasons |= {number: (LeftOutKind.RETURNED, "") for number in applied.returned}
    reasons |= {number: (LeftOutKind.REJECTED, "") for number in applied.rejected}
    return {
        number: reasons.get(number, (LeftOutKind.OTHER, ""))
        for number, result in stage_results(plan, applied).items()
        if result is StageResult.SKIPPED
    }


def emit_stage_results(
    plan: StagePlan, applied: StageApplied, repo: str = "", *, attempt_lines: bool = True
) -> None:
    """Add 1 to `devops_cli_roadmap_stage_total` for each item of a run that wrote, by repository,
    result and the kind of the reason of a skipped item (#2659, #3069, #4521), and log the reason
    of a skipped item when its kind changes. A plan with no write counts nothing. Each item that
    the round tried, all but the skipped ones, logs one result line with its counts (#4845). With
    `attempt_lines` False, the caller logs these lines later with `log_stage_attempts`, as the
    stage Job does after its check-in (#5556)."""
    results = stage_results(plan, applied)
    reasons = skipped_reasons(plan, applied)
    for number, result in results.items():
        kind = reasons[number][0] if number in reasons else LeftOutKind.NONE
        emit(ROADMAP_STAGE_TOTAL, 1, {"result": result.value, "reason": kind.value, "repo": repo})
    log_left_out(repo, reasons, results)
    if attempt_lines:
        _log_attempts(plan, applied, results, repo)


def log_stage_attempts(plan: StagePlan, applied: StageApplied, repo: str = "") -> None:
    """Log the result line of each item that the run tried, all but the skipped ones (#4845)."""
    _log_attempts(plan, applied, stage_results(plan, applied), repo)


def _log_attempts(
    plan: StagePlan, applied: StageApplied, results: Mapping[int, StageResult], repo: str
) -> None:
    """Log the result line of each item that the round tried, by item number. The class
    is the class of the failure of the item; an item staged with an open finding has a defect of
    its plan (#3264)."""
    classes = {failure.number: failure.failure_class for failure in (*plan.failed, *applied.failed)}
    attempts = {attempt.number: attempt for attempt in plan.attempts}
    pulls = dict(applied.pulls)
    for number, result in sorted(results.items()):
        if result is StageResult.SKIPPED:
            continue
        failure = classes.get(number)
        if failure is None and result is StageResult.FAILED:
            failure = FailureClass.PLAN_DEFECT
        counts = dict(attempts.get(number, StageAttempt(number)).counts())
        if result is StageResult.STAGED and number in pulls:
            counts["plan"] = pulls[number]
        log_job_result(
            RoadmapJob.STAGE,
            repo,
            number,
            result.value,
            failure=failure,
            counts=counts,
        )


# ── The report ────────────────────────────────────────────────────────────────


def _section(heading: str, lines: Sequence[str]) -> list[str]:
    return ["", heading, *lines] if lines else []


def render_stage_plan(plan: StagePlan) -> str:
    """The plan as the report of the command: the items to stage with their groups, the items
    stopped on the budget, those left out and those that failed, and the staged branches to
    remove or to keep."""
    texts = MESSAGES.roadmap
    lines = [
        texts.stage_title.format(repo=plan.repo),
        texts.stage_budget.format(budget=plan.budget),
    ]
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
            count=len(c.groups),
            largest=max(g.tokens for g in c.groups),
            note="" if c.validated else texts.stage_unvalidated,
        )
        for c in plan.ready
    ]
    over = [
        texts.stage_over_line.format(
            number=o.target.item.number,
            title=o.target.item.title,
            group=o.worst.group.title,
            tokens=o.worst.tokens,
        )
        for o in plan.over_budget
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
    lines += _section(texts.stage_heading_over, over)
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
        (
            texts.stage_returned_claim_line
            if p.kind == PremiseKind.MISSING_CHECK
            else texts.stage_returned_premise_line
        ).format(number=p.target.item.number, title=p.target.item.title)
        for p in plan.premise
    ]
    lines += _section(texts.stage_heading_returned, returned)
    lines += _section(texts.stage_heading_rejected, rejected)
    lines += _section(texts.stage_heading_failed, failed)
    lines += _section(texts.stage_heading_removals, removals)
    lines += _section(texts.stage_heading_kept, kept)
    lines += _section(texts.stage_heading_resets, resets)
    if not (ready or over or left or failed or removals or kept or returned or rejected or resets):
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
    "OverBudget",
    "PlanPush",
    "PlannedQueue",
    "PremiseKind",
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
    "plan_state_text",
    "priority_order",
    "raise_for_failed",
    "read_cleanup_round",
    "read_stage_round",
    "read_stage_selection",
    "render_stage_plan",
    "select_stageable",
    "skipped_reasons",
    "stage_results",
    "task_window",
    "unmatched_items",
    "walk_named",
    "write_each",
]
