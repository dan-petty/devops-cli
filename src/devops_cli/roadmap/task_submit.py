"""Submit the `roadmap-task` Argo Workflow of one item (#10748).

The Service makes no model call here. The row creates one Workflow for the item that
`task_candidate` picks, on the pattern of `intake_submit`.
"""

from __future__ import annotations

from dataclasses import dataclass

from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import task_job_name, task_workflow
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap.job_launcher import is_service_poll_paused, refusal_noted
from devops_cli.roadmap.run_record import workflow_start_recorder


@dataclass(frozen=True)
class TaskSubmitResult:
    """Outcome of submitting one `roadmap-task` Workflow."""

    created: str | None = None
    existed: str | None = None
    paused: bool = False


def submit_task(repo: str, item: int, *, jobs: ClusterJobs | None = None) -> TaskSubmitResult:
    """Create the `roadmap-task` Workflow of `item`. A pause makes no unit, and a unit of the
    same name that exists (HTTP 409) gives `existed`."""
    if is_service_poll_paused():
        return TaskSubmitResult(paused=True)
    ref = RepoRef(repo)
    name = task_job_name(ref, item)
    api = jobs or ClusterJobs()
    try:
        with refusal_noted(ServiceRow.TASK, ref):
            workflow = task_workflow(ref, item, name)
            api.create_workflow(
                workflow,
                created=workflow_start_recorder(workflow, repo=ref, row=ServiceRow.TASK, item=item),
            )
    except ClusterJobExistsError:
        return TaskSubmitResult(existed=name)
    return TaskSubmitResult(created=name)


__all__ = ["TaskSubmitResult", "submit_task"]
