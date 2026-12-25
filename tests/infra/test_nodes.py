"""The node reads, the health gate and the waits of `devops infra apply` (#5125) and of the node
commands (#5128).

A fake `kubectl` answers from a set of nodes (`FakeCluster`), and the `clock` fixture makes each
wait return at once and records it.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.config.settings import load_settings
from devops_cli.infra.nodes import (
    Cluster,
    CnpgCluster,
    PodNode,
    boot_id,
    cnpg_field_in_git,
    critical_alerts,
    drain_args,
    grace_period,
    has_cnpg_ignore_differences,
    is_control_plane,
    is_evicted,
    is_pinned,
    kubectl_argv,
    node_problems,
    parse_node,
    pinned_workloads,
    selector_pinned,
    yaml_has_cnpg_window,
)
from devops_cli.models.infra import NodeState
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.infra import KUBE_CONTEXT, FakeCluster, FakeCNPGCluster, FakeNode

_GIB = 1024**3


def test_a_node_reads_with_its_memory_and_gpus() -> None:
    node = FakeNode("node-1", cordoned=True, gpus=2, capacity_gib=64, allocatable_gib=58)

    assert parse_node(node.item()) == NodeState(
        name="node-1",
        ready="True",
        cordoned=True,
        kernel="6.12.0",
        kubelet="v1.37.2+k3s1",
        memory_capacity_bytes=64 * _GIB,
        memory_allocatable_bytes=58 * _GIB,
        gpu_allocatable=2,
    )


def test_a_node_that_is_not_ready_or_has_pressure_is_a_problem() -> None:
    node = FakeNode("node-2", ready="Unknown", pressure=("DiskPressure", "PIDPressure"))

    assert node_problems(node.item()) == [
        "node-2 is not Ready (Unknown)",
        "node-2 has DiskPressure",
        "node-2 has PIDPressure",
    ]


@pytest.fixture
def cluster(process_fake: ProcessFake, config: Callable[..., Path]) -> FakeCluster:
    config(infra={"node_ready_timeout_seconds": 60})
    nodes = FakeCluster.of(FakeNode("node-1"), FakeNode("node-2"))
    nodes.install(process_fake)
    return nodes


def test_the_control_plane_guard_reads_the_labels_of_the_node_document() -> None:
    """The control-plane guard is a pure check of the node document: it reads no cluster (#11297)."""
    from devops_cli.config.constants import CONST_K8S_CONTROL_PLANE_LABEL

    assert is_control_plane(_node("node-1", {CONST_K8S_CONTROL_PLANE_LABEL: ""}))
    assert not is_control_plane(_node("node-2"))
    assert is_control_plane(_node("node-3", {"node-role.kubernetes.io/master": ""}))


def _pod_env(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> None:
    """Remove the environment that names the pod of the process, then set `env`."""
    for name in ("NODE_NAME", "POD_NAME", "HOSTNAME", "POD_NAMESPACE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize(
    ("env", "pod_nodes", "failing", "node", "problem"),
    [
        pytest.param({"NODE_NAME": "node-2"}, {}, set(), "node-2", None, id="node-name-env"),
        pytest.param({}, {}, set(), None, None, id="no-pod-name"),
        pytest.param({"HOSTNAME": "unknown-pod"}, {}, set(), None, None, id="pod-not-found"),
        pytest.param(
            {"HOSTNAME": "apply-pod"},
            {},
            {"pod"},
            None,
            'the read of "pod" failed',
            id="pod-read-problem",
        ),
        pytest.param(
            {"HOSTNAME": "apply-pod"},
            {"apply-pod": "node-2"},
            set(),
            "node-2",
            None,
            id="pod-node",
        ),
    ],
)
def test_current_pod_node_tells_no_pod_from_a_read_problem(
    cluster: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
    env: dict[str, str],
    pod_nodes: dict[str, str],
    failing: set[str],
    node: str | None,
    problem: str | None,
) -> None:
    """`current_pod_node` gives the node of the pod of the process, and a read problem as a
    problem; a pod that the cluster does not hold is the answer that the process runs in no pod
    (#11297)."""
    _pod_env(monkeypatch, env)
    cluster.pod_nodes = pod_nodes
    cluster.failing = failing
    nodes = Cluster(KUBE_CONTEXT, load_settings())

    result = nodes.current_pod_node()

    assert result.node == node
    if problem is None:
        assert result.problem is None
    else:
        assert result.problem is not None
        assert problem in result.problem
    assert isinstance(result, PodNode)


_NO_POD_NODE = "the read of the pod apply-pod gave no node"


def _refused_pod(stderr: str) -> ProcessAnswer:
    """The answer of a `kubectl get pod` that stops with the error text `stderr`."""
    return ProcessAnswer(returncode=1, stderr=f"{stderr}\n")


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        pytest.param(
            _refused_pod('Error from server (NotFound): pods "apply-pod" not found'),
            None,
            id="no-such-pod",
        ),
        pytest.param(
            _refused_pod(
                'Error from server (Forbidden): pods "apply-pod" is forbidden: User "runner" '
                'cannot get resource "pods" in API group "" in the namespace "devops": RBAC: '
                'clusterrole.rbac.authorization.k8s.io "pod-reader" not found'
            ),
            '"pod-reader" not found',
            id="forbidden-with-a-missing-role",
        ),
        pytest.param(
            _refused_pod(
                "Error from server (NotFound): the server could not find the requested resource"
            ),
            "could not find the requested resource",
            id="another-404",
        ),
        pytest.param(
            _refused_pod('Error from server (NotFound): namespaces "devops" not found'),
            'namespaces "devops" not found',
            id="no-such-namespace",
        ),
        pytest.param(
            _refused_pod('Error from server (NotFound): pods "other-pod" not found'),
            'pods "other-pod" not found',
            id="another-pod",
        ),
        pytest.param(ProcessAnswer(stdout=""), _NO_POD_NODE, id="empty"),
        pytest.param(ProcessAnswer(stdout='{"spec": {"nodeNa'), _NO_POD_NODE, id="malformed"),
        pytest.param(ProcessAnswer(stdout="[]"), _NO_POD_NODE, id="list"),
        pytest.param(ProcessAnswer(stdout='{"spec": {}}'), _NO_POD_NODE, id="no-node-name"),
    ],
)
def test_only_the_absence_of_this_pod_reads_as_no_pod(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    answer: ProcessAnswer,
    problem: str | None,
) -> None:
    """The process runs in no pod only when `kubectl` names its pod as absent; each other error
    text, and an answer that holds no node, is a problem (#11297)."""
    _pod_env(monkeypatch, {"POD_NAME": "apply-pod", "POD_NAMESPACE": "devops"})
    process_fake.answer(kubectl_argv(KUBE_CONTEXT, "get", "pod", "apply-pod"), answer)

    result = Cluster(KUBE_CONTEXT, load_settings()).current_pod_node()

    assert result.node is None
    assert (result.problem is None) == (problem is None)
    assert (problem or "") in (result.problem or "")


