"""The Status of the item a pull request delivers, set when the pull request opens and when it
is ready for review (#2717).

`devops pr create` sets In Progress and `devops pr ready` sets In Review on the open issue of
this repository that the pull request closes, when that issue is an Item. Both write through the one
Status writer (`status_sync.write_status`), which reads the label back. A Status moves forward
only: In Review never goes back to In Progress. A Blocked item stays Blocked when an agent or a
person set that label, because the one that set it takes it out. A Blocked item that a stop of
the implement job recorded (`Item.holds_service_stop`) takes the new Status, because the pull
request is the fix of the stop. A pull request that closes no item changes nothing. A closed
issue loses its `status/*` and `owner/*` labels in the next round of the row `implement` of the
Service (`status_sync.clear_closed_issues`, #4660).

`devops repos worktrees add` sets In Progress earlier, when it claims the issue for an agent
(`set_claimed_status`, #4685), so the Status shows the work before its pull request opens. The
same forward rule applies, but every Blocked item stays Blocked: a claim is no fix of a stop.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Final

from devops_cli.config.constants import (
    CONST_ROADMAP_STATUS_IN_PROGRESS,
    CONST_ROADMAP_STATUS_IN_REVIEW,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_STATUS_PLANNED,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.merge_readiness import read_closing_issues
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.status_sync import StatusFacts, write_status
from devops_cli.roadmap.stores import store as roadmap_store

# The Statuses that each target replaces; no Status at all is replaced too.
_REPLACES: Final[dict[str, frozenset[str | None]]] = {
    CONST_ROADMAP_STATUS_IN_PROGRESS: frozenset(
        {
            None,
            CONST_ROADMAP_STATUS_NEW,
            CONST_ROADMAP_STATUS_READY,
            CONST_ROADMAP_STATUS_PLANNED,
        }
    ),
    CONST_ROADMAP_STATUS_IN_REVIEW: frozenset(
        {
            None,
            CONST_ROADMAP_STATUS_NEW,
            CONST_ROADMAP_STATUS_READY,
            CONST_ROADMAP_STATUS_PLANNED,
            CONST_ROADMAP_STATUS_IN_PROGRESS,
        }
    ),
}

# The facts that each target stands for: the pull request is open, or ready for review.
_FACTS: Final[dict[str, StatusFacts]] = {
    CONST_ROADMAP_STATUS_IN_PROGRESS: StatusFacts(pull_open=True),
    CONST_ROADMAP_STATUS_IN_REVIEW: StatusFacts(pull_ready=True),
}


def set_delivered_status(repo: str, pull: int, status: str) -> int | None:
    """Set `status` on the item that pull request `pull` of `repo` (`owner/name`) closes, and
    return the number of the open issue it closes, or None when it closes no open issue of `repo`.
    A closing issue whose Status stays still returns its number (#5112). A read that fails raises
    `GitHubOperationError` with its reason."""
    owner, _, name = repo.partition("/")
    closing = read_closing_issues(owner, name, pull)
    if closing.error:
        raise GitHubOperationError(MESSAGES.pr.status_closing_unread.format(error=closing.error))
    store = roadmap_store.get_roadmap_store(repo)
    linked: int | None = None
    for issue in closing.issues:
        if not issue.is_of(repo) or issue.state != "OPEN":
            continue
        linked = issue.number if linked is None else linked
        item = store.item(issue.number)
        if item is not None and (item.status in _REPLACES[status] or item.holds_service_stop()):
            write_status(store, item, _FACTS[status])
            return issue.number
    return linked


def set_claimed_status(
    store: roadmap_store.RoadmapStore,
    number: int,
    *,
    now: datetime | None = None,
) -> bool:
    """Set In Progress on Item `number` of `store` after an agent claimed it (#4685), when the
    Status moves forward: from no Status, New, Ready or Planned. True when the label was written.
    A write that fails raises the error of the store or of `write_status`."""
    item = store.item(number)
    if item is None or item.status not in _REPLACES[CONST_ROADMAP_STATUS_IN_PROGRESS]:
        return False
    marks: dict[roadmap_store.ClaimRecordKey, str] = {
        roadmap_store.ClaimRecordKey.AT: (now or datetime.now(UTC)).isoformat()
    }
    if item.status is not None:
        marks[roadmap_store.ClaimRecordKey.REPLACED_STATUS] = item.status
    write_status(store, item, StatusFacts(agent_claimed=True), marks=marks)
    return True
