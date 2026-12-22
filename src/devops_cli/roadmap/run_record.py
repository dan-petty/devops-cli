"""The record of each Service Job run in `valkey-roadmap` (#4589, ADR 0029).

Kubernetes deletes each Job 24 hours after its end, so the Service keeps a record of what ran:

- the hash `roadmap:v1:run:<owner>/<name>:<uid>`, where `<uid>` is the `metadata.uid` of the Job;
- the sorted sets `roadmap:v1:runs:<owner>/<name>`, `roadmap:v1:runs:<owner>/<name>:item-<n>` and
  `roadmap:v1:runs:all`, with the start time as score. A member is the uid. A member of
  `runs:all` is `<owner>/<name>:<uid>`, because a read of all repositories needs the repository
  to find the record.

The launch seam writes the start (`record_run_start`), the Workflow submit writes it from the create
response (`workflow_start_recorder`, #10601), and the recover row of the Service writes the end of
Jobs and Workflows (`reconcile_runs`). A record holds numbers and names only: the counts come from the
termination message of the last container of the Job (`roadmap.phases.run_counts`). Each write
sets a TTL of 30 days on the record and on each index, and removes the index members older than
30 days. A record is a cache key and no coordination key (ADR 0047): a write that fails is one
warning, and it never fails a Job or a step. A workstation names no `valkey-roadmap` and keeps no
record.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from functools import partial
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from devops_cli.config.constants import CONST_ROADMAP_RUN_RECORD_TTL_SECONDS
from devops_cli.config.settings import load_settings
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.exceptions.validation import ValidationError as KeyPartError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef, ServiceRow, service_key
from devops_cli.k8s.cluster_job import (
    MANAGED_BY_LABEL,
    MANAGED_BY_LABEL_VALUE,
    OWNER_LABEL,
    REPO_LABEL,
)
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
from devops_cli.roadmap.phases.run_counts import RunCounts
from devops_cli.valkey.cache import roadmap_state_tier
from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger(__name__)

_RECORD_KIND = "run"
_INDEX_KIND = "runs"


class RunRecord(BaseModel):
    """One run record, as the fields of its hash. `state` is None until the Job ends, and the
    counts are None when the Job gave none. `gone` is true when the Job left the cluster before
    the Service read its end."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    repo: str
    job: str
    row: str
    item: int | None = None
    started_at: str
    deadline_seconds: int | None = None
    ended_at: str | None = None
    state: str | None = None
    gone: bool = False
    requests: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    tool_calls: int | None = None
    stop_reason: str = ""
    limit: str = ""


_FIELDS = tuple(RunRecord.model_fields)


def _indexes(ref: RepoRef, item: int | None, run_id: str) -> list[tuple[str, str]]:
    """Each index of a run and the member of the run in it."""
    indexes = [(ref.valkey_key(_INDEX_KIND), run_id)]
    if item is not None:
        indexes.append((ref.valkey_key(_INDEX_KIND, f"item-{item}"), run_id))
    indexes.append((service_key(_INDEX_KIND, "all"), f"{ref.key}:{run_id}"))
    return indexes


def _write(
    client: ValkeyClient,
    ref: RepoRef,
    run_id: str,
    item: int | None,
    fields: Mapping[str, str],
    *,
    moment: datetime,
    start: bool = False,
) -> None:
    """Write `fields` into the record of the run, and renew the record and its indexes. With
    `start`, `moment` is the start of the run and the run joins the indexes."""
    key = ref.valkey_key(_RECORD_KIND, run_id)
    ttl = CONST_ROADMAP_RUN_RECORD_TTL_SECONDS
    commands: list[tuple[object, ...]] = [
        ("HSET", key, *(part for pair in fields.items() for part in pair)),
        ("EXPIRE", key, ttl),
    ]
    for index, member in _indexes(ref, item, run_id):
        if start:
            commands.append(("ZADD", index, moment.timestamp(), member))
        commands.append(("ZREMRANGEBYSCORE", index, "-inf", moment.timestamp() - ttl))
        commands.append(("EXPIRE", index, ttl))
    client.pipeline(commands)


def record_run_start(
    run_id: str,
    *,
    repo: RepoRef,
    row: ServiceRow,
    item: int | None,
    job: str,
    deadline: int | None,
    now: datetime | None = None,
) -> None:
    """Write the start of the run of Job `job`, whose uid is `run_id`. The item 0, which
    `docs-audit` gives, is no item. It never raises for a `valkey-roadmap` that fails: it logs
    one warning."""
    tier = roadmap_state_tier()
    if tier is None:
        return
    item = item or None
    moment = now or datetime.now(UTC)
    fields = {
        "run_id": run_id,
        "repo": repo.key,
        "job": job,
        "row": str(row),
        "started_at": moment.isoformat(),
    }
    if deadline is not None:
        fields["deadline_seconds"] = str(deadline)
    if item is not None:
        fields["item"] = str(item)
    try:
        _write(tier.client, repo, run_id, item, fields, moment=moment, start=True)
    except ValkeyError as error:
        logger.warning("The run of Job %s has no record in valkey-roadmap: %s", job, error)