def test_the_health_gate_does_not_read_a_node_out_of_service(cluster: FakeCluster) -> None:
    cluster.nodes["node-2"].ready = "False"

    health = Cluster(KUBE_CONTEXT, load_settings(), frozenset({"node-2"})).health()

    assert health == []


def test_the_wait_for_ready_goes_on_through_a_gap_of_the_api_server(
    cluster: FakeCluster, clock: ClockFake
) -> None:
    cluster.down = 2

    problems = Cluster(KUBE_CONTEXT, load_settings()).wait_ready("node-1", 1)

    assert problems == []
    assert clock.waits == [10.0] * 4


def test_the_wait_for_ready_ends_with_the_last_problem_at_its_bound(
    cluster: FakeCluster, clock: ClockFake
) -> None:
    cluster.nodes["node-1"].gpus = 0

    problems = Cluster(KUBE_CONTEXT, load_settings()).wait_ready("node-1", 1)

    assert problems == ["node-1 has 0 GPUs, not the 1 that it had before the run"]
    assert sum(clock.waits) == 60.0


_ALERTS = {
    "status": "success",
    "data": {
        "resultType": "vector",
        "result": [{"metric": {"alertname": "KubeNodeNotReady", "severity": "critical"}}],
    },
}


def test_a_critical_alert_that_fires_is_a_problem(
    web: WebFake, config: Callable[..., Path]
) -> None:
    config(prometheus={"url": "http://prometheus.example.com:9090"})
    web.serve(lambda request: httpx2.Response(200, json=_ALERTS))

    alerts = critical_alerts(load_settings())

    assert alerts.problems == ["the critical alert KubeNodeNotReady fires"]
    [request] = web.sent
    assert request.url.params["query"] == 'ALERTS{alertstate="firing",severity="critical"}'


def test_a_prometheus_that_does_not_answer_is_a_problem(
    web: WebFake, config: Callable[..., Path], clock: ClockFake
) -> None:
    """A Prometheus that stays down through each attempt is a problem with the mapped line, so
    the gate does not pass on a read that it could not make (#5532)."""
    config(prometheus={"url": "http://prometheus.example.com:9090"})
    web.serve(lambda request: httpx2.Response(503, text="unavailable"))

    [problem] = critical_alerts(load_settings()).problems

    assert problem.startswith(
        "Prometheus did not answer the query of the critical alerts: Prometheus failed after"
        " 4 attempts in "
    )
    assert (": HTTP 503 Service Unavailable" in problem, len(web.sent)) == (True, 4)


def test_a_prometheus_that_answers_after_a_503_is_read_in_one_query(
    web: WebFake, config: Callable[..., Path], clock: ClockFake
) -> None:
    """A restart of some seconds does not stop the gate: the query reads again by itself."""
    config(prometheus={"url": "http://prometheus.example.com:9090"})
    answers = iter([httpx2.Response(503, text="unavailable")])
    web.serve(lambda request: next(answers, httpx2.Response(200, json=_ALERTS)))

    alerts = critical_alerts(load_settings())

    assert (alerts.problems, len(web.sent)) == (["the critical alert KubeNodeNotReady fires"], 2)


def _firing(*labels: dict[str, str]) -> dict[str, object]:
    """The answer of the alert query: one critical alert that fires for each set of `labels`."""
    result = [{"metric": {"severity": "critical", **each}} for each in labels]
    return {"status": "success", "data": {"resultType": "vector", "result": result}}


_LEFT_OUT = (
    "The health gate left out the critical alert NodeNotReady: its node node-5 is out of service"
)


