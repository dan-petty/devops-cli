"""Submit `roadmap-intake` Argo Workflows for scoped webhook deliveries and batch sweeps (#4567).

The Service runs no intake selection and takes no `model_call_slot` for intake. Instead:
- The webhook router calls `submit_scoped_intake` for `issues` `opened`, `edited`, or `reopened`
  deliveries of a managed repository.
- The intake row of the Service poll (the sweep after #4574) calls `submit_batch_intake` when
  `_intake_due` is true. It deletes an ended unit of the same name first, so a unit that reached
  its deadline runs again. The round does not run a row that the failure ledger suspends, so the
  ledger decides whether a retry is allowed.
"""

from __future__ import annotations

from dataclasses import dataclass

from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    OWNER_LABEL,
    REPO_LABEL,
    intake_job_name,
    intake_jobs_selector,
    intake_workflow,
)
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
from devops_cli.roadmap.job_launcher import is_service_poll_paused, refusal_noted
from devops_cli.roadmap.pause import read_maintenance_pause
from devops_cli.roadmap.run_record import workflow_start_recorder


@dataclass(frozen=True)
class IntakeSubmitResult:
    """Outcome of submitting one `roadmap-intake` Workflow."""

    created: str | None = None
    existed: str | None = None
    deleted: str | None = None
    paused: bool = False


def _of_repo(job: ClusterJob, ref: RepoRef) -> bool:
    labels = job.labels
    return labels.get(OWNER_LABEL) == ref.owner_label and labels.get(REPO_LABEL) == ref.repo_label


def submit_scoped_intake(
    repo: str,
    item: int,
    *,
    jobs: ClusterJobs | None = None,
) -> IntakeSubmitResult:
    """Create the scoped `roadmap-intake` Workflow for one issue (#4567).

    The hold is the maintenance pause key. The router thread is in no Service poll round, so
    `is_service_poll_paused` is false there and cannot tell the hold. Returns `paused=True` during
    a hold without creating a unit. Recovers from HTTP 409 by returning `existed=name`. Propagates
    any other Kubernetes error so the router writes no delivery id.
    """
    if read_maintenance_pause() is not None:
        return IntakeSubmitResult(paused=True)
    ref = RepoRef(repo)
    name = intake_job_name(ref, item=item)
    api = jobs or ClusterJobs()
    try:
        with refusal_noted(ServiceRow.INTAKE, ref):
            workflow = intake_workflow(ref, name, item=item)
            api.create_workflow(
                workflow,
                created=workflow_start_recorder(
                    workflow, repo=ref, row=ServiceRow.INTAKE, item=item
                ),
            )
    except ClusterJobExistsError:
        return IntakeSubmitResult(existed=name)
    return IntakeSubmitResult(created=name)


def submit_batch_intake(
    repo: str,
    *,
    jobs: ClusterJobs | None = None,
) -> IntakeSubmitResult:
    """Create the batch `roadmap-intake` Workflow for `repo` (#4567).

    Deletes an ended batch unit of the same deterministic name first, so a unit that failed at its
    deadline runs again at the next sweep (ADR 0049). The round runs the row only when the failure
    ledger does not suspend it.
    """
    if is_service_poll_paused():
        return IntakeSubmitResult(paused=True)
    ref = RepoRef(repo)
    name = intake_job_name(ref)
    api = jobs or ClusterJobs()
    listed = api.list_workflows(intake_jobs_selector())
    held = {job.name: job for job in listed if _of_repo(job, ref)}
    old = held.get(name)
    deleted: str | None = None
    if old is not None and old.state is not JobState.RUNNING:
        api.delete_workflow(name)
        deleted = name
    try:
        with refusal_noted(ServiceRow.INTAKE, ref):
            workflow = intake_workflow(ref, name, item=None)
            api.create_workflow(
                workflow,
                created=workflow_start_recorder(
                    workflow, repo=ref, row=ServiceRow.INTAKE, item=None
                ),
            )
    except ClusterJobExistsError:
        return IntakeSubmitResult(existed=name, deleted=deleted)
    return IntakeSubmitResult(created=name, deleted=deleted)


__all__ = [
    "IntakeSubmitResult",
    "submit_batch_intake",
    "submit_scoped_intake",
]
