"""The check of the control-plane volumes (#3985): a volume that the local-path provisioner binds
under the k3s storage directory on the root disk of the control-plane node fails the check.

The check reads captured Node and PersistentVolume objects, as the client returns them, and no
cluster is needed.
"""

from __future__ import annotations

from typing import Any

from devops_cli.k8s.volume_check import (
    CONTROL_PLANE_LABEL,
    control_plane_node_names,
    control_plane_volume_findings,
)
from tests.support.fakes.kubernetes import client

CONTROL_PLANE = "control-1"
WORKER = "worker-1"
K3S_PATH = "/var/lib/rancher/k3s/storage/pvc-1_monitoring_prometheus-server"


def _node(name: str, control_plane: bool) -> Any:
    labels = {CONTROL_PLANE_LABEL: "true"} if control_plane else {"role": "worker"}
    return client.V1Node(metadata=client.V1ObjectMeta(name=name, labels=labels))


def _pv(name: str, path: str | None, hosts: list[str] | None) -> Any:
    host_path = client.V1HostPathVolumeSource(path=path) if path is not None else None
    affinity = None
    if hosts is not None:
        affinity = client.V1VolumeNodeAffinity(
            required=client.V1NodeSelector(
                node_selector_terms=[
                    client.V1NodeSelectorTerm(
                        match_expressions=[
                            client.V1NodeSelectorRequirement(
                                key="kubernetes.io/hostname", operator="In", values=hosts
                            )
                        ]
                    )
                ]
            )
        )
    return client.V1PersistentVolume(
        metadata=client.V1ObjectMeta(name=name),
        spec=client.V1PersistentVolumeSpec(
            host_path=host_path, node_affinity=affinity, capacity={"storage": "10Gi"}
        ),
    )


NODES = [_node(CONTROL_PLANE, control_plane=True), _node(WORKER, control_plane=False)]


def test_a_control_plane_volume_under_the_k3s_directory_is_a_finding() -> None:
    findings = control_plane_volume_findings([_pv("pvc-1", K3S_PATH, [CONTROL_PLANE])], NODES)

    assert [(f.name, f.node, f.path) for f in findings] == [("pvc-1", CONTROL_PLANE, K3S_PATH)]


def test_a_path_that_only_shares_the_prefix_is_no_finding() -> None:
    findings = control_plane_volume_findings(
        [_pv("pvc-2", "/var/lib/rancher/k3s/storage-other/x", [CONTROL_PLANE])], NODES
    )

    assert findings == []


def test_a_control_plane_volume_on_the_nvme_directory_is_no_finding() -> None:
    findings = control_plane_volume_findings(
        [_pv("pvc-3", "/mnt/nvme-storage/k8s/pvc-3", [CONTROL_PLANE])], NODES
    )

    assert findings == []


def test_a_root_disk_volume_on_a_worker_node_is_no_finding() -> None:
    findings = control_plane_volume_findings([_pv("pvc-4", K3S_PATH, [WORKER])], NODES)

    assert findings == []


def test_a_volume_with_no_hostpath_or_no_affinity_is_no_finding() -> None:
    findings = control_plane_volume_findings(
        [_pv("csi-1", None, [CONTROL_PLANE]), _pv("pvc-5", K3S_PATH, None)], NODES
    )

    assert findings == []


def test_two_offending_volumes_give_two_findings() -> None:
    findings = control_plane_volume_findings(
        [_pv("pvc-6", K3S_PATH, [CONTROL_PLANE]), _pv("pvc-7", K3S_PATH, [CONTROL_PLANE])],
        NODES,
    )

    assert [f.name for f in findings] == ["pvc-6", "pvc-7"]


def test_a_raw_api_reply_gives_the_same_finding() -> None:
    """The client may return the dictionaries of a raw reply, with the camel-case keys."""
    raw_pv = {
        "metadata": {"name": "pvc-8"},
        "spec": {
            "hostPath": {"path": K3S_PATH},
            "nodeAffinity": {
                "required": {
                    "nodeSelectorTerms": [
                        {
                            "matchExpressions": [
                                {"key": "kubernetes.io/hostname", "values": [CONTROL_PLANE]}
                            ]
                        }
                    ]
                }
            },
        },
    }
    raw_node = {"metadata": {"name": CONTROL_PLANE, "labels": {CONTROL_PLANE_LABEL: "true"}}}

    findings = control_plane_volume_findings([raw_pv], [raw_node])

    assert [(f.name, f.node) for f in findings] == [("pvc-8", CONTROL_PLANE)]


def test_control_plane_node_names_come_from_the_label_only() -> None:
    assert control_plane_node_names(NODES) == frozenset({CONTROL_PLANE})
