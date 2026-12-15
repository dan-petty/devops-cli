"""Scoped cluster access for the `infra-apply` runner Job (#9618).

The `infra-apply` Job alone receives ServiceAccount `devops-cli-infra-apply`, the projected
`infra-token` volume, the `kubeconfig` ConfigMap volume, their read-only mounts on `agent`, and
`KUBECONFIG` on `agent`. `prepare`, `publish`, and every other runner row receive none of them.
The CEL rules of ValidatingAdmissionPolicy `roadmap-service-jobs` admit the real `infra-apply`
Job and refuse the access on any other container or row.
"""

from __future__ import annotations

import copy
from typing import Any

import celpy
import pytest
import yaml
from celpy.adapter import json_to_cel

from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    INFRA_APPLY_SERVICE_ACCOUNT,
    INFRA_CA_CONFIGMAP,
    INFRA_KUBECONFIG_CONFIGMAP,
    INFRA_KUBECONFIG_FILE,
    INFRA_KUBECONFIG_MOUNT_PATH,
    INFRA_KUBECONFIG_VARIABLE,
    INFRA_KUBECONFIG_VOLUME,
    INFRA_TOKEN_EXPIRATION_SECONDS,
    INFRA_TOKEN_MOUNT_PATH,
    INFRA_TOKEN_VOLUME,
)
from devops_cli.roadmap.implement.implement_size import RUNNER_SIZES
from devops_cli.roadmap.job_launcher import RunnerUnit, runner_job
from tests.support.paths import REPO_ROOT

REPO = "example-org/homelab"
CRONJOB_RUNNER_PATH = REPO_ROOT / "k8s" / "devops" / "cronjob-runner.yaml"
POLICY_PATH = REPO_ROOT / "k8s" / "devops" / "roadmap-service" / "admissionpolicy.yaml"
ACCESS_VOLUMES = frozenset({INFRA_TOKEN_VOLUME, INFRA_KUBECONFIG_VOLUME})


def _runner_job(row: ServiceRow) -> dict[str, Any]:
    cronjob = yaml.safe_load(CRONJOB_RUNNER_PATH.read_text(encoding="utf-8"))
    unit = RunnerUnit(
        row=row,
        repo=RepoRef(REPO),
        item=1,
        args=("roadmap", "step", str(row), "--repo", REPO),
        size=RUNNER_SIZES[0],
        name=f"devops-cli-{row}-job-1",
        deadline=7200,
    )
    return runner_job(cronjob, unit)


def _containers_by_name(job: dict[str, Any]) -> dict[str, dict[str, Any]]:
    pod_spec = job["spec"]["template"]["spec"]
    return {c["name"]: c for c in [*pod_spec.get("initContainers", []), *pod_spec["containers"]]}


def _evaluate_policy(job: dict[str, Any]) -> list[str]:
    """Evaluate every CEL validation of `roadmap-service-jobs` against `job`."""
    docs = [doc for doc in yaml.safe_load_all(POLICY_PATH.read_text(encoding="utf-8")) if doc]
    policy = next(doc for doc in docs if doc["metadata"]["name"] == "roadmap-service-jobs")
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


def test_infra_apply_job_grants_cluster_access_to_agent_only() -> None:
    """`runner_job` sets ServiceAccount `devops-cli-infra-apply`, adds the projected token and
    kubeconfig volumes, and mounts both with `KUBECONFIG` on `agent` only (#9618)."""
    job = _runner_job(ServiceRow.INFRA_APPLY)
    pod_spec = job["spec"]["template"]["spec"]
    volumes = {v["name"]: v for v in pod_spec["volumes"] if v["name"] in ACCESS_VOLUMES}
    containers = _containers_by_name(job)
    agent = containers["agent"]
    agent_mounts = {m["name"]: m for m in agent["volumeMounts"] if m["name"] in ACCESS_VOLUMES}
    agent_env = {e["name"]: e.get("value") for e in agent["env"]}

    assert pod_spec["serviceAccountName"] == INFRA_APPLY_SERVICE_ACCOUNT
    assert pod_spec["automountServiceAccountToken"] is False
    assert volumes == {
        INFRA_TOKEN_VOLUME: {
            "name": INFRA_TOKEN_VOLUME,
            "projected": {
                "sources": [
                    {
                        "serviceAccountToken": {
                            "path": "token",
                            "expirationSeconds": INFRA_TOKEN_EXPIRATION_SECONDS,
                        }
                    },
                    {
                        "configMap": {
                            "name": INFRA_CA_CONFIGMAP,
                            "items": [{"key": "ca.crt", "path": "ca.crt"}],
                        }
                    },
                ]
            },
        },
        INFRA_KUBECONFIG_VOLUME: {
            "name": INFRA_KUBECONFIG_VOLUME,
            "configMap": {"name": INFRA_KUBECONFIG_CONFIGMAP},
        },
    }
    assert agent_mounts == {
        INFRA_TOKEN_VOLUME: {
            "name": INFRA_TOKEN_VOLUME,
            "mountPath": INFRA_TOKEN_MOUNT_PATH,
            "readOnly": True,
        },
        INFRA_KUBECONFIG_VOLUME: {
            "name": INFRA_KUBECONFIG_VOLUME,
            "mountPath": INFRA_KUBECONFIG_MOUNT_PATH,
            "readOnly": True,
        },
    }
    assert agent_env[INFRA_KUBECONFIG_VARIABLE] == INFRA_KUBECONFIG_FILE

    for other in ("prepare", "publish"):
        container = containers[other]
        other_mounts = [m["name"] for m in container["volumeMounts"] if m["name"] in ACCESS_VOLUMES]
        other_env = [e["name"] for e in container["env"] if e["name"] == INFRA_KUBECONFIG_VARIABLE]
        assert (other, other_mounts, other_env) == (other, [], [])