@pytest.mark.parametrize(
    ("labels", "problems", "left_out"),
    [
        pytest.param(
            {"alertname": "NodeNotReady", "node": "node-5"}, [], [_LEFT_OUT], id="offline-node"
        ),
        pytest.param(
            {"alertname": "NodeNotReady", "instance": "node-5"},
            [],
            [_LEFT_OUT],
            id="offline-instance",
        ),
        pytest.param(
            {"alertname": "NodeNotReady", "node": "node-2"},
            ["the critical alert NodeNotReady fires"],
            [],
            id="node-in-service",
        ),
        pytest.param(
            {"alertname": "NodeNotReady", "node": "node-2", "instance": "node-5"},
            ["the critical alert NodeNotReady fires"],
            [],
            id="node-label-first",
        ),
        pytest.param(
            {"alertname": "ClusterMetricsMissing"},
            ["the critical alert ClusterMetricsMissing fires"],
            [],
            id="no-node-label",
        ),
    ],
)
def test_the_alert_gate_leaves_out_only_an_alert_of_a_node_out_of_service(
    web: WebFake,
    config: Callable[..., Path],
    labels: dict[str, str],
    problems: list[str],
    left_out: list[str],
) -> None:
    """A parked node in the offline group keeps its NodeNotReady alert; the gate does not stop for
    it, as it does not read the node itself (#5455)."""
    config(prometheus={"url": "http://prometheus.example.com:9090"})
    web.serve(lambda request: httpx2.Response(200, json=_firing(labels)))

    alerts = critical_alerts(load_settings(), frozenset({"node-5"}))

    assert (alerts.problems, alerts.left_out) == (problems, left_out)


def test_the_health_gate_and_the_alert_wait_name_each_alert_that_they_leave_out(
    cluster: FakeCluster, web: WebFake, config: Callable[..., Path], clock: ClockFake
) -> None:
    """The alert of the node out of service does not stop the gate and does not hold the wait
    after a host until its bound; each read gives one line for the alert that it left out."""
    config(prometheus={"url": "http://prometheus.example.com:9090"})
    answer = _firing({"alertname": "NodeNotReady", "node": "node-5"})
    web.serve(lambda request: httpx2.Response(200, json=answer))
    lines: list[str] = []
    nodes = Cluster(KUBE_CONTEXT, load_settings(), frozenset({"node-5"}), lines.append)

    assert (nodes.health(), nodes.wait_alerts_clear()) == ([], [])
    assert lines == [_LEFT_OUT] * 3
    assert clock.waits == [10.0] * 2


def test_the_health_gate_stops_for_an_alert_of_a_node_in_service_next_to_one_it_leaves_out(
    cluster: FakeCluster, web: WebFake, config: Callable[..., Path]
) -> None:
    config(prometheus={"url": "http://prometheus.example.com:9090"})
    answer = _firing(
        {"alertname": "NodeNotReady", "node": "node-5"},
        {"alertname": "NodeNotReady", "node": "node-2"},
    )
    web.serve(lambda request: httpx2.Response(200, json=answer))
    lines: list[str] = []

    health = Cluster(KUBE_CONTEXT, load_settings(), frozenset({"node-5"}), lines.append).health()

    assert (health, lines) == (["the critical alert NodeNotReady fires"], [_LEFT_OUT])


@pytest.mark.parametrize(
    ("item", "evicted", "grace"),
    [
        pytest.param(
            {"metadata": {"ownerReferences": [{"kind": "ReplicaSet"}]}, "spec": {}},
            True,
            30,
            id="replica-set-default-grace",
        ),
        pytest.param(
            {"metadata": {"ownerReferences": [{"kind": "DaemonSet"}]}, "spec": {}},
            False,
            30,
            id="daemon-set",
        ),
        pytest.param(
            {"metadata": {"annotations": {"kubernetes.io/config.mirror": "x"}}, "spec": {}},
            False,
            30,
            id="mirror-pod",
        ),
        pytest.param(
            {"metadata": {}, "spec": {"terminationGracePeriodSeconds": 1800}},
            True,
            1800,
            id="long-grace",
        ),
        pytest.param(
            {"metadata": {}, "spec": {}, "status": {"phase": "Succeeded"}},
            False,
            30,
            id="ended",
        ),
    ],
)
def test_the_drain_bound_reads_the_pods_that_the_drain_evicts(
    item: dict[str, object], evicted: bool, grace: int
) -> None:
    assert (is_evicted(item), grace_period(item)) == (evicted, grace)


def test_the_drain_bound_is_the_setting_when_no_pod_needs_more(cluster: FakeCluster) -> None:
    nodes = Cluster(KUBE_CONTEXT, load_settings())
    cluster.graces["node-1"] = 90
    cluster.graces["node-2"] = 660

    assert (nodes.drain_bound(nodes.pods("node-1")), nodes.drain_bound(nodes.pods("node-2"))) == (
        180,
        720,
    )


def test_force_goes_to_the_drain_and_to_its_check() -> None:
    assert drain_args("node-1", 30, server_dry_run=True, force=True) == (
        "drain",
        "node-1",
        "--ignore-daemonsets",
        "--delete-emptydir-data",
        "--force",
        "--timeout=30s",
        "--dry-run=server",
    )
    assert "--force" not in drain_args("node-1", 180, server_dry_run=False)


def test_a_cordon_leaves_the_node_cordoned(cluster: FakeCluster) -> None:
    nodes = Cluster(KUBE_CONTEXT, load_settings())

    assert nodes.cordon("node-1") is None
    assert cluster.steps == ["cordon node-1"]
    read = nodes.node("node-1")
    assert (read.problem, parse_node(read.document or {}).cordoned) == (None, True)
    assert nodes.uncordon("node-1") == []
    assert cluster.steps == ["cordon node-1", "uncordon node-1"]
    assert cluster.nodes["node-1"].cordoned is False


