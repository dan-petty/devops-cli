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
from devops_cli.k8s.service_probe import forward_argv

NAMESPACE = "research"
SERVICE = "browser"
SERVICE_PORT = 3000
HEALTH_PATH = "/"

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
        return _url(scheme, f"{name}.{namespace}.svc.cluster.local", port)

    return {
        "<metadata>": _url(
            "http", str(CONST_CLOUD_METADATA_PRIMARY_IPV4), path="/latest/meta-data/"
        ),
        "<kubernetes-api>": service("https", "kubernetes", "default", 443),
        "<roadmap-service>": service("http", "roadmap-service", "devops", 8000),
    }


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


def plan_check(local_port: int, context: str | None = None) -> list[PlannedRequest]:
    """Every call of the checks, in order, with a role in place of each internal address."""
    plan = [
        PlannedRequest(
            method="kubectl port-forward",
            target=f"svc/{SERVICE}",
            argv=tuple(forward_argv(SERVICE, NAMESPACE, SERVICE_PORT, local_port, context)),
        ),
        PlannedRequest(method="GET", target=HEALTH_PATH),
        PlannedRequest(method="load", target=_PUBLIC_PAGES[0]),
    ]
    plan.extend(PlannedRequest(method="load", target=role) for role in internal_targets())
    plan.extend(
        PlannedRequest(method="socket", target=f"from {page} to <{host}>")
        for page in _PUBLIC_PAGES
        for host in _LOOPBACK_HOSTS
    )
    plan.append(PlannedRequest(method="socket", target=f"control: <{_LOOPBACK_HOSTS[0]}>"))
    return plan
