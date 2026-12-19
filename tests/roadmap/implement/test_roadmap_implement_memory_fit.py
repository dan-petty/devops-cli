"""The memory request of the implement WorkflowTemplate and the check against the nodes (#10655)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from devops_cli.roadmap.implement.memory_fit import template_memory_request

GIB = 1024**3


def _container(memory: str) -> dict[str, Any]:
    return {"resources": {"requests": {"memory": memory}}}


def test_the_request_is_the_largest_pod_and_a_pod_is_its_containers_or_its_largest_init_container() -> (
    None
):
    template = {
        "spec": {
            "templates": [
                {"container": _container("1Gi")},
                {
                    "container": _container("2Gi"),
                    "sidecars": [_container("1Gi")],
                    "initContainers": [_container("2Gi")],
                },
                {"script": _container("4Gi"), "initContainers": [_container("6Gi")]},
            ]
        }
    }

    assert template_memory_request(template) == 6 * GIB


def test_the_request_of_the_shipped_template_is_read_from_its_file() -> None:
    from devops_cli.roadmap.implement.memory_fit import implement_template

    assert template_memory_request(implement_template()) >= GIB
    assert (
        Path(__file__)
        .resolve()
        .parents[3]
        .joinpath("k8s/devops/workflowtemplate-roadmap-implement.yaml")
        .is_file()
    )
