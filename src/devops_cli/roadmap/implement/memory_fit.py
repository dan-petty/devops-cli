"""Refuse an implement Workflow whose pod asks for more memory than any node holds (#10655).

The scheduler leaves a pod Pending to the deadline when its memory request is larger than the
allocatable memory of every node. The check reads the request from the WorkflowTemplate of the
implement unit, which ships in the package, and the allocatable memory from the nodes of the
cluster API. It holds no size in code. It does not model the pods that run on a node: the
scheduler places a pod by overcommit, and a node that is busy now can free its memory later.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from importlib import resources
from pathlib import Path
from typing import Any, Final

import yaml

from devops_cli.exceptions.k8s import ClusterJobRefusedError
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.lang import MESSAGES

_TEMPLATE_FILE: Final[str] = "workflowtemplate-roadmap-implement.yaml"
# The status that the refusal carries: the same class as a create that the policy refuses.
_REFUSED: Final[int] = 422


def _load(text: str) -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load(text)
    return loaded


def implement_template() -> dict[str, Any]:
    """The WorkflowTemplate `roadmap-implement`: the copy in the package data, else the file of the
    repository (a checkout)."""
    packaged = resources.files("devops_cli").joinpath("data", _TEMPLATE_FILE)
    if packaged.is_file():
        return _load(packaged.read_text(encoding="utf-8"))
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "k8s" / "devops" / _TEMPLATE_FILE
        if candidate.is_file():
            return _load(candidate.read_text(encoding="utf-8"))
    raise FileNotFoundError(_TEMPLATE_FILE)


def _bytes(value: object) -> int:
    from kubernetes.utils import quantity

    parse: Any = quantity.parse_quantity
    return int(Decimal(parse(str(value))))


def _request(container: Mapping[str, Any]) -> int:
    return _bytes(((container.get("resources") or {}).get("requests") or {}).get("memory", 0))


def _pod_request(template: Mapping[str, Any]) -> int:
    """The memory that the scheduler needs for the pod of one template: the larger of the sum of
    its containers and its largest init container."""
    main = [template[key] for key in ("container", "script") if template.get(key)]
    running = sum(_request(container) for container in [*main, *template.get("sidecars", [])])
    init = max((_request(c) for c in template.get("initContainers", [])), default=0)
    return max(running, init)


def template_memory_request(workflow_template: Mapping[str, Any]) -> int:
    """The largest pod memory request over the templates of `workflow_template`, in bytes."""
    templates = (workflow_template.get("spec") or {}).get("templates") or []
    return max((_pod_request(template) for template in templates), default=0)


def require_fit(jobs: ClusterJobs) -> None:
    """Raise ClusterJobRefusedError when the implement template asks for more memory than the
    allocatable memory of each schedulable node. A cluster that lists no node gives no answer, so
    it refuses nothing."""
    largest = jobs.largest_node_memory()
    request = template_memory_request(implement_template())
    if largest is not None and request > largest:
        raise ClusterJobRefusedError(
            MESSAGES.k8s.implement_memory_unfit.format(request=request, largest=largest),
            status=_REFUSED,
        )