def test_the_boot_id_of_a_node_comes_from_its_node_info() -> None:
    assert boot_id(FakeNode("node-1", boot_id="b-7").item()) == "b-7"
    assert boot_id({"status": {}}) is None


def test_the_wait_after_a_reboot_goes_on_until_the_node_gives_a_new_boot(
    cluster: FakeCluster, clock: ClockFake
) -> None:
    reads: list[str] = []

    def boot_after_two_reads(node: FakeNode) -> None:
        if len(reads) == 2:
            node.boot_id = "boot-2"
        reads.append(node.boot_id)

    cluster.on_node_read = boot_after_two_reads

    problems = Cluster(KUBE_CONTEXT, load_settings()).wait_ready("node-1", 1, old_boot="boot-1")

    assert problems == []
    assert reads == ["boot-1", "boot-1", "boot-2", "boot-2"]


def test_a_node_that_gives_the_boot_of_before_ends_the_wait_with_a_problem(
    cluster: FakeCluster, clock: ClockFake
) -> None:
    problems = Cluster(KUBE_CONTEXT, load_settings()).wait_ready("node-1", 1, old_boot="boot-1")

    assert problems == ["node-1 gives the boot ID of before the reboot"]
    assert sum(clock.waits) == 60.0


def test_a_volume_that_names_another_node_too_is_not_pinned() -> None:
    term = {
        "matchExpressions": [
            {"key": "kubernetes.io/hostname", "operator": "In", "values": ["node-1", "node-2"]}
        ]
    }
    volume = {"spec": {"nodeAffinity": {"required": {"nodeSelectorTerms": [term]}}}}

    assert (is_pinned(volume, "node-1"), is_pinned({"spec": {}}, "node-1")) == (False, False)


_NO_ALERT = {"status": "success", "data": {"resultType": "vector", "result": []}}


def test_the_alert_wait_reads_again_while_prometheus_does_not_answer(
    web: WebFake, config: Callable[..., Path], clock: ClockFake
) -> None:
    """Prometheus can mount a volume that only the node of the host mounts, so it answers only
    some time after the uncordon."""
    config(
        prometheus={"url": "http://prometheus.example.com:9090"},
        infra={"node_ready_timeout_seconds": 120},
    )
    # Two queries get no answer, each after its 4 attempts; the gate's own wait loop reads again.
    answers = iter([httpx2.Response(503, text="unavailable")] * 8)

    def answer(request: httpx2.Request) -> httpx2.Response:
        return next(answers, httpx2.Response(200, json=_NO_ALERT))

    web.serve(answer)

    problems = Cluster(KUBE_CONTEXT, load_settings()).wait_alerts_clear()

    gate_waits = [wait for wait in clock.waits if wait == 10.0]
    assert problems == []
    assert (len(web.sent), gate_waits, len(clock.waits)) == (10, [10.0] * 4, 10)


def test_the_node_gate_does_not_read_the_alerts(
    cluster: FakeCluster, web: WebFake, config: Callable[..., Path]
) -> None:
    config(prometheus={"url": "http://prometheus.example.com:9090"})

    assert Cluster(KUBE_CONTEXT, load_settings()).node_health() == []
    assert web.sent == []


def test_cnpg_window_clusters_and_guards(cluster: FakeCluster, tmp_path: Path) -> None:
    c1 = FakeCNPGCluster(
        "llm-db", "llm", "node-1", instances=1, tracking_id="llm:Cluster:llm/llm-db"
    )
    c2 = FakeCNPGCluster("shared-db", "db", "node-1", instances=2)
    c3 = FakeCNPGCluster("other-db", "other", "node-2", instances=1)
    cluster.cnpg_clusters = {"llm-db": c1, "shared-db": c2, "other-db": c3}

    target_cluster = Cluster(KUBE_CONTEXT, load_settings())
    pods = target_cluster.pods("node-1")
    window_clusters = target_cluster.cnpg_window_clusters("node-1", pods)
    assert len(window_clusters) == 1
    assert window_clusters[0].name == "llm-db"

    # Guard 1: Git field check
    project = tmp_path / "project"
    project.mkdir()
    manifest = project / "llm-db.yaml"
    manifest.write_text(
        "apiVersion: postgresql.cnpg.io/v1\nkind: Cluster\nmetadata:\n  name: llm-db\nspec:\n  nodeMaintenanceWindow:\n    inProgress: true\n"
    )
    assert (
        target_cluster.check_cnpg_guards(window_clusters[0], project)
        == "llm/llm-db sets spec.nodeMaintenanceWindow in git. Remove it before you apply."
    )

    # Remove field from git
    manifest.write_text(
        "apiVersion: postgresql.cnpg.io/v1\nkind: Cluster\nmetadata:\n  name: llm-db\nspec:\n  instances: 1\n"
    )

    # Guard 2: Argo CD selfHeal without ignoreDifferences
    cluster.applications["llm"] = {
        "spec": {
            "syncPolicy": {"automated": {"selfHeal": True}},
            "ignoreDifferences": [],
        }
    }
    assert (
        target_cluster.check_cnpg_guards(window_clusters[0], project)
        == "The Argo CD Application llm has selfHeal on and would revert spec.nodeMaintenanceWindow on llm/llm-db. Add an ignoreDifferences entry for /spec/nodeMaintenanceWindow to llm."
    )

    # With ignoreDifferences
    cluster.applications["llm"]["spec"]["ignoreDifferences"] = [
        {"kind": "Cluster", "name": "llm-db", "jsonPointers": ["/spec/nodeMaintenanceWindow"]}
    ]
    assert target_cluster.check_cnpg_guards(window_clusters[0], project) is None


