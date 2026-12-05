"""`devops roadmap return`: return an unworkable item to New with evidence for refinement.

When an item cannot be built as specified, or requires an architectural refactor beyond its scope,
the agent writes no compensating code, comments on the issue with the evidence and proposed
re-scope/refactor, sets its Status to New (the `status/new` label), and stops.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import GitHubNotAnIssueError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.dependencies import TrackerEntry, tracker_work
from devops_cli.roadmap.implement.record_clear import run_clear_marks
from devops_cli.roadmap.request_plan import StoreRequests
from devops_cli.roadmap.status_sync import StatusFacts, derive_status, write_status
from devops_cli.roadmap.stores.comment_registry import (
    CommentKind,
    CommentTarget,
    JobComment,
    classify_comment_job,
)

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import PostedComment, RoadmapStore


# A returned item waits for refine.
_RETURNED = StatusFacts(needs_refine=True)


@dataclass(frozen=True)
class ReturnPlan:
    """The plan to return an item to New with an evidence comment."""

    item_number: int
    title: str
    comment: str
    repo: str
    marks: Mapping[Any, str | int | None] | None = None

    @property
    def target_status(self) -> str:
        """The Status that a return writes: New, as `derive_status` gives it."""
        return derive_status(_RETURNED)


def _format_tracker_entry(entry: TrackerEntry) -> str:
    """Format one open sub-issue or related issue for the tracker-return error message."""
    return f"#{entry.number} ({entry.title})"


def plan_return(
    store: RoadmapStore,
    item_number: int,
    comment: str,
    repo: str,
    *,
    marks: Mapping[Any, str | int | None] | None = None,
) -> ReturnPlan:
    """Validate that the issue is a non-tracker roadmap item and return the ReturnPlan."""
    item = store.item(item_number)
    if item is None:
        if store.issue(item_number) is None:
            raise GitHubNotAnIssueError(repo, item_number, operation="roadmap.return")
        raise DevOpsCLIError(f"#{item_number} is not an item of the roadmap.")
    if item.is_tracker:
        work = tracker_work(item, store.open_items())
        actionable = (*work.sub_issues, *work.related)
        texts = MESSAGES.roadmap
        guidance = (
            texts.return_tracker_open_work.format(
                issues=", ".join(_format_tracker_entry(entry) for entry in actionable)
            )
            if actionable
            else texts.return_tracker_no_open_work
        )
        raise DevOpsCLIError(
            texts.return_tracker_refused.format(number=item_number, guidance=guidance)
        )
    clean_comment = comment.strip()
    if not clean_comment:
        raise DevOpsCLIError("An evidence comment is required when returning an item to New.")
    return ReturnPlan(
        item_number=item_number,
        title=item.title,
        comment=clean_comment,
        repo=repo,
        marks=marks,
    )


def apply_return(
    store: RoadmapStore, plan: ReturnPlan, *, clear_implement: bool = True
) -> PostedComment:
    """Comment on the issue, then set its Status to New through the one Status writer. Clears the
    implement run keys unless `clear_implement` is False, as for the discard of an implementation,
    whose caller names the keys to clear. It gives
    what the store says of the comment, so a job can link it (#6194, #5251)."""
    item = store.item(plan.item_number)
    if item is None:
        if store.issue(plan.item_number) is None:
            raise GitHubNotAnIssueError(plan.repo, plan.item_number, operation="roadmap.return")
        raise DevOpsCLIError(f"#{plan.item_number} is not an item of the roadmap.")
    if (spec := classify_comment_job(plan.comment)) is not None:
        posted = store.job_comment(
            CommentTarget.issue(plan.item_number),
            JobComment(
                job=spec.job,
                key=f"return-{plan.item_number}",
                kind=CommentKind.EVENT,
                body=plan.comment,
            ),
        )
    else:
        posted = store.person_comment(plan.item_number, plan.comment)
    marks = {**run_clear_marks(item), **(plan.marks or {})} if clear_implement else plan.marks
    write_status(store, item, _RETURNED, marks=marks)
    return posted


def dry_run_return(
    repo: str,
    item_number: int,
) -> tuple[list[PlannedRequest], list[PlannedRequest]]:
    """Generate dry-run read and write requests for returning an item to New."""
    store_req = StoreRequests(repo)
    subject = f"#{item_number}"
    reads = [*store_req.issue(subject)]
    writes = [
        *store_req.issue(subject),
        # The comment is the person's text, with no job marker, so no read of the comments.
        *store_req.person_comment(subject),
        *store_req.write_status(subject),
    ]
    return reads, writes


def render_return_plan(plan: ReturnPlan) -> str:
    """Render the planned return summary for preview output."""
    lines = [
        f"Item #{plan.item_number}: {plan.title}",
        f"Target Status: {plan.target_status}",
        "Evidence Comment:",
        plan.comment,
    ]
    return "\n".join(lines)
