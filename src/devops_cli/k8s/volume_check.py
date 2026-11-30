"""The check of the local-path volumes of the control-plane node (#3985).

A local-path volume of the control-plane node must sit on the NVMe base directory
`/mnt/nvme-storage/k8s`. A volume that the provisioner binds under the k3s storage directory
fills the small root disk of that node, and no alert reports its path. The check reads the Node
and PersistentVolume objects and reports each such volume. It reads the objects by attribute or
dictionary key, so it takes the SDK objects of the client and the dictionaries of a raw reply.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Final

from devops_cli.dry_run.requests import PlannedRequest

CONTROL_PLANE_LABEL: Final[str] = "node-role.kubernetes.io/control-plane"
K3S_STORAGE_DIR: Final[str] = "/var/lib/rancher/k3s/storage"
NVME_BASE_DIR: Final[str] = "/mnt/nvme-storage"
_HOSTNAME_KEY: Final[str] = "kubernetes.io/hostname"
_CAMEL_BOUNDARY: Final = re.compile(r"(?<!^)(?=[A-Z])")


@dataclass(frozen=True)
class VolumeFinding:
    """A control-plane volume whose path lies under the k3s storage directory."""

    name: str
    node: str
    path: str


def plan_volume_check_requests() -> list[PlannedRequest]:
    """The LIST requests that `devops k8s volume check` makes, for `--dry-run`."""
    return [
        PlannedRequest(method="LIST", target="/api/v1/nodes"),
        PlannedRequest(method="LIST", target="/api/v1/persistentvolumes"),
    ]


def _attr(obj: Any, camel: str) -> Any:
    """A field of a SDK object, by its snake-case attribute, or of a raw dictionary, by its key."""
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(camel)
    return getattr(obj, _CAMEL_BOUNDARY.sub("_", camel).lower(), None)


def control_plane_node_names(nodes: Iterable[Any]) -> frozenset[str]:
    """The names of the nodes that carry the control-plane label, whatever its value."""
    names = set()
    for node in nodes:
        meta = _attr(node, "metadata")
        labels = _attr(meta, "labels") or {}
        if CONTROL_PLANE_LABEL in labels and _attr(meta, "name"):
            names.add(_attr(meta, "name"))
    return frozenset(names)


def _hostnames(pv: Any) -> list[str]:
    """The hostnames that the `kubernetes.io/hostname` terms of a volume's affinity name."""
    required = _attr(_attr(_attr(pv, "spec"), "nodeAffinity"), "required")
    hosts: list[str] = []
    for term in _attr(required, "nodeSelectorTerms") or []:
        for expr in _attr(term, "matchExpressions") or []:
            if _attr(expr, "key") == _HOSTNAME_KEY:
                hosts.extend(_attr(expr, "values") or [])
    return hosts


def _is_under(path: str, base: str) -> bool:
    """Whether `path` is `base` or a path under it, compared by whole path segments."""
    return path == base or path.startswith(base.rstrip("/") + "/")


def control_plane_volume_findings(pvs: Iterable[Any], nodes: Iterable[Any]) -> list[VolumeFinding]:
    """Each PersistentVolume with a hostPath under the k3s storage directory and an affinity on a
    control-plane node. A volume with no hostPath, no affinity, or no control-plane node is
    skipped."""
    control = control_plane_node_names(nodes)
    findings: list[VolumeFinding] = []
    for pv in pvs:
        path = _attr(_attr(_attr(pv, "spec"), "hostPath"), "path")
        if not path or not _is_under(path, K3S_STORAGE_DIR):
            continue
        hosts = [host for host in _hostnames(pv) if host in control]
        if hosts:
            name = _attr(_attr(pv, "metadata"), "name")
            findings.append(VolumeFinding(name=name, node=", ".join(hosts), path=path))
    return findings