def test_patch_cnpg_window_and_health_wait(cluster: FakeCluster, clock: ClockFake) -> None:
    c1 = FakeCNPGCluster("llm-db", "llm", "node-1", instances=1)
    cluster.cnpg_clusters = {"llm-db": c1}
    target_cluster = Cluster(KUBE_CONTEXT, load_settings())

    cnpg_c = CnpgCluster("llm-db", "llm", 1, "llm-db-1")
    assert target_cluster.patch_cnpg_window(cnpg_c, in_progress=True) is None
    assert c1.in_progress is True
    assert cluster.steps == ["patch llm-db open"]

    assert target_cluster.patch_cnpg_window(cnpg_c, in_progress=False) is None
    assert c1.in_progress is False
    assert cluster.steps[-1] == "patch llm-db close"

    # Health wait when healthy
    assert target_cluster.wait_cnpg_healthy([cnpg_c]) == []

    # Health wait when unhealthy
    c1.phase = "Setting up primary"
    problems = target_cluster.wait_cnpg_healthy([cnpg_c])
    assert problems == ["llm/llm-db is not healthy (Setting up primary)"]


def test_cnpg_clusters_and_guards_branches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target_cluster = Cluster(KUBE_CONTEXT, load_settings())
    assert target_cluster.wait_cnpg_healthy([]) == []
    assert not yaml_has_cnpg_window(":::invalid yaml:::", "test-cluster")

    c = CnpgCluster("test-db", "llm", 1, "test-db-1")
    assert not cnpg_field_in_git(c, tmp_path / "non-existent")

    sub = tmp_path / "sub.yaml"
    sub.mkdir()
    assert not cnpg_field_in_git(c, tmp_path)
    sub.rmdir()

    unreadable = tmp_path / "bad.yaml"
    unreadable.write_text("nodeMaintenanceWindow: true\ntest-db: true\n")
    orig_read_text = Path.read_text

    def raise_oserror(self: Path, *args: object, **kwargs: object) -> str:
        if self == unreadable:
            raise OSError("simulated error")
        return orig_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", raise_oserror)
    assert not cnpg_field_in_git(c, tmp_path)

    app: dict[str, object] = {"spec": {"ignoreDifferences": ["not a dict"]}}
    assert not has_cnpg_ignore_differences(app, c)

    app["spec"] = {"ignoreDifferences": [{"kind": "Deployment"}]}
    assert not has_cnpg_ignore_differences(app, c)

    app["spec"] = {"ignoreDifferences": [{"kind": "Cluster", "group": "other.group"}]}
    assert not has_cnpg_ignore_differences(app, c)

    app["spec"] = {"ignoreDifferences": [{"kind": "Cluster", "name": "other-db"}]}
    assert not has_cnpg_ignore_differences(app, c)

    app["spec"] = {
        "ignoreDifferences": [{"kind": "Cluster", "name": "test-db", "namespace": "other-ns"}]
    }
    assert not has_cnpg_ignore_differences(app, c)

    app["spec"] = {
        "ignoreDifferences": [
            {
                "kind": "Cluster",
                "name": "test-db",
                "namespace": "llm",
                "jqPathExpressions": [".spec.nodeMaintenanceWindow"],
            }
        ]
    }
    assert has_cnpg_ignore_differences(app, c)


def test_wait_cnpg_healthy_error_branches(cluster: FakeCluster, clock: ClockFake) -> None:
    c1 = FakeCNPGCluster("llm-db", "llm", "node-1", instances=1)
    cluster.cnpg_clusters = {"llm-db": c1}
    target_cluster = Cluster(KUBE_CONTEXT, load_settings())
    cnpg_c = CnpgCluster("llm-db", "llm", 1, "llm-db-1")

    c1.primary_ready = False
    problems = target_cluster.wait_cnpg_healthy([cnpg_c])
    assert problems == ["primary pod llm/llm-db-1 is not Ready"]

    del cluster.cnpg_clusters["llm-db"]
    problems = target_cluster.wait_cnpg_healthy([cnpg_c])
    assert 'clusters.postgresql.cnpg.io "llm-db" not found' in problems[0]

    cluster.down = 1
    assert target_cluster.cnpg_clusters() == []


