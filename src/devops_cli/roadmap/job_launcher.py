"""The one seam that makes the Job of a Service row from the suspended CronJob
`devops-cli-runner` (#5027, ADR 0049).

A row gives a `RunnerUnit`: the row, the repository and the item, the args of the command, the
size of the pod, the name, the deadline, and its own labels and annotations. The seam builds the
Job with `build_job`: the runner image and resources of the row's CronJob template, the args only,
the worker count read from that template (#7422, #10536), a GitHub token
for the one repository, and the labels of ADR 0022 with the component `roadmap-<row>`. The
admission policy `roadmap-service-jobs` admits that Job. Only the implement Job carries the label
`implement-repo`, so the implement lock counts no Job of another row. The Job of another row sends
its telemetry as `roadmap-<row>`. A `WorkflowLauncher` takes this place after the engine step
(#4566).

**The model limit.** The implement, stage and fix-checks Jobs each run a model. At most
`roadmap.model_jobs` of them run at once in the cluster, for every repository together
(`model_slots`). A fix-checks Job that finds no free place is created suspended: the Job
controller starts no pod, and the Job waits in the cluster, so a restart of the Service loses
nothing. The implement and stage rows leave the place of each waiting fix Job free, and the watch
row resumes the waiting fix Jobs, oldest first, so a fix Job goes before a new implement or stage
Job. A waiting fix Job holds a place only while `roadmap.fix_checks.mode` is not `off`, its
repository is in `service.repos`, and it has waited at most `roadmap.fix_checks.max_wait_minutes`
(#6018): only the watch row of its own repository resumes it, and the watch row deletes it after
that limit (`stale`).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any, Final

from devops_cli.config.constants import (
    CONST_GITHUB_APP_TOKEN_REPOSITORY_SETTING,
    CONST_SERVICE_METRIC_JOB_CREATE_REFUSED,
)
from devops_cli.config.env import setting_variables
from devops_cli.config.settings import load_settings
from devops_cli.exceptions.k8s import ClusterJobRefusedError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    COMPONENT_LABEL,
    FIX_CHECKS_COMPONENT,
    FIX_CONFLICT_COMPONENT,
    MANAGED_BY_LABEL,
    MANAGED_BY_LABEL_VALUE,
    MODEL_COMPONENTS,
    OWNER_LABEL,
    PLANNER_TEMPLATE,
    REPO_LABEL,
    UNIT_KEY_ANNOTATION,
    JobTemplate,
    build_job,
    build_scan_job,
    otel_instance_env,
    scan_job_name,
)
from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.implement.implement_size import (
    WORKERS_VARIABLE,
    runner_template,
    template_cpu,
)
from devops_cli.roadmap.pause import is_service_poll_paused
from devops_cli.roadmap.run_record import record_run_start
from devops_cli.telemetry.metrics import GLOBAL_METRICS

logger = logging.getLogger(__name__)

# The variable of the OpenTelemetry service name. The template sets `roadmap-implement`.
_SERVICE_NAME_VARIABLE: Final[str] = "OTEL_SERVICE_NAME"
# The annotation of the time (epoch seconds) at which the Service created a Job of a row: the
# order of the fix Jobs that wait.
CREATED_AT_ANNOTATION: Final[str] = "roadmap.devops-cli/created-at"


@dataclass(frozen=True)
class RunnerUnit:
    """One Job of the row `row` from its runner CronJob template: the args of its command, its
    name, its `activeDeadlineSeconds`, the labels and the annotations of the row, and whether it
    starts suspended."""

    row: ServiceRow
    repo: RepoRef
    item: int | None
    args: tuple[str, ...]
    name: str
    deadline: int
    labels: Mapping[str, str] = field(default_factory=dict[str, str])
    annotations: Mapping[str, str] = field(default_factory=dict[str, str])
    suspend: bool = False

    @property
    def template(self) -> JobTemplate:
        """The suspended CronJob template for this row (#10536)."""
        return runner_template(self.row)

    @property
    def env(self) -> dict[str, str]:
        """The plain environment values: a GitHub token for the one repository, the unique
        `service.instance.id` equal to the Job name (#8463), and for a row other than implement
        the telemetry name `roadmap-<row>`. `PYTEST_XDIST_AUTO_NUM_WORKERS` is read from the
        chosen CronJob template."""
        env = {
            setting_variables()[CONST_GITHUB_APP_TOKEN_REPOSITORY_SETTING]: self.repo.display,
            **otel_instance_env(self.name),
        }
        if self.row is not ServiceRow.IMPLEMENT:
            env[_SERVICE_NAME_VARIABLE] = f"roadmap-{self.row}"
        return env


def _options(unit: RunnerUnit, cronjob: Mapping[str, Any]) -> dict[str, Any]:
    """The arguments of `build_job` for `unit`, but the CronJob, the args and the name."""
    cpu = template_cpu(cronjob, unit.template)
    return {
        "template": unit.template,
        "env": {**unit.env, WORKERS_VARIABLE: cpu},
        "labels": unit.labels,
        "deadline": unit.deadline,
        "annotations": unit.annotations,
        "repo": unit.repo,
        "item": unit.item,
        "row": unit.row,
        "suspend": unit.suspend,
        "private_rules_path": load_settings().roadmap.brain.private_rules_path,
    }


def runner_job(cronjob: dict[str, Any], unit: RunnerUnit) -> dict[str, Any]:
    """The Job that `launch` creates for `unit` from `cronjob`, and that `dry_run` sends as a dry
    run. Pure: it makes no request."""
    return build_job(cronjob, list(unit.args), unit.name, **_options(unit, cronjob))


@contextmanager
def refusal_noted(row: ServiceRow | str, repo: RepoRef) -> Iterator[None]:
    """Set the gauge of the refused creates of `row` for `repo` from the create in its body: 1 and
    an ERROR line with the message of the API server when the API refuses it with 403 or 422, and
    0 when the API accepts it. A create that gets 409 or no answer leaves the gauge as it was,
    because neither tells what the policy says. The error goes on (#9493)."""
    labels = {"row": str(row), "repo": repo.key}
    try:
        yield
    except ClusterJobRefusedError as error:
        GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_JOB_CREATE_REFUSED, 1.0, labels=labels)
        logger.exception(
            MESSAGES.k8s.job_create_refused.format(row=row, repo=repo.key, message=error.message),
            extra=labels,
        )
        raise
    GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_JOB_CREATE_REFUSED, 0.0, labels=labels)


