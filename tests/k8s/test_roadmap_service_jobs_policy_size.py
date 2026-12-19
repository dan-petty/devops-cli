"""The admission policy `roadmap-service-jobs` admits the size of each runner Job that the code can
send, and no size that is not a row of the ladder (#9813).

The rule of the sizes is a CEL expression. The tests evaluate that expression with `cel-python` on
the Job that the real builder makes for each job type, and on sizes that no row holds. The other
rules of the policy are not in scope here: the activation holds the variables that the size rule
reads.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import celpy
import pytest
import yaml
from celpy.adapter import json_to_cel

from devops_cli.config.settings import (
    GitHubAppConfig,
    InfraConfig,
    InfraRepoConfig,
    ServiceConfig,
    Settings,
)
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.k8s.cluster_job import RUNNER_TEMPLATE
from devops_cli.roadmap.implement.implement_size import RUNNER_SIZES, WORKERS_VARIABLE
from devops_cli.roadmap.job_launcher import runner_job
from devops_cli.roadmap.job_probe import probe_units
from tests.support.job_templates import phase_cronjob_template

POLICY = Path(__file__).parents[2] / "k8s" / "devops" / "roadmap-service" / "admissionpolicy.yaml"
# A text that only the rule of the sizes holds: it keeps a size rule of a stage Job and of a
# planner run Job, and the rule of the runner Job of the three containers.
SIZE_RULE_MARKER = "object.spec.template == oldObject.spec.template"
NOW = datetime(2026, 12, 14, tzinfo=UTC)
CPUS = ("1", "2", "3", "4", "8")
MEMORIES = ("256Mi", "512Mi", "1Gi", "4Gi", "6Gi", "10Gi", "11Gi", "12Gi", "16Gi", "23Gi", "32Gi")


def _size_rule() -> Any:
    docs = [doc for doc in yaml.safe_load_all(POLICY.read_text(encoding="utf-8")) if doc]
    policy = next(doc for doc in docs if doc["metadata"]["name"] == "roadmap-service-jobs")
    (rule,) = [v for v in policy["spec"]["validations"] if SIZE_RULE_MARKER in v["expression"]]
    environment = celpy.Environment()
    return environment.program(environment.compile(rule["expression"]))


def _settings() -> Settings:
    return Settings(
        service=ServiceConfig(
            repos=["example-org/project"],
            github_app=GitHubAppConfig(app_id=1, installation_ids={"example-org": 2}, slug="bot"),
        ),
        infra=InfraConfig(repos=[InfraRepoConfig(repo="example-org/infra")]),
    )


def _admits(job: dict[str, Any]) -> bool:
    """Whether the size rule admits the create of `job`, a runner Job of the three containers."""
    pod_spec = job["spec"]["template"]["spec"]
    activation = {
        "request": {"operation": "CREATE"},
        "object": job,
        "oldObject": None,
        "variables": {
            "stage": False,
            "scan": False,
            "phases": True,
            "containers": [*pod_spec["initContainers"], *pod_spec["containers"]],
        },
    }
    return bool(_size_rule().evaluate(json_to_cel(activation)))


def _agent(job: dict[str, Any]) -> dict[str, Any]:
    return next(
        c for c in job["spec"]["template"]["spec"]["initContainers"] if c["name"] == "agent"
    )


def _sized(job: dict[str, Any], cpu: str, memory: str) -> dict[str, Any]:
    """A copy of `job` whose container `agent` has the CPU and the memory as request and limit."""
    sized = copy.deepcopy(job)
    agent = _agent(sized)
    values = {"cpu": cpu, "memory": memory}
    agent["resources"] = {"requests": dict(values), "limits": dict(values)}
    for entry in agent["env"]:
        if entry["name"] == WORKERS_VARIABLE:
            entry["value"] = cpu
    return sized


def _jobs() -> dict[ServiceRow, dict[str, Any]]:
    """The Job of each runner job type, from the builder that the Service calls. The test template
    gives `prepare` and `publish` a row of its own, so each gets the small fixed row of the real
    template, which the same rule pins."""
    cronjob = phase_cronjob_template(RUNNER_TEMPLATE)
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    for container in [*pod_spec["initContainers"], *pod_spec["containers"]]:
        if container["name"] != "agent":
            container["resources"] = {
                "requests": {"cpu": "250m", "memory": "512Mi"},
                "limits": {"cpu": "1", "memory": "2Gi"},
            }
    return {row: runner_job(cronjob, unit) for row, unit in probe_units(_settings(), NOW).items()}


RUNNER_ROWS = frozenset(ServiceRow) - {
    ServiceRow.IMPLEMENT,
    ServiceRow.STAGE,
    ServiceRow.REFINE,
    ServiceRow.ALTERNATIVES,
    ServiceRow.INTAKE,
    ServiceRow.SWEEP,
    ServiceRow.METRICS,
    ServiceRow.BRAIN,
    ServiceRow.RESOLVE,
    ServiceRow.GROUP,
    ServiceRow.SPLIT,
    ServiceRow.WATCH,
    ServiceRow.TASK,
}


def test_every_job_type_that_the_code_sends_is_admitted() -> None:
    jobs = _jobs()
    assert set(jobs) == RUNNER_ROWS
    assert {row: _admits(job) for row, job in jobs.items()} == dict.fromkeys(jobs, True)


def test_each_unit_carries_the_row_of_its_job_type() -> None:
    """The docs-audit, fix-conflict, review and infra-plan Jobs have their own smaller rows, and the
    other Jobs keep the first row (#9813, #9828, #10535)."""
    units = probe_units(_settings(), NOW)
    assert {row: (unit.size.cpu, unit.size.memory) for row, unit in units.items()} == {
        ServiceRow.FIX_CHECKS: ("4", "23Gi"),
        ServiceRow.FIX_CONFLICT: ("1", "512Mi"),
        ServiceRow.REVIEW: ("1", "512Mi"),
        ServiceRow.DOCS_AUDIT: ("3", "6Gi"),
        ServiceRow.INFRA_PLAN: ("1", "1Gi"),
        ServiceRow.INFRA_APPLY: ("4", "23Gi"),
    }


def test_the_policy_admits_each_row_of_the_ladder_and_no_other_size() -> None:
    """The sizes that the rule admits are the rows of the table, among 5 CPUs and 11 memories."""
    job = next(iter(_jobs().values()))
    admitted = {
        (cpu, memory) for cpu in CPUS for memory in MEMORIES if _admits(_sized(job, cpu, memory))
    }
    assert admitted == {(row.cpu, row.memory) for row in RUNNER_SIZES}


def test_the_policy_refuses_a_limit_that_differs_from_its_request() -> None:
    job = copy.deepcopy(next(iter(_jobs().values())))
    row = RUNNER_SIZES[-1]
    _agent(job)["resources"] = {
        "requests": {"cpu": row.cpu, "memory": row.memory},
        "limits": {"cpu": row.cpu, "memory": "23Gi"},
    }
    assert _admits(job) is False


@pytest.mark.parametrize("row", RUNNER_SIZES, ids=lambda row: f"{row.cpu}cpu-{row.memory}")
def test_the_policy_refuses_a_worker_count_that_differs_from_the_cpu_limit(row: Any) -> None:
    job = _sized(next(iter(_jobs().values())), row.cpu, row.memory)
    for entry in _agent(job)["env"]:
        if entry["name"] == WORKERS_VARIABLE:
            entry["value"] = "7"
    assert _admits(job) is False


def test_the_policy_refuses_4_cpu_with_10gi() -> None:
    """The fix-checks Job keeps the first row (23Gi): over 30 days 1 of 38 pods reached 14,572 MiB,
    so 10Gi and the old 16Gi rung are both refused (#9813, #9828)."""
    job = next(iter(_jobs().values()))
    assert (
        _admits(_sized(job, "4", "23Gi")),
        _admits(_sized(job, "4", "16Gi")),
        _admits(_sized(job, "4", "10Gi")),
    ) == (True, False, False)
