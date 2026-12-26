"""The roadmap step `cleanup`: delete the branches that no unit of work holds (#5026).

The `cleanup` row of the status lane runs it, and `devops roadmap step cleanup` runs the same
code. The step calls no model. It makes one read of the branches of `origin`, then judges:

- **Orphan.** A branch that an open item names in its `stage.pending` mark, when the mark is at
  least `CONST_ROADMAP_STAGE_ORPHAN_AGE_SECONDS` old, the item has no pull request and no stage Job
  holds the item. A younger mark stays and the result line names it as too young. A Ready item
  keeps its orphan branch for the adopt of #5499; the step only closes its draft.
- **Closed item.** The staged branch that the record of a closed item names, and any other branch
  of the form `type/number-slug` of a closed item that only the identity of the clone wrote to.
- **Not Ready.** An empty branch (no commit past the default branch) of an open item that is not
  Ready.
- **Closed plan branch.** The recorded plan branch of an open item whose Status is neither New nor
  Ready, when the recorded plan pull request is closed with no merge, the tip of the branch is the
  head of that pull request, only the identity of the clone wrote to the branch, and no open pull
  request has the branch as its head. It deletes the branch only: it changes no Status, posts no
  comment and keeps the record of the plan. A branch whose tip is not the head of the pull request
  stays, and `stage.kept_tip` holds the tip, so a later tick reads the pull request only for
  another tip.
- **Rejected plan.** A plan pull request that a person closed with no merge. The step judges it
  one time: it writes `stage.rejected` and clears the keys of the plan, so a later tick finds no
  staged plan to read.

Each delete is `git push --force-with-lease=refs/heads/<branch>:<sha> origin :refs/heads/<branch>`
against the commit that the read judged, so a commit that someone pushed since keeps the branch.
A branch that an open pull request names as its head, and a branch that another author wrote to,
stay. The step also sends the gauge `devops_cli_roadmap_issue_branches` for each issue that has a
branch, which the alert `RoadmapIssueTwoBranches` reads.

Without `confirm` the step reads and plans, and writes nothing. The stage row of the Service only
plans: it calls none of this (`read_stage_round(cleanup=False)`).
"""

from __future__ import annotations

import json
import logging
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from functools import partial
from typing import TYPE_CHECKING, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_STAGE_ORPHAN_AGE_SECONDS,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.exceptions import DevOpsCLIError, GitHubRateLimitError, GitOperationError
from devops_cli.git.branch_form import parse_branch
from devops_cli.git.worktree_add import read_remote_heads, remote_tips
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.clone_git import git, remote_head_exists
from devops_cli.roadmap.planned import read_planned_changes
from devops_cli.roadmap.refine.refine import inspect_checkout
from devops_cli.roadmap.stage.stage import (
    STOP_THE_RUN,
    Removal,
    StageFailure,
    StageWriter,
    foreign_commits,
    raise_for_failed,
    read_cleanup_round,
    write_each,
    write_failure,
)
from devops_cli.roadmap.stage.stage_pending import recorded_pending
from devops_cli.roadmap.stage.stage_rejected import closed_plan_status
from devops_cli.roadmap.stores.store import (
    GitHubState,
    ImplementRecordKey,
    StageRecordKey,
    recorded_plan,
)
from devops_cli.telemetry.instruments import ROADMAP_ISSUE_BRANCHES, emit

if TYPE_CHECKING:
    from pathlib import Path

    from devops_cli.roadmap.planned import PlannedChanges
    from devops_cli.roadmap.stage.stage import StagePlan
    from devops_cli.roadmap.stores.store import Item, RoadmapStore

logger = logging.getLogger(__name__)

_OPERATION = "roadmap.cleanup"
# The errors that stop the round and not only an item, as in the rule of a rejected plan.
_STOPS: Final[tuple[type[DevOpsCLIError], ...]] = (*STOP_THE_RUN, GitHubRateLimitError)

_sent_issue_branches: dict[str, set[int]] = {}
"""The issues that the last round of each repository sent a branch count for, in this process, by
repository. An issue that has no branch now gets 0 once, so `last_over_time` stops counting it."""


