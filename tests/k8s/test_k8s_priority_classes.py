"""PriorityClass manifests, workload classes, and admission policy rules (#5013)."""

from __future__ import annotations

from typing import Any

import yaml

from devops_cli.k8s.cluster_job import PLANNER_TEMPLATE, RUNNER_TEMPLATE, STAGE_TEMPLATE, build_job
from tests.support.paths import REPO_ROOT

K8S_DEVOPS = REPO_ROOT / "k8s" / "devops"


def _load_yaml(rel_path: str) -> dict[str, Any]:
    return yaml.safe_load((K8S_DEVOPS / rel_path).read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _load_yaml_docs(rel_path: str) -> list[dict[str, Any]]:
    return [
        doc
        for doc in yaml.safe_load_all((K8S_DEVOPS / rel_path).read_text(encoding="utf-8"))
        if doc is not None
    ]


def test_priority_classes_order_and_batch_preemption_policy() -> None:
    kustomization = _load_yaml("kustomization.yaml")
    assert "priorityclasses.yaml" in kustomization["resources"]

    docs = _load_yaml_docs("priorityclasses.yaml")
    by_name = {doc["metadata"]["name"]: doc for doc in docs}

    assert set(by_name) == {"platform", "service", "batch"}
    for name, doc in by_name.items():
        assert doc["apiVersion"] == "scheduling.k8s.io/v1"
        assert doc["kind"] == "PriorityClass"
        assert doc["globalDefault"] is False
        assert doc["metadata"]["annotations"]["argocd.argoproj.io/sync-wave"] == "-1", name

    assert (
        by_name["platform"]["value"] > by_name["service"]["value"] > 0 > by_name["batch"]["value"]
    )
    assert by_name["batch"]["preemptionPolicy"] == "Never"


def test_workloads_declare_expected_priority_classes_and_build_job_preserves_batch() -> None:
    for rel_path, template in (
        ("cronjob-runner.yaml", RUNNER_TEMPLATE),
        ("cronjob-stage.yaml", STAGE_TEMPLATE),
        ("roadmap-service/cronjob-planner-run.yaml", PLANNER_TEMPLATE),
    ):
        cronjob = _load_yaml(rel_path)
        pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        assert pod_spec["priorityClassName"] == "batch", rel_path

        job = build_job(
            cronjob,
            ["--version"],
            "test-job",
            template=template,
            env={"EXAMPLE": "1"},
        )
        assert job["spec"]["template"]["spec"]["priorityClassName"] == "batch"

    deployment = _load_yaml("roadmap-service/deployment.yaml")
    assert deployment["spec"]["template"]["spec"]["priorityClassName"] == "service"

    workflow = _load_yaml("workflowtemplate-rag-ingest.yaml")
    assert workflow["spec"]["podPriorityClassName"] == "batch"


def test_admission_policy_requires_batch_priority_class() -> None:
    docs = _load_yaml_docs("roadmap-service/admissionpolicy.yaml")
    policy = next(
        d
        for d in docs
        if d["kind"] == "ValidatingAdmissionPolicy"
        and d["metadata"]["name"] == "roadmap-service-jobs"
    )
    expressions = [rule["expression"] for rule in policy["spec"]["validations"]]
    assert not any(
        "!has(object.spec.template.spec.priorityClassName)" in expr for expr in expressions
    )
    assert any(
        'object.spec.template.spec.priorityClassName == "batch"' in expr
        and "has(object.spec.template.spec.priorityClassName)" in expr
        for expr in expressions
    )


def test_admission_policy_refuses_workflow_pod_label_and_templates_omit_it() -> None:
    """`roadmap-service-jobs` refuses `workflows.argoproj.io/workflow` on Job pod templates (#7412)."""
    docs = _load_yaml_docs("roadmap-service/admissionpolicy.yaml")
    policy = next(
        d
        for d in docs
        if d["kind"] == "ValidatingAdmissionPolicy"
        and d["metadata"]["name"] == "roadmap-service-jobs"
    )
    matching_rules = [
        rule
        for rule in policy["spec"]["validations"]
        if '!("workflows.argoproj.io/workflow" in object.spec.template.metadata.labels)'
        in rule["expression"]
    ]
    assert len(matching_rules) == 1
    assert "workflows.argoproj.io/workflow" in matching_rules[0]["message"]

    for rel_path in (
        "cronjob-runner.yaml",
        "cronjob-stage.yaml",
        "roadmap-service/cronjob-planner-run.yaml",
    ):
        cronjob = _load_yaml(rel_path)
        labels = (
            cronjob["spec"]["jobTemplate"]["spec"]["template"].get("metadata", {}).get("labels", {})
        )
        assert "workflows.argoproj.io/workflow" not in labels, rel_path
