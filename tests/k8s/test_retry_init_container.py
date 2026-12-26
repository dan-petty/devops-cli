"""A retry expression sees an init container that exits 75 (#10603).

Argo records no `exitCode` for an init container: the node message reads
`prepare: Error (exit code 75)`. A template whose `prepare` init container can exit 75 reads
`lastRetry.message` as well, or the pod never runs again.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

MANIFESTS = Path(__file__).resolve().parents[2] / "k8s" / "devops"
RETRYING_INIT_TEMPLATES = ("roadmap-alternatives", "roadmap-refine", "roadmap-resolve")


@pytest.mark.parametrize("name", RETRYING_INIT_TEMPLATES)
def test_a_prepare_init_container_that_exits_75_is_retried(name: str) -> None:
    spec = yaml.safe_load((MANIFESTS / f"workflowtemplate-{name}.yaml").read_text())["spec"]
    template = next(t for t in spec["templates"] if "initContainers" in t)
    assert "prepare" in [c["name"] for c in template["initContainers"]]
    expression = template["retryStrategy"]["expression"]
    assert "lastRetry.exitCode" in expression
    assert "lastRetry.message" in expression
    assert "exit code 75" in expression
