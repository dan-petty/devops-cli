"""Manifest checks of the `roadmap-refine` WorkflowTemplate, its policy and its lane (#4568,
#10265)."""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from devops_cli.config.constants import CONST_GITHUB_AGENT_REFUSED_ENV
from devops_cli.config.defaults import DEFAULT_ROADMAP_BRANCH_RUNS
from devops_cli.roadmap.phases.names import RefinePhase
from tests.support.paths import REPO_ROOT

DEVOPS_K8S = REPO_ROOT / "k8s" / "devops"
LARGEST_NODE_ALLOCATABLE_MI = 11 * 1024  # smallest node: 11Gi allocatable (docs/CLUSTER.md)
RUN, WORK, STATE = "/run/roadmap", "/run/roadmap/work", "/run/roadmap/state"
MOST_REFINE_MODEL_CALLS = 2  # the refine Workflows of the lane x the proposal runs of each (#4568)
MODEL_PHASES = ("agent", "judge")
APP_PHASES = ("prepare", "read", "publish")


def _load(name: str) -> dict[str, Any]:
    return yaml.safe_load((DEVOPS_K8S / name).read_text(encoding="utf-8"))


def _memory_mi(value: str) -> int:
    assert value.endswith(("Mi", "Gi")), value
    number = int(value[:-2])
    return number * 1024 if value.endswith("Gi") else number


def _template() -> dict[str, Any]:
    (template,) = _load("workflowtemplate-roadmap-refine.yaml")["spec"]["templates"]
    return template


def _phases() -> dict[str, dict[str, Any]]:
    """The containers of the pod by the phase that their command runs, in the order they run."""
    template = _template()
    containers = [*template["initContainers"], template["container"]]
    return {c["args"][c["args"].index("--phase") + 1]: c for c in containers}


def _secrets(container: dict[str, Any]) -> dict[str, tuple[str, str]]:
    refs = {e["name"]: e["valueFrom"]["secretKeyRef"] for e in container["env"] if "valueFrom" in e}
    return {name: (ref["name"], ref["key"]) for name, ref in refs.items()}


def _mounts(container: dict[str, Any]) -> dict[str, tuple[str, bool]]:
    return {
        m["mountPath"]: (m["name"], m.get("readOnly", False))
        for m in container["volumeMounts"]
        if m["mountPath"].startswith(RUN)
    }


def test_the_refine_template_has_the_lane_and_one_container_for_each_phase() -> None:
    template = _load("workflowtemplate-roadmap-refine.yaml")
    spec = template["spec"]
    command = ["roadmap", "refine", "--repo", "{{workflow.parameters.repo}}"]
    command += ["--job-item", "{{workflow.parameters.item}}", "--confirm"]
    assert (
        template["metadata"]["name"],
        spec["entrypoint"],
        [parameter["name"] for parameter in spec["arguments"]["parameters"]],
        spec["serviceAccountName"],
        spec["automountServiceAccountToken"],
        spec["synchronization"]["mutexes"],
        spec["synchronization"]["semaphores"],
        [container["args"] for container in _phases().values()],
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
        [[*command, "--phase", phase, "--work", RUN] for phase in RefinePhase],
    )


def test_the_model_phases_of_refine_end_before_publish_starts() -> None:
    """The kubelet starts an init container after the one before it ended, and `container` after the
    last of them. So no container with the model key runs beside one with the App key."""
    template = _template()
    assert (
        [c["name"] for c in template["initContainers"]],
        list(_phases())[-1],
        {"containerSet", "sidecars"} & set(template),
        [c["name"] for c in template["initContainers"] if "restartPolicy" in c],
    ) == (["prepare", "agent", "read", "judge"], "publish", set(), [])


def test_the_init_containers_of_refine_mount_the_argo_volume_read_only() -> None:
    """The phases need no write access to the Argo volume. Argo adds the mount to each init
    container of the template before it applies `podSpecPatch`."""
    template = _template()
    mount = {"name": "var-run-argo", "mountPath": "/var/run/argo", "readOnly": True}
    assert yaml.safe_load(template["podSpecPatch"]) == {
        "initContainers": [
            {"name": container["name"], "volumeMounts": [mount]}
            for container in template["initContainers"]
        ]
    }


