"""The node steps and the health gate of `devops infra apply` (#5125) and of `devops infra node`
(#5128).

Each step is one `kubectl` command of the kube context of the infra repo, started through the
process runner with a request bound below its process bound:

- **Read**: `kubectl get nodes -o json` and `kubectl get node <node> -o json`.
- **Drain check**: `kubectl drain <node> --dry-run=server`. The API server checks each eviction
  against the PodDisruptionBudgets and changes nothing, so a drain that a budget blocks stops the
  apply before the node is cordoned.
- **Drain**: `kubectl drain <node> --ignore-daemonsets --delete-emptydir-data`, with no `--force`:
  a pod that no controller owns, and a budget, stop the drain. The drain cordons the node first.
  Only a person passes `--force` to a node command, which then goes to the drain check too.
  Its bound is `infra.drain_timeout_seconds`, or the longest grace period of a pod that it evicts
  and a margin, when that is longer (`kubectl get pods --field-selector spec.nodeName=<node>`).
- **Down during the apply**: the workloads of the pods that the drain evicts and that cannot start
  on another node: the pod mounts a claim whose PersistentVolume only the node can mount
  (`kubectl get pvc` and `kubectl get pv`, node affinity on `kubernetes.io/hostname`), or its node
  constraints (`spec.nodeSelector`, required node affinity, or the `scheduling.nodeSelector` of its
  RuntimeClass) match that node and no other node (`kubectl get nodes` and
  `kubectl get runtimeclasses.node.k8s.io`). They are down until the node is uncordoned. The apply
  names them; it does not stop for them.
- **Cordon**: `kubectl cordon <node>`. The node takes no new pod while a unit restarts, and no pod
  is evicted: a k3s restart stops only the k3s process, so it keeps the containers.
- **Uncordon**: `kubectl uncordon <node>`.
- **A new boot**: after a reboot, the wait for Ready also needs a boot ID (`nodeInfo.bootID`) other
  than the one of before, so it does not pass on the status that the node posted before the reboot.

The health gate reads every node of the cluster except the nodes of the hosts out of service:
each is Ready and has no memory, disk or PID pressure. When `prometheus.url` is set, no alert with
`severity="critical"` fires, except an alert whose node is a node out of service: its label `node`,
else its label `instance`. The gate leaves out such an alert, as it leaves out the node itself, and
gives one line for it (#5455). After a host, the apply waits for the nodes before the uncordon and
for the alerts after it, because Prometheus can run on the node of the host. A read that fails is a
problem, not an error: the waits read again until their time ends, so they go on through the short
gap in which the API server of a control-plane node restarts.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import yaml

from devops_cli.config.constants import (
    CONST_ARGOCD_TRACKING_ID_ANNOTATION,
    CONST_K8S_CONTROL_PLANE_LABEL,
)
from devops_cli.config.defaults import (
    DEFAULT_INFRA_DRAIN_CHECK_TIMEOUT_SECONDS,
    DEFAULT_INFRA_DRAIN_MARGIN_SECONDS,
    DEFAULT_INFRA_KUBECTL_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS,
    DEFAULT_INFRA_NODE_POLL_SECONDS,
)
from devops_cli.config.settings import Settings
from devops_cli.core import clock
from devops_cli.core.process import run_subprocess
from devops_cli.infra.status import gpu_total, memory_bytes
from devops_cli.lang import MESSAGES
from devops_cli.models.infra import NodeState
from devops_cli.security.sanitizer import mask_secrets

KUBECTL: Final[str] = "kubectl"
GET_NODES_ARGS: Final[tuple[str, ...]] = ("get", "nodes", "-o", "json")
# The query of the health gate: the critical alerts that fire.
CRITICAL_ALERTS_QUERY: Final[str] = 'ALERTS{alertstate="firing",severity="critical"}'
# The labels of an alert that name its node, in order: node-exporter names its node in `instance`.
_ALERT_NODE_LABELS: Final[tuple[str, ...]] = ("node", "instance")
_READY: Final[str] = "Ready"
_TRUE: Final[str] = "True"
_UNKNOWN: Final[str] = "Unknown"
_PRESSURE: Final[tuple[str, ...]] = ("MemoryPressure", "DiskPressure", "PIDPressure")
_DRAIN_OPTIONS: Final[tuple[str, ...]] = ("--ignore-daemonsets", "--delete-emptydir-data")
_SERVER_DRY_RUN: Final[str] = "--dry-run=server"
_FORCE: Final[str] = "--force"
_EVICTION_ERROR_RE: Final[re.Pattern[str]] = re.compile(
    r'error when evicting pods/"([^"]+)" -n "([^"]+)"'
)
_LONGHORN_NAMESPACE: Final[str] = "longhorn-system"
_INSTANCE_MANAGER_PREFIX: Final[str] = "instance-manager-"
# A wait ends when its read finds no problem this many times in a row, one poll interval apart.
_CLEAR_READS: Final[int] = 2


def _non_longhorn_eviction_detail(output: str) -> str | None:
    """Return None when every blocked pod is a Longhorn instance-manager in `longhorn-system`,
    or the failure detail line otherwise (#7376)."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    evictions = [
        (line, match.group(2), match.group(1))
        for line in lines
        if (match := _EVICTION_ERROR_RE.search(line)) is not None
    ]
    if not evictions:
        return lines[-1] if lines else ""
    blocked = [
        line
        for line, namespace, pod in evictions
        if not (namespace == _LONGHORN_NAMESPACE and pod.startswith(_INSTANCE_MANAGER_PREFIX))
    ]
    return blocked[-1] if blocked else None


