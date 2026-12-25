"""The claim of a roadmap Item (#2910, ADR 0042): who works on it now.

One label of the family `owner/service`, `owner/agent`, `owner/human` claims an Item, and an
Item has at most one. Any actor may claim a free Item. A claim of an Item that another owner
holds is refused, except that a person's claim takes an Item from the Service: a person's claim
beats the Service's. The Service takes no Item that an agent or a person holds. A release
clears the label, whoever holds it. No job releases a person's claim; `recover` releases an
idle `owner/agent` claim past the claim age limit (#8937).

The label is the Owner field of the store, so a claim is a field write: it replaces the family,
the job record names the owner it set, and the write raises `RoadmapItemChangedError` when
someone changed the owner after the read (ADR 0042). A person who adds an `owner/*` label on
GitHub by hand is also a claim, and it wins over the label that a job set.

`plan_claim` and `apply_claim` serve `devops roadmap claim` and `devops roadmap release`. The
Service claims with `service_claim` and releases with `service_release`; `claim_as_agent` serves
`devops repos worktrees add`, and `progress_as_agent` then sets the Status In Progress (#4685).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_OWNER_AGENT,
    CONST_ROADMAP_OWNER_HUMAN,
    CONST_ROADMAP_OWNER_SERVICE,
    CONST_ROADMAP_STATUS_IN_PROGRESS,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_STATUS_PLANNED,
)
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.roadmap import RoadmapClaimError, RoadmapItemChangedError
from devops_cli.git.branch_form import issue_of_branch
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.request_plan import StoreRequests, within
from devops_cli.roadmap.status_sync import StatusFacts, job_holds, work_is_open, write_status
from devops_cli.roadmap.stores import store as roadmap_store
from devops_cli.roadmap.stores.store import (
    GitHubState,
    ImplementRecordKey,
    ImplementResult,
    Item,
    ItemField,
    RoadmapStore,
    family_prefix,
    field_label,
)


class Claimant(StrEnum):
    """Who claims by hand: an agentic coder, or a person. The Service claims with
    `service_claim`, never by this name."""

    AGENT = "agent"
    HUMAN = "human"


_OWNER: Final[Mapping[Claimant, str]] = {
    Claimant.AGENT: CONST_ROADMAP_OWNER_AGENT,
    Claimant.HUMAN: CONST_ROADMAP_OWNER_HUMAN,
}


@dataclass(frozen=True)
class ClaimPlan:
    """A claim or a release: the Item, its owner now, and the owner it gets (None for a release)."""

    number: int
    title: str
    repo: str
    current: str | None
    target: str | None


_OWNER_PREFIX: Final[str] = family_prefix(ItemField.OWNER)
_SERVICE_LABEL: Final[str] = field_label(ItemField.OWNER, CONST_ROADMAP_OWNER_SERVICE)


def claim_labels(labels: Iterable[str]) -> tuple[str, ...]:
    """The labels of `labels` that claim an item or a pull request against the Service: each
    label of the Owner family but the Service's own `owner/service`, in any case. The Service's
    claim holds nothing against its jobs (ADR 0042, ADR 0049)."""
    return tuple(
        label
        for label in labels
        if label.lower().startswith(_OWNER_PREFIX) and label.lower() != _SERVICE_LABEL
    )


def claimed_by(item: Item) -> str | None:
    """The owner, in lower case, that holds `item` against the Service: `agent` or `human`. The
    Service's own claim holds nothing against its jobs, so it gives None."""
    if item.owner is None or item.owner == CONST_ROADMAP_OWNER_SERVICE:
        return None
    return item.owner.lower()


def _item(store: RoadmapStore, number: int) -> Item:
    found = store.item(number)
    if found is None:
        raise RoadmapClaimError(MESSAGES.roadmap.claim_not_item.format(number=number))
    return found


def _allowed(item: Item, target: str | None) -> bool:
    """Whether `target` may own `item`: a release, a free Item, the owner that holds it, or an
    agent or a person taking an Item from the Service."""
    current = item.owner
    if target is None or current is None or current == target:
        return True
    return current == CONST_ROADMAP_OWNER_SERVICE and target in {
        CONST_ROADMAP_OWNER_HUMAN,
        CONST_ROADMAP_OWNER_AGENT,
    }


def _service_work_block(store: RoadmapStore, item: Item) -> str | None:
    """Return why Service work already exists for `item`, or None when free (#8345)."""
    if any(issue_of_branch(pull.head_ref) == item.number for pull in store.open_pulls()):
        return "an open pull request"
    if any(issue_of_branch(branch) == item.number for branch in store.branch_names()):
        return "a branch"
    if (
        bool(item.job_record.get(ImplementRecordKey.PUBLISHED_SHA))
        or item.job_record.get(ImplementRecordKey.RESULT) == ImplementResult.DRAFTED.value
    ):
        return "a passed publish job"
    return None


