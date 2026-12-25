"""The Kubernetes API calls of the Jobs that the roadmap Service creates (#2667).

The Service builds a Job from a suspended CronJob's template (`cluster_job.build_job`), creates
it, lists the Jobs of a repository, reads the tail of the log of a Job's pod, and deletes a
waiting fix-checks Job (#6018). It makes the stage unit of an item as an Argo Workflow
(`cluster_job.stage_workflow`) and lists, reads and deletes it by its labels (#6594): a listed
Workflow is a `ClusterJob` with `workflow` set, so a caller reads the state of both kinds in one
form. It uses the
process's `KubernetesService`, so a pod connects with its projected service account token and a
test connects to the fake cluster. The generic `CustomObjectsApi` reaches `batch/v1` `jobs` and
`cronjobs`, as it reaches the custom resources, and returns the objects as dicts. The same
client reaches `argoproj.io` `workflows`.

`devops k8s run-job` uses it too, with the context of its option (#8507). Each call has a connect
bound and a read bound (`_REQUEST_TIMEOUT`). They limit the silence of the API server, not the
total time of a call, and the client sends a GET again after a connect error (urllib3 `Retry(3)`).

A caller catches one error type: every call of `ClusterJobs` raises `ClusterJobError` for a refusal
of the API server, for a connection that fails (urllib3's errors and `OSError`) and for a context
that the kubeconfig does not name. The error that caused it is the `__cause__`.
"""

from __future__ import annotations

import functools
import json
from collections.abc import Callable, Generator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from devops_cli.config.defaults import DEFAULT_K8S_CONNECT_TIMEOUT_SECONDS
from devops_cli.exceptions.k8s import ClusterJobError, ClusterJobExistsError, ClusterJobRefusedError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.api import (
    CoreApi,
    CustomObjectsApi,
    api_error_type,
    call_errors,
    described_call_error,
)
from devops_cli.k8s.cluster_job import (
    COMPONENT_LABEL,
    DEFAULT_TEMPLATE,
    JOB_NAME_LABEL,
    JOB_NAME_LABEL_VALUE,
    JOB_NAMESPACE,
    JOB_POD_SELECTOR_LABEL,
    LARGE_MODEL_COMPONENTS,
    WORKFLOW_POD_SELECTOR_LABEL,
    JobTemplate,
    build_job,
    image_digest,
    job_name,
)
from devops_cli.k8s.service import KubernetesService, PodLogStream, read_pod_log_text
from devops_cli.lang import MESSAGES
from devops_cli.models.k8s import is_restartable

_BATCH = ("batch", "v1")
_APPS = ("apps", "v1")
_ARGO = ("argoproj.io", "v1alpha1")
_NOT_FOUND = 404
_CONFLICT = 409
# The statuses of a create that the API server refuses: an admission policy and a Role give 403, a
# schema gives 422 (#9493). The value of `dry_run` that runs admission and stores nothing.
_CREATE_REFUSED = frozenset({403, 422})
_DRY_RUN = "All"
# The read bound of one API call: the time that the API server may send no byte (#8507).
_API_READ_TIMEOUT_SECONDS = 10.0
_REQUEST_TIMEOUT = (DEFAULT_K8S_CONNECT_TIMEOUT_SECONDS, _API_READ_TIMEOUT_SECONDS)
# The longest text of the status message of the API server that an error keeps.
_STATUS_MESSAGE_CHARS = 512
# The conditions of a Job that ended.
_END_CONDITIONS = frozenset({"Complete", "Failed"})
# The phases of a Workflow that ended, and the node type of a Workflow that is a pod.
_WORKFLOW_ENDED = {"Succeeded": "succeeded", "Failed": "failed", "Error": "failed"}
_POD_NODE = "Pod"
# The phases of a pod that has not ended: it holds its memory request when it has a node.
_LIVE_POD_PHASES = frozenset({"Pending", "Running"})
# The phases of a pod that ended: the not-ready rule counts no pod in one of them.
_ENDED_POD_PHASES = frozenset({"Succeeded", "Failed"})
# The conditions that a pod holds when it is ready, and that start the not-ready clock when not True.
_NOT_READY_CONDITIONS = frozenset({"PodScheduled", "Initialized", "Ready"})
# The containers that Argo adds to the pod of a Workflow. The log and the end of a unit are those of
# the containers of its template.
_ARGO_CONTAINERS = frozenset({"init", "wait"})
# The `type` of the node of a container of a `containerSet`, and the container whose exit code
# Argo records for the pod.
_CONTAINER_NODE = "Container"
_MAIN_CONTAINER = "main"
# The reason of a failed Job whose deadline passed, which a failed Workflow gets from its message.
_DEADLINE_REASON = "DeadlineExceeded"


def _call_failed(error: Exception) -> ClusterJobError:
    """The error for a call that got no reply, or no usable one: the first line of the error."""
    return ClusterJobError(MESSAGES.k8s.job_call_failed.format(error=described_call_error(error)))


def _one_error[**Params, Result](call: Callable[Params, Result]) -> Callable[Params, Result]:
    """Make `call` raise `ClusterJobError` for each error of `call_errors()` that it lets through,
    with the error as the cause. A refusal of the API server is a `ClusterJobError` already."""

    @functools.wraps(call)
    def guarded(*args: Params.args, **kwargs: Params.kwargs) -> Result:
        try:
            return call(*args, **kwargs)
        except call_errors() as error:
            raise _call_failed(error) from error

    return guarded


class JobState(StrEnum):
    """Where a Job is: it has not ended, or it has the condition Complete or Failed."""

    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(frozen=True)
