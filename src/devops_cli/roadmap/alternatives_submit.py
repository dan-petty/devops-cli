"""The alternatives row of the Service: one Argo Workflow per selected item (#4573).

The Service pod runs no model and writes no alternatives record, verdict block, or comment.
Instead, each round checks repository visibility, selects due items with `select_items`, records
the coverage gauges, runs `sync_alternatives_round` over the listing that it read, deletes any
ended Workflow of the same deterministic name, creates one `roadmap-alternatives` Workflow per
selected item, recovers from HTTP 409 by keeping the existing Workflow, and returns without
waiting.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from devops_cli.config.settings import load_settings
from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    OWNER_LABEL,
    REPO_LABEL,
    alternatives_job_name,
    alternatives_jobs_selector,
    alternatives_workflow,
)
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
from devops_cli.roadmap.adr import read_adrs
from devops_cli.roadmap.alternatives import (
    AlternativesPlan,
    adr_hash_of,
    body_hash_of,
    record_coverage,
    select_items,
)
from devops_cli.roadmap.brain_sync import sync_alternatives_round
from devops_cli.roadmap.job_launcher import is_service_poll_paused, refusal_noted
from devops_cli.roadmap.job_result import log_job_line
from devops_cli.roadmap.refine.refine import web_search_of
from devops_cli.roadmap.run_record import workflow_start_recorder
from devops_cli.roadmap.stores.store import Item, RoadmapStore


@dataclass(frozen=True)
class AlternativesSubmitResult:
    """Result of one Service `alternatives` submit round."""

    plan: AlternativesPlan
    created: tuple[str, ...] = ()
    existed: tuple[str, ...] = ()
    deleted: tuple[str, ...] = ()


def alternatives_unit_name(repo: str, item: Item) -> str:
    """Deterministic Workflow name for `item` of `repo` and its current person body hash."""
    return alternatives_job_name(RepoRef(repo), item.number, body_hash_of(item.body))


def _of_repo(job: ClusterJob, ref: RepoRef) -> bool:
    labels = job.labels
    return labels.get(OWNER_LABEL) == ref.owner_label and labels.get(REPO_LABEL) == ref.repo_label


def run_alternatives_round(
    store: RoadmapStore,
    *,
    repo: str,
    jobs: ClusterJobs | None = None,
    now: datetime | None = None,
    fast: bool = False,
) -> AlternativesSubmitResult:
    """Select due alternatives items, emit coverage gauges, sync the brain index, and submit one
    `roadmap-alternatives` Workflow per selected item without waiting (#4573).
    """
    moment = now or datetime.now(UTC)
    web = web_search_of(store)
    if not web.on:
        plan = AlternativesPlan(repo=repo, off_reason=web.off_reason)
        # The alert table of docs/CLUSTER.md names this line, one for each round of the row (#11846).
        log_job_line(f"The alternatives check of {repo} is off: {plan.off_reason}")
        return AlternativesSubmitResult(plan=plan)
    settings = load_settings()
    config = settings.roadmap.alternatives
    adrs = read_adrs(store)
    selection = select_items(
        store,
        item_number=None,
        limit=config.limit,
        first_pass_limit=config.first_pass_limit,
        recheck_days=config.recheck_days,
        retry_days=config.retry_days,
        now=moment,
        adr_hash=adr_hash_of(adrs),
        fast=fast,
    )
    plan = AlternativesPlan(
        repo=repo,
        current=selection.current,
        coverage=selection.coverage,
    )
    record_coverage(plan)
    sync_alternatives_round(store, plan, now=moment)
    if not selection.selected or is_service_poll_paused():
        return AlternativesSubmitResult(plan=plan)

    api = jobs or ClusterJobs()
    ref = RepoRef(repo)
    listed = api.list_workflows(alternatives_jobs_selector())
    held = {job.name: job for job in listed if _of_repo(job, ref)}
    created: list[str] = []
    existed: list[str] = []
    deleted: list[str] = []
    for item in selection.selected:
        name = alternatives_unit_name(repo, item)
        old = held.get(name)
        if old is not None and old.state is not JobState.RUNNING and name not in deleted:
            api.delete_workflow(name)
            deleted.append(name)
        try:
            with refusal_noted(ServiceRow.ALTERNATIVES, ref):
                workflow = alternatives_workflow(ref, item.number, name)
                api.create_workflow(
                    workflow,
                    created=workflow_start_recorder(
                        workflow, repo=ref, row=ServiceRow.ALTERNATIVES, item=item.number
                    ),
                )
        except ClusterJobExistsError:
            existed.append(name)
            continue
        created.append(name)
    return AlternativesSubmitResult(
        plan=plan,
        created=tuple(created),
        existed=tuple(existed),
        deleted=tuple(deleted),
    )


__all__ = [
    "AlternativesSubmitResult",
    "alternatives_unit_name",
    "run_alternatives_round",
]
