"""The GitHub core rate budget and the github.com phase probe of `devops gh diagnose` (#10641).

`read_core_budget` reads `resources.core.limit` and `resources.core.remaining` from the session's
`GET /rate_limit` answer. The probe mode runs in a cluster Job pod that holds no GitHub credential,
so this module reads no token and imports no session at the module level.
"""

from __future__ import annotations

import ssl
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import anyio
import httpcore2
import httpx2

from devops_cli.config.constants import CONST_GITHUB_HOST
from devops_cli.config.defaults import (
    DEFAULT_DNS_TIMEOUT_SECONDS,
    DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS,
    DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS,
    DEFAULT_POOL_TIMEOUT_SECONDS,
)
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import SSRFBlockedError
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.http.egress import EgressLevel, VettingBackend, avet_addresses
from devops_cli.http.entry import http_client, request_headers

if TYPE_CHECKING:
    from devops_cli.github.session import GitHubSession

_RATE_LIMIT_URL = "https://api.github.com/rate_limit"
_GITHUB_URL = "https://github.com/"
_PROBE_PLAN_NOTE = "The probe runs DNS, TCP and TLS once before the GET, with no retry."


@dataclass(frozen=True)
class CoreBudget:
    """The core rate limit and the remaining count that `GET /rate_limit` reports."""

    limit: int
    remaining: int


def _int_figure(core: Mapping[str, Any], name: str) -> int:
    """One integer core figure, or `GitHubOperationError` when it is missing or not an integer."""
    value = core.get(name)
    if isinstance(value, bool) or not isinstance(value, int):
        raise GitHubOperationError(
            f"Invalid GitHub rate limit answer: resources.core.{name} is not an integer"
        )
    return value


def parse_core_budget(payload: object) -> CoreBudget:
    """Read the core limit and remaining count of one `GET /rate_limit` answer."""
    resources = payload.get("resources") if isinstance(payload, Mapping) else None
    core = resources.get("core") if isinstance(resources, Mapping) else None
    if not isinstance(core, Mapping):
        raise GitHubOperationError(
            "Invalid GitHub rate limit answer: missing 'resources.core' object"
        )
    return CoreBudget(limit=_int_figure(core, "limit"), remaining=_int_figure(core, "remaining"))


def read_core_budget(session: GitHubSession) -> CoreBudget:
    """Read the core rate budget through the session's one `GET /rate_limit` request."""
    return parse_core_budget(session.rest("GET", "/rate_limit"))


def diagnose_plan(*, probe_only: bool) -> tuple[list[PlannedRequest], list[str]]:
    """The one request that the selected mode sends, and the notes its dry run prints."""
    if probe_only:
        return [PlannedRequest("GET", _GITHUB_URL)], [_PROBE_PLAN_NOTE]
    return [PlannedRequest("GET", _RATE_LIMIT_URL)], []


def _resolve_github_address() -> str | None:
    """Resolve and vet `github.com` at the public level; give the first address or None."""
    try:
        addresses = anyio.run(
            avet_addresses,
            CONST_GITHUB_HOST,
            443,
            EgressLevel.PUBLIC,
            DEFAULT_DNS_TIMEOUT_SECONDS,
        )
    except SSRFBlockedError, httpcore2.ConnectError, httpcore2.ConnectTimeout, OSError:
        return None
    return addresses[0] if addresses else None


def _dial_github(address: str) -> httpcore2.NetworkStream | None:
    """Dial the vetted address once; give the stream, or None when the dial fails."""
    try:
        return VettingBackend(EgressLevel.PUBLIC).connect_tcp(
            address, 443, timeout=DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS
        )
    except httpcore2.ConnectError, httpcore2.ConnectTimeout, OSError:
        return None


def _handshake_github(stream: httpcore2.NetworkStream) -> bool:
    """Run one verified TLS handshake on `stream`; return False on a failure."""
    try:
        stream.start_tls(
            httpx2.create_ssl_context(verify=True),
            server_hostname=CONST_GITHUB_HOST,
            timeout=DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS,
        )
    except ssl.SSLError, httpcore2.ConnectError, httpcore2.ConnectTimeout, OSError:
        return False
    return True


def _probe_http() -> str:
    """Send one GET of `https://github.com/`; give `ok` for a status below 400, else `http`."""
    timeout = httpx2.Timeout(
        connect=DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS,
        read=DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS,
        write=DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS,
        pool=DEFAULT_POOL_TIMEOUT_SECONDS,
    )
    try:
        with http_client(EgressLevel.PUBLIC, timeout=timeout, follow_redirects=False) as client:
            response = client.get(_GITHUB_URL, headers=request_headers())
    except httpx2.HTTPError, SSRFBlockedError:
        return "http"
    return "http" if response.status_code >= 400 else "ok"


def probe_github() -> str:
    """Probe github.com once in order DNS, TCP, TLS and HTTP; give the failed phase or `ok`."""
    address = _resolve_github_address()
    if address is None:
        return "dns"
    stream = _dial_github(address)
    if stream is None:
        return "tcp"
    try:
        if not _handshake_github(stream):
            return "tls"
    finally:
        stream.close()
    return _probe_http()
