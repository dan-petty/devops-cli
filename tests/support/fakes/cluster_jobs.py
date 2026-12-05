"""The Jobs of namespace devops on the fake cluster (#2667, #2913, #8507): the CronJobs that Jobs
come from, the Jobs a lookup lists, the Job a command creates, and the pods that run it.

`run-job` and `devops roadmap implement --item` both make a Job through `start_job`, and
`devops k8s browser-check` makes one through `execute_job`, so their test files use this module. It
seeds the `FakeCluster` of `tests/support/fakes/kubernetes.py` and reads what the code did to it.
The clock is the `clock` fixture, so a wait of the code takes no real time.
"""

from __future__ import annotations

import copy
import datetime
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import pytest
import yaml

from tests.support.fakes.clock import ClockFake
from tests.support.fakes.kubernetes import (
    NOW,
    FakeCluster,
    pod,
    running,
    status,
    terminated,
    waiting,
)
from tests.support.fakes.process import ProcessFake
from tests.support.paths import REPO_ROOT

JOBS = ("batch", "v1", "jobs")
CRONJOBS = ("batch", "v1", "cronjobs")
# The state of a container that has not started, in the maps of `job_pod`.
WAITING = "waiting"

CRONJOB = yaml.safe_load(
    (REPO_ROOT / "k8s" / "devops" / "cronjob.yaml").read_text(encoding="utf-8")
)


def runner_cronjob_manifest() -> dict[str, Any]:
    """CronJob devops-cli-runner as the manifest names it: the template of CronJob devops-cli
    with the name, the container and the image of the runner."""
    cronjob = copy.deepcopy(CRONJOB)
    cronjob["metadata"]["name"] = "devops-cli-runner"
    container = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]
    container["name"] = "runner"
    container["image"] = "ghcr.io/dan-petty/devops-cli/runner"
    container["env"] = [{"name": "DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER", "value": "true"}]
    return cronjob


def phase_runner_cronjob_manifest() -> dict[str, Any]:
    """CronJob devops-cli-runner on the phases (#3700): the runner container as the init
    containers `prepare` and `agent` and the container `publish`."""
    cronjob = runner_cronjob_manifest()
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    (runner,) = pod_spec["containers"]
    pod_spec["initContainers"] = [
        {**copy.deepcopy(runner), "name": n} for n in ("prepare", "agent")
    ]
    pod_spec["containers"] = [{**copy.deepcopy(runner), "name": "publish"}]
    return cronjob


def stage_cronjob_manifest() -> dict[str, Any]:
    """CronJob roadmap-stage as the manifest names it (#5483)."""
    loaded: dict[str, Any] = yaml.safe_load(
        (REPO_ROOT / "k8s" / "devops" / "cronjob-stage.yaml").read_text(encoding="utf-8")
    )
    return loaded


def listed_job(name: str, repo: str, *conditions: str) -> dict[str, Any]:
    """A runner Job as the API lists it: the label of `repo`, and the conditions that are True.
    With no condition the Job has not ended."""
    from devops_cli.k8s.cluster_job import repository_label

    status_ = {"conditions": [{"type": kind, "status": "True"} for kind in conditions]}
    return {
        "metadata": {
            "name": name,
            "namespace": "devops",
            "labels": {"implement-repo": repository_label(repo)},
        },
        "status": status_,
    }


def _state(value: int | str | None) -> Any:
    """The state of a container: an exit code ended it, None runs it, WAITING has not started it."""
    if value == WAITING:
        return waiting("ContainerCreating")
    if value is None:
        return running()
    assert isinstance(value, int)
    return terminated(value)


def job_pod(
    name: str = "job-pod",
    *,
    containers: Mapping[str, int | str | None],
    init: Mapping[str, int | str | None] | None = None,
    created: datetime.datetime = NOW,
) -> Any:
    """A pod of a Job in namespace devops. `containers` and `init` map each container to its state
    (an exit code, None for running, or WAITING)."""
    init = init or {}
    return pod(
        name,
        "devops",
        containers=tuple(containers),
        init_containers=tuple(init),
        statuses=[status(key, _state(value)) for key, value in containers.items()],
        init_statuses=[status(key, _state(value)) for key, value in init.items()] or None,
        creation_timestamp=created,
    )


def ended_pod(code: int = 0, name: str = "job-pod") -> Any:
    """A pod whose every container of the templates has ended with `code`."""
    names = {"devops-cli": code, "runner": code, "publish": code}
    return job_pod(name, containers=names, init={"prepare": code, "agent": code})


@dataclass
class JobCluster:
    """The Jobs of namespace devops on a `FakeCluster`: it holds the three CronJobs and a pod whose
    containers all ended with 0."""

    cluster: FakeCluster

    def __post_init__(self) -> None:
        self.cluster.custom_objects.objects[CRONJOBS] = [
            copy.deepcopy(CRONJOB),
            runner_cronjob_manifest(),
            stage_cronjob_manifest(),
        ]
        self.pods(ended_pod())

    @property
    def calls(self) -> list[str]:
        """The method of each call that reached the cluster, in order."""
        return list(self.cluster.journal)

    @property
    def created(self) -> list[dict[str, Any]]:
        """The body of each Job that a create call sent."""
        return [
            call[1]["body"]
            for call in self.cluster.custom_objects.calls
            if call[0] == "create_namespaced_custom_object"
        ]

    @property
    def listed(self) -> list[dict[str, Any]]:
        """The Jobs that the cluster holds."""
        return self.cluster.custom_objects.objects.setdefault(JOBS, [])

    @listed.setter
    def listed(self, jobs: list[dict[str, Any]]) -> None:
        self.cluster.custom_objects.objects[JOBS] = jobs

    def set_cronjob(self, name: str, manifest: dict[str, Any] | None) -> None:
        """Replace the CronJob `name` with `manifest`, or remove it."""
        kept = [
            item
            for item in self.cluster.custom_objects.objects[CRONJOBS]
            if item["metadata"]["name"] != name
        ]
        self.cluster.custom_objects.objects[CRONJOBS] = [*kept, *([manifest] if manifest else [])]

    def pods(self, *pods: Any) -> None:
        """The pods that a list of the pods of the Job returns."""
        self.cluster.core.answers["list_namespaced_pod"] = list(pods)

    def logs(self, answer: Any) -> None:
        """What a read of the log of a pod returns: bytes, text or a list of chunks."""
        self.cluster.core.answers["read_namespaced_pod_log"] = answer

    def log_reads(self) -> list[dict[str, Any]]:
        """The arguments of each read of a log."""
        return [c[1] for c in self.cluster.core.calls if c[0] == "read_namespaced_pod_log"]


@pytest.fixture
def cluster_jobs(
    monkeypatch: pytest.MonkeyPatch,
    cluster: FakeCluster,
    clock: ClockFake,
    process_fake: ProcessFake,
) -> JobCluster:
    """The Jobs of namespace devops on the fake cluster, for a command that makes a Job (`run-job`,
    `roadmap implement --item` outside a runner and `k8s browser-check`). The process edge is a
    fake too, so a `kubectl` child of the command is recorded and answered with nothing."""
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENABLED", "false")
    return JobCluster(cluster)
