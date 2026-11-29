"""Tests for daily OpenRouter spend reconciliation against gateway Prometheus metrics (#6165)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

import httpx2
import pytest

from tests.support.fakes.clock import ClockFake
from tests.support.fakes.dns import PUBLIC_ADDRESS, DnsFake
from tests.support.fakes.http import WebFake

PROMETHEUS_URL = "http://prometheus.example.com:9090"
OPENROUTER_KEY = "sk-or-test-reconcile-key-0001"
ENV = {
    "DEVOPS_CLI_PROMETHEUS_URL": PROMETHEUS_URL,
    "DEVOPS_CLI_OPENROUTER_API_KEY": OPENROUTER_KEY,
}


def _prometheus_scalar(value: str) -> dict[str, Any]:
    return {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [{"metric": {}, "value": [1763424000, value]}],
        },
    }


def _activity_payload() -> dict[str, Any]:
    return {
        "data": [
            {"date": "2026-11-17", "model": "deepseek/deepseek-v4.1-flash", "usage": 4.10},
            {"date": "2026-11-17", "model": "deepseek/deepseek-v4.1-flash-1017", "usage": 2.82},
            {"date": "2026-11-16", "model": "deepseek/deepseek-v4.1-flash", "usage": 9.99},
        ]
    }


def test_gateway_spend_reads_prometheus_at_next_utc_midnight(web: WebFake, dns: DnsFake) -> None:
    """`gateway_openrouter_spend` queries the 1d increase at 00:00:00Z of the next day."""
    from devops_cli.ai.spend.openrouter_reconcile import gateway_openrouter_spend
    from devops_cli.http.egress import EgressLevel

    dns.add("prometheus.example.com", PUBLIC_ADDRESS)
    web.serve(
        lambda request: (
            httpx2.Response(200, json=_prometheus_scalar("5.85"))
            if request.url.path == "/api/v1/query"
            else None
        )
    )

    spend = gateway_openrouter_spend(
        date(2026, 11, 17),
        prometheus_url=PROMETHEUS_URL,
        level=EgressLevel.PUBLIC,
    )

    [sent] = web.sent
    assert (
        spend,
        sent.url.params["query"],
        sent.url.params["time"],
    ) == (
        5.85,
        'sum(increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))',
        "2026-11-18T00:00:00Z",
    )


def test_gateway_spend_retries_refused_connections_with_bounded_backoff(
    web: WebFake, dns: DnsFake, clock: ClockFake
) -> None:
    """The Prometheus reader retries refused connections before returning the third attempt."""
    from devops_cli.ai.spend.openrouter_reconcile import gateway_openrouter_spend
    from devops_cli.http.egress import EgressLevel

    dns.add("prometheus.example.com", PUBLIC_ADDRESS)
    attempts = 0

    def handler(request: httpx2.Request) -> httpx2.Response | None:
        nonlocal attempts
        if request.url.path != "/api/v1/query":
            return None
        attempts += 1
        if attempts <= 2:
            raise httpx2.ConnectError("Connection refused", request=request)
        return httpx2.Response(200, json=_prometheus_scalar("5.85"))

    web.serve(handler)

    spend = gateway_openrouter_spend(
        date(2026, 11, 17),
        prometheus_url=PROMETHEUS_URL,
        level=EgressLevel.PUBLIC,
    )

    assert (spend, len(web.sent), len(clock.waits)) == (5.85, 3, 2)


def test_activity_spend_requests_day_with_bearer_key_and_sums_day_rows(
    web: WebFake, dns: DnsFake
) -> None:
    """`openrouter_activity_spend` sends Bearer auth and sums only rows matching `day`."""
    from devops_cli.ai.spend.openrouter_reconcile import openrouter_activity_spend

    dns.add("openrouter.ai", PUBLIC_ADDRESS)
    web.respond(
        "GET",
        "https://openrouter.ai/api/v1/activity?date=2026-11-17",
        200,
        _activity_payload(),
    )

    spend = openrouter_activity_spend(date(2026, 11, 17), api_key=OPENROUTER_KEY)

    [sent] = web.sent
    assert (
        spend,
        str(sent.url),
        sent.headers.get("authorization"),
    ) == (
        pytest.approx(6.92),
        "https://openrouter.ai/api/v1/activity?date=2026-11-17",
        f"Bearer {OPENROUTER_KEY}",
    )


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize(
    ("gateway_value", "expected_exit"),
    [("5.85", 1), ("6.60", 0)],
    ids=["over-5-percent", "within-5-percent"],
)
def test_cli_reconcile_exits_on_tolerance_and_reports_totals(
    cli: Callable[..., Any],
    web: WebFake,
    dns: DnsFake,
    gateway_value: str,
    expected_exit: int,
) -> None:
    """`ai spend reconcile-openrouter` exits 1 over 5% diff and 0 within 5% (#6165)."""
    dns.add("prometheus.example.com", PUBLIC_ADDRESS)
    dns.add("openrouter.ai", PUBLIC_ADDRESS)
    web.serve(
        lambda request: (
            httpx2.Response(200, json=_prometheus_scalar(gateway_value))
            if request.url.path == "/api/v1/query"
            else None
        )
    )
    web.respond(
        "GET",
        "https://openrouter.ai/api/v1/activity?date=2026-11-17",
        200,
        _activity_payload(),
    )

    result = cli(
        "ai",
        "spend",
        "reconcile-openrouter",
        "--day",
        "2026-11-17",
        env=ENV,
    )

    assert (
        result.exit_code,
        gateway_value in result.output,
        "6.92" in result.output,
        "%" in result.output,
    ) == (expected_exit, True, True, True)


def test_openrouter_activity_secret_row_adopts_from_gateway_secrets() -> None:
    """Secret `devops/openrouter-activity` adopts `DEVOPS_CLI_OPENROUTER_API_KEY` (#6165)."""
    from devops_cli.k8s.cluster_secrets import (
        CLUSTER_SECRETS,
        OPTIONAL_FEATURE_SECRETS,
        SecretKeyRef,
    )

    rows = [secret for secret in CLUSTER_SECRETS if secret.ref == "devops/openrouter-activity"]
    assert len(rows) == 1
    row = rows[0]
    (entry,) = row.entries
    assert (
        row.stack,
        entry.key,
        entry.required,
        entry.adopt_from,
        row.ref in OPTIONAL_FEATURE_SECRETS,
    ) == (
        "devops",
        "DEVOPS_CLI_OPENROUTER_API_KEY",
        False,
        SecretKeyRef("llm", "llm-gateway-secrets", "openrouter-api-key"),
        True,
    )


def test_cli_reconcile_dry_run_plans_both_requests(cli: Callable[..., Any], web: WebFake) -> None:
    """`--dry-run` sends no request and prints Prometheus and OpenRouter GET requests."""
    result = cli(
        "ai",
        "spend",
        "reconcile-openrouter",
        "--day",
        "2026-11-17",
        "--dry-run",
        env={"DEVOPS_CLI_PROMETHEUS_URL": PROMETHEUS_URL},
    )

    assert (
        result.exit_code,
        web.sent,
        "Plan for" in result.output,
        "https://openrouter.ai/api/v1/activity?date=2026-11-17" in result.output,
        "2026-11-18T00:00:00Z" in result.output,
    ) == (0, [], True, True, True)