def launch(jobs: ClusterJobs, unit: RunnerUnit, *, cronjob: dict[str, Any] | None = None) -> str:
    """Create the Job of `unit` from CronJob `devops-cli-runner`, or from `cronjob` when the
    caller read it, write the start of its run record (#4589), and give its name.

    Raises ClusterJobExistsError when a Job of the name exists (409), and ClusterJobError when the
    CronJob is missing, a Service maintenance pause is active, or the API refuses the create.
    """
    from devops_cli.exceptions.k8s import ClusterJobError

    if is_service_poll_paused():
        raise ClusterJobError(
            "Service maintenance pause is active; refusing to create a new runner Job."
        )
    record = partial(
        record_run_start,
        repo=unit.repo,
        row=unit.row,
        item=unit.item,
        job=unit.name,
        deadline=unit.deadline,
    )
    with refusal_noted(unit.row, unit.repo):
        template_obj = cronjob if cronjob is not None else jobs.cronjob(unit.template)
        return jobs.create(
            list(unit.args),
            name=unit.name,
            cronjob=template_obj,
            created=record,
            **_options(unit, template_obj),
        )


def dry_run(jobs: ClusterJobs, unit: RunnerUnit, *, cronjob: dict[str, Any]) -> str:
    """Send the create of the Job of `unit` as a dry run: the API server runs its admission and
    makes no Job. It is `launch` with `dry_run`, and it does not stop for a Service maintenance
    pause, which is no refusal of the API. The error of the create goes on, as `launch` raises it
    (#9493)."""
    with refusal_noted(unit.row, unit.repo):
        return jobs.create(
            list(unit.args),
            name=unit.name,
            cronjob=cronjob,
            dry_run=True,
            **_options(unit, cronjob),
        )


@dataclass(frozen=True)
class ScanUnit:
    """One review scan Job built from `PLANNER_TEMPLATE` (`devops-cli-scan-run`, ADR 0076)."""

    repo: RepoRef
    pull: int
    head: str
    base: str
    worktree_rel: str
    name: str = ""

    @property
    def job_name(self) -> str:
        return self.name or scan_job_name(self.pull, self.head)


def scan_job(cronjob: dict[str, Any], unit: ScanUnit) -> dict[str, Any]:
    """Build the review scan Job manifest for `unit` from `cronjob`. Pure: makes no request."""
    return build_scan_job(
        cronjob,
        repo=unit.repo,
        pull=unit.pull,
        head=unit.head,
        base=unit.base,
        worktree_rel=unit.worktree_rel,
        name=unit.job_name,
    )


def launch_scan(jobs: ClusterJobs, unit: ScanUnit, *, cronjob: dict[str, Any] | None = None) -> str:
    """Create the review scan Job for `unit` from CronJob `devops-cli-scan-run` (ADR 0076)."""
    from devops_cli.exceptions.k8s import ClusterJobError

    if is_service_poll_paused():
        raise ClusterJobError(
            "Service maintenance pause is active; refusing to create a new scan Job."
        )
    clean_rel = unit.worktree_rel.lstrip("/")
    args = [
        "review",
        "branch",
        "--repo",
        f"/repo/{clean_rel}",
        "--base",
        unit.base,
        "--static-scan-only",
    ]
    with refusal_noted(ServiceRow.REVIEW, unit.repo):
        return jobs.create(
            args,
            name=unit.job_name,
            template=PLANNER_TEMPLATE,
            cronjob=cronjob,
            repo=unit.repo,
            annotations={UNIT_KEY_ANNOTATION: f"{unit.pull}:{unit.head}"},
        )


