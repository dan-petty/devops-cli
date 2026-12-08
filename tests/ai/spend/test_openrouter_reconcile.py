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
OPENROUTER_TOKEN = "example-openrouter-token"
ENV = {
    "DEVOPS_CLI_PROMETHEUS_URL": PROMETHEUS_URL,
    "DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY": OPENROUTER_TOKEN,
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
            {
                "date": "2026-11-17",
                "model": "deepseek/deepseek-v4.1-flash",
                "provider_name": "DeepInfra",
                "prompt_tokens": 2_000_000,
                "cached_tokens": 0,
                "completion_tokens": 2_916_667,
                "usage": 4.10,
            },
            {
                "date": "2026-11-17",
                "model": "deepseek/deepseek-v4.1-flash-1017",
                "provider_name": "DeepInfra",
                "prompt_tokens": 10_000_000,
                "cached_tokens": 0,
                "completion_tokens": 8_656_463,
                "usage": 2.82,
            },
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

    spend = openrouter_activity_spend(date(2026, 11, 17), api_key=OPENROUTER_TOKEN)

    [sent] = web.sent
    assert (
        spend,
        str(sent.url),
        sent.headers.get("authorization"),
    ) == (
        pytest.approx(6.92),
        "https://openrouter.ai/api/v1/activity?date=2026-11-17",
        f"Bearer {OPENROUTER_TOKEN}",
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


def test_openrouter_activity_secret_row_holds_the_management_key() -> None:
    """Secret `devops/openrouter-activity` holds the management key and adopts no gateway key (#8342)."""
    from devops_cli.k8s.cluster_secrets import CLUSTER_SECRETS, OPTIONAL_FEATURE_SECRETS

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
    ) == ("devops", "DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY", False, None, True)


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


def test_reconcile_handles_empty_payloads_zero_totals_and_http_errors(
    web: WebFake, dns: DnsFake, clock: ClockFake
) -> None:
    """Cover scalar extraction fallbacks, zero-division handling, and OpenRouter HTTP errors."""
    from devops_cli.ai.spend.openrouter_reconcile import (
        gateway_openrouter_spend,
        openrouter_activity_spend,
        percentage_difference,
    )
    from devops_cli.exceptions import ServiceRequestError
    from devops_cli.http.egress import EgressLevel

    dns.add("prometheus.example.com", PUBLIC_ADDRESS)
    dns.add("openrouter.ai", PUBLIC_ADDRESS)

    assert (percentage_difference(0.0, 0.0), percentage_difference(2.0, 0.0)) == (0.0, 100.0)

    for payload in ({}, {"data": {}}, {"data": {"result": ["bad"]}}, {"data": {"result": [{}]}}):
        web.serve(lambda _req, body=payload: httpx2.Response(200, json=body))
        assert (
            gateway_openrouter_spend(
                date(2026, 11, 17),
                prometheus_url=PROMETHEUS_URL,
                level=EgressLevel.PUBLIC,
            )
            == 0.0
        )
        web.servers.clear()

    web.respond("GET", "https://openrouter.ai/api/v1/activity?date=2026-11-17", 200, {"data": "x"})
    assert openrouter_activity_spend(date(2026, 11, 17), api_key=OPENROUTER_TOKEN) == 0.0

    web.respond(
        "GET",
        "https://openrouter.ai/api/v1/activity?date=2026-11-17",
        200,
        {"data": ["skip-non-dict", {"date": "2026-11-17", "usage": 1.25}]},
    )
    assert openrouter_activity_spend(date(2026, 11, 17), api_key=OPENROUTER_TOKEN) == 1.25

    web.respond(
        "GET", "https://openrouter.ai/api/v1/activity?date=2026-11-17", 400, {"error": "bad"}
    )
    with pytest.raises(ServiceRequestError, match="OpenRouter"):
        openrouter_activity_spend(date(2026, 11, 17), api_key=OPENROUTER_TOKEN)


@pytest.mark.usefixtures("keyring_store")
def test_cli_reconcile_error_and_json_paths(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """Cover invalid `--day`, missing settings/key, service error, and `--format json`."""
    import json

    dns.add("prometheus.example.com", PUBLIC_ADDRESS)
    dns.add("openrouter.ai", PUBLIC_ADDRESS)

    bad_day = cli("ai", "spend", "reconcile-openrouter", "--day", "not-a-date", env=ENV)
    no_prom = cli("ai", "spend", "reconcile-openrouter", env={"DEVOPS_CLI_PROMETHEUS_URL": ""})
    bad_prom = cli(
        "ai",
        "spend",
        "reconcile-openrouter",
        env={"DEVOPS_CLI_PROMETHEUS_URL": "ftp://prometheus.example.com"},
    )
    no_key = cli(
        "ai",
        "spend",
        "reconcile-openrouter",
        "--day",
        "2026-11-17",
        env={
            "DEVOPS_CLI_PROMETHEUS_URL": PROMETHEUS_URL,
            "DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY": "",
            # The inference key of the gateway cannot read the activity endpoint (#8342).
            "DEVOPS_CLI_OPENROUTER_API_KEY": OPENROUTER_TOKEN,
        },
    )

    web.serve(
        lambda request: (
            httpx2.Response(200, json=_prometheus_scalar("6.60"))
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
    json_res = cli(
        "ai",
        "spend",
        "reconcile-openrouter",
        "--day",
        "2026-11-17",
        "--format",
        "json",
        env=ENV,
    )

    web.respond(
        "GET",
        "https://openrouter.ai/api/v1/activity?date=2026-11-17",
        400,
        {"error": "bad"},
    )
    err_res = cli("ai", "spend", "reconcile-openrouter", "--day", "2026-11-17", env=ENV)

    assert (
        bad_day.exit_code,
        no_prom.exit_code,
        bad_prom.exit_code,
        no_key.exit_code,
        json_res.exit_code,
        json.loads(json_res.output)["within_tolerance"],
        err_res.exit_code,
    ) == (2, 1, 1, 1, 0, True, 1)


@pytest.mark.usefixtures("keyring_store")
def test_reconcile_reports_per_model_vendor_prefix_cost_out_of_band_and_unpriced(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """Per-model reconcile resolves vendor-prefixed pricing, flags >max($0.01, 5%), and passes unpriced (#4422)."""
    import json

    dns.add("prometheus.example.com", PUBLIC_ADDRESS)
    dns.add("openrouter.ai", PUBLIC_ADDRESS)

    # Configured cost for deepseek/deepseek-v4.1-flash-1017:
    # non-cached prompt = 1M @ 0.0784 -> 0.0784
    # cached = 1M @ 0.002352 -> 0.002352
    # completion = 1M @ 0.2352 -> 0.2352
    # total configured = 0.315952 USD (split across two endpoints).
    within_band_rows = {
        "data": [
            {
                "date": "2026-11-18",
                "model": "deepseek/deepseek-v4.1-flash-1017",
                "provider_name": "DeepInfra",
                "prompt_tokens": 1_500_000,
                "cached_tokens": 1_000_000,
                "completion_tokens": 500_000,
                "usage": 0.16,
            },
            {
                "date": "2026-11-18",
                "model": "deepseek/deepseek-v4.1-flash-1017",
                "provider_name": "Fireworks",
                "prompt_tokens": 500_000,
                "cached_tokens": 0,
                "completion_tokens": 500_000,
                "usage": 0.16,
            },
            {
                "date": "2026-11-18",
                "model": "unknown-vendor/unpriced-model-xyz",
                "provider_name": "Custom",
                "prompt_tokens": 1000,
                "cached_tokens": 0,
                "completion_tokens": 500,
                "usage": 0.05,
            },
        ]
    }
    web.serve(
        lambda request: (
            httpx2.Response(200, json=_prometheus_scalar("0.37"))
            if request.url.path == "/api/v1/query"
            else None
        )
    )
    web.respond(
        "GET",
        "https://openrouter.ai/api/v1/activity?date=2026-11-18",
        200,
        within_band_rows,
    )

    ok_json = cli(
        "ai", "spend", "reconcile-openrouter", "--day", "2026-11-18", "--format", "json", env=ENV
    )
    assert ok_json.exit_code == 0, ok_json.output
    payload = json.loads(ok_json.output)
    by_model = {row["model"]: row for row in payload["models"]}
    flash_row = by_model["deepseek/deepseek-v4.1-flash-1017"]
    assert flash_row["unpriced"] is False
    assert flash_row["configured_usd"] == pytest.approx(0.315952)
    assert flash_row["usage_usd"] == pytest.approx(0.32)
    assert flash_row["within_band"] is True
    assert set(flash_row["providers"]) == {"DeepInfra", "Fireworks"}
    assert by_model["unknown-vendor/unpriced-model-xyz"]["unpriced"] is True
    assert by_model["unknown-vendor/unpriced-model-xyz"]["within_band"] is True

    web.respond(
        "GET",
        "https://openrouter.ai/api/v1/activity?date=2026-11-18",
        200,
        within_band_rows,
    )
    ok_text = cli("ai", "spend", "reconcile-openrouter", "--day", "2026-11-18", env=ENV)
    assert ok_text.exit_code == 0, ok_text.output
    assert "deepseek/deepseek-v4.1-flash-1017" in ok_text.output
    assert "unpriced" in ok_text.output

    # Now push usage outside band (> max($0.01, 5% of usage)), keeping gateway total equal so only per-model triggers:
    out_of_band_rows = {
        "data": [
            {
                "date": "2026-11-18",
                "model": "deepseek/deepseek-v4.1-flash-1017",
                "provider_name": "DeepInfra",
                "prompt_tokens": 2_000_000,
                "cached_tokens": 1_000_000,
                "completion_tokens": 1_000_000,
                "usage": 0.40,
            }
        ]
    }
    web.serve(
        lambda request: (
            httpx2.Response(200, json=_prometheus_scalar("0.40"))
            if request.url.path == "/api/v1/query"
            else None
        )
    )
    web.respond(
        "GET",
        "https://openrouter.ai/api/v1/activity?date=2026-11-18",
        200,
        out_of_band_rows,
    )
    bad_text = cli("ai", "spend", "reconcile-openrouter", "--day", "2026-11-18", env=ENV)
    assert bad_text.exit_code == 1
    assert "deepseek/deepseek-v4.1-flash-1017" in bad_text.output
