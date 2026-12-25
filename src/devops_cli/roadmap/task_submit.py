"""Submit the `roadmap-task` Argo Workflow of one item (#10748).

The Service makes no model call here. The row creates one Workflow for the first due item of
`due_tasks` that no recent failed Workflow holds, on the pattern of `intake_submit`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final

from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    OWNER_LABEL,
    REPO_LABEL,
    task_job_name,
    task_jobs_selector,
    task_workflow,
)
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
from devops_cli.roadmap.job_launcher import is_service_poll_paused, refusal_noted
from devops_cli.roadmap.run_record import workflow_start_recorder
from devops_cli.roadmap.stores.store import Item

FAILED_UNIT_WAIT: Final[timedelta] = timedelta(hours=24)
"""How long the failed Workflow of an item holds that item. The template keeps the Workflow for 8
days, and the next due item runs in the meantime (#11368)."""


@dataclass(frozen=True)
class TaskSubmitResult:
    """Outcome of submitting one `roadmap-task` Workflow."""

    created: str | None = None
    existed: str | None = None
    deleted: str | None = None
    paused: bool = False


def _units(api: ClusterJobs, ref: RepoRef) -> dict[str, ClusterJob]:
    """The task Workflows of the repository `ref` by name."""
    return {
        unit.name: unit
        for unit in api.list_workflows(task_jobs_selector())
        if unit.labels.get(OWNER_LABEL) == ref.owner_label
        and unit.labels.get(REPO_LABEL) == ref.repo_label
    }


def _holds(unit: ClusterJob, now: datetime) -> bool:
    """Whether `unit` failed less than `FAILED_UNIT_WAIT` ago. A failure with no end time holds."""
    return unit.state is JobState.FAILED and (
        unit.ended is None or now - unit.ended < FAILED_UNIT_WAIT
    )


def submit_task(
    repo: str,
    items: Sequence[Item],
    *,
    jobs: ClusterJobs | None = None,
    now: datetime | None = None,
) -> TaskSubmitResult:
    """Create the `roadmap-task` Workflow of the first of `items` that no recent failed Workflow
    holds. A pause makes no unit. A unit of the repository that runs, or a unit of the same name
    that the create finds (HTTP 409), gives `existed`. An ended unit of the same name is deleted
    first, so the item runs again (ADR 0049)."""
    if not items:
        return TaskSubmitResult()
    if is_service_poll_paused():
        return TaskSubmitResult(paused=True)
    ref = RepoRef(repo)
    api = jobs or ClusterJobs()
    moment = now or datetime.now(UTC)
    units = _units(api, ref)
    running = next((unit.name for unit in units.values() if unit.state is JobState.RUNNING), None)
    if running is not None:
        return TaskSubmitResult(existed=running)
    for item in items:
        name = task_job_name(ref, item.number)
        old = units.get(name)
        if old is not None and _holds(old, moment):
            continue
        if old is not None:
            api.delete_workflow(name)
        deleted = name if old is not None else None
        try:
            with refusal_noted(ServiceRow.TASK, ref):
                workflow = task_workflow(ref, item.number, name)
                api.create_workflow(
                    workflow,
                    created=workflow_start_recorder(
                        workflow, repo=ref, row=ServiceRow.TASK, item=item.number
                    ),
                )
        except ClusterJobExistsError:
            return TaskSubmitResult(existed=name, deleted=deleted)
        return TaskSubmitResult(created=name, deleted=deleted)
    return TaskSubmitResult()


__all__ = ["FAILED_UNIT_WAIT", "TaskSubmitResult", "submit_task"]
