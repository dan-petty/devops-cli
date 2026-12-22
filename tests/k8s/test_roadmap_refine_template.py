"""Manifest checks of the `roadmap-refine` WorkflowTemplate, its policy and its lane (#4568)."""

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


def _containers() -> list[dict[str, Any]]:
    template = _load("workflowtemplate-roadmap-refine.yaml")
    tmpl = template["spec"]["templates"][0]
    return [*tmpl["initContainers"], tmpl["container"]]


def test_the_refine_template_has_five_ordered_phases_with_the_lane_and_the_limits() -> None:
    template = _load("workflowtemplate-roadmap-refine.yaml")
    spec = template["spec"]
    containers = _containers()
    assert (
        template["metadata"]["name"],
        spec["entrypoint"],
        [parameter["name"] for parameter in spec["arguments"]["parameters"]],
        spec["serviceAccountName"],
        spec["automountServiceAccountToken"],
        spec["synchronization"]["mutexes"],
        spec["synchronization"]["semaphores"],
        [c["name"] for c in containers],
        len(spec["templates"]),
    ) == (
        "roadmap-refine",
        "refine",
        ["repo", "repository", "owner", "name", "lock", "item"],
        "devops-cli",
        False,
        [
            {
                "name": "refine-{{workflow.parameters.lock}}-shard-"
                "{{=asInt(workflow.parameters.item) % 16}}"
            }
        ],
        [{"configMapKeyRef": {"name": "roadmap-limits", "key": "refine"}}],
        ["prepare", "agent", "read", "judge", "publish"],
        1,
    )
    for model_c in (containers[1], containers[3]):
        assert model_c["resources"] == {
            "requests": {"cpu": "250m", "memory": "512Mi"},
            "limits": {"cpu": "2", "memory": "2Gi"},
        }


def test_the_refine_pod_carries_the_labels_and_the_secret_references() -> None:
    template = _load("workflowtemplate-roadmap-refine.yaml")
    labels = template["spec"]["podMetadata"]["labels"]
    by_name = {c["name"]: c for c in _containers()}
    prepare_refs = {
        env["name"]: env["valueFrom"]["secretKeyRef"]
        for env in by_name["prepare"]["env"]
        if "valueFrom" in env
    }
    agent_refs = {
        env["name"]: env["valueFrom"]["secretKeyRef"]
        for env in by_name["agent"]["env"]
        if "valueFrom" in env
    }
    judge_refs = {
        env["name"]: env["valueFrom"]["secretKeyRef"]
        for env in by_name["judge"]["env"]
        if "valueFrom" in env
    }
    assert (
        labels["app.kubernetes.io/component"],
        labels["valkey-client"],
        labels["browser-client"],
        list(agent_refs),
        list(judge_refs),
        agent_refs["DEVOPS_CLI_AI_API_KEY"]["name"],
        prepare_refs["DEVOPS_CLI_ROADMAP_STATE_PASSWORD"],
        prepare_refs["DEVOPS_CLI_QDRANT_API_KEY"],
    ) == (
        "roadmap-refine",
        "true",
        "true",
        ["DEVOPS_CLI_AI_API_KEY"],
        ["DEVOPS_CLI_AI_API_KEY"],
        "devops-jobs-llm-key",
        {"name": "valkey-roadmap-auth", "key": "sweep"},
        {"name": "qdrant-research-token", "key": "api-key", "optional": True},
    )


def test_the_refine_template_memory_fits_a_node() -> None:
    for container in _containers():
        resources = container["resources"]
        assert _memory_mi(resources["requests"]["memory"]) <= LARGEST_NODE_ALLOCATABLE_MI
        assert _memory_mi(resources["limits"]["memory"]) <= LARGEST_NODE_ALLOCATABLE_MI


def test_the_refine_policy_the_lane_and_the_kustomization() -> None:
    policies = list(
        yaml.safe_load_all((DEVOPS_K8S / "networkpolicy-research.yaml").read_text(encoding="utf-8"))
    )
    (policy,) = [p for p in policies if p and p["metadata"]["name"] == "searxng-refine-clients"]
    limits = _load("configmap-roadmap-limits.yaml")
    kustomize = _load("kustomization.yaml")
    assert (
        policy["spec"]["podSelector"]["matchLabels"],
        policy["spec"]["egress"][0]["ports"],
        limits["data"]["refine"],
        "workflowtemplate-roadmap-refine.yaml" in kustomize["resources"],
    ) == (
        {
            "app.kubernetes.io/name": "devops-cli-job",
            "app.kubernetes.io/component": "roadmap-refine",
        },
        [{"protocol": "TCP", "port": 8080}],
        "2",
        True,
    )
