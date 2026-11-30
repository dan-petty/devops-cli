"""Tests for `devops k8s volume check`: the read-only check of the control-plane volumes (#3985)."""

from __future__ import annotations

from typing import Any

from devops_cli.k8s.volume_check import CONTROL_PLANE_LABEL
from tests.support.fakes.kubernetes import FakeCluster, client

CONTROL_PLANE = "control-1"
K3S_PATH = "/var/lib/rancher/k3s/storage/pvc-1_monitoring_prometheus-server"


def _control_plane_node() -> Any:
    labels = {CONTROL_PLANE_LABEL: "true"}
    return client.V1Node(metadata=client.V1ObjectMeta(name=CONTROL_PLANE, labels=labels))


def _control_plane_pv(name: str, path: str) -> Any:
    affinity = client.V1VolumeNodeAffinity(
        required=client.V1NodeSelector(
            node_selector_terms=[
                client.V1NodeSelectorTerm(
                    match_expressions=[
                        client.V1NodeSelectorRequirement(
                            key="kubernetes.io/hostname",
                            operator="In",
                            values=[CONTROL_PLANE],
                        )
                    ]
                )
            ]
        )
    )
    return client.V1PersistentVolume(
        metadata=client.V1ObjectMeta(name=name),
        spec=client.V1PersistentVolumeSpec(
            host_path=client.V1HostPathVolumeSource(path=path),
            node_affinity=affinity,
            capacity={"storage": "10Gi"},
        ),
    )


def test_volume_check_dry_run_prints_the_list_requests_and_makes_no_call(
    cli: Any, cluster: FakeCluster
) -> None:
    result = cli(["k8s", "volume", "check", "--dry-run"])

    assert (
        result.exit_code,
        len(cluster.core.calls),
        "/api/v1/nodes" in result.stdout,
        "/api/v1/persistentvolumes" in result.stdout,
    ) == (0, 0, True, True)


def test_volume_check_passes_when_every_control_plane_volume_is_on_nvme(
    cli: Any, cluster: FakeCluster
) -> None:
    cluster.core.answers["list_node"] = [_control_plane_node()]
    cluster.core.pvs["pvc-nvme"] = _control_plane_pv("pvc-nvme", "/mnt/nvme-storage/k8s/pvc-nvme")

    result = cli(["k8s", "volume", "check"])

    assert (result.exit_code, "pvc-nvme" in result.output) == (0, False)


def test_volume_check_fails_and_names_the_volume_node_and_path(
    cli: Any, cluster: FakeCluster
) -> None:
    cluster.core.answers["list_node"] = [_control_plane_node()]
    cluster.core.pvs["pvc-1"] = _control_plane_pv("pvc-1", K3S_PATH)

    result = cli(["k8s", "volume", "check"])

    assert (
        result.exit_code,
        "pvc-1" in result.output,
        CONTROL_PLANE in result.output,
        K3S_PATH in result.output,
        "/mnt/nvme-storage" in result.output,
    ) == (2, True, True, True, True)


def test_volume_check_prints_one_line_for_each_offending_volume(
    cli: Any, cluster: FakeCluster
) -> None:
    cluster.core.answers["list_node"] = [_control_plane_node()]
    cluster.core.pvs["pvc-1"] = _control_plane_pv("pvc-1", K3S_PATH)
    cluster.core.pvs["pvc-2"] = _control_plane_pv("pvc-2", K3S_PATH + "-2")

    result = cli(["k8s", "volume", "check"])

    lines = [line for line in result.output.splitlines() if "/var/lib/rancher/k3s/storage" in line]
    assert (result.exit_code, len(lines)) == (2, 2)
