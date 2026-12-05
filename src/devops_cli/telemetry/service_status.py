"""Service status monitoring client for external platforms (GitHub, Cloudflare).

Fetches Atlassian Statuspage v2 summary feeds, parses operational indicators,
key components, and active incidents, and emits OpenTelemetry metrics.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from devops_cli.dry_run.requests import PlannedRequest

import httpx2

from devops_cli.config.constants import (
    CONST_CLOUDFLARE_STATUS_KEY_COMPONENTS,
    CONST_GITHUB_STATUS_KEY_COMPONENTS,
    CONST_MAX_ERROR_DETAIL_LENGTH,
    CONST_STATUSPAGE_HTTP_TIMEOUT_SECONDS,
    CONST_URL_CLOUDFLARE_STATUS_SUMMARY,
    CONST_URL_GITHUB_STATUS_SUMMARY,
)
from devops_cli.exceptions.telemetry import ServiceStatusError
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.models.statuspage import StatuspageComponent, StatuspageSummary
from devops_cli.telemetry.instruments import (
    UPSTREAM_COMPONENT_STATUS,
    UPSTREAM_SERVICE_STATUS,
    emit,
)

logger = logging.getLogger(__name__)


def fetch_statuspage_summary(
    url: str,
    timeout: float = CONST_STATUSPAGE_HTTP_TIMEOUT_SECONDS,
) -> StatuspageSummary:
    """Fetch and parse Atlassian Statuspage v2 summary from target endpoint."""
    try:
        with http_client(level=EgressLevel.PUBLIC, timeout=timeout) as client:
            resp = client.get(url, headers={"User-Agent": "devops-cli"})
            resp.raise_for_status()
            payload = resp.json()
            return StatuspageSummary.model_validate(payload)
    except httpx2.HTTPError as exc:
        safe_msg = str(exc)[:CONST_MAX_ERROR_DETAIL_LENGTH]
        logger.warning("Failed to fetch service status from %s: %s", url, safe_msg)
        raise ServiceStatusError(f"HTTP request failed for {url}: {safe_msg}") from exc
    except Exception as exc:
        safe_msg = str(exc)[:CONST_MAX_ERROR_DETAIL_LENGTH]
        logger.warning("Failed to parse service status from %s: %s", url, safe_msg)
        raise ServiceStatusError(f"Failed to parse status payload from {url}: {safe_msg}") from exc


def fetch_github_status(
    timeout: float = CONST_STATUSPAGE_HTTP_TIMEOUT_SECONDS,
) -> StatuspageSummary:
    """Fetch GitHub published operational status summary."""
    return fetch_statuspage_summary(CONST_URL_GITHUB_STATUS_SUMMARY, timeout=timeout)


def fetch_cloudflare_status(
    timeout: float = CONST_STATUSPAGE_HTTP_TIMEOUT_SECONDS,
) -> StatuspageSummary:
    """Fetch Cloudflare published operational status summary."""
    return fetch_statuspage_summary(CONST_URL_CLOUDFLARE_STATUS_SUMMARY, timeout=timeout)


def fetch_all_service_statuses(
    timeout: float = CONST_STATUSPAGE_HTTP_TIMEOUT_SECONDS,
) -> dict[str, StatuspageSummary]:
    """Fetch published operational statuses for all monitored upstream services."""
    return {
        "github": fetch_github_status(timeout=timeout),
        "cloudflare": fetch_cloudflare_status(timeout=timeout),
    }


def service_status_requests(services: tuple[str, ...]) -> list[PlannedRequest]:
    """Planned HTTP requests for querying statuspage summaries."""
    from devops_cli.dry_run.requests import PlannedRequest

    endpoints = {
        "github": (CONST_URL_GITHUB_STATUS_SUMMARY, "GitHub Statuspage summary"),
        "cloudflare": (CONST_URL_CLOUDFLARE_STATUS_SUMMARY, "Cloudflare Statuspage summary"),
    }
    requests: list[PlannedRequest] = []
    for svc in services:
        if svc in endpoints:
            url, desc = endpoints[svc]
            requests.append(
                PlannedRequest(
                    method="GET",
                    target=desc,
                    argv=("curl", url),
                )
            )
    return requests


def filter_key_components(
    summary: StatuspageSummary,
    service: str,
) -> list[StatuspageComponent]:
    """Filter components down to primary operational components for the given service."""
    if service == "github":
        return [c for c in summary.components if c.name in CONST_GITHUB_STATUS_KEY_COMPONENTS]
    if service == "cloudflare":
        return [c for c in summary.components if c.name in CONST_CLOUDFLARE_STATUS_KEY_COMPONENTS]
    return [c for c in summary.components if not c.group]


def emit_service_status_telemetry(summary: StatuspageSummary, service: str) -> None:
    """Emit upstream service status and key component metrics over OpenTelemetry to Prometheus.

    The value holds the indicator or the component status, so no label does: a new status
    replaces the value of the one series of the service or component (#4701).
    """
    emit(UPSTREAM_SERVICE_STATUS, float(summary.status.severity_code), {"service": service})
    for comp in filter_key_components(summary, service):
        emit(
            UPSTREAM_COMPONENT_STATUS,
            float(comp.status_code),
            {"service": service, "component": comp.name},
        )


def format_status_badge(status_str: str) -> str:
    """Format an operational indicator or component status with appropriate color tag."""
    s = status_str.lower()
    if s in ("operational", "none", "resolved"):
        return f"[bold][status.ok]{status_str}[/status.ok][/bold]"
    if s in ("minor", "degraded_performance", "monitoring"):
        return f"[bold][status.warn]{status_str}[/status.warn][/bold]"
    if s in ("major", "partial_outage", "identified"):
        return f"[status.error]{status_str}[/status.error]"
    return f"[reverse][status.error]{status_str}[/status.error][/reverse]"


def render_statuspage_summary(summary: StatuspageSummary, service_name: str) -> None:
    """Render a structured status panel, key components table, and active incidents."""
    from devops_cli.output import print_panel, print_table

    badge = format_status_badge(summary.status.indicator)
    desc = summary.status.description
    updated = summary.page.updated_at or "-"
    url = summary.page.url

    panel_text = (
        f"Platform: [bold]{service_name}[/bold]\n"
        f"Indicator: {badge} ({desc})\n"
        f"Status Page: [link={url}]{url}[/link]\n"
        f"Updated: [accent]{updated}[/accent]"
    )
    print_panel(panel_text, title=f"{service_name} Operational Status")

    key_comps = filter_key_components(summary, service_name.lower())
    if key_comps:
        comp_columns = [("Component", "accent"), "Status", "Description"]
        comp_rows = [
            [c.name, format_status_badge(c.status), c.description or "-"] for c in key_comps
        ]
        print_table(f"{service_name} Key Components", comp_columns, comp_rows)

    active_inc = summary.active_incidents
    if active_inc:
        inc_columns = [("Incident", "accent"), "Impact", "Status", "Updated"]
        inc_rows = [
            [inc.name, format_status_badge(inc.impact), inc.status, inc.updated_at or "-"]
            for inc in active_inc
        ]
        print_table(f"{service_name} Active Incidents", inc_columns, inc_rows)
