"""Tests for the native KubernetesService: its caches, its reads and its pod watch.

The service reaches the Kubernetes API only through its source: the `cluster` fixture's fake,
or the real client over a kubeconfig and a service account under `tmp_path`, which loads a
configuration and connects to nothing.
"""

from __future__ import annotations

import itertools
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from devops_cli.config.constants import (
    CONST_K8S_EVENT_ADDED,
    CONST_K8S_EVENT_DELETED,
    CONST_K8S_EVENT_MODIFIED,
)
from devops_cli.config.defaults import DEFAULT_LOG_MAX_LINE_CHARS
from devops_cli.exceptions.k8s import KubernetesContextError
from devops_cli.k8s.api import KubernetesClientSource
from devops_cli.k8s.service import KubernetesService, PodLogStream
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.kubernetes import (
    FAKE_CONTEXT,
    FakeCluster,
    FakeCoreV1,
    node,
    pod,
    service,
)
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS


def _kubeconfig(path: Path, servers: dict[str, str], current: str) -> Path:
    """A kubeconfig with one context, cluster and user for each name in `servers`."""
    clusters = "".join(f"- name: {n}\n  cluster:\n    server: {s}\n" for n, s in servers.items())
    contexts = "".join(
        f"- name: {n}\n  context:\n    cluster: {n}\n    user: {n}\n" for n in servers
    )
    users = "".join(f"- name: {n}\n  user:\n    token: placeholder-{n}\n" for n in servers)
    path.write_text(
        "apiVersion: v1\nkind: Config\n"
        f"clusters:\n{clusters}contexts:\n{contexts}current-context: {current}\nusers:\n{users}",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def service_account(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A pod's service account under `tmp_path`, with the API server's address in the env."""
    directory = tmp_path / "serviceaccount"
    directory.mkdir()
    (directory / "token").write_text("sa-token", encoding="utf-8")
    (directory / "ca.crt").write_text("placeholder certificate", encoding="utf-8")
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "192.0.2.1")
    monkeypatch.setenv("KUBERNETES_SERVICE_PORT", "6443")
    return directory


def _host(apis: Any) -> str:
    return str(apis.core.api_client.configuration.host)


def test_the_process_service_is_one_instance_until_install_and_reset() -> None:
    """`install` replaces the process's service, and `reset_instance` removes what it gave."""
    first = KubernetesService.get_instance()
    fake = FakeCluster()
    installed = KubernetesService.install(fake)
    while_installed = KubernetesService.get_instance()
    KubernetesService.reset_instance()
    after_reset = KubernetesService.get_instance()
    after_reset.load_config(FAKE_CONTEXT)

    assert (
        first is KubernetesService.get_instance(),
        while_installed is installed,
        after_reset is installed,
        fake.connects,
    ) == (False, True, False, [])


def test_the_cluster_fixture_serves_the_process_service(cluster: FakeCluster) -> None:
    cluster.core.answers["list_node"] = [node("node-a")]

    nodes = KubernetesService.get_instance().list_nodes()

    assert ([n.metadata.name for n in nodes], cluster.core.calls, cluster.connects) == (
        ["node-a"],
        [("list_node", {})],
        [FAKE_CONTEXT],
    )


def test_a_kubeconfig_context_wins_over_a_service_account(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, service_account: Path
) -> None:
    servers = {"dev": "https://dev.example.com:6443"}
    monkeypatch.setenv("KUBECONFIG", str(_kubeconfig(tmp_path / "config", servers, "dev")))

    apis = KubernetesClientSource(service_account_dir=service_account).connect("dev")

    assert _host(apis) == "https://dev.example.com:6443"


def test_without_a_kubeconfig_context_the_service_account_connects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, service_account: Path
) -> None:
    servers = {"dev": "https://dev.example.com:6443"}
    monkeypatch.setenv("KUBECONFIG", str(_kubeconfig(tmp_path / "config", servers, "dev")))

    apis = KubernetesClientSource(service_account_dir=service_account).connect("other")

    assert (
        _host(apis),
        apis.core.api_client.configuration.api_key["BearerToken"],
    ) == ("https://192.0.2.1:6443", "bearer sa-token")


def test_without_a_kubeconfig_context_or_service_account_the_connection_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    servers = {"dev": "https://dev.example.com:6443"}
    monkeypatch.setenv("KUBECONFIG", str(_kubeconfig(tmp_path / "config", servers, "dev")))
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)

    with pytest.raises(KubernetesContextError, match="No kubeconfig context named 'other'"):
        KubernetesClientSource(service_account_dir=tmp_path / "none").connect("other")


