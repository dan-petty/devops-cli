"""The Job that a CronJob's template makes, and the stage Workflow of one item (#5483, #6594).

The CronJob template has the shape of each template (`tests.support.job_templates`), not the values
of a committed manifest.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
import yaml
from kubernetes.utils.quantity import parse_quantity

from devops_cli.config import constants
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    BRAIN_PRIVATE_RULES_CONFIGMAP,
    IMPLEMENT_WORKFLOW_TEMPLATE,
    RUNNER_TEMPLATE,
    TemplateName,
    build_job,
    image_digest,
    implement_workflow,
    implement_workflow_arguments,
    runner_job_labels,
    runner_job_name,
    stage_job_name,
    stage_workflow,
    template_container,
)
from devops_cli.roadmap.job_launcher import RunnerUnit, runner_job
from tests.k8s.test_roadmap_service_jobs_policy_brain_private_rules import evaluate_policy
from tests.support.job_templates import (
    PHASE_RESOURCES,
    cronjob_template,
    phase_cronjob_template,
)
from tests.support.paths import REPO_ROOT

REPO = RepoRef("Example/Project")
DEADLINE = datetime(2026, 11, 13, 15, 0, tzinfo=UTC)
BRANCH = "fix/42-the-job-drops-a-comment"


def _stage_workflow(item: int = 42, plan_key: str = "body-hash") -> dict[str, Any]:
    name = stage_job_name(REPO, item, plan_key)
    return stage_workflow(REPO, item, name, deadline=DEADLINE, branch=BRANCH, worktree="/clone")


def test_the_run_job_templates_are_the_default_and_the_runner_only() -> None:
    assert [member.value for member in TemplateName] == ["default", "runner"]


def test_the_workflow_carries_the_component_owner_repo_and_item_labels() -> None:
    workflow = _stage_workflow()

    assert workflow["metadata"]["labels"] == {
        "app.kubernetes.io/name": "devops-cli-job",
        "app.kubernetes.io/component": "roadmap-stage",
        "app.kubernetes.io/part-of": "devops-cli-stack",
        "app.kubernetes.io/managed-by": "devops-cli",
        "roadmap.devops-cli/owner": "example",
        "roadmap.devops-cli/repo": "project",
        "roadmap.devops-cli/item": "42",
    }


@pytest.mark.parametrize("name", ["a", "a-very-long-repository-name-" * 4])
def test_the_name_has_at_most_63_characters_and_starts_with_the_stage_prefix(name: str) -> None:
    job_name = stage_job_name(RepoRef(f"example/{name}"), 123456, "body-hash")

    assert (len(job_name) <= 63, job_name.startswith("devops-cli-stage-")) == (True, True)


def test_the_same_item_and_plan_key_give_the_same_name_and_another_key_another_name() -> None:
    first = stage_job_name(REPO, 42, "body-hash")

    assert (
        stage_job_name(RepoRef("example/project"), 42, "body-hash"),
        stage_job_name(REPO, 42, "other-hash") != first,
        stage_job_name(REPO, 43, "body-hash") != first,
    ) == (first, True, True)


def test_the_workflow_holds_only_the_template_and_the_arguments_of_the_item() -> None:
    workflow = _stage_workflow()
    arguments = {p["name"]: p["value"] for p in workflow["spec"]["arguments"]["parameters"]}

    assert (workflow["spec"]["workflowTemplateRef"], set(workflow["spec"]), arguments) == (
        {"name": "roadmap-stage"},
        {"workflowTemplateRef", "arguments"},
        {
            "repo": "Example/Project",
            "repository": "example/project",
            "owner": "example",
            "name": "project",
            "lock": "example.project",
            "item": "42",
            "deadline": "2026-11-13T15:00:00+00:00",
            "branch": BRANCH,
            "worktree": "/clone",
        },
    )


def test_runner_job_labels_and_annotation_reach_job_and_pod() -> None:
    cronjob = cronjob_template(RUNNER_TEMPLATE)
    repo = RepoRef("Dan-Petty/DevOps-CLI")
    item = 4558
    name = runner_job_name(repo, item)
    job = build_job(
        cronjob,
        ["roadmap", "implement", "--repo", repo.display, "--item", str(item), "--confirm"],
        name,
        template=RUNNER_TEMPLATE,
        repo=repo,
        item=item,
    )
    wanted_labels = {
        "app.kubernetes.io/name": "devops-cli-job",
        "app.kubernetes.io/component": "roadmap-implement",
        "app.kubernetes.io/part-of": "devops-cli-stack",
        "app.kubernetes.io/managed-by": "devops-cli",
        "roadmap.devops-cli/owner": "dan-petty",
        "roadmap.devops-cli/repo": "devops-cli",
        "roadmap.devops-cli/item": "4558",
        "implement-repo": repo.id,
    }
    wanted_annotation = {"roadmap.devops-cli/repository": "dan-petty/devops-cli"}

    assert (
        wanted_labels.items() <= job["metadata"]["labels"].items(),
        wanted_labels.items() <= job["spec"]["template"]["metadata"]["labels"].items(),
        wanted_annotation.items() <= job["metadata"].get("annotations", {}).items(),
        wanted_annotation.items()
        <= job["spec"]["template"]["metadata"].get("annotations", {}).items(),
    ) == (True, True, True, True)


@pytest.mark.parametrize("name", ["devops-cli", "a-very-long-repository-name-" * 4])
def test_runner_job_name_matches_adhoc_naming_rules(name: str) -> None:
    repo = RepoRef(f"dan-petty/{name}")
    job_name = runner_job_name(repo, 4558)

    assert (len(job_name) <= 63, job_name.startswith("devops-cli-implement-")) == (True, True)


def test_runner_job_labels_builds_expected_labels() -> None:
    repo = RepoRef("Dan-Petty/DevOps-CLI")
    labels = runner_job_labels(repo, 4558)
    assert labels == {
        "app.kubernetes.io/component": "roadmap-implement",
        "app.kubernetes.io/part-of": "devops-cli-stack",
        "app.kubernetes.io/managed-by": "devops-cli",
        "roadmap.devops-cli/owner": "dan-petty",
        "roadmap.devops-cli/repo": "devops-cli",
        "roadmap.devops-cli/item": "4558",
        "implement-repo": repo.id,
    }


RUN_ARGS = ["roadmap", "implement", "--repo", "Example/Project", "--item", "42"]
TRACE = {"TRACEPARENT": "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"}
SIZE = {"limits": {"memory": "4Gi"}}


def _runner_job(cronjob: dict[str, Any]) -> dict[str, Any]:
    return build_job(
        cronjob, RUN_ARGS, "job-x", template=RUNNER_TEMPLATE, env=TRACE, resources=SIZE
    )


def _containers(job: dict[str, Any]) -> dict[str, dict[str, Any]]:
    pod_spec = job["spec"]["template"]["spec"]
    listed = [*pod_spec.get("initContainers", []), *pod_spec["containers"]]
    return {container["name"]: container for container in listed}


def _env(container: dict[str, Any]) -> dict[str, str]:
    return {entry["name"]: entry.get("value", "") for entry in container.get("env", [])}


def test_the_one_container_runner_template_runs_the_command_with_its_trace_and_size() -> None:
    """The runner template of today keeps its one container `runner`, and the command runs every
    phase in it (#6690)."""
    (runner,) = _containers(_runner_job(cronjob_template(RUNNER_TEMPLATE))).values()
    assert (
        runner["name"],
        runner["args"],
        _env(runner)["TRACEPARENT"],
        runner["resources"]["limits"]["memory"],
    ) == ("runner", RUN_ARGS, TRACE["TRACEPARENT"], "4Gi")


def test_each_phase_container_runs_its_phase_on_the_run_folder_with_one_trace() -> None:
    """On the phases, each container runs the command with its own `--phase` on the run folder,
    and all three get the same trace context. Only `agent` gets the size of the unit; `prepare`
    and `publish` keep the small row of the template (#3700, #6690)."""
    containers = _containers(_runner_job(phase_cronjob_template(RUNNER_TEMPLATE)))
    assert {
        name: (
            container["args"],
            _env(container)["TRACEPARENT"],
            container["resources"]["limits"]["memory"],
        )
        for name, container in containers.items()
    } == {
        phase: (
            [*RUN_ARGS, "--phase", phase, "--work", "/run/roadmap"],
            TRACE["TRACEPARENT"],
            "4Gi" if phase == "agent" else PHASE_RESOURCES["limits"]["memory"],
        )
        for phase in ("prepare", "agent", "publish")
    }


@pytest.mark.parametrize(
    ("cronjob", "name", "found"),
    [
        (cronjob_template(RUNNER_TEMPLATE), None, "runner"),
        (phase_cronjob_template(RUNNER_TEMPLATE), "agent", "agent"),
        (phase_cronjob_template(RUNNER_TEMPLATE), "publish", "publish"),
    ],
    ids=["one-container", "init-container", "app-container"],
)
def test_the_template_container_is_found_by_its_name(
    cronjob: dict[str, Any], name: str | None, found: str
) -> None:
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    assert template_container(pod_spec, RUNNER_TEMPLATE, name)["name"] == found


@pytest.mark.parametrize(
    "make", [cronjob_template, phase_cronjob_template], ids=["one-container", "phases"]
)
def test_the_image_digest_is_read_from_either_template(make: Any) -> None:
    cronjob = make(RUNNER_TEMPLATE, image="registry.example.com/runner@sha256:abc")
    assert image_digest(cronjob, RUNNER_TEMPLATE) == "sha256:abc"


def test_two_runner_jobs_carry_distinct_instance_ids_on_every_phase_container() -> None:
    """Each runner Job sets `OTEL_RESOURCE_ATTRIBUTES` to `service.instance.id=<job-name>` on
    every phase container, so concurrent Jobs do not write one collector stream (#8463)."""
    template = phase_cronjob_template(RUNNER_TEMPLATE)
    jobs = [
        runner_job(
            template,
            RunnerUnit(
                row=ServiceRow.FIX_CHECKS,
                repo=REPO,
                item=item,
                args=("roadmap", "step", "fix-checks", "--item", str(item)),
                name=f"devops-cli-fix-checks-project-{item}-000{item}",
                deadline=timedelta(hours=1),
                labels={},
            ),
        )
        for item in (42, 43)
    ]

    ids_by_job = []
    for job in jobs:
        expected = f"service.instance.id={job['metadata']['name']}"
        phase_values = [
            next(entry for entry in container["env"] if entry["name"] == "OTEL_RESOURCE_ATTRIBUTES")
            for container in _containers(job).values()
        ]
        assert [("valueFrom" in entry, entry.get("value")) for entry in phase_values] == [
            (False, expected),
            (False, expected),
            (False, expected),
        ]
        ids_by_job.append(expected)

    assert ids_by_job[0] != ids_by_job[1]


INFRA_ROWS = [ServiceRow.INFRA_PLAN, ServiceRow.INFRA_APPLY]
OTHER_ROWS = [
    ServiceRow.DOCS_AUDIT,
    ServiceRow.IMPLEMENT,
    ServiceRow.FIX_CHECKS,
    ServiceRow.FIX_CONFLICT,
]


def _unit(row: ServiceRow) -> RunnerUnit:
    """A runner unit of `row` with the args of its command."""
    command = {
        ServiceRow.INFRA_PLAN: ("infra-plan", "--head", "main"),
        ServiceRow.INFRA_APPLY: ("infra-apply", "--commit", "a" * 40),
    }.get(row, (str(row),))
    return RunnerUnit(
        row=row,
        repo=REPO,
        item=42,
        args=("roadmap", "step", *command, "--repo", REPO.display, "--pull", "42"),
        name=f"devops-cli-{row}-job-x",
        deadline=7200,
    )


def _infra_job(row: ServiceRow) -> dict[str, Any]:
    return runner_job(phase_cronjob_template(RUNNER_TEMPLATE), _unit(row))


@pytest.mark.parametrize("row", INFRA_ROWS, ids=[str(row) for row in INFRA_ROWS])
def test_only_the_agent_of_an_infra_row_mounts_the_infra_ssh_key(row: ServiceRow) -> None:
    """`runner_job` adds writable emptyDir `ssh-dir` and Secret `infra-ssh-key` (mode 0400,
    optional), mounts `ssh-dir` at `/home/devops/.ssh` and `infra-ssh-key` read-only as `subPath:
    id_ed25519` at `/home/devops/.ssh/id_ed25519` in `agent`, and sets the key path on `agent` only
    (#9286, #9624)."""
    job = _infra_job(row)
    pod_spec = job["spec"]["template"]["spec"]
    containers = _containers(job)

    assert [
        volume for volume in pod_spec["volumes"] if volume["name"] in {"ssh-dir", "infra-ssh-key"}
    ] == [
        {"name": "ssh-dir", "emptyDir": {}},
        {
            "name": "infra-ssh-key",
            "secret": {"secretName": "infra-ssh-key", "defaultMode": 0o400, "optional": True},
        },
    ]
    assert {
        name: [
            mount
            for mount in container.get("volumeMounts", [])
            if mount["name"] in {"ssh-dir", "infra-ssh-key"}
        ]
        for name, container in containers.items()
    } == {
        "prepare": [],
        "agent": [
            {"name": "ssh-dir", "mountPath": "/home/devops/.ssh"},
            {
                "name": "infra-ssh-key",
                "mountPath": "/home/devops/.ssh/id_ed25519",
                "subPath": "id_ed25519",
                "readOnly": True,
            },
        ],
        "publish": [],
    }
    assert {
        name: _env(container).get("ANSIBLE_SSH_PRIVATE_KEY_FILE", "")
        for name, container in containers.items()
    } == {
        "prepare": "",
        "agent": "/home/devops/.ssh/id_ed25519",
        "publish": "",
    }


@pytest.mark.parametrize("row", OTHER_ROWS, ids=[str(row) for row in OTHER_ROWS])
def test_another_row_holds_no_infra_ssh_key(row: ServiceRow) -> None:
    """No other runner row has the key volume, a mount of it or the variable (#9286)."""
    job = runner_job(phase_cronjob_template(RUNNER_TEMPLATE), _unit(row))
    pod_spec = job["spec"]["template"]["spec"]

    assert [volume["name"] for volume in pod_spec.get("volumes", [])] == []
    assert [
        mount["name"]
        for container in _containers(job).values()
        for mount in container.get("volumeMounts", [])
    ] == []
    assert [
        entry["name"]
        for container in _containers(job).values()
        for entry in container.get("env", [])
        if entry["name"] == "ANSIBLE_SSH_PRIVATE_KEY_FILE"
    ] == []


@pytest.mark.parametrize("row", INFRA_ROWS, ids=[str(row) for row in INFRA_ROWS])
def test_the_pod_of_an_infra_row_carries_the_ssh_egress_label(row: ServiceRow) -> None:
    """The pod of an infra row carries `roadmap.devops-cli/egress: infra-ssh`, and the pod of
    another row carries no such label (#9286)."""
    infra = _infra_job(row)
    other = runner_job(phase_cronjob_template(RUNNER_TEMPLATE), _unit(ServiceRow.DOCS_AUDIT))

    assert (
        infra["spec"]["template"]["metadata"]["labels"]["roadmap.devops-cli/egress"],
        "roadmap.devops-cli/egress" in other["spec"]["template"]["metadata"]["labels"],
    ) == ("infra-ssh", False)


def test_the_labels_of_the_infra_pod_match_the_ssh_egress_policy() -> None:
    """The labels of the pod of an infra-plan Job match the `podSelector` of NetworkPolicy
    `runner-infra-ssh-egress`, which admits TCP 22 to the nodes (#9286)."""
    import yaml

    from tests.support.paths import REPO_ROOT

    policies = yaml.safe_load_all(
        (REPO_ROOT / "k8s" / "devops" / "networkpolicy-infra.yaml").read_text(encoding="utf-8")
    )
    policy = next(
        each for each in policies if each["metadata"]["name"] == "runner-infra-ssh-egress"
    )
    labels = _infra_job(ServiceRow.INFRA_PLAN)["spec"]["template"]["metadata"]["labels"]

    assert policy["spec"]["podSelector"]["matchLabels"] == {
        "roadmap.devops-cli/egress": "infra-ssh"
    }
    assert all(
        labels[key] == value for key, value in policy["spec"]["podSelector"]["matchLabels"].items()
    )
    assert policy["spec"]["egress"] == [
        {
            "to": [{"ipBlock": {"cidr": "192.168.1.0/24"}}],
            "ports": [{"protocol": "TCP", "port": 22}],
        }
    ]


# ── Implement Argo Workflow (#3105) ──────────────────────────────────────────


def test_implement_workflow_builds_minimal_spec_with_required_labels() -> None:
    """`implement_workflow` emits a Workflow whose `spec` holds only `workflowTemplateRef`
    (`roadmap-implement`) and `arguments`, and carries the ADR 0022 labels (#3105)."""
    name = runner_job_name(REPO, 42)
    wf = implement_workflow(REPO, 42, name, branch=BRANCH, worktree="/clone", now=DEADLINE)

    assert wf["apiVersion"] == "argoproj.io/v1alpha1"
    assert wf["kind"] == "Workflow"
    assert set(wf["spec"]) == {"workflowTemplateRef", "arguments"}
    assert wf["spec"]["workflowTemplateRef"] == {"name": IMPLEMENT_WORKFLOW_TEMPLATE}
    params = {p["name"]: p["value"] for p in wf["spec"]["arguments"]["parameters"]}
    assert params == implement_workflow_arguments(REPO, 42, branch=BRANCH, worktree="/clone")
    assert params["lock"] == "example.project"
    labels = wf["metadata"]["labels"]
    assert labels["app.kubernetes.io/component"] == "roadmap-implement"
    assert labels["roadmap.devops-cli/owner"] == "example"
    assert labels["roadmap.devops-cli/repo"] == "project"
    assert labels["roadmap.devops-cli/item"] == "42"
    assert wf["metadata"]["annotations"]["roadmap.devops-cli/progress-at"] == str(
        int(DEADLINE.timestamp())
    )


def test_the_implement_agent_starts_under_a_subreaper() -> None:
    """PID 1 of an Argo step is `argoexec emissary`, which collects one ended process each second.
    Each commit of a test run leaves one orphan of git, so the agent needs a parent that collects
    them all: the pod reached its process limit without it."""
    import yaml

    from tests.support.paths import REPO_ROOT

    path = REPO_ROOT / "k8s" / "devops" / "workflowtemplate-roadmap-implement.yaml"
    templates = yaml.safe_load(path.read_text(encoding="utf-8"))["spec"]["templates"]
    agent = next(template for template in templates if template["name"] == "agent")

    assert agent["container"]["command"] == ["tini", "-s", "--", "devops"]


def test_workflowtemplate_roadmap_implement_manifest_contract() -> None:
    """`workflowtemplate-roadmap-implement.yaml` splits prepare, agent and publish into three
    ordered step pods sharing one PVC with OnWorkflowCompletion GC, strict secret split, exit-75
    retries and item mutex (#3105)."""
    import yaml

    from tests.support.paths import REPO_ROOT

    doc = yaml.safe_load(
        (REPO_ROOT / "k8s" / "devops" / "workflowtemplate-roadmap-implement.yaml").read_text(
            encoding="utf-8"
        )
    )
    spec = doc["spec"]
    assert doc["metadata"]["name"] == IMPLEMENT_WORKFLOW_TEMPLATE
    assert spec["automountServiceAccountToken"] is False
    assert spec["serviceAccountName"] == "devops-cli"
    assert spec["executor"]["serviceAccountName"] == "argo-executor"
    assert spec["podPriorityClassName"] == "batch"
    assert spec["volumeClaimGC"] == {"strategy": "OnWorkflowCompletion"}
    assert [vct["metadata"]["name"] for vct in spec["volumeClaimTemplates"]] == ["run"]
    config_vol = next(v for v in spec["volumes"] if v["name"] == "config")
    config_maps = [s["configMap"]["name"] for s in config_vol["projected"]["sources"]]
    assert config_maps == ["devops-cli-config", "devops-cli-config-overrides"]
    assert spec["synchronization"]["mutexes"] == [
        {
            "name": "item-{{workflow.parameters.lock}}-shard-{{=asInt(workflow.parameters.item) % 16}}"
        }
    ]
    templates = {t["name"]: t for t in spec["templates"]}
    step_order = [[s["name"] for s in group] for group in templates["implement"]["steps"]]
    assert step_order == [["prepare"], ["agent"], ["publish"]]

    for step in ("prepare", "agent", "publish"):
        tmpl = templates[step]
        assert tmpl["retryStrategy"]["limit"] == "3"
        assert tmpl["retryStrategy"]["expression"] == "asInt(lastRetry.exitCode) == 75"
        container = tmpl["container"]
        assert "--phase" in container["args"]
        assert container["args"][container["args"].index("--phase") + 1] == step

    def _secrets(step: str) -> set[tuple[str, str]]:
        return {
            (e["valueFrom"]["secretKeyRef"]["name"], e["valueFrom"]["secretKeyRef"]["key"])
            for e in templates[step]["container"].get("env", [])
            if "valueFrom" in e and "secretKeyRef" in e["valueFrom"]
        }

    sidecar = next(c for c in templates["agent"]["initContainers"] if c["name"] == "gateway-proxy")
    assert sidecar["restartPolicy"] == "Always"
    assert {
        (e["valueFrom"]["secretKeyRef"]["name"], e["valueFrom"]["secretKeyRef"]["key"])
        for e in sidecar.get("env", [])
        if "valueFrom" in e and "secretKeyRef" in e["valueFrom"]
    } == {("devops-jobs-llm-key", "api-key")}
    # The agent container holds no model key: it calls the sidecar `gateway-proxy` (#10353).
    assert _secrets("agent") == set()
    agent_env = {e["name"]: e for e in templates["agent"]["container"].get("env", [])}
    assert agent_env["DEVOPS_CLI_AI_GATEWAY_URL"]["value"] == "http://127.0.0.1:4100/v1"
    assert ("devops-jobs-llm-key", "api-key") not in _secrets("prepare")
    assert ("devops-jobs-llm-key", "api-key") not in _secrets("publish")
    agent_mounts = {m["mountPath"] for m in templates["agent"]["container"]["volumeMounts"]}
    assert "/run/roadmap/state" not in agent_mounts
    assert "/run/roadmap" in agent_mounts
    for mount in templates["publish"]["container"]["volumeMounts"]:
        if mount["name"] == "run":
            assert mount.get("readOnly") is True

    agent_resources = templates["agent"]["container"]["resources"]
    assert agent_resources["requests"]["memory"] == "9Gi"
    assert agent_resources["limits"]["memory"] == "9Gi"

    stage_doc = yaml.safe_load(
        (REPO_ROOT / "k8s" / "devops" / "workflowtemplate-stage.yaml").read_text(encoding="utf-8")
    )
    stage_set = stage_doc["spec"]["templates"][0]["containerSet"]
    stage_agent = next(c for c in stage_set["containers"] if c["name"] == "agent")
    assert stage_agent["resources"]["requests"]["memory"] == "12Gi"
    assert stage_agent["resources"]["limits"]["memory"] == "12Gi"


def _pod_requests(template: dict[str, Any]) -> tuple[Decimal, Decimal]:
    """The CPU and the memory that the containers of one step pod request together, with the
    native sidecars, which run beside the container of the template, and the containers of Argo
    that the `podSpecPatch` of the template gives a request."""
    patch = yaml.safe_load(template.get("podSpecPatch", "{}"))
    running = [
        template["container"],
        *(c for c in template.get("initContainers", []) if c.get("restartPolicy") == "Always"),
        *patch.get("containers", []),
    ]
    requests = [container["resources"]["requests"] for container in running]
    return (
        sum((parse_quantity(r["cpu"]) for r in requests), Decimal(0)),
        sum((parse_quantity(r["memory"]) for r in requests), Decimal(0)),
    )


# `overhead.podFixed.memory` of RuntimeClass `gvisor`, which the scheduler adds to the pod of `agent`.
_GVISOR_OVERHEAD = parse_quantity("16Mi")


def test_the_prepare_pod_of_an_implement_workflow_asks_for_the_room_of_the_agent_pod() -> None:
    """The volume `run` ties each later pod to the node of `prepare`, so a node with too little
    room for `agent` and the overhead of its RuntimeClass must not get `prepare` (#11509,
    #11325)."""
    document = next(
        doc
        for doc in _devops_documents()
        if doc["kind"] == "WorkflowTemplate"
        and doc["metadata"]["name"] == IMPLEMENT_WORKFLOW_TEMPLATE
    )
    templates = {template["name"]: template for template in document["spec"]["templates"]}
    cpu, memory = _pod_requests(templates["agent"])
    assert _pod_requests(templates["prepare"]) == (cpu, memory + _GVISOR_OVERHEAD)
    prepare = templates["prepare"]["container"]["resources"]
    assert prepare["limits"] == prepare["requests"]


def test_the_agent_of_an_implement_workflow_has_the_size_of_the_default_runner() -> None:
    """The WorkflowTemplate and the CronJob template hold one size for one measurement (#11509)."""
    workflow = next(
        doc
        for doc in _devops_documents()
        if doc["kind"] == "WorkflowTemplate"
        and doc["metadata"]["name"] == IMPLEMENT_WORKFLOW_TEMPLATE
    )
    step = next(t for t in workflow["spec"]["templates"] if t["name"] == "agent")
    cronjob = yaml.safe_load(CRONJOB_RUNNER_PATH.read_text(encoding="utf-8"))
    pod = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    runner = next(c for c in pod["initContainers"] if c["name"] == "agent")
    sizes = [
        {side: {key: resources[side][key] for key in ("cpu", "memory")} for side in resources}
        for resources in (step["container"]["resources"], runner["resources"])
    ]
    assert sizes[0] == sizes[1]


def _devops_documents() -> list[dict[str, Any]]:
    """Each committed document of `k8s/devops` that is no Helm values file."""
    return [
        doc
        for path in sorted((REPO_ROOT / "k8s" / "devops").glob("*.yaml"))
        for doc in yaml.safe_load_all(path.read_text(encoding="utf-8"))
        if isinstance(doc, dict) and "kind" in doc
    ]


def test_the_implement_and_the_stage_workflows_queue_in_lanes_of_two_and_one() -> None:
    """Argo queues the next unit of a full lane before it makes a pod, so the unit does not wait as
    an unschedulable pod (#11248). Two repositories each run an implement Workflow (#11536)."""
    documents = _devops_documents()
    limits = next(
        doc["data"]
        for doc in documents
        if doc["kind"] == "ConfigMap" and doc["metadata"]["name"] == "roadmap-limits"
    )
    lanes = {
        doc["metadata"]["name"]: [
            semaphore["configMapKeyRef"]["key"]
            for semaphore in doc["spec"].get("synchronization", {}).get("semaphores", [])
        ]
        for doc in documents
        if doc["kind"] == "WorkflowTemplate"
    }

    assert (lanes["roadmap-implement"], limits["implement"]) == (["implement"], "2")
    assert (lanes["roadmap-stage"], limits["agent"]) == (["agent"], "1")
    # Argo blocks each Workflow that wants one key of a Workflow that waits for two keys.
    assert {name for name, keys in lanes.items() if len(keys) > 1} == set()
    assert {key for keys in lanes.values() for key in keys} == set(limits)


def test_the_workflow_policy_names_each_annotation_that_the_deadline_code_writes() -> None:
    """The policy names the annotations in both directions of its rule and in its message. A name
    that the code writes and the policy does not hold refuses the whole patch (#11248)."""
    written = {
        value
        for name, value in vars(constants).items()
        if name.startswith("CONST_ROADMAP_IMPLEMENT_ANNOTATION_")
    }
    policy = next(
        doc
        for doc in yaml.safe_load_all(
            (
                REPO_ROOT / "k8s" / "devops" / "roadmap-service" / "admissionpolicy-workflows.yaml"
            ).read_text(encoding="utf-8")
        )
        if doc["kind"] == "ValidatingAdmissionPolicy"
    )
    (rule,) = [v for v in policy["spec"]["validations"] if "annotations" in v["message"]]
    lists = re.findall(r"k in \[([^\]]*)\]", rule["expression"])

    assert [set(re.findall(r'"([^"]+)"', names)) for names in lists] == [written, written]
    assert set(re.findall(r"roadmap\.devops-cli/[a-z]+(?:-[a-z]+)*", rule["message"])) == written


def test_admissionpolicy_workflows_cel_admits_valid_create_and_update_and_denies_mutations() -> (
    None
):
    """ValidatingAdmissionPolicy `roadmap-service-workflows` admits CREATE of `roadmap-implement`
    and UPDATE of deadline/shutdown/progress annotations while rejecting template or argument
    tampering (#3105)."""
    import copy

    import celpy
    import yaml
    from celpy.adapter import json_to_cel

    from tests.support.paths import REPO_ROOT

    docs = list(
        yaml.safe_load_all(
            (
                REPO_ROOT / "k8s" / "devops" / "roadmap-service" / "admissionpolicy-workflows.yaml"
            ).read_text(encoding="utf-8")
        )
    )
    policy = next(d for d in docs if d["kind"] == "ValidatingAdmissionPolicy")
    env = celpy.Environment()
    programs = [env.program(env.compile(v["expression"])) for v in policy["spec"]["validations"]]

    def _evaluate(
        operation: str, obj: dict[str, Any], old_obj: dict[str, Any] | None = None
    ) -> bool:
        activation = {
            "request": json_to_cel({"operation": operation}),
            "object": json_to_cel(obj),
            "oldObject": json_to_cel(old_obj or {}),
        }
        return all(bool(prog.evaluate(activation)) for prog in programs)

    wf = implement_workflow(
        REPO,
        42,
        "devops-cli-implement-project-42-abc123",
        branch=BRANCH,
        worktree="/clone",
        now=DEADLINE,
    )
    assert _evaluate("CREATE", wf) is True

    bad_create = copy.deepcopy(wf)
    bad_create["spec"]["podSpecPatch"] = "{}"
    assert _evaluate("CREATE", bad_create) is False

    deadline_update = copy.deepcopy(wf)
    deadline_update["spec"]["activeDeadlineSeconds"] = 14400
    deadline_update["metadata"]["annotations"]["roadmap.devops-cli/progress"] = "abc"
    deadline_update["metadata"]["annotations"]["roadmap.devops-cli/progress-at"] = "1700000100"
    assert _evaluate("UPDATE", deadline_update, wf) is True

    terminate_update = copy.deepcopy(wf)
    terminate_update["spec"]["shutdown"] = "Terminate"
    terminate_update["metadata"]["annotations"]["roadmap.devops-cli/stalled"] = "true"
    assert _evaluate("UPDATE", terminate_update, wf) is True

    unschedulable_update = copy.deepcopy(terminate_update)
    unschedulable_update["metadata"]["annotations"]["roadmap.devops-cli/unschedulable"] = "true"
    assert _evaluate("UPDATE", unschedulable_update, wf) is True

    over_deadline = copy.deepcopy(wf)
    over_deadline["spec"]["activeDeadlineSeconds"] = 14401
    assert _evaluate("UPDATE", over_deadline, wf) is False

    bad_shutdown = copy.deepcopy(wf)
    bad_shutdown["spec"]["shutdown"] = "Stop"
    assert _evaluate("UPDATE", bad_shutdown, wf) is False

    tampered_args = copy.deepcopy(wf)
    tampered_args["spec"]["arguments"]["parameters"][0]["value"] = "evil/repo"
    assert _evaluate("UPDATE", tampered_args, wf) is False

    tampered_annotation = copy.deepcopy(wf)
    tampered_annotation["metadata"]["annotations"]["roadmap.devops-cli/branch"] = "evil"
    assert _evaluate("UPDATE", tampered_annotation, wf) is False


CRONJOB_RUNNER_PATH = REPO_ROOT / "k8s" / "devops" / "runner-sizes" / "base" / "cronjob-runner.yaml"
PRIVATE_RULES_PATH_VARIABLE = "DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH"
PRIVATE_RULES_PATH = "/config/brain-private-rules.toml"


def _real_cronjob(path: Any) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _config_sources(job: dict[str, Any]) -> list[dict[str, Any]]:
    pod_spec = job["spec"]["template"]["spec"]
    volume = next(v for v in pod_spec["volumes"] if v["name"] == "config")
    return list(volume["projected"]["sources"])


def _source_names(job: dict[str, Any]) -> list[str]:
    return [source["configMap"]["name"] for source in _config_sources(job)]


def test_a_runner_job_with_brain_private_rules_path_projects_the_brain_private_rules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With `roadmap.brain.private_rules_path` set, `runner_job` adds ConfigMap
    `brain-private-rules` as the third source of volume `config`, each container still mounts
    `config` read-only at `/config`, and the admission policy admits the Job (#10892)."""
    monkeypatch.setenv(PRIVATE_RULES_PATH_VARIABLE, PRIVATE_RULES_PATH)
    job = runner_job(_real_cronjob(CRONJOB_RUNNER_PATH), _unit(ServiceRow.IMPLEMENT))

    assert _config_sources(job)[2] == {"configMap": {"name": BRAIN_PRIVATE_RULES_CONFIGMAP}}
    assert _source_names(job) == [
        "devops-cli-config",
        "devops-cli-config-overrides",
        BRAIN_PRIVATE_RULES_CONFIGMAP,
    ]
    assert {
        name: [
            (mount["mountPath"], mount.get("readOnly"))
            for mount in container["volumeMounts"]
            if mount["name"] == "config"
        ]
        for name, container in _containers(job).items()
    } == {
        "prepare": [("/config", True)],
        "agent": [("/config", True)],
        "publish": [("/config", True)],
    }
    assert evaluate_policy(job) == []


def test_a_runner_job_with_no_brain_private_rules_path_keeps_two_config_sources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With `roadmap.brain.private_rules_path` unset, a runner Job keeps the two sources of volume
    `config` (#10892)."""
    monkeypatch.delenv(PRIVATE_RULES_PATH_VARIABLE, raising=False)
    job = runner_job(_real_cronjob(CRONJOB_RUNNER_PATH), _unit(ServiceRow.IMPLEMENT))

    assert _source_names(job) == ["devops-cli-config", "devops-cli-config-overrides"]


@pytest.mark.parametrize(
    "volume",
    [None, {"name": "config", "emptyDir": {}}],
    ids=["no-volume", "not-projected"],
)
def test_a_runner_job_with_brain_private_rules_path_and_no_projected_config_volume_raises(
    monkeypatch: pytest.MonkeyPatch, volume: dict[str, Any] | None
) -> None:
    """With `roadmap.brain.private_rules_path` set, `build_job` raises ClusterJobError when the
    runner template has no projected volume `config`, so a template change cannot drop the
    private rules in silence (#10892)."""
    monkeypatch.setenv(PRIVATE_RULES_PATH_VARIABLE, PRIVATE_RULES_PATH)
    cronjob = phase_cronjob_template(RUNNER_TEMPLATE)
    if volume is not None:
        pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        pod_spec["volumes"] = [volume]

    with pytest.raises(ClusterJobError, match="projected volume config"):
        runner_job(cronjob, _unit(ServiceRow.IMPLEMENT))
