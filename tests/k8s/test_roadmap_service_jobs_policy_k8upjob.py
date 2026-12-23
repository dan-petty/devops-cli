"""The `k8upjob` backup pod label is refused on roadmap Service Jobs (#11123)."""

from __future__ import annotations

from typing import Any

import celpy
import pytest
import yaml
from celpy.adapter import json_to_cel

from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.roadmap.job_launcher import RunnerUnit, runner_job
from tests.support.paths import REPO_ROOT

REPO = "example-org/homelab"
CRONJOB_RUNNER_PATH = REPO_ROOT / "k8s" / "devops" / "runner-sizes" / "base" / "cronjob-runner.yaml"
POLICY_PATH = REPO_ROOT / "k8s" / "devops" / "roadmap-service" / "admissionpolicy.yaml"
K8UP_RULE_MESSAGE = "The Job and its pod template must not carry the k8upjob label."


def _policy() -> dict[str, Any]:
    docs = [doc for doc in yaml.safe_load_all(POLICY_PATH.read_text(encoding="utf-8")) if doc]
    return next(doc for doc in docs if doc["metadata"]["name"] == "roadmap-service-jobs")


def _runner_job(*, job_label: bool = False, pod_label: bool = False) -> dict[str, Any]:
    cronjob = yaml.safe_load(CRONJOB_RUNNER_PATH.read_text(encoding="utf-8"))
    unit = RunnerUnit(
        row=ServiceRow.IMPLEMENT,
        repo=RepoRef(REPO),
        item=1,
        args=("roadmap", "step", "implement", "--repo", REPO),
        name="devops-cli-implement-job-1",
        deadline=7200,
    )
    job = runner_job(cronjob, unit)
    pod_labels = job["spec"]["template"]["metadata"]["labels"]
    pod_labels["app.kubernetes.io/name"] = "devops-cli-job"
    pod_labels.pop("app.kubernetes.io/component", None)
    if job_label:
        job.setdefault("metadata", {}).setdefault("labels", {})["k8upjob"] = "true"
    if pod_label:
        pod_labels["k8upjob"] = "true"
    return job


def _evaluate_policy(job: dict[str, Any]) -> list[str]:
    policy = _policy()
    environment = celpy.Environment()
    activation = json_to_cel(
        {
            "request": {
                "operation": "CREATE",
                "userInfo": {"username": "system:serviceaccount:devops:roadmap-service"},
            },
            "object": job,
            "oldObject": None,
            "variables": {},
        }
    )
    variables_map = activation[celpy.celtypes.StringType("variables")]
    for var in policy["spec"]["variables"]:
        program = environment.program(environment.compile(var["expression"]))
        variables_map[celpy.celtypes.StringType(var["name"])] = program.evaluate(activation)

    failures: list[str] = []
    for validation in policy["spec"]["validations"]:
        program = environment.program(environment.compile(validation["expression"]))
        if not bool(program.evaluate(activation)):
            failures.append(validation["message"])
    return failures


@pytest.mark.parametrize(
    ("job_label", "pod_label"),
    [(True, False), (False, True), (True, True)],
    ids=["job", "pod", "both"],
)
def test_admission_policy_refuses_k8upjob_label(job_label: bool, pod_label: bool) -> None:
    failures = _evaluate_policy(_runner_job(job_label=job_label, pod_label=pod_label))

    assert failures == [K8UP_RULE_MESSAGE]


def test_admission_policy_admits_normal_runner_job() -> None:
    assert _evaluate_policy(_runner_job()) == []
