"""The admission policy `roadmap-service-jobs` admits the size of each rendered runner CronJob
template under `k8s/devops/runner-sizes/`, and no size that those manifests do not hold (#9813,
#10536).

The four CronJob templates are assembled in Python from `runner-sizes/base/cronjob-runner.yaml`
and each overlay's `kustomization.yaml` (no `kubectl` subprocess in unit tests), and the CEL size
rule is evaluated with `cel-python` on the Job that the real builder makes from each template, and
on sizes that no template holds.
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
from devops_cli.roadmap.implement.implement_size import WORKERS_VARIABLE
from devops_cli.roadmap.job_launcher import runner_job
from devops_cli.roadmap.job_probe import probe_units

REPO_ROOT = Path(__file__).parents[2]
RUNNER_SIZES_DIR = REPO_ROOT / "k8s" / "devops" / "runner-sizes"
OVERLAY_DIRS = ("base", "docs-audit", "fix-conflict", "infra-plan")
POLICY = REPO_ROOT / "k8s" / "devops" / "roadmap-service" / "admissionpolicy.yaml"
# A text that only the rule of the sizes holds: it keeps a size rule of a stage Job and of a
# planner run Job, and the rule of the runner Job of the three containers.
SIZE_RULE_MARKER = "object.spec.template == oldObject.spec.template"
NOW = datetime(2026, 12, 14, tzinfo=UTC)
CPUS = ("1", "2", "3", "4", "8")
MEMORIES = ("256Mi", "512Mi", "1Gi", "4Gi", "6Gi", "10Gi", "11Gi", "12Gi", "16Gi", "23Gi", "32Gi")


def _apply_agent_patch(base: dict[str, Any], patch_doc: dict[str, Any]) -> None:
    patch_inits = patch_doc["spec"]["jobTemplate"]["spec"]["template"]["spec"]["initContainers"]
    target_inits = base["spec"]["jobTemplate"]["spec"]["template"]["spec"]["initContainers"]
    for patch_container in patch_inits:
        target = next(c for c in target_inits if c["name"] == patch_container["name"])
        if "resources" in patch_container:
            for part, values in patch_container["resources"].items():
                target["resources"][part] = {**target["resources"].get(part, {}), **values}
        for entry in patch_container.get("env", []):
            existing = next((e for e in target["env"] if e["name"] == entry["name"]), None)
            if existing is not None:
                existing["value"] = entry["value"]
            else:
                target["env"].append(copy.deepcopy(entry))


def _rendered_templates() -> dict[str, dict[str, Any]]:
    base_doc = yaml.safe_load(
        (RUNNER_SIZES_DIR / "base" / "cronjob-runner.yaml").read_text("utf-8")
    )
    templates: dict[str, dict[str, Any]] = {}
    for overlay in OVERLAY_DIRS:
        doc = copy.deepcopy(base_doc)
        kustomization = yaml.safe_load(
            (RUNNER_SIZES_DIR / overlay / "kustomization.yaml").read_text("utf-8")
        )
        suffix = kustomization.get("nameSuffix", "")
        if suffix:
            doc["metadata"]["name"] = f"{doc['metadata']['name']}{suffix}"
        for patch in kustomization.get("patches", []):
            _apply_agent_patch(doc, yaml.safe_load(patch["patch"]))
        templates[doc["metadata"]["name"]] = doc
    return templates


def _agent_size(cronjob: dict[str, Any]) -> tuple[str, str]:
    inits = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["initContainers"]
    agent = next(c for c in inits if c["name"] == "agent")
    req = agent["resources"]["requests"]
    return str(req["cpu"]), str(req["memory"])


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
    """The Job of each runner job type, built from its rendered CronJob template."""
    templates = _rendered_templates()
    return {
        row: runner_job(templates[unit.template.cronjob], unit)
        for row, unit in probe_units(_settings(), NOW).items()
    }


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


def test_each_unit_selects_the_template_and_size_of_its_job_type() -> None:
    """Each runner row picks its manifest template under `k8s/devops/runner-sizes/` (#10536)."""
    templates = _rendered_templates()
    units = probe_units(_settings(), NOW)
    assert {row: unit.template.cronjob for row, unit in units.items()} == {
        ServiceRow.FIX_CHECKS: "devops-cli-runner",
        ServiceRow.FIX_CONFLICT: "devops-cli-runner-fix-conflict",
        ServiceRow.REVIEW: "devops-cli-runner-fix-conflict",
        ServiceRow.DOCS_AUDIT: "devops-cli-runner-docs-audit",
        ServiceRow.INFRA_PLAN: "devops-cli-runner-infra-plan",
        ServiceRow.INFRA_APPLY: "devops-cli-runner",
    }
    assert {row: _agent_size(templates[unit.template.cronjob]) for row, unit in units.items()} == {
        ServiceRow.FIX_CHECKS: ("4", "23Gi"),
        ServiceRow.FIX_CONFLICT: ("1", "512Mi"),
        ServiceRow.REVIEW: ("1", "512Mi"),
        ServiceRow.DOCS_AUDIT: ("3", "6Gi"),
        ServiceRow.INFRA_PLAN: ("1", "1Gi"),
        ServiceRow.INFRA_APPLY: ("4", "23Gi"),
    }


def test_the_policy_admits_each_template_size_and_no_other_size() -> None:
    """The sizes that the rule admits are exactly the four rendered template sizes."""
    templates = _rendered_templates()
    expected = {_agent_size(doc) for doc in templates.values()}
    job = next(iter(_jobs().values()))
    admitted = {
        (cpu, memory) for cpu in CPUS for memory in MEMORIES if _admits(_sized(job, cpu, memory))
    }
    assert admitted == expected


def test_the_policy_refuses_a_limit_that_differs_from_its_request() -> None:
    job = copy.deepcopy(next(iter(_jobs().values())))
    cpu, memory = _agent_size(_rendered_templates()["devops-cli-runner-fix-conflict"])
    _agent(job)["resources"] = {
        "requests": {"cpu": cpu, "memory": memory},
        "limits": {"cpu": cpu, "memory": "23Gi"},
    }
    assert _admits(job) is False


@pytest.mark.parametrize(
    "template_name",
    [
        "devops-cli-runner",
        "devops-cli-runner-docs-audit",
        "devops-cli-runner-fix-conflict",
        "devops-cli-runner-infra-plan",
    ],
)
def test_the_policy_refuses_a_worker_count_that_differs_from_the_cpu_limit(
    template_name: str,
) -> None:
    cpu, memory = _agent_size(_rendered_templates()[template_name])
    job = _sized(next(iter(_jobs().values())), cpu, memory)
    for entry in _agent(job)["env"]:
        if entry["name"] == WORKERS_VARIABLE:
            entry["value"] = "7"
    assert _admits(job) is False


def test_the_policy_refuses_4_cpu_with_10gi() -> None:
    """The default runner template keeps 23Gi; 16Gi and 10Gi are both refused (#9813, #9828)."""
    job = next(iter(_jobs().values()))
    assert (
        _admits(_sized(job, "4", "23Gi")),
        _admits(_sized(job, "4", "16Gi")),
        _admits(_sized(job, "4", "10Gi")),
    ) == (True, False, False)


def test_all_templates_and_policy_share_sync_wave_minus_one() -> None:
    """Argo CD applies the policy and all four runner templates before the Service (#10536)."""
    docs = [doc for doc in yaml.safe_load_all(POLICY.read_text(encoding="utf-8")) if doc]
    policy = next(doc for doc in docs if doc["metadata"]["name"] == "roadmap-service-jobs")
    assert policy["metadata"]["annotations"]["argocd.argoproj.io/sync-wave"] == "-1"
    for name, doc in _rendered_templates().items():
        assert doc["metadata"]["annotations"]["argocd.argoproj.io/sync-wave"] == "-1", name
