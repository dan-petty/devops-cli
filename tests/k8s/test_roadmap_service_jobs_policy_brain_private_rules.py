"""The brain private rules ConfigMap in the `config` projected volume of a Service Job pod (#10892).

The brain gate reads the private rule file at `roadmap.brain.private_rules_path`. A runner Job
projects ConfigMap `brain-private-rules` as a third source of volume `config`, whose two sources
are `devops-cli-config` (or `devops-cli-config-sandbox` for a scan Job) and
`devops-cli-config-overrides`. The CEL rules of ValidatingAdmissionPolicy `roadmap-service-jobs`
admit that one third source, refuse a third source of another name and refuse a fourth source.
"""

from __future__ import annotations

import copy
from typing import Any

import celpy
import yaml
from celpy.adapter import json_to_cel

from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.roadmap.implement.implement_size import RUNNER_SIZES
from devops_cli.roadmap.job_launcher import RunnerUnit, runner_job
from tests.support.paths import REPO_ROOT

REPO = "example-org/homelab"
CRONJOB_RUNNER_PATH = REPO_ROOT / "k8s" / "devops" / "cronjob-runner.yaml"
POLICY_PATH = REPO_ROOT / "k8s" / "devops" / "roadmap-service" / "admissionpolicy.yaml"
# The only ConfigMap that the policy admits as a third source of volume `config`.
BRAIN_PRIVATE_RULES_CONFIGMAP = "brain-private-rules"
# Only the volume rule of the policy holds this test of volume `config`.
VOLUME_RULE_MARKER = 'v.name == "config" && has(v.projected)'


def _policy() -> dict[str, Any]:
    docs = [doc for doc in yaml.safe_load_all(POLICY_PATH.read_text(encoding="utf-8")) if doc]
    return next(doc for doc in docs if doc["metadata"]["name"] == "roadmap-service-jobs")


def volume_rule_message() -> str:
    """The message of the rule that limits the volumes of a Job pod."""
    rule = next(
        v for v in _policy()["spec"]["validations"] if VOLUME_RULE_MARKER in v["expression"]
    )
    return str(rule["message"])


def runner_job_from_manifest() -> dict[str, Any]:
    """The real `implement` runner Job that `runner_job` makes from `devops-cli-runner`."""
    cronjob = yaml.safe_load(CRONJOB_RUNNER_PATH.read_text(encoding="utf-8"))
    unit = RunnerUnit(
        row=ServiceRow.IMPLEMENT,
        repo=RepoRef(REPO),
        item=1,
        args=("roadmap", "step", "implement", "--repo", REPO),
        size=RUNNER_SIZES[0],
        name="devops-cli-implement-job-1",
        deadline=7200,
    )
    return runner_job(cronjob, unit)


def with_config_source(job: dict[str, Any], configmap: str) -> dict[str, Any]:
    """A copy of `job` with ConfigMap `configmap` appended to the sources of volume `config`."""
    changed = copy.deepcopy(job)
    volume = next(
        v for v in changed["spec"]["template"]["spec"]["volumes"] if v["name"] == "config"
    )
    volume["projected"]["sources"].append({"configMap": {"name": configmap}})
    return changed


def evaluate_policy(job: dict[str, Any]) -> list[str]:
    """Evaluate every CEL validation of `roadmap-service-jobs` against `job`, and return the
    message of each validation that refuses it."""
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


def test_admission_policy_admits_the_runner_job_with_two_config_sources() -> None:
    """The two-source Job that the `devops-cli-runner` template holds is admitted."""
    assert evaluate_policy(runner_job_from_manifest()) == []


def test_admission_policy_admits_brain_private_rules_as_third_config_source() -> None:
    """A Job with `brain-private-rules` as the third source of volume `config` is admitted."""
    job = with_config_source(runner_job_from_manifest(), BRAIN_PRIVATE_RULES_CONFIGMAP)

    assert evaluate_policy(job) == []


def test_admission_policy_refuses_another_third_config_source() -> None:
    """A Job with a third source named otherwise gets one refusal from the volume rule, which
    names `brain-private-rules` as the only admitted third source."""
    job = with_config_source(runner_job_from_manifest(), "other-rules")

    failures = evaluate_policy(job)

    assert failures == [volume_rule_message()]
    assert BRAIN_PRIVATE_RULES_CONFIGMAP in failures[0]


def test_admission_policy_refuses_a_fourth_config_source() -> None:
    """A Job with a fourth source in volume `config` gets one refusal from the volume rule."""
    job = with_config_source(
        with_config_source(runner_job_from_manifest(), BRAIN_PRIVATE_RULES_CONFIGMAP), "other-rules"
    )

    assert evaluate_policy(job) == [volume_rule_message()]