@dataclass(frozen=True)
class ModelSlots:
    """The model Jobs of the cluster against `roadmap.model_jobs`: the limit, the Jobs that run,
    and the fix-checks Jobs that wait suspended and hold a place, oldest first."""

    limit: int
    running: int = 0
    waiting: tuple[ClusterJob, ...] = ()

    @property
    def for_fix(self) -> int:
        """The places that a fix Job may take: a waiting fix Job waits for no other Job."""
        return max(self.limit - self.running, 0)

    @property
    def for_new(self) -> int:
        """The places that a new implement or stage Job may take: each waiting fix Job holds
        one."""
        return max(self.limit - self.running - len(self.waiting), 0)


def created_at(job: ClusterJob) -> int:
    """The time (epoch seconds) at which the Service created `job`, from its annotation, or 0
    when it has none."""
    text = job.annotations.get(CREATED_AT_ANNOTATION, "")
    return int(text) if text.isdecimal() else 0


def waits(job: ClusterJob) -> bool:
    """Whether `job` is a fix Job that waits suspended for a model place."""
    return (
        job.suspended
        and job.state is JobState.RUNNING
        and job.labels.get(COMPONENT_LABEL) in {FIX_CHECKS_COMPONENT, FIX_CONFLICT_COMPONENT}
    )


def stale(job: ClusterJob, now: datetime) -> bool:
    """Whether the waiting fix Job `job` has waited longer than its row's `max_wait_minutes`
    at `now`. A Job with no time of creation is stale."""
    roadmap = load_settings().roadmap
    minutes = (
        roadmap.fix_conflict.max_wait_minutes
        if job.labels.get(COMPONENT_LABEL) == FIX_CONFLICT_COMPONENT
        else roadmap.fix_checks.max_wait_minutes
    )
    limit = timedelta(minutes=minutes)
    return waits(job) and now - datetime.fromtimestamp(created_at(job), UTC) > limit


def oldest_first(jobs: Iterable[ClusterJob]) -> tuple[ClusterJob, ...]:
    """`jobs` in the order of their creation, oldest first."""
    return tuple(sorted(jobs, key=lambda job: (created_at(job), job.name)))


def _service_repos() -> frozenset[tuple[str, str]]:
    """The values of the labels owner and repo of each repository of `service.repos`."""
    refs = (RepoRef(repo) for repo in load_settings().service.repos)
    return frozenset((ref.owner_label, ref.repo_label) for ref in refs)


def model_slots(jobs: ClusterJobs, *, now: datetime | None = None) -> ModelSlots:
    """The model Jobs that run and wait in the cluster at `now`, as the module says: the Jobs and
    the stage Workflows (#6594) of the Service (`app.kubernetes.io/managed-by: devops-cli`) whose
    component is a model component
    and that have not ended. A suspended fix Job waits while `roadmap.fix_checks.mode` is not
    `off`, its repository is in `service.repos`, and it is not `stale`.

    Raises ClusterJobError when the API refuses the list.
    """
    roadmap = load_settings().roadmap
    moment = now or datetime.now(UTC)
    listed = jobs.list_units({MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE})
    live = [
        job
        for job in listed
        if job.labels.get(COMPONENT_LABEL) in MODEL_COMPONENTS and job.state is JobState.RUNNING
    ]
    served = _service_repos()
    active_wait = roadmap.fix_checks.mode != "off" or roadmap.fix_conflict.mode != "off"
    waiting = (
        oldest_first(
            job
            for job in live
            if waits(job)
            and (job.labels.get(OWNER_LABEL), job.labels.get(REPO_LABEL)) in served
            and not stale(job, moment)
            and (
                roadmap.fix_conflict.mode != "off"
                if job.labels.get(COMPONENT_LABEL) == FIX_CONFLICT_COMPONENT
                else roadmap.fix_checks.mode != "off"
            )
        )
        if active_wait
        else ()
    )
    running = sum(1 for job in live if not job.suspended)
    return ModelSlots(roadmap.model_jobs, running, waiting)


__all__ = [
    "CREATED_AT_ANNOTATION",
    "ModelSlots",
    "RunnerUnit",
    "created_at",
    "is_service_poll_paused",
    "launch",
    "model_slots",
    "oldest_first",
    "runner_job",
    "stale",
    "waits",
]
