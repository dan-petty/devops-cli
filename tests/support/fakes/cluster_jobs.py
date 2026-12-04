"""A fake `kubectl` for the Jobs of namespace devops (#2667, #2913): the CronJobs that Jobs come
from, the Jobs a lookup lists, the Job a command creates, and the pod that runs it.

`run-job` and `devops roadmap implement --item` both make a Job through `start_job`, so both test
files use this fake. It answers by the `kubectl` verb and records every call, with the context
option taken out.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import patch

import pytest
import yaml

from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.paths import REPO_ROOT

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


@dataclass
class FakeJobs:
    """kubectl in namespace devops: the CronJob, the created Job's pod phase and exit code."""

    cronjob: dict[str, Any] | None = field(default_factory=lambda: copy.deepcopy(CRONJOB))
    runner_cronjob: dict[str, Any] | None = field(default_factory=runner_cronjob_manifest)
    # Read from the manifest at the first lookup of CronJob roadmap-stage when a test sets none.
    stage_cronjob: dict[str, Any] | None = None
    phases: list[str] = field(default_factory=lambda: ["Pending", "Running"])
    exit_code: str = "0"
    # The answer to a read of the pod that names a container: its exit code, which also says
    # that it started. A container that the map does not hold has not started.
    container_exit_codes: dict[str, str] = field(default_factory=dict)
    listed: list[dict[str, Any]] = field(default_factory=list)
    calls: list[list[str]] = field(default_factory=list)
    created: list[dict[str, Any]] = field(default_factory=list)

    def __call__(self, cmd: list[str], **kwargs: Any) -> Any:
        import subprocess

        argv = [a for a in cmd if a not in ("--context", "test-ctx")]
        self.calls.append(argv)
        return subprocess.CompletedProcess(cmd, 0, self._answer(argv, kwargs.get("input")), "")

    def _answer(self, argv: list[str], stdin: str | None) -> str:
        verb = argv[3:5]
        if verb == ["get", "cronjob"]:
            held = self._cronjob(argv[5])
            return json.dumps(held) if held else ""
        if verb == ["get", "jobs"]:
            return json.dumps({"items": self._matching(argv)})
        if argv[3:4] == ["create"]:
            self.created.append(json.loads(stdin or "{}"))
            return "job.batch/created\n"
        if verb == ["get", "pods"] and "phase" in argv[-1]:
            return self.phases.pop(0) if len(self.phases) > 1 else self.phases[0]
        if verb == ["get", "pods"] and (named := re.search(r'@\.name=="([^"]+)"', argv[-1])):
            if self.container_exit_codes:
                return self.container_exit_codes.get(named.group(1), "")
        if verb == ["get", "pods"]:
            return self.exit_code
        return ""

    def _cronjob(self, name: str) -> dict[str, Any] | None:
        """The CronJob that `kubectl get cronjob <name>` finds."""
        if name == "devops-cli-runner":
            return self.runner_cronjob
        if name == "roadmap-stage":
            return self.stage_cronjob or stage_cronjob_manifest()
        return self.cronjob

    def _matching(self, argv: list[str]) -> list[dict[str, Any]]:
        """The listed Jobs that carry every label of the `-l` selector, as the API server selects
        them. A lookup with no selector lists them all."""
        if "-l" not in argv:
            return self.listed
        wanted = dict(pair.split("=", 1) for pair in argv[argv.index("-l") + 1].split(","))
        return [
            job
            for job in self.listed
            if wanted.items() <= job.get("metadata", {}).get("labels", {}).items()
        ]


def listed_job(name: str, repo: str, *conditions: str) -> dict[str, Any]:
    """A runner Job as `kubectl get jobs -o json` lists it: the label of `repo`, and the conditions
    that are True. With no condition the Job has not ended."""
    from devops_cli.k8s.cluster_job import repository_label

    status = {"conditions": [{"type": kind, "status": "True"} for kind in conditions]}
    return {
        "metadata": {"name": name, "labels": {"implement-repo": repository_label(repo)}},
        "status": status,
    }


@pytest.fixture
def cluster_jobs(monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake) -> Iterator[FakeJobs]:
    """`kubectl` in namespace devops as a fake, for a command that makes a Job (`run-job`, and
    `roadmap implement --item` outside a runner). It answers every command that `process_fake`
    gets."""
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENABLED", "false")
    fake = FakeJobs()

    def answer(call: ProcessCall) -> ProcessAnswer:
        stdin = call.stdin if isinstance(call.stdin, str) else None
        done = fake(list(call.argv), input=stdin)
        return ProcessAnswer(returncode=done.returncode, stdout=done.stdout, stderr=done.stderr)

    process_fake.answer(lambda _call: True, answer)
    with patch("devops_cli.commands.k8s.cluster_jobs.time.sleep"):
        yield fake
