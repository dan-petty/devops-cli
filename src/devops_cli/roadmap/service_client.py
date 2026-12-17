"""The client of the roadmap Service read API, for `devops roadmap service` (#4595).

A read is one route of the API and the response model that the route defines, so the route model is
the one definition of each answer. The Service is `service.api.url`. With no URL, a read forwards a
free loopback port to the Service with `kubectl port-forward` and stops the forward at its end.
Each request carries the credential `service.api.cli_token` as a bearer token.
"""

from __future__ import annotations

import contextlib
import socket
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Final
from urllib.parse import urlencode

import httpx2
from pydantic import BaseModel
from pydantic import ValidationError as ModelValidationError

from devops_cli.config.constants import (
    CONST_K8S_DEVOPS_NAMESPACE,
    CONST_ROADMAP_API_OPENAPI_PATH,
    CONST_ROADMAP_API_PREFIX,
    CONST_ROADMAP_SERVICE_DEPLOYMENT,
    CONST_ROADMAP_SERVICE_PORT,
)
from devops_cli.config.settings import Settings, get_service_api_cli_token
from devops_cli.dry_run import PlannedRequest, render_request_plan
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.k8s import ServiceProbeError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.http.retry import SERVICE_READ_RETRY, service_error
from devops_cli.http.urls import append_path, service_base_url
from devops_cli.k8s.service_probe import forward_argv, forward_service
from devops_cli.lang import ERRORS, MESSAGES
from devops_cli.server.routes.roadmap_api import (
    BudgetsResponse,
    HealthResponse,
    ItemResponse,
    ItemsResponse,
    RunsResponse,
)

_URL_SETTING: Final = "service.api.url"
_LOOPBACK_HOST: Final = "127.0.0.1"
_PORT_PLACEHOLDER: Final = "<local-port>"
# The local end of a port-forward as a dry run shows it, with no port yet.
_LOCAL_URL_PLACEHOLDER: Final = "http://127.0.0.1:<local-port>"
_MASKED_AUTHORIZATION: Final = "Authorization: Bearer ***"


@dataclass(frozen=True)
class ServiceRead[Answer: BaseModel]:
    """One GET of the read API: its path under the host, its query and its response model."""

    path: str
    model: type[Answer]
    query: tuple[tuple[str, str], ...] = ()


def _read[Answer: BaseModel](
    route: str, model: type[Answer], **query: str | int | None
) -> ServiceRead[Answer]:
    """The read of `route`, with the query parameters that have a value."""
    given = tuple((name, str(value)) for name, value in query.items() if value is not None)
    return ServiceRead(f"{CONST_ROADMAP_API_PREFIX}/{route}", model, given)


def status_read() -> ServiceRead[HealthResponse]:
    return _read("health", HealthResponse)


def items_read(
    repo: RepoRef, *, limit: int | None, cursor: str | None
) -> ServiceRead[ItemsResponse]:
    return _read(f"repos/{repo.display}/items", ItemsResponse, limit=limit, cursor=cursor)


def item_read(repo: RepoRef, number: int) -> ServiceRead[ItemResponse]:
    return _read(f"repos/{repo.display}/items/{number}", ItemResponse)


def runs_read(
    *,
    repo: RepoRef | None,
    item: int | None,
    row: str | None,
    since: str | None,
    limit: int | None,
    cursor: str | None,
) -> ServiceRead[RunsResponse]:
    return _read(
        "runs",
        RunsResponse,
        repo=None if repo is None else repo.display,
        item=item,
        row=row,
        since=since,
        limit=limit,
        cursor=cursor,
    )


def budgets_read() -> ServiceRead[BudgetsResponse]:
    return _read("budgets", BudgetsResponse)


def _configured_url(settings: Settings) -> str | None:
    """`service.api.url` in its base form, None when it is not set."""
    url = settings.service.api.url
    return service_base_url(url, _URL_SETTING) if url else None