def _require_allowed(store: RoadmapStore, item: Item, target: str | None) -> None:
    if item.owner == CONST_ROADMAP_OWNER_SERVICE and target == CONST_ROADMAP_OWNER_AGENT:
        reason = _service_work_block(store, item)
        if reason is not None:
            raise RoadmapClaimError(
                MESSAGES.roadmap.claim_service_work.format(number=item.number, reason=reason),
                owner=CONST_ROADMAP_OWNER_SERVICE.lower(),
                details={"item": item.number, "reason": reason},
            )
    if _allowed(item, target):
        return
    owner = (item.owner or "").lower()
    raise RoadmapClaimError(
        MESSAGES.roadmap.claim_held.format(number=item.number, owner=owner),
        owner=owner,
        details={"item": item.number},
    )


def plan_claim(store: RoadmapStore, number: int, claimant: Claimant | None, repo: str) -> ClaimPlan:
    """The plan to claim Item `number` as `claimant`, or to release it when `claimant` is None.
    Raises `RoadmapClaimError` when the issue is no Item, is closed, or another owner holds it.
    A release of a closed issue is allowed: it clears a label that nothing else would clear."""
    item = _item(store, number)
    target = None if claimant is None else _OWNER[claimant]
    if target is not None and item.state is GitHubState.CLOSED:
        raise RoadmapClaimError(MESSAGES.roadmap.claim_closed.format(number=number))
    _require_allowed(store, item, target)
    return ClaimPlan(number, item.title, repo, item.owner, target)


def released_facts(store: RoadmapStore, item: Item) -> StatusFacts | None:
    """The Status facts of `item` when an agent claim is released, or None when no Status is
    written. The open pull request fact comes from `status_sync.work_is_open`, the one work rule of
    the Status sweep, for the Status that the claim replaced: an item that was Ready or Planned
    waits for its implement Job again, so its recorded plan draft is no work on it (#11547)."""
    if item.state is GitHubState.CLOSED:
        return None
    if item.status != CONST_ROADMAP_STATUS_IN_PROGRESS:
        return None
    if item.job_record.get(ItemField.STATUS) != CONST_ROADMAP_STATUS_IN_PROGRESS:
        return None
    replaced = item.job_record.get(roadmap_store.ClaimRecordKey.REPLACED_STATUS)
    plan_merged = replaced == CONST_ROADMAP_STATUS_PLANNED
    job_active = job_holds(item)
    pull_open = work_is_open(item, store.open_pulls(), status=replaced)
    needs_refine = replaced == CONST_ROADMAP_STATUS_NEW and not job_active and not pull_open
    return StatusFacts(
        plan_merged=plan_merged,
        job_active=job_active,
        pull_open=pull_open,
        needs_refine=needs_refine,
    )


def apply_claim(store: RoadmapStore, plan: ClaimPlan, *, now: datetime | None = None) -> bool:
    """Write the plan. The Item is read again and judged again, so a claim made after the plan is
    refused and never reverted. True when a label was written, False when the Item had the owner
    already."""
    item = _item(store, plan.number)
    _require_allowed(store, item, plan.target)
    if item.owner == plan.target:
        return False
    was_agent = item.owner == CONST_ROADMAP_OWNER_AGENT
    marks: dict[roadmap_store.ClaimRecordKey, str | None] | None = None
    if plan.target == CONST_ROADMAP_OWNER_AGENT:
        # `set_claimed_status` records the Status that this claim replaces, if it replaces one.
        marks = {
            roadmap_store.ClaimRecordKey.AT: (now or datetime.now(UTC)).isoformat(),
            roadmap_store.ClaimRecordKey.REPLACED_STATUS: None,
        }
    elif (
        was_agent
        and plan.target is None
        and roadmap_store.ClaimRecordKey.AT.value in item.job_record
    ):
        marks = {roadmap_store.ClaimRecordKey.AT: None}
    store.set_field(item, ItemField.OWNER, plan.target, marks=marks)
    if was_agent and plan.target is None:
        fresh = _item(store, plan.number)
        facts = released_facts(store, fresh)
        if facts is not None:
            write_status(store, fresh, facts)
    return True