def test_the_refine_pod_carries_the_labels_and_no_state_password_in_a_model_phase() -> None:
    labels = _load("workflowtemplate-roadmap-refine.yaml")["spec"]["podMetadata"]["labels"]
    phases = _phases()
    assert (
        labels["app.kubernetes.io/component"],
        labels["valkey-client"],
        labels["browser-client"],
        [_secrets(phases[phase]) for phase in MODEL_PHASES],
        [_secrets(phases[phase]) for phase in APP_PHASES],
    ) == (
        "roadmap-refine",
        "true",
        "true",
        [{"DEVOPS_CLI_AI_API_KEY": ("devops-jobs-llm-key", "api-key")}] * 2,
        [
            {
                "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY": (
                    "devops-cli",
                    "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
                ),
                "DEVOPS_CLI_VALKEY_PASSWORD": ("devops-cli", "VALKEY_SWEEP_PASSWORD"),
                "DEVOPS_CLI_ROADMAP_STATE_PASSWORD": ("valkey-roadmap-auth", "sweep"),
            }
        ]
        * 3,
    )


@pytest.mark.parametrize("phase", MODEL_PHASES)
def test_a_model_phase_of_refine_reaches_no_github(phase: str) -> None:
    """A model phase holds no name that the guard refuses, and git fetches no blob that the
    blobless clone does not hold, so no command of the phase makes a GitHub request (#10265)."""
    container = _phases()[phase]
    names = {env["name"] for env in container["env"]}
    values = {env["name"]: env.get("value") for env in container["env"]}
    assert not names & set(CONST_GITHUB_AGENT_REFUSED_ENV)
    assert "envFrom" not in container
    assert values["GIT_NO_LAZY_FETCH"] == "1"


def test_a_model_phase_of_refine_cannot_change_what_the_app_phases_read() -> None:
    """The volume `state` is only in the phases with the App key. The clone and the inputs in `work`
    are read only for each phase that does not write them (ADR 0061)."""
    assert {phase: _mounts(container) for phase, container in _phases().items()} == {
        "prepare": {RUN: ("run", False), WORK: ("work", False), STATE: ("state", False)},
        "agent": {RUN: ("run", False), WORK: ("work", True)},
        "read": {RUN: ("run", False), WORK: ("work", False), STATE: ("state", False)},
        "judge": {RUN: ("run", False), WORK: ("work", True)},
        "publish": {RUN: ("run", True), WORK: ("work", True), STATE: ("state", True)},
    }


def test_the_refine_pod_keeps_its_request_and_fits_a_node() -> None:
    """One phase runs at a time, so the scheduler takes the largest request. It is the 512Mi that
    the pod had with one container."""
    sizes = [container["resources"] for container in _phases().values()]
    assert (
        {_memory_mi(size["requests"]["memory"]) for size in sizes},
        {size["limits"]["memory"] for size in sizes},
    ) == ({512}, {"2Gi"})
    assert max(_memory_mi(size["limits"]["memory"]) for size in sizes) <= (
        LARGEST_NODE_ALLOCATABLE_MI
    )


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


@pytest.mark.parametrize("name", ["configmap.yaml", "configmap-sandbox.yaml"])
def test_the_lane_and_the_proposal_runs_make_no_more_model_calls_together(name: str) -> None:
    """The slots of the lane `refine` times `roadmap.refine.branch_runs` (#11390).

    The runs of one Workflow hold one slot together, so a change that sets more runs also sets
    fewer slots of the lane.
    """
    slots = int(_load("configmap-roadmap-limits.yaml")["data"]["refine"])
    refine: dict[str, Any] = {}
    for file, key in ((name, "devops-cli.yaml"), ("configmap-overrides.yaml", "overrides.yaml")):
        refine |= yaml.safe_load(_load(file)["data"][key]).get("roadmap", {}).get("refine", {})
    runs = refine.get("branch_runs", DEFAULT_ROADMAP_BRANCH_RUNS)
    assert slots * runs <= MOST_REFINE_MODEL_CALLS, f"{slots} slots x {runs} runs"