@pytest.mark.parametrize(
    "row",
    [
        ServiceRow.INFRA_PLAN,
        ServiceRow.IMPLEMENT,
        ServiceRow.FIX_CHECKS,
        ServiceRow.FIX_CONFLICT,
        ServiceRow.REVIEW,
        ServiceRow.DOCS_AUDIT,
    ],
    ids=lambda row: str(row),
)
def test_non_infra_apply_rows_keep_devops_cli_account_and_no_cluster_access(
    row: ServiceRow,
) -> None:
    """Every row other than `infra-apply` keeps ServiceAccount `devops-cli` and carries neither
    the token/kubeconfig volumes nor `KUBECONFIG` (#9618)."""
    job = _runner_job(row)
    pod_spec = job["spec"]["template"]["spec"]
    access_volumes = [v["name"] for v in pod_spec["volumes"] if v["name"] in ACCESS_VOLUMES]
    access_mounts = [
        (name, m["name"])
        for name, c in _containers_by_name(job).items()
        for m in c["volumeMounts"]
        if m["name"] in ACCESS_VOLUMES
    ]
    kubeconfig_env = [
        name
        for name, c in _containers_by_name(job).items()
        for e in c["env"]
        if e["name"] == INFRA_KUBECONFIG_VARIABLE
    ]

    assert pod_spec["serviceAccountName"] == "devops-cli"
    assert access_volumes == []
    assert access_mounts == []
    assert kubeconfig_env == []


@pytest.mark.parametrize(
    "row",
    [ServiceRow.INFRA_APPLY, ServiceRow.INFRA_PLAN, ServiceRow.IMPLEMENT],
    ids=lambda row: str(row),
)
def test_admission_policy_admits_real_runner_jobs(row: ServiceRow) -> None:
    """`roadmap-service-jobs` admits the real `infra-apply`, `infra-plan`, and `implement` Jobs."""
    assert _evaluate_policy(_runner_job(row)) == []


def test_admission_policy_refuses_infra_apply_access_on_other_rows_and_containers() -> None:
    """`roadmap-service-jobs` refuses `devops-cli-infra-apply`, `infra-token`, `kubeconfig`, and
    `KUBECONFIG` on non-`infra-apply` rows and on `prepare`/`publish`, and refuses `devops-cli` on
    `infra-apply` (#9618)."""
    wrong_sa_on_plan = _runner_job(ServiceRow.INFRA_PLAN)
    wrong_sa_on_plan["spec"]["template"]["spec"]["serviceAccountName"] = INFRA_APPLY_SERVICE_ACCOUNT
    assert len(_evaluate_policy(wrong_sa_on_plan)) == 1

    wrong_sa_on_apply = _runner_job(ServiceRow.INFRA_APPLY)
    wrong_sa_on_apply["spec"]["template"]["spec"]["serviceAccountName"] = "devops-cli"
    assert len(_evaluate_policy(wrong_sa_on_apply)) == 1

    token_on_plan = _runner_job(ServiceRow.INFRA_PLAN)
    apply_job = _runner_job(ServiceRow.INFRA_APPLY)
    apply_volumes = [
        copy.deepcopy(v)
        for v in apply_job["spec"]["template"]["spec"]["volumes"]
        if v["name"] in ACCESS_VOLUMES
    ]
    token_on_plan["spec"]["template"]["spec"]["volumes"].extend(apply_volumes)
    assert len(_evaluate_policy(token_on_plan)) == 1

    mount_on_prepare = _runner_job(ServiceRow.INFRA_APPLY)
    prepare = _containers_by_name(mount_on_prepare)["prepare"]
    prepare["volumeMounts"].append(
        {"name": INFRA_TOKEN_VOLUME, "mountPath": INFRA_TOKEN_MOUNT_PATH, "readOnly": True}
    )
    assert len(_evaluate_policy(mount_on_prepare)) == 1

    env_on_publish = _runner_job(ServiceRow.INFRA_APPLY)
    publish = _containers_by_name(env_on_publish)["publish"]
    publish["env"].append({"name": INFRA_KUBECONFIG_VARIABLE, "value": INFRA_KUBECONFIG_FILE})
    assert len(_evaluate_policy(env_on_publish)) == 1