def test_a_connection_leaves_the_global_default_configuration_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, service_account: Path
) -> None:
    from kubernetes import client

    servers = {"dev": "https://dev.example.com:6443"}
    monkeypatch.setenv("KUBECONFIG", str(_kubeconfig(tmp_path / "config", servers, "dev")))
    before = client.Configuration.get_default_copy().host
    source = KubernetesClientSource(service_account_dir=service_account)

    source.connect("dev")
    source.connect("other")

    assert client.Configuration.get_default_copy().host == before


def test_every_kubeconfig_entry_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first = _kubeconfig(tmp_path / "first", {"dev": "https://dev.example.com:6443"}, "dev")
    second = _kubeconfig(tmp_path / "second", {"prod": "https://prod.example.com:6443"}, "prod")
    monkeypatch.setenv("KUBECONFIG", f"{first}:{second}")
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    source = KubernetesClientSource()

    contexts, _ = source.contexts()

    assert ([ctx["name"] for ctx in contexts], _host(source.connect("prod"))) == (
        ["dev", "prod"],
        "https://prod.example.com:6443",
    )


def test_a_switch_points_the_clients_at_the_context_and_leaves_the_kubeconfig_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    servers = {"dev": "https://dev.example.com:6443", "prod": "https://prod.example.com:6443"}
    kubeconfig = _kubeconfig(tmp_path / "config", servers, "dev")
    kubeconfig.write_text("# kept by the switch\n" + kubeconfig.read_text("utf-8"), "utf-8")
    monkeypatch.setenv("KUBECONFIG", str(kubeconfig))
    before = kubeconfig.read_bytes()
    svc = KubernetesService(KubernetesClientSource())

    svc.switch_context("prod")

    assert (
        kubeconfig.read_bytes() == before,
        svc.core_api("prod").api_client.configuration.host,
    ) == (
        True,
        "https://prod.example.com:6443",
    )


def test_a_switch_connects_to_the_context_and_drops_cached_answers() -> None:
    fake = FakeCluster(contexts=("dev", "prod"), current="dev")
    svc = KubernetesService(fake)
    fake.core.answers["list_node"] = [node("node-a")]
    svc.list_nodes("prod")

    svc.switch_context("prod")
    svc.list_nodes("prod")

    assert (fake.connects, [call for call, _ in fake.core.calls]) == (
        ["prod", "prod"],
        ["list_node", "list_node"],
    )


def test_a_switch_to_a_context_the_kubeconfig_does_not_name_fails() -> None:
    svc = KubernetesService(FakeCluster(contexts=("dev",), current="dev"))

    with pytest.raises(KubernetesContextError, match="does not exist"):
        svc.switch_context("nonexistent")


def test_load_config_connects_once_for_each_context(cluster: FakeCluster) -> None:
    svc = KubernetesService.get_instance()

    results = (
        svc.load_config(FAKE_CONTEXT),
        svc.load_config(FAKE_CONTEXT),
        svc.load_config("other"),
    )

    assert (results, cluster.connects) == ((True, True, False), [FAKE_CONTEXT, "other"])


def test_k8s_service_reachability_is_probed_once_and_cached(cluster: FakeCluster) -> None:
    svc = KubernetesService.get_instance()

    reachable = svc.is_cluster_reachable()
    cached_probe = svc.is_cluster_reachable()

    assert (reachable, cached_probe, svc.server_version(), len(cluster.version.calls)) == (
        True,
        True,
        "v1.34.1",
        1,
    )


def test_k8s_service_reports_unreachable_on_connection_error(cluster: FakeCluster) -> None:
    cluster.unreachable()

    assert KubernetesService.get_instance().is_cluster_reachable() is False


def test_k8s_service_list_contexts(cluster: FakeCluster) -> None:
    ctx_list, active = KubernetesService.get_instance().list_contexts()

    assert ([ctx["name"] for ctx in ctx_list], (active or {}).get("name")) == (
        [FAKE_CONTEXT],
        FAKE_CONTEXT,
    )


