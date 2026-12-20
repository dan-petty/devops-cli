"""The refine row of the Service: one Argo Workflow for each selected item (#4568).

The Service pod runs no refine model call and writes no refine result. Each round reads the tree of
its clone and the open items, selects the items that a refine round takes (`select_refine_round`),
writes what the selection owes the items that wait, deletes any ended Workflow of the same
deterministic name, creates one `roadmap-refine` Workflow for each selected item, recovers from
HTTP 409 by keeping the existing Workflow, and returns without waiting. The pod then judges its
item again with the same rules (`devops roadmap refine --job-item`, `refine_job`), so a unit that
queued behind another unit of the item makes no model call for work that is done.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    OWNER_LABEL,
    REPO_LABEL,
    refine_job_name,
    refine_jobs_selector,
    refine_workflow,
)
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.job_launcher import is_service_poll_paused, refusal_noted
from devops_cli.roadmap.refine.refine import (
    RefinePlan,
    RefineSelection,
    RefineWriter,
    select_refine_round,
)
from devops_cli.roadmap.stores.store import GitHubState, Item, RoadmapStore

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RefineSubmitResult:
    """Result of one Service `refine` submit round: the selection and the names of the
    Workflows that the round created, found to exist (409) and deleted before the create."""

    selection: RefineSelection | None = None
    created: tuple[str, ...] = ()
    existed: tuple[str, ...] = ()
    deleted: tuple[str, ...] = ()


def refine_unit_name(repo: str, item: Item) -> str:
    """Deterministic Workflow name for `item` of `repo` and its current person text hash.

    The hash is of the body outside the section of refine and the block of the alternatives check,
    which is the text that refine records (`body_hashes`). A write of either job gives the same
    name, and an edit of a person gives a new one.
    """
    return refine_job_name(RepoRef(repo), item.number, body_hashes(item.body)[0])


def _of_repo(job: ClusterJob, ref: RepoRef) -> bool:
    labels = job.labels
    return labels.get(OWNER_LABEL) == ref.owner_label and labels.get(REPO_LABEL) == ref.repo_label


def _submit(
    api: ClusterJobs,
    ref: RepoRef,
    items: list[Item],
    *,
    held: dict[str, ClusterJob],
) -> tuple[list[str], list[str], list[str]]:
    """Create the unit of each of `items`, deleting an ended unit of the same name first, and
    keeping a unit that runs or that a 409 shows. Returns the names created, existing, deleted."""
    created: list[str] = []
    existed: list[str] = []
    deleted: list[str] = []
    for item in items:
        name = refine_unit_name(ref.display, item)
        old = held.get(name)
        if old is not None and old.state is not JobState.RUNNING and name not in deleted:
            api.delete_workflow(name)
            deleted.append(name)
        try:
            with refusal_noted(ServiceRow.REFINE, ref):
                api.create_workflow(refine_workflow(ref, item.number, name))
        except ClusterJobExistsError:
            existed.append(name)
            continue
        created.append(name)
    return created, existed, deleted


def _held(api: ClusterJobs, ref: RepoRef) -> dict[str, ClusterJob]:
    listed = api.list_workflows(refine_jobs_selector())
    return {job.name: job for job in listed if _of_repo(job, ref)}


def run_refine_round(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path,
    jobs: ClusterJobs | None = None,
    now: datetime | None = None,
    actor: str | None = None,
) -> RefineSubmitResult:
    """Select the items that a refine round takes, write what the selection owes the items that
    wait, and create one `roadmap-refine` Workflow for each selected item, with no model call and
    no wait (#4568). No unit is created while the maintenance pause holds.

    `source` is the clone that the selection reads: the commit and tree of the default branch, and
    the commit time of each path that an item cites (spec `refine-clone-commit-times`).
    """
    moment = now or datetime.now(UTC)
    selection = select_refine_round(store, repo=repo, source=source, actor=actor)
    RefineWriter(store, repo).write_waiting(RefinePlan(repo=repo, waiting_items=selection.waiting))
    logger.info(
        "The refine round of %s at %s selected %d item(s), and %d wait.",
        repo,
        moment.isoformat(),
        len(selection.candidates),
        len(selection.waiting),
    )
    if not selection.candidates or is_service_poll_paused():
        return RefineSubmitResult(selection=selection)

    api = jobs or ClusterJobs()
    ref = RepoRef(repo)
    created, existed, deleted = _submit(api, ref, selection.candidates, held=_held(api, ref))
    return RefineSubmitResult(
        selection=selection,
        created=tuple(created),
        existed=tuple(existed),
        deleted=tuple(deleted),
    )


def submit_refine_unit(
    store: RoadmapStore,
    *,
    repo: str,
    item_number: int,
    jobs: ClusterJobs | None = None,
) -> RefineSubmitResult:
    """Create the `roadmap-refine` Workflow of the item that a trusted comment names, with no
    model call, no clone and no wait (#4568). The pod judges the item with the rules of a round, so
    this reads nothing of the item beyond what the name needs: a missing or closed item gets no
    unit, and no unit is created while the maintenance pause holds."""
    item = store.item(item_number)
    if item is None or item.state is GitHubState.CLOSED or is_service_poll_paused():
        return RefineSubmitResult()
    api = jobs or ClusterJobs()
    ref = RepoRef(repo)
    created, existed, deleted = _submit(api, ref, [item], held=_held(api, ref))
    return RefineSubmitResult(
        created=tuple(created), existed=tuple(existed), deleted=tuple(deleted)
    )


__all__ = [
    "RefineSubmitResult",
    "refine_unit_name",
    "run_refine_round",
    "submit_refine_unit",
]
