"""Reconcile daily LiteLLM gateway OpenRouter spend against OpenRouter Activity API (#6165)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Final

import httpx2

from devops_cli.config.defaults import DEFAULT_HTTP_TIMEOUT_SECONDS
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.http.retry import SERVICE_READ_RETRY, service_error
from devops_cli.prometheus.client import PrometheusClient

OPENROUTER_ACTIVITY_URL: Final[str] = "https://openrouter.ai/api/v1/activity"
OPENROUTER_PROMQL_QUERY: Final[str] = (
    'sum(increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))'
)
DEFAULT_OPENROUTER_TOLERANCE_PERCENT: Final[float] = 5.0


@dataclass(frozen=True, slots=True)
class OpenRouterReconcileResult:
    """Daily comparison between gateway Prometheus spend and OpenRouter activity spend."""

    day: date
    gateway_usd: float
    activity_usd: float
    difference_percent: float
    tolerance_percent: float
    within_tolerance: bool


def evaluation_timestamp(day: date) -> str:
    """Return 00:00:00Z of the day after `day`, closing the full 24h `[1d]` window."""
    next_day = day + timedelta(days=1)
    return f"{next_day.isoformat()}T00:00:00Z"


def percentage_difference(gateway_usd: float, activity_usd: float) -> float:
    """Return absolute percentage difference relative to `activity_usd`."""
    if activity_usd == 0.0:
        return 0.0 if gateway_usd == 0.0 else 100.0
    return abs(gateway_usd - activity_usd) / abs(activity_usd) * 100.0


def _extract_scalar(payload: dict[str, Any]) -> float:
    data = payload.get("data")
    if not isinstance(data, dict):
        return 0.0
    results = data.get("result")
    if not isinstance(results, list) or not results:
        return 0.0
    first = results[0]
    if not isinstance(first, dict):
        return 0.0
    value = first.get("value")
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return 0.0
    return float(value[1])


def gateway_openrouter_spend(
    day: date,
    *,
    prometheus_url: str,
    level: EgressLevel,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> float:
    """Query Prometheus at next UTC midnight for the day's OpenRouter gateway spend."""
    with PrometheusClient(prometheus_url, level, timeout=timeout) as client:
        payload = client.query(OPENROUTER_PROMQL_QUERY, at=evaluation_timestamp(day))
    return _extract_scalar(payload)


def openrouter_activity_spend(
    day: date,
    *,
    api_key: str,
    level: EgressLevel = EgressLevel.PUBLIC,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> float:
    """Fetch OpenRouter's activity rows for `day` and sum `usage` for rows on that day."""
    target_day = day.isoformat()
    with http_client(level, retries=SERVICE_READ_RETRY) as client:
        try:
            response = client.get(
                OPENROUTER_ACTIVITY_URL,
                params={"date": target_day},
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=timeout,
            )
            response.raise_for_status()
        except httpx2.HTTPError as exc:
            raise service_error("OpenRouter", exc) from exc
    payload = response.json()
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return 0.0
    total = 0.0
    for row in rows:
        if not isinstance(row, dict):
            continue
        row_date = row.get("date")
        if row_date is not None and not str(row_date).startswith(target_day):
            continue
        total += float(row.get("usage") or 0.0)
    return total


def reconcile_openrouter_spend(
    day: date,
    *,
    prometheus_url: str,
    api_key: str,
    prometheus_level: EgressLevel,
    activity_level: EgressLevel = EgressLevel.PUBLIC,
    tolerance_percent: float = DEFAULT_OPENROUTER_TOLERANCE_PERCENT,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> OpenRouterReconcileResult:
    """Compare gateway Prometheus spend against OpenRouter activity spend for `day`."""
    gateway_usd = gateway_openrouter_spend(
        day,
        prometheus_url=prometheus_url,
        level=prometheus_level,
        timeout=timeout,
    )
    activity_usd = openrouter_activity_spend(
        day,
        api_key=api_key,
        level=activity_level,
        timeout=timeout,
    )
    diff = percentage_difference(gateway_usd, activity_usd)
    return OpenRouterReconcileResult(
        day=day,
        gateway_usd=gateway_usd,
        activity_usd=activity_usd,
        difference_percent=diff,
        tolerance_percent=tolerance_percent,
        within_tolerance=diff <= tolerance_percent,
    )
