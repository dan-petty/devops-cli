"""Planned requests for Prometheus commands in dry-run mode.

A dry run makes zero external requests and returns ordered PlannedRequest items (#412, #886).
"""

from __future__ import annotations

from urllib.parse import quote

from devops_cli.config.settings import load_settings
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.http.urls import service_base_url


def dry_run_base_url() -> str:
    """Return the Prometheus base URL safely for dry-run request planning."""
    settings = load_settings()
    if settings.prometheus.url:
        try:
            return service_base_url(settings.prometheus.url, "prometheus.url")
        except ValueError:
            pass
    return "https://prometheus.example.com"


def plan_prometheus_query(
    base_url: str,
    expr: str,
    at: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for prometheus query."""
    target = f"{base_url}/api/v1/query?query={quote(expr)}"
    if at:
        target += f"&time={quote(at)}"
    return [
        PlannedRequest(
            method="GET",
            target=target,
        )
    ]


def plan_prometheus_query_range(
    base_url: str,
    expr: str,
    start: str,
    end: str,
    step: str,
) -> list[PlannedRequest]:
    """Generate planned requests for prometheus query-range."""
    target = f"{base_url}/api/v1/query_range?query={quote(expr)}&start={quote(start)}&end={quote(end)}&step={quote(step)}"
    return [
        PlannedRequest(
            method="GET",
            target=target,
        )
    ]


def plan_prometheus_analyze(
    base_url: str,
    expr: str,
    start: str,
    end: str,
    step: str,
) -> list[PlannedRequest]:
    """Generate planned requests for prometheus analyze."""
    target = f"{base_url}/api/v1/query_range?query={quote(expr)}&start={quote(start)}&end={quote(end)}&step={quote(step)}"
    return [
        PlannedRequest(
            method="GET",
            target=target,
        )
    ]


def plan_prometheus_labels(base_url: str, selector: str, start: str) -> list[PlannedRequest]:
    """Generate planned requests for a read of the label names of one selector."""
    return [
        PlannedRequest(
            method="GET",
            target=f"{base_url}/api/v1/labels?match[]={quote(selector)}&start={quote(start)}",
        )
    ]


def plan_prometheus_alerts(base_url: str) -> list[PlannedRequest]:
    """Generate planned requests for prometheus alerts."""
    return [
        PlannedRequest(
            method="GET",
            target=f"{base_url}/api/v1/alerts",
        )
    ]


def plan_prometheus_rules(base_url: str) -> list[PlannedRequest]:
    """Generate planned requests for prometheus rules."""
    return [
        PlannedRequest(
            method="GET",
            target=f"{base_url}/api/v1/rules",
        )
    ]


def plan_prometheus_targets(base_url: str) -> list[PlannedRequest]:
    """Generate planned requests for prometheus targets."""
    return [
        PlannedRequest(
            method="GET",
            target=f"{base_url}/api/v1/targets",
        )
    ]