def render_claim_plan(plan: ClaimPlan) -> str:
    """The plan as the report of the command."""
    none = MESSAGES.roadmap.claim_no_owner
    return MESSAGES.roadmap.claim_plan.format(
        number=plan.number,
        title=plan.title,
        current=plan.current or none,
        target=plan.target or none,
    )


def dry_run_claim(repo: str, number: int) -> tuple[list[PlannedRequest], list[PlannedRequest]]:
    """The requests of a claim or a release, in order: the reads, and the writes that
    `--confirm` adds."""
    requests = StoreRequests(repo)
    subject = f"#{number}"
    reads = [*requests.issue(subject)]
    writes = [*requests.set_field(subject, field_name=ItemField.OWNER.value)]
    return reads, writes


def claim_as_agent(repo: str, number: int) -> str | None:
    """Claim issue `number` of `repo` for an agent, as `devops repos worktrees add` does after it
    makes a worktree. The work does not wait for the label, so a claim that fails gives the
    reason, in a sentence, and raises nothing; None when the Item is claimed."""
    try:
        store = roadmap_store.get_roadmap_store(repo)
        apply_claim(store, plan_claim(store, number, Claimant.AGENT, repo))
    except DevOpsCLIError as exc:
        return str(exc)
    return None


def progress_as_agent(repo: str, number: int) -> str | None:
    """Set the Status In Progress on issue `number` of `repo` after `claim_as_agent` claimed it
    (#4685), when the Status moves forward (`set_claimed_status`). As for the claim, a write that
    fails gives the reason, in a sentence, and raises nothing; None when the write was made or the
    Status stays."""
    from devops_cli.roadmap.pull_status import set_claimed_status

    try:
        set_claimed_status(roadmap_store.get_roadmap_store(repo), number)
    except DevOpsCLIError as exc:
        return str(exc)
    return None


def claim_request_lines(repo: str, number: int) -> list[str]:
    """The requests of `claim_as_agent` and then of `progress_as_agent`, one line each, for the
    dry run of a worktree."""
    reads, writes = dry_run_claim(repo, number)
    requests = StoreRequests(repo)
    subject = f"#{number}"
    conditions = MESSAGES.roadmap.plan_conditions
    status = within(requests.write_status(subject), conditions["behind"])
    progress = within([*requests.issue(subject), *status], conditions["claim_made"])
    return [request.line() for request in (*reads, *writes, *progress)]


def _item_or_candidate(store: RoadmapStore, number: int) -> Item:
    # Fresh read: must see an item that another lane claimed.
    found = store.item(number, fresh=True)
    if found is not None:
        return found
    # Fresh read: must see an unplaced issue that another lane filed.
    issue = store.issue(number, fresh=True)
    if issue is not None:
        return roadmap_store.item_of(issue)
    raise RoadmapClaimError(MESSAGES.roadmap.claim_not_item.format(number=number))


def service_claim(
    store: RoadmapStore,
    number: int,
    marks: Mapping[Any, str | None],
    *,
    item: Item | None = None,
) -> bool:
    """Set `owner/service` and `marks` in one write. False, with nothing written, when an agent or
    a person holds the Item now or claimed it since the read: the Service takes no claimed Item."""
    target = item if item is not None else _item_or_candidate(store, number)
    if claimed_by(target) is not None:
        return False
    try:
        store.set_field(target, ItemField.OWNER, CONST_ROADMAP_OWNER_SERVICE, marks=marks)
    except RoadmapItemChangedError:
        refreshed = _item_or_candidate(store, number)
        if claimed_by(refreshed) is not None:
            return False
        raise
    return True


def service_release(store: RoadmapStore, number: int, marks: Mapping[Any, str | None]) -> None:
    """Clear `owner/service` and set `marks`, in one write. The claim of an agent or a person
    stays: only `marks` are written then, and a label `owner/service` that a person's label stands
    beside goes. A person's claim between the read and the write ends the release: `marks` are
    written and the owner is left as the person set it."""
    item = _item_or_candidate(store, number)
    try:
        if item.owner is not None:
            kept = None if item.owner == CONST_ROADMAP_OWNER_SERVICE else item.owner
            store.set_field(item, ItemField.OWNER, kept, marks=marks)
            return
    except RoadmapItemChangedError:
        item = _item_or_candidate(store, number)
    store.set_marks(item, marks)


__all__ = [
    "ClaimPlan",
    "Claimant",
    "apply_claim",
    "claim_as_agent",
    "claim_labels",
    "claim_request_lines",
    "claimed_by",
    "dry_run_claim",
    "plan_claim",
    "progress_as_agent",
    "released_facts",
    "render_claim_plan",
    "service_claim",
    "service_release",
]
