"""Manifest checks of the `roadmap-refine` WorkflowTemplate, its policy and its lane (#4568,
#10265)."""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from devops_cli.config.constants import CONST_GITHUB_AGENT_REFUSED_ENV
from devops_cli.roadmap.phases.names import RefinePhase
from tests.support.paths import REPO_ROOT

DEVOPS_K8S = REPO_ROOT / "k8s" / "devops"
LARGEST_NODE_ALLOCATABLE_MI = 11 * 1024  # smallest node: 11Gi allocatable (docs/CLUSTER.md)
RUN, WORK, STATE = "/run/roadmap", "/run/roadmap/work", "/run/roadmap/state"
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
    containers = [*template["initContainers"], *template["containerSet"]["containers"]]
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


def test_the_refine_containers_run_one_after_the_other_and_publish_is_named_main() -> None:
    """Init containers run in order. The containers of a `containerSet` start at the same time, so
    `main` waits for `judge`. Argo reads the exit code of the container named `main` only, and the
    review does not keep the pod Pending (#10284)."""
    template = _template()
    assert (
        [c["name"] for c in template["initContainers"]],
        [(c["name"], c.get("dependencies")) for c in template["containerSet"]["containers"]],
        _phases()["publish"]["name"],
        "container" in template,
    ) == (["prepare", "agent", "read"], [("judge", None), ("main", ["judge"])], "main", False)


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
    """The volume `state` is only in the phases with the App key. `judge` runs in the same
    `containerSet` as `publish`, so it mounts a volume of its own at that path. The clone and the
    inputs in `work` are read only for each phase that does not write them (ADR 0061)."""
    assert {phase: _mounts(container) for phase, container in _phases().items()} == {
        "prepare": {RUN: ("run", False), WORK: ("work", False), STATE: ("state", False)},
        "agent": {RUN: ("run", False), WORK: ("work", True)},
        "read": {RUN: ("run", False), WORK: ("work", False), STATE: ("state", False)},
        "judge": {RUN: ("run", False), WORK: ("work", True), STATE: ("judge-state", True)},
        "publish": {RUN: ("run", True), WORK: ("work", True), STATE: ("state", True)},
    }


def test_the_refine_pod_keeps_its_request_and_fits_a_node() -> None:
    """The scheduler takes the largest init container, or the sum of the `containerSet`. Both give
    the 512Mi that the pod had with one container."""
    template = _template()
    inits = [c["resources"] for c in template["initContainers"]]
    running = [c["resources"] for c in template["containerSet"]["containers"]]
    requests = [_memory_mi(r["requests"]["memory"]) for r in inits]
    total = sum(_memory_mi(r["requests"]["memory"]) for r in running)
    limits = sum(_memory_mi(r["limits"]["memory"]) for r in running)
    assert (max(requests), total) == (512, 512)
    assert limits <= LARGEST_NODE_ALLOCATABLE_MI
    assert {r["limits"]["memory"] for r in [*inits, *running]} == {"2Gi"}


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
