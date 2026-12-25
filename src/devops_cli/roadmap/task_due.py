"""The due check of the row `task`: which open `type/task` item the next task run takes (#10748).

Refine leaves out each task item, so no job sets `status/ready` on one. A New task item is due as
soon as intake placed it (#11368). A run that leaves the item open records the hash of the text that
it read (`TaskRecordKey.BODY_HASH`), and that text is not due again: a person edits the text or
sets `status/ready` for one more run. A task that depends on an open issue waits for it.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from enum import StrEnum
from functools import cache
from typing import TYPE_CHECKING, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_STATUS_READY,
    CONST_ROADMAP_TASK_UPDATE_END_MARKER,
    CONST_ROADMAP_TASK_UPDATE_START_MARKER,
)
from devops_cli.roadmap.body_hash import (
    extract_section_and_outside,
    hash_text,
    text_of_a_person,
)
from devops_cli.roadmap.claim import claim_labels
from devops_cli.roadmap.dependencies import BlockerReads, open_dependency
from devops_cli.roadmap.phase import has_person_cause
from devops_cli.roadmap.refine.refine import (
    DependencyGraph,
    body_dependencies,
    title_dependencies,
)
from devops_cli.roadmap.stores.store import (
    GitHubState,
    Item,
    TaskRecordKey,
    closed_body,
    item_of,
    select_items,
)
from devops_cli.roadmap.trust import is_trusted

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import RoadmapStore

_ACTION_MARKER_START: Final[str] = "<!-- task-action item="


def task_action_marker(number: int, index: int, run: str) -> str:
    """The marker of the issue that action `index` of run `run` of item `number` filed."""
    return f"{_ACTION_MARKER_START}{number} index={index} run={run} -->"


def follow_ups(store: RoadmapStore, number: int) -> list[tuple[int, str]]:
    """The number and the title of each open issue that earlier runs of item `number` filed, by a
    trusted author. An issue that intake did not place yet is one of them."""
    marker = f"{_ACTION_MARKER_START}{number} "
    return sorted(
        (issue.number, issue.title)
        for issue in store.open_issues()
        if marker in issue.body and is_trusted(issue)
    )


def task_text_hash(body: str) -> str:
    """The hash of the text of a task item without the sections that jobs write, so the update
    section of a task run is no edit. A write closes a block that the text leaves open, so the hash
    is the one of the text as a write closes it (`closed_body`)."""
    outside, _ = extract_section_and_outside(
        text_of_a_person(body),
        CONST_ROADMAP_TASK_UPDATE_START_MARKER,
        CONST_ROADMAP_TASK_UPDATE_END_MARKER,
    )
    return hash_text(closed_body(outside))


class TaskWait(StrEnum):
    """Why a New task item waits for a person and not for a run."""

    LEFT_OPEN = "task"
    FILED = "task_filed"


def _is_free(item: Item) -> bool:
    """Whether the task job may take `item`, whatever its Status: a task item (`Item.is_task`),
    open, opened by an author that the jobs trust (`is_trusted`), with no claim of the family
    `owner/*` (`owner/service`, `owner/agent` or `owner/human`), and not stopped. The sub-issues of
    a tracker deliver it, so no job takes one."""
    return (
        item.is_task
        and not item.is_tracker
        and item.state is GitHubState.OPEN
        and is_trusted(item)
        and item.owner is None
        and not claim_labels(item.labels)
        and not has_person_cause(item)
    )


def task_wait(item: Item) -> TaskWait | None:
    """Why the free New task `item` gets no run before a person acts, or None. The task job filed
    it, so a task starts no chain of tasks, or a run ended on the same text."""
    if not _is_free(item) or item.status != CONST_ROADMAP_STATUS_NEW:
        return None
    if _ACTION_MARKER_START in item.body:
        return TaskWait.FILED
    if item.job_record.get(TaskRecordKey.BODY_HASH) == task_text_hash(item.body):
        return TaskWait.LEFT_OPEN
    return None


def due_tasks(items: Iterable[Item]) -> list[Item]:
    """The due task items, the lowest number first: free (`_is_free`), and Ready, or New with
    nothing that waits for a person (`task_wait`). A build item is never due."""
    due = (
        item
        for item in items
        if _is_free(item)
        and item.status in (CONST_ROADMAP_STATUS_NEW, CONST_ROADMAP_STATUS_READY)
        and task_wait(item) is None
    )
    return sorted(due, key=lambda item: item.number)


def _open_blockers_read(store: RoadmapStore) -> tuple[list[Item], list[Item]]:
    """The open Items of `store`, and each open issue as the dependency rule reads it. An issue that
    intake did not place yet is a blocker too. Any account can open an issue with the title of
    another one, so an issue of an outside account that is no Item has no title here, and only its
    number names it."""
    issues = store.open_issues()
    placed = select_items(issues)
    numbers = {item.number for item in placed}
    others = (item_of(issue) for issue in issues if issue.number not in numbers)
    named = (it if is_trusted(it) else it.model_copy(update={"title": ""}) for it in others)
    return placed, [*placed, *named]


def runnable_tasks(store: RoadmapStore) -> list[Item]:
    """The `due_tasks` among the open Items of `store` that depend on no open issue
    (`open_dependency`). A run before the blocker closed answers too early, and its text is then
    not due again (#11368)."""
    items, everything = _open_blockers_read(store)
    graph, reads = cache(lambda: DependencyGraph.of(everything)), BlockerReads()
    return [
        item
        for item in due_tasks(items)
        if open_dependency(item, store, everything, graph=graph, reads=reads) is None
    ]


def task_cycles(items: Sequence[Item]) -> dict[int, tuple[int, ...]]:
    """The dependency cycle of each task among `due_tasks` that waits for itself, by its number.
    Such a task never runs. The graph holds each item, because refine names no cycle through a build
    item that is past it. The graph is slow to build, so a read with no waiting task builds none."""
    waiting = [
        task
        for task in due_tasks(items)
        if body_dependencies(task.body, service_repos=())
        or title_dependencies(task.body, items).numbers
    ]
    if not waiting:
        return {}
    graph = DependencyGraph.of(items)
    cycles = ((task.number, graph.cycle_of(task.number)) for task in waiting)
    return {number: cycle for number, cycle in cycles if cycle is not None}


def task_candidate(items: Iterable[Item]) -> Item | None:
    """The first of `due_tasks`, or None. One item for each run."""
    return next(iter(due_tasks(items)), None)


__all__ = [
    "TaskWait",
    "due_tasks",
    "follow_ups",
    "runnable_tasks",
    "task_action_marker",
    "task_candidate",
    "task_cycles",
    "task_text_hash",
    "task_wait",
]
