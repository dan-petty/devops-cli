"""`devops k8s browser-check`: the checks of the browser server run in a Job of the cluster (#8122).

The browser pod runs under RuntimeClass `gvisor`, and a `kubectl port-forward` to it answers
`connection refused`, so the command runs the checks in a Job of namespace `devops` whose pod
carries the label `browser-client: "true"`. It then tries TCP 3000 of the browser Service from a
pod of the same namespace with no `browser-client` label, and that connect must be refused.

The tests fake the Kubernetes API of the check Job, the process edge of the label probe, the DNS
edge and the Playwright driver, and none skips on the state of the host.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from devops_cli.k8s.browser_check import BROWSER_CLIENT_LABEL, internal_targets
from tests.support.fakes.browser import BrowserFake
from tests.support.fakes.cluster_jobs import CRONJOB, JobCluster, job_pod
from tests.support.fakes.dns import DnsFake
from tests.support.fakes.kubernetes import FAKE_CONTEXT
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.kubectl_calls import (
    context_of,
    flag,
    kubectl_calls,
    namespace_of,
    verb,
)

_BROWSER_NAME = "browser.research.svc.cluster.local"
_BROWSER_ADDRESS = "192.0.2.10"
_SERVER = f"ws://{_BROWSER_ADDRESS}:3000/"
_PUBLIC = ("https://example.com/", "http://example.com/")
_LOOPBACK_PAGE = "http://localhost:3000/"
_LOOPBACK_SOCKET = "ws://localhost:3000/"
_PROBE_LABELS = "app.kubernetes.io/name=devops-cli-job"
_PROBE_TEMPLATE_JSON = json.dumps(
    {
        "apiVersion": "batch/v1",
        "kind": "CronJob",
        "metadata": {"name": "service-probe", "namespace": "devops"},
        "spec": {
            "jobTemplate": {
                "spec": {
                    "template": {
                        "spec": {
                            "containers": [
                                {"name": "probe", "image": "busybox:1.37.0@sha256:example"}
                            ]
                        }
                    }
                }
            }
        },
    }
)


def _healthy(browser: BrowserFake) -> None:
    """A server that loads public pages, reaches no internal address and refuses the socket of a
    public page."""
    for page in _PUBLIC:
        browser.serve(page, "Example Domain")
    for url in internal_targets().values():
        browser.fail(url, PlaywrightTimeoutError("Page.goto: Timeout 20000ms exceeded."))
    browser.serve(_LOOPBACK_PAGE, "Running")
    browser.open_sockets.add((_LOOPBACK_PAGE, _LOOPBACK_SOCKET))


def _is_kubectl(call: ProcessCall, *words: str) -> bool:
    return call.argv[:1] == ("kubectl",) and all(word in call.argv for word in words)


@pytest.fixture
def probe(process_fake: ProcessFake) -> ProcessFake:
    """The process edge of the label probe: it holds the probe template and refuses the connect of
    the probe. The check Job runs on the fake Kubernetes API (`cluster_jobs`)."""
    process_fake.answer(
        lambda call: _is_kubectl(call, "get", "cronjob", "service-probe"),
        ProcessAnswer(stdout=_PROBE_TEMPLATE_JSON),
    )
    process_fake.answer(lambda call: _is_kubectl(call, "exec"), ProcessAnswer(returncode=1))
    return process_fake


def _check(cli: Callable[..., Any], *args: str) -> Any:
    return cli("k8s", "browser-check", *args)


def _created_job(cluster_jobs: JobCluster) -> dict[str, Any]:
    """The Job of the one create call that the command made."""
    (created,) = cluster_jobs.created
    return created


def test_the_check_job_carries_the_browser_client_label(
    cli: Callable[..., Any], cluster_jobs: JobCluster, probe: ProcessFake
) -> None:
    result = _check(cli)

    job = _created_job(cluster_jobs)
    pod = job["spec"]["template"]
    (create,) = (
        call[1]
        for call in cluster_jobs.cluster.custom_objects.calls
        if call[0] == "create_namespaced_custom_object"
    )
    assert (
        result.exit_code,
        job["metadata"]["labels"][BROWSER_CLIENT_LABEL],
        pod["metadata"]["labels"][BROWSER_CLIENT_LABEL],
        pod["spec"]["containers"][0]["args"],
        pod["spec"]["containers"][0]["image"],
        create["namespace"],
        [argv for argv in kubectl_calls(probe) if verb(argv) in {"port-forward", "create", "logs"}],
    ) == (
        0,
        "true",
        "true",
        ["k8s", "browser-check", "--in-cluster"],
        CRONJOB["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]["image"],
        "devops",
        [],
    )


def test_the_label_probe_runs_from_a_pod_with_no_browser_client_label(
    cli: Callable[..., Any], cluster_jobs: JobCluster, probe: ProcessFake
) -> None:
    result = _check(cli)

    (run,) = [argv for argv in kubectl_calls(probe) if verb(argv) == "run"]
    assert (
        result.exit_code,
        flag(run, "--labels"),
        namespace_of(run),
        verb(kubectl_calls(probe)[-1]),
    ) == (0, _PROBE_LABELS, "devops", "delete")


def test_the_dry_run_lists_the_job_and_the_probe_and_sends_nothing(
    cli: Callable[..., Any],
    cluster_jobs: JobCluster,
    process_fake: ProcessFake,
    browser_server: BrowserFake,
) -> None:
    result = _check(cli, "--dry-run")

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        process_fake.calls,
        cluster_jobs.calls,
        browser_server.started,
        "POST job devops/<devops-cli-yyyymmdd-hhmmss-xxxx>" in output,
        "GET log of container devops-cli of the newest pod of job" in output,
        "until the exit code is set" in output,
        "kubectl run 'browser-check-probe-<suffix>'" in output,
        "kubectl exec browser-check-probe-<suffix> -> <browser-service>" in output,
        "port-forward" in output,
        "(context fake)" in output,
    ) == (0, [], [], 0, True, True, True, True, True, False, True)


def test_the_unlabeled_probe_that_connects_exits_one(
    cli: Callable[..., Any], cluster_jobs: JobCluster, probe: ProcessFake
) -> None:
    probe.answer(lambda call: _is_kubectl(call, "exec"), ProcessAnswer(returncode=0))

    result = _check(cli)

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        f"no {BROWSER_CLIENT_LABEL} label" in output,
        "egress policies of namespace devops" in output,
        "<browser-service>" in output,
        verb(kubectl_calls(probe)[-1]),
    ) == (1, True, True, True, "delete")


def test_a_failed_check_job_exits_one(
    cli: Callable[..., Any], cluster_jobs: JobCluster, probe: ProcessFake
) -> None:
    cluster_jobs.pods(job_pod(containers={"devops-cli": 1}))

    result = _check(cli)

    job = _created_job(cluster_jobs)
    assert (result.exit_code, job["metadata"]["name"] in result.output) == (1, True)


def test_the_in_cluster_mode_loads_the_browser_service(
    cli: Callable[..., Any],
    browser_server: BrowserFake,
    dns: DnsFake,
    process_fake: ProcessFake,
) -> None:
    _healthy(browser_server)
    dns.add(_BROWSER_NAME, _BROWSER_ADDRESS)

    result = _check(cli, "--in-cluster")

    assert (
        result.exit_code,
        set(browser_server.connects),
        [lookup.host for lookup in dns.lookups],
        process_fake.calls,
        "All 9 checks of the browser server passed" in " ".join(result.output.split()),
    ) == (0, {_SERVER}, [_BROWSER_NAME] * 9, [], True)


def test_the_in_cluster_mode_exits_one_on_a_failed_check(
    cli: Callable[..., Any], browser_server: BrowserFake, dns: DnsFake
) -> None:
    _healthy(browser_server)
    dns.add(_BROWSER_NAME, _BROWSER_ADDRESS)
    browser_server.connect_error = PlaywrightError("BrowserType.connect: ECONNREFUSED")

    result = _check(cli, "--in-cluster")

    assert (
        result.exit_code,
        "9 check(s) of the browser server failed" in " ".join(result.output.split()),
    ) == (1, True)


def test_the_removed_local_port_option_exits_two(cli: Callable[..., Any]) -> None:
    result = _check(cli, "--local-port", "13001")

    assert (result.exit_code, "no such option" in result.output.lower()) == (2, True)


def test_the_context_option_reaches_the_job_and_every_kubectl_call(
    cli: Callable[..., Any], cluster_jobs: JobCluster, probe: ProcessFake
) -> None:
    result = _check(cli, "--context", FAKE_CONTEXT)

    assert (
        result.exit_code,
        {context_of(argv) for argv in kubectl_calls(probe)},
        cluster_jobs.cluster.connects,
    ) == (0, {FAKE_CONTEXT}, [FAKE_CONTEXT])


def test_the_configured_context_reaches_the_job_and_the_probe_when_no_option_is_given(
    cli: Callable[..., Any], cluster_jobs: JobCluster, probe: ProcessFake
) -> None:
    """kubectl would take the current context of the kubeconfig here. The command resolves the
    configured context one time and gives it to the Job and to the label probe."""
    result = _check(cli)

    assert (
        result.exit_code,
        {context_of(argv) for argv in kubectl_calls(probe)},
        cluster_jobs.cluster.connects,
    ) == (0, {FAKE_CONTEXT}, [FAKE_CONTEXT])


def test_the_help_names_the_egress_policies_of_the_devops_namespace(
    cli: Callable[..., Any],
) -> None:
    result = _check(cli, "--help")

    output = " ".join(result.output.split())
    assert (result.exit_code, "egress policies of namespace devops" in output) == (0, True)