class CleanupAction(StrEnum):
    """What the step did with one branch or one plan pull request."""

    DELETED = "deleted"
    REFUSED = "refused"
    PLANNED = "planned"
    KEPT = "kept"
    TOO_YOUNG = "too_young"
    LIVE = "live"
    REJECTED = "rejected"
    FAILED = "failed"


@dataclass(frozen=True)
class CleanupLine:
    """The step's decision on one branch of one item."""

    action: CleanupAction
    issue: int
    branch: str | None
    reason: str = ""


@dataclass(frozen=True)
class CleanupResult:
    """The result line of the step (`job` `cleanup`): one line for each decision."""

    repo: str
    status: str
    lines: tuple[CleanupLine, ...] = ()
    failed: tuple[int, ...] = field(default=())

    def count(self, action: CleanupAction) -> int:
        """How many decisions have `action`."""
        return sum(1 for line in self.lines if line.action is action)

    def to_json(self) -> str:
        """The one JSON result line of the step."""
        return json.dumps(
            {
                "job": "cleanup",
                "repo": self.repo,
                "status": self.status,
                "counts": {
                    action.value: count
                    for action in CleanupAction
                    if (count := self.count(action)) > 0
                },
                "branches": [
                    {
                        "action": line.action.value,
                        "issue": line.issue,
                        "branch": line.branch,
                        "reason": line.reason,
                    }
                    for line in self.lines
                ],
            },
            sort_keys=True,
        )


def dry_run_result(repo: str) -> CleanupResult:
    """The result of a dry run: no read, no request, no write."""
    return CleanupResult(repo, "dry_run")


def _emit_issue_branches(repo: str, tips: dict[str, str]) -> None:
    """Send the count of the branches of each issue, and 0 once for each issue that the last round
    of this repository counted and this one lacks."""
    counts = Counter(parts.issue for branch in tips if (parts := parse_branch(branch)) is not None)
    for gone in _sent_issue_branches.get(repo, set()) - set(counts):
        emit(ROADMAP_ISSUE_BRANCHES, 0.0, {"repo": repo, "issue": str(gone)})
    for issue, count in counts.items():
        emit(ROADMAP_ISSUE_BRANCHES, float(count), {"repo": repo, "issue": str(issue)})
    _sent_issue_branches[repo] = set(counts)


def _young_marks(items: list[Item], tips: dict[str, str], now: datetime) -> list[CleanupLine]:
    """The open items whose `stage.pending` mark names a pushed branch and is younger than the age
    limit, with no pull request in the record: the orphan rule leaves them alone."""
    limit = timedelta(seconds=CONST_ROADMAP_STAGE_ORPHAN_AGE_SECONDS)
    lines: list[CleanupLine] = []
    for item in items:
        pending = recorded_pending(item)
        if (
            pending is None
            or item.state is not GitHubState.OPEN
            or item.job_record.get(StageRecordKey.PR)
            or pending.branch not in tips
            or now - pending.time >= limit
        ):
            continue
        lines.append(
            CleanupLine(CleanupAction.TOO_YOUNG, item.number, pending.branch, "the mark is young")
        )
    return lines


def _is_app_only_branch(source: Path, branch: str) -> bool:
    """Whether `origin/<branch>` holds only the clone identity's commits; False if gone (#8895)."""
    try:
        return foreign_commits(source, branch) == 0
    except GitOperationError:
        if not remote_head_exists(source, branch, operation=_OPERATION):
            return False
        raise


