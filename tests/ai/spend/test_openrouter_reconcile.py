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


FLASH = "deepseek/deepseek-v4.1-flash"
DATED = "deepseek/deepseek-v4.1-flash-1214"
# A group whose built-in price records an exact rate: 0.15, 0.016 and 0.47 USD per million tokens.
EXACT = "qwen/qwen3.8-flash"


def _prometheus_by_model(spend: dict[str, str]) -> dict[str, Any]:
    """The answer of `sum by (model) (increase(...))`: one series for each model."""
    return {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [
                {"metric": {"model": model}, "value": [1763424000, value]}
                for model, value in spend.items()
            ],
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
                "model": "deepseek/deepseek-v4.1-flash-1214",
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
    """`gateway_openrouter_spend` queries the 1d increase of each model at 00:00:00Z of the next
    day (#9405)."""
    from devops_cli.ai.spend.openrouter_reconcile import gateway_openrouter_spend
    from devops_cli.http.egress import EgressLevel

    dns.add("prometheus.example.com", PUBLIC_ADDRESS)
    web.serve(
        lambda request: (
            httpx2.Response(200, json=_prometheus_by_model({FLASH: "3.5", DATED: "2.35"}))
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
        {FLASH: 3.5, DATED: 2.35},
        (
            'sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))'
            " + ("
            'sum by (model) (min_over_time(litellm_spend_metric_total{api_provider="openrouter"}[1d])'
            ' unless last_over_time(litellm_spend_metric_total{api_provider="openrouter"}[1d] offset 1d))'
            ' or sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d])) * 0'
            ")"
        ),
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
        return httpx2.Response(200, json=_prometheus_by_model({FLASH: "5.85"}))

    web.serve(handler)

    spend = gateway_openrouter_spend(
        date(2026, 11, 17),
        prometheus_url=PROMETHEUS_URL,
        level=EgressLevel.PUBLIC,
    )

    assert (spend, len(web.sent), len(clock.waits)) == ({FLASH: 5.85}, 3, 2)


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
    ("gateway_spend", "expected_exit"),
    [
        ({FLASH: "3.50", DATED: "2.35"}, 1),
        ({FLASH: "3.90", DATED: "2.70"}, 0),
    ],
    ids=["over-5-percent", "within-5-percent"],
)
def test_cli_reconcile_exits_on_tolerance_and_reports_totals(
    cli: Callable[..., Any],
    web: WebFake,
    dns: DnsFake,
    gateway_spend: dict[str, str],
    expected_exit: int,
) -> None:
    """`ai spend reconcile-openrouter` exits 1 when a model is over 5% off and 0 within 5% (#6165)."""
    dns.add("prometheus.example.com", PUBLIC_ADDRESS)
    dns.add("openrouter.ai", PUBLIC_ADDRESS)
    web.serve(
        lambda request: (
            httpx2.Response(200, json=_prometheus_by_model(gateway_spend))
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
        f"gateway=${sum(float(v) for v in gateway_spend.values()):.4f}" in result.output,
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

    for payload in (
        {},
        {"data": {}},
        {"data": {"result": ["bad"]}},
        {"data": {"result": [{}]}},
        {"data": {"result": [{"metric": {"model": FLASH}, "value": [1]}]}},
    ):
        web.serve(lambda _req, body=payload: httpx2.Response(200, json=body))
        assert (
            gateway_openrouter_spend(
                date(2026, 11, 17),
                prometheus_url=PROMETHEUS_URL,
                level=EgressLevel.PUBLIC,
            )
            == {}
        )
        web.servers.clear()

    web.serve(
        lambda _req: httpx2.Response(
            200,
            json={
                "data": {
                    "result": [
                        {"metric": {}, "value": [1, "1.5"]},
                        {"metric": {"model": " "}, "value": [1, "0.5"]},
                    ]
                }
            },
        )
    )
    assert gateway_openrouter_spend(
        date(2026, 11, 17), prometheus_url=PROMETHEUS_URL, level=EgressLevel.PUBLIC
    ) == {"unknown": 2.0}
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
            httpx2.Response(200, json=_prometheus_by_model({FLASH: "3.90", DATED: "2.70"}))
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

    # Configured cost for deepseek/deepseek-v4.1-flash-1214, the bound of the gateway (#10043):
    # non-cached prompt = 1M @ 0.1 -> 0.1
    # cached = 1M @ 0.007 -> 0.007
    # completion = 1M @ 0.5 -> 0.5
    # total configured = 0.607 USD (split across two endpoints).
    within_band_rows = {
        "data": [
            {
                "date": "2026-11-18",
                "model": "deepseek/deepseek-v4.1-flash-1214",
                "provider_name": "DeepInfra",
                "prompt_tokens": 1_500_000,
                "cached_tokens": 1_000_000,
                "completion_tokens": 500_000,
                "usage": 0.16,
            },
            {
                "date": "2026-11-18",
                "model": "deepseek/deepseek-v4.1-flash-1214",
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
            httpx2.Response(
                200,
                json=_prometheus_by_model(
                    {DATED: "0.32", "unknown-vendor/unpriced-model-xyz": "0.05"}
                ),
            )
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
    flash_row = by_model["deepseek/deepseek-v4.1-flash-1214"]
    assert flash_row["unpriced"] is False
    assert flash_row["configured_usd"] == pytest.approx(0.607)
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
    assert "deepseek/deepseek-v4.1-flash-1214" in ok_text.output
    assert "unpriced" in ok_text.output

    # Now bill more than the bound by more than max($0.01, 5% of usage), keeping the gateway total
    # equal so only the per-model band triggers:
    out_of_band_rows = {
        "data": [
            {
                "date": "2026-11-18",
                "model": "deepseek/deepseek-v4.1-flash-1214",
                "provider_name": "DeepInfra",
                "prompt_tokens": 2_000_000,
                "cached_tokens": 1_000_000,
                "completion_tokens": 1_000_000,
                "usage": 0.70,
            }
        ]
    }
    web.serve(
        lambda request: (
            httpx2.Response(200, json=_prometheus_by_model({DATED: "0.70"}))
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
    assert "deepseek/deepseek-v4.1-flash-1214" in bad_text.output


# The two Activity rows of 2026-12-08 that the Job `openrouter-reconcile-check-4422` read (#9244).
_FLASH_ROW_2026_12_08: dict[str, Any] = {
    "date": "2026-12-08",
    "model": "deepseek/deepseek-v4.1-flash",
    "provider_name": "DeepInfra",
    "prompt_tokens": 913_414,
    "cached_tokens": 486_016,
    "completion_tokens": 53_815,
    "usage": 0.0663,
}
_DATED_ROW_2026_12_08: dict[str, Any] = {
    "date": "2026-12-08",
    "model": "deepseek/deepseek-v4.1-flash-1214",
    "provider_name": "DeepInfra",
    "prompt_tokens": 449_207_078,
    "cached_tokens": 430_794_624,
    "completion_tokens": 12_218_237,
    "usage": 5.3267,
}


def _serve_day(
    web: WebFake,
    dns: DnsFake,
    *,
    gateway: dict[str, str],
    rows: list[dict[str, Any]],
    day: str,
) -> None:
    """Serve the Prometheus answer and the Activity rows of `day`."""
    dns.add("prometheus.example.com", PUBLIC_ADDRESS)
    dns.add("openrouter.ai", PUBLIC_ADDRESS)
    web.serve(
        lambda request: (
            httpx2.Response(200, json=_prometheus_by_model(gateway))
            if request.url.path == "/api/v1/query"
            else None
        )
    )
    web.respond("GET", f"https://openrouter.ai/api/v1/activity?date={day}", 200, {"data": rows})


def _reconcile_env(decision_model: str) -> dict[str, str]:
    """The environment of a reconcile run. A non-empty `decision_model` sets `ai.decision_model`
    through its variable."""
    env = dict(ENV)
    if decision_model:
        env["DEVOPS_CLI_AI_DECISION_MODEL"] = decision_model
    return env


def _reconcile_day(
    cli: Callable[..., Any],
    web: WebFake,
    dns: DnsFake,
    *,
    gateway: dict[str, str],
    rows: list[dict[str, Any]],
    day: str = "2026-12-08",
    decision_model: str = "",
) -> tuple[int, dict[str, Any]]:
    """Run `ai spend reconcile-openrouter` for `day` with `rows` and the gateway spend of each
    model in `gateway`, and return the exit status and the JSON output."""
    import json

    _serve_day(web, dns, gateway=gateway, rows=rows, day=day)
    result = cli(
        "ai",
        "spend",
        "reconcile-openrouter",
        "--day",
        day,
        "--format",
        "json",
        env=_reconcile_env(decision_model),
    )
    return result.exit_code, json.loads(result.output)


def _reconcile_day_text(
    cli: Callable[..., Any],
    web: WebFake,
    dns: DnsFake,
    *,
    gateway: dict[str, str],
    rows: list[dict[str, Any]],
    day: str,
    decision_model: str = "",
) -> Any:
    """Run `ai spend reconcile-openrouter` for `day` in the default text format."""
    _serve_day(web, dns, gateway=gateway, rows=rows, day=day)
    return cli(
        "ai",
        "spend",
        "reconcile-openrouter",
        "--day",
        day,
        env=_reconcile_env(decision_model),
    )


@pytest.mark.usefixtures("keyring_store")
def test_an_upper_bound_price_above_the_billed_cost_keeps_the_model_within_band(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """The rows of 2026-12-08: the configured cost of the upper-bound group is above its billed
    cost, and the totals are 2.33% apart, so the command exits 0 (#9244)."""
    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={FLASH: "0.1957", DATED: "5.0716"},
        rows=[_FLASH_ROW_2026_12_08, _DATED_ROW_2026_12_08],
    )

    flash = next(row for row in payload["models"] if row["model"] == "deepseek/deepseek-v4.1-flash")
    assert (
        exit_code,
        payload["models_within_band"],
        flash["within_band"],
        flash["configured_usd"],
        flash["usage_usd"],
    ) == (0, True, True, pytest.approx(0.195713), pytest.approx(0.0663))


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize(
    ("billed", "expected_exit", "within_band"),
    [("5.3267", 1, False), ("5.2", 0, True)],
    ids=["under-priced-past-the-band", "under-priced-within-the-band"],
)
def test_an_upper_bound_price_below_the_billed_cost_keeps_the_band(
    cli: Callable[..., Any],
    web: WebFake,
    dns: DnsFake,
    billed: str,
    expected_exit: int,
    within_band: bool,
) -> None:
    """4,166,667 completion tokens cost 5.000000 USD at the upper bound. A billed 5.3267 USD is
    more than the configured cost by more than 5% of the billed cost (0.266335 USD), so the
    command exits 1, as the guard of #4422 requires. A billed 5.2 USD is more by 0.2 USD, which
    is in the band of 0.26 USD, so the model is within band (#9244)."""
    row = {
        **_FLASH_ROW_2026_12_08,
        "prompt_tokens": 0,
        "cached_tokens": 0,
        "completion_tokens": 4_166_667,
        "usage": float(billed),
    }

    exit_code, payload = _reconcile_day(cli, web, dns, gateway={FLASH: billed}, rows=[row])

    [flash] = payload["models"]
    assert (
        exit_code,
        payload["within_tolerance"],
        payload["models_within_band"],
        flash["within_band"],
        flash["configured_usd"],
    ) == (expected_exit, True, within_band, within_band, pytest.approx(5.0))


@pytest.mark.usefixtures("keyring_store")
def test_an_exact_price_above_the_billed_cost_fails_the_model(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """The Qwen group records list rates, which are no ceiling. Its tokens of the 2026-12-08 flash
    row cost 0.097179 USD against a billed 0.02 USD, so the two-sided band fails it (#9244)."""
    row = {**_FLASH_ROW_2026_12_08, "model": EXACT, "usage": 0.02}

    exit_code, payload = _reconcile_day(cli, web, dns, gateway={EXACT: "0.02"}, rows=[row])

    [exact] = payload["models"]
    assert (
        exit_code,
        payload["within_tolerance"],
        payload["models_within_band"],
        exact["configured_usd"],
    ) == (1, True, False, pytest.approx(0.097179))


# The two Activity rows of 2026-12-10 that the Job `openrouter-reconcile-29949197` read (#9405).
_FLASH_ROW_2026_12_10: dict[str, Any] = {
    "date": "2026-12-10",
    "model": FLASH,
    "provider_name": "DeepInfra",
    "prompt_tokens": 40_343_647,
    "cached_tokens": 37_169_024,
    "completion_tokens": 1_007_706,
    "usage": 0.8174,
}
_DATED_ROW_2026_12_10: dict[str, Any] = {
    "date": "2026-12-10",
    "model": DATED,
    "provider_name": "DeepInfra",
    "prompt_tokens": 401_807_823,
    "cached_tokens": 382_621_440,
    "completion_tokens": 9_076_585,
    "usage": 4.5202,
}
_ROWS_2026_12_10 = [_FLASH_ROW_2026_12_10, _DATED_ROW_2026_12_10]
# The same billed `usage` for a group of an exact price. 9,617,447 completion tokens cost 4.5202 USD
# at 0.47 USD per million, so the configured cost of the row is its billed cost.
_EXACT_ROW_2026_12_10: dict[str, Any] = {
    "date": "2026-12-10",
    "model": EXACT,
    "provider_name": "Alibaba",
    "prompt_tokens": 0,
    "cached_tokens": 0,
    "completion_tokens": 9_617_447,
    "usage": 4.5202,
}
_EXACT_ROWS_2026_12_10 = [_FLASH_ROW_2026_12_10, _EXACT_ROW_2026_12_10]


@pytest.mark.usefixtures("keyring_store")
def test_the_upper_bound_excess_of_2026_12_10_does_not_fail_the_total_check(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """The gateway spent 6.2678 USD against a billed 5.3376 USD, 17.43% more. The group of the
    upper-bound price is 1.0876 USD above its billed cost, which is the ceiling at work, and the
    other group is 3.5% below its billed cost, so the command exits 0 (#9405)."""
    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={FLASH: "1.9050", DATED: "4.3628"},
        rows=_ROWS_2026_12_10,
        day="2026-12-10",
    )

    flash, dated = payload["models"]
    assert (
        exit_code,
        payload["gateway_usd"],
        payload["difference_percent"],
        payload["within_tolerance"],
        payload["models_within_band"],
        flash["gateway_within_band"],
        dated["gateway_within_band"],
    ) == (0, pytest.approx(6.2678), pytest.approx(17.43, abs=0.01), True, True, True, True)


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize(
    ("shortfall_model", "gateway", "rows"),
    [
        (EXACT, {FLASH: "1.9050", EXACT: "4.2490"}, _EXACT_ROWS_2026_12_10),
        (DATED, {FLASH: "1.9050", DATED: "4.2490"}, _ROWS_2026_12_10),
        (FLASH, {FLASH: "0.7684", DATED: "4.3628"}, _ROWS_2026_12_10),
    ],
    ids=[
        "exact-price-6-percent-below",
        "dated-upper-bound-price-6-percent-below",
        "undated-upper-bound-price-6-percent-below",
    ],
)
def test_a_gateway_that_records_less_than_the_billed_cost_fails_the_total_check(
    cli: Callable[..., Any],
    web: WebFake,
    dns: DnsFake,
    shortfall_model: str,
    gateway: dict[str, str],
    rows: list[dict[str, Any]],
) -> None:
    """A model whose gateway spend is 6% below its billed `usage` fails, also when another model
    of the day is far above its billed cost. This is the guard of #6165 (#9405)."""
    exit_code, payload = _reconcile_day(cli, web, dns, gateway=gateway, rows=rows, day="2026-12-10")

    failed = [row["model"] for row in payload["models"] if not row["gateway_within_band"]]
    assert (exit_code, payload["within_tolerance"], payload["models_within_band"], failed) == (
        1,
        False,
        True,
        [shortfall_model],
    )


@pytest.mark.usefixtures("keyring_store")
def test_an_exact_price_gateway_spend_above_the_billed_cost_fails_the_total_check(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """The group of an exact price has no ceiling, so a gateway spend 6% above its billed `usage`
    fails the check (#9405)."""
    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={FLASH: "1.9050", EXACT: "4.7914"},
        rows=_EXACT_ROWS_2026_12_10,
        day="2026-12-10",
    )

    failed = [row["model"] for row in payload["models"] if not row["gateway_within_band"]]
    assert (exit_code, payload["within_tolerance"], failed) == (1, False, [EXACT])


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize(
    ("gateway", "failed_model"),
    [
        (
            {FLASH: "1.9050", DATED: "4.3628", "other/gateway-only-model": "0.50"},
            "other/gateway-only-model",
        ),
        ({FLASH: "1.9050"}, DATED),
    ],
    ids=["only-the-gateway-records-it", "only-openrouter-bills-it"],
)
def test_a_model_that_only_one_side_knows_fails_the_total_check(
    cli: Callable[..., Any],
    web: WebFake,
    dns: DnsFake,
    gateway: dict[str, str],
    failed_model: str,
) -> None:
    """A gateway series with no Activity row, and an Activity row with no gateway series, each
    fail: the per-model check takes the place of the total that hid both (#9405)."""
    exit_code, payload = _reconcile_day(
        cli, web, dns, gateway=gateway, rows=_ROWS_2026_12_10, day="2026-12-10"
    )

    failed = [row["model"] for row in payload["models"] if not row["gateway_within_band"]]
    assert (exit_code, failed) == (1, [failed_model])


# The two Activity rows of 2026-12-11 that triggered #9548.
_FLASH_ROW_2026_12_11: dict[str, Any] = {
    "date": "2026-12-11",
    "model": FLASH,
    "provider_name": "DeepInfra",
    "prompt_tokens": 2_056_222,
    "cached_tokens": 1_571_840,
    "completion_tokens": 99_397,
    "usage": 0.0916,
}
_DATED_ROW_2026_12_11: dict[str, Any] = {
    "date": "2026-12-11",
    "model": DATED,
    "provider_name": "DeepInfra",
    "prompt_tokens": 27_834_245,
    "cached_tokens": 23_593_088,
    "completion_tokens": 1_936_489,
    "usage": 0.8422,
}
_ROWS_2026_12_11 = [_FLASH_ROW_2026_12_11, _DATED_ROW_2026_12_11]


@pytest.mark.usefixtures("keyring_store")
def test_the_low_spend_day_of_2026_12_11_passes(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """With first-sample spend included, 2026-12-11 gateway spend 0.8419 USD passes (#9548)."""
    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={FLASH: "0.1283", DATED: "0.8419"},
        rows=_ROWS_2026_12_11,
        day="2026-12-11",
    )

    by_model = {row["model"]: row for row in payload["models"]}
    assert (exit_code, by_model[DATED]["gateway_within_band"]) == (0, True)


@pytest.mark.usefixtures("keyring_store")
def test_the_shortfall_of_2026_12_11_still_fails(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """Without the missing first spend (0.7768 USD vs 0.8422 USD), 2026-12-11 still fails (#9548)."""
    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={FLASH: "0.1283", DATED: "0.7768"},
        rows=_ROWS_2026_12_11,
        day="2026-12-11",
    )

    by_model = {row["model"]: row for row in payload["models"]}
    assert (exit_code, by_model[DATED]["gateway_within_band"]) == (1, False)


@pytest.mark.usefixtures("keyring_store")
def test_the_text_report_names_the_model_whose_gateway_spend_is_out_of_band(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """The text output shows the gateway spend of each model and marks the failed one, so the
    failed Job names the cause (#9405)."""
    dns.add("prometheus.example.com", PUBLIC_ADDRESS)
    dns.add("openrouter.ai", PUBLIC_ADDRESS)
    web.serve(
        lambda request: (
            httpx2.Response(200, json=_prometheus_by_model({FLASH: "1.9050", DATED: "4.2490"}))
            if request.url.path == "/api/v1/query"
            else None
        )
    )
    web.respond(
        "GET",
        "https://openrouter.ai/api/v1/activity?date=2026-12-10",
        200,
        {"data": _ROWS_2026_12_10},
    )

    result = cli("ai", "spend", "reconcile-openrouter", "--day", "2026-12-10", env=ENV)

    lines = {
        line.split(" (")[0].strip(): line for line in result.output.splitlines() if " (" in line
    }
    assert (
        result.exit_code,
        "gateway=$1.9050 USD" in lines[FLASH],
        "[GATEWAY OUT OF BAND]" in lines[FLASH],
        "[GATEWAY OUT OF BAND]" in lines[DATED],
    ) == (1, True, False, True)


@pytest.mark.usefixtures("keyring_store")
def test_an_upper_bound_model_that_only_the_gateway_records_fails(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """The ceiling of an upper-bound price needs a billed cost under it. A group with gateway spend
    and no Activity row fails, so a missing row cannot pass as an excess (#9405)."""
    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={FLASH: "1.9050", DATED: "4.3628"},
        rows=[_DATED_ROW_2026_12_10],
        day="2026-12-10",
    )

    failed = [row["model"] for row in payload["models"] if not row["gateway_within_band"]]
    assert (exit_code, failed) == (1, [FLASH])


# The three Activity rows of 2026-12-15 that the Job `openrouter-reconcile-29956397` read (#10043).
# The log gives the sum over the nine endpoints that served the dated group, so the test feeds the
# sum as one row of the group.
_FLASH_ROW_2026_12_15: dict[str, Any] = {
    "date": "2026-12-15",
    "model": FLASH,
    "provider_name": "DeepInfra",
    "prompt_tokens": 461_114,
    "cached_tokens": 213_504,
    "completion_tokens": 66_805,
    "usage": 0.0495,
}
_RETIRED_ROW_2026_12_15: dict[str, Any] = {
    "date": "2026-12-15",
    "model": "deepseek/deepseek-v4.1-flash-1017",
    "provider_name": "DeepInfra",
    "prompt_tokens": 83_369_079,
    "cached_tokens": 78_365_568,
    "completion_tokens": 2_552_811,
    "usage": 1.1755,
}
_DATED_ROW_2026_12_15: dict[str, Any] = {
    "date": "2026-12-15",
    "model": DATED,
    "provider_name": "cohere/fp8, deepinfra/fp8, featherless/fp8, inference-net/fp8, makora/fp8",
    "prompt_tokens": 139_985_055,
    "cached_tokens": 124_946_399,
    "completion_tokens": 5_691_777,
    "usage": 3.5938,
}
_ROWS_2026_12_15 = [_FLASH_ROW_2026_12_15, _RETIRED_ROW_2026_12_15, _DATED_ROW_2026_12_15]
_RETIRED = "deepseek/deepseek-v4.1-flash-1017"


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize(
    ("dated_gateway", "expected_exit", "dated_gateway_within_band"),
    [("5.2244", 0, True), ("2.8145", 1, False)],
    ids=["gateway-records-the-bound", "gateway-records-the-old-rates"],
)
def test_the_day_of_2026_12_15_passes_when_the_gateway_records_the_bound_of_the_dated_group(
    cli: Callable[..., Any],
    web: WebFake,
    dns: DnsFake,
    dated_gateway: str,
    expected_exit: int,
    dated_gateway_within_band: bool,
) -> None:
    """Nine endpoints served the dated group and OpenRouter billed 3.5938 USD for tokens that cost
    2.8116 USD at the old exact rates. The price is the bound of the gateway, so the tokens cost
    5.2244 USD, the command exits 0 and the gateway that records that cost passes. A gateway that
    still records the old rates, 2.8145 USD, records 0.7793 USD less than the billed cost, so the
    command exits 1 (#10043)."""
    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={FLASH: "0.0782", _RETIRED: "1.1210", DATED: dated_gateway},
        rows=_ROWS_2026_12_15,
        day="2026-12-15",
    )

    by_model = {row["model"]: row for row in payload["models"]}
    assert (
        exit_code,
        payload["models_within_band"],
        by_model[DATED]["within_band"],
        by_model[DATED]["configured_usd"],
        by_model[DATED]["gateway_within_band"],
    ) == (
        expected_exit,
        True,
        True,
        pytest.approx(5.2244, abs=0.0001),
        dated_gateway_within_band,
    )


# The Activity row of 2026-12-16 that the Job `openrouter-reconcile-29957837` read (#10409). The
# decision model goes through the pass-through route /v1/systemone of the gateway, which records no
# spend, so the gateway series of the model is zero or absent.
JEV = "typesafe/jev-1.14"
JEV_115 = "typesafe/jev-1.15"
_JEV_ROW_2026_12_16: dict[str, Any] = {
    "date": "2026-12-16",
    "model": JEV,
    "provider_name": "TypeSafe",
    "prompt_tokens": 395_030,
    "cached_tokens": 0,
    "completion_tokens": 10_344,
    "usage": 0.0165,
}


def _model_lines(output: str) -> dict[str, str]:
    """The text report line of each model, by model name."""
    return {line.split(" (")[0].strip(): line for line in output.splitlines() if " (" in line}


@pytest.mark.parametrize(
    ("decision_model", "expected"),
    [
        ("typesafe/jev-1.14", {"typesafe/jev-1.14"}),
        (" TypeSafe/Jev-1.14 ", {"typesafe/jev-1.14"}),
        ("litellm:typesafe/jev-1.14", {"litellm:typesafe/jev-1.14", "typesafe/jev-1.14"}),
        ("", set()),
    ],
    ids=["name", "name-in-other-case", "gateway-prefix", "empty"],
)
def test_the_names_of_the_decision_model_read_the_gateway_prefix(
    decision_model: str, expected: set[str]
) -> None:
    """The configured name matches the row of the Activity report in lower case, and a gateway
    prefix also matches the target, because the gateway sees the target as the model name
    (#10409)."""
    from devops_cli.ai.spend.openrouter_reconcile import decision_model_names

    assert decision_model_names(decision_model) == frozenset(expected)


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize("gateway", [{JEV: "0"}, {}], ids=["zero-series", "no-series"])
def test_the_decision_model_without_a_gateway_record_passes_the_day_of_2026_12_16(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake, gateway: dict[str, str]
) -> None:
    """The gateway records no spend for the decision model, so its gateway band check is skipped
    and the day passes while the billed cost agrees with the configured price (#10409)."""
    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway=gateway,
        rows=[_JEV_ROW_2026_12_16],
        day="2026-12-16",
        decision_model=JEV,
    )

    [entry] = payload["models"]
    assert (
        exit_code,
        payload["within_tolerance"],
        payload["models_within_band"],
        entry["model"],
        entry["usage_usd"],
        entry["configured_usd"],
        entry["gateway_usd"],
        entry["gateway_within_band"],
        entry["gateway_check_skipped"],
    ) == (
        0,
        True,
        True,
        JEV,
        pytest.approx(0.0165),
        pytest.approx(0.016591, abs=1e-6),
        pytest.approx(0.0),
        True,
        True,
    )


@pytest.mark.usefixtures("keyring_store")
def test_the_text_report_names_the_skipped_gateway_check(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """The text row of the decision model marks the missing gateway record, and it holds no
    gateway shortfall marker (#10409)."""
    result = _reconcile_day_text(
        cli,
        web,
        dns,
        gateway={JEV: "0"},
        rows=[_JEV_ROW_2026_12_16],
        day="2026-12-16",
        decision_model=JEV,
    )

    lines = _model_lines(result.output)
    assert (
        result.exit_code,
        "[NO GATEWAY RECORD]" in lines[JEV],
        "[GATEWAY OUT OF BAND]" in lines[JEV],
    ) == (0, True, False)


@pytest.mark.usefixtures("keyring_store")
def test_the_decision_model_billed_above_its_configured_price_fails(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """The skipped gateway check keeps the billed-versus-configured band of the decision model,
    so a bill of 0.20 USD against a configured 0.0166 USD fails the day (#10409)."""
    row = {**_JEV_ROW_2026_12_16, "usage": 0.20}

    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={JEV: "0"},
        rows=[row],
        day="2026-12-16",
        decision_model=JEV,
    )
    text = _reconcile_day_text(
        cli,
        web,
        dns,
        gateway={JEV: "0"},
        rows=[row],
        day="2026-12-16",
        decision_model=JEV,
    )

    [entry] = payload["models"]
    lines = _model_lines(text.output)
    assert (
        exit_code,
        payload["models_within_band"],
        entry["within_band"],
        entry["gateway_within_band"],
        text.exit_code,
        "[OUT OF BAND]" in lines[JEV],
        "[GATEWAY OUT OF BAND]" in lines[JEV],
    ) == (1, False, False, True, 1, True, False)


@pytest.mark.usefixtures("keyring_store")
def test_the_decision_model_setting_names_the_model_of_the_fallback(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """The fallback reads `ai.decision_model`, not a hardcoded Jev name: a configured
    `typesafe/jev-1.15` passes with no gateway record, and the row of `typesafe/jev-1.14` keeps
    the gateway check (#10409)."""
    row_115 = {**_JEV_ROW_2026_12_16, "model": JEV_115}

    configured_exit, configured_payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={},
        rows=[row_115],
        day="2026-12-16",
        decision_model=JEV_115,
    )
    other_exit, other_payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={},
        rows=[_JEV_ROW_2026_12_16],
        day="2026-12-16",
        decision_model=JEV_115,
    )

    [configured] = configured_payload["models"]
    [other] = other_payload["models"]
    assert (
        configured_exit,
        configured["model"],
        configured["gateway_within_band"],
        configured["gateway_check_skipped"],
        other_exit,
        other["model"],
        other["gateway_within_band"],
        other["gateway_check_skipped"],
    ) == (0, JEV_115, True, True, 1, JEV, False, False)


@pytest.mark.usefixtures("keyring_store")
def test_no_decision_model_keeps_the_gateway_check(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """An empty `ai.decision_model` exempts no model, so the day of 2026-12-16 fails on the
    gateway shortfall of `typesafe/jev-1.14` (#10409)."""
    exit_code, payload = _reconcile_day(
        cli, web, dns, gateway={}, rows=[_JEV_ROW_2026_12_16], day="2026-12-16"
    )

    [entry] = payload["models"]
    assert (
        exit_code,
        entry["gateway_within_band"],
        entry["gateway_check_skipped"],
    ) == (1, False, False)


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize(
    ("dated_gateway", "expected_exit"),
    [("0.7768", 1), ("0.8419", 0)],
    ids=["dated-model-shortfall", "dated-model-within-band"],
)
def test_another_model_keeps_the_gateway_check_while_a_decision_model_is_configured(
    cli: Callable[..., Any],
    web: WebFake,
    dns: DnsFake,
    dated_gateway: str,
    expected_exit: int,
) -> None:
    """The configured decision model exempts no other model: the two rows of 2026-12-11 keep the
    gateway check, and each row holds `gateway_check_skipped` false (#10409)."""
    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={FLASH: "0.1283", DATED: dated_gateway},
        rows=_ROWS_2026_12_11,
        day="2026-12-11",
        decision_model=JEV,
    )

    by_model = {row["model"]: row for row in payload["models"]}
    assert (
        exit_code,
        by_model[DATED]["gateway_within_band"],
        [row["gateway_check_skipped"] for row in payload["models"]],
    ) == (expected_exit, expected_exit == 0, [False, False])


@pytest.mark.usefixtures("keyring_store")
@pytest.mark.parametrize(
    ("gateway_usd", "expected_exit"),
    [("0.40", 1), ("0.49", 0)],
    ids=["gateway-shortfall", "gateway-within-band"],
)
def test_the_decision_model_with_a_recorded_gateway_spend_keeps_the_check(
    cli: Callable[..., Any],
    web: WebFake,
    dns: DnsFake,
    gateway_usd: str,
    expected_exit: int,
) -> None:
    """11,904,762 prompt tokens of the decision model bill 0.50 USD. A gateway record of 0.40 USD
    fails the model, and a record of 0.49 USD passes it, so the skip applies to a zero spend only
    (#10409)."""
    row = {
        **_JEV_ROW_2026_12_16,
        "prompt_tokens": 11_904_762,
        "completion_tokens": 0,
        "usage": 0.50,
    }

    exit_code, payload = _reconcile_day(
        cli,
        web,
        dns,
        gateway={JEV: gateway_usd},
        rows=[row],
        day="2026-12-16",
        decision_model=JEV,
    )

    [entry] = payload["models"]
    assert (
        exit_code,
        payload["within_tolerance"],
        entry["gateway_within_band"],
        entry["gateway_check_skipped"],
    ) == (expected_exit, expected_exit == 0, expected_exit == 0, False)


@pytest.mark.usefixtures("keyring_store")
def test_the_text_report_marks_the_recorded_decision_model_that_is_out_of_band(
    cli: Callable[..., Any], web: WebFake, dns: DnsFake
) -> None:
    """A recorded gateway spend of the decision model outside the band marks the row with
    `[GATEWAY OUT OF BAND]`, as it does for each other model (#10409)."""
    row = {
        **_JEV_ROW_2026_12_16,
        "prompt_tokens": 11_904_762,
        "completion_tokens": 0,
        "usage": 0.50,
    }

    result = _reconcile_day_text(
        cli,
        web,
        dns,
        gateway={JEV: "0.40"},
        rows=[row],
        day="2026-12-16",
        decision_model=JEV,
    )

    lines = _model_lines(result.output)
    assert (
        result.exit_code,
        "[GATEWAY OUT OF BAND]" in lines[JEV],
        "[NO GATEWAY RECORD]" in lines[JEV],
    ) == (1, True, False)


@pytest.mark.usefixtures("keyring_store")
def test_the_tolerance_help_names_the_exception_of_the_decision_model(
    cli: Callable[..., Any],
) -> None:
    """The help of `--tolerance` names the exception of `ai.decision_model` (#10409)."""
    result = cli("ai", "spend", "reconcile-openrouter", "--help")

    assert (result.exit_code, "ai.decision_model" in result.output) == (0, True)