class ClusterJob:
    """A Job of namespace `devops` as the API lists it: its state, the time its pod started (None
    until the Job controller sets it), the `activeDeadlineSeconds` in force (None when it sets
    none), its annotations, the time it got the condition Complete or Failed (None until it
    ends, #4845), its labels, and the reason and the message of its condition Failed, such as
    `DeadlineExceeded`, `BackoffLimitExceeded` or `PodFailurePolicy` (empty until it fails,
    #4559). `suspended` is true while `spec.suspend` holds the Job: the controller starts no pod
    (#5027). `workflow` is true for an Argo Workflow (#6594): its state is its phase, and
    `exit_code` is the exit code of the command of the container `main` of its last pod, None
    when that command has none: a pod that a disruption, a failed init container or a failed
    dependency of `main` ended. `has_pod` is true when the Workflow has a Pod node in any phase,
    and `pod_started` is the start of its newest Pod node (#10051). `uid` is the `metadata.uid`
    of the object, the run id of its record (#4589)."""

    name: str
    state: JobState
    started: datetime | None = None
    deadline: int | None = None
    annotations: Mapping[str, str] = field(default_factory=dict[str, str])
    ended: datetime | None = None
    labels: Mapping[str, str] = field(default_factory=dict[str, str])
    reason: str = ""
    message: str = ""
    suspended: bool = False
    workflow: bool = False
    exit_code: int | None = None
    has_pod: bool = True
    pod_started: datetime | None = None
    uid: str = ""
    counts_json: str = ""


@dataclass(frozen=True)
class PodEnd:
    """What the status of the pod of a Job says of its end: the exit status of its terminated
    container (None when no container terminated) and the reason of that termination (such as
    `OOMKilled` or `Error`), and the reason and the message of the pod (such as `Evicted` and the
    message of the kubelet that names the volume and its limit, #5960). Each text is empty when
    the status has none."""

    exit_status: int | None = None
    container_reason: str = ""
    reason: str = ""
    message: str = ""


@dataclass(frozen=True)
class JobPodSnapshot:
    """Status snapshot of one pod belonging to a Job (#5524). `unschedulable_since` is the time
    that the condition `PodScheduled` became False with the reason `Unschedulable`, and None for a
    pod that the scheduler placed or has not judged (#10615). `node` is the node that the scheduler
    placed the pod on, and empty for a pod that has none (#11248). `not_ready_since` is the
    earliest time that one of the conditions `PodScheduled`, `Initialized` and `Ready` was not
    True, and None for a pod in phase `Succeeded` or `Failed` or a pod with all three True.
    `not_ready` names the containers of the pod whose `ready` is false, init containers first, each
    as `name:reason` when it has a waiting reason (#10926)."""

    phase: str = ""
    end: PodEnd = field(default_factory=PodEnd)
    unschedulable_since: datetime | None = None
    node: str = ""
    not_ready_since: datetime | None = None
    not_ready: tuple[str, ...] = ()


def _started(job: Mapping[str, Any]) -> datetime | None:
    """The `status.startTime` of a Job as a time, or None when the controller has not set it."""
    text = (job.get("status") or {}).get("startTime")
    return datetime.fromisoformat(text) if text else None


def _ended(job: Mapping[str, Any]) -> datetime | None:
    """The `lastTransitionTime` of the condition Complete or Failed of a Job as a time, or None
    while the Job runs or when the controller set no time."""
    for condition in ((job.get("status") or {}).get("conditions")) or []:
        if condition.get("type") in _END_CONDITIONS and condition.get("status") == "True":
            text = condition.get("lastTransitionTime")
            return datetime.fromisoformat(text) if text else None
    return None


def _failed(job: Mapping[str, Any]) -> Mapping[str, Any]:
    """The condition Failed of a Job when it is True, else an empty mapping."""
    for condition in ((job.get("status") or {}).get("conditions")) or []:
        if condition.get("type") == "Failed" and condition.get("status") == "True":
            found: Mapping[str, Any] = condition
            return found
    return {}


def _unschedulable_since(status: Any) -> datetime | None:
    """The transition time of the condition `PodScheduled=False` with the reason `Unschedulable`
    of a pod status, or None when the pod has no such condition."""
    for condition in getattr(status, "conditions", None) or []:
        if (
            condition.type == "PodScheduled"
            and condition.status == "False"
            and condition.reason == "Unschedulable"
        ):
            moved: datetime | None = condition.last_transition_time
            return moved
    return None


def _not_ready_since(status: Any) -> datetime | None:
    """The earliest `last_transition_time` among the conditions `PodScheduled`, `Initialized` and
    `Ready` of a pod status whose status is not `True`, or None when the pod has none of them not
    `True`."""
    times = [
        condition.last_transition_time
        for condition in getattr(status, "conditions", None) or []
        if condition.type in _NOT_READY_CONDITIONS
        and condition.status != "True"
        and condition.last_transition_time is not None
    ]
    return min(times) if times else None


def _not_ready_containers(status: Any) -> tuple[str, ...]:
    """The containers of a pod status whose `ready` is false, the init containers first, each as
    `name:reason` from its waiting state and as `name` when it has no waiting reason."""
    found: list[str] = []
    for group in ("init_container_statuses", "container_statuses"):
        for container in getattr(status, group, None) or []:
            if getattr(container, "ready", False):
                continue
            name = str(getattr(container, "name", None) or "")
            waiting = getattr(getattr(container, "state", None), "waiting", None)
            reason = str(getattr(waiting, "reason", None) or "") if waiting is not None else ""
            found.append(f"{name}:{reason}" if reason else name)
    return tuple(found)


