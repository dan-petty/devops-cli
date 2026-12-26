"""Manifest checks of the `roadmap-task` WorkflowTemplate and its lane (#10745)."""

from __future__ import annotations

from typing import Any

import yaml

from devops_cli.config.constants import CONST_ROADMAP_TASK_WINDOW_WAIT_END_SECONDS
from devops_cli.config.defaults import DEFAULT_AI_REQUEST_TIMEOUT_SECONDS
from devops_cli.config.settings import AIConfig
from devops_cli.roadmap.task_publish import _WRITE_ATTEMPTS, _WRITE_FIRST_WAIT_SECONDS
from tests.support.paths import REPO_ROOT

DEVOPS_K8S = REPO_ROOT / "k8s" / "devops"
LARGEST_NODE_ALLOCATABLE_MI = 11 * 1024  # smallest node: 11Gi allocatable (docs/CLUSTER.md)


def _load(name: str) -> dict[str, Any]:
    return yaml.safe_load((DEVOPS_K8S / name).read_text(encoding="utf-8"))


def _memory_mi(value: str) -> int:
    assert value.endswith(("Mi", "Gi")), value
    number = int(value[:-2])
    return number * 1024 if value.endswith("Gi") else number


def test_roadmap_task_template_follows_the_split_sizes_and_lane() -> None:
    template = _load("workflowtemplate-roadmap-task.yaml")
    spec = template["spec"]
    container = spec["templates"][0]["container"]
    assert (
        template["metadata"]["name"],
        spec["activeDeadlineSeconds"],
        spec["serviceAccountName"],
        spec["automountServiceAccountToken"],
        spec["synchronization"]["mutexes"],
        spec["synchronization"]["semaphores"],
        container["resources"],
    ) == (
        "roadmap-task",
        3600,
        "devops-cli",
        False,
        [{"name": "task-{{workflow.parameters.repo}}"}],
        [{"configMapKeyRef": {"name": "roadmap-limits", "key": "task"}}],
        {
            "requests": {"cpu": "250m", "memory": "512Mi"},
            "limits": {"cpu": "2", "memory": "2Gi"},
        },
    )
    assert "command" not in container or container["command"] == ["devops"]


def test_roadmap_task_template_memory_fits_a_node() -> None:
    template = _load("workflowtemplate-roadmap-task.yaml")
    resources = template["spec"]["templates"][0]["container"]["resources"]
    assert _memory_mi(resources["requests"]["memory"]) <= LARGEST_NODE_ALLOCATABLE_MI
    assert _memory_mi(resources["limits"]["memory"]) <= LARGEST_NODE_ALLOCATABLE_MI


def test_roadmap_task_lane_and_kustomization() -> None:
    limits = _load("configmap-roadmap-limits.yaml")
    assert limits["data"]["task"] == "1"
    kustomize = _load("kustomization.yaml")
    assert "workflowtemplate-roadmap-task.yaml" in kustomize["resources"]


def test_the_task_pod_reaches_the_search_and_the_browser_as_the_refine_pod_does() -> None:
    """The agent has web tools, so its pod needs the two paths to namespace research (#11368)."""
    spec = _load("workflowtemplate-roadmap-task.yaml")["spec"]
    policies = yaml.safe_load_all(
        (DEVOPS_K8S / "networkpolicy-research.yaml").read_text(encoding="utf-8")
    )
    by_name = {p["metadata"]["name"]: p["spec"] for p in policies if p}
    task, refine = by_name["searxng-task-clients"], by_name["searxng-refine-clients"]
    selected = task["podSelector"]["matchLabels"]
    for labels in (spec["podMetadata"]["labels"], spec["templates"][0]["metadata"]["labels"]):
        assert labels["browser-client"] == "true"
        assert selected.items() <= labels.items()
    assert task["egress"] == refine["egress"]


def test_the_time_limit_of_the_run_ends_before_the_deadline_of_the_workflow() -> None:
    """The run checks its time before each model request. So the last request can still use its whole
    timeout, and then 8 writes can each wait for a transient fault (#11368). The limit leaves out
    the waits for a full request window, so this holds for a run with no such wait (#11593)."""
    deadline = _load("workflowtemplate-roadmap-task.yaml")["spec"]["activeDeadlineSeconds"]
    config = yaml.safe_load(_load("configmap.yaml")["data"]["devops-cli.yaml"])

    waits = sum(_WRITE_FIRST_WAIT_SECONDS * 2**n for n in range(_WRITE_ATTEMPTS - 1))
    limit = config["roadmap"]["task"]["time_limit_minutes"] * 60
    assert limit + DEFAULT_AI_REQUEST_TIMEOUT_SECONDS + 8 * waits < deadline


def test_a_wait_for_a_full_window_ends_before_the_deadline_of_the_workflow() -> None:
    """The step ends itself with exit status 75 and its reason, before the Workflow stops the pod. A
    wait can use the time that the agent does not need (#11593)."""
    deadline = _load("workflowtemplate-roadmap-task.yaml")["spec"]["activeDeadlineSeconds"]
    config = yaml.safe_load(_load("configmap.yaml")["data"]["devops-cli.yaml"])

    limit = config["roadmap"]["task"]["time_limit_minutes"] * 60
    assert limit < CONST_ROADMAP_TASK_WINDOW_WAIT_END_SECONDS < deadline


def test_the_row_is_on_and_the_run_has_the_model_and_the_window_of_refine() -> None:
    """The code holds the model of the task, so a pod of an earlier release still reads the
    ConfigMap: `ai.tasks` refuses a key that it does not know (#11368)."""
    config = yaml.safe_load(_load("configmap.yaml")["data"]["devops-cli.yaml"])
    ai = AIConfig.model_validate(config["ai"])
    task, refine = ai.for_task("task"), ai.for_task("refine")

    assert config["roadmap"]["task"]["mode"] == "on"
    assert "task" not in config["ai"]["tasks"]
    assert (task.model, task.context_window, task.max_tokens, task.reasoning_effort) == (
        refine.model,
        refine.context_window,
        refine.max_tokens,
        refine.reasoning_effort,
    )
