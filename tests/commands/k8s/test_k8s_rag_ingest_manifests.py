"""deploy-stack tests for the RAG ingest Argo workflows (#1653)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from typer.testing import CliRunner

from devops_cli.commands.k8s import app
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

runner = CliRunner()

# The GitHub App the Service acts as, in config.yaml (ADR 0059).
_GITHUB_APP = "  github_app:\n    app_id: 1001\n    installation_ids:\n      owner: 42\n    slug: devops-roadmap\n"

# `deploy-stack` renders ConfigMap `devops-cli-config` from the file `configmap.yaml` of the product
# base, so the fixture gives that file the template that the render reads.
_CONFIGMAP_TEMPLATE = (
    "apiVersion: v1\n"
    "kind: ConfigMap\n"
    "metadata:\n"
    "  name: devops-cli-config\n"
    "  namespace: devops\n"
    "data:\n"
    "  devops-cli.yaml: |\n"
    "    service: {}\n"
)


def _product_base(folder: Path) -> Path:
    """Write at `folder` a fixture product base whose kustomization names a ConfigMap, the
    WorkflowTemplate and the CronWorkflow of the RAG ingest, and return it."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "configmap.yaml").write_text(_CONFIGMAP_TEMPLATE, encoding="utf-8")
    for name, kind in (
        ("workflowtemplate-rag-ingest.yaml", "WorkflowTemplate"),
        ("cronworkflow-rag-ingest.yaml", "CronWorkflow"),
    ):
        document = {
            "apiVersion": "v1",
            "kind": kind,
            "metadata": {"name": Path(name).stem, "namespace": "devops"},
        }
        (folder / name).write_text(yaml.safe_dump(document), encoding="utf-8")
    kustomization = {
        "resources": [
            "configmap.yaml",
            "workflowtemplate-rag-ingest.yaml",
            "cronworkflow-rag-ingest.yaml",
        ]
    }
    (folder / "kustomization.yaml").write_text(yaml.safe_dump(kustomization), encoding="utf-8")
    return folder


def _kustomize(call: ProcessCall) -> ProcessAnswer:
    """Answer `kubectl kustomize <folder>` with the objects of the files that the kustomization of
    the folder names, in the order of its `resources`."""
    folder = Path(call.argv[-1])
    document = yaml.safe_load((folder / "kustomization.yaml").read_text(encoding="utf-8")) or {}
    files = [folder / name for name in document.get("resources") or []]
    return ProcessAnswer(stdout="---\n".join(path.read_text(encoding="utf-8") for path in files))


def test_deploy_stack_all_lists_the_ingest_workflow_template_and_cronworkflow_after_the_helm_step(
    isolate_devops_cli_config: Path,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
) -> None:
    """`devops k8s deploy-stack --stack all` applies the WorkflowTemplate and the CronWorkflow of
    the product base after the Helm step, because a chart provides their kinds (#8452)."""
    from devops_cli.config.settings import reset_settings_cache

    with isolate_devops_cli_config.open("a", encoding="utf-8") as config:
        config.write("service:\n  repos:\n    - owner/repo\n" + _GITHUB_APP)
    reset_settings_cache()
    product = _product_base(tmp_path / "product")
    process_fake.answer(("kubectl", "kustomize"), _kustomize)
    argv = [
        "deploy-stack",
        "--stack",
        "all",
        "--dry-run",
        "--k8s-dir",
        str(env_tree),
        "--product-dir",
        str(product),
    ]

    res = runner.invoke(app, argv)
    details: dict[str, Any] = json.loads(res.output[res.output.index("{") :])["details"]

    assert res.exit_code == 0, f"Output: {res.output}\nException: {res.exception}"
    assert details["product_base"] == {
        "before_helm": ["ConfigMap devops/devops-cli-config"],
        "after_helm": [
            "WorkflowTemplate devops/workflowtemplate-rag-ingest",
            "CronWorkflow devops/cronworkflow-rag-ingest",
        ],
    }