def _node_of(pod_obj: Any) -> str:
    """The node that the scheduler placed the pod on, or "" for a pod that has none."""
    return str(getattr(getattr(pod_obj, "spec", None), "node_name", None) or "")


def _pod_snapshot(pod_obj: Any) -> JobPodSnapshot:
    """Extract phase and termination details from one Kubernetes pod object."""
    status = getattr(pod_obj, "status", None)
    waiting = _unschedulable_since(status)
    node = _node_of(pod_obj)
    phase = str(getattr(status, "phase", None) or "")
    not_ready_since = None if phase in _ENDED_POD_PHASES else _not_ready_since(status)
    not_ready = _not_ready_containers(status)
    reason = str(getattr(status, "reason", None) or "")
    message = str(getattr(status, "message", None) or "")
    ended = _ended_by(pod_obj)
    if ended is None:
        return JobPodSnapshot(
            phase=phase,
            end=PodEnd(reason=reason, message=message),
            unschedulable_since=waiting,
            node=node,
            not_ready_since=not_ready_since,
            not_ready=not_ready,
        )
    _, code, ended_reason = ended
    return JobPodSnapshot(
        phase=phase,
        end=PodEnd(code, ended_reason, reason, message),
        unschedulable_since=waiting,
        node=node,
        not_ready_since=not_ready_since,
        not_ready=not_ready,
    )


def _matches_job_pod(pod_obj: Any, name: str) -> bool:
    """Return True unless the pod's job-name label explicitly names a different Job."""
    metadata = getattr(pod_obj, "metadata", None)
    labels = getattr(metadata, "labels", None) or {}
    if JOB_POD_SELECTOR_LABEL in labels:
        return bool(labels[JOB_POD_SELECTOR_LABEL] == name)
    return True


def _listed(job: Mapping[str, Any]) -> ClusterJob:
    failed = _failed(job)
    return ClusterJob(
        job["metadata"]["name"],
        job_state(job),
        started=_started(job),
        deadline=(job.get("spec") or {}).get("activeDeadlineSeconds"),
        annotations=dict(job["metadata"].get("annotations") or {}),
        ended=_ended(job),
        labels=dict(job["metadata"].get("labels") or {}),
        reason=str(failed.get("reason") or ""),
        message=str(failed.get("message") or ""),
        suspended=bool((job.get("spec") or {}).get("suspend")),
        uid=str(job["metadata"].get("uid") or ""),
    )


def job_state(job: Mapping[str, Any]) -> JobState:
    """The state of a Job object: Complete or Failed once the Job controller says so."""
    conditions = ((job.get("status") or {}).get("conditions")) or []
    true = {c.get("type") for c in conditions if c.get("status") == "True"}
    if "Complete" in true:
        return JobState.SUCCEEDED
    return JobState.FAILED if "Failed" in true else JobState.RUNNING