def kubectl_argv(context: str, *args: str) -> list[str]:
    """`kubectl` of the kube context `context`, with the request bound, then `args`."""
    return [
        KUBECTL,
        "--context",
        context,
        f"--request-timeout={DEFAULT_INFRA_KUBECTL_REQUEST_TIMEOUT_SECONDS}s",
        *args,
    ]


def get_node_args(node: str) -> tuple[str, ...]:
    """The read of one node as JSON."""
    return ("get", "node", node, "-o", "json")


def drain_args(
    node: str, timeout_seconds: int, *, server_dry_run: bool, force: bool = False
) -> tuple[str, ...]:
    """The drain of `node`, with `--force` only when `force` is set; with `server_dry_run`, the
    server dry run of the drain."""
    forced = (_FORCE,) if force else ()
    args = ("drain", node, *_DRAIN_OPTIONS, *forced, f"--timeout={timeout_seconds}s")
    return (*args, _SERVER_DRY_RUN) if server_dry_run else args


def pods_args(node: str) -> tuple[str, ...]:
    """The read of the pods of `node` as JSON."""
    return (
        "get",
        "pods",
        "--all-namespaces",
        "--field-selector",
        f"spec.nodeName={node}",
        "-o",
        "json",
    )


CLAIMS_ARGS: Final[tuple[str, ...]] = ("get", "pvc", "--all-namespaces", "-o", "json")
VOLUMES_ARGS: Final[tuple[str, ...]] = ("get", "pv", "-o", "json")
RUNTIMECLASSES_ARGS: Final[tuple[str, ...]] = ("get", "runtimeclasses.node.k8s.io", "-o", "json")
CNPG_CLUSTERS_ARGS: Final[tuple[str, ...]] = (
    "get",
    "clusters.postgresql.cnpg.io",
    "--all-namespaces",
    "-o",
    "json",
)


@dataclass(frozen=True)
class CnpgCluster:
    """A CloudNativePG cluster in the Kubernetes cluster."""

    name: str
    namespace: str
    instances: int
    primary: str
    tracking_application: str | None = None


def cnpg_patch_args(
    name: str, namespace: str, *, in_progress: bool, reuse_pvc: bool = True
) -> tuple[str, ...]:
    """The patch arguments that open or close the CloudNativePG maintenance window."""
    spec: dict[str, Any] = {"inProgress": in_progress}
    if in_progress:
        spec["reusePVC"] = reuse_pvc
    patch = json.dumps({"spec": {"nodeMaintenanceWindow": spec}})
    return (
        "patch",
        "clusters.postgresql.cnpg.io",
        name,
        "-n",
        namespace,
        "--type=merge",
        "-p",
        patch,
    )


_HOSTNAME_LABEL: Final[str] = "kubernetes.io/hostname"
_IN: Final[str] = "In"
_NOT_IN: Final[str] = "NotIn"
_EXISTS: Final[str] = "Exists"
_DOES_NOT_EXIST: Final[str] = "DoesNotExist"
_GT: Final[str] = "Gt"
_LT: Final[str] = "Lt"
_FIELD_NODE_NAME: Final[str] = "metadata.name"
_POD_TEMPLATE_HASH: Final[str] = "pod-template-hash"
_REPLICA_SET: Final[str] = "ReplicaSet"
_DEPLOYMENT: Final[str] = "Deployment"


def is_pinned(volume: Mapping[str, Any], node: str) -> bool:
    """Whether only `node` can mount the PersistentVolume `volume`: each term of its required
    node affinity names `node` alone by its host name label, as a local volume does."""
    affinity = ((volume.get("spec") or {}).get("nodeAffinity") or {}).get("required") or {}
    terms = affinity.get("nodeSelectorTerms") or ()
    return bool(terms) and all(
        any(
            expression.get("key") == _HOSTNAME_LABEL
            and expression.get("operator") == _IN
            and list(expression.get("values") or ()) == [node]
            for expression in term.get("matchExpressions") or ()
        )
        for term in terms
    )


def _text_pairs(value: Mapping[str, Any] | None) -> dict[str, str]:
    """A key-value map of a Kubernetes object, as strings."""
    return {str(key): str(item) for key, item in (value or {}).items()}


def _metadata_name(item: Mapping[str, Any]) -> str:
    """The `metadata.name` of a Kubernetes object."""
    return str((item.get("metadata") or {}).get("name") or "")


def _node_labels(node: Mapping[str, Any]) -> dict[str, str]:
    """The labels of a node of `kubectl get nodes -o json`."""
    return _text_pairs((node.get("metadata") or {}).get("labels"))


def _matches_in(values: tuple[str, ...], label: str | None) -> bool:
    """Whether the node label `label` is one of `values`."""
    return label is not None and label in values


def _matches_not_in(values: tuple[str, ...], label: str | None) -> bool:
    """Whether the node has no such label, or its label is none of `values`."""
    return label is None or label not in values