def _closed_plan_branches(
    store: RoadmapStore,
    repo: str,
    source: Path,
    tips: dict[str, str],
    items: list[Item],
    claimed: set[str],
    drafts: set[str],
) -> tuple[list[Removal], list[tuple[Item, str]], list[StageFailure]]:
    """Judge the recorded plan branch of each open item whose Status is neither New nor Ready:
    the branches to delete, the items whose branch stays at a tip that is not the head of the
    closed pull request, with that tip, and the failed reads.

    A branch goes when its plan pull request is closed with no merge, the head of the pull request
    is the tip of the branch, only the identity of the clone wrote to the branch, and no open pull
    request has it as its head. A branch that also holds the delivery of the item stays, because a
    delete would lose that work (#6024). A branch that is not on origin, that a person wrote to, or
    that stayed at the same tip before costs no request. An error that stops the run goes on to the
    caller, as in the rule of a rejected plan."""
    removals: list[Removal] = []
    stay: list[tuple[Item, str]] = []
    failures: list[StageFailure] = []
    for item in items:
        plan = recorded_plan(item)
        if (
            item.state is not GitHubState.OPEN
            or item.status in (CONST_ROADMAP_STATUS_NEW, CONST_ROADMAP_STATUS_READY)
            or plan is None
            or plan.branch not in tips
            or plan.branch in claimed
            or plan.branch in drafts
            or item.job_record.get(ImplementRecordKey.BRANCH) == plan.branch
            or item.job_record.get(StageRecordKey.KEPT_TIP) == tips[plan.branch]
            or not _is_app_only_branch(source, plan.branch)
        ):
            continue
        tip = tips[plan.branch]
        try:
            status = closed_plan_status(repo, plan)
        except _STOPS:
            raise
        except DevOpsCLIError as exc:
            failures.append(write_failure(item, exc))
            continue
        if status is None:
            continue
        if status.head_sha == tip:
            removals.append(Removal(item, plan.branch, None, tip=tip, keep_record=True))
        else:
            stay.append((item, tip))
    return removals, stay, failures


def _app_only(
    source: Path,
    planned: PlannedChanges,
    tips: dict[str, str],
    items: list[Item],
    claimed: set[str],
    drafts: set[str],
) -> list[Removal]:
    """The branches of the form `type/number-slug` that only the identity of the clone wrote to,
    and that no other rule judged: a branch of a closed item, and an empty branch of an open item
    that is not Ready (#5026). A branch with an open pull request stays, and so does a branch of
    an issue that the store does not list. The commit judged is the tip of the read."""
    by_number = {item.number: item for item in items}
    candidates: list[tuple[Item, str]] = []
    for branch in tips:
        parts = parse_branch(branch)
        if branch in claimed or parts is None or parts.issue not in by_number:
            continue
        candidates.append((by_number[parts.issue], branch))
    if not candidates:
        return []
    removals: list[Removal] = []
    for item, branch in candidates:
        if branch in drafts or not _is_app_only_branch(source, branch):
            continue
        if item.state is GitHubState.CLOSED:
            removals.append(Removal(item, branch, None, tip=tips[branch]))
        elif item.status != CONST_ROADMAP_STATUS_READY and _is_empty(source, planned, branch):
            removals.append(Removal(item, branch, None, tip=tips[branch]))
    return removals


def _is_empty(source: Path, planned: PlannedChanges, branch: str) -> bool:
    """Whether `origin/<branch>` holds no commit past the default branch."""
    range_ = f"origin/{planned.default}..origin/{branch}"
    return git(source, "rev-list", "--count", range_, operation=_OPERATION) == "0"


def _lines(
    plan: StagePlan,
    live: tuple[Removal, ...],
    young: list[CleanupLine],
    after: dict[str, str] | None,
    rejected: tuple[int, ...],
) -> tuple[CleanupLine, ...]:
    """The decision on each branch: with `after`, the tips of `origin` after the writes, a branch
    that is gone is deleted and one that remains is refused; without it, a branch is planned."""
    lines: list[CleanupLine] = list(young)
    lines += [
        CleanupLine(CleanupAction.LIVE, r.number, r.branch, "a stage Job holds the item")
        for r in live
    ]
    lines += [CleanupLine(CleanupAction.KEPT, k.number, k.branch, k.reason) for k in plan.kept]
    for removal in plan.removals:
        if after is None:
            action = CleanupAction.PLANNED
        elif removal.branch not in after:
            action = CleanupAction.DELETED
        elif removal.item.status == CONST_ROADMAP_STATUS_READY and removal.orphan:
            action = CleanupAction.KEPT
        else:
            action = CleanupAction.REFUSED
        lines.append(CleanupLine(action, removal.number, removal.branch))
    for found in plan.rejections:
        done = after is not None and found.number in rejected
        lines.append(
            CleanupLine(
                CleanupAction.REJECTED if done else CleanupAction.PLANNED,
                found.number,
                found.branch,
                "a person closed the plan",
            )
        )
        if found.branch is not None and after is not None:
            lines.append(
                CleanupLine(
                    CleanupAction.REFUSED if found.branch in after else CleanupAction.DELETED,
                    found.number,
                    found.branch,
                )
            )
    return tuple(lines)


