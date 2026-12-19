"""Manifest checks of the `roadmap-task` WorkflowTemplate and its lane (#10745)."""

from __future__ import annotations

from typing import Any

import yaml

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