def _matches_exists(values: tuple[str, ...], label: str | None) -> bool:
    """Whether the node has the label, whatever its value."""
    return label is not None


def _matches_does_not_exist(values: tuple[str, ...], label: str | None) -> bool:
    """Whether the node has no such label."""
    return label is None


def _number_pair(values: tuple[str, ...], label: str | None) -> tuple[int, int] | None:
    """The integer node label and the one integer value, or none when either does not parse."""
    if label is None or len(values) != 1:
        return None
    try:
        return int(label), int(values[0])
    except ValueError:
        return None


def _matches_greater(values: tuple[str, ...], label: str | None) -> bool:
    """Whether the integer node label is greater than the one integer value."""
    pair = _number_pair(values, label)
    return pair is not None and pair[0] > pair[1]


def _matches_less(values: tuple[str, ...], label: str | None) -> bool:
    """Whether the integer node label is less than the one integer value."""
    pair = _number_pair(values, label)
    return pair is not None and pair[0] < pair[1]


# The node selector operators of Kubernetes, and the test of each against one node label.
_SELECTOR_OPERATORS: Final[dict[str, Callable[[tuple[str, ...], str | None], bool]]] = {
    _IN: _matches_in,
    _NOT_IN: _matches_not_in,
    _EXISTS: _matches_exists,
    _DOES_NOT_EXIST: _matches_does_not_exist,
    _GT: _matches_greater,
    _LT: _matches_less,
}


def _requirement_matches(requirement: Mapping[str, Any], labels: Mapping[str, str]) -> bool:
    """Whether one node selector requirement matches the labels of a node; an unknown operator
    matches no node."""
    operator = _SELECTOR_OPERATORS.get(str(requirement.get("operator") or ""))
    if operator is None:
        return False
    values = tuple(str(value) for value in requirement.get("values") or ())
    return operator(values, labels.get(str(requirement.get("key") or "")))


def _field_matches(requirement: Mapping[str, Any], node: Mapping[str, Any]) -> bool:
    """Whether one `matchFields` requirement matches the node: `metadata.name` is the only field
    that Kubernetes documents for node affinity, so another key matches no node."""
    if requirement.get("key") != _FIELD_NODE_NAME:
        return False
    return _requirement_matches(requirement, {_FIELD_NODE_NAME: _metadata_name(node)})


def _term_matches(term: Mapping[str, Any], node: Mapping[str, Any]) -> bool:
    """Whether one node selector term matches the node: it has at least one requirement, and each
    expression and each field requirement matches. An empty term matches no node."""
    expressions = tuple(term.get("matchExpressions") or ())
    fields = tuple(term.get("matchFields") or ())
    if not expressions and not fields:
        return False
    labels = _node_labels(node)
    return all(_requirement_matches(item, labels) for item in expressions) and all(
        _field_matches(item, node) for item in fields
    )


def _pod_node_selector(
    pod: Mapping[str, Any], runtimeclasses: Mapping[str, Mapping[str, Any]]
) -> dict[str, str]:
    """The `spec.nodeSelector` of the pod, merged with the `scheduling.nodeSelector` of its
    RuntimeClass; a missing RuntimeClass or an empty selector adds no constraint."""
    spec = pod.get("spec") or {}
    selector = _text_pairs(spec.get("nodeSelector"))
    name = spec.get("runtimeClassName")
    runtime_class = runtimeclasses.get(str(name)) if name else None
    scheduling = (runtime_class or {}).get("scheduling") or {}
    selector.update(_text_pairs(scheduling.get("nodeSelector")))
    return selector


def _required_terms(pod: Mapping[str, Any]) -> tuple[Mapping[str, Any], ...]:
    """The required node affinity terms of the pod; none when it has no required node affinity."""
    affinity = ((pod.get("spec") or {}).get("affinity") or {}).get("nodeAffinity") or {}
    required = affinity.get("requiredDuringSchedulingIgnoredDuringExecution") or {}
    return tuple(required.get("nodeSelectorTerms") or ())


def _pod_matches(
    node: Mapping[str, Any], selector: Mapping[str, str], terms: tuple[Mapping[str, Any], ...]
) -> bool:
    """Whether the node satisfies the pod node selector and one of its required terms."""
    labels = _node_labels(node)
    if any(labels.get(key) != value for key, value in selector.items()):
        return False
    return not terms or any(_term_matches(term, node) for term in terms)


def selector_pinned(
    pod: Mapping[str, Any],
    nodes: Iterable[Mapping[str, Any]],
    runtimeclasses: Iterable[Mapping[str, Any]],
    node: str,
) -> bool:
    """Whether the node constraints of `pod` (its `spec.nodeSelector`, its required node affinity
    and the `scheduling.nodeSelector` of its RuntimeClass) match `node` and no other node. A pod
    with no constraint is not pinned."""
    by_name = {_metadata_name(item): item for item in runtimeclasses}
    selector = _pod_node_selector(pod, by_name)
    terms = _required_terms(pod)
    if not selector and not terms:
        return False
    matched = {_metadata_name(item) for item in nodes if _pod_matches(item, selector, terms)}
    return matched == {node}