def workflow_start_recorder(
    workflow: Mapping[str, Any], *, repo: RepoRef, row: ServiceRow, item: int | None
) -> Callable[[str], None]:
    """The `created` callback of `ClusterJobs.create_workflow` for `workflow`: it writes the start
    of the run, whose id is the uid of the Workflow (ADR 0029, #10601)."""
    deadline = (workflow.get("spec") or {}).get("activeDeadlineSeconds")
    return partial(
        record_run_start,
        repo=repo,
        row=row,
        item=item,
        job=str(workflow["metadata"]["name"]),
        deadline=int(deadline) if deadline else None,
    )


def _records(client: ValkeyClient, keys: list[str]) -> list[RunRecord]:
    """The records at `keys` in their order, without each key whose record is gone."""
    replies = client.pipeline([("HMGET", key, *_FIELDS) for key in keys])
    records: list[RunRecord] = []
    for reply in replies:
        fields = {name: value for name, value in zip(_FIELDS, reply, strict=True) if value}
        if "run_id" in fields:
            records.append(RunRecord.model_validate(fields))
    return records


def read_runs(
    client: ValkeyClient, ref: RepoRef | None, item: int | None, since: float | None
) -> list[RunRecord]:
    """The records of the runs that started at `since` (epoch seconds) or later: those of `ref`,
    and of its item `item`, or those of every repository."""
    floor = "-inf" if since is None else since
    if ref is None:
        members = client.execute("ZRANGEBYSCORE", service_key(_INDEX_KIND, "all"), floor, "+inf")
        keys = [
            RepoRef(repo).valkey_key(_RECORD_KIND, run_id)
            for repo, _, run_id in (str(member).rpartition(":") for member in members)
        ]
    else:
        ident = None if item is None else f"item-{item}"
        members = client.execute("ZRANGEBYSCORE", ref.valkey_key(_INDEX_KIND, ident), floor, "+inf")
        keys = [ref.valkey_key(_RECORD_KIND, str(member)) for member in members]
    return _records(client, keys)


def read_run(client: ValkeyClient, ref: RepoRef, run_id: str) -> RunRecord | None:
    """The record of run `run_id` of `ref`, or None when there is none."""
    try:
        key = ref.valkey_key(_RECORD_KIND, run_id)
    except KeyPartError:
        return None
    found = _records(client, [key])
    return found[0] if found else None


def _end_fields(
    jobs: ClusterJobs, job: ClusterJob | None, moment: datetime
) -> dict[str, str] | None:
    """The fields that the end of `job` writes, or None while it runs."""
    if job is None:
        return {"gone": "true"}
    if job.state is JobState.RUNNING:
        return None
    fields = {"ended_at": (job.ended or moment).isoformat(), "state": job.state.value}
    message = job.counts_json if job.workflow else jobs.termination_message(job.name)
    if message:
        try:
            counts = RunCounts.model_validate_json(message)
        except ValidationError:
            label = "Workflow" if job.workflow else "Job"
            logger.warning(
                "The record of %s %s has no counts: its output holds no run counts",
                label,
                job.name,
            )
        else:
            fields |= {name: str(value) for name, value in counts.model_dump().items()}
    return fields


def _reconciled_repos(client: ValkeyClient, own: RepoRef) -> list[RepoRef]:
    """`own`, and each repository of `runs:all` that `service.repos` does not name. Such a
    repository has no recover row: a repository of `infra.repos` alone, or a removed one."""
    served = {RepoRef(name).key for name in load_settings().service.repos}
    members = client.execute("ZRANGEBYSCORE", service_key(_INDEX_KIND, "all"), "-inf", "+inf")
    recorded = {str(member).rpartition(":")[0] for member in members}
    return [own, *(RepoRef(key) for key in sorted(recorded - served - {own.key}))]


def _reconcile_repo(
    client: ValkeyClient, jobs: ClusterJobs, ref: RepoRef, now: datetime | None
) -> None:
    """Write the end of each open run record of `ref`. The records are read before the Jobs are
    listed, so a Job that the Service creates during the step is never marked gone."""
    held = read_runs(client, ref, None, None)
    open_runs = [run for run in held if run.ended_at is None and not run.gone]
    if not open_runs:
        return
    selector = {
        MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
        OWNER_LABEL: ref.owner_label,
        REPO_LABEL: ref.repo_label,
    }
    listed = (*jobs.list_jobs(selector), *jobs.list_workflows(selector))
    by_uid = {job.uid: job for job in listed}
    moment = now or datetime.now(UTC)
    for run in open_runs:
        if fields := _end_fields(jobs, by_uid.get(run.run_id), moment):
            _write(client, ref, run.run_id, run.item, fields, moment=moment)


def reconcile_runs(jobs: ClusterJobs, repo: str, now: datetime | None = None) -> None:
    """Write the end of each open run record of `repo`, and of each repository that has no row of
    its own (`_reconciled_repos`): the end time, the Job state and the counts of a Job that ended,
    and `gone` for a Job that the cluster no longer holds.

    It never raises for a Valkey or a cluster that fails: it logs one warning, and the next round
    writes what this one did not.
    """
    tier = roadmap_state_tier()
    if tier is None:
        return
    try:
        for ref in _reconciled_repos(tier.client, RepoRef(repo)):
            _reconcile_repo(tier.client, jobs, ref, now)
    except (ValkeyError, ClusterJobError) as error:
        logger.warning("The run records are not up to date after the row of %s: %s", repo, error)


__all__ = [
    "RunRecord",
    "read_run",
    "read_runs",
    "reconcile_runs",
    "record_run_start",
    "workflow_start_recorder",
]
