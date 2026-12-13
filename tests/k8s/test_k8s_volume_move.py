"""`devops k8s volume move`: a local-path claim copied to a volume on another node and bound to it.

The cluster is a scripted answer of the shared process fake (#2186): each kubectl request reads
or changes the objects of `Cluster`, and `Cluster.changes` records, in order, every request that
changes the cluster. pv-migrate is an answer of the same fake (#7498). No test starts kubectl or
pv-migrate, and no test reaches a cluster.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from devops_cli.config.defaults import (
    DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS,
    DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS,
)
from devops_cli.config.settings import KubernetesConfig, Settings, load_settings
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.k8s import (
    VolumeMoveError,
    VolumeMoveRefusedError,
    VolumeMoveStrandedError,
)
from devops_cli.k8s.volume_move import (
    VolumeMovePlan,
    Workload,
    describe_volume_move,
    dry_run_volume_move,
    plan_volume_move,
    run_volume_move,
)
from devops_cli.lang import MESSAGES
from devops_cli.output import format_bytes
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

CONTEXT = "test-ctx"
NAMESPACE = "monitoring"
PARENTS = ("bootstrap", "cluster")
CLAIM = "grafana"
OLD_VOLUME = "pvc-old"
NEW_VOLUME = "pvc-new"
CONTROL_PLANE = "control-1"
WORKER_A = "worker-a"
WORKER_B = "worker-b"
POD = "grafana-5d4f-abcde"
ENDED_POD = "grafana-old-fghij"
REPLICA_SET = "grafana-5d4f"
FREE_BYTES = {
    CONTROL_PLANE: 40_000_000_000,
    WORKER_A: 1_000_000_000_000,
    WORKER_B: 1_700_000_000_000,
}
LAST_APPLIED = json.dumps(
    {"apiVersion": "v1", "kind": "PersistentVolumeClaim", "metadata": {"name": CLAIM}}
)
TRACKING = "argocd.argoproj.io/tracking-id"
PAUSE = ("bootstrap", "cluster", "grafana")
LONGHORN = "longhorn"
LONGHORN_DRIVER = "driver.longhorn.io"
# The label of the nodes where the Longhorn CSI plugin runs on the homelab.
LONGHORN_LABEL = "node.longhorn.io/create-default-disk"
# A recorded failure of pv-migrate 3.9.0 (#9333): the reason block of the failed strategy starts
# more than DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS characters before the end of the output, because
# pv-migrate writes the pod states and the last line after it.
PV_MIGRATE_FAILURE = "\n".join(
    [
        "12:10:44 INF 🚀 Starting the migration",
        "12:10:44 INF 🧭 Using the strategies: clusterip",
        "12:10:44 INF 🔌 Using the source: monitoring/grafana on node control-1",
        "12:10:44 INF 🎯 Using the destination: monitoring/grafana-move",
        "12:10:45 INF 📦 Installing the helm chart pv-migrate-1a2b3c4d-clusterip",
        "12:10:46 INF ⏳ Waiting for the rsync job to start",
        "12:10:47 INF 🏃 The rsync job started",
        "12:10:52 INF ❌ The clusterip strategy failed",
        "",
        "Why the clusterip strategy failed:",
        "  failed to install helm chart: server-side apply failed for object "
        "monitoring/pv-migrate-1a2b3c4d-clusterip-rsync networking.k8s.io/v1, Kind=NetworkPolicy: "
        'networkpolicies.networking.k8s.io "pv-migrate-1a2b3c4d-clusterip-rsync" is forbidden: '
        "ValidatingAdmissionPolicy 'networkpolicy-egress-alone' with binding "
        "'networkpolicy-egress-alone' denied request: A NetworkPolicy may not declare egress rules "
        "with the Ingress policy type.",
        "",
        "What the cluster reported:",
        "  clusterip: pod pv-migrate-1a2b3c4d-clusterip-rsync-5d4f-abcde: Pending",
        "  clusterip: pod pv-migrate-1a2b3c4d-clusterip-sshd-7g8h-ijklm: Running",
        '12:10:52 ERR ❌ Migration failed error="no strategy could complete the migration"',
    ]
)
PV_MIGRATE_REASON_HEADER = "Why the clusterip strategy failed:"
PV_MIGRATE_REASON_LINE = "with the Ingress policy type."
PV_MIGRATE_LAST_LINE = (
    '12:10:52 ERR ❌ Migration failed error="no strategy could complete the migration"'
)


def _claim_object() -> dict[str, Any]:
    """Claim monitoring/grafana as the API server returns it, bound to the old volume."""
    return {
        "apiVersion": "v1",
        "kind": "PersistentVolumeClaim",
        "metadata": {
            "name": CLAIM,
            "namespace": NAMESPACE,
            "uid": "c54a286c-0000-4000-8000-000000000000",
            "resourceVersion": "1862816",
            "creationTimestamp": "2026-09-30T12:59:10Z",
            "finalizers": ["kubernetes.io/pvc-protection"],
            "labels": {
                "app.kubernetes.io/instance": "grafana",
                "app.kubernetes.io/name": "grafana",
            },
            "annotations": {
                "argocd.argoproj.io/sync-options": "Prune=false,Delete=false",
                TRACKING: "grafana:/PersistentVolumeClaim:monitoring/grafana",
                "kubectl.kubernetes.io/last-applied-configuration": LAST_APPLIED,
                "pv.kubernetes.io/bind-completed": "yes",
                "pv.kubernetes.io/bound-by-controller": "yes",
                "volume.beta.kubernetes.io/storage-provisioner": "rancher.io/local-path",
                "volume.kubernetes.io/selected-node": CONTROL_PLANE,
                "volume.kubernetes.io/storage-provisioner": "rancher.io/local-path",
            },
        },
        "spec": {
            "accessModes": ["ReadWriteOnce"],
            "resources": {"requests": {"storage": "5Gi"}},
            "storageClassName": "local-path",
            "volumeMode": "Filesystem",
            "volumeName": OLD_VOLUME,
        },
        "status": {"phase": "Bound"},
    }


def _node(
    name: str,
    *,
    control_plane: bool = False,
    ready: bool = True,
    unschedulable: bool = False,
    labels: dict[str, str] | None = None,
    taints: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    node_labels = {"kubernetes.io/hostname": name, **(labels or {})}
    if control_plane:
        node_labels["node-role.kubernetes.io/control-plane"] = "true"
    spec: dict[str, Any] = {}
    if unschedulable:
        spec["unschedulable"] = True
    if taints:
        spec["taints"] = taints
    return {
        "metadata": {"name": name, "labels": node_labels},
        "spec": spec,
        "status": {"conditions": [{"type": "Ready", "status": "True" if ready else "False"}]},
    }


def _owned(kind: str, name: str) -> list[dict[str, Any]]:
    return [{"kind": kind, "name": name, "controller": True}]


@dataclass
class Cluster:
    """The objects of one move, read and changed through kubectl argv."""

    claim_phase: str = "Bound"
    volume_node: str = CONTROL_PLANE
    old_reclaim_policy: str = "Delete"
    workload_kind: str = "Deployment"
    when_scaled: str = "Retain"
    leftovers: tuple[str, ...] = ()
    copy_fails: bool = False
    # The output of a failed copy, and the output of a failed kubectl change.
    copy_failure: str = ""
    failure_detail: str = "admission webhook denied the request"
    interrupt_copy: bool = False
    copy_times_out: bool = False
    # The Pod Security level that the namespace enforces, the fsGroup of the pod template of the
    # workload, and whether pv-migrate is on PATH.
    pod_security: str = "privileged"
    fs_group: int | None = 472
    termination_grace_seconds: int | None = None
    pv_migrate_installed: bool = True
    failing: frozenset[str] = frozenset()
    replicas: int = 1
    claim_volume: str | None = OLD_VOLUME
    move_claim_volume: str | None = None
    move_claim_uid: str = "move-uid-1"
    move_claim_created: bool = False
    late_volumes: list[list[dict[str, Any]]] = field(default_factory=list)
    target_hostname: str | None = None
    restarted_on: str | None = None
    restarted_phase: str = "Running"
    ended_pod: bool = False
    # The phase of the sync operation of each Application, and whether its end never comes.
    operation_phase: str = "Succeeded"
    operation_never_ends: bool = False
    operation_ends_alone: bool = False
    claim_exists: bool = True
    owner_kind: str | None = None
    tracked: bool = True
    namespace_application: str | None = None
    known_applications: tuple[str, ...] = ("bootstrap", "cluster", "grafana", "loki")
    application_owners: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    application_sets: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    timeout_on: str | None = None
    # The provisioner of each StorageClass, the CSIDrivers, and the drivers of each CSINode: only
    # worker-a has the Longhorn driver, as only the storage nodes of the homelab do.
    storage_classes: dict[str, str] = field(
        default_factory=lambda: {
            "local-path": "rancher.io/local-path",
            LONGHORN: LONGHORN_DRIVER,
            "nfs": "example.com/nfs",
        }
    )
    # The fsGroupPolicy of each CSIDriver.
    csi_drivers: dict[str, str] = field(
        default_factory=lambda: {LONGHORN_DRIVER: "ReadWriteOnceWithFSType"}
    )
    csi_nodes: dict[str, tuple[str, ...]] = field(
        default_factory=lambda: {CONTROL_PLANE: (), WORKER_A: (LONGHORN_DRIVER,), WORKER_B: ()}
    )
    # The CSIDrivers that keep a pod with a volume off a node without the driver.
    csi_driver_prevents_scheduling: frozenset[str] = frozenset()
    # The extra labels and the taints of each node, and the nodes that are not Ready or cordoned.
    # Only worker-a has the Longhorn label, as only the storage nodes of the homelab have it.
    node_labels: dict[str, dict[str, str]] = field(
        default_factory=lambda: {WORKER_A: {LONGHORN_LABEL: "true"}}
    )
    node_taints: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    nodes_not_ready: frozenset[str] = frozenset()
    nodes_cordoned: frozenset[str] = frozenset()
    # The placement rule of the pod template: the nodeSelector, the terms of the required node
    # affinity and the tolerations. The default affinity admits only the nodes of the driver.
    node_selector: dict[str, str] | None = None
    node_affinity_terms: list[dict[str, Any]] | None = field(
        default_factory=lambda: [
            {"matchExpressions": [{"key": LONGHORN_LABEL, "operator": "In", "values": ["true"]}]}
        ]
    )
    tolerations: list[dict[str, Any]] = field(default_factory=list)
    changes: list[str] = field(default_factory=list)
    created: list[dict[str, Any]] = field(default_factory=list)
    # The argv and the Helm values of each pv-migrate copy.
    copies: list[tuple[list[str], dict[str, Any]]] = field(default_factory=list)

    def __call__(self, call: ProcessCall) -> subprocess.CompletedProcess[str]:
        argv = list(call.argv)
        if argv[0] == "pv-migrate":
            return self._pv_migrate(argv, call.stdin if isinstance(call.stdin, str) else None)
        assert argv[:3] == ["kubectl", "--context", CONTEXT], argv
        args = argv[3:]
        if args[0] == "get":
            return _ok(self._get(args))
        if args[0] == "wait":
            if args[1].startswith("application/"):
                self.changes.append(f"wait {args[1]}")
                if self.operation_never_ends or self.operation_ends_alone:
                    if self.operation_ends_alone:
                        self.operation_phase = "Succeeded"
                    return _failed("error: timed out waiting for the condition")
            return _ok("")
        return self._change(args, call.stdin if isinstance(call.stdin, str) else None)

    # ── reads ──────────────────────────────────────────────────────────────

    def _get(self, args: list[str]) -> str:
        what = args[1]
        if what == self.timeout_on:
            raise subprocess.TimeoutExpired(cmd=args, timeout=1)
        if what == "--raw":
            node = args[2].split("/")[4]
            return json.dumps({"node": {"fs": {"availableBytes": FREE_BYTES[node]}}})
        readers = {
            "pvc": self._get_claim,
            "pv": self._get_volume,
            "nodes": lambda _args: json.dumps({"items": self._nodes()}),
            "pods": lambda _args: json.dumps({"items": self._pods()}),
            "replicaset": lambda _args: json.dumps(
                {"metadata": {"ownerReferences": _owned("Deployment", CLAIM)}}
            ),
            "deployment": lambda _args: json.dumps(self._workload()),
            "statefulset": lambda _args: json.dumps(self._workload()),
            "applications": lambda _args: json.dumps({"items": self._applications()}),
            "application": lambda _args: self.operation_phase,
            "applicationset": self._get_application_set,
            "namespace": self._get_namespace,
            "storageclass": self._get_storage_class,
            "csidriver": self._get_csi_driver,
            "csinodes": lambda _args: json.dumps({"items": self._csi_nodes()}),
        }
        return readers[what](args)

    def _get_storage_class(self, args: list[str]) -> str:
        provisioner = self.storage_classes.get(args[2])
        if provisioner is None:
            return ""
        return json.dumps({"metadata": {"name": args[2]}, "provisioner": provisioner})

    def _csi_nodes(self) -> list[dict[str, Any]]:
        return [
            {
                "metadata": {"name": node},
                "spec": {"drivers": [{"name": driver, "nodeID": node} for driver in drivers]},
            }
            for node, drivers in self.csi_nodes.items()
        ]

    def _get_namespace(self, args: list[str]) -> str:
        labels = {"pod-security.kubernetes.io/enforce": self.pod_security}
        metadata: dict[str, Any] = {"name": args[2], "labels": labels}
        if self.namespace_application:
            metadata["annotations"] = {
                TRACKING: f"{self.namespace_application}:/Namespace:argocd/{args[2]}"
            }
        return json.dumps({"metadata": metadata})

    def _get_csi_driver(self, args: list[str]) -> str:
        policy = self.csi_drivers.get(args[2])
        if policy is None:
            return ""
        spec: dict[str, Any] = {"fsGroupPolicy": policy}
        if args[2] in self.csi_driver_prevents_scheduling:
            spec["preventPodSchedulingIfMissing"] = True
        return json.dumps({"metadata": {"name": args[2]}, "spec": spec})

    def _get_claim(self, args: list[str]) -> str:
        if args[-1] == "name":
            return "".join(f"{name}\n" for name in self.leftovers)
        if args[2] == f"{CLAIM}-move":
            if args[-1] == "json":
                if not (self.move_claim_created or self.move_claim_volume):
                    return ""
                return json.dumps(
                    {
                        "metadata": {"name": f"{CLAIM}-move", "uid": self.move_claim_uid},
                        "spec": {"volumeName": self.move_claim_volume or ""},
                    }
                )
            return self.move_claim_volume or ""
        if not self.claim_exists:
            return ""
        claim = _claim_object()
        claim["status"]["phase"] = self.claim_phase
        if not self.tracked:
            del claim["metadata"]["annotations"][TRACKING]
        return json.dumps(claim)

    def _get_volume(self, args: list[str]) -> str:
        if args[2] == "-o" and args[3] == "json":
            items = self.late_volumes.pop(0) if self.late_volumes else []
            return json.dumps({"items": items})
        if args[2] == NEW_VOLUME:
            return "Delete"
        return json.dumps(
            {
                "metadata": {"name": OLD_VOLUME},
                "spec": {
                    "persistentVolumeReclaimPolicy": self.old_reclaim_policy,
                    "nodeAffinity": {
                        "required": {
                            "nodeSelectorTerms": [
                                {
                                    "matchExpressions": [
                                        {
                                            "key": "kubernetes.io/hostname",
                                            "operator": "In",
                                            "values": [self.volume_node],
                                        }
                                    ]
                                }
                            ]
                        }
                    },
                },
            }
        )

    def _nodes(self) -> list[dict[str, Any]]:
        return [
            _node(
                name,
                control_plane=name == CONTROL_PLANE,
                ready=name not in self.nodes_not_ready,
                unschedulable=name in self.nodes_cordoned,
                labels=self.node_labels.get(name),
                taints=self.node_taints.get(name),
            )
            for name in (CONTROL_PLANE, WORKER_A, WORKER_B)
        ]

    def _pod_node(self) -> str:
        if self.claim_volume != NEW_VOLUME:
            return self.volume_node
        return self.restarted_on or self.target_hostname or ""

    def _pods(self) -> list[dict[str, Any]]:
        owner = (
            _owned("ReplicaSet", REPLICA_SET)
            if self.workload_kind == "Deployment"
            else _owned("StatefulSet", CLAIM)
        )
        if self.owner_kind:
            owner = _owned(self.owner_kind, "backup")
        pods = []
        if self.replicas and self.claim_volume:
            pods.append(
                {
                    "metadata": {"name": POD, "ownerReferences": owner},
                    "spec": {
                        "nodeName": self._pod_node(),
                        "tolerations": [{"key": "example.com/dedicated", "operator": "Exists"}],
                        "volumes": [
                            {"name": "storage", "persistentVolumeClaim": {"claimName": CLAIM}}
                        ],
                    },
                    "status": {
                        "phase": "Running"
                        if self.claim_volume != NEW_VOLUME
                        else self.restarted_phase
                    },
                }
            )
        if self.ended_pod:
            # A pod of an old ReplicaSet that a node shutdown ended: it still names the claim.
            pods.append(
                {
                    "metadata": {
                        "name": ENDED_POD,
                        "ownerReferences": _owned("ReplicaSet", "grafana-old"),
                    },
                    "spec": {
                        "nodeName": self.volume_node,
                        "volumes": [
                            {"name": "storage", "persistentVolumeClaim": {"claimName": CLAIM}}
                        ],
                    },
                    "status": {"phase": "Succeeded"},
                }
            )
        pods.append(
            {
                "metadata": {"name": "unrelated-0", "ownerReferences": _owned("StatefulSet", "x")},
                "spec": {"volumes": [{"name": "tmp", "emptyDir": {}}]},
                "status": {"phase": "Running"},
            }
        )
        return pods

    def _workload(self) -> dict[str, Any]:
        security = {} if self.fs_group is None else {"fsGroup": self.fs_group}
        pod_spec: dict[str, Any] = {"securityContext": {"runAsUser": 472, **security}}
        if self.termination_grace_seconds is not None:
            pod_spec["terminationGracePeriodSeconds"] = self.termination_grace_seconds
        if self.node_selector is not None:
            pod_spec["nodeSelector"] = self.node_selector
        if self.node_affinity_terms is not None:
            pod_spec["affinity"] = {
                "nodeAffinity": {
                    "requiredDuringSchedulingIgnoredDuringExecution": {
                        "nodeSelectorTerms": self.node_affinity_terms
                    }
                }
            }
        if self.tolerations:
            pod_spec["tolerations"] = self.tolerations
        spec: dict[str, Any] = {
            "replicas": 1,
            "template": {"spec": pod_spec},
        }
        if self.workload_kind == "StatefulSet":
            spec["persistentVolumeClaimRetentionPolicy"] = {
                "whenDeleted": "Retain",
                "whenScaled": self.when_scaled,
            }
        annotations = (
            {TRACKING: f"grafana:apps/{self.workload_kind}:monitoring/grafana"}
            if self.tracked
            else {}
        )
        return {"metadata": {"name": CLAIM, "annotations": annotations}, "spec": spec}

    def _get_application_set(self, args: list[str]) -> str:
        name = args[2]
        return json.dumps(
            {
                "metadata": {"name": name},
                "spec": {"ignoreApplicationDifferences": self.application_sets.get(name, [])},
            }
        )

    def _applications(self) -> list[dict[str, Any]]:
        items = []
        for name in self.known_applications:
            metadata: dict[str, Any] = {"name": name}
            if name in self.application_owners:
                metadata["ownerReferences"] = self.application_owners[name]
            items.append(
                {
                    "metadata": metadata,
                    "spec": {"syncPolicy": {"automated": {"enabled": True, "selfHeal": True}}},
                }
            )
        return items

    # ── pv-migrate ─────────────────────────────────────────────────────────

    def _pv_migrate(self, argv: list[str], stdin: str | None) -> subprocess.CompletedProcess[str]:
        if argv[1] == "cleanup":
            self.changes.append(f"pv-migrate cleanup {argv[2]}")
            return _ok("")
        values = json.loads(stdin or "{}")
        self.copies.append((argv, values))
        self.changes.append("pv-migrate")
        # The rsync pod of pv-migrate mounts the new claim on the node that the values select,
        # so local-path binds the new volume there.
        self.move_claim_volume = NEW_VOLUME
        self.target_hostname = values["rsync"]["nodeSelector"]["kubernetes.io/hostname"]
        if self.interrupt_copy:
            raise KeyboardInterrupt
        if self.copy_times_out:
            raise subprocess.TimeoutExpired(cmd=argv, timeout=1)
        if self.copy_fails:
            if self.copy_failure:
                return _failed(self.copy_failure)
            log = "".join(f"rsync progress line {n}\n" for n in range(40))
            return _failed(log + "rsync job failed with exit code 23")
        return _ok("")

    # ── changes ────────────────────────────────────────────────────────────

    def _change(self, args: list[str], stdin: str | None) -> subprocess.CompletedProcess[str]:
        summary = self._summary(args, stdin)
        self.changes.append(summary)
        if summary in self.failing:
            return _failed(self.failure_detail)
        self._apply(summary)
        return _ok("")

    def _summary(self, args: list[str], stdin: str | None) -> str:
        verb = args[0]
        if verb == "create":
            created = json.loads(stdin or "{}")
            self.created.append(created)
            return f"create {created['kind']} {created['metadata']['name']}"
        if verb == "patch":
            return f"patch {args[1]} {args[2]} {_patch_summary(json.loads(args[args.index('-p') + 1]))}"
        if verb == "scale":
            replicas = next(arg for arg in args if arg.startswith("--replicas="))
            return f"scale {args[1]} {replicas}"
        if verb == "delete":
            names = [arg for arg in args[2:] if not arg.startswith("-")]
            names = names[: names.index(NAMESPACE)] if NAMESPACE in names else names
            return " ".join(["delete", args[1], *names])
        if verb == "label":
            label = next(arg for arg in args[3:] if "=" in arg)
            return f"label {args[1]} {args[2]} {label}"
        assert verb == "annotate", args
        return f"annotate {args[1]} {args[2]}"

    def _apply(self, summary: str) -> None:
        match summary:
            case "create PersistentVolumeClaim grafana-move":
                self.move_claim_created = True
            case "delete pvc grafana-move":
                self.move_claim_created = False
            case "delete pvc grafana":
                self.claim_volume = None
            case "create PersistentVolumeClaim grafana":
                self.claim_volume = self.created[-1]["spec"]["volumeName"]
            case _ if summary.startswith("scale "):
                self.replicas = int(summary.rsplit("=", 1)[1])
            case _ if summary.startswith("label namespace "):
                self.pod_security = summary.rsplit("=", 1)[1]


def _patch_summary(body: dict[str, Any]) -> str:
    if "status" in body:
        assert body == {"status": {"operationState": {"phase": "Terminating"}}}
        return "terminate"
    spec = body["spec"]
    if "syncPolicy" in spec:
        return f"enabled={str(spec['syncPolicy']['automated']['enabled']).lower()}"
    if "claimRef" in spec:
        ref = spec["claimRef"]
        assert (ref["uid"], ref["resourceVersion"]) == (None, None)
        return f"claimRef={ref['namespace']}/{ref['name']}"
    return f"reclaim={spec['persistentVolumeReclaimPolicy']}"


def _ok(stdout: str) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], 0, stdout, "")


def _failed(stderr: str) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], 1, "", stderr)


@pytest.fixture
def cluster(process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch) -> Cluster:
    scripted = Cluster()
    process_fake.answer(lambda _call: True, ProcessAnswer(side_effect=scripted))
    monkeypatch.setattr(
        "devops_cli.k8s.volume_move.shutil.which",
        lambda name: f"/usr/local/bin/{name}" if scripted.pv_migrate_installed else None,
    )
    return scripted


def _plan(**options: Any) -> VolumeMovePlan:
    return plan_volume_move(NAMESPACE, CLAIM, parents=PARENTS, context=CONTEXT, **options)


def _move(tmp_path: Path, progress: list[str] | None = None, **options: Any) -> Any:
    lines = progress if progress is not None else []
    return run_volume_move(
        _plan(**options), context=CONTEXT, save_dir=tmp_path, progress=lines.append
    )


def _pause(enabled: bool, names: tuple[str, ...]) -> list[str]:
    return [f"patch application {name} enabled={str(enabled).lower()}" for name in names]


PLAN = VolumeMovePlan(
    namespace=NAMESPACE,
    claim=CLAIM,
    old_volume=OLD_VOLUME,
    old_reclaim_policy="Delete",
    source_node=CONTROL_PLANE,
    target_node=WORKER_B,
    target_hostname=WORKER_B,
    target_free_bytes=FREE_BYTES[WORKER_B],
    storage_class="local-path",
    size="5Gi",
    access_modes=("ReadWriteOnce",),
    volume_mode="Filesystem",
    workloads=(Workload(kind="deployment", name=CLAIM, replicas=1),),
    pods=(POD,),
    source_tolerations=({"key": "example.com/dedicated", "operator": "Exists"},),
    applications=("grafana",),
    paused=PAUSE,
)
BEFORE_COPY = [
    *_pause(False, PAUSE),
    "create PersistentVolumeClaim grafana-move",
    "scale deployment/grafana --replicas=0",
]
UNDO_AFTER_COPY = [
    "scale deployment/grafana --replicas=1",
    "patch pv pvc-new reclaim=Delete",
    "delete pvc grafana-move",
    *_pause(True, ("grafana", "cluster", "bootstrap")),
]


# ── The plan ───────────────────────────────────────────────────────────────


def test_the_plan_picks_the_worker_with_the_most_free_disk_and_changes_nothing(
    cluster: Cluster,
) -> None:
    assert _plan() == PLAN
    assert cluster.changes == []


def test_the_plan_takes_the_worker_that_to_node_names(cluster: Cluster) -> None:
    plan = _plan(to_node=WORKER_A)

    assert (plan.target_node, plan.target_free_bytes) == (WORKER_A, FREE_BYTES[WORKER_A])


def test_the_plan_moves_a_volume_between_workers_when_to_node_names_the_target(
    cluster: Cluster,
) -> None:
    cluster.volume_node = WORKER_A

    assert _plan(to_node=WORKER_B).source_node == WORKER_A


def test_the_plan_names_each_step_with_the_real_names(cluster: Cluster) -> None:
    m = MESSAGES.k8s

    assert describe_volume_move(_plan()) == (
        m.volume_move_step_pause.format(applications="bootstrap, cluster, grafana"),
        m.volume_move_step_destination.format(
            claim="grafana-move", size="5Gi", storage_class="local-path"
        ),
        m.volume_move_step_stop.format(workloads="deployment/grafana", pods=POD),
        m.volume_move_step_copy.format(
            claim=CLAIM, move_claim="grafana-move", source=CONTROL_PLANE, target=WORKER_B
        ),
        m.volume_move_step_retain.format(claim="grafana-move", volume=OLD_VOLUME),
        m.volume_move_step_settle,
        m.volume_move_step_delete_claim.format(namespace=NAMESPACE, claim=CLAIM),
        m.volume_move_step_rebind.format(
            move_claim="grafana-move", namespace=NAMESPACE, claim=CLAIM
        ),
        m.volume_move_step_recreate.format(namespace=NAMESPACE, claim=CLAIM),
        m.volume_move_step_start.format(workloads="deployment/grafana to 1", node=WORKER_B),
        m.volume_move_step_resume.format(applications="grafana, cluster, bootstrap"),
    )


def test_a_claim_that_no_application_tracks_moves_with_no_pause(
    cluster: Cluster, tmp_path: Path
) -> None:
    cluster.tracked = False

    plan = _plan()
    _move(tmp_path)

    assert (plan.applications, plan.paused) == ((), ())
    steps = describe_volume_move(plan)
    assert (steps[0], steps[-1]) == (
        MESSAGES.k8s.volume_move_step_no_pause,
        MESSAGES.k8s.volume_move_step_no_resume,
    )
    assert not any(change.startswith("patch application") for change in cluster.changes)


# ── A class change ─────────────────────────────────────────────────────────


def test_a_class_change_picks_the_worker_whose_csinode_lists_the_driver(
    cluster: Cluster,
) -> None:
    """worker-b has more free disk, but only worker-a can attach a Longhorn volume (#7382)."""
    plan = _plan(storage_class=LONGHORN)

    assert (plan.storage_class, plan.target_storage_class, plan.new_storage_class) == (
        "local-path",
        LONGHORN,
        LONGHORN,
    )
    assert (plan.target_node, plan.target_free_bytes) == (WORKER_A, FREE_BYTES[WORKER_A])
    assert cluster.changes == []


def test_a_class_without_a_csi_driver_does_not_limit_the_nodes(cluster: Cluster) -> None:
    assert _plan(storage_class="nfs").target_node == WORKER_B


def test_a_class_change_moves_a_volume_off_a_worker_without_to_node(cluster: Cluster) -> None:
    """The new volume is not the old one, so the node of the old volume can be the target."""
    cluster.volume_node = WORKER_A

    plan = _plan(storage_class=LONGHORN)

    assert (plan.source_node, plan.target_node) == (WORKER_A, WORKER_A)


def test_the_class_of_the_old_claim_is_a_move_that_keeps_the_class(cluster: Cluster) -> None:
    assert _plan(storage_class="local-path") == PLAN


def test_the_steps_of_a_class_change_name_the_new_class(cluster: Cluster) -> None:
    m = MESSAGES.k8s

    steps = describe_volume_move(_plan(storage_class=LONGHORN))

    assert steps[1] == m.volume_move_step_destination.format(
        claim="grafana-move", size="5Gi", storage_class=LONGHORN
    )
    assert steps[3] == m.volume_move_step_copy.format(
        claim=CLAIM, move_claim="grafana-move", source=CONTROL_PLANE, target=WORKER_A
    )
    assert steps[9] == m.volume_move_step_start_any_node.format(workloads="deployment/grafana to 1")


def test_a_class_change_makes_the_move_claim_and_the_claim_again_with_the_new_class(
    cluster: Cluster, tmp_path: Path
) -> None:
    _move(tmp_path, storage_class=LONGHORN)

    claims = [item for item in cluster.created if item["kind"] == "PersistentVolumeClaim"]
    assert [(claim["metadata"]["name"], claim["spec"]["storageClassName"]) for claim in claims] == [
        ("grafana-move", LONGHORN),
        (CLAIM, LONGHORN),
    ]
    assert claims[-1]["spec"]["volumeName"] == NEW_VOLUME
    assert cluster.changes[-3:] == _pause(True, ("grafana", "cluster", "bootstrap"))


def test_a_pod_of_a_class_change_can_run_on_another_node(cluster: Cluster, tmp_path: Path) -> None:
    """The scheduler places the pod of a replicated volume: the run only needs it Running."""
    cluster.csi_nodes = {
        CONTROL_PLANE: (LONGHORN_DRIVER,),
        WORKER_A: (LONGHORN_DRIVER,),
        WORKER_B: (LONGHORN_DRIVER,),
    }
    cluster.node_labels = {WORKER_A: {LONGHORN_LABEL: "true"}, WORKER_B: {LONGHORN_LABEL: "true"}}
    cluster.restarted_on = WORKER_B

    result = _move(tmp_path, storage_class=LONGHORN, to_node=WORKER_A)

    assert (result.plan.target_node, result.new_volume) == (WORKER_A, NEW_VOLUME)
    assert cluster.changes[-3:] == _pause(True, ("grafana", "cluster", "bootstrap"))


def test_a_pod_of_a_class_change_that_does_not_run_leaves_argo_cd_paused(
    cluster: Cluster, tmp_path: Path
) -> None:
    cluster.restarted_phase = "Pending"

    with pytest.raises(VolumeMoveStrandedError) as stranded:
        _move(tmp_path, storage_class=LONGHORN)

    assert len(stranded.value.remaining) == 2
    assert MESSAGES.k8s.volume_move_not_running.format(
        claim=CLAIM, pods=f"{WORKER_A} (Pending)"
    ) in str(stranded.value)
    assert not any(change.endswith("enabled=true") for change in cluster.changes)


def test_an_ended_pod_of_the_claim_is_deleted_before_the_old_claim(
    cluster: Cluster, tmp_path: Path
) -> None:
    """An ended pod still holds the claim, so the delete of the claim would wait for it (#7465)."""
    cluster.ended_pod = True

    _move(tmp_path)

    deleted = cluster.changes.index(f"delete pod {ENDED_POD}")
    assert deleted < cluster.changes.index("delete pvc grafana")
    assert deleted > cluster.changes.index("patch pv pvc-old reclaim=Retain")


# ── The placement check of a class change ─────────────────────────────────


def _worker_b_without_the_driver(cluster: Cluster) -> None:
    """Only worker-b lacks the driver of the class, as 2 of the 5 homelab nodes do (#9352)."""
    cluster.csi_nodes = {
        CONTROL_PLANE: (LONGHORN_DRIVER,),
        WORKER_A: (LONGHORN_DRIVER,),
        WORKER_B: (),
    }


def _no_driver_problem(nodes: str = WORKER_B) -> str:
    return MESSAGES.k8s.volume_move_placement_no_driver.format(
        workload="deployment/grafana",
        nodes=nodes,
        driver=LONGHORN_DRIVER,
        storage_class=LONGHORN,
        driver_nodes=f"{CONTROL_PLANE}, {WORKER_A}",
    )


def _placement_refusal(cluster: Cluster) -> tuple[str, ...]:
    with pytest.raises(VolumeMoveRefusedError) as refused:
        _plan(storage_class=LONGHORN)
    assert cluster.changes == []
    return refused.value.problems


def test_a_pod_template_with_no_placement_rule_can_start_on_a_node_without_the_driver(
    cluster: Cluster,
) -> None:
    """A local-path volume holds its pod on its node, so a template often has no rule of its own."""
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None

    assert _placement_refusal(cluster) == (_no_driver_problem(),)


def test_a_node_selector_that_a_node_without_the_driver_matches_is_refused(
    cluster: Cluster,
) -> None:
    """Many charts set `kubernetes.io/os: linux`, and a node without the driver has that label."""
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None
    cluster.node_selector = {"kubernetes.io/os": "linux"}
    cluster.node_labels[WORKER_B] = {"kubernetes.io/os": "linux"}

    assert _placement_refusal(cluster) == (_no_driver_problem(),)


@pytest.mark.parametrize(
    "expression",
    [
        {"key": LONGHORN_LABEL, "operator": "In", "values": ["true"]},
        {"key": "example.com/zone", "operator": "NotIn", "values": ["b"]},
        {"key": "example.com/longhorn", "operator": "Exists"},
        {"key": "example.com/zone", "operator": "DoesNotExist"},
    ],
)
def test_a_required_node_affinity_that_only_the_driver_nodes_match_is_accepted(
    cluster: Cluster, expression: dict[str, Any]
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_labels[WORKER_B] = {"example.com/zone": "b"}
    cluster.node_affinity_terms = [{"matchExpressions": [expression]}]

    assert _plan(storage_class=LONGHORN).target_node == WORKER_A


def test_a_not_in_expression_that_a_node_without_the_label_matches_is_refused(
    cluster: Cluster,
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = [
        {"matchExpressions": [{"key": "example.com/zone", "operator": "NotIn", "values": ["b"]}]}
    ]

    assert _placement_refusal(cluster) == (_no_driver_problem(),)


@pytest.mark.parametrize(
    "expression",
    [
        {"key": "example.com/zone", "operator": "In", "values": ["b"]},
        {"key": "example.com/zone", "operator": "NotIn", "values": ["a"]},
        {"key": "example.com/zone", "operator": "Exists"},
        {"key": "example.com/longhorn", "operator": "DoesNotExist"},
    ],
)
def test_a_required_node_affinity_that_a_node_without_the_driver_matches_is_refused(
    cluster: Cluster, expression: dict[str, Any]
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_labels[WORKER_B] = {"example.com/zone": "b"}
    cluster.node_affinity_terms = [{"matchExpressions": [expression]}]

    assert _placement_refusal(cluster) == (_no_driver_problem(),)


def test_a_node_selector_that_only_the_driver_nodes_match_is_accepted(cluster: Cluster) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None
    cluster.node_selector = {LONGHORN_LABEL: "true"}

    assert _plan(storage_class=LONGHORN).target_node == WORKER_A


def test_a_required_node_affinity_term_with_no_expression_matches_no_node(
    cluster: Cluster,
) -> None:
    """Kubernetes matches no node with a null or empty term, so the plan keeps the move."""
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = [{}]

    assert _plan(storage_class=LONGHORN).target_node == WORKER_A


@pytest.mark.parametrize(
    "toleration",
    [
        # Another key.
        {"key": "example.com/other", "operator": "Exists"},
        # Another value.
        {"key": "example.com/dedicated", "operator": "Equal", "value": "cache"},
        # Another effect.
        {"key": "example.com/dedicated", "operator": "Exists", "effect": "NoExecute"},
    ],
)
def test_a_toleration_that_does_not_match_the_taint_keeps_the_node_out_of_the_check(
    cluster: Cluster, toleration: dict[str, Any]
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None
    cluster.node_taints = {
        WORKER_B: [{"key": "example.com/dedicated", "value": "db", "effect": "NoSchedule"}]
    }
    cluster.tolerations = [toleration]

    assert _plan(storage_class=LONGHORN).target_node == WORKER_A


def test_a_class_whose_driver_no_node_lists_reports_only_the_target_problem(
    cluster: Cluster,
) -> None:
    """The no-driver problem names the nodes that list the driver, and no node does (#9352)."""
    cluster.csi_nodes = {CONTROL_PLANE: (), WORKER_A: (), WORKER_B: ()}
    cluster.node_affinity_terms = None

    assert _placement_refusal(cluster) == (
        MESSAGES.k8s.volume_move_no_target_for_class.format(storage_class=LONGHORN),
    )


@pytest.mark.parametrize("effect", ["NoSchedule", "NoExecute"])
def test_a_taint_that_the_pod_does_not_tolerate_keeps_the_node_out_of_the_check(
    cluster: Cluster, effect: str
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None
    cluster.node_taints = {
        WORKER_B: [{"key": "example.com/dedicated", "value": "db", "effect": effect}]
    }

    assert _plan(storage_class=LONGHORN).target_node == WORKER_A


@pytest.mark.parametrize(
    "toleration",
    [
        {
            "key": "example.com/dedicated",
            "operator": "Equal",
            "value": "db",
            "effect": "NoSchedule",
        },
        {"key": "example.com/dedicated", "operator": "Exists", "effect": "NoSchedule"},
        # Kubernetes reads only Equal and Exists, so the plan cannot read this one. It keeps the
        # node in the check.
        {"key": "example.com/dedicated", "operator": "Gt", "value": "db"},
    ],
)
def test_a_taint_that_the_pod_tolerates_keeps_the_node_in_the_check(
    cluster: Cluster, toleration: dict[str, Any]
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None
    cluster.node_taints = {
        WORKER_B: [{"key": "example.com/dedicated", "value": "db", "effect": "NoSchedule"}]
    }
    cluster.tolerations = [toleration]

    assert _placement_refusal(cluster) == (_no_driver_problem(),)


def test_a_node_without_the_driver_that_is_not_ready_is_accepted(cluster: Cluster) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None
    cluster.nodes_not_ready = frozenset({WORKER_B})

    assert _plan(storage_class=LONGHORN).target_node == WORKER_A


def test_a_cordoned_node_without_the_driver_is_accepted(cluster: Cluster) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None
    cluster.nodes_cordoned = frozenset({WORKER_B})

    assert _plan(storage_class=LONGHORN).target_node == WORKER_A


def test_a_cordoned_node_without_the_driver_whose_cordon_the_pod_tolerates_is_refused(
    cluster: Cluster,
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None
    cluster.nodes_cordoned = frozenset({WORKER_B})
    cluster.tolerations = [{"key": "node.kubernetes.io/unschedulable", "operator": "Exists"}]

    assert _placement_refusal(cluster) == (_no_driver_problem(),)


def test_a_class_without_a_csi_driver_runs_no_placement_check(cluster: Cluster) -> None:
    """The provisioner of the class is no CSIDriver, so it limits no node."""
    cluster.node_affinity_terms = None
    cluster.node_labels = {}

    assert _plan(storage_class="nfs").target_node == WORKER_B


@pytest.mark.parametrize(
    ("term", "operator"),
    [
        (
            {"matchExpressions": [{"key": "example.com/zone", "operator": "Gt", "values": ["1"]}]},
            "Gt",
        ),
        (
            {"matchExpressions": [{"key": "example.com/zone", "operator": "Lt", "values": ["1"]}]},
            "Lt",
        ),
        (
            {"matchFields": [{"key": "metadata.name", "operator": "In", "values": [WORKER_B]}]},
            "matchFields",
        ),
    ],
)
def test_a_required_node_affinity_that_the_plan_cannot_evaluate_is_refused(
    cluster: Cluster, term: dict[str, Any], operator: str
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = [term]

    assert _placement_refusal(cluster) == (
        MESSAGES.k8s.volume_move_placement_operator.format(
            workload="deployment/grafana", operator=operator
        ),
    )


def test_a_required_node_affinity_that_the_plan_cannot_evaluate_with_no_such_node_is_accepted(
    cluster: Cluster,
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = [
        {"matchExpressions": [{"key": "example.com/zone", "operator": "Gt", "values": ["1"]}]}
    ]
    cluster.node_taints = {
        WORKER_B: [{"key": "example.com/dedicated", "value": "db", "effect": "NoSchedule"}]
    }

    assert _plan(storage_class=LONGHORN).target_node == WORKER_A


def test_prevent_pod_scheduling_if_missing_does_not_let_the_move_go_on(
    cluster: Cluster,
) -> None:
    """The plan cannot read the scheduler feature gate, so it runs the check for each driver."""
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None
    cluster.csi_driver_prevents_scheduling = frozenset({LONGHORN_DRIVER})

    assert _placement_refusal(cluster) == (_no_driver_problem(),)


def test_the_move_refuses_a_template_of_a_node_without_the_driver_before_step_1(
    cluster: Cluster, tmp_path: Path
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None

    with pytest.raises(VolumeMoveRefusedError) as refused:
        _move(tmp_path, storage_class=LONGHORN)

    assert refused.value.problems == (_no_driver_problem(),)
    assert cluster.changes == []


def test_move_plan_of_a_template_of_a_node_without_the_driver_prints_the_problem(
    cli: Any, cluster: Cluster
) -> None:
    _worker_b_without_the_driver(cluster)
    cluster.node_affinity_terms = None

    result = cli(
        "k8s",
        "volume",
        "move",
        "monitoring/grafana",
        "--storage-class",
        LONGHORN,
        "--plan",
        "--context",
        CONTEXT,
    )

    assert result.exit_code == 1
    assert _no_driver_problem() in " ".join(result.output.split())
    assert cluster.changes == []


def test_the_plan_of_a_class_change_makes_the_same_reads(
    cluster: Cluster, process_fake: ProcessFake
) -> None:
    """The check adds no read: it uses the nodes, the workloads and the CSI objects of the plan."""
    _worker_b_without_the_driver(cluster)

    _plan(storage_class=LONGHORN)

    assert [call.argv[4] for call in process_fake.calls] == [
        "pvc",
        "pv",
        "nodes",
        "pods",
        "replicaset",
        "deployment",
        "pvc",
        "namespace",
        "storageclass",
        "csidriver",
        "csinodes",
        "--raw",
        "applications",
    ]


def test_the_dry_run_deletes_the_ended_pods_before_the_old_claim(
    process_fake: ProcessFake,
) -> None:
    requests = dry_run_volume_move(NAMESPACE, CLAIM, parents=PARENTS, context=CONTEXT)

    deletes = [r.argv[4:6] for r in requests if r.argv[3] == "delete"]
    assert deletes.index(("pod", "<ended pod>")) < deletes.index(("pvc", CLAIM))


def test_an_ended_pod_of_the_claim_is_not_a_pod_of_the_move(
    cluster: Cluster, process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A pod that has ended holds no volume, and a scale to zero does not delete it (#7431)."""
    cluster.ended_pod = True

    plan = _plan()
    _move(tmp_path)

    assert plan.pods == (POD,)
    waits = [call.argv for call in process_fake.calls if "wait" in call.argv]
    assert not any(f"pod/{ENDED_POD}" in argv for argv in waits)


# ── A size change ──────────────────────────────────────────────────────────


def test_a_size_change_makes_both_claims_with_the_new_size(
    cluster: Cluster, tmp_path: Path
) -> None:
    """local-path does not limit the data to the size of the claim, but Longhorn does (#7484)."""
    plan = _plan(storage_class=LONGHORN, size="10Gi")
    _move(tmp_path, storage_class=LONGHORN, size="10Gi")

    assert (plan.size, plan.target_size, plan.new_size) == ("5Gi", "10Gi", "10Gi")
    claims = [item for item in cluster.created if item["kind"] == "PersistentVolumeClaim"]
    assert [claim["spec"]["resources"]["requests"]["storage"] for claim in claims] == [
        "10Gi",
        "10Gi",
    ]


def test_the_size_of_the_old_claim_is_a_move_that_keeps_it(cluster: Cluster) -> None:
    assert _plan(size="5Gi") == PLAN


def test_the_dry_run_of_a_size_change_shows_the_new_size(process_fake: ProcessFake) -> None:
    requests = dry_run_volume_move(
        NAMESPACE, CLAIM, parents=PARENTS, storage_class=LONGHORN, size="10Gi", context=CONTEXT
    )

    claims = [
        json.loads(request.stdin)
        for request in requests
        if request.stdin and '"PersistentVolumeClaim"' in request.stdin
    ]
    assert [claim["spec"]["resources"]["requests"]["storage"] for claim in claims] == [
        "10Gi",
        "10Gi",
    ]
    assert process_fake.calls == []


# ── An access mode change ─────────────────────────────────────────────────


def test_an_access_mode_change_makes_both_claims_with_the_new_mode(
    cluster: Cluster, tmp_path: Path
) -> None:
    """A claim of several pods becomes ReadWriteMany on a replicated class (#7459)."""
    plan = _plan(storage_class=LONGHORN, access_mode="ReadWriteMany")
    _move(tmp_path, storage_class=LONGHORN, access_mode="ReadWriteMany")

    assert (plan.access_modes, plan.target_access_modes, plan.new_access_modes) == (
        ("ReadWriteOnce",),
        ("ReadWriteMany",),
        ("ReadWriteMany",),
    )
    claims = [item for item in cluster.created if item["kind"] == "PersistentVolumeClaim"]
    assert [claim["spec"]["accessModes"] for claim in claims] == [
        ["ReadWriteMany"],
        ["ReadWriteMany"],
    ]


def test_the_access_mode_of_the_old_claim_is_a_move_that_keeps_it(cluster: Cluster) -> None:
    assert _plan(access_mode="ReadWriteOnce") == PLAN


def test_the_dry_run_of_an_access_mode_change_shows_the_new_mode(
    process_fake: ProcessFake,
) -> None:
    requests = dry_run_volume_move(
        NAMESPACE,
        CLAIM,
        parents=PARENTS,
        storage_class=LONGHORN,
        access_mode="ReadWriteMany",
        context=CONTEXT,
    )

    claims = [
        json.loads(request.stdin)
        for request in requests
        if request.stdin and '"PersistentVolumeClaim"' in request.stdin
    ]
    assert [claim["spec"]["accessModes"] for claim in claims] == [
        ["ReadWriteMany"],
        ["ReadWriteMany"],
    ]
    assert process_fake.calls == []


def test_a_running_sync_of_a_paused_application_is_waited_for(
    cluster: Cluster, tmp_path: Path
) -> None:
    """A pause does not stop a sync that runs: it can make the claim again from git (#7464)."""
    cluster.operation_phase = "Running"

    _move(tmp_path)

    # A retrying operation has `finishedAt` between its attempts, so the run ends it (#7485).
    ends = [
        step
        for name in PAUSE
        for step in (f"patch application {name} terminate", f"wait application/{name}")
    ]
    first = cluster.changes.index(ends[0])
    assert cluster.changes[first : first + 6] == ends
    assert first > cluster.changes.index(_pause(False, PAUSE)[-1])
    second = cluster.changes.index(ends[0], first + 1)
    assert cluster.changes[second : second + 6] == ends
    assert second > cluster.changes.index("pv-migrate")
    assert second < cluster.changes.index("delete pvc grafana")


def test_a_sync_that_ends_by_itself_during_the_wait_lets_the_move_go_on(
    cluster: Cluster, tmp_path: Path
) -> None:
    cluster.operation_phase = "Running"
    cluster.operation_ends_alone = True

    result = _move(tmp_path)

    assert result.new_volume == NEW_VOLUME
    assert cluster.changes[-3:] == _pause(True, ("grafana", "cluster", "bootstrap"))


def test_no_running_sync_means_no_wait(cluster: Cluster, tmp_path: Path) -> None:
    _move(tmp_path)

    assert not any(change.startswith("wait application/") for change in cluster.changes)


def test_a_sync_that_does_not_end_undoes_the_move(cluster: Cluster, tmp_path: Path) -> None:
    cluster.operation_phase = "Running"
    cluster.operation_never_ends = True

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    assert not isinstance(failed.value, VolumeMoveStrandedError)
    assert cluster.changes[-3:] == _pause(True, ("grafana", "cluster", "bootstrap"))
    assert "delete pvc grafana" not in cluster.changes


# ── Refusals: nothing changes ──────────────────────────────────────────────


def _not_bound(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.claim_phase = "Pending"
    return {}, MESSAGES.k8s.volume_move_claim_not_bound.format(
        namespace=NAMESPACE, claim=CLAIM, phase="Pending"
    )


def _on_a_worker(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.volume_node = WORKER_A
    return {}, MESSAGES.k8s.volume_move_not_on_control_plane.format(
        volume=OLD_VOLUME, node=WORKER_A
    )


def _target_on_the_control_plane(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.volume_node = WORKER_A
    return {"to_node": CONTROL_PLANE}, MESSAGES.k8s.volume_move_target_control_plane.format(
        node=CONTROL_PLANE
    )


def _target_is_the_source(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.volume_node = WORKER_A
    return {"to_node": WORKER_A}, MESSAGES.k8s.volume_move_target_is_source.format(
        volume=OLD_VOLUME, node=WORKER_A
    )


def _unknown_target(cluster: Cluster) -> tuple[dict[str, Any], str]:
    return {"to_node": "worker-z"}, MESSAGES.k8s.volume_move_unknown_node.format(node="worker-z")


def _deletes_claims_on_scale_down(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.workload_kind = "StatefulSet"
    cluster.when_scaled = "Delete"
    return {}, MESSAGES.k8s.volume_move_retention_delete.format(name=CLAIM, claim=CLAIM)


def _leftovers(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.leftovers = ("persistentvolumeclaim/grafana-move",)
    return {}, MESSAGES.k8s.volume_move_leftovers.format(names="persistentvolumeclaim/grafana-move")


def _no_pv_migrate(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.pv_migrate_installed = False
    return {}, MESSAGES.k8s.volume_move_no_pv_migrate


def _restricted_without_fs_group(cluster: Cluster) -> tuple[dict[str, Any], str]:
    """pv-migrate --non-root keeps no owner, so the workload reads the copy only through its
    fsGroup (#7449, #7451)."""
    cluster.pod_security = "restricted"
    cluster.fs_group = None
    return {"storage_class": LONGHORN}, MESSAGES.k8s.volume_move_restricted_no_fs_group.format(
        namespace=NAMESPACE, workload="deployment/grafana"
    )


def _restricted_on_local_path(cluster: Cluster) -> tuple[dict[str, Any], str]:
    """The kubelet gives no fsGroup to the files of a local-path volume."""
    cluster.pod_security = "restricted"
    return {}, MESSAGES.k8s.volume_move_restricted_class.format(
        namespace=NAMESPACE, storage_class="local-path"
    )


def _restricted_on_a_driver_without_fs_group(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.pod_security = "restricted"
    cluster.csi_drivers = {LONGHORN_DRIVER: "None"}
    return {"storage_class": LONGHORN}, MESSAGES.k8s.volume_move_restricted_class.format(
        namespace=NAMESPACE, storage_class=LONGHORN
    )


def _no_pod_mounts_the_claim(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.replicas = 0
    return {}, MESSAGES.k8s.volume_move_no_pods.format(namespace=NAMESPACE, claim=CLAIM)


def _claim_missing(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.claim_exists = False
    return {}, MESSAGES.k8s.volume_move_claim_missing.format(namespace=NAMESPACE, claim=CLAIM)


def _owned_by_a_job(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.owner_kind = "Job"
    return {}, MESSAGES.k8s.volume_move_unsupported_owner.format(pod=POD, owner="Job backup")


def _unknown_application(cluster: Cluster) -> tuple[dict[str, Any], str]:
    cluster.known_applications = ("bootstrap", "cluster")
    return {}, MESSAGES.k8s.volume_move_unknown_application.format(
        application="grafana", namespace="argocd"
    )


def _bad_size(cluster: Cluster) -> tuple[dict[str, Any], str]:
    return {"size": "lots"}, MESSAGES.k8s.volume_move_bad_size.format(size="lots")


def _smaller_size(cluster: Cluster) -> tuple[dict[str, Any], str]:
    return {"size": "1Gi"}, MESSAGES.k8s.volume_move_smaller_size.format(size="1Gi", old="5Gi")


def _unknown_access_mode(cluster: Cluster) -> tuple[dict[str, Any], str]:
    return {"access_mode": "ReadWriteSome"}, MESSAGES.k8s.volume_move_unknown_access_mode.format(
        access_mode="ReadWriteSome",
        modes="ReadWriteOnce, ReadOnlyMany, ReadWriteMany, ReadWriteOncePod",
    )


def _unknown_storage_class(cluster: Cluster) -> tuple[dict[str, Any], str]:
    return {"storage_class": "fast"}, MESSAGES.k8s.volume_move_unknown_storage_class.format(
        storage_class="fast"
    )


def _target_without_the_driver(cluster: Cluster) -> tuple[dict[str, Any], str]:
    return (
        {"storage_class": LONGHORN, "to_node": WORKER_B},
        MESSAGES.k8s.volume_move_target_no_driver.format(
            node=WORKER_B, storage_class=LONGHORN, driver=LONGHORN_DRIVER
        ),
    )


def _no_worker_has_the_driver(cluster: Cluster) -> tuple[dict[str, Any], str]:
    """No worker node lists the driver, and no node has its label, so the plan stops at the
    target and adds no placement problem of a template that a node without the driver matches."""
    cluster.csi_nodes = {CONTROL_PLANE: (LONGHORN_DRIVER,), WORKER_A: (), WORKER_B: ()}
    cluster.node_labels = {}
    return {"storage_class": LONGHORN}, MESSAGES.k8s.volume_move_no_target_for_class.format(
        storage_class=LONGHORN
    )


@pytest.mark.parametrize(
    "precondition",
    [
        _bad_size,
        _smaller_size,
        _unknown_access_mode,
        _unknown_storage_class,
        _target_without_the_driver,
        _no_worker_has_the_driver,
        _claim_missing,
        _owned_by_a_job,
        _unknown_application,
        _not_bound,
        _on_a_worker,
        _target_on_the_control_plane,
        _target_is_the_source,
        _unknown_target,
        _deletes_claims_on_scale_down,
        _leftovers,
        _no_pod_mounts_the_claim,
        _no_pv_migrate,
        _restricted_without_fs_group,
        _restricted_on_local_path,
        _restricted_on_a_driver_without_fs_group,
    ],
)
def test_a_move_that_cannot_run_safely_is_refused_and_changes_nothing(
    cluster: Cluster, precondition: Any
) -> None:
    options, problem = precondition(cluster)

    with pytest.raises(VolumeMoveRefusedError) as refused:
        _plan(**options)

    assert (refused.value.problems, refused.value.error_code, refused.value.exit_code) == (
        (problem,),
        "K8S_VOLUME_MOVE_REFUSED",
        1,
    )
    assert cluster.changes == []


# ── A full move ────────────────────────────────────────────────────────────


def test_a_move_copies_with_pv_migrate_rebinds_the_claim_and_resumes_argo_cd(
    cluster: Cluster, process_fake: ProcessFake, tmp_path: Path
) -> None:
    result = _move(tmp_path)

    assert cluster.changes == [
        *BEFORE_COPY,
        "pv-migrate",
        "patch pv pvc-new reclaim=Retain",
        "patch pv pvc-old reclaim=Retain",
        "delete pvc grafana",
        "delete pvc grafana-move",
        "patch pv pvc-new claimRef=monitoring/grafana",
        "create PersistentVolumeClaim grafana",
        "annotate pvc grafana",
        "scale deployment/grafana --replicas=1",
        *_pause(True, ("grafana", "cluster", "bootstrap")),
    ]
    assert result.new_volume == NEW_VOLUME
    assert json.loads(result.saved_claim.read_text(encoding="utf-8")) == _claim_object()


def test_the_claim_is_made_again_without_its_last_applied_configuration_then_gets_it_back(
    cluster: Cluster, process_fake: ProcessFake, tmp_path: Path
) -> None:
    _move(tmp_path)

    assert cluster.created[-1] == {
        "apiVersion": "v1",
        "kind": "PersistentVolumeClaim",
        "metadata": {
            "name": CLAIM,
            "namespace": NAMESPACE,
            "labels": {
                "app.kubernetes.io/instance": "grafana",
                "app.kubernetes.io/name": "grafana",
            },
            "annotations": {
                "argocd.argoproj.io/sync-options": "Prune=false,Delete=false",
                TRACKING: "grafana:/PersistentVolumeClaim:monitoring/grafana",
            },
        },
        "spec": {
            "accessModes": ["ReadWriteOnce"],
            "resources": {"requests": {"storage": "5Gi"}},
            "storageClassName": "local-path",
            "volumeMode": "Filesystem",
            "volumeName": NEW_VOLUME,
        },
    }
    annotate = next(call.argv for call in process_fake.calls if "annotate" in call.argv)
    assert annotate[-1] == f"kubectl.kubernetes.io/last-applied-configuration={LAST_APPLIED}"


def test_the_copy_runs_pv_migrate_from_the_old_claim_to_the_move_claim(
    cluster: Cluster, tmp_path: Path
) -> None:
    """pv-migrate copies with rsync over SSH from a pod with the old claim to a pod with the new
    claim, through a ClusterIP Service, and removes its pods itself (#7498)."""
    _move(tmp_path)

    [(argv, values)] = cluster.copies
    operation = argv[argv.index("--id") + 1]
    assert re.fullmatch(r"volume-move-[0-9a-f]{8}", operation)
    assert argv == [
        "pv-migrate",
        "--source-namespace",
        NAMESPACE,
        "--source",
        CLAIM,
        "--dest-namespace",
        NAMESPACE,
        "--dest",
        "grafana-move",
        "--strategies",
        "clusterip",
        "--id",
        operation,
        "--helm-timeout",
        "300s",
        "--helm-values",
        "-",
        "--show-progress-bar=false",
        "--source-context",
        CONTEXT,
        "--dest-context",
        CONTEXT,
    ]
    # The rsync pod mounts the new claim on the target node, so local-path binds the new volume
    # there. The sshd pod mounts the old claim on its node, which a cordon often marks (#5305).
    assert values == {
        "rsync": {"nodeSelector": {"kubernetes.io/hostname": WORKER_B}},
        "sshd": {
            "tolerations": [
                {"key": "example.com/dedicated", "operator": "Exists"},
                {
                    "key": "node.kubernetes.io/unschedulable",
                    "operator": "Exists",
                    "effect": "NoSchedule",
                },
            ]
        },
    }


def test_a_namespace_that_enforces_restricted_copies_with_non_root(
    cluster: Cluster, tmp_path: Path
) -> None:
    """pv-migrate --non-root sets the securityContext that Pod Security restricted asks for on
    its pods (#7449). As user 10000, rsync cannot chmod the root folder of the new volume, which
    root owns, so `-p` of `-a` failed with exit 23 on `.` in the live test of #7518: --no-perms
    makes rsync keep the mode of that folder and give each new file its source mode under the
    umask of the rsync pod."""
    cluster.pod_security = "restricted"

    plan = _plan(storage_class=LONGHORN)
    _move(tmp_path, storage_class=LONGHORN)

    assert plan.non_root
    [(argv, values)] = cluster.copies
    assert argv[-2:] == ["--non-root", "--rsync-extra-args=--no-perms"]
    assert values["rsync"] == {"nodeSelector": {"kubernetes.io/hostname": WORKER_A}}


def test_a_copy_as_root_keeps_the_modes_of_rsync_a(cluster: Cluster, tmp_path: Path) -> None:
    """As root, rsync -a sets the mode of each file and of the root folder of the new volume."""
    _move(tmp_path)

    [(argv, _values)] = cluster.copies
    assert not [arg for arg in argv if arg.startswith(("--non-root", "--rsync-extra-args"))]


def test_a_namespace_that_does_not_enforce_restricted_copies_as_root(cluster: Cluster) -> None:
    """A copy as root keeps the owner and the group of each file."""
    for level in ("privileged", "baseline", ""):
        cluster.pod_security = level
        assert not _plan().non_root


def test_the_plan_reads_no_class_of_a_move_that_copies_as_root(
    cluster: Cluster, process_fake: ProcessFake
) -> None:
    _plan()

    assert not any("storageclass" in call.argv for call in process_fake.calls)


# ── Failures before the point of no return: the move undoes its steps ──────


def test_a_failed_copy_undoes_every_step(cluster: Cluster, tmp_path: Path) -> None:
    """pv-migrate removes its own pods when it fails, so the undo starts with the workload."""
    cluster.copy_fails = True

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    assert not isinstance(failed.value, VolumeMoveStrandedError)
    assert cluster.changes == [*BEFORE_COPY, "pv-migrate", *UNDO_AFTER_COPY]
    assert (failed.value.error_code, failed.value.undo_failures) == ("K8S_VOLUME_MOVE_FAILED", ())
    assert cluster.claim_volume == OLD_VOLUME


def test_a_failed_copy_names_the_end_of_the_output_of_pv_migrate(
    cluster: Cluster, tmp_path: Path
) -> None:
    cluster.copy_fails = True

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    assert "rsync job failed with exit code 23" in str(failed.value)
    assert "rsync progress line 0\n" not in str(failed.value)


def test_a_failed_copy_keeps_the_reason_block(cluster: Cluster, tmp_path: Path) -> None:
    """pv-migrate writes the reason of a failed strategy before the pod states, further back than
    the 400 characters of the tail, so the error keeps the block and the last line (#9333)."""
    cluster.copy_fails = True
    cluster.copy_failure = PV_MIGRATE_FAILURE
    assert (
        len(PV_MIGRATE_FAILURE) - PV_MIGRATE_FAILURE.index(PV_MIGRATE_REASON_HEADER)
        > DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS
    )

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    message = str(failed.value)
    assert PV_MIGRATE_REASON_HEADER in message
    assert PV_MIGRATE_REASON_LINE in message
    assert PV_MIGRATE_LAST_LINE in message
    assert "12:10:44 INF 🚀 Starting the migration" not in message


def test_a_failed_copy_saves_the_full_output(cluster: Cluster, tmp_path: Path) -> None:
    """The error names a file of the move save directory that holds every line of the output."""
    cluster.copy_fails = True
    cluster.copy_failure = PV_MIGRATE_FAILURE

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    [path] = list(tmp_path.glob("*.log"))
    assert path.name.startswith(f"{NAMESPACE}-{CLAIM}-pv-migrate-copy-")
    assert path.read_text(encoding="utf-8") == PV_MIGRATE_FAILURE
    assert str(path) in str(failed.value)


def test_a_failed_copy_without_a_reason_block_keeps_the_tail(
    cluster: Cluster, tmp_path: Path
) -> None:
    """An output with no reason block keeps the last characters of the output, and its file holds
    the whole output."""
    cluster.copy_fails = True
    output = "".join(f"rsync progress line {n}\n" for n in range(40))
    output += "rsync job failed with exit code 23"

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    assert output[-DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS:] in str(failed.value)
    [path] = list(tmp_path.glob("*.log"))
    assert path.read_text(encoding="utf-8") == output


def test_a_failed_copy_that_cannot_save_the_output_keeps_the_reason(
    cluster: Cluster, tmp_path: Path
) -> None:
    """A write failure keeps the reason block in the error and names the path and the reason."""
    cluster.copy_fails = True
    cluster.copy_failure = PV_MIGRATE_FAILURE
    (tmp_path / "a-file").write_text("", encoding="utf-8")
    progress: list[str] = []

    with pytest.raises(VolumeMoveError) as failed:
        run_volume_move(
            _plan(),
            context=CONTEXT,
            save_dir=tmp_path / "a-file" / "k8s",
            progress=progress.append,
        )

    [(argv, _values)] = cluster.copies
    operation = argv[argv.index("--id") + 1]
    path = tmp_path / "a-file" / "k8s" / f"{NAMESPACE}-{CLAIM}-pv-migrate-copy-{operation}.log"
    message = str(failed.value)
    assert PV_MIGRATE_REASON_HEADER in message
    assert PV_MIGRATE_LAST_LINE in message
    assert f"The full output could not be saved to {path}: " in message


def test_a_non_tail_failure_keeps_the_start(cluster: Cluster, tmp_path: Path) -> None:
    """A kubectl request keeps the start of a long error output, because its reason comes first."""
    cluster.failing = frozenset({"create PersistentVolumeClaim grafana-move"})
    cluster.failure_detail = "".join(f"admission webhook denied request {n}\n" for n in range(40))
    output = cluster.failure_detail.strip()

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    message = str(failed.value)
    assert f"`kubectl create` exited 1: {output[:DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS]}" in message
    assert output[-DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS:] not in message


@pytest.mark.parametrize("stop", ["interrupt_copy", "copy_times_out"])
def test_a_copy_that_the_run_stops_removes_the_objects_of_pv_migrate_first(
    cluster: Cluster, tmp_path: Path, stop: str
) -> None:
    """pv-migrate has no time to remove its pods when the run stops it, and its rsync pod would
    hold the move claim."""
    setattr(cluster, stop, True)

    with pytest.raises(VolumeMoveError) as raised:
        _move(tmp_path)

    [(argv, _values)] = cluster.copies
    operation = argv[argv.index("--id") + 1]
    assert raised.value.error_code == "K8S_VOLUME_MOVE_FAILED"
    assert cluster.changes == [
        *BEFORE_COPY,
        "pv-migrate",
        f"pv-migrate cleanup {operation}",
        *UNDO_AFTER_COPY,
    ]
    assert raised.value.undone[0] == MESSAGES.k8s.volume_move_undo_cleanup.format(
        operation=operation
    )


def test_the_cleanup_of_pv_migrate_names_the_operation_and_the_namespace(
    cluster: Cluster, process_fake: ProcessFake, tmp_path: Path
) -> None:
    cluster.interrupt_copy = True

    with pytest.raises(VolumeMoveError) as raised:
        _move(tmp_path)

    assert raised.value.error_code == "K8S_VOLUME_MOVE_FAILED"
    [(copy, _values)] = cluster.copies
    operation = copy[copy.index("--id") + 1]
    cleanup = next(
        call.argv for call in process_fake.calls if call.argv[:2] == ("pv-migrate", "cleanup")
    )
    assert list(cleanup) == [
        "pv-migrate",
        "cleanup",
        operation,
        "--namespace",
        NAMESPACE,
        "--force",
        "--context",
        CONTEXT,
    ]


def test_a_failed_request_is_undone_as_if_it_made_its_change(
    cluster: Cluster, tmp_path: Path
) -> None:
    cluster.failing = frozenset({"create PersistentVolumeClaim grafana-move"})

    with pytest.raises(VolumeMoveError) as raised:
        _move(tmp_path)
    assert raised.value.error_code == "K8S_VOLUME_MOVE_FAILED"

    assert cluster.changes == [
        *_pause(False, PAUSE),
        "create PersistentVolumeClaim grafana-move",
        "delete pvc grafana-move",
        *_pause(True, ("grafana", "cluster", "bootstrap")),
    ]


def test_an_undo_deletes_the_volume_that_a_class_binds_before_the_copy(
    cluster: Cluster, tmp_path: Path
) -> None:
    """A class such as `longhorn` binds the temporary claim at once and keeps its volume after a
    delete (reclaim policy Retain), so the undo sets that volume to Delete first (#7416)."""
    cluster.move_claim_volume = NEW_VOLUME
    cluster.failing = frozenset({"scale deployment/grafana --replicas=0"})

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    assert failed.value.error_code == "K8S_VOLUME_MOVE_FAILED"
    scaled = cluster.changes.index("scale deployment/grafana --replicas=0")
    assert cluster.changes[scaled + 1 :] == UNDO_AFTER_COPY


def test_an_undo_sets_a_late_volume_with_the_move_claim_uid_to_delete(
    cluster: Cluster, tmp_path: Path
) -> None:
    """When `<claim>-move` had no `spec.volumeName` yet and a PersistentVolume with the move claim
    UID appears after deleting `<claim>-move`, undo sets that volume to Delete (#7452)."""
    cluster.failing = frozenset({"scale deployment/grafana --replicas=0"})
    cluster.late_volumes = [
        [
            {
                "metadata": {"name": "pvc-other"},
                "spec": {
                    "claimRef": {"uid": "different-uid"},
                    "persistentVolumeReclaimPolicy": "Retain",
                },
            },
            {
                "metadata": {"name": "pvc-late"},
                "spec": {
                    "claimRef": {"uid": cluster.move_claim_uid},
                    "persistentVolumeReclaimPolicy": "Retain",
                },
            },
        ]
    ]

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    assert failed.value.error_code == "K8S_VOLUME_MOVE_FAILED"
    discarded = cluster.changes.index("delete pvc grafana-move")
    assert cluster.changes[discarded + 1] == "patch pv pvc-late reclaim=Delete"
    assert not any("pvc-other" in change for change in cluster.changes)


def test_an_undo_waits_within_bound_for_a_late_volume(
    cluster: Cluster, clock: ClockFake, tmp_path: Path
) -> None:
    """When no volume carries the move claim UID on the first read after delete and one appears
    within the bounded wait, undo polls and patches it to Delete before returning (#7452)."""
    cluster.failing = frozenset({"scale deployment/grafana --replicas=0"})
    cluster.late_volumes = [
        [],
        [
            {
                "metadata": {"name": "pvc-late"},
                "spec": {
                    "claimRef": {"uid": cluster.move_claim_uid},
                    "persistentVolumeReclaimPolicy": "Retain",
                },
            }
        ],
    ]

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    assert failed.value.error_code == "K8S_VOLUME_MOVE_FAILED"
    discarded = cluster.changes.index("delete pvc grafana-move")
    assert cluster.changes[discarded + 1] == "patch pv pvc-late reclaim=Delete"
    assert clock.waits != []


def test_an_undo_stops_waiting_when_no_late_volume_appears(
    cluster: Cluster, clock: ClockFake, tmp_path: Path
) -> None:
    """When `<claim>-move` had a UID and no `spec.volumeName`, undo stops polling once the wait
    bound elapses and finishes the remaining undo steps (#7452)."""
    cluster.failing = frozenset({"scale deployment/grafana --replicas=0"})

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    assert failed.value.error_code == "K8S_VOLUME_MOVE_FAILED"
    assert not any(change.startswith("patch pv ") for change in cluster.changes)
    assert clock.waits != []


def test_an_undo_step_that_fails_is_reported_and_the_others_still_run(
    cluster: Cluster, tmp_path: Path
) -> None:
    cluster.copy_fails = True
    cluster.failing = frozenset({"scale deployment/grafana --replicas=1"})

    with pytest.raises(VolumeMoveError) as failed:
        _move(tmp_path)

    assert cluster.changes == [*BEFORE_COPY, "pv-migrate", *UNDO_AFTER_COPY]
    assert [failure.split(":")[0] for failure in failed.value.undo_failures] == [
        MESSAGES.k8s.volume_move_undo_scale.format(workload="deployment/grafana", replicas=1)
    ]


# ── Failures after the point of no return: Argo CD stays paused ────────────


def test_a_failure_after_the_old_claim_is_deleted_leaves_argo_cd_paused(
    cluster: Cluster, tmp_path: Path
) -> None:
    cluster.failing = frozenset({"create PersistentVolumeClaim grafana"})

    with pytest.raises(VolumeMoveStrandedError) as stranded:
        _move(tmp_path)

    assert cluster.changes[-4:] == [
        "delete pvc grafana",
        "delete pvc grafana-move",
        "patch pv pvc-new claimRef=monitoring/grafana",
        "create PersistentVolumeClaim grafana",
    ]
    assert not any(change.endswith("enabled=true") for change in cluster.changes)
    error = stranded.value
    assert (error.error_code, error.paused, error.old_volume, error.new_volume) == (
        "K8S_VOLUME_MOVE_STRANDED",
        PAUSE,
        OLD_VOLUME,
        NEW_VOLUME,
    )
    assert error.remaining == describe_volume_move(PLAN)[8:]
    assert json.loads(error.saved_claim.read_text(encoding="utf-8")) == _claim_object()


def test_a_pod_off_the_target_node_after_the_move_leaves_argo_cd_paused(
    cluster: Cluster, tmp_path: Path
) -> None:
    cluster.restarted_on = WORKER_A

    with pytest.raises(VolumeMoveStrandedError) as stranded:
        _move(tmp_path)

    assert stranded.value.remaining == describe_volume_move(PLAN)[9:]
    assert cluster.changes[-1] == "scale deployment/grafana --replicas=1"


# ── The dry run ────────────────────────────────────────────────────────────


def test_the_dry_run_makes_no_request_and_lists_the_writes_in_order(
    process_fake: ProcessFake,
) -> None:
    requests = dry_run_volume_move(NAMESPACE, CLAIM, parents=PARENTS, context=CONTEXT)

    assert process_fake.calls == []
    argvs = [request.argv for request in requests]

    def first(*words: str) -> int:
        return next(
            index
            for index, argv in enumerate(argvs)
            if all(any(word in token for token in argv) for word in words)
        )

    order = [
        first("get", "pvc", "--ignore-not-found", "-o", "json"),
        first("get", "namespace", NAMESPACE),
        first("patch", "application", '"enabled": false'),
        first("scale", "--replicas=0"),
        first("pv-migrate", "clusterip"),
        first("get", "pvc", f"{CLAIM}-move", "jsonpath"),
        first("patch", "pv", "<new-volume>", "Retain"),
        first("delete", "pvc", f"{CLAIM}-move") - 1,
        first("patch", "pv", "claimRef"),
        first("annotate", "pvc", "last-applied-configuration"),
        first("patch", "application", '"enabled": true'),
    ]
    assert order == sorted(order)
    assert argvs[order[7]][3:6] == ("delete", "pvc", CLAIM)
    assert {argv[:3] for argv in argvs if argv[0] != "pv-migrate"} == {
        ("kubectl", "--context", CONTEXT)
    }


def test_the_dry_run_shows_the_copy_as_root_and_with_non_root(process_fake: ProcessFake) -> None:
    requests = dry_run_volume_move(NAMESPACE, CLAIM, parents=PARENTS, context=CONTEXT)

    copies = [request for request in requests if request.argv[0] == "pv-migrate"]
    assert [("--non-root" in request.argv, bool(request.condition)) for request in copies] == [
        (False, True),
        (True, True),
    ]
    assert json.loads(copies[0].stdin or "{}")["rsync"] == {
        "nodeSelector": {"kubernetes.io/hostname": "<target-hostname>"}
    }
    # A move that keeps the class reads that class only for a copy with --non-root.
    assert [r.condition for r in requests if r.argv[3:5] == ("get", "storageclass")] == [
        "the namespace enforces Pod Security restricted"
    ]
    assert not any(
        json.loads(request.stdin)["kind"] in ("Pod", "NetworkPolicy")
        for request in requests
        if request.argv[0] == "kubectl" and request.stdin
    )
    assert process_fake.calls == []


# The requests of a class change, in order, as the dry run lists them (#9352). The placement check
# adds none: it reads the nodes, the workloads and the CSI objects that the plan reads already.
_COPY_ARGS = (
    "--source",
    CLAIM,
    "--dest-namespace",
    NAMESPACE,
    "--dest",
    f"{CLAIM}-move",
    "--strategies",
    "clusterip",
    "--id",
    "<operation>",
    "--helm-timeout",
    "300s",
    "--helm-values",
    "-",
    "--show-progress-bar=false",
    "--source-context",
    CONTEXT,
    "--dest-context",
    CONTEXT,
)
_CLAIM_REF = (
    '{"spec": {"claimRef": {"name": "grafana", "namespace": "monitoring", "uid": null, '
    '"resourceVersion": null}}}'
)
_PAUSE_OFF = '{"spec": {"syncPolicy": {"automated": {"enabled": false}}}}'
_PAUSE_ON = '{"spec": {"syncPolicy": {"automated": {"enabled": true}}}}'
_TERMINATE = '{"status": {"operationState": {"phase": "Terminating"}}}'
_RETAIN = '{"spec": {"persistentVolumeReclaimPolicy": "Retain"}}'
_OPERATION_PHASE = "jsonpath={.status.operationState.phase}"
_OPERATION_ENDS = "--for=jsonpath={.status.operationState.phase}=Failed"
CLASS_CHANGE_REQUESTS = (
    ("get", "pvc", CLAIM, "-n", NAMESPACE, "--ignore-not-found", "-o", "json"),
    ("get", "pv", "<old-volume>", "-o", "json"),
    ("get", "nodes", "-o", "json"),
    ("get", "pods", "-n", NAMESPACE, "-o", "json"),
    ("get", "replicaset", "<replicaset>", "-n", NAMESPACE, "-o", "json"),
    ("get", "<kind>", "<workload>", "-n", NAMESPACE, "-o", "json"),
    ("get", "pvc", f"{CLAIM}-move", "-n", NAMESPACE, "--ignore-not-found", "-o", "name"),
    ("get", "namespace", NAMESPACE, "-o", "json"),
    ("get", "storageclass", LONGHORN, "--ignore-not-found", "-o", "json"),
    ("get", "csidriver", "<provisioner>", "--ignore-not-found", "-o", "json"),
    ("get", "csinodes", "-o", "json"),
    ("get", "--raw", "/api/v1/nodes/<worker-node>/proxy/stats/summary"),
    ("get", "applications", "-n", "argocd", "-o", "json"),
    ("get", "applicationset", "<applicationset>", "-n", "argocd", "-o", "json"),
    ("patch", "application", "<application>", "-n", "argocd", "--type", "merge", "-p", _PAUSE_OFF),
    ("get", "application", "<application>", "-n", "argocd", "-o", _OPERATION_PHASE),
    ("patch", "application", "<application>", "-n", "argocd", "--type", "merge", "-p", _TERMINATE),
    ("wait", "application/<application>", "-n", "argocd", _OPERATION_ENDS, "--timeout=600s"),
    ("create", "-f", "-", "-o", "name"),
    ("scale", "<kind>/<workload>", "-n", NAMESPACE, "--replicas=0"),
    ("wait", "pod/<pod>", "-n", NAMESPACE, "--for=delete", "--timeout=300s"),
    _COPY_ARGS,
    (*_COPY_ARGS, "--non-root", "--rsync-extra-args=--no-perms"),
    ("get", "pvc", f"{CLAIM}-move", "-n", NAMESPACE, "-o", "jsonpath={.spec.volumeName}"),
    ("get", "pv", "<new-volume>", "-o", "jsonpath={.spec.persistentVolumeReclaimPolicy}"),
    ("patch", "pv", "<new-volume>", "--type", "merge", "-p", _RETAIN),
    ("patch", "pv", "<old-volume>", "--type", "merge", "-p", _RETAIN),
    ("get", "application", "<application>", "-n", "argocd", "-o", _OPERATION_PHASE),
    ("patch", "application", "<application>", "-n", "argocd", "--type", "merge", "-p", _TERMINATE),
    ("wait", "application/<application>", "-n", "argocd", _OPERATION_ENDS, "--timeout=600s"),
    ("get", "pvc", CLAIM, "-n", NAMESPACE, "-o", "json"),
    ("get", "pods", "-n", NAMESPACE, "-o", "json"),
    (
        "delete",
        "pod",
        "<ended pod>",
        "-n",
        NAMESPACE,
        "--wait=true",
        "--timeout=300s",
        "--ignore-not-found",
    ),
    ("delete", "pvc", CLAIM, "-n", NAMESPACE, "--wait=true", "--timeout=300s"),
    ("delete", "pvc", f"{CLAIM}-move", "-n", NAMESPACE, "--wait=true", "--timeout=300s"),
    ("patch", "pv", "<new-volume>", "--type", "merge", "-p", _CLAIM_REF),
    ("create", "-f", "-", "-o", "name"),
    (
        "annotate",
        "pvc",
        CLAIM,
        "-n",
        NAMESPACE,
        "--overwrite",
        "kubectl.kubernetes.io/last-applied-configuration=<saved last-applied configuration>",
    ),
    (
        "wait",
        f"pvc/{CLAIM}",
        "-n",
        NAMESPACE,
        "--for=jsonpath={.status.phase}=Bound",
        "--timeout=300s",
    ),
    ("scale", "<kind>/<workload>", "-n", NAMESPACE, "--replicas=<replicas>"),
    (
        "wait",
        "<kind>/<workload>",
        "-n",
        NAMESPACE,
        "--for=jsonpath={.status.readyReplicas}=<replicas>",
        "--timeout=600s",
    ),
    ("get", "pods", "-n", NAMESPACE, "-o", "json"),
    ("patch", "application", "<application>", "-n", "argocd", "--type", "merge", "-p", _PAUSE_ON),
)


def test_the_dry_run_of_a_class_change_makes_the_same_requests(
    process_fake: ProcessFake,
) -> None:
    requests = dry_run_volume_move(
        NAMESPACE, CLAIM, parents=PARENTS, storage_class=LONGHORN, context=CONTEXT
    )

    assert process_fake.calls == []
    assert [request.argv[3:] for request in requests] == list(CLASS_CHANGE_REQUESTS)


def test_the_dry_run_of_a_class_change_reads_the_class_and_its_nodes_first(
    process_fake: ProcessFake,
) -> None:
    requests = dry_run_volume_move(
        NAMESPACE, CLAIM, parents=PARENTS, storage_class=LONGHORN, context=CONTEXT
    )

    assert process_fake.calls == []
    reads = [request.argv[3:5] for request in requests if request.argv[3] == "get"]
    order = [
        reads.index(("get", "storageclass")),
        reads.index(("get", "csidriver")),
        reads.index(("get", "csinodes")),
        reads.index(("get", "--raw")),
    ]
    assert order == sorted(order)
    claims = [
        json.loads(request.stdin)
        for request in requests
        if request.argv[0] == "kubectl"
        and request.stdin
        and '"PersistentVolumeClaim"' in request.stdin
    ]
    assert [claim["spec"]["storageClassName"] for claim in claims] == [LONGHORN, LONGHORN]


# ── The command ────────────────────────────────────────────────────────────


def test_move_plan_prints_the_steps_and_changes_nothing(cli: Any, cluster: Cluster) -> None:
    result = cli("k8s", "volume", "move", "monitoring/grafana", "--plan", "--context", CONTEXT)

    assert result.exit_code == 0, result.output
    assert MESSAGES.k8s.volume_move_plan_heading.format(namespace=NAMESPACE, claim=CLAIM) in (
        result.output
    )
    assert (
        "7. " + MESSAGES.k8s.volume_move_step_delete_claim.format(namespace=NAMESPACE, claim=CLAIM)
        in result.output
    )
    assert " ".join(MESSAGES.k8s.volume_move_plan_copy_root.split()) in " ".join(
        result.output.split()
    )
    assert cluster.changes == []


def test_move_plan_in_a_restricted_namespace_says_that_the_copy_keeps_no_owner(
    cli: Any, cluster: Cluster
) -> None:
    cluster.pod_security = "restricted"

    result = cli(
        "k8s",
        "volume",
        "move",
        "monitoring/grafana",
        "--storage-class",
        LONGHORN,
        "--plan",
        "--context",
        CONTEXT,
    )

    assert result.exit_code == 0, result.output
    line = MESSAGES.k8s.volume_move_plan_copy_non_root.format(namespace=NAMESPACE)
    assert " ".join(line.split()) in " ".join(result.output.split())
    assert cluster.changes == []


def test_move_plan_of_a_class_change_prints_the_two_classes(cli: Any, cluster: Cluster) -> None:
    result = cli(
        "k8s",
        "volume",
        "move",
        "monitoring/grafana",
        "--storage-class",
        LONGHORN,
        "--plan",
        "--context",
        CONTEXT,
    )

    assert result.exit_code == 0, result.output
    m = MESSAGES.k8s
    output = " ".join(result.output.split())
    for line in (
        m.volume_move_plan_claim.format(
            volume=OLD_VOLUME,
            size="5Gi",
            storage_class="local-path",
            node=CONTROL_PLANE,
            policy="Delete",
        ),
        m.volume_move_plan_target.format(
            node=WORKER_A, free=format_bytes(FREE_BYTES[WORKER_A]), storage_class=LONGHORN
        ),
    ):
        assert " ".join(line.split()) in output
    assert cluster.changes == []


def test_move_plan_of_a_size_change_prints_the_two_sizes(cli: Any, cluster: Cluster) -> None:
    result = cli(
        "k8s",
        "volume",
        "move",
        "monitoring/grafana",
        "--storage-class",
        LONGHORN,
        "--size",
        "10Gi",
        "--plan",
        "--context",
        CONTEXT,
    )

    assert result.exit_code == 0, result.output
    line = MESSAGES.k8s.volume_move_plan_size.format(old="5Gi", new="10Gi")
    assert " ".join(line.split()) in " ".join(result.output.split())
    assert cluster.changes == []


def test_move_plan_of_an_access_mode_change_prints_the_two_modes(
    cli: Any, cluster: Cluster
) -> None:
    result = cli(
        "k8s",
        "volume",
        "move",
        "monitoring/grafana",
        "--storage-class",
        LONGHORN,
        "--access-mode",
        "ReadWriteMany",
        "--plan",
        "--context",
        CONTEXT,
    )

    assert result.exit_code == 0, result.output
    line = MESSAGES.k8s.volume_move_plan_access_modes.format(
        old="ReadWriteOnce", new="ReadWriteMany"
    )
    assert " ".join(line.split()) in " ".join(result.output.split())
    assert cluster.changes == []


def test_move_of_a_class_change_names_the_class_when_done(cli: Any, cluster: Cluster) -> None:
    result = cli(
        "k8s", "volume", "move", "monitoring/grafana", "--storage-class", LONGHORN, "-c", CONTEXT
    )

    assert result.exit_code == 0, result.output
    done = MESSAGES.k8s.volume_move_done_class.format(
        namespace=NAMESPACE, claim=CLAIM, storage_class=LONGHORN
    )
    assert " ".join(done.split()) in " ".join(result.output.split())


def test_move_dry_run_prints_the_requests_and_makes_none(
    cli: Any, process_fake: ProcessFake
) -> None:
    result = cli("k8s", "volume", "move", "monitoring/grafana", "--dry-run", "--context", CONTEXT)

    assert result.exit_code == 0, result.output
    assert MESSAGES.k8s.volume_move_dry_run_heading in result.output
    assert "kubectl --context test-ctx delete pvc grafana -n monitoring" in result.output
    assert process_fake.calls == []


def test_move_prints_the_old_volume_to_delete_later(cli: Any, cluster: Cluster) -> None:
    result = cli("k8s", "volume", "move", "monitoring/grafana", "--context", CONTEXT)

    assert result.exit_code == 0, result.output
    assert (
        MESSAGES.k8s.volume_move_done.format(namespace=NAMESPACE, claim=CLAIM, node=WORKER_B)
        in result.output
    )
    assert (
        "kubectl --context test-ctx patch pv pvc-old -p "
        '\'{"spec": {"persistentVolumeReclaimPolicy": "Delete"}}\''
    ) in result.output


def test_move_refusal_names_each_problem_and_exits_1(cli: Any, cluster: Cluster) -> None:
    cluster.volume_node = WORKER_A

    result = cli("k8s", "volume", "move", "monitoring/grafana", "--context", CONTEXT)

    assert result.exit_code == 1
    assert (
        MESSAGES.k8s.volume_move_not_on_control_plane.format(volume=OLD_VOLUME, node=WORKER_A)
        in result.output
    )
    assert cluster.changes == []


def test_move_stranded_prints_the_saved_claim_and_the_paused_applications(
    cli: Any, cluster: Cluster
) -> None:
    cluster.failing = frozenset({"create PersistentVolumeClaim grafana"})

    result = cli("k8s", "volume", "move", "monitoring/grafana", "--context", CONTEXT)

    assert result.exit_code == 1
    assert (
        MESSAGES.k8s.volume_move_stranded_paused.format(
            applications="bootstrap, cluster, grafana", namespace=NAMESPACE, claim=CLAIM
        )
        in result.output
    )
    assert "Saved claim: " in result.output


def test_move_undone_prints_the_steps_it_undid(cli: Any, cluster: Cluster) -> None:
    cluster.copy_fails = True

    result = cli("k8s", "volume", "move", "monitoring/grafana", "--context", CONTEXT)

    assert result.exit_code == 1
    assert (
        MESSAGES.k8s.volume_move_undone_steps.format(
            steps="; ".join(
                [
                    MESSAGES.k8s.volume_move_undo_scale.format(
                        workload="deployment/grafana", replicas=1
                    ),
                    MESSAGES.k8s.volume_move_undo_discard.format(claim="grafana-move"),
                    *(
                        MESSAGES.k8s.volume_move_undo_resume.format(application=name)
                        for name in ("grafana", "cluster", "bootstrap")
                    ),
                ]
            )
        )
        in result.output
    )


def test_move_read_failure_exits_1_and_changes_nothing(cli: Any, cluster: Cluster) -> None:
    cluster.timeout_on = "nodes"

    result = cli("k8s", "volume", "move", "monitoring/grafana", "--plan", "--context", CONTEXT)

    assert result.exit_code == 1
    assert "did not end within" in result.output
    assert cluster.changes == []


@pytest.mark.parametrize("ref", ["grafana", "monitoring/grafana/extra", "Monitoring/grafana"])
def test_move_refuses_a_claim_that_is_not_namespace_slash_claim(
    cli: Any, process_fake: ProcessFake, ref: str
) -> None:
    result = cli("k8s", "volume", "move", ref, "--context", CONTEXT)

    assert result.exit_code == 2
    assert process_fake.calls == []


def _applicationset_owner(name: str = "service-workloads") -> list[dict[str, Any]]:
    return [
        {
            "apiVersion": "argoproj.io/v1alpha1",
            "kind": "ApplicationSet",
            "name": name,
            "controller": True,
        }
    ]


def test_applicationset_owned_application_without_pause_ignore_is_refused(
    cluster: Cluster,
) -> None:
    cluster.application_owners["grafana"] = _applicationset_owner()
    cluster.application_sets["service-workloads"] = [
        {"jsonPointers": ["/spec/source/kustomize/images"]}
    ]

    with pytest.raises(VolumeMoveRefusedError) as refused:
        _plan()

    assert (refused.value.error_code, refused.value.exit_code) == ("K8S_VOLUME_MOVE_REFUSED", 1)
    assert len(refused.value.problems) == 1
    problem = refused.value.problems[0]
    assert "service-workloads" in problem
    assert "grafana" in problem
    assert "/spec/syncPolicy" in problem
    assert "ignoreApplicationDifferences" in problem
    assert cluster.changes == []


@pytest.mark.parametrize(
    "entry",
    [
        {"jsonPointers": ["/spec"]},
        {"jsonPointers": ["/spec/syncPolicy"]},
        {"jsonPointers": ["/spec/syncPolicy/automated"]},
        {"jsonPointers": ["/spec/syncPolicy/automated/enabled"]},
        {"name": "grafana", "jsonPointers": ["/spec/syncPolicy"]},
    ],
)
def test_applicationset_owned_application_with_covering_ignore_is_allowed(
    cluster: Cluster, entry: dict[str, Any]
) -> None:
    cluster.application_owners["grafana"] = _applicationset_owner()
    cluster.application_sets["service-workloads"] = [entry]

    plan = _plan()

    assert plan == PLAN


@pytest.mark.parametrize(
    "entries",
    [
        [{"jsonPointers": ["/spec/syncPolicy2"]}],
        [{"jsonPointers": ["/spec/syncPolicy/automated/selfHeal"]}],
        [{"name": "loki", "jsonPointers": ["/spec/syncPolicy"]}],
        [],
    ],
)
def test_applicationset_owned_application_with_non_covering_ignore_is_refused(
    cluster: Cluster, entries: list[dict[str, Any]]
) -> None:
    cluster.application_owners["grafana"] = _applicationset_owner()
    cluster.application_sets["service-workloads"] = entries

    with pytest.raises(VolumeMoveRefusedError) as refused:
        _plan()

    assert "service-workloads" in refused.value.problems[0]
    assert "/spec/syncPolicy" in refused.value.problems[0]
    assert cluster.changes == []


def test_applicationset_is_not_read_when_no_application_has_an_applicationset_owner(
    cluster: Cluster, process_fake: ProcessFake
) -> None:
    plan = _plan()

    assert plan == PLAN
    assert not any("applicationset" in call.argv for call in process_fake.calls)


def test_dry_run_lists_the_conditional_applicationset_read(process_fake: ProcessFake) -> None:
    requests = dry_run_volume_move(NAMESPACE, CLAIM, parents=PARENTS, context=CONTEXT)

    assert process_fake.calls == []
    reads = [r for r in requests if r.argv[3:5] == ("get", "applicationset")]
    assert len(reads) == 1
    assert reads[0].condition
    argvs = [r.argv for r in requests]
    apps_index = next(i for i, a in enumerate(argvs) if a[3:5] == ("get", "applications"))
    appset_index = next(i for i, a in enumerate(argvs) if a[3:5] == ("get", "applicationset"))
    assert apps_index < appset_index


def test_stop_workloads_wait_uses_termination_grace_period_above_default_wait(
    cluster: Cluster, process_fake: ProcessFake, tmp_path: Path
) -> None:
    """Workloads with `terminationGracePeriodSeconds` above the default wait get their full drain
    window plus buffer during Step 3 pod deletion (#7843)."""
    cluster.termination_grace_seconds = 660

    _move(tmp_path)

    wait_call = next(
        call
        for call in process_fake.calls
        if call.argv[:4] == ("kubectl", "--context", CONTEXT, "wait")
        and call.argv[4].startswith("pod/")
    )
    assert ("--timeout=690s" in wait_call.argv, (wait_call.timeout or 0.0) > 690.0) == (True, True)


def test_allow_baseline_labels_after_pause_and_restores_restricted_before_resume(
    cluster: Cluster, tmp_path: Path
) -> None:
    """With `--allow-baseline` under `restricted`, Argo CD is paused first, PSA is set to
    `baseline` for root pv-migrate copy, and `restricted` is restored before Argo CD resumes
    (#7843)."""
    cluster.pod_security = "restricted"

    plan = _plan(storage_class=LONGHORN, allow_baseline=True)
    _move(tmp_path, storage_class=LONGHORN, allow_baseline=True)

    assert (plan.non_root, plan.baseline_window) == (False, True)
    [(argv, _values)] = cluster.copies
    assert "--non-root" not in argv
    set_baseline = f"label namespace {NAMESPACE} pod-security.kubernetes.io/enforce=baseline"
    restore_restricted = (
        f"label namespace {NAMESPACE} pod-security.kubernetes.io/enforce=restricted"
    )
    pause_last = cluster.changes.index("patch application grafana enabled=false")
    resume_first = cluster.changes.index("patch application grafana enabled=true")
    copy_idx = cluster.changes.index("pv-migrate")
    assert (
        pause_last < cluster.changes.index(set_baseline) < copy_idx,
        copy_idx < cluster.changes.index(restore_restricted) < resume_first,
        cluster.pod_security,
    ) == (True, True, "restricted")


def test_allow_baseline_failure_restores_restricted_before_resuming_argo_cd(
    cluster: Cluster, tmp_path: Path
) -> None:
    """When copy fails under `--allow-baseline`, undo restores `restricted` before resuming
    Argo CD applications (#7843)."""
    cluster.pod_security = "restricted"
    cluster.copy_fails = True

    with pytest.raises(VolumeMoveError, match="step 4"):
        _move(tmp_path, storage_class=LONGHORN, allow_baseline=True)

    restore_restricted = (
        f"label namespace {NAMESPACE} pod-security.kubernetes.io/enforce=restricted"
    )
    resume_first = cluster.changes.index("patch application grafana enabled=true")
    assert (
        cluster.changes.index(restore_restricted) < resume_first,
        cluster.pod_security,
    ) == (True, "restricted")


def test_cli_allow_baseline_flag_reaches_dry_run_and_plan(cli: Any, cluster: Cluster) -> None:
    """`devops k8s volume move --allow-baseline` works in `--plan` and `--dry-run` (#7843)."""
    cluster.pod_security = "restricted"

    plan_res = cli(
        "k8s",
        "volume",
        "move",
        f"{NAMESPACE}/{CLAIM}",
        "--storage-class",
        LONGHORN,
        "--allow-baseline",
        "--plan",
        "--context",
        CONTEXT,
    )
    dry_res = cli(
        "k8s",
        "volume",
        "move",
        f"{NAMESPACE}/{CLAIM}",
        "--allow-baseline",
        "--dry-run",
        "--context",
        CONTEXT,
    )

    assert (
        plan_res.exit_code,
        "baseline" in plan_res.output,
        dry_res.exit_code,
        "pod-security.kubernetes.io/enforce=baseline" in dry_res.output,
    ) == (0, True, 0, True)


def test_allow_baseline_on_privileged_namespace_is_a_noop(cluster: Cluster, tmp_path: Path) -> None:
    """`--allow-baseline` on a namespace without `restricted` PSA neither opens a window nor
    labels the namespace (#7843)."""
    cluster.pod_security = "privileged"

    plan = plan_volume_move(
        NAMESPACE,
        CLAIM,
        parents=PARENTS,
        storage_class=LONGHORN,
        allow_baseline=True,
        context=CONTEXT,
    )
    _move(tmp_path, storage_class=LONGHORN, allow_baseline=True)

    label_calls = [c for c in cluster.changes if c.startswith("label namespace")]
    assert (plan.baseline_window, plan.non_root, label_calls, cluster.pod_security) == (
        False,
        False,
        [],
        "privileged",
    )


def test_allow_baseline_pauses_namespace_tracking_application(
    cluster: Cluster, tmp_path: Path
) -> None:
    """When `--allow-baseline` opens a baseline window on a `restricted` namespace tracked by a
    separate Argo CD Application, that Application is paused before relabeling and resumed only
    after `restricted` is restored (#7847)."""
    cluster.pod_security = "restricted"
    cluster.namespace_application = "base"
    cluster.known_applications = ("bootstrap", "cluster", "base", "grafana")

    plan = plan_volume_move(
        NAMESPACE,
        CLAIM,
        parents=PARENTS,
        storage_class=LONGHORN,
        allow_baseline=True,
        context=CONTEXT,
    )
    _move(tmp_path, storage_class=LONGHORN, allow_baseline=True)

    pause_base = cluster.changes.index("patch application base enabled=false")
    set_baseline = cluster.changes.index(
        f"label namespace {NAMESPACE} pod-security.kubernetes.io/enforce=baseline"
    )
    restore_restricted = cluster.changes.index(
        f"label namespace {NAMESPACE} pod-security.kubernetes.io/enforce=restricted"
    )
    resume_base = cluster.changes.index("patch application base enabled=true")
    assert (
        plan.paused,
        pause_base < set_baseline,
        restore_restricted < resume_base,
    ) == (
        ("bootstrap", "cluster", "base", "grafana"),
        True,
        True,
    )


def test_default_move_does_not_pause_namespace_tracking_application(cluster: Cluster) -> None:
    """Without `--allow-baseline`, the Application tracking the namespace itself is not paused
    because the namespace labels are not modified (#7847)."""
    cluster.pod_security = "restricted"
    cluster.namespace_application = "base"
    cluster.known_applications = ("bootstrap", "cluster", "base", "grafana")

    plan = plan_volume_move(
        NAMESPACE,
        CLAIM,
        parents=PARENTS,
        storage_class=LONGHORN,
        allow_baseline=False,
        context=CONTEXT,
    )

    assert (plan.baseline_window, plan.applications, plan.paused) == (
        False,
        ("grafana",),
        ("bootstrap", "cluster", "grafana"),
    )


def test_default_volume_move_copy_timeout_is_the_default_constant() -> None:
    """`k8s.volume_move_copy_timeout_seconds` defaults to
    `DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS` (3600 s) (#7532)."""
    settings = load_settings()

    assert (
        settings.k8s.volume_move_copy_timeout_seconds
        == DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS
        == 3600.0
    )


@pytest.mark.parametrize("bad_timeout", [0, -10])
def test_zero_or_negative_volume_move_copy_timeout_is_rejected(
    config: Callable[..., Path], bad_timeout: float
) -> None:
    """`k8s.volume_move_copy_timeout_seconds` rejects zero or negative values (#7532)."""
    with pytest.raises(ValidationError) as model_err:
        Settings(k8s=KubernetesConfig(volume_move_copy_timeout_seconds=bad_timeout))
    assert "volume_move_copy_timeout_seconds" in str(model_err.value)

    config(k8s={"volume_move_copy_timeout_seconds": bad_timeout})
    with pytest.raises(ConfigurationError) as load_err:
        load_settings()

    assert "volume_move_copy_timeout_seconds" in str(load_err.value)


def test_raised_copy_timeout_setting_reaches_the_pv_migrate_run(
    cluster: Cluster,
    process_fake: ProcessFake,
    config: Callable[..., Path],
    tmp_path: Path,
) -> None:
    """Raising `k8s.volume_move_copy_timeout_seconds` passes that bound to `pv-migrate` (#7532)."""
    config(k8s={"volume_move_copy_timeout_seconds": 7200})

    _move(tmp_path)

    copy_calls = [call for call in process_fake.calls if call.argv[0] == "pv-migrate"]
    assert len(copy_calls) == 1
    assert copy_calls[0].timeout == 7200.0


def test_volume_move_help_names_the_copy_timeout_setting(cli: Any) -> None:
    """`devops k8s volume move --help` names `k8s.volume_move_copy_timeout_seconds` (#7532)."""
    result = cli("k8s", "volume", "move", "--help")

    assert result.exit_code == 0, result.output
    assert "k8s.volume_move_copy_timeout_seconds" in result.output