def workload(pod: Mapping[str, Any]) -> str:
    """The workload of a pod as `<namespace>/<name> (<kind>)`: the Deployment of a pod of a
    ReplicaSet, else the owner of the pod, else the pod."""
    metadata = pod.get("metadata") or {}
    namespace = metadata.get("namespace") or ""
    owners = metadata.get("ownerReferences") or ()
    if not owners:
        return f"{namespace}/{metadata.get('name')} (Pod)"
    kind, name = str(owners[0].get("kind")), str(owners[0].get("name"))
    template = (metadata.get("labels") or {}).get(_POD_TEMPLATE_HASH)
    if kind == _REPLICA_SET and template and name.endswith(f"-{template}"):
        kind, name = _DEPLOYMENT, name.removesuffix(f"-{template}")
    return f"{namespace}/{name} ({kind})"


def _mounts_pinned_volume(
    pod: Mapping[str, Any], pinned: frozenset[Any], bound: Mapping[tuple[Any, Any], Any]
) -> bool:
    """Whether `pod` mounts a claim of `bound` that is bound to a volume of `pinned`."""
    namespace = (pod.get("metadata") or {}).get("namespace")
    for mount in (pod.get("spec") or {}).get("volumes") or ():
        claim = (mount.get("persistentVolumeClaim") or {}).get("claimName")
        if claim and bound.get((namespace, claim)) in pinned:
            return True
    return False


def pinned_workloads(
    pods: Iterable[Mapping[str, Any]],
    claims: Iterable[Mapping[str, Any]],
    volumes: Iterable[Mapping[str, Any]],
    nodes: Iterable[Mapping[str, Any]],
    runtimeclasses: Iterable[Mapping[str, Any]],
    node: str,
) -> tuple[str, ...]:
    """The workloads of the `pods` that a drain evicts and that cannot start on another node: the
    pod mounts a claim whose volume only `node` can mount, or its node constraints match `node` and
    no other node. Sorted."""
    pinned = frozenset(_metadata_name(volume) for volume in volumes if is_pinned(volume, node))
    bound = {
        (
            (claim.get("metadata") or {}).get("namespace"),
            (claim.get("metadata") or {}).get("name"),
        ): (claim.get("spec") or {}).get("volumeName")
        for claim in claims
    }
    node_items = tuple(nodes)
    runtimeclass_items = tuple(runtimeclasses)
    found = set()
    for pod in pods:
        if not is_evicted(pod):
            continue
        if selector_pinned(pod, node_items, runtimeclass_items, node) or _mounts_pinned_volume(
            pod, pinned, bound
        ):
            found.add(workload(pod))
    return tuple(sorted(found))


# The grace period of a pod that sets none (the Kubernetes default), in seconds.
_DEFAULT_GRACE_SECONDS: Final[int] = 30
_DAEMON_SET: Final[str] = "DaemonSet"
_MIRROR: Final[str] = "kubernetes.io/config.mirror"
_ENDED: Final[frozenset[str]] = frozenset({"Succeeded", "Failed"})


def is_evicted(item: Mapping[str, Any]) -> bool:
    """Whether a drain with `--ignore-daemonsets` evicts the pod: not a pod of a DaemonSet, not a
    mirror pod of the kubelet, and not a pod that ended."""
    metadata = item.get("metadata") or {}
    owners = metadata.get("ownerReferences") or ()
    if any(owner.get("kind") == _DAEMON_SET for owner in owners):
        return False
    if _MIRROR in (metadata.get("annotations") or {}):
        return False
    return (item.get("status") or {}).get("phase") not in _ENDED


def grace_period(item: Mapping[str, Any]) -> int:
    """The grace period of a pod in seconds."""
    value = (item.get("spec") or {}).get("terminationGracePeriodSeconds")
    return int(value) if value is not None else _DEFAULT_GRACE_SECONDS


def cordon_args(node: str) -> tuple[str, ...]:
    """Stop the scheduler from putting new pods on `node`, which keeps the pods that it runs."""
    return ("cordon", node)


def uncordon_args(node: str) -> tuple[str, ...]:
    """Let the scheduler put new pods on `node` again."""
    return ("uncordon", node)


def parse_node(item: Mapping[str, Any]) -> NodeState:
    """The state of a node of `kubectl get node -o json`."""
    status = item.get("status") or {}
    info = status.get("nodeInfo") or {}
    allocatable = status.get("allocatable") or {}
    return NodeState(
        name=str((item.get("metadata") or {}).get("name") or ""),
        ready=_condition(item, _READY) or _UNKNOWN,
        cordoned=bool((item.get("spec") or {}).get("unschedulable")),
        kernel=info.get("kernelVersion") or None,
        kubelet=info.get("kubeletVersion") or None,
        memory_capacity_bytes=memory_bytes(status.get("capacity")),
        memory_allocatable_bytes=memory_bytes(allocatable),
        gpu_allocatable=gpu_total(allocatable),
    )


def boot_id(item: Mapping[str, Any]) -> str | None:
    """The boot ID that the kubelet of a node gives (`nodeInfo.bootID`); none when it gives none."""
    info = (item.get("status") or {}).get("nodeInfo") or {}
    return str(info.get("bootID") or "") or None


def _condition(item: Mapping[str, Any], kind: str) -> str | None:
    conditions = (item.get("status") or {}).get("conditions") or ()
    return next((str(c.get("status")) for c in conditions if c.get("type") == kind), None)