def _free_loopback_port() -> int:
    """A loopback port that no socket holds now, as the kernel chooses it."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((_LOOPBACK_HOST, 0))
        port: int = sock.getsockname()[1]
    return port


@contextlib.contextmanager
def _service_address(settings: Settings) -> Iterator[tuple[str, EgressLevel]]:
    """The base URL of the Service and the egress level of a client of it: the configured URL, else
    the local end of a port-forward that lasts for the block."""
    if url := _configured_url(settings):
        yield url, EgressLevel.PRIVATE
        return
    with contextlib.ExitStack() as forwards:
        try:
            local_url = forwards.enter_context(
                forward_service(
                    service=CONST_ROADMAP_SERVICE_DEPLOYMENT,
                    namespace=CONST_K8S_DEVOPS_NAMESPACE,
                    remote_port=CONST_ROADMAP_SERVICE_PORT,
                    local_port=_free_loopback_port(),
                    health_path=CONST_ROADMAP_API_OPENAPI_PATH,
                )
            )
        except (ServiceProbeError, OSError) as exc:
            raise ConfigurationError(
                ERRORS.config.service_api_unreachable.format(detail=exc), key=_URL_SETTING
            ) from exc
        yield local_url, EgressLevel.LOOPBACK


def _get(url: str, level: EgressLevel, read: ServiceRead[Any], token: str) -> httpx2.Response:
    """The answer of `read` at the Service `url`; a failed request raises its one error line."""
    with http_client(level, retries=SERVICE_READ_RETRY) as client:
        try:
            response = client.get(
                append_path(url, read.path),
                params=dict(read.query) or None,
                headers={"Authorization": f"Bearer {token}"},
            )
            response.raise_for_status()
        except httpx2.HTTPError as exc:
            raise service_error(
                CONST_ROADMAP_SERVICE_DEPLOYMENT, exc, setting=_URL_SETTING
            ) from exc
    return response


def fetch[Answer: BaseModel](read: ServiceRead[Answer], settings: Settings) -> tuple[Answer, Any]:
    """The answer of `read` as its response model, and as the JSON body that the Service gave."""
    token = get_service_api_cli_token(settings)
    if not token:
        raise ConfigurationError(ERRORS.config.service_api_token_missing)
    with _service_address(settings) as (url, level):
        response = _get(url, level, read, token)
    try:
        answer = read.model.model_validate_json(response.content)
    except ModelValidationError as exc:
        detail = ERRORS.http.service_answer_invalid.format(path=read.path, detail=exc)
        raise ValidationError(detail) from exc
    return answer, response.json()


def _planned(read: ServiceRead[Any], url: str | None) -> list[PlannedRequest]:
    """The requests of `fetch`: with no configured `url`, the port-forward and its wait first."""
    query = f"?{urlencode(read.query)}" if read.query else ""
    base = url or _LOCAL_URL_PLACEHOLDER
    get = PlannedRequest(method="GET", target=f"{base}{read.path}{query}")
    if url:
        return [get]
    argv = forward_argv(
        CONST_ROADMAP_SERVICE_DEPLOYMENT,
        CONST_K8S_DEVOPS_NAMESPACE,
        CONST_ROADMAP_SERVICE_PORT,
        _PORT_PLACEHOLDER,
        None,
    )
    return [
        PlannedRequest(method="kubectl port-forward", target="", argv=tuple(argv)),
        PlannedRequest(
            method="GET",
            target=f"{base}{CONST_ROADMAP_API_OPENAPI_PATH}",
            repeat="until the port-forward answers",
        ),
        get,
    ]


def print_plan(read: ServiceRead[Any], settings: Settings) -> None:
    """Print what `fetch` sends, the value of the token masked, and send nothing."""
    render_request_plan(
        MESSAGES.roadmap.service_dry_run,
        _planned(read, _configured_url(settings)),
        notes=[MESSAGES.roadmap.service_dry_run_headers.format(header=_MASKED_AUTHORIZATION)],
    )