def test_k8s_service_list_nodes_caches_the_answer(cluster: FakeCluster) -> None:
    cluster.core.answers["list_node"] = [node("node-1")]
    svc = KubernetesService.get_instance()

    nodes_first = svc.list_nodes()
    nodes_cached = svc.list_nodes()

    assert (len(nodes_first), len(nodes_cached), len(cluster.core.calls)) == (1, 1, 1)


def test_k8s_service_list_pods(cluster: FakeCluster) -> None:
    pods = [pod("pod-1", "custom"), pod("pod-2", "other")]
    cluster.core.answers["list_namespaced_pod"] = pods
    cluster.core.answers["list_pod_for_all_namespaces"] = pods
    svc = KubernetesService.get_instance()

    ns_pods = svc.list_pods(namespace="custom", label_selector="app=web")
    all_pods = svc.list_pods(all_namespaces=True)

    assert ([p.metadata.name for p in ns_pods], len(all_pods), cluster.core.calls) == (
        ["pod-1"],
        2,
        [
            ("list_namespaced_pod", {"namespace": "custom", "label_selector": "app=web"}),
            ("list_pod_for_all_namespaces", {}),
        ],
    )


def test_k8s_service_read_pod_logs(cluster: FakeCluster) -> None:
    """read_pod_logs asks for a bounded tail as a stream and frames it into lines."""
    cluster.core.answers["read_namespaced_pod_log"] = {
        ("default", "pod-1"): "log-line-1\nlog-line-2\n"
    }

    lines = list(KubernetesService.get_instance().read_pod_logs("pod-1", tail_lines=50))

    assert (lines, cluster.core.calls) == (
        ["log-line-1", "log-line-2"],
        [
            (
                "read_namespaced_pod_log",
                {
                    "name": "pod-1",
                    "namespace": "default",
                    "tail_lines": 50,
                    "follow": False,
                    "_preload_content": False,
                },
            )
        ],
    )


def test_k8s_service_read_pod_logs_follow(cluster: FakeCluster) -> None:
    cluster.core.answers["read_namespaced_pod_log"] = "stream-1\nstream-2\n"

    lines = list(KubernetesService.get_instance().read_pod_logs("pod-1", follow=True))

    assert (lines, cluster.core.calls[0][1]["follow"]) == (["stream-1", "stream-2"], True)


def test_k8s_service_read_pod_logs_raises_on_error(cluster: FakeCluster) -> None:
    cluster.core.answers["read_namespaced_pod_log"] = RuntimeError("not found")

    with pytest.raises(KubernetesContextError, match="Failed to read pod logs"):
        KubernetesService.get_instance().read_pod_logs("missing-pod")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("web-svc", "http://203.0.113.10:8080"),
        ("internal-svc", "http://192.0.2.10:30080"),
        ("bad-svc", None),
    ],
)
def test_k8s_service_resolve_service_endpoint(
    cluster: FakeCluster, name: str, expected: str | None
) -> None:
    """The endpoint is the load balancer's address, else a node's address at the node port."""
    cluster.core.answers["list_namespaced_service"] = [
        service("web-svc", port=8080, load_balancer="203.0.113.10"),
        service("internal-svc", port=80, node_port=30080),
    ]
    cluster.core.answers["list_node"] = [node("node-a", addresses={"InternalIP": "192.0.2.10"})]

    assert KubernetesService.get_instance().resolve_service_endpoint(name) == expected


def test_k8s_service_list_exceptions(cluster: FakeCluster) -> None:
    cluster.core.answers["list_node"] = RuntimeError("api down")
    cluster.core.answers["list_namespaced_pod"] = RuntimeError("api down")
    svc = KubernetesService.get_instance()

    with pytest.raises(KubernetesContextError, match="Failed to query cluster nodes"):
        svc.list_nodes()
    with pytest.raises(KubernetesContextError, match="Failed to query pods"):
        svc.list_pods()


def test_k8s_service_cache_expiration(clock: ClockFake) -> None:
    """Verify _get_cached invalidates entries after TTL."""
    svc = KubernetesService(FakeCluster())
    svc._set_cached("test-key", "test-val")
    val_immediate = svc._get_cached("test-key")

    clock.shift(301.0)
    val_expired = svc._get_cached("test-key")
    assert (val_immediate, val_expired) == ("test-val", None)