def is_control_plane(item: Mapping[str, Any]) -> bool:
    """Whether the node document `item` is a control-plane node: its labels have
    `CONST_K8S_CONTROL_PLANE_LABEL` or `node-role.kubernetes.io/master`."""
    labels = (item.get("metadata") or {}).get("labels") or {}
    return CONST_K8S_CONTROL_PLANE_LABEL in labels or "node-role.kubernetes.io/master" in labels


def node_problems(item: Mapping[str, Any]) -> list[str]:
    """What makes a node unhealthy: it is not Ready, or it has memory, disk or PID pressure."""
    texts = MESSAGES.infra
    state = parse_node(item)
    problems = []
    if state.ready != _TRUE:
        problems.append(texts.apply_node_not_ready.format(node=state.name, ready=state.ready))
    problems += [
        texts.apply_node_pressure.format(node=state.name, condition=kind)
        for kind in _PRESSURE
        if _condition(item, kind) == _TRUE
    ]
    return problems


@dataclass(frozen=True)
class Read:
    """What a `kubectl` read gave: the JSON document, or the problem that stopped the read and the
    error text of `kubectl`."""

    document: dict[str, Any] | None
    problem: str | None
    error: str = ""


@dataclass(frozen=True)
class PodNode:
    """The node of the pod of the process, or the problem that stopped the read of that pod. A
    `node` of `None` with no `problem` means that the process runs in no pod."""

    node: str | None
    problem: str | None


def _items(read: Read) -> list[dict[str, Any]]:
    """The items of a list read; none when the read gave none."""
    return list((read.document or {}).get("items") or ())


@dataclass(frozen=True)
class Alerts:
    """What the query of the critical alerts gave: the problems that stop the gate, and one line
    for each alert of a node out of service that the gate left out."""

    problems: list[str]
    left_out: list[str]


def alert_node(labels: Mapping[str, Any]) -> str | None:
    """The node that an alert names: its label `node`, else its label `instance`; none when it has
    neither."""
    return next((str(labels[key]) for key in _ALERT_NODE_LABELS if labels.get(key)), None)


