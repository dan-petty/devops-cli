"""Reconcile daily LiteLLM gateway OpenRouter spend against OpenRouter Activity API (#6165, #4422)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Final

import httpx2

from devops_cli.ai.spend.pricing import PricingRegistry
from devops_cli.config.constants import CONST_PRICING_SOURCE_UNKNOWN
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
DEFAULT_OPENROUTER_MODEL_MIN_DIFF_USD: Final[float] = 0.01
DEFAULT_OPENROUTER_MODEL_BAND_PERCENT: Final[float] = 5.0


@dataclass(frozen=True, slots=True)
class OpenRouterModelReconcile:
    """Per-model comparison between OpenRouter billed usage and configured token pricing."""

    model: str
    providers: tuple[str, ...]
    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int
    usage_usd: float
    configured_usd: float | None
    difference_usd: float | None
    unpriced: bool
    within_band: bool


@dataclass(frozen=True, slots=True)
class OpenRouterReconcileResult:
    """Daily comparison between gateway Prometheus spend and OpenRouter activity spend."""

    day: date
    gateway_usd: float
    activity_usd: float
    difference_percent: float
    tolerance_percent: float
    within_tolerance: bool
    models: tuple[OpenRouterModelReconcile, ...] = ()

    @property
    def models_within_band(self) -> bool:
        """Return whether every priced model entry falls within its divergence band."""
        return all(entry.within_band for entry in self.models)


def evaluation_timestamp(day: date) -> str:
    """Return 00:00:00Z of the day after `day`, closing the full 24h `[1d]` window."""
    next_day = day + timedelta(days=1)
    return f"{next_day.isoformat()}T00:00:00Z"


def percentage_difference(gateway_usd: float, activity_usd: float) -> float:
    """Return absolute percentage difference relative to `activity_usd`."""
    if activity_usd == 0.0:
        return 0.0 if gateway_usd == 0.0 else 100.0
    return abs(gateway_usd - activity_usd) / abs(activity_usd) * 100.0


def _within_band(usage_usd: float, configured_usd: float, *, upper_bound: bool) -> bool:
    """Whether the configured cost of a model is within `max(0.01 USD, 5% of billed usage)` of
    its billed `usage`. For an upper-bound price the band is one-sided: a configured cost above
    the billed cost is the ceiling at work, and only an under-priced model fails (#4422, #9244)."""
    difference_usd = usage_usd - configured_usd
    allowed_diff = max(
        DEFAULT_OPENROUTER_MODEL_MIN_DIFF_USD,
        (DEFAULT_OPENROUTER_MODEL_BAND_PERCENT / 100.0) * abs(usage_usd),
    )
    return (difference_usd if upper_bound else abs(difference_usd)) <= allowed_diff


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


def openrouter_activity_rows(
    day: date,
    *,
    api_key: str,
    level: EgressLevel = EgressLevel.PUBLIC,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    """Fetch OpenRouter activity rows filtered to `day`."""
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
        return []
    matched: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        row_date = row.get("date")
        if row_date is not None and not str(row_date).startswith(target_day):
            continue
        matched.append(row)
    return matched


def openrouter_activity_spend(
    day: date,
    *,
    api_key: str,
    level: EgressLevel = EgressLevel.PUBLIC,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> float:
    """Fetch OpenRouter's activity rows for `day` and sum `usage` for rows on that day."""
    rows = openrouter_activity_rows(day, api_key=api_key, level=level, timeout=timeout)
    return sum(float(row.get("usage") or 0.0) for row in rows)


def summarize_openrouter_models(
    rows: Sequence[Mapping[str, Any]],
    *,
    pricing_registry: PricingRegistry | None = None,
) -> tuple[OpenRouterModelReconcile, ...]:
    """Aggregate activity rows by model and check billed vs configured cost within band."""
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        model_name = str(row.get("model") or "").strip() or "unknown"
        grouped[model_name].append(row)

    registry = pricing_registry or PricingRegistry()
    summaries: list[OpenRouterModelReconcile] = []
    for model_name in sorted(grouped):
        model_rows = grouped[model_name]
        providers = tuple(
            sorted(
                {
                    str(row.get("provider_name") or "").strip()
                    for row in model_rows
                    if str(row.get("provider_name") or "").strip()
                }
            )
        )
        prompt_tokens = sum(int(row.get("prompt_tokens") or 0) for row in model_rows)
        cached_tokens = sum(int(row.get("cached_tokens") or 0) for row in model_rows)
        completion_tokens = sum(int(row.get("completion_tokens") or 0) for row in model_rows)
        usage_usd = sum(float(row.get("usage") or 0.0) for row in model_rows)

        pricing = registry.get_pricing(model_name)
        if pricing.source == CONST_PRICING_SOURCE_UNKNOWN:
            summaries.append(
                OpenRouterModelReconcile(
                    model=model_name,
                    providers=providers,
                    prompt_tokens=prompt_tokens,
                    cached_tokens=cached_tokens,
                    completion_tokens=completion_tokens,
                    usage_usd=usage_usd,
                    configured_usd=None,
                    difference_usd=None,
                    unpriced=True,
                    within_band=True,
                )
            )
            continue

        configured_usd = pricing.calculate_cost(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cache_read_tokens=cached_tokens,
        )
        summaries.append(
            OpenRouterModelReconcile(
                model=model_name,
                providers=providers,
                prompt_tokens=prompt_tokens,
                cached_tokens=cached_tokens,
                completion_tokens=completion_tokens,
                usage_usd=usage_usd,
                configured_usd=configured_usd,
                difference_usd=usage_usd - configured_usd,
                unpriced=False,
                within_band=_within_band(
                    usage_usd, configured_usd, upper_bound=pricing.upper_bound
                ),
            )
        )
    return tuple(summaries)


def reconcile_openrouter_spend(
    day: date,
    *,
    prometheus_url: str,
    api_key: str,
    prometheus_level: EgressLevel,
    activity_level: EgressLevel = EgressLevel.PUBLIC,
    tolerance_percent: float = DEFAULT_OPENROUTER_TOLERANCE_PERCENT,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
    pricing_registry: PricingRegistry | None = None,
) -> OpenRouterReconcileResult:
    """Compare gateway Prometheus spend against OpenRouter activity spend and model rates."""
    gateway_usd = gateway_openrouter_spend(
        day,
        prometheus_url=prometheus_url,
        level=prometheus_level,
        timeout=timeout,
    )
    rows = openrouter_activity_rows(
        day,
        api_key=api_key,
        level=activity_level,
        timeout=timeout,
    )
    activity_usd = sum(float(row.get("usage") or 0.0) for row in rows)
    models = summarize_openrouter_models(rows, pricing_registry=pricing_registry)
    diff = percentage_difference(gateway_usd, activity_usd)
    return OpenRouterReconcileResult(
        day=day,
        gateway_usd=gateway_usd,
        activity_usd=activity_usd,
        difference_percent=diff,
        tolerance_percent=tolerance_percent,
        within_tolerance=diff <= tolerance_percent,
        models=models,
    )