def test_drain_check_ignores_only_longhorn_instance_manager_and_stops_for_any_other_pod(
    cluster: FakeCluster,
) -> None:
    """Longhorn instance-manager PDB blocks are ignored alone, but any other blocked pod or
    non-eviction error still stops drain_check (#7376)."""
    nodes = Cluster(KUBE_CONTEXT, load_settings())
    longhorn_only = (
        'error when evicting pods/"instance-manager-abc123" -n "longhorn-system" '
        "(will retry after 5s): Cannot evict pod as it would violate the pod's disruption budget.\n"
        'error: unable to drain node "node-1" due to error: error when evicting '
        'pods/"instance-manager-abc123" -n "longhorn-system": global timeout reached: 30s, '
        "continuing command...\n"
        "There are pending nodes to be drained:\n node-1\n"
        'error when evicting pods/"instance-manager-abc123" -n "longhorn-system": '
        "global timeout reached: 30s\n"
    )
    cluster.drain_check_stderr["node-1"] = longhorn_only
    assert nodes.drain_check("node-1") is None

    cluster.drain_check_stderr["node-1"] = (
        'error when evicting pods/"instance-manager-abc123" -n "longhorn-system": '
        "global timeout reached: 30s\n"
        'error when evicting pods/"db-1" -n "db": global timeout reached: 30s\n'
    )
    problem = nodes.drain_check("node-1")
    assert "db-1" in (problem or "")

    del cluster.drain_check_stderr["node-1"]
    cluster.cnpg_clusters = {"llm-db": FakeCNPGCluster("llm-db", "llm", "node-1", instances=1)}
    cnpg_problem = nodes.drain_check("node-1")
    assert "llm-db-1" in (cnpg_problem or "")

    cluster.cnpg_clusters = {}
    cluster.drain_check_stderr["node-1"] = (
        'Error from server (NotFound): nodes "node-1" not found\n'
    )
    other_error = nodes.drain_check("node-1")
    assert "NotFound" in (other_error or "")


_GVISOR_LABEL = "node-restriction.kubernetes.io/gvisor"


def _node(name: str, labels: dict[str, str] | None = None) -> dict[str, Any]:
    """A node as `kubectl get nodes -o json` prints it."""
    return {"metadata": {"name": name, "labels": labels or {}}}


def _deployment_pod(name: str, **spec: Any) -> dict[str, Any]:
    """A running pod of the Deployment `name` in `apps` with the `spec` given."""
    return {
        "metadata": {
            "namespace": "apps",
            "name": f"{name}-5d9c8b7f6c-abcde",
            "labels": {"pod-template-hash": "5d9c8b7f6c"},
            "ownerReferences": [{"kind": "ReplicaSet", "name": f"{name}-5d9c8b7f6c"}],
        },
        "spec": spec,
        "status": {"phase": "Running"},
    }


def _gvisor_runtimeclass() -> dict[str, Any]:
    """A RuntimeClass whose `scheduling.nodeSelector` selects the gVisor label."""
    return {
        "apiVersion": "node.k8s.io/v1",
        "kind": "RuntimeClass",
        "metadata": {"name": "gvisor"},
        "scheduling": {"nodeSelector": {_GVISOR_LABEL: "true"}},
    }


def _local_volume(name: str, node: str) -> dict[str, Any]:
    """The local PersistentVolume `name`, which only `node` can mount."""
    term = {
        "matchExpressions": [{"key": "kubernetes.io/hostname", "operator": "In", "values": [node]}]
    }
    return {
        "metadata": {"name": name},
        "spec": {"nodeAffinity": {"required": {"nodeSelectorTerms": [term]}}},
    }


def _claim(name: str, volume: str) -> dict[str, Any]:
    """The claim `name` in `apps`, bound to the PersistentVolume `volume`."""
    return {"metadata": {"namespace": "apps", "name": name}, "spec": {"volumeName": volume}}


def test_a_node_selector_that_matches_one_node_names_the_workload() -> None:
    nodes = [_node("node-3", {_GVISOR_LABEL: "true"}), _node("node-4")]
    pod = _deployment_pod("gvisor-app", nodeSelector={_GVISOR_LABEL: "true"})

    found = pinned_workloads([pod], (), (), nodes, (), "node-3")

    assert found == ("apps/gvisor-app (Deployment)",)


def test_a_node_selector_that_matches_two_nodes_does_not_name_the_workload() -> None:
    nodes = [_node("node-3", {_GVISOR_LABEL: "true"}), _node("node-4", {_GVISOR_LABEL: "true"})]
    pod = _deployment_pod("gvisor-app", nodeSelector={_GVISOR_LABEL: "true"})

    assert pinned_workloads([pod], (), (), nodes, (), "node-3") == ()


def test_a_required_node_affinity_that_matches_one_node_names_the_workload() -> None:
    term = {"matchExpressions": [{"key": _GVISOR_LABEL, "operator": "In", "values": ["true"]}]}
    pod = _deployment_pod(
        "affine-app",
        affinity={
            "nodeAffinity": {
                "requiredDuringSchedulingIgnoredDuringExecution": {"nodeSelectorTerms": [term]}
            }
        },
    )
    nodes = [_node("node-3", {_GVISOR_LABEL: "true"}), _node("node-4")]

    found = pinned_workloads([pod], (), (), nodes, (), "node-3")

    assert found == ("apps/affine-app (Deployment)",)


def test_a_required_node_affinity_that_names_the_node_in_match_fields_names_the_workload() -> None:
    term = {"matchFields": [{"key": "metadata.name", "operator": "In", "values": ["node-3"]}]}
    pod = _deployment_pod(
        "named-app",
        affinity={
            "nodeAffinity": {
                "requiredDuringSchedulingIgnoredDuringExecution": {"nodeSelectorTerms": [term]}
            }
        },
    )
    nodes = [_node("node-3"), _node("node-4")]

    found = pinned_workloads([pod], (), (), nodes, (), "node-3")

    assert found == ("apps/named-app (Deployment)",)


