"""Runner Job sizes come from CronJob templates, not a table in code (#10536)."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from devops_cli.config import settings
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    RUNNER_DOCS_AUDIT_TEMPLATE,
    RUNNER_FIX_CONFLICT_TEMPLATE,
    RUNNER_INFRA_PLAN_TEMPLATE,
    RUNNER_TEMPLATE,
)
from devops_cli.roadmap.implement import implement_size
from devops_cli.roadmap.implement.implement_size import (
    WORKERS_VARIABLE,
    runner_template,
    template_cpu,
)
from devops_cli.roadmap.job_launcher import RunnerUnit, runner_job
from tests.support.job_templates import phase_cronjob_template

REPO = RepoRef("example-org/project")

OWN_TEMPLATES = {
    ServiceRow.DOCS_AUDIT: RUNNER_DOCS_AUDIT_TEMPLATE,
    ServiceRow.FIX_CONFLICT: RUNNER_FIX_CONFLICT_TEMPLATE,
    ServiceRow.REVIEW: RUNNER_FIX_CONFLICT_TEMPLATE,
    ServiceRow.INFRA_PLAN: RUNNER_INFRA_PLAN_TEMPLATE,
}


def _template_with_resources(
    template: Any, cpu: str, memory: str, *, ephemeral: str = "4Gi"
) -> dict[str, Any]:
    cronjob = phase_cronjob_template(template)
    inits = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["initContainers"]
    agent = next(c for c in inits if c["name"] == "agent")
    agent["resources"] = {
        "requests": {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral},
        "limits": {"cpu": cpu, "memory": memory, "ephemeral-storage": "17Gi"},
    }
    return cronjob


def _unit(row: ServiceRow) -> RunnerUnit:
    return RunnerUnit(
        row=row,
        repo=REPO,
        item=1,
        args=("roadmap", "step", str(row)),
        name=f"devops-cli-{row}-job-1",
        deadline=3600,
    )


def _agent(job: dict[str, Any]) -> dict[str, Any]:
    return next(
        c for c in job["spec"]["template"]["spec"]["initContainers"] if c["name"] == "agent"
    )


def test_the_size_module_has_no_table_or_runner_size_class() -> None:
    assert not hasattr(implement_size, "RUNNER_SIZES")
    assert not hasattr(implement_size, "RunnerSize")


def test_each_job_type_selects_its_cronjob_template() -> None:
    assert {row: runner_template(row) for row in ServiceRow} == {
        row: OWN_TEMPLATES.get(row, RUNNER_TEMPLATE) for row in ServiceRow
    }


@pytest.mark.parametrize(
    ("row", "template", "cpu", "memory"),
    [
        (ServiceRow.DOCS_AUDIT, RUNNER_DOCS_AUDIT_TEMPLATE, "3", "6Gi"),
        (ServiceRow.FIX_CONFLICT, RUNNER_FIX_CONFLICT_TEMPLATE, "1", "512Mi"),
        (ServiceRow.REVIEW, RUNNER_FIX_CONFLICT_TEMPLATE, "1", "512Mi"),
        (ServiceRow.INFRA_PLAN, RUNNER_INFRA_PLAN_TEMPLATE, "1", "1Gi"),
        (ServiceRow.FIX_CHECKS, RUNNER_TEMPLATE, "4", "23Gi"),
    ],
)
def test_runner_job_keeps_template_resources_and_sets_workers_from_cpu(
    row: ServiceRow, template: Any, cpu: str, memory: str
) -> None:
    cronjob = _template_with_resources(template, cpu, memory)
    job = runner_job(cronjob, _unit(row))
    agent = _agent(job)
    assert agent["resources"] == {
        "requests": {"cpu": cpu, "memory": memory, "ephemeral-storage": "4Gi"},
        "limits": {"cpu": cpu, "memory": memory, "ephemeral-storage": "17Gi"},
    }
    workers = [e["value"] for e in agent["env"] if e["name"] == WORKERS_VARIABLE]
    assert workers == [cpu]


def test_template_cpu_raises_when_cpu_request_is_missing() -> None:
    cronjob = copy.deepcopy(_template_with_resources(RUNNER_TEMPLATE, "4", "23Gi"))
    inits = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["initContainers"]
    agent = next(c for c in inits if c["name"] == "agent")
    del agent["resources"]["requests"]["cpu"]
    with pytest.raises(ClusterJobError, match="no CPU request"):
        template_cpu(cronjob, RUNNER_TEMPLATE)


PARALLEL_VARIABLE = "DEVOPS_CLI_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS"


def _parallel_limit() -> int:
    settings.reset_settings_cache()
    return settings.load_settings().roadmap.implement.max_parallel_jobs


def test_the_parallel_limit_defaults_to_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PARALLEL_VARIABLE, raising=False)
    assert _parallel_limit() == 1
    monkeypatch.setenv(PARALLEL_VARIABLE, "3")
    assert _parallel_limit() == 3
