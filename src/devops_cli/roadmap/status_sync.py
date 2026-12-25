"""The Status label of an item, and the one writer that every job uses for it (#2920, #5018).

An item is New while it waits for refine, Ready while it waits for a plan, Planned once its plan is
on the default branch, In Progress while a runner Job, an open pull request or the claim of an agent
works on it, In Review once that pull request is ready for review or the implement Job ended at
its draft (#6559), and Blocked while a stop is on record. `derive_status` is the one function that maps the facts of an item to that Status.

**The one writer.** `write_status` derives the Status from the facts that its caller gives, writes
the label with the family replace of the store (`set_field`) only when it differs, and reads the
issue again after the write. A label that another writer changed in between raises
`RoadmapStatusLostError`, so a lost write is never silent. When the label is equal, it writes only
the marks and the body of its caller. The store refuses either write with `RoadmapItemChangedError`
when someone changed the Status since the caller read the item (ADR 0042, #5114). A dry run
returns the would-be write and sends no request. Every job writes the Status through it: the rows `stage`, `watch` and
`implement`, the runner Job (In Progress, In Review and Blocked), the Job report and the clear rules
of a stop, refine, repair, intake, `devops roadmap return`, the claim of
`devops repos worktrees add`, the release of an agent claim (`claim.py`), and `devops pr create` and
`devops pr ready` (`pull_status.py`). No other module writes a Status label: a structural test holds
that. The writer holds no guard of its own: each caller decides whether the item is its to write.

**What the sweep writes.** `sync_status` writes the derived Status only for an open item, and only
when the label equals the Status that a job last recorded. A label that a person set, or added next
to the recorded one, has another value than the record, so it stays (ADR 0042). The sweep works from
the cached listing of its round, which may be minutes old. So `sync_status` reads the issue again
just before it writes, and skips an item that changed or closed since the cached read: the next
round decides again. An item that is New or Blocked is never written by the sweep: a person, the
runner Job or the tools of a pull request set those, and the Service must not turn them back. An
item in In Progress or In Review with no owner, no Job and no open pull request goes back to Ready
or Planned (#8937). The recorded plan pull request of a staged item is no work on the item, so it
neither moves the item to In Progress nor holds it there while it is open (#11405, #11547). It is
work on an item in In Review, and on an item in In Progress whose implement run works on the branch
of the plan or ended with its draft there. The same function, `work_is_open`, gives the open pull request fact of the release of a
claim, for the Status that the claim replaced.

**What a closed issue holds.** A closed issue is done, so it holds no `status/*` and no `owner/*`
label (ADR 0042). `clear_closed_issues` removes them: each round of the row `implement` calls it, and
the trigger of an `issues.closed` delivery makes that row due (#4660). It sends one label removal
for each such label and keeps every other label. It reads the issue again first, so an issue that a
person reopened since the listing keeps its labels. No file in the repository takes part.

**The facts.** The plan is merged when the change folder of the item is on the default branch,
active or archived (`planned.py`), or when its recorded stage pull request is merged. A Job holds
the item while the record holds `implement.job` and no `implement.job_state`. A stop is on record
while `implement.stopped` holds a step.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_STATUS_BLOCKED,
    CONST_ROADMAP_STATUS_IN_PROGRESS,
    CONST_ROADMAP_STATUS_IN_REVIEW,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_STATUS_PLANNED,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.exceptions import GitHubRateLimitError
from devops_cli.exceptions.roadmap import RoadmapStatusLostError
from devops_cli.git.branch_form import issue_of_branch
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stores.store import (
    GitHubState,
    ImplementRecordKey,
    ImplementResult,
    Item,
    ItemField,
    OpenPull,
    RecordedPlan,
    RoadmapStore,
    family_prefix,
    item_of,
    recorded_plan,
)

if TYPE_CHECKING:
    from devops_cli.roadmap.planned import PlannedChanges
    from devops_cli.roadmap.stage.stage import StageFailure

logger = logging.getLogger(__name__)

# The Statuses that the Service writes from: no other Status is ever replaced.
_WRITTEN_FROM = frozenset({CONST_ROADMAP_STATUS_READY, CONST_ROADMAP_STATUS_PLANNED})
# Delivery Statuses synced back when an unowned PR closed unmerged and no open PR or Job holds
# the Item (#8937). Kept separate from `_WRITTEN_FROM` / `owns_status` so refine stays unchanged.
_DELIVERY_STATUSES = frozenset({CONST_ROADMAP_STATUS_IN_PROGRESS, CONST_ROADMAP_STATUS_IN_REVIEW})
# The results of an implement run that ended and delivered nothing on its branch.
_ENDED_WITH_NO_DELIVERY = frozenset(
    {ImplementResult.STOPPED, ImplementResult.YIELDED, ImplementResult.SKIPPED}
)
# The label families that a closed issue does not hold (ADR 0042).
_CLOSED_CLEARS: Final[tuple[str, ...]] = (
    family_prefix(ItemField.STATUS),
    family_prefix(ItemField.OWNER),
)


@dataclass(frozen=True)
class StatusFacts:
    """What decides the Status of an item: it waits for refine (`needs_refine`: intake filed it,
    or a job returned it), a pull request that delivers it is ready for review, or is the draft at
    which the implement Job ended (`pull_ready`, #6559), or is open (`pull_open`), an agent claimed
    it for a worktree (`agent_claimed`, #4685), a runner Job holds it, a stop is on record, its plan
    is on the default branch."""

    plan_merged: bool = False
    job_active: bool = False
    stopped: bool = False
    pull_open: bool = False
    pull_ready: bool = False
    needs_refine: bool = False
    agent_claimed: bool = False


def derive_status(facts: StatusFacts) -> str:
    """The Status of an item with `facts`: New while it waits for refine, else In Review while its
    pull request is ready for review or is the draft at which the implement Job ended, else In
    Progress while a Job holds it, its pull request is open or an agent claimed it, else Blocked
    while a stop is on record, else Planned when the plan is merged, else Ready. The one function
    that rows and filters use."""
    if facts.needs_refine:
        return CONST_ROADMAP_STATUS_NEW
    if facts.pull_ready:
        return CONST_ROADMAP_STATUS_IN_REVIEW
    if facts.job_active or facts.pull_open or facts.agent_claimed:
        return CONST_ROADMAP_STATUS_IN_PROGRESS
    if facts.stopped:
        return CONST_ROADMAP_STATUS_BLOCKED
    return CONST_ROADMAP_STATUS_PLANNED if facts.plan_merged else CONST_ROADMAP_STATUS_READY


@dataclass(frozen=True)
class StatusWrite:
    """What `write_status` did to item `number`, or in a dry run would do: the Status label that
    the item held (`before`) and the derived Status."""

    number: int
    before: str | None
    status: str
    dry_run: bool = False

    @property
    def changes(self) -> bool:
        """Whether the label differs from the derived Status, so a run writes it."""
        return self.before != self.status

    @property
    def written(self) -> bool:
        """Whether the label write was sent: it differs, and this is no dry run."""
        return self.changes and not self.dry_run


def write_status(
    store: RoadmapStore,
    item: Item,
    facts: StatusFacts,
    *,
    dry_run: bool = False,
    marks: Mapping[Any, str | int | None] | None = None,
    body: str | None = None,
) -> StatusWrite:
    """Write the Status that `facts` give on `item`, the one writer of a Status label. The label
    is written only when it differs from the Status that `item` holds, with `marks` and `body` in
    the same write; the issue is then read again, and a label that is not the written Status
    raises `RoadmapStatusLostError`. When the label is equal, `marks` and `body` are written
    alone, with no read after the write. Both writes raise `RoadmapItemChangedError` and write
    nothing when someone changed the Status since `item` was read: the caller decided on that
    read (ADR 0042, #5114). A dry run sends no request and returns the would-be write."""
    done = StatusWrite(item.number, item.status, derive_status(facts), dry_run=dry_run)
    if dry_run:
        return done
    if done.changes:
        store.set_field(item, ItemField.STATUS, done.status, marks=marks, body=body)
        _read_back(store, done)
    elif marks or body is not None:
        store.set_marks(item, marks or {}, body=body, unchanged=ItemField.STATUS)
    return done


def _read_back(store: RoadmapStore, done: StatusWrite) -> None:
    """Read the issue of `done` again, and raise when its label is not the written Status. The
    read is of the issue, not of the Item: intake writes New before the Priority that makes the
    issue an Item."""
    # Fresh read: check a Status write against GitHub, not against the entry.
    back = store.issue(done.number, fresh=True)
    found = item_of(back).status if back is not None else None
    if found == done.status:
        return
    texts = MESSAGES.roadmap
    raise RoadmapStatusLostError(
        texts.status_write_lost.format(
            number=done.number, status=done.status, found=found or texts.status_write_lost_none
        ),
        details={"number": done.number, "status": done.status, "found": found},
    )


def job_holds(item: Item) -> bool:
    """Whether a runner Job holds the item: the record names a Job that no round reported."""
    record = item.job_record
    return bool(record.get(ImplementRecordKey.JOB)) and not record.get(ImplementRecordKey.JOB_STATE)


def plan_merged(item: Item, planned: PlannedChanges) -> bool:
    """Whether the change folder of `item` is on the default branch, active or archived."""
    return item.number in planned.active or item.number in planned.archived


def owns_status(item: Item) -> bool:
    """Whether the Service may write the Status of `item`: it is open, holds Ready or Planned, and
    its label is the Status that a job last recorded, so no person changed it since."""
    return (
        item.state is GitHubState.OPEN
        and item.status in _WRITTEN_FROM
        and item.job_record.get(ItemField.STATUS) == item.status
    )


def owns_sync_status(item: Item) -> bool:
    """Whether a Status sync (`watch` row or `sync_statuses`) may write the Status of `item`:
    either `owns_status` holds, or `item` is open in In Progress or In Review with a job-recorded
    Status, no owner claim, and no running Job (#8937)."""
    if owns_status(item):
        return True
    return (
        item.state is GitHubState.OPEN
        and item.status in _DELIVERY_STATUSES
        and item.job_record.get(ItemField.STATUS) == item.status
        and item.owner is None
        and not job_holds(item)
    )


def facts_of(item: Item, *, plan_merged: bool, pull_open: bool = False) -> StatusFacts:
    """The facts of `item`. `plan_merged` comes from the caller, which knows the default branch or
    the stage pull request. A stop is on record while `implement.stopped` holds a step (ignored
    when recovering an unowned delivery status, which moves strictly to Ready or Planned)."""
    stopped = (
        False
        if item.status in _DELIVERY_STATUSES
        else bool(item.job_record.get(ImplementRecordKey.STOPPED))
    )
    return StatusFacts(
        plan_merged=plan_merged,
        job_active=job_holds(item),
        stopped=stopped,
        pull_open=pull_open,
    )


def sync_status(store: RoadmapStore, item: Item, facts: StatusFacts) -> str | None:
    """Write the Status that `facts` give, when the Service owns the sync Status of `item` and the
    derived Status differs. An item in In Progress or In Review with an open pull request keeps
    its label. The issue is read again first: an item that a person or another lane changed, or that
    closed, since `item` was read is left for the next round. The Status written, or None when
    nothing was written."""
    if not owns_sync_status(item):
        return None
    if item.status in _DELIVERY_STATUSES and facts.pull_open:
        return None
    status = derive_status(facts)
    if status == item.status:
        return None
    # Fresh read: keep a change of a person or another lane before this write.
    current = store.item(item.number, fresh=True)
    if current is None or current.status != item.status or not owns_sync_status(current):
        return None
    return write_status(store, current, facts).status


@dataclass(frozen=True)
class StatusSynced:
    """What a sweep did: the numbers of the items it wrote, and the items it could not."""

    changed: tuple[int, ...] = ()
    failed: tuple[StageFailure, ...] = ()


def work_is_open(item: Item, pulls: Iterable[OpenPull], *, status: str | None = None) -> bool:
    """Whether an open pull request of `pulls` works on `item`: its branch names the item, and it
    is not the recorded plan draft of an item that waits for its implement Job (#11405, #11547).
    `status` is the Status to judge by, when it is not the present one: the release of a claim gives
    the Status that the claim replaced. Sends no request."""
    plan = recorded_plan(item)
    if plan is not None and _plan_is_work(item, plan, status or item.status):
        plan = None
    return any(
        issue_of_branch(pull.head_ref) == item.number
        and not (plan is not None and plan.is_pull(pull.number, pull.head_ref))
        for pull in pulls
    )


def _plan_is_work(item: Item, plan: RecordedPlan, status: str | None) -> bool:
    """Whether the recorded plan pull request works on an item in `status`: in In Review, and in In
    Progress while an implement run works on the branch of the plan or ended with its draft there.
    `prepare` records that branch (`implement.branch`) and clears `implement.result`, also in a run
    that a person started with the command. The record keeps the branch after the run ends."""
    if status == CONST_ROADMAP_STATUS_IN_REVIEW:
        return True
    return (
        status == CONST_ROADMAP_STATUS_IN_PROGRESS
        and item.job_record.get(ImplementRecordKey.BRANCH) == plan.branch
        and item.job_record.get(ImplementRecordKey.RESULT) not in _ENDED_WITH_NO_DELIVERY
    )


def _sync_one(
    store: RoadmapStore,
    item: Item,
    merged: bool,
    written: dict[int, str],
    pulls: Iterable[OpenPull],
) -> None:
    work_open = work_is_open(item, pulls)
    if work_open and item.status in _WRITTEN_FROM:
        # Fresh read: read the plan draft that a stage job wrote after the listing.
        # The stage job can record its plan draft after the sweep listed the item.
        current = store.item(item.number, fresh=True)
        work_open = current is not None and work_is_open(current, pulls)
    status = sync_status(store, item, facts_of(item, plan_merged=merged, pull_open=work_open))
    if status is not None:
        written[item.number] = status


def sync_statuses(store: RoadmapStore, *, repo: str, planned: PlannedChanges) -> StatusSynced:
    """Set the Status of each item of `repo` that the sync owns, from the plans on the default
    branch, open pull requests, and the record. An item that fails does not stop the others; a
    rate limit and each error of `STOP_THE_RUN` stop the sweep. A sweep reads an issue again only
    when its listing asks for another Status, and writes only an item whose Status it changes."""
    # `stage.py` imports this module for its Status writes, so the loop of its writes is imported
    # only when a sweep runs: an import at the top would make a cycle.
    from devops_cli.roadmap.stage.stage import write_each

    written: dict[int, str] = {}
    failed: list[StageFailure] = []
    candidates = [item for item in store.items() if owns_sync_status(item)]
    delivery = any(item.status in _DELIVERY_STATUSES for item in candidates)
    pulls = store.open_pulls() if delivery else []
    writes = [
        (item, partial(_sync_one, store, item, plan_merged(item, planned), written, pulls))
        for item in candidates
    ]
    write_each(writes, [], failed, also_stop=(GitHubRateLimitError,))
    logger.info(
        "The Status sweep of %s wrote %d item(s) and failed for %d", repo, len(written), len(failed)
    )
    return StatusSynced(tuple(written), tuple(failed))


def closed_issue_clears(labels: Iterable[str]) -> tuple[str, ...]:
    """The labels of `labels` that a closed issue does not hold: each `status/*` and each
    `owner/*` label, compared in lower case as the store reads a label."""
    return tuple(label for label in labels if label.lower().startswith(_CLOSED_CLEARS))


def clear_closed_labels(store: RoadmapStore, number: int) -> None:
    """Remove each `status/*` and each `owner/*` label of issue `number`, with one label removal
    request for each, and keep every other label. The issue is read again first: an issue that is
    open, or gone, keeps its labels."""
    # Fresh read: keep the labels of an issue that is open or gone.
    issue = store.issue(number, fresh=True)
    if issue is None or issue.state is not GitHubState.CLOSED:
        return
    for label in closed_issue_clears(issue.labels):
        store.unlabel_issue(number, label)


@dataclass(frozen=True)
class ClosedCleared:
    """What a clear of the closed issues did: the numbers of the issues it read again, and the
    issues it could not clear."""

    cleared: tuple[int, ...] = ()
    failed: tuple[StageFailure, ...] = ()


def clear_closed_issues(store: RoadmapStore, *, repo: str) -> ClosedCleared:
    """Remove the `status/*` and `owner/*` labels of each closed issue of `repo` that holds one,
    an Item or not (#4660). The listing of the store gives the issues, so a clear sends no read
    for an issue that holds no such label. An issue that fails does not stop the others; a rate
    limit and each error of `STOP_THE_RUN` stop the clear."""
    from devops_cli.roadmap.stage.stage import write_each

    cleared: list[int] = []
    failed: list[StageFailure] = []
    writes = [
        (item_of(issue), partial(clear_closed_labels, store, issue.number))
        for issue in store.issues()
        if issue.state is GitHubState.CLOSED and closed_issue_clears(issue.labels)
    ]
    write_each(writes, cleared, failed, also_stop=(GitHubRateLimitError,))
    if writes:
        logger.info(
            "The clear of the closed issues of %s read %d issue(s) and failed for %d",
            repo,
            len(cleared),
            len(failed),
        )
    return ClosedCleared(tuple(cleared), tuple(failed))


__all__ = [
    "ClosedCleared",
    "StatusFacts",
    "StatusSynced",
    "StatusWrite",
    "clear_closed_issues",
    "clear_closed_labels",
    "closed_issue_clears",
    "derive_status",
    "facts_of",
    "job_holds",
    "owns_status",
    "owns_sync_status",
    "plan_merged",
    "sync_status",
    "sync_statuses",
    "work_is_open",
    "write_status",
]
