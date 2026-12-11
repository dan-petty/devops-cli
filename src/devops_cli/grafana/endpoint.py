"""Grafana endpoint resolution and datasource proxy URL builders (#9208)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import quote

from devops_cli.config.settings import get_grafana_token
from devops_cli.exceptions import ConfigurationError
from devops_cli.http.egress import EgressLevel, configured_level
from devops_cli.http.urls import service_base_url
from devops_cli.lang import ERRORS

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings


@dataclass(frozen=True)
class GrafanaEndpoint:
    """Resolved Grafana HTTP endpoint, headers, and SSRF egress level."""

    base_url: str
    headers: dict[str, str]
    level: EgressLevel


def datasource_proxy_base(base_url: str) -> str:
    """Return `<base_url>/api/datasources/proxy/uid` with no duplicate slash."""
    return f"{base_url.rstrip('/')}/api/datasources/proxy/uid"


def datasource_proxy_url(base_url: str, uid: str) -> str:
    """Return `<base_url>/api/datasources/proxy/uid/<uid>` with `uid` percent-encoded."""
    return f"{datasource_proxy_base(base_url)}/{quote(uid, safe='')}"


def resolve_grafana_endpoint(settings: Settings) -> GrafanaEndpoint:
    """Resolve the configured Grafana base URL, auth headers, and egress level.

    Raises `ConfigurationError` (printing nothing) when `grafana.url` is unset or not an HTTP URL.
    """
    if not settings.grafana.url:
        raise ConfigurationError(ERRORS.grafana.url_not_configured, key="grafana.url")
    try:
        base = service_base_url(settings.grafana.url, "grafana.url")
    except ValueError as exc:
        raise ConfigurationError(str(exc), key="grafana.url") from exc
    headers: dict[str, str] = {"Content-Type": "application/json"}
    token = get_grafana_token(settings)
    if token and not token.startswith("*"):
        headers["Authorization"] = f"Bearer {token}"
    else:
        from devops_cli.k8s.credentials import get_or_mint_grafana_auth

        minted_token, basic_auth = get_or_mint_grafana_auth(settings)
        if minted_token:
            headers["Authorization"] = f"Bearer {minted_token}"
        elif basic_auth:
            headers["Authorization"] = basic_auth
    return GrafanaEndpoint(
        base_url=base,
        headers=headers,
        level=configured_level(settings.ai),
    )


__all__ = [
    "GrafanaEndpoint",
    "datasource_proxy_base",
    "datasource_proxy_url",
    "resolve_grafana_endpoint",
]
