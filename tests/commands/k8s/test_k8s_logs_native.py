"""Tests for the kubectl reads of `devops k8s logs` in a pod and their fallback (#9740)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import pytest

from tests.support.fakes.kubernetes import FakeCluster, api_exception
from tests.support.fakes.process import ProcessFake

_IN_CLUSTER_ADDRESS = {"KUBERNETES_SERVICE_HOST", "KUBERNETES_SERVICE_PORT"}


@pytest.mark.parametrize(
    "args",
    [
        ("web-0", "-n", "devops"),
        ("web-0", "-n", "devops", "--follow"),
        ("-q", '{namespace="devops", app="web"}'),
    ],
    ids=["pod", "follow", "logql_fallback"],
)
def test_in_a_pod_each_kubectl_read_gets_the_in_cluster_address(
    cli: Callable[..., Any],
    cluster: FakeCluster,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    args: tuple[str, ...],
) -> None:
    """A pod has no kubeconfig, so kubectl finds the API server only through the two variables
    that Kubernetes sets in each container. Without them, kubectl tried `localhost:8080` and hid
    the cause of a refused read (#9740)."""
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "192.0.2.10")
    monkeypatch.setenv("KUBERNETES_SERVICE_PORT", "443")
    cluster.core.fail("read_namespaced_pod_log", api_exception(403, "Forbidden"))

    cli("k8s", "logs", *args)

    kubectl = [call for call in process_fake.calls if call.argv[:2] == ("kubectl", "logs")]
    assert [_IN_CLUSTER_ADDRESS <= call.extra_allowed_env for call in kubectl] == [True]


def test_a_refused_native_read_leaves_the_defaults_to_kubectl(
    cli: Callable[..., Any], cluster: FakeCluster, process_fake: ProcessFake
) -> None:
    """The native read of a pod with two containers and no `--container` gets 400. kubectl then
    reads the logs and picks the default container itself, as it did before #9740."""
    cluster.core.fail("read_namespaced_pod_log", api_exception(400, "Bad Request"))

    result = cli("k8s", "logs", "web-0", "--tail", "50")

    assert (result.exit_code, [call.argv for call in process_fake.calls]) == (
        0,
        [("kubectl", "logs", "web-0", "--tail=50")],
    )


def test_a_refused_native_read_logs_its_status_and_no_response_text(
    cli: Callable[..., Any],
    cluster: FakeCluster,
    process_fake: ProcessFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The response of the API server can echo request data, so the debug log keeps only the
    exception class and the HTTP status."""
    cluster.core.fail(
        "read_namespaced_pod_log", api_exception(403, "Forbidden", message="token=" + "a" * 40)
    )

    with caplog.at_level(logging.DEBUG, logger="devops_cli.commands.k8s.cluster_context"):
        cli("k8s", "logs", "web-0")

    assert [m for m in caplog.messages if "native log read" in m] == [
        "The native log read of web-0 failed with ApiException 403, so kubectl reads it"
    ]