def test_cache_honours_per_entry_ttl() -> None:
    """A short negative-result TTL expires independently of the default cache TTL.

    Reachability probes cache failures for ~2s so they retry promptly; previously the
    ttl argument was accepted and silently ignored, pinning failures for the full TTL.
    """
    svc = KubernetesService(FakeCluster())

    svc._set_cached("short", "negative", ttl=0.0)
    svc._set_cached("long", "positive")

    assert (svc._get_cached("short"), svc._get_cached("long")) == (None, "positive")


def _raw_pod(name: str, namespace: str = "default", phase: str = "Running") -> dict[str, Any]:
    return {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": name, "namespace": namespace, "resourceVersion": "7"},
        "status": {"phase": phase},
    }


def test_watch_pods_yields_added_modified_and_deleted_events_with_the_pod_status(
    cluster: FakeCluster,
) -> None:
    """Each ADDED, MODIFIED and DELETED event is one `K8sEvent` with the status `kubectl` prints."""
    cluster.core.watch_events = [
        {"type": CONST_K8S_EVENT_ADDED, "object": _raw_pod("streamed-pod")},
        {"type": CONST_K8S_EVENT_MODIFIED, "object": _raw_pod("streamed-pod", phase="Pending")},
        {"type": CONST_K8S_EVENT_DELETED, "object": _raw_pod("streamed-pod")},
    ]
    stream = KubernetesService(cluster).watch_pods(namespace="default")

    events = list(itertools.islice(stream, 3))
    stream.close()

    assert [(e.event_type, e.namespace, e.name, e.status) for e in events] == [
        (CONST_K8S_EVENT_ADDED, "default", "streamed-pod", "Running"),
        (CONST_K8S_EVENT_MODIFIED, "default", "streamed-pod", "Pending"),
        (CONST_K8S_EVENT_DELETED, "default", "streamed-pod", "Running"),
    ]


def test_watch_pods_all_namespaces_asks_for_bookmarks_and_sets_no_timeout(
    cluster: FakeCluster,
) -> None:
    """A `timeout_seconds` key stops the SDK's resume loop, so the watch sends none (#8505)."""
    stream = KubernetesService(cluster).watch_pods(all_namespaces=True, label_selector="app=web")

    assert list(stream) == []

    [(method, kwargs)] = cluster.core.calls
    assert (method, kwargs.get("allow_watch_bookmarks"), "timeout_seconds" in kwargs) == (
        "list_pod_for_all_namespaces",
        True,
        False,
    )
    assert kwargs["label_selector"] == "app=web"


def test_watch_pods_resumes_from_the_bookmark_and_yields_no_bookmark(cluster: FakeCluster) -> None:
    """The SDK reads the resourceVersion of a BOOKMARK and opens the next watch from it."""
    cluster.core.watch_events = [
        {"type": CONST_K8S_EVENT_ADDED, "object": _raw_pod("web-0")},
        {
            "type": "BOOKMARK",
            "object": {"apiVersion": "v1", "kind": "Pod", "metadata": {"resourceVersion": "9"}},
        },
    ]
    stream = KubernetesService(cluster).watch_pods(namespace="default")

    events = list(itertools.islice(stream, 2))
    stream.close()

    versions = [kwargs.get("resource_version") for _, kwargs in cluster.core.calls]
    assert ([(e.event_type, e.name) for e in events], versions) == (
        [(CONST_K8S_EVENT_ADDED, "web-0"), (CONST_K8S_EVENT_ADDED, "web-0")],
        [None, "9"],
    )


def test_watch_pods_ends_with_a_context_error_on_a_second_410_in_a_row(
    cluster: FakeCluster,
) -> None:
    """After a 410 Gone the SDK retries once with the same version, and a second 410 ends it."""
    cluster.core.watch_events = [{"type": CONST_K8S_EVENT_ADDED, "object": _raw_pod("web-0")}]
    stream = KubernetesService(cluster).watch_pods(namespace="default")
    next(stream)
    cluster.core.watch_events = [
        {
            "type": "ERROR",
            "object": {
                "kind": "Status",
                "code": 410,
                "reason": "Expired",
                "message": "too old resource version",
            },
        }
    ]

    with pytest.raises(KubernetesContextError, match="too old resource version"):
        next(stream)

    assert [kwargs.get("resource_version") for _, kwargs in cluster.core.calls] == [None, "7", "7"]