@dataclass(frozen=True)
class Cluster:
    """The cluster of an infra repo: its kube context, the nodes of its hosts out of service,
    which the health gate does not read, and the settings of the bounds and of Prometheus. The
    alert reads give each line of an alert that they left out to `on_left_out`."""

    context: str
    settings: Settings
    offline_nodes: frozenset[str] = frozenset()
    on_left_out: Callable[[str], None] | None = None

    def _kubectl(self, args: tuple[str, ...], timeout: float) -> Read:
        result = run_subprocess(kubectl_argv(self.context, *args), quiet=True, timeout=timeout)
        if result.returncode != 0:
            error = result.stderr or result.stdout
            return Read(
                None,
                MESSAGES.infra.apply_kubectl_failed.format(
                    command=" ".join(args), code=result.returncode, detail=_last_line(error)
                ),
                error=error,
            )
        try:
            document = json.loads(result.stdout) if result.stdout.strip() else {}
        except json.JSONDecodeError:
            return Read({}, None)
        return Read(document if isinstance(document, dict) else {}, None)

    def node(self, name: str) -> Read:
        """The JSON of the node `name`."""
        return self._kubectl(get_node_args(name), DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS)

    def current_pod_node(self) -> PodNode:
        """The node of the current process pod, from `NODE_NAME` env var, else from reading the
        pod named in `POD_NAME` or `HOSTNAME`. Only the error text that names this pod as absent is
        the answer that the process runs in no pod: another error can also end in `not found`, such
        as a refusal that names a missing role. Each other error, and an answer that holds no node,
        is a `problem`."""
        if env_node := os.environ.get("NODE_NAME"):
            return PodNode(env_node, None)
        pod = os.environ.get("POD_NAME") or os.environ.get("HOSTNAME")
        if not pod:
            return PodNode(None, None)
        ns = os.environ.get("POD_NAMESPACE")
        args = (
            ("get", "pod", pod, "-n", ns, "-o", "json") if ns else ("get", "pod", pod, "-o", "json")
        )
        read = self._kubectl(args, DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS)
        if f'pods "{pod}" not found' in read.error:
            return PodNode(None, None)
        if read.problem is not None:
            return PodNode(None, read.problem)
        node_name = ((read.document or {}).get("spec") or {}).get("nodeName")
        if not node_name:
            return PodNode(None, MESSAGES.infra.apply_pod_no_node.format(pod=pod))
        return PodNode(str(node_name), None)

    def health(self) -> list[str]:
        """The problems of the cluster: each node that is not Ready or has pressure, and each
        critical alert that fires, except those of the nodes out of service."""
        problems = self.node_health()
        return problems if problems else self.alert_health()

    def alert_health(self) -> list[str]:
        """Each critical alert that fires, except an alert of a node out of service, or the problem
        of a query that gets no answer. Each alert left out goes to `on_left_out`."""
        alerts = critical_alerts(self.settings, self.offline_nodes)
        if self.on_left_out is not None:
            for line in alerts.left_out:
                self.on_left_out(line)
        return alerts.problems

    def node_health(self) -> list[str]:
        """Each node that is not Ready or has pressure, except the nodes out of service."""
        read = self._kubectl(GET_NODES_ARGS, DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS)
        if read.problem is not None:
            return [read.problem]
        items = (read.document or {}).get("items") or ()
        problems = [
            problem
            for item in items
            if parse_node(item).name not in self.offline_nodes
            for problem in node_problems(item)
        ]
        return problems

    def drain_check(self, node: str, *, force: bool = False) -> str | None:
        """The problem that would stop the drain of `node`, from a server dry run that changes
        nothing; none when the drain would finish or fails only on Longhorn instance-manager
        PDBs (#7376)."""
        timeout = DEFAULT_INFRA_DRAIN_CHECK_TIMEOUT_SECONDS
        args = drain_args(node, timeout, server_dry_run=True, force=force)
        result = run_subprocess(
            kubectl_argv(self.context, *args),
            quiet=True,
            timeout=timeout + DEFAULT_INFRA_DRAIN_MARGIN_SECONDS,
        )
        if result.returncode == 0:
            return None
        detail = _non_longhorn_eviction_detail(result.stderr or result.stdout)
        if detail is None:
            return None
        return MESSAGES.infra.apply_kubectl_failed.format(
            command=" ".join(args), code=result.returncode, detail=detail
        )

    def pods(self, node: str) -> list[dict[str, Any]]:
        """The pods of `node`; none when the read fails, and the drain says why."""
        read = self._kubectl(pods_args(node), DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS)
        return _items(read)

    def down_during_apply(self, node: str, pods: Iterable[Mapping[str, Any]]) -> tuple[str, ...]:
        """The workloads of the pods of `node` that the drain evicts and that cannot start on
        another node, because their pod mounts a volume that only `node` can mount or because its
        node constraints match `node` and no other node: they are down until the node is
        uncordoned. A read that fails gives one line that says so."""
        claims = self._kubectl(CLAIMS_ARGS, DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS)
        volumes = self._kubectl(VOLUMES_ARGS, DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS)
        nodes = self._kubectl(GET_NODES_ARGS, DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS)
        runtimeclasses = self._kubectl(RUNTIMECLASSES_ARGS, DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS)
        problem = claims.problem or volumes.problem or nodes.problem or runtimeclasses.problem
        if problem is not None:
            return (MESSAGES.infra.apply_pinned_unread.format(problem=problem),)
        return pinned_workloads(
            pods,
            _items(claims),
            _items(volumes),
            _items(nodes),
            _items(runtimeclasses),
            node,
        )

    def drain_bound(self, pods: Iterable[Mapping[str, Any]]) -> int:
        """The bound of a drain in seconds: `infra.drain_timeout_seconds`, or the longest grace
        period of a pod in `pods` that the drain evicts and the margin, when that is longer. The
        drain waits for each pod to stop in its own grace period, so a shorter bound stops a drain
        that goes as it should."""
        setting = self.settings.infra.drain_timeout_seconds
        longest = max((grace_period(item) for item in pods if is_evicted(item)), default=0)
        return max(setting, longest + DEFAULT_INFRA_DRAIN_MARGIN_SECONDS if longest else 0)

    def drain(self, node: str, bound: int, *, force: bool = False) -> str | None:
        """Cordon and drain `node` within `bound` seconds; the problem when the drain does not
        finish."""
        args = drain_args(node, bound, server_dry_run=False, force=force)
        return self._kubectl(args, bound + DEFAULT_INFRA_DRAIN_MARGIN_SECONDS).problem

    def cordon(self, node: str) -> str | None:
        """Cordon `node`, so the scheduler puts no new pod on it while a unit restarts and the pods
        that it runs stay; the problem when the cordon does not finish."""
        return self._kubectl(cordon_args(node), DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS).problem

    def uncordon(self, node: str) -> list[str]:
        """Uncordon `node`, and try again through a gap of the API server until the wait for a
        node ends; the last problem when it does not finish."""

        def attempt() -> list[str]:
            read = self._kubectl(uncordon_args(node), DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS)
            return [read.problem] if read.problem else []

        return self._wait(attempt, reads=1, first_wait=False)

    def wait_ready(self, node: str, gpus: int | None, *, old_boot: str | None = None) -> list[str]:
        """Wait until `node` is Ready, has no pressure, has the GPUs `gpus` that it had before and,
        when `old_boot` is set, gives another boot ID, on two reads one poll interval apart; the
        problems of the last read when the time ends."""

        def check() -> list[str]:
            read = self.node(node)
            if read.problem is not None:
                return [read.problem]
            item = read.document or {}
            problems = node_problems(item)
            now = parse_node(item).gpu_allocatable
            if now != gpus:
                problems.append(
                    MESSAGES.infra.apply_gpu_differs.format(node=node, now=now, before=gpus)
                )
            if old_boot is not None and boot_id(item) == old_boot:
                problems.append(MESSAGES.infra.node_same_boot.format(node=node))
            return problems

        return self._wait(check)

    def wait_nodes_healthy(self) -> list[str]:
        """Wait until every node in service is Ready with no pressure on two reads one poll
        interval apart; the problems of the last read when the time ends."""
        return self._wait(self.node_health)

    def wait_alerts_clear(self) -> list[str]:
        """Wait until no critical alert fires on two reads one poll interval apart, when
        `prometheus.url` is set; the problems of the last read when the time ends. An alert of a
        node out of service does not count. A Prometheus that does not answer yet, such as one
        whose volume only the node of the host mounts, is read again."""
        if not self.settings.prometheus.url:
            return []
        return self._wait(self.alert_health)

    def cnpg_clusters(self) -> list[CnpgCluster]:
        """All CloudNativePG clusters in the Kubernetes cluster."""
        read = self._kubectl(CNPG_CLUSTERS_ARGS, DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS)
        if read.problem is not None or not read.document:
            return []
        items = (read.document or {}).get("items") or ()
        clusters = []
        for item in items:
            metadata = item.get("metadata") or {}
            status = item.get("status") or {}
            name = str(metadata.get("name") or "")
            namespace = str(metadata.get("namespace") or "")
            instances = int(
                status.get("instances") or (item.get("spec") or {}).get("instances") or 1
            )
            primary = str(
                status.get("targetPrimary") or status.get("currentPrimary") or f"{name}-1"
            )
            tracking = (
                (metadata.get("annotations") or {}).get(CONST_ARGOCD_TRACKING_ID_ANNOTATION, "")
            ).partition(":")[0] or None
            clusters.append(CnpgCluster(name, namespace, instances, primary, tracking))
        return clusters

    def cnpg_window_clusters(
        self, node: str, pods: Iterable[Mapping[str, Any]]
    ) -> tuple[CnpgCluster, ...]:
        """The single-instance CloudNativePG clusters whose primary pod runs on `node`."""
        node_pods = {
            (
                (pod.get("metadata") or {}).get("namespace"),
                (pod.get("metadata") or {}).get("name"),
            )
            for pod in pods
        }
        found = []
        for cluster in self.cnpg_clusters():
            if cluster.instances != 1:
                continue
            primary_on_node = (cluster.namespace, cluster.primary) in node_pods or any(
                (pod.get("metadata") or {}).get("namespace") == cluster.namespace
                and ((pod.get("metadata") or {}).get("labels") or {}).get("cnpg.io/cluster")
                == cluster.name
                for pod in pods
            )
            if primary_on_node:
                found.append(cluster)
        return tuple(found)

    def patch_cnpg_window(
        self, cluster: CnpgCluster, *, in_progress: bool, reuse_pvc: bool = True
    ) -> str | None:
        """Set spec.nodeMaintenanceWindow on `cluster`; none on success, problem string on error."""
        args = cnpg_patch_args(
            cluster.name, cluster.namespace, in_progress=in_progress, reuse_pvc=reuse_pvc
        )
        return self._kubectl(args, DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS).problem

    def check_cnpg_guards(self, cluster: CnpgCluster, project: Path) -> str | None:
        """Refuse when `nodeMaintenanceWindow` is in git for `cluster`, or when its Argo CD
        Application has `selfHeal` enabled without an `ignoreDifferences` entry for
        `/spec/nodeMaintenanceWindow`."""
        if cnpg_field_in_git(cluster, project):
            return MESSAGES.infra.apply_cnpg_in_git.format(
                cluster=f"{cluster.namespace}/{cluster.name}"
            )
        if cluster.tracking_application:
            app_read = self._kubectl(
                ("get", "application", cluster.tracking_application, "-n", "argocd", "-o", "json"),
                DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS,
            )
            if app_read.document:
                app = app_read.document
                sync_policy = (app.get("spec") or {}).get("syncPolicy") or {}
                self_heal = bool((sync_policy.get("automated") or {}).get("selfHeal"))
                if self_heal and not has_cnpg_ignore_differences(app, cluster):
                    return MESSAGES.infra.apply_cnpg_self_heal.format(
                        app=cluster.tracking_application,
                        cluster=f"{cluster.namespace}/{cluster.name}",
                    )
        return None

    def wait_cnpg_healthy(self, clusters: Iterable[CnpgCluster]) -> list[str]:
        """Wait until each cluster in `clusters` reports `Cluster in healthy state` with its
        primary Ready on two reads one poll interval apart; the problems of the last read when the
        time ends."""
        clusters_tuple = tuple(clusters)
        if not clusters_tuple:
            return []

        def check() -> list[str]:
            problems = []
            for cluster in clusters_tuple:
                c_read = self._kubectl(
                    (
                        "get",
                        "clusters.postgresql.cnpg.io",
                        cluster.name,
                        "-n",
                        cluster.namespace,
                        "-o",
                        "json",
                    ),
                    DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS,
                )
                if c_read.problem is not None:
                    problems.append(c_read.problem)
                    continue
                doc = c_read.document or {}
                phase = (doc.get("status") or {}).get("phase")
                if phase != "Cluster in healthy state":
                    problems.append(
                        MESSAGES.infra.apply_cnpg_unhealthy.format(
                            cluster=f"{cluster.namespace}/{cluster.name}", phase=phase or "unknown"
                        )
                    )
                pod_read = self._kubectl(
                    (
                        "get",
                        "pod",
                        cluster.primary,
                        "-n",
                        cluster.namespace,
                        "-o",
                        "json",
                    ),
                    DEFAULT_INFRA_KUBECTL_TIMEOUT_SECONDS,
                )
                if pod_read.problem is not None:
                    problems.append(pod_read.problem)
                    continue
                pod_doc = pod_read.document or {}
                if _condition(pod_doc, _READY) != _TRUE:
                    problems.append(
                        MESSAGES.infra.apply_cnpg_pod_not_ready.format(
                            pod=f"{cluster.namespace}/{cluster.primary}"
                        )
                    )
            return problems

        return self._wait(check)

    def _wait(
        self, read: Callable[[], list[str]], *, reads: int = _CLEAR_READS, first_wait: bool = True
    ) -> list[str]:
        """Run `read` once each poll interval until it finds no problem `reads` times in a row, or
        `infra.node_ready_timeout_seconds` ends."""
        deadline = clock.monotonic() + self.settings.infra.node_ready_timeout_seconds
        clear = 0
        wait = first_wait
        while True:
            if wait:
                clock.sleep(DEFAULT_INFRA_NODE_POLL_SECONDS)
            wait = True
            problems = read()
            clear = 0 if problems else clear + 1
            if clear >= reads:
                return []
            if problems and clock.monotonic() >= deadline:
                return problems