def run_cleanup(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path,
    now: datetime | None = None,
    confirm: bool = True,
) -> CleanupResult:
    """One round of the cleanup in the clone `source` of `repo`. With `confirm` false it reads and
    plans and writes nothing. It raises `RoadmapStageError` after the other writes when a write
    failed, so the row fails, and the Service stops the run through `ServiceStoppingError`."""
    at = now or datetime.now(UTC)
    inspect_checkout(source, repo)  # refuses a clone whose origin is not `repo`
    heads = read_remote_heads(source)
    tips = remote_tips(heads)
    planned = read_planned_changes(source, operation=_OPERATION)
    items = store.items()
    read = read_cleanup_round(store, repo=repo, source=source, heads=heads, planned=planned, now=at)
    plan = read.plan
    claimed = {
        *(r.branch for r in plan.removals),
        *(k.branch for k in plan.kept),
        *(r.branch for r in read.live),
        *(found.branch for found in plan.rejections if found.branch is not None),
    }
    # Both rules judge only a branch that names an issue, so a repository with none sends no request.
    drafts = (
        {pull.head_ref for pull in store.open_pulls()}
        if any(parse_branch(branch) for branch in tips)
        else set()
    )
    closed_branches, stay, closed_failures = _closed_plan_branches(
        store, repo, source, tips, items, claimed, drafts
    )
    claimed |= {r.branch for r in closed_branches}
    extra = _app_only(source, planned, tips, items, claimed, drafts)
    plan = replace(
        plan,
        removals=(*plan.removals, *closed_branches, *extra),
        failed=(*plan.failed, *closed_failures),
    )
    _emit_issue_branches(repo, tips)
    young = _young_marks(items, tips, at)
    if not confirm:
        lines = _lines(plan, read.live, young, None, ())
        return CleanupResult(repo, "planned", lines)
    unmarked: list[StageFailure] = []
    write_each(
        [
            (item, partial(store.set_marks, item, {StageRecordKey.KEPT_TIP: tip}))
            for item, tip in stay
        ],
        [],
        unmarked,
        also_stop=_STOPS,
    )
    plan = replace(plan, failed=(*plan.failed, *unmarked))
    writer = StageWriter(store, source, now=at, repo=repo)
    writer.begin(plan, set())
    applied = writer.applied()
    after = remote_tips(read_remote_heads(source))
    lines = _lines(plan, read.live, young, after, applied.rejected)
    failed = tuple(f.number for f in (*plan.failed, *applied.failed))
    lines += tuple(
        CleanupLine(CleanupAction.FAILED, f.number, None, f.error)
        for f in (*plan.failed, *applied.failed)
    )
    result = CleanupResult(repo, "done", lines, failed)
    logger.info(
        MESSAGES.roadmap.cleanup_round.format(
            repo=repo,
            deleted=result.count(CleanupAction.DELETED),
            kept=result.count(CleanupAction.KEPT),
            young=result.count(CleanupAction.TOO_YOUNG),
            rejected=result.count(CleanupAction.REJECTED),
        )
    )
    raise_for_failed((*plan.failed, *applied.failed), summary=MESSAGES.roadmap.cleanup_failed)
    return result


__all__ = [
    "CleanupAction",
    "CleanupLine",
    "CleanupResult",
    "dry_run_result",
    "run_cleanup",
]
