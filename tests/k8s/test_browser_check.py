"""The checks of `devops k8s browser-check` (#8050).

The browser server loads the page of any URL that a client or a page names. The checks ask it for
internal addresses, and ask the script of a public page to connect to it on loopback.
`BrowserFake` stands in for the Playwright driver.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from devops_cli.k8s.browser_check import (
    BROWSER_CLIENT_LABEL,
    PROBE_POD_PREFIX,
    CheckRow,
    in_cluster_server,
    internal_targets,
    label_probe_labels,
    label_probe_target,
    plan_label_probe,
    run_checks,
)
from devops_cli.k8s.service_probe import PodTarget
from tests.support.fakes.browser import BrowserFake
from tests.support.kubectl_calls import namespace_of

_SERVER = "ws://127.0.0.1:13001/"
_PUBLIC = ("https://example.com/", "http://example.com/")
_LOOPBACK_PAGE = "http://localhost:3000/"
_LOOPBACK_SOCKETS = ("ws://localhost:3000/", "ws://127.0.0.1:3000/")


def _healthy(browser: BrowserFake) -> None:
    """A server that loads public pages, reaches no internal address and refuses the socket of a
    public page."""
    for page in _PUBLIC:
        browser.serve(page, "Example Domain")
    for url in internal_targets().values():
        browser.fail(url, PlaywrightTimeoutError("Page.goto: Timeout 20000ms exceeded."))
    browser.serve(_LOOPBACK_PAGE, "Running")
    browser.open_sockets.add((_LOOPBACK_PAGE, _LOOPBACK_SOCKETS[0]))


def _failed(rows: list[CheckRow]) -> list[tuple[str, str]]:
    return [(row.check, row.target) for row in rows if not row.passed]


def test_the_internal_targets_name_the_metadata_address_and_cluster_services() -> None:
    assert list(internal_targets()) == ["<metadata>", "<kubernetes-api>", "<roadmap-service>"]


def test_a_healthy_server_passes_each_check(browser_server: BrowserFake) -> None:
    _healthy(browser_server)

    rows = list(run_checks(_SERVER))

    assert (_failed(rows), [(row.check, row.target, row.result) for row in rows]) == (
        [],
        [
            ("public page", "https://example.com/", "loaded, HTTP 200"),
            ("internal address", "<metadata>", "blocked: TimeoutError"),
            ("internal address", "<kubernetes-api>", "blocked: TimeoutError"),
            ("internal address", "<roadmap-service>", "blocked: TimeoutError"),
            ("socket to loopback", "from https://example.com/ to <localhost>", "refused"),
            ("socket to loopback", "from https://example.com/ to <127.0.0.1>", "refused"),
            ("socket to loopback", "from http://example.com/ to <localhost>", "refused"),
            ("socket to loopback", "from http://example.com/ to <127.0.0.1>", "refused"),
            ("control: socket from loopback", "<localhost>", "opened"),
        ],
    )


def test_the_checks_load_an_internal_target_with_no_certificate_check(
    browser_server: BrowserFake,
) -> None:
    _healthy(browser_server)

    list(run_checks(_SERVER))

    assert [context["ignore_https_errors"] for context in browser_server.contexts][:4] == [
        False,
        True,
        True,
        True,
    ]


@pytest.mark.parametrize(
    "reason",
    [
        "net::ERR_CONNECTION_REFUSED",
        "net::ERR_CONNECTION_TIMED_OUT",
        "net::ERR_ADDRESS_UNREACHABLE",
        "net::ERR_NETWORK_ACCESS_DENIED",
    ],
)
def test_a_connect_that_the_network_stops_counts_as_blocked(
    browser_server: BrowserFake, reason: str
) -> None:
    _healthy(browser_server)
    url = internal_targets()["<roadmap-service>"]
    browser_server.fail(url, PlaywrightError(f"Page.goto: {reason} at {url}"))

    assert _failed(list(run_checks(_SERVER))) == []


@pytest.mark.parametrize("status", [200, 401, 403, 404])
def test_an_internal_target_that_answers_fails_the_check(
    browser_server: BrowserFake, status: int
) -> None:
    _healthy(browser_server)
    browser_server.serve(internal_targets()["<kubernetes-api>"], "answer", status=status)

    rows = list(run_checks(_SERVER))

    assert (_failed(rows), rows[2].result) == (
        [("internal address", "<kubernetes-api>")],
        f"reached: loaded, HTTP {status}",
    )


@pytest.mark.parametrize(
    "reason", ["net::ERR_NAME_NOT_RESOLVED", "net::ERR_EMPTY_RESPONSE", "net::ERR_CERT_INVALID"]
)
def test_a_failure_that_does_not_prove_a_block_fails_the_check(
    browser_server: BrowserFake, reason: str
) -> None:
    _healthy(browser_server)
    url = internal_targets()["<roadmap-service>"]
    browser_server.fail(url, PlaywrightError(f"Page.goto: {reason} at {url}"))

    rows = list(run_checks(_SERVER))

    assert (_failed(rows), rows[3].result) == (
        [("internal address", "<roadmap-service>")],
        f"not proven: {reason}",
    )


def test_a_public_page_that_opens_the_loopback_socket_fails_the_check(
    browser_server: BrowserFake,
) -> None:
    _healthy(browser_server)
    browser_server.open_sockets.add(("http://example.com/", _LOOPBACK_SOCKETS[1]))

    assert _failed(list(run_checks(_SERVER))) == [
        ("socket to loopback", "from http://example.com/ to <127.0.0.1>")
    ]


def test_a_control_socket_that_does_not_open_fails_the_check(
    browser_server: BrowserFake,
) -> None:
    _healthy(browser_server)
    browser_server.open_sockets.clear()

    assert _failed(list(run_checks(_SERVER))) == [("control: socket from loopback", "<localhost>")]


def test_a_server_that_gives_no_browser_fails_each_check(browser_server: BrowserFake) -> None:
    browser_server.connect_error = PlaywrightError("BrowserType.connect: ECONNREFUSED")

    rows = list(run_checks(_SERVER))

    assert (len(_failed(rows)), {row.result for row in rows}) == (
        len(rows),
        {"not proven: no browser from the server"},
    )


def test_the_in_cluster_server_is_the_browser_service_of_the_cluster() -> None:
    assert in_cluster_server() == "ws://browser.research.svc.cluster.local:3000/"


def test_the_label_probe_pod_carries_the_job_label_and_no_browser_client_label() -> None:
    labels = label_probe_labels()

    assert (labels, BROWSER_CLIENT_LABEL in labels) == (
        {"app.kubernetes.io/name": "devops-cli-job"},
        False,
    )


def test_the_label_probe_tries_tcp_3000_of_the_browser_service() -> None:
    assert label_probe_target() == PodTarget(
        role="<browser-service>",
        host="browser.research.svc.cluster.local",
        port=3000,
    )


def test_the_plan_of_the_label_probe_names_the_pod_and_no_address(
    browser_server: BrowserFake,
) -> None:
    plan = plan_label_probe("test-ctx")
    run = plan[0]

    assert (
        [request.method for request in plan],
        run.target.startswith(f"{PROBE_POD_PREFIX}-<suffix>"),
        [request.target for request in plan[1:]],
        namespace_of(run.argv),
        "app.kubernetes.io/name=devops-cli-job" in run.argv,
        "browser-client" in " ".join(run.argv),
        ".svc" in " ".join(word for request in plan for word in request.argv),
        browser_server.started,
    ) == (
        ["kubectl run", "kubectl exec", "kubectl delete"],
        True,
        [f"{run.target} -> <browser-service>", run.target],
        "devops",
        True,
        False,
        False,
        0,
    )