def critical_alerts(settings: Settings, offline_nodes: frozenset[str] = frozenset()) -> Alerts:
    """Each critical alert that fires, when `prometheus.url` is set. An alert whose node is in
    `offline_nodes` is left out with one line that says why; every other alert is a problem. A
    query that gets no answer after the attempts of the Prometheus client is a problem with the
    line of its `ServiceRequestError`: the gate does not pass on a read that it could not make,
    and its own wait loop reads again."""
    if not settings.prometheus.url:
        return Alerts([], [])
    from devops_cli.exceptions import ServiceRequestError
    from devops_cli.http.egress import configured_level
    from devops_cli.http.urls import service_base_url
    from devops_cli.prometheus.client import PrometheusClient

    texts = MESSAGES.infra
    try:
        base = service_base_url(settings.prometheus.url, "prometheus.url")
        with PrometheusClient(base, configured_level(settings.ai)) as client:
            answer = client.query(CRITICAL_ALERTS_QUERY)
    except (ServiceRequestError, ValueError) as exc:
        return Alerts([texts.apply_alerts_unread.format(detail=mask_secrets(str(exc)))], [])
    alerts = Alerts([], [])
    for item in (answer.get("data") or {}).get("result") or ():
        labels = item.get("metric") or {}
        name = labels.get("alertname", "?")
        node = alert_node(labels)
        if node is not None and node in offline_nodes:
            alerts.left_out.append(texts.apply_alert_left_out.format(name=name, node=node))
        else:
            alerts.problems.append(texts.apply_alert_firing.format(name=name))
    return alerts


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return mask_secrets(lines[-1]) if lines else ""


