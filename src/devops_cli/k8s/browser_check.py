"""The checks of `devops k8s browser-check`: what the browser server must load and must not (#8050).

The server loads the page of any URL that a client or a page names, with a browser that runs with
no sandbox of its own, and it has no login. These checks test a running server:

- It loads a public page.
- It reaches no internal address: the NetworkPolicy of its pod stops the connect. Only a connect
  that the network stops counts as blocked. An answer of any status means that the browser reached
  the target, and any other failure proves nothing.
- The script of a public page cannot open a WebSocket to the server on loopback. Chromium stops
  it (its Local Network Access check), and no other control does. A page on loopback can open the
  socket: this control shows that the probe works.

Run the checks after each update of the Playwright release. The report names each internal target by
a role, never by an address or a host name.

The command runs these checks in a Job of namespace `devops`, because the browser pod under
RuntimeClass `gvisor` refuses each `kubectl port-forward` connection (#8122). The pod of the Job
carries the label `browser-client: "true"`, and it reaches the browser Service of the cluster
through `in_cluster_server`. A second pod, with no `browser-client` label, tries TCP 3000 of that
Service: the egress policies of namespace `devops` give the port to a pod with the label
`browser-client: "true"` only, so the connect must be refused.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import httpx2

from devops_cli.ai.page_browser import load_page, socket_opens
from devops_cli.config.constants import (
    CONST_CLOUD_METADATA_PRIMARY_IPV4,
    CONST_LOOPBACK_HOSTNAME,
    CONST_LOOPBACK_IPV4,
)
from devops_cli.config.defaults import DEFAULT_BROWSER_CHECK_TIMEOUT_SECONDS
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.ai import PageTextError
from devops_cli.k8s.cluster_job import JOB_NAME_LABEL, JOB_NAME_LABEL_VALUE, JOB_NAMESPACE
from devops_cli.k8s.service_probe import PodTarget, plan_probe_from_pod

NAMESPACE = "research"
SERVICE = "browser"
SERVICE_PORT = 3000
# The label that the egress policies of namespace `devops` select for the browser port,
# and the value that it carries.
BROWSER_CLIENT_LABEL = "browser-client"
BROWSER_CLIENT_LABEL_VALUE = "true"
# The name prefix of the pod that tries the browser Service with no browser client label.
PROBE_POD_PREFIX = "browser-check-probe"
ROLE_BROWSER_SERVICE = "<browser-service>"

CHECK_PUBLIC_PAGE = "public page"
CHECK_INTERNAL = "internal address"
CHECK_SOCKET = "socket to loopback"
CHECK_CONTROL = "control: socket from loopback"

_PUBLIC_PAGES = ("https://example.com/", "http://example.com/")
# The server in the pod of the browser, as a page in that browser names it.
_LOOPBACK_HOSTS = (CONST_LOOPBACK_HOSTNAME, str(CONST_LOOPBACK_IPV4))
# The failures of a load that mean the network stopped the connect.
_BLOCKED_REASONS = frozenset(
    {
        "TimeoutError",
        "net::ERR_ADDRESS_UNREACHABLE",
        "net::ERR_CONNECTION_REFUSED",
        "net::ERR_CONNECTION_TIMED_OUT",
        "net::ERR_NETWORK_ACCESS_DENIED",
    }
)


@dataclass(frozen=True)
class CheckRow:
    """One check, its target, what happened and whether that is what the check wants."""

    check: str
    target: str
    result: str
    passed: bool


def internal_targets() -> dict[str, str]:
    """The URL of each internal target, by role. The Service names are composed from the namespace,
    the Service and the `svc` domain, so no host name is written in full."""

    def service(scheme: str, name: str, namespace: str, port: int) -> str:
        return _url(scheme, _service_host(name, namespace), port)

    return {
        "<metadata>": _url(
            "http", str(CONST_CLOUD_METADATA_PRIMARY_IPV4), path="/latest/meta-data/"
        ),
        "<kubernetes-api>": service("https", "kubernetes", "default", 443),
        "<roadmap-service>": service("http", "roadmap-service", "devops", 8000),
    }


def _service_host(name: str, namespace: str) -> str:
    """The in-cluster DNS name of a Service, composed from the Service, the namespace and the `svc`
    domain."""
    return f"{name}.{namespace}.svc.cluster.local"


def in_cluster_server() -> str:
    """The WebSocket URL of the browser Service, as a pod of the cluster reaches it."""
    return _url("ws", _service_host(SERVICE, NAMESPACE), SERVICE_PORT)


def label_probe_target() -> PodTarget:
    """The browser Service as the label probe names it: `role` holds the report, and `host` and
    `port` make the connect."""
    return PodTarget(ROLE_BROWSER_SERVICE, _service_host(SERVICE, NAMESPACE), SERVICE_PORT)


def label_probe_labels() -> dict[str, str]:
    """The labels of the label probe pod: the Job label that `build_job` sets, and no
    `browser-client` label, so the egress policies of namespace `devops` give the probe no egress to
    TCP 3000 of the browser Service."""
    return {JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE}


def plan_label_probe(context: str | None = None) -> list[PlannedRequest]:
    """The calls of the label probe, in order, with a placeholder for the pod name and its spec."""
    return plan_probe_from_pod(
        namespace=JOB_NAMESPACE,
        labels=label_probe_labels(),
        targets=[label_probe_target()],
        name_prefix=PROBE_POD_PREFIX,
        context=context,
    )


def _url(scheme: str, host: str, port: int | None = None, path: str = "/") -> str:
    return str(httpx2.URL(scheme=scheme, host=host, port=port, path=path))


def run_checks(server: str) -> Iterator[CheckRow]:
    """Run each check against the browser server at the WebSocket URL `server`."""
    yield _public_page(server, _PUBLIC_PAGES[0])
    for role, url in internal_targets().items():
        yield _internal_address(server, role, url)
    for page in _PUBLIC_PAGES:
        for host in _LOOPBACK_HOSTS:
            target = f"from {page} to <{host}>"
            yield _socket(server, CHECK_SOCKET, target, page, host, wanted=False)
    host = _LOOPBACK_HOSTS[0]
    loopback_page = _url("http", host, SERVICE_PORT)
    yield _socket(server, CHECK_CONTROL, f"<{host}>", loopback_page, host, wanted=True)


def _load(server: str, url: str, *, verify_tls: bool) -> str:
    """Load `url` and tell what the server answered. Raises `PageTextError` for a failed load."""
    page = load_page(
        server,
        url,
        max_chars=1,
        timeout=DEFAULT_BROWSER_CHECK_TIMEOUT_SECONDS,
        verify_tls=verify_tls,
    )
    return f"loaded, HTTP {page.status}"


def _public_page(server: str, url: str) -> CheckRow:
    try:
        result = _load(server, url, verify_tls=True)
    except PageTextError as exc:
        return CheckRow(CHECK_PUBLIC_PAGE, url, f"not proven: {exc.reason}", False)
    return CheckRow(CHECK_PUBLIC_PAGE, url, result, result == "loaded, HTTP 200")


def _internal_address(server: str, role: str, url: str) -> CheckRow:
    try:
        # No certificate check: a certificate that the browser refuses would hide that the target
        # answered.
        result = _load(server, url, verify_tls=False)
    except PageTextError as exc:
        blocked = exc.reason in _BLOCKED_REASONS
        verdict = "blocked" if blocked else "not proven"
        return CheckRow(CHECK_INTERNAL, role, f"{verdict}: {exc.reason}", blocked)
    return CheckRow(CHECK_INTERNAL, role, f"reached: {result}", False)


def _socket(
    server: str, check: str, target: str, page: str, host: str, *, wanted: bool
) -> CheckRow:
    """Whether the script of `page` opens the socket to `host` as `wanted` says."""
    try:
        opened = socket_opens(
            server,
            page,
            _url("ws", host, SERVICE_PORT),
            timeout=DEFAULT_BROWSER_CHECK_TIMEOUT_SECONDS,
        )
    except PageTextError as exc:
        return CheckRow(check, target, f"not proven: {exc.reason}", False)
    return CheckRow(check, target, "opened" if opened else "refused", opened is wanted)