def _pod_nodes(status: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The Pod nodes of a Workflow, in any phase."""
    return [
        node
        for node in (status.get("nodes") or {}).values()
        if isinstance(node, Mapping) and node.get("type") == _POD_NODE
    ]


def _main_waited_in_vain(status: Mapping[str, Any], pod_node: Mapping[str, Any]) -> bool:
    """Whether a container of the `containerSet` pod of `pod_node` other than `main` did not
    succeed. Argo keeps a `Container` node for each one. In the templates of this project `main`
    waits for each of them, so it did not run its command, and its exit code is that of the Argo
    executor (#10284)."""
    return any(
        isinstance(node, Mapping)
        and node.get("type") == _CONTAINER_NODE
        and node.get("boundaryID") == pod_node.get("id")
        and not str(node.get("name") or "").endswith(f".{_MAIN_CONTAINER}")
        and node.get("phase") != "Succeeded"
        for node in (status.get("nodes") or {}).values()
    )


def _main_exit_code(status: Mapping[str, Any]) -> int | None:
    """The exit code of the command of the container `main` of the last pod of a Workflow, read
    from its pod nodes (Argo records it in `outputs.exitCode`), or None when that command has
    none. A retried unit has one pod node for each pod, so the last one by its start time is the
    pod that ended it."""
    nodes = _pod_nodes(status)
    if not nodes:
        return None
    last = max(nodes, key=lambda node: str(node.get("startedAt") or ""))
    if _main_waited_in_vain(status, last):
        return None
    text = str(((last.get("outputs") or {}).get("exitCode")) or "")
    return int(text) if text.lstrip("-").isdigit() else None


def workflow_state(workflow: Mapping[str, Any]) -> JobState:
    """The state of a Workflow: its phase `Succeeded`, `Failed` or `Error`, else running."""
    phase = str((workflow.get("status") or {}).get("phase") or "")
    return JobState(_WORKFLOW_ENDED.get(phase, JobState.RUNNING.value))


def _newest_pod_start(nodes: list[Mapping[str, Any]]) -> datetime | None:
    """The latest `startedAt` of the Pod nodes, or None when none has a start time. A Pod node has
    one from its creation, also while its pod is `Pending`."""
    return max(
        (datetime.fromisoformat(text) for node in nodes if (text := node.get("startedAt"))),
        default=None,
    )


def _workflow_counts_output(status: Mapping[str, Any]) -> str:
    """Return the `counts` output parameter JSON string from an Argo Workflow status, or `""`."""
    outputs = status.get("outputs")
    if not isinstance(outputs, Mapping):
        return ""
    parameters = outputs.get("parameters")
    if not isinstance(parameters, list):
        return ""
    for param in parameters:
        if isinstance(param, Mapping) and param.get("name") == "counts":
            return str(param.get("value") or "")
    return ""


def _listed_workflow(workflow: Mapping[str, Any]) -> ClusterJob:
    status = workflow.get("status") or {}
    state = workflow_state(workflow)
    code = _main_exit_code(status)
    failed = state is JobState.FAILED
    message = str(status.get("message") or "") if failed else ""
    if failed and code is not None:
        message = f"{message} Container main ended with exit code {code}.".strip()
    started, ended = status.get("startedAt"), status.get("finishedAt")
    pod_nodes = _pod_nodes(status)
    return ClusterJob(
        workflow["metadata"]["name"],
        state,
        started=datetime.fromisoformat(started) if started else None,
        deadline=(workflow.get("spec") or {}).get("activeDeadlineSeconds"),
        annotations=dict(workflow["metadata"].get("annotations") or {}),
        ended=datetime.fromisoformat(ended) if ended and state is not JobState.RUNNING else None,
        labels=dict(workflow["metadata"].get("labels") or {}),
        reason=_DEADLINE_REASON if failed and "deadline" in message.lower() else "",
        message=message,
        workflow=True,
        exit_code=code,
        has_pod=bool(pod_nodes),
        pod_started=_newest_pod_start(pod_nodes),
        uid=str(workflow["metadata"].get("uid") or ""),
        counts_json=_workflow_counts_output(status),
    )


def _pod_selector(name: str, workflow: bool) -> str:
    """The label selector of the pods of Job `name`, or of Workflow `name` with `workflow`."""
    return f"{WORKFLOW_POD_SELECTOR_LABEL if workflow else JOB_POD_SELECTOR_LABEL}={name}"


def _active_or_newest_pod(pods: list[Any]) -> Any:
    """Pick a Running pod if present, else the newest pod by creation timestamp (#3105)."""
    epoch = datetime.min.replace(tzinfo=UTC)

    def _key(item: Any) -> tuple[int, datetime]:
        phase = str(getattr(getattr(item, "status", None), "phase", None) or "")
        created = getattr(getattr(item, "metadata", None), "creation_timestamp", None) or epoch
        return (1 if phase == "Running" else 0, created)

    return max(pods, key=_key)


def _one_container(job_pod: Any) -> bool:
    """Whether the pod has one container and no init container, as of the one-container runner
    template."""
    spec = getattr(job_pod, "spec", None)
    containers = getattr(spec, "containers", None) or []
    return not getattr(spec, "init_containers", None) and len(containers) <= 1


def _statuses(status: Any) -> list[Any]:
    """The container statuses of a pod in the order that its containers run: the init
    containers, then the app containers."""
    return [
        *(getattr(status, "init_container_statuses", None) or []),
        *(getattr(status, "container_statuses", None) or []),
    ]


def _terminated(container: Any) -> tuple[int, str] | None:
    """The exit status and the reason of a container that ended, read from `state` and then from
    `lastState` (#3727), or None for a container that has not ended."""
    for state in (getattr(container, "state", None), getattr(container, "last_state", None)):
        terminated = getattr(state, "terminated", None) if state is not None else None
        code = getattr(terminated, "exit_code", None) if terminated is not None else None
        if code is not None:
            return int(code), str(getattr(terminated, "reason", None) or "")
    return None


def _sidecar_names(pod: Any) -> frozenset[str]:
    """The names of the sidecars of the pod: the init containers of `spec.init_containers` whose
    `restartPolicy` is `Always`. They keep running beside the containers of the unit, so the log
    and the end of the unit are never theirs."""
    spec = getattr(pod, "spec", None)
    return frozenset(
        str(getattr(container, "name", "") or "")
        for container in (getattr(spec, "init_containers", None) or [])
        if is_restartable(container)
    )


def _unit_statuses(pod: Any) -> list[Any]:
    """The container statuses of the containers of the unit of `pod`, in the order that they ran:
    the init containers, then the app containers, without the Argo containers and the sidecars."""
    left_out = _ARGO_CONTAINERS | _sidecar_names(pod)
    return [
        container
        for container in _statuses(getattr(pod, "status", None))
        if str(getattr(container, "name", "") or "") not in left_out
    ]


def _ended_by(pod: Any) -> tuple[str, int, str] | None:
    """The name, the exit status and the reason of the container that ended the pod: the first
    that failed, in the order that the containers of the unit ran, else the last one that ended.
    The Argo containers and the sidecars of the pod are not containers of the unit. None when no
    container of the unit ended."""
    ends = [
        (str(getattr(container, "name", "") or ""), *end)
        for container in _unit_statuses(pod)
        if (end := _terminated(container)) is not None
    ]
    return next((end for end in ends if end[1] != 0), ends[-1] if ends else None)


def _running_or_ended(pod: Any) -> str | None:
    """The name of the container of the unit that runs, else of the container of the unit that
    ended the pod, else None for a pod that has started no container of the unit. The Argo
    containers and the sidecars of the pod are left out."""
    for container in _unit_statuses(pod):
        state = getattr(container, "state", None)
        if getattr(state, "running", None) is not None:
            return str(getattr(container, "name", "") or "")
    ended = _ended_by(pod)
    return ended[0] if ended is not None else None


def _status_of(pod: Any, container: str) -> Any | None:
    """The status of `container` in the pod, from the init containers and the app containers, or
    None when the pod reports none for it yet."""
    return next(
        (
            status
            for status in _statuses(getattr(pod, "status", None))
            if getattr(status, "name", None) == container
        ),
        None,
    )


def container_started(pod: Any, container: str) -> bool:
    """Whether `container` of the pod runs or ended: it has started, or it has an exit code."""
    status = _status_of(pod, container)
    if status is None:
        return False
    running = getattr(getattr(status, "state", None), "running", None)
    return running is not None or _terminated(status) is not None


def container_exit_code(pod: Any, container: str) -> int | None:
    """The exit code of `container` of the pod, read as `_terminated` reads it, or None while the
    container has not ended or the pod reports no status for it."""
    status = _status_of(pod, container)
    ended = _terminated(status) if status is not None else None
    return ended[0] if ended is not None else None


class ClusterJobs:
    """Create, list, read and delete the Jobs of namespace `devops` through the Kubernetes API."""

    def __init__(
        self, service: KubernetesService | None = None, context: str | None = None
    ) -> None:
        self._service = service or KubernetesService.get_instance()
        self._context = context

    def _core(self) -> CoreApi:
        return self._service.core_api(self._context)

    def _custom(self) -> CustomObjectsApi:
        return self._service.custom_objects_api(self._context)

    @_one_error
    def create(
        self,
        args: list[str],
        *,
        template: JobTemplate = DEFAULT_TEMPLATE,
        env: Mapping[str, str] | None = None,
        labels: Mapping[str, str] | None = None,
        name: str | None = None,
        cronjob: dict[str, Any] | None = None,
        deadline: int | None = None,
        annotations: Mapping[str, str] | None = None,
        resources: Mapping[str, Mapping[str, str]] | None = None,
        repo: RepoRef | str | None = None,
        item: int | None = None,
        row: ServiceRow | str | None = None,
        suspend: bool = False,
        private_rules_path: Path | None = None,
        dry_run: bool = False,
        created: Callable[[str], None] | None = None,
    ) -> str:
        """Create a Job from the template's CronJob and return its name: `name`, else a new one.
        With `dry_run`, the API server runs its admission and makes no Job (`dry_run="All"`).
        `deadline` replaces the `activeDeadlineSeconds` of the template, `annotations` go on
        the Job, and `resources` replaces the named request and limit values of its container.
        `suspend` creates it suspended (`build_job`). `private_rules_path` adds ConfigMap
        `brain-private-rules` to volume `config` of a runner Job (`build_job`, #10892). `created`
        gets the `metadata.uid` that the API server gave the new Job (#4589).
        A caller that records the Job before it creates it chooses the name with `job_name`. A
        caller that records the digest of the image passes the `cronjob` that it read with
        `cronjob()`, so the record and the Job come from one read.

        Raises ClusterJobExistsError when a Job of the name exists (409), ClusterJobRefusedError
        when the API refuses the create with 403 or 422, and ClusterJobError when the CronJob is
        missing or the API refuses a call.
        """
        cronjob = cronjob or self.cronjob(template)
        name = name or job_name(template=template)
        job = build_job(
            cronjob,
            args,
            name,
            template=template,
            env=env,
            labels=labels,
            deadline=deadline,
            annotations=annotations,
            resources=resources,
            repo=repo,
            item=item,
            row=row,
            suspend=suspend,
            private_rules_path=private_rules_path,
        )
        try:
            response = self._custom().create_namespaced_custom_object(
                *_BATCH,
                JOB_NAMESPACE,
                "jobs",
                job,
                _request_timeout=_REQUEST_TIMEOUT,
                **({"dry_run": _DRY_RUN} if dry_run else {}),
            )
        except api_error_type() as error:
            status = getattr(error, "status", None)
            if status == _CONFLICT:
                raise ClusterJobExistsError(MESSAGES.k8s.job_exists.format(name=name)) from error
            refused = self._refused("create Job", error)
            if status in _CREATE_REFUSED:
                raise ClusterJobRefusedError(refused.message, status=status) from error
            raise refused from error
        if created and not dry_run and (uid := ((response or {}).get("metadata") or {}).get("uid")):
            created(str(uid))
        return name

    def template_digest(self, template: JobTemplate) -> str | None:
        """The digest of the image in the template's CronJob, as `image_digest` reads it.

        Raises ClusterJobError when the CronJob is missing, has no such container, or the API
        refuses the read.
        """
        return image_digest(self.cronjob(template), template)

    @_one_error
    def deployment_digest(self, name: str, container: str) -> str | None:
        """The digest in the image of `container` of Deployment `name`: the text after the `@`,
        as `sha256:<hex>`, or None when the image names no digest. The deploy pins it there.

        Raises ClusterJobError when the Deployment is missing, has no such container, or the API
        refuses the read.
        """
        try:
            deployment = self._custom().get_namespaced_custom_object(
                *_APPS, JOB_NAMESPACE, "deployments", name, _request_timeout=_REQUEST_TIMEOUT
            )
        except api_error_type() as error:
            if getattr(error, "status", None) == _NOT_FOUND:
                raise ClusterJobError(
                    MESSAGES.k8s.job_deployment_missing.format(deployment=name)
                ) from error
            raise self._refused("read Deployment", error) from error
        for candidate in deployment["spec"]["template"]["spec"]["containers"]:
            if candidate.get("name") == container:
                return str(candidate.get("image", "")).partition("@")[2] or None
        raise ClusterJobError(
            MESSAGES.k8s.job_deployment_no_container.format(deployment=name, container=container)
        )

    @_one_error
    def list_jobs(self, labels: Mapping[str, str]) -> tuple[ClusterJob, ...]:
        """The Jobs that carry every one of `labels`, selected by the API server."""
        custom = self._custom()
        selector = ",".join(f"{key}={value}" for key, value in labels.items())
        try:
            listed = custom.list_namespaced_custom_object(
                *_BATCH,
                JOB_NAMESPACE,
                "jobs",
                label_selector=selector,
                _request_timeout=_REQUEST_TIMEOUT,
            )
        except api_error_type() as error:
            raise self._refused("list Jobs", error) from error
        return tuple(_listed(job) for job in listed.get("items", []))

    @_one_error
    def largest_node_memory(self) -> int | None:
        """The largest allocatable memory, in bytes, of a schedulable node; none when the cluster
        lists no node with a memory value (#10655)."""
        from devops_cli.infra.status import memory_bytes

        try:
            nodes = self._core().list_node().items
        except api_error_type() as error:
            raise self._refused("list nodes", error) from error
        sizes = [
            memory_bytes(getattr(node.status, "allocatable", None))
            for node in nodes
            if not getattr(node.spec, "unschedulable", False)
        ]
        return max((size for size in sizes if size is not None), default=None)

    @_one_error
    def create_workflow(
        self,
        workflow: dict[str, Any],
        *,
        dry_run: bool = False,
        created: Callable[[str], None] | None = None,
    ) -> str:
        """Create the Workflow `workflow` (`cluster_job.stage_workflow`) and return its name.

        With `dry_run=True`, sends `dry_run="All"` so the API server runs admission without
        persisting the Workflow (#9493, #6594).

        `created` gets the `metadata.uid` that the create response holds, once the Workflow
        exists, as it does for `create` (#10601). It is not called for a dry run.

        Raises ClusterJobExistsError when a Workflow of the name exists (409), and ClusterJobError
        when the API refuses the create, such as the admission policy of the Service.
        """
        name = str(workflow["metadata"]["name"])
        extra: dict[str, Any] = {"dry_run": "All"} if dry_run else {}
        try:
            response = self._custom().create_namespaced_custom_object(
                *_ARGO,
                JOB_NAMESPACE,
                "workflows",
                workflow,
                _request_timeout=_REQUEST_TIMEOUT,
                **extra,
            )
        except api_error_type() as error:
            status = getattr(error, "status", None)
            if status == _CONFLICT:
                raise ClusterJobExistsError(MESSAGES.k8s.job_exists.format(name=name)) from error
            refused = self._refused("create Workflow", error)
            if status in _CREATE_REFUSED:
                raise ClusterJobRefusedError(refused.message, status=status) from error
            raise refused from error
        if created and not dry_run and (uid := ((response or {}).get("metadata") or {}).get("uid")):
            created(str(uid))
        return name

    @_one_error
    def list_workflows(self, labels: Mapping[str, str]) -> tuple[ClusterJob, ...]:
        """The Workflows that carry every one of `labels`, selected by the API server, each as a
        `ClusterJob` with `workflow` set."""
        custom = self._custom()
        selector = ",".join(f"{key}={value}" for key, value in labels.items())
        try:
            listed = custom.list_namespaced_custom_object(
                *_ARGO,
                JOB_NAMESPACE,
                "workflows",
                label_selector=selector,
                _request_timeout=_REQUEST_TIMEOUT,
            )
        except api_error_type() as error:
            raise self._refused("list Workflows", error) from error
        return tuple(_listed_workflow(item) for item in listed.get("items", []))

    def list_units(self, labels: Mapping[str, str]) -> tuple[ClusterJob, ...]:
        """The Jobs and the Workflows that carry every one of `labels`: the units of the rows,
        whether a row makes them as a Job or as a Workflow."""
        return (*self.list_jobs(labels), *self.list_workflows(labels))

    @_one_error
    def delete_workflow(self, name: str) -> None:
        """Delete Workflow `name`. The garbage collector deletes its pods after the Workflow is
        gone (propagation `Background`). A Workflow that is gone already is no error.

        Raises ClusterJobError when the API refuses the delete.
        """
        try:
            self._custom().delete_namespaced_custom_object(
                *_ARGO,
                JOB_NAMESPACE,
                "workflows",
                name,
                propagation_policy="Background",
                _request_timeout=_REQUEST_TIMEOUT,
            )
        except api_error_type() as error:
            if getattr(error, "status", None) == _NOT_FOUND:
                return
            raise self._refused("delete Workflow", error) from error

    def delete_unit(self, unit: ClusterJob) -> None:
        """Delete `unit`, as the Job or as the Workflow that it is."""
        if unit.workflow:
            self.delete_workflow(unit.name)
        else:
            self.delete_job(unit.name)

    @_one_error
    def patch_job(
        self,
        name: str,
        *,
        deadline: int | None = None,
        annotations: Mapping[str, str] | None = None,
        suspend: bool | None = None,
    ) -> None:
        """Set `activeDeadlineSeconds` of Job `name` to `deadline` when given, merge
        `annotations` into its annotations, and set `spec.suspend` when `suspend` is given. The
        API server accepts a new deadline on a running Job, and the Job controller applies it at
        once. A Job that a patch resumes starts its pod, and its deadline counts from then.

        Raises ClusterJobError when the API refuses the patch.
        """
        body: dict[str, Any] = {}
        if annotations:
            body["metadata"] = {"annotations": dict(annotations)}
        spec: dict[str, Any] = {}
        if deadline is not None:
            spec["activeDeadlineSeconds"] = deadline
        if suspend is not None:
            spec["suspend"] = suspend
        if spec:
            body["spec"] = spec
        if not body:
            return
        try:
            self._custom().patch_namespaced_custom_object(
                *_BATCH, JOB_NAMESPACE, "jobs", name, body, _request_timeout=_REQUEST_TIMEOUT
            )
        except api_error_type() as error:
            raise self._refused("patch Job", error) from error

    @_one_error
    def patch_workflow(
        self,
        name: str,
        *,
        deadline: int | None = None,
        shutdown: str | None = None,
        annotations: Mapping[str, str] | None = None,
    ) -> None:
        """Patch `spec.activeDeadlineSeconds`, `spec.shutdown`, or metadata annotations of
        Workflow `name` (#3105). Raises ClusterJobError when the API refuses the patch."""
        body: dict[str, Any] = {}
        if annotations:
            body["metadata"] = {"annotations": dict(annotations)}
        spec: dict[str, Any] = {}
        if deadline is not None:
            spec["activeDeadlineSeconds"] = deadline
        if shutdown is not None:
            spec["shutdown"] = shutdown
        if spec:
            body["spec"] = spec
        if not body:
            return
        try:
            self._custom().patch_namespaced_custom_object(
                *_ARGO, JOB_NAMESPACE, "workflows", name, body, _request_timeout=_REQUEST_TIMEOUT
            )
        except api_error_type() as error:
            raise self._refused("patch Workflow", error) from error

    @_one_error
    def delete_job(self, name: str) -> None:
        """Delete Job `name`. The garbage collector deletes its pods after the Job is gone
        (propagation `Background`). A Job that is gone already is no error. The admission policy
        `roadmap-service-job-deletes` lets the Service delete a stage Job and a suspended
        fix-checks Job (#6018), and no other Job.

        Raises ClusterJobError when the API refuses the delete.
        """
        try:
            self._custom().delete_namespaced_custom_object(
                *_BATCH,
                JOB_NAMESPACE,
                "jobs",
                name,
                propagation_policy="Background",
                _request_timeout=_REQUEST_TIMEOUT,
            )
        except api_error_type() as error:
            if getattr(error, "status", None) == _NOT_FOUND:
                return
            raise self._refused("delete Job", error) from error

    @_one_error
    def log_tail(
        self, name: str, lines: int, *, container: str | None = None, workflow: bool = False
    ) -> str:
        """The last `lines` lines of the log of a container of Job `name`'s pod as text, or ""
        when the Job has no pod or the pod has started no container. The text is what the
        container wrote, decoded as UTF-8 (`read_pod_log_text`).

        A pod with one container, as of the one-container runner template, runs every phase in
        it, so the read takes that container whatever `container` names. In a pod on the phases
        (#3700), the read takes `container`, else the container of the unit that runs, else the
        container of the unit that ended the pod (`_ended_by`). The Argo containers and the
        sidecars of the pod, the init containers with `restartPolicy: Always`, are not containers
        of the unit, so the read leaves them out. With `workflow`, `name` is a Workflow and the
        pods are those that Argo labels with it (#6594).
        """
        core = self._core()
        try:
            pods = core.list_namespaced_pod(
                JOB_NAMESPACE,
                label_selector=_pod_selector(name, workflow),
                _request_timeout=_REQUEST_TIMEOUT,
            )
            if not pods.items:
                return ""
            job_pod = _active_or_newest_pod(pods.items) if workflow else pods.items[0]
            if _one_container(job_pod):
                return read_pod_log_text(
                    core,
                    job_pod.metadata.name,
                    JOB_NAMESPACE,
                    tail_lines=lines,
                    _request_timeout=_REQUEST_TIMEOUT,
                )
            read = container or _running_or_ended(job_pod)
            if read is None:
                return ""
            return read_pod_log_text(
                core,
                job_pod.metadata.name,
                JOB_NAMESPACE,
                tail_lines=lines,
                container=read,
                _request_timeout=_REQUEST_TIMEOUT,
            )
        except api_error_type() as error:
            raise self._refused("read the log of a Job", error) from error

    @_one_error
    def job_pods(self, name: str, *, workflow: bool = False) -> tuple[JobPodSnapshot, ...]:
        """Return phase and termination snapshots for every pod belonging to Job `name`, or to
        Workflow `name` with `workflow`."""
        core = self._service.core_api()
        try:
            pods = core.list_namespaced_pod(
                JOB_NAMESPACE, label_selector=_pod_selector(name, workflow)
            )
        except api_error_type() as error:
            raise self._refused("read the status of a Job pod", error) from error
        return tuple(_pod_snapshot(p) for p in pods.items if _matches_job_pod(p, name))

    @_one_error
    def large_model_pod_nodes(self) -> frozenset[str]:
        """The nodes that hold a pod of an implement, stage or fix-checks unit that has not ended
        (`LARGE_MODEL_COMPONENTS`, #11248).

        Raises ClusterJobError when the API refuses the read.
        """
        try:
            pods = self._core().list_namespaced_pod(
                JOB_NAMESPACE,
                label_selector=f"{JOB_NAME_LABEL}={JOB_NAME_LABEL_VALUE}",
                _request_timeout=_REQUEST_TIMEOUT,
            )
        except api_error_type() as error:
            raise self._refused("list the pods of the model Jobs", error) from error
        return frozenset(
            node
            for item in pods.items
            if (item.metadata.labels or {}).get(COMPONENT_LABEL) in LARGE_MODEL_COMPONENTS
            and item.status.phase in _LIVE_POD_PHASES
            and (node := _node_of(item))
        )

    @_one_error
    def pod_end(self, name: str, *, workflow: bool = False) -> PodEnd:
        """The end of Job or Workflow `name`'s pod: the terminated container, read from `state` and
        then from `lastState` (#3727), and the reason and the message of the pod (#5960). A unit
        with no pod, or a pod with no terminated container, gives the fields that it has.

        Raises ClusterJobError when the API refuses the read.
        """
        core = self._core()
        try:
            pods = core.list_namespaced_pod(
                JOB_NAMESPACE,
                label_selector=_pod_selector(name, workflow),
                _request_timeout=_REQUEST_TIMEOUT,
            )
        except api_error_type() as error:
            raise self._refused("read the status of a Job pod", error) from error
        if not pods.items:
            return PodEnd()
        target_pod = _active_or_newest_pod(pods.items) if workflow else pods.items[0]
        return _pod_snapshot(target_pod).end

    def _job_pods(self, name: str) -> list[Any]:
        try:
            pods = self._core().list_namespaced_pod(
                JOB_NAMESPACE,
                label_selector=f"{JOB_POD_SELECTOR_LABEL}={name}",
                _request_timeout=_REQUEST_TIMEOUT,
            )
        except api_error_type() as error:
            raise self._refused("read the pods of a Job", error) from error
        return list(pods.items)

    @_one_error
    def newest_pod(self, name: str) -> Any | None:
        """The pod of Job `name` that the API created last, or None while the Job has no pod.

        A stage Job runs a pod again after exit 75 and after a disruption, so one Job can have
        more than one pod (#8507). The newest pod is the one that the Job runs now.

        Raises ClusterJobError when the API refuses the read.
        """
        created = datetime.min.replace(tzinfo=UTC)
        return max(
            self._job_pods(name),
            key=lambda item: item.metadata.creation_timestamp or created,
            default=None,
        )

    @_one_error
    def termination_message(self, name: str) -> str:
        """The termination message of an app container of the newest pod of Job `name`, or "" when
        the Job has no pod or no such container wrote one.

        Raises ClusterJobError when the API refuses the read.
        """
        status = getattr(self.newest_pod(name), "status", None)
        for container in getattr(status, "container_statuses", None) or []:
            terminated = getattr(getattr(container, "state", None), "terminated", None)
            if message := getattr(terminated, "message", None):
                return str(message)
        return ""

    @_one_error
    def named_pod(self, name: str, pod: str) -> Any | None:
        """The pod `pod` of Job `name` as the API lists it now, or None when the Job has no such
        pod. A caller that streamed a pod reads its end here, whatever pod the Job runs now.

        Raises ClusterJobError when the API refuses the read.
        """
        return next((item for item in self._job_pods(name) if item.metadata.name == pod), None)

    @_one_error
    def follow_log(self, pod: str, container: str | None, *, timeout: float) -> Generator[str]:
        """The whole log of `container` of pod `pod` as it grows, until the container ends.

        The read has no tail limit, as `kubectl logs -f` has none. `timeout` is the read bound of
        the follow: the time that the stream may send no byte. The caller reads the lines of the
        generator and closes it (`contextlib.closing`), which closes the response.

        Raises ClusterJobError when the API refuses the read, and from the generator when the
        connection of the stream fails.
        """
        extra = {"container": container} if container else {}
        try:
            response = self._core().read_namespaced_pod_log(
                pod,
                JOB_NAMESPACE,
                follow=True,
                _preload_content=False,
                _request_timeout=(DEFAULT_K8S_CONNECT_TIMEOUT_SECONDS, timeout),
                **extra,
            )
        except api_error_type() as error:
            raise self._refused("read the log of a Job pod", error) from error
        return _lines(PodLogStream(response))

    @_one_error
    def cronjob(self, template: JobTemplate) -> dict[str, Any]:
        """The CronJob of `template`, as the API returns it.

        Raises ClusterJobError when the CronJob is missing or the API refuses the read.
        """
        try:
            return dict(
                self._custom().get_namespaced_custom_object(
                    *_BATCH,
                    JOB_NAMESPACE,
                    "cronjobs",
                    template.cronjob,
                    _request_timeout=_REQUEST_TIMEOUT,
                )
            )
        except api_error_type() as error:
            if getattr(error, "status", None) == _NOT_FOUND:
                raise ClusterJobError(
                    MESSAGES.k8s.job_cronjob_missing.format(cronjob=template.cronjob)
                ) from error
            raise self._refused("read CronJob", error) from error

    @staticmethod
    def _refused(action: str, error: Exception) -> ClusterJobError:
        """The error for a refused call: the status, the reason and, when the body is a `Status`
        of the API server, its message, such as an admission denial or a quota refusal."""
        status = getattr(error, "status", "?")
        reason = getattr(error, "reason", "") or ""
        refused = MESSAGES.k8s.job_api_refused.format(action=action, status=status, reason=reason)
        if message := _status_message(error):
            return ClusterJobError(
                MESSAGES.k8s.job_api_refused_why.format(refused=refused, message=message)
            )
        return ClusterJobError(refused)


def _lines(stream: PodLogStream) -> Generator[str]:
    """The lines of a followed log. A failure of the connection raises `ClusterJobError`, and a
    close of this generator closes the stream and its response."""
    try:
        yield from stream
    except call_errors() as error:
        raise _call_failed(error) from error


def _status_message(error: Exception) -> str:
    """The `message` of the `Status` object in the body of an API error, or "" when there is none."""
    body = getattr(error, "body", None)
    if not isinstance(body, str | bytes):
        return ""
    try:
        status = json.loads(body)
    except ValueError:
        return ""
    message = status.get("message") if isinstance(status, dict) else None
    return " ".join(str(message).split())[:_STATUS_MESSAGE_CHARS] if message else ""
