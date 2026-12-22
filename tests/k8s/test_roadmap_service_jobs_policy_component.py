"""The component label of a Job pod of the roadmap Service (#10231).

NetworkPolicy `outcome-fit-loki-egress` (`k8s/devops/networkpolicy-outcome-fit.yaml`) admits egress
to TCP 3100 of namespace `logging` from each pod with `app.kubernetes.io/component: outcome-fit`.
Loki has auth disabled, so the label is the whole guard. The CEL rules of ValidatingAdmissionPolicy
`roadmap-service-jobs` refuse that label on a Job of the Service, and they admit a Job whose pod
template sets `app.kubernetes.io/name: devops-cli-job` and no component label.
"""

from __future__ import annotations

from typing import Any

import celpy
import yaml
from celpy.adapter import json_to_cel

from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.roadmap.job_launcher import RunnerUnit, runner_job
from tests.support.paths import REPO_ROOT

REPO = "example-org/homelab"
CRONJOB_RUNNER_PATH = REPO_ROOT / "k8s" / "devops" / "runner-sizes" / "base" / "cronjob-runner.yaml"
POLICY_PATH = REPO_ROOT / "k8s" / "devops" / "roadmap-service" / "admissionpolicy.yaml"
# Only the component-label rule of the policy holds this comparison.
COMPONENT_RULE_MARKER = 'labels["app.kubernetes.io/component"] != "roadmap-stage"'


def _policy() -> dict[str, Any]:
    docs = [doc for doc in yaml.safe_load_all(POLICY_PATH.read_text(encoding="utf-8")) if doc]
    return next(doc for doc in docs if doc["metadata"]["name"] == "roadmap-service-jobs")


def _component_rule_message() -> str:
    """The message of the rule that limits the component label of the pod template."""
    rule = next(
        v for v in _policy()["spec"]["validations"] if COMPONENT_RULE_MARKER in v["expression"]
    )
    return str(rule["message"])


def _runner_job(component: str | None) -> dict[str, Any]:
    """The real `implement` runner Job, with `component` as its pod component label or no
    component label when `component` is None."""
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
    labels = job["spec"]["template"]["metadata"]["labels"]
    labels["app.kubernetes.io/name"] = "devops-cli-job"
    labels.pop("app.kubernetes.io/component", None)
    if component is not None:
        labels["app.kubernetes.io/component"] = component
    return job


def _evaluate_policy(job: dict[str, Any]) -> list[str]:
    """Evaluate every CEL validation of `roadmap-service-jobs` against `job`."""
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


def test_admission_policy_refuses_job_with_the_outcome_fit_component() -> None:
    """A Job with `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component:
    outcome-fit` gets one refusal, from the component-label rule, which names `outcome-fit`."""
    failures = _evaluate_policy(_runner_job("outcome-fit"))

    assert failures == [_component_rule_message()]
    assert "outcome-fit" in failures[0]


def test_admission_policy_admits_job_with_no_component_label() -> None:
    """A Job with `app.kubernetes.io/name: devops-cli-job` and no component label is admitted."""
    assert _evaluate_policy(_runner_job(None)) == []


def test_admission_policy_refuses_job_with_the_roadmap_brain_component() -> None:
    """A non-stage Job with component `roadmap-brain` is refused by the component-label rule."""
    failures = _evaluate_policy(_runner_job("roadmap-brain"))

    assert failures == [_component_rule_message()]
    assert "roadmap-brain" in failures[0]
