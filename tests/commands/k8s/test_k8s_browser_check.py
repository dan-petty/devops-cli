"""`devops k8s browser-check`: the checks of the browser server run in a Job of the cluster (#8122).

The browser pod runs under RuntimeClass `gvisor`, and a `kubectl port-forward` to it answers
`connection refused`, so the command runs the checks in a Job of namespace `devops` whose pod
carries the label `browser-client: "true"`. It then tries TCP 3000 of the browser Service from a
pod of the same namespace with no `browser-client` label, and that connect must be refused.

The tests fake the process edge, the DNS edge and the Playwright driver, and none skips on the state
of the host.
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
from tests.support.fakes.cluster_jobs import CRONJOB
from tests.support.fakes.dns import DnsFake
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


def _is_pod_field(path: str) -> Callable[[ProcessCall], bool]:
    return lambda call: _is_kubectl(call, "get", "pods") and any(path in word for word in call.argv)


@pytest.fixture
def cluster(process_fake: ProcessFake) -> ProcessFake:
    """A cluster that holds CronJob devops-cli and the probe template, runs the check Job to exit
    code 0, and refuses the connect of the label probe."""
    process_fake.answer(
        lambda call: _is_kubectl(call, "get", "cronjob", "service-probe"),
        ProcessAnswer(stdout=_PROBE_TEMPLATE_JSON),
    )
    process_fake.answer(
        lambda call: _is_kubectl(call, "get", "cronjob", "devops-cli"),
        ProcessAnswer(stdout=json.dumps(CRONJOB)),
    )
    process_fake.answer(_is_pod_field("status.phase"), ProcessAnswer(stdout="Running"))
    process_fake.answer(_is_pod_field("terminated.exitCode"), ProcessAnswer(stdout="0"))
    process_fake.answer(lambda call: _is_kubectl(call, "exec"), ProcessAnswer(returncode=1))
    return process_fake


def _check(cli: Callable[..., Any], *args: str) -> Any:
    return cli("k8s", "browser-check", *args)


def _created_job(cluster: ProcessFake) -> dict[str, Any]:
    """The Job of the one create call that the command made."""
    (create,) = [call for call in cluster.calls if _is_kubectl(call, "create")]
    created: dict[str, Any] = json.loads(str(create.stdin))
    return created


def test_the_check_job_carries_the_browser_client_label(
    cli: Callable[..., Any], cluster: ProcessFake
) -> None:
    result = _check(cli)

    job = _created_job(cluster)
    pod = job["spec"]["template"]
    create = next(call.argv for call in cluster.calls if _is_kubectl(call, "create"))
    assert (
        result.exit_code,
        job["metadata"]["labels"][BROWSER_CLIENT_LABEL],
        pod["metadata"]["labels"][BROWSER_CLIENT_LABEL],
        pod["spec"]["containers"][0]["args"],
        pod["spec"]["containers"][0]["image"],
        namespace_of(create),
        [argv for argv in kubectl_calls(cluster) if verb(argv) == "port-forward"],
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
    cli: Callable[..., Any], cluster: ProcessFake
) -> None:
    result = _check(cli)

    (run,) = [argv for argv in kubectl_calls(cluster) if verb(argv) == "run"]
    assert (
        result.exit_code,
        flag(run, "--labels"),
        namespace_of(run),
        verb(kubectl_calls(cluster)[-1]),
    ) == (0, _PROBE_LABELS, "devops", "delete")


def test_the_dry_run_lists_the_job_and_the_probe_and_sends_nothing(
    cli: Callable[..., Any], process_fake: ProcessFake, browser_server: BrowserFake
) -> None:
    result = _check(cli, "--dry-run")

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        process_fake.calls,
        browser_server.started,
        "kubectl -n devops create -f - -o name" in output,
        "kubectl -n devops logs -f" in output,
        "state.terminated.exitCode" in output,
        "kubectl run 'browser-check-probe-<suffix>'" in output,
        "kubectl exec browser-check-probe-<suffix> -> <browser-service>" in output,
        "port-forward" in output,
    ) == (0, [], 0, True, True, True, True, True, False)


def test_the_unlabeled_probe_that_connects_exits_one(
    cli: Callable[..., Any], cluster: ProcessFake
) -> None:
    cluster.answer(lambda call: _is_kubectl(call, "exec"), ProcessAnswer(returncode=0))

    result = _check(cli)

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        f"no {BROWSER_CLIENT_LABEL} label" in output,
        "<browser-service>" in output,
        verb(kubectl_calls(cluster)[-1]),
    ) == (1, True, True, "delete")


def test_a_failed_check_job_exits_one(cli: Callable[..., Any], cluster: ProcessFake) -> None:
    cluster.answer(_is_pod_field("terminated.exitCode"), ProcessAnswer(stdout="1"))

    result = _check(cli)

    job = _created_job(cluster)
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


def test_the_context_option_reaches_every_kubectl_call(
    cli: Callable[..., Any], cluster: ProcessFake
) -> None:
    result = _check(cli, "--context", "test-ctx")

    assert (result.exit_code, {context_of(argv) for argv in kubectl_calls(cluster)}) == (
        0,
        {"test-ctx"},
    )
