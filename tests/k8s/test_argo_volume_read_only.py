"""The init containers of a unit with a model phase mount the Argo volume read only (#11636).

Argo adds its volume `/var/run/argo` to each init container that a template declares, and then it
applies `podSpecPatch`. The phases need no write access to that volume.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
import yaml

MANIFESTS = Path(__file__).resolve().parents[2] / "k8s" / "devops"
TEMPLATES = sorted(path.name for path in MANIFESTS.glob("workflowtemplate-*.yaml"))
READ_ONLY = {"name": "var-run-argo", "mountPath": "/var/run/argo", "readOnly": True}
MODEL_KEY = "DEVOPS_CLI_AI_API_KEY"


def _load(name: str) -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load((MANIFESTS / name).read_text(encoding="utf-8"))
    return document


def _runs_a_model_phase(container: dict[str, Any]) -> bool:
    """Whether an init container is a phase that calls a model. A native sidecar, such as
    `gateway-proxy`, is no phase."""
    names = {env["name"] for env in container.get("env", [])}
    return MODEL_KEY in names and container.get("restartPolicy") != "Always"


def _patched_mounts(holder: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    patch = yaml.safe_load(holder.get("podSpecPatch", "{}"))
    return {c["name"]: c.get("volumeMounts", []) for c in patch.get("initContainers", [])}


def _phased(document: dict[str, Any]) -> list[dict[str, Any]]:
    """The templates of a WorkflowTemplate that run a model phase in an init container."""
    return [
        template
        for template in document["spec"]["templates"]
        if any(_runs_a_model_phase(c) for c in template.get("initContainers", []))
    ]


def _with_write_access(document: dict[str, Any]) -> list[str]:
    """The init containers beside a model phase that can write to the Argo volume."""
    found = []
    for template in _phased(document):
        mounts = _patched_mounts(document["spec"]) | _patched_mounts(template)
        found += [
            container["name"]
            for container in template["initContainers"]
            if READ_ONLY not in mounts.get(container["name"], [])
        ]
    return found


@pytest.mark.parametrize("name", TEMPLATES)
def test_an_init_container_beside_a_model_phase_has_the_argo_volume_read_only(name: str) -> None:
    assert _with_write_access(_load(name)) == []


def test_the_rule_reads_the_templates_with_a_model_phase_in_an_init_container() -> None:
    phased = {name for name in TEMPLATES if _phased(_load(name))}
    assert {
        "workflowtemplate-roadmap-alternatives.yaml",
        "workflowtemplate-roadmap-resolve.yaml",
    } <= phased
    assert "workflowtemplate-stage.yaml" not in phased


def test_the_rule_names_each_init_container_that_the_patch_leaves_out() -> None:
    document = _load("workflowtemplate-roadmap-alternatives.yaml")
    (template,) = document["spec"]["templates"]
    without = copy.deepcopy(document)
    del without["spec"]["templates"][0]["podSpecPatch"]
    writable = {**READ_ONLY, "readOnly": False}
    template["podSpecPatch"] = yaml.safe_dump(
        {
            "initContainers": [
                {"name": "prepare", "volumeMounts": [READ_ONLY]},
                {"name": "agent", "volumeMounts": [writable]},
            ]
        }
    )

    assert _with_write_access(without) == ["prepare", "agent"]
    assert _with_write_access(document) == ["agent"]