def yaml_has_cnpg_window(content: str, cluster_name: str) -> bool:
    if "nodeMaintenanceWindow" not in content or cluster_name not in content:
        return False
    try:
        documents = yaml.safe_load_all(content)
        return any(
            isinstance(doc, dict)
            and doc.get("kind") == "Cluster"
            and (doc.get("metadata") or {}).get("name") == cluster_name
            and "nodeMaintenanceWindow" in (doc.get("spec") or {})
            for doc in documents
        )
    except yaml.YAMLError:
        return False


def cnpg_field_in_git(cluster: CnpgCluster, project: Path) -> bool:
    """Whether `nodeMaintenanceWindow` is present in git for `cluster` under `project`."""
    if not project.is_dir():
        return False
    for path in project.rglob("*.y*ml"):
        if not path.is_file():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if yaml_has_cnpg_window(content, cluster.name):
            return True
    return False


def has_cnpg_ignore_differences(app: Mapping[str, Any], cluster: CnpgCluster) -> bool:
    """Whether the Argo CD Application `app` ignores differences for `nodeMaintenanceWindow` on
    `cluster`."""
    entries = (app.get("spec") or {}).get("ignoreDifferences") or []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        kind = entry.get("kind")
        if kind and kind != "Cluster":
            continue
        group = entry.get("group")
        if group and group not in ("postgresql.cnpg.io", ""):
            continue
        name = entry.get("name")
        if name and name != cluster.name:
            continue
        namespace = entry.get("namespace")
        if namespace and namespace != cluster.namespace:
            continue
        pointers = entry.get("jsonPointers") or ()
        if any(p.startswith("/spec/nodeMaintenanceWindow") for p in pointers):
            return True
        jq_exprs = entry.get("jqPathExpressions") or ()
        if any("nodeMaintenanceWindow" in expr for expr in jq_exprs):
            return True
    return False


__all__ = [
    "CLAIMS_ARGS",
    "CNPG_CLUSTERS_ARGS",
    "CRITICAL_ALERTS_QUERY",
    "GET_NODES_ARGS",
    "KUBECTL",
    "RUNTIMECLASSES_ARGS",
    "VOLUMES_ARGS",
    "Alerts",
    "Cluster",
    "CnpgCluster",
    "Read",
    "alert_node",
    "boot_id",
    "cnpg_field_in_git",
    "cnpg_patch_args",
    "cordon_args",
    "critical_alerts",
    "drain_args",
    "get_node_args",
    "grace_period",
    "has_cnpg_ignore_differences",
    "is_evicted",
    "is_pinned",
    "kubectl_argv",
    "node_problems",
    "parse_node",
    "pinned_workloads",
    "pods_args",
    "selector_pinned",
    "uncordon_args",
    "workload",
    "yaml_has_cnpg_window",
]