def test_a_runtimeclass_selector_that_matches_one_node_names_the_workload() -> None:
    pod = _deployment_pod("gvisor-app", runtimeClassName="gvisor")
    nodes = [_node("node-3", {_GVISOR_LABEL: "true"}), _node("node-4")]

    found = pinned_workloads([pod], (), (), nodes, [_gvisor_runtimeclass()], "node-3")

    assert found == ("apps/gvisor-app (Deployment)",)


def test_a_runtimeclass_without_a_node_selector_adds_no_constraint() -> None:
    runtimeclass = {"metadata": {"name": "runc"}, "scheduling": {"nodeSelector": {}}}
    pod = _deployment_pod("plain-app", runtimeClassName="runc")
    nodes = [_node("node-3"), _node("node-4")]

    assert pinned_workloads([pod], (), (), nodes, [runtimeclass], "node-3") == ()


def test_a_volume_that_only_the_node_can_mount_still_names_the_workload() -> None:
    pod = _deployment_pod(
        "local-app",
        volumes=[{"name": "data", "persistentVolumeClaim": {"claimName": "data-local-app"}}],
    )
    nodes = [_node("node-3"), _node("node-4")]

    found = pinned_workloads(
        [pod],
        [_claim("data-local-app", "pv-local-app")],
        [_local_volume("pv-local-app", "node-3")],
        nodes,
        (),
        "node-3",
    )

    assert found == ("apps/local-app (Deployment)",)


def test_a_daemonset_pod_with_a_node_selector_is_not_named() -> None:
    pod = _deployment_pod("agent", nodeSelector={_GVISOR_LABEL: "true"})
    pod["metadata"]["ownerReferences"] = [{"kind": "DaemonSet", "name": "agent"}]
    nodes = [_node("node-3", {_GVISOR_LABEL: "true"}), _node("node-4")]

    assert pinned_workloads([pod], (), (), nodes, (), "node-3") == ()


def test_a_pod_with_no_node_constraint_is_not_named() -> None:
    nodes = [_node("node-3"), _node("node-4")]

    assert pinned_workloads([_deployment_pod("free-app")], (), (), nodes, (), "node-3") == ()


@pytest.mark.parametrize(
    ("expression", "other_labels", "pinned"),
    [
        ({"key": "ssd", "operator": "In", "values": ["true"]}, {"ssd": "false"}, True),
        ({"key": "disk", "operator": "In", "values": ["hdd"]}, {"disk": "ssd"}, False),
        ({"key": "disk", "operator": "NotIn", "values": ["hdd"]}, {"disk": "hdd"}, True),
        ({"key": "disk", "operator": "NotIn", "values": ["3"]}, {"disk": "3"}, False),
        ({"key": "disk", "operator": "NotIn", "values": ["hdd"]}, {}, False),
        ({"key": "disk", "operator": "Exists"}, {}, True),
        ({"key": "missing", "operator": "Exists"}, {}, False),
        ({"key": "missing", "operator": "DoesNotExist"}, {"missing": "x"}, True),
        ({"key": "disk", "operator": "DoesNotExist"}, {}, False),
        ({"key": "disk", "operator": "Gt", "values": ["2"]}, {"disk": "1"}, True),
        ({"key": "disk", "operator": "Gt", "values": ["3"]}, {"disk": "1"}, False),
        ({"key": "disk", "operator": "Lt", "values": ["4"]}, {"disk": "9"}, True),
        ({"key": "disk", "operator": "Lt", "values": ["3"]}, {"disk": "9"}, False),
        ({"key": "disk", "operator": "Gt", "values": ["x"]}, {"disk": "1"}, False),
        ({"key": "ssd", "operator": "Gt", "values": ["2"]}, {}, False),
        ({"key": "disk", "operator": "Matches", "values": ["3"]}, {"disk": "1"}, False),
    ],
)
def test_a_node_affinity_operator_matches_the_labels_of_one_node(
    expression: dict[str, Any], other_labels: dict[str, str], pinned: bool
) -> None:
    term = {"matchExpressions": [expression]}
    pod = _deployment_pod(
        "operator-app",
        affinity={
            "nodeAffinity": {
                "requiredDuringSchedulingIgnoredDuringExecution": {"nodeSelectorTerms": [term]}
            }
        },
    )
    nodes = [_node("node-3", {"disk": "3", "ssd": "true"}), _node("node-4", other_labels)]

    assert selector_pinned(pod, nodes, (), "node-3") is pinned


def test_an_empty_node_affinity_term_matches_no_node() -> None:
    pod = _deployment_pod(
        "empty-app",
        affinity={
            "nodeAffinity": {
                "requiredDuringSchedulingIgnoredDuringExecution": {"nodeSelectorTerms": [{}]}
            }
        },
    )
    nodes = [_node("node-3"), _node("node-4")]

    assert pinned_workloads([pod], (), (), nodes, (), "node-3") == ()


def test_a_match_fields_key_other_than_the_node_name_matches_no_node() -> None:
    term = {"matchFields": [{"key": "metadata.labels", "operator": "In", "values": ["node-3"]}]}
    pod = _deployment_pod(
        "field-app",
        affinity={
            "nodeAffinity": {
                "requiredDuringSchedulingIgnoredDuringExecution": {"nodeSelectorTerms": [term]}
            }
        },
    )
    nodes = [_node("node-3"), _node("node-4")]

    assert pinned_workloads([pod], (), (), nodes, (), "node-3") == ()