class _QuietResponse:
    """A followed log response: one line, then a read blocked until its socket is shut.

    A container that stops writing leaves the read of its followed log blocked like this.
    """

    def __init__(self) -> None:
        self.shut = threading.Event()
        self.calls: list[str] = []
        self.ended_by_shutdown: bool | None = None

    def stream(self) -> Iterator[bytes]:
        yield b"first\n"
        # Whether the shut socket ended the read, not the bound running out on its own.
        self.ended_by_shutdown = self.shut.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    def shutdown(self) -> None:
        self.calls.append("shutdown")
        self.shut.set()

    def close(self) -> None:
        self.calls.append("close")

    def release_conn(self) -> None:
        self.calls.append("release_conn")


def test_closing_a_followed_log_ends_a_read_blocked_on_a_quiet_container() -> None:
    """Stopping the reader of a quiet container left its connection open for good.

    Closing shuts the socket for reading, which ends the blocked read from any thread;
    the reader then closes the response and returns its connection.
    """
    response = _QuietResponse()
    stream = PodLogStream(response)
    lines: list[str] = []
    reader = threading.Thread(target=lambda: lines.extend(stream), daemon=True)
    reader.start()
    stream.close()
    reader.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    assert (reader.is_alive(), response.ended_by_shutdown, lines, response.calls) == (
        False,
        True,
        ["first"],
        ["shutdown", "close", "release_conn"],
    )


def test_closing_a_followed_log_that_already_ended_is_harmless() -> None:
    """urllib3 refuses to shut a socket it has closed; there is nothing left to stop."""
    response = MagicMock()
    response.stream.return_value = [b"only\n"]
    response.shutdown.side_effect = ValueError("Cannot shutdown socket")
    stream = PodLogStream(response)
    lines = list(stream)
    stream.close()
    assert (lines, response.close.call_count, response.release_conn.call_count) == (
        ["only"],
        1,
        1,
    )


@pytest.mark.parametrize(
    ("chunks", "expected_lines", "cap"),
    [
        ([b"a\nb", b"c\n"], ["a", "bc"], DEFAULT_LOG_MAX_LINE_CHARS),
        ([b"a\n", b"tail"], ["a", "tail"], DEFAULT_LOG_MAX_LINE_CHARS),
        ([b"caf\xc3", b"\xa9\n"], ["café"], DEFAULT_LOG_MAX_LINE_CHARS),
        ([b"\xff\nok\n"], ["\ufffd", "ok"], DEFAULT_LOG_MAX_LINE_CHARS),
        ([b"x" * 15], ["x" * 10, "x" * 5], 10),
        ([b"x" * 10, b"\n"], ["x" * 10], 10),
        ([b"a\x0cb\n"], ["a\x0cb"], DEFAULT_LOG_MAX_LINE_CHARS),
    ],
)
def test_pod_log_stream_framing_scenarios(
    chunks: list[bytes], expected_lines: list[str], cap: int
) -> None:
    """Verify incremental line framing across chunk boundaries, splits, and caps."""
    mock_resp = MagicMock()
    mock_resp.stream.return_value = chunks
    stream = PodLogStream(mock_resp, max_line_chars=cap)
    lines = list(stream)
    assert (lines, mock_resp.close.call_count, mock_resp.release_conn.call_count) == (
        expected_lines,
        1,
        1,
    )


def test_a_fake_core_api_object_records_and_refuses_like_the_real_one() -> None:
    """The fake answers a missing read with 404, records each call, and refuses when down."""
    from kubernetes.client.rest import ApiException
    from urllib3.exceptions import MaxRetryError

    core = FakeCoreV1()
    with pytest.raises(ApiException) as missing:
        core.read_persistent_volume(name="pv-gone")
    FakeCluster(core=core).unreachable()
    with pytest.raises(MaxRetryError) as raised:
        core.list_node()
    assert raised.value is not None

    assert (missing.value.status, core.calls) == (
        404,
        [("read_persistent_volume", {"name": "pv-gone"}), ("list_node", {})],
    )
