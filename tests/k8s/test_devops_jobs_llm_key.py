"""Tests verifying devops-cli workloads read ESO-minted virtual keys instead of the master key (#7075)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from devops_cli.k8s.cluster_secrets import CLUSTER_SECRETS

REPO_ROOT = Path(__file__).resolve().parents[2]
DEVOPS_K8S = REPO_ROOT / "k8s" / "devops"

JOB_MANIFESTS_USING_JOBS_LLM_KEY = (
    "cronjob.yaml",
    "cronjob-research-sweep.yaml",
    "runner-sizes/base/cronjob-runner.yaml",
    "mcp-server/deployment.yaml",
    "workflowtemplate-grade-check.yaml",
    "workflowtemplate-infra-drift.yaml",
    "workflowtemplate-project-review.yaml",
    "workflowtemplate-rag-ingest.yaml",
    "workflowtemplate-roadmap-alternatives.yaml",
    "workflowtemplate-roadmap-brain.yaml",
    "workflowtemplate-roadmap-docs.yaml",
    "workflowtemplate-roadmap-implement.yaml",
    "workflowtemplate-roadmap-resolve.yaml",
    "workflowtemplate-roadmap-split.yaml",
    "workflowtemplate-roadmap-usage-errors.yaml",
    "workflowtemplate-stage.yaml",
)


def _containers_of(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect every container and initContainer across Deployment, CronJob, and WorkflowTemplate,
    the containers of a `containerSet` template included."""
    kind = doc.get("kind")
    if kind == "CronJob":
        pod_spec = doc["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        return list(pod_spec.get("initContainers", [])) + list(pod_spec.get("containers", []))
    if kind == "Deployment":
        pod_spec = doc["spec"]["template"]["spec"]
        return list(pod_spec.get("initContainers", [])) + list(pod_spec.get("containers", []))
    if kind == "WorkflowTemplate":
        found: list[dict[str, Any]] = []
        for template in doc["spec"].get("templates", []):
            container = template.get("container")
            if isinstance(container, dict):
                found.append(container)
            found.extend(c for c in template.get("initContainers", []) if isinstance(c, dict))
            found.extend(template.get("containerSet", {}).get("containers", []))
        return found
    return []


def test_devops_cli_secret_does_not_carry_gateway_master_key() -> None:
    """Secret devops/devops-cli SHALL NOT hold DEVOPS_CLI_AI_API_KEY or adopt master-key (#7075)."""
    row = next(secret for secret in CLUSTER_SECRETS if secret.ref == "devops/devops-cli")
    entry_keys = [entry.key for entry in row.entries]
    assert "DEVOPS_CLI_AI_API_KEY" not in entry_keys


def test_devops_workloads_read_ai_key_from_devops_jobs_llm_key() -> None:
    """Every devops Job, CronJob, WorkflowTemplate, and MCP server SHALL read DEVOPS_CLI_AI_API_KEY
    from the ESO-minted Secret devops-jobs-llm-key (key api-key), never from devops-cli (#7075)."""
    for rel in JOB_MANIFESTS_USING_JOBS_LLM_KEY:
        doc = yaml.safe_load((DEVOPS_K8S / rel).read_text(encoding="utf-8"))
        ai_refs = []
        for container in _containers_of(doc):
            for env in container.get("env", []):
                if env.get("name") == "DEVOPS_CLI_AI_API_KEY":
                    ai_refs.append(env.get("valueFrom", {}).get("secretKeyRef"))
        assert ai_refs, f"{rel} has no explicit DEVOPS_CLI_AI_API_KEY secretKeyRef"
        assert all(ref == {"name": "devops-jobs-llm-key", "key": "api-key"} for ref in ai_refs), (
            f"{rel} has unexpected DEVOPS_CLI_AI_API_KEY ref: {ai_refs}"
        )


def test_admission_policy_pins_agent_ai_key_to_devops_jobs_llm_key() -> None:
    """ValidatingAdmissionPolicy roadmap-service-jobs SHALL pin DEVOPS_CLI_AI_API_KEY to
    devops-jobs-llm-key (key api-key) rather than Secret devops-cli (#7075)."""
    docs = list(
        yaml.safe_load_all(
            (DEVOPS_K8S / "roadmap-service" / "admissionpolicy.yaml").read_text(encoding="utf-8")
        )
    )
    policy = next(
        d for d in docs if d and d.get("metadata", {}).get("name") == "roadmap-service-jobs"
    )
    expressions = "\n".join(v["expression"] for v in policy["spec"]["validations"])
    assert 'e.valueFrom.secretKeyRef.name == "devops-jobs-llm-key"' in expressions
    assert 'e.valueFrom.secretKeyRef.key == "api-key"' in expressions
    assert '"DEVOPS_CLI_AI_API_KEY"' in expressions


def test_admission_policy_refuses_github_credential_or_envfrom_on_roadmap_workflowtemplate_agent() -> (
    None
):
    """ValidatingAdmissionPolicy `roadmap-service-jobs` admits valid `roadmap-*` WorkflowTemplates
    (`workflowtemplate-roadmap-alternatives.yaml`, `workflowtemplate-stage.yaml`) and refuses any
    `roadmap-*` WorkflowTemplate whose `agent` container reads a GitHub credential or uses
    `envFrom` (#5506)."""
    import copy

    import celpy
    from celpy.adapter import json_to_cel

    docs = list(
        yaml.safe_load_all(
            (DEVOPS_K8S / "roadmap-service" / "admissionpolicy.yaml").read_text(encoding="utf-8")
        )
    )
    policy = next(
        d for d in docs if d and d.get("metadata", {}).get("name") == "roadmap-service-jobs"
    )
    env = celpy.Environment()
    rule = next(
        v["expression"]
        for v in policy["spec"]["validations"]
        if 'object.kind != "WorkflowTemplate"' in v["expression"]
    )
    program = env.program(env.compile(rule))

    def _admits(doc: dict[str, Any]) -> bool:
        return bool(program.evaluate({"object": json_to_cel(doc)}))

    for rel in ("workflowtemplate-roadmap-alternatives.yaml", "workflowtemplate-stage.yaml"):
        template_doc = yaml.safe_load((DEVOPS_K8S / rel).read_text(encoding="utf-8"))
        assert _admits(template_doc) is True, rel

    bad_secret = yaml.safe_load(
        (DEVOPS_K8S / "workflowtemplate-roadmap-alternatives.yaml").read_text(encoding="utf-8")
    )
    agent = next(
        c for c in bad_secret["spec"]["templates"][0]["initContainers"] if c["name"] == "agent"
    )
    bad_envfrom = copy.deepcopy(bad_secret)
    agent["env"].append(
        {
            "name": "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
            "valueFrom": {
                "secretKeyRef": {
                    "name": "devops-cli",
                    "key": "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
                }
            },
        }
    )
    assert _admits(bad_secret) is False

    bad_agent = next(
        c for c in bad_envfrom["spec"]["templates"][0]["initContainers"] if c["name"] == "agent"
    )
    bad_agent["envFrom"] = [{"secretRef": {"name": "devops-cli"}}]
    assert _admits(bad_envfrom) is False

    stage = yaml.safe_load((DEVOPS_K8S / "workflowtemplate-stage.yaml").read_text(encoding="utf-8"))
    for change in (
        {"env": [_APP_KEY_ENV]},
        {"envFrom": [{"secretRef": {"name": "devops-cli"}}]},
    ):
        refused = copy.deepcopy(stage)
        _set_agent(refused).update(change)
        assert _admits(refused) is False, change


def test_admission_policy_refuses_a_container_set_agent_that_can_replace_the_state_folder() -> None:
    """`agent` writes the run folder that holds the mount point of the state folder. In a
    `containerSet` the container of `publish` mounts the state volume while `agent` still runs, so
    `agent` could rename that folder and write its own state file (ADR 0061). Its own read-only
    mount there makes the rename fail, and `roadmap-service-jobs` refuses a template without it.
    Argo appends the `volumeMounts` of the `containerSet` to each container, so the policy refuses
    the state volume there too (#10284)."""
    import copy

    import celpy
    from celpy.adapter import json_to_cel

    docs = yaml.safe_load_all(
        (DEVOPS_K8S / "roadmap-service" / "admissionpolicy.yaml").read_text(encoding="utf-8")
    )
    policy = next(
        d for d in docs if d and d.get("metadata", {}).get("name") == "roadmap-service-jobs"
    )
    rule = next(
        v["expression"]
        for v in policy["spec"]["validations"]
        if "/run/roadmap/state" in v["expression"]
        and 'object.kind != "WorkflowTemplate"' in v["expression"]
    )
    env = celpy.Environment()
    program = env.program(env.compile(rule))
    stage = yaml.safe_load((DEVOPS_K8S / "workflowtemplate-stage.yaml").read_text(encoding="utf-8"))

    def _admits(doc: dict[str, Any]) -> bool:
        return bool(program.evaluate({"object": json_to_cel(doc)}))

    def _state_mount(doc: dict[str, Any]) -> dict[str, Any]:
        mounts = _set_agent(doc)["volumeMounts"]
        return next(m for m in mounts if m["mountPath"] == "/run/roadmap/state")

    missing, writable, shared, set_wide = (copy.deepcopy(stage) for _ in range(4))
    _set_agent(missing)["volumeMounts"].remove(_state_mount(missing))
    _state_mount(writable)["readOnly"] = False
    _state_mount(shared)["name"] = "state"
    set_wide["spec"]["templates"][0]["containerSet"]["volumeMounts"] = [
        {"name": "state", "mountPath": "/run/state"}
    ]

    assert [_admits(doc) for doc in (stage, missing, writable, shared, set_wide)] == [
        True,
        False,
        False,
        False,
        False,
    ]


def _set_agent(template_doc: dict[str, Any]) -> dict[str, Any]:
    """The `agent` container of the `containerSet` of WorkflowTemplate `roadmap-stage`."""
    containers = template_doc["spec"]["templates"][0]["containerSet"]["containers"]
    return next(c for c in containers if c["name"] == "agent")


def _agent_container(doc: dict[str, Any]) -> dict[str, Any]:
    """The `agent` container of a WorkflowTemplate: the container of the template `agent`, or the
    container `agent` of a `containerSet`."""
    for template in doc["spec"]["templates"]:
        if template.get("name") == "agent" and isinstance(template.get("container"), dict):
            return template["container"]
        for container in template.get("containerSet", {}).get("containers", []):
            if container.get("name") == "agent":
                return container
    raise AssertionError("the WorkflowTemplate has no agent container")


def _gateway_proxy_sidecar(doc: dict[str, Any]) -> dict[str, Any]:
    """The init container `gateway-proxy` of a WorkflowTemplate."""
    return next(
        container
        for template in doc["spec"]["templates"]
        for container in template.get("initContainers", [])
        if container.get("name") == "gateway-proxy"
    )


_MODEL_KEY_ENV = {
    "name": "DEVOPS_CLI_AI_API_KEY",
    "valueFrom": {"secretKeyRef": {"name": "devops-jobs-llm-key", "key": "api-key"}},
}


def test_the_model_key_of_the_two_agent_pods_sits_in_the_gateway_proxy_sidecar() -> None:
    """The `agent` container of WorkflowTemplates `roadmap-implement` and `roadmap-stage` holds no
    model key (#10353): the sidecar `gateway-proxy`, an init container with the restart policy
    `Always`, holds it and the agent calls the gateway through it."""
    for rel in ("workflowtemplate-roadmap-implement.yaml", "workflowtemplate-stage.yaml"):
        doc = yaml.safe_load((DEVOPS_K8S / rel).read_text(encoding="utf-8"))
        sidecar = _gateway_proxy_sidecar(doc)
        assert sidecar["restartPolicy"] == "Always", rel
        refs = [
            e["valueFrom"]["secretKeyRef"]
            for e in sidecar.get("env", [])
            if e.get("name") == "DEVOPS_CLI_AI_API_KEY"
        ]
        assert refs == [{"name": "devops-jobs-llm-key", "key": "api-key"}], rel
        agent = _agent_container(doc)
        env = {e["name"]: e for e in agent.get("env", [])}
        assert "DEVOPS_CLI_AI_API_KEY" not in env, rel
        assert env["DEVOPS_CLI_AI_GATEWAY_URL"].get("value") == "http://127.0.0.1:4100/v1", rel


def test_admission_policy_permits_the_model_key_only_on_the_gateway_proxy_sidecar() -> None:
    """ValidatingAdmissionPolicy `roadmap-service-jobs` admits the model key in WorkflowTemplates
    `roadmap-implement` and `roadmap-stage` only on the `gateway-proxy` init container, from
    Secret `devops-jobs-llm-key` (key `api-key`), and refuses it on their `agent` container
    (#10353). The other roadmap-* templates keep the key on their own container."""
    import copy

    import celpy
    from celpy.adapter import json_to_cel

    docs = yaml.safe_load_all(
        (DEVOPS_K8S / "roadmap-service" / "admissionpolicy.yaml").read_text(encoding="utf-8")
    )
    policy = next(
        d for d in docs if d and d.get("metadata", {}).get("name") == "roadmap-service-jobs"
    )
    rule = next(
        v["expression"]
        for v in policy["spec"]["validations"]
        if "gateway-proxy" in v["expression"]
        and 'object.kind != "WorkflowTemplate"' in v["expression"]
    )
    env = celpy.Environment()
    program = env.program(env.compile(rule))

    def _admits(doc: dict[str, Any]) -> bool:
        return bool(program.evaluate({"object": json_to_cel(doc)}))

    implement = yaml.safe_load(
        (DEVOPS_K8S / "workflowtemplate-roadmap-implement.yaml").read_text(encoding="utf-8")
    )
    stage = yaml.safe_load((DEVOPS_K8S / "workflowtemplate-stage.yaml").read_text(encoding="utf-8"))
    alternatives = yaml.safe_load(
        (DEVOPS_K8S / "workflowtemplate-roadmap-alternatives.yaml").read_text(encoding="utf-8")
    )
    assert [_admits(doc) for doc in (implement, stage, alternatives)] == [True, True, True]

    on_agent = copy.deepcopy(stage)
    _set_agent(on_agent)["env"].append(copy.deepcopy(_MODEL_KEY_ENV))
    assert _admits(on_agent) is False

    in_container_set = copy.deepcopy(stage)
    in_container_set["spec"]["templates"][0]["containerSet"]["containers"].append(
        {"name": "gateway-proxy", "env": [copy.deepcopy(_MODEL_KEY_ENV)]}
    )
    assert _admits(in_container_set) is False

    other_secret = copy.deepcopy(stage)
    sidecar = _gateway_proxy_sidecar(other_secret)
    next(e for e in sidecar["env"] if e["name"] == "DEVOPS_CLI_AI_API_KEY")["valueFrom"][
        "secretKeyRef"
    ] = {"name": "devops-cli", "key": "api-key"}
    assert _admits(other_secret) is False


_APP_KEY_ENV = {
    "name": "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
    "valueFrom": {
        "secretKeyRef": {
            "name": "devops-cli",
            "key": "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
        }
    },
}


def test_the_scan_variable_is_refused_on_a_container_set_workflowtemplate() -> None:
    """`roadmap-service-jobs` refuses `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB` on each non-scan
    WorkflowTemplate, a `containerSet` one included (#8730, #10284)."""
    import copy

    import celpy
    from celpy.adapter import json_to_cel

    docs = yaml.safe_load_all(
        (DEVOPS_K8S / "roadmap-service" / "admissionpolicy.yaml").read_text(encoding="utf-8")
    )
    policy = next(
        d for d in docs if d and d.get("metadata", {}).get("name") == "roadmap-service-jobs"
    )
    rule = next(
        v["expression"]
        for v in policy["spec"]["validations"]
        if "DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB" in v["expression"]
        and 'object.kind == "WorkflowTemplate"' in v["expression"]
    )
    env = celpy.Environment()
    program = env.program(env.compile(rule))
    stage = yaml.safe_load((DEVOPS_K8S / "workflowtemplate-stage.yaml").read_text(encoding="utf-8"))
    refused = copy.deepcopy(stage)
    _set_agent(refused)["env"].append(
        {"name": "DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB", "value": "1"}
    )

    admitted = [
        bool(program.evaluate({"object": json_to_cel(doc), "variables": json_to_cel({})}))
        for doc in (stage, refused)
    ]

    assert admitted == [True, False]