def test_node_affinity_terms_are_ored_and_their_expressions_are_anded() -> None:
    gvisor = {"key": _GVISOR_LABEL, "operator": "In", "values": ["true"]}
    other = {"key": "disk", "operator": "In", "values": ["ssd"]}
    pod = _deployment_pod(
        "two-app",
        affinity={
            "nodeAffinity": {
                "requiredDuringSchedulingIgnoredDuringExecution": {
                    "nodeSelectorTerms": [
                        {"matchExpressions": [gvisor, other]},
                        {"matchExpressions": [{"key": "pool", "operator": "In", "values": ["a"]}]},
                    ]
                }
            }
        },
    )
    nodes = [
        _node("node-3", {_GVISOR_LABEL: "true"}),
        _node("node-4", {"pool": "a"}),
    ]

    # The first term fails its second expression and the second term matches node-4 too.
    assert pinned_workloads([pod], (), (), nodes, (), "node-3") == ()


def test_down_during_apply_names_a_pod_whose_node_selector_matches_one_node(
    cluster: FakeCluster,
) -> None:
    cluster.nodes["node-1"].labels = {_GVISOR_LABEL: "true"}
    cluster.extra_pods["node-1"] = [
        _deployment_pod("gvisor-app", nodeSelector={_GVISOR_LABEL: "true"})
    ]
    nodes = Cluster(KUBE_CONTEXT, load_settings())

    found = nodes.down_during_apply("node-1", nodes.pods("node-1"))

    assert found == ("apps/gvisor-app (Deployment)",)


def test_down_during_apply_does_not_name_a_pod_whose_node_selector_matches_two_nodes(
    cluster: FakeCluster,
) -> None:
    cluster.nodes["node-1"].labels = {_GVISOR_LABEL: "true"}
    cluster.nodes["node-2"].labels = {_GVISOR_LABEL: "true"}
    cluster.extra_pods["node-1"] = [
        _deployment_pod("gvisor-app", nodeSelector={_GVISOR_LABEL: "true"})
    ]
    nodes = Cluster(KUBE_CONTEXT, load_settings())

    found = nodes.down_during_apply("node-1", nodes.pods("node-1"))

    assert found == ()


@pytest.mark.parametrize("kind", ["nodes", "runtimeclasses.node.k8s.io", "pvc", "pv"])
def test_down_during_apply_gives_one_problem_line_when_a_read_fails(
    cluster: FakeCluster, kind: str
) -> None:
    cluster.failing.add(kind)
    nodes = Cluster(KUBE_CONTEXT, load_settings())

    found = nodes.down_during_apply("node-1", [])

    assert len(found) == 1
    assert found[0].startswith("not read: kubectl get ")
    assert kind in found[0]


def test_every_kubectl_get_in_cluster_is_allowed_by_infra_apply_rbac() -> None:
    """Every `kubectl get` resource that `src/devops_cli/infra/nodes.py` reads MUST be permitted
    by `ClusterRole/devops-cli-infra-apply` in `k8s/devops/infra-apply-rbac.yaml` (#11200)."""
    import ast
    from pathlib import Path

    import yaml

    repo_root = Path(__file__).parents[2]
    source = (repo_root / "src" / "devops_cli" / "infra" / "nodes.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    # Map kubectl resource token -> (apiGroup, plural resource, required verbs).
    # Collection reads (no resource name argument) need `list`; named reads need `get`.
    mapping: dict[str, tuple[str, str]] = {
        "node": ("", "nodes"),
        "nodes": ("", "nodes"),
        "pod": ("", "pods"),
        "pods": ("", "pods"),
        "pvc": ("", "persistentvolumeclaims"),
        "pv": ("", "persistentvolumes"),
        "runtimeclasses.node.k8s.io": ("node.k8s.io", "runtimeclasses"),
        "clusters.postgresql.cnpg.io": ("postgresql.cnpg.io", "clusters"),
        "application": ("argoproj.io", "applications"),
    }
    needed: dict[tuple[str, str], set[str]] = {}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Tuple)
            and len(node.elts) >= 2
            and isinstance(node.elts[0], ast.Constant)
            and node.elts[0].value == "get"
            and isinstance(node.elts[1], ast.Constant)
            and isinstance(node.elts[1].value, str)
        ):
            token = node.elts[1].value
            assert token in mapping, f"unknown kubectl get resource {token!r} in infra/nodes.py"
            is_named = len(node.elts) >= 3 and not (
                isinstance(node.elts[2], ast.Constant)
                and isinstance(node.elts[2].value, str)
                and node.elts[2].value.startswith("-")
            )
            verb = "get" if is_named else "list"
            needed.setdefault(mapping[token], set()).add(verb)

    rbac_docs = list(
        yaml.safe_load_all(
            (repo_root / "k8s" / "devops" / "infra-apply-rbac.yaml").read_text(encoding="utf-8")
        )
    )
    role = next(
        doc
        for doc in rbac_docs
        if doc.get("kind") == "ClusterRole" and doc["metadata"]["name"] == "devops-cli-infra-apply"
    )
    allowed: dict[tuple[str, str], set[str]] = {}
    for rule in role["rules"]:
        for group in rule["apiGroups"]:
            for resource in rule["resources"]:
                allowed.setdefault((group, resource), set()).update(rule["verbs"])

    missing = {
        f"{group or 'core'}/{resource}": sorted(verbs - allowed.get((group, resource), set()))
        for (group, resource), verbs in sorted(needed.items())
        if verbs - allowed.get((group, resource), set())
    }
    assert missing == {}
