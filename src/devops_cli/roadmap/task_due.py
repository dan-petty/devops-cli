"""The due check of the row `task`: which open `type/task` item the next task run takes (#10748)."""

from __future__ import annotations

from collections.abc import Iterable

from devops_cli.config.constants import CONST_ROADMAP_STATUS_READY
from devops_cli.roadmap.claim import claim_labels
from devops_cli.roadmap.phase import has_person_cause
from devops_cli.roadmap.stores.store import GitHubState, Item


def task_candidate(items: Iterable[Item]) -> Item | None:
    """The open item with the lowest number that is a task (`Item.is_task`), has the status
    Ready, holds no claim of the family `owner/*` (`owner/service`, `owner/agent` or
    `owner/human`) and is not stopped. One item for each run. A build item is never due."""
    due = (
        item
        for item in items
        if item.is_task
        and item.state is GitHubState.OPEN
        and item.status == CONST_ROADMAP_STATUS_READY
        and item.owner is None
        and not claim_labels(item.labels)
        and not has_person_cause(item)
    )
    return min(due, key=lambda item: item.number, default=None)


__all__ = ["task_candidate"]
