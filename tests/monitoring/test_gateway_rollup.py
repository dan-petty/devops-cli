"""Tests for daily LiteLLM gateway failure rollup queries and CLI handling (#8624)."""

from __future__ import annotations

import json
from datetime import date

import httpx2
import pytest
from typer.testing import CliRunner

from devops_cli.ai.gateway_rollup import (
    GatewayFailureRow,
    collect_gateway_failures,
    extract_failure_rows,
    extract_total_failures,
    resolve_rollup_day,
)
from devops_cli.http.egress import EgressLevel
from devops_cli.main import app
from tests.support.fakes.http import WebFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.store import InMemoryStoreClient

PROM_URL = "https://prometheus.example.com"
STORE_URL = "https://store.example.com"


def _prom_vector(series: list[tuple[dict[str, str], float]]) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "status": "success",
            "data": {
                "resultType": "vector",
                "result": [
                    {"metric": metric, "value": [1792886400, str(value)]}
                    for metric, value in series
                ],
            },
        },
    )


def _install_prom_answers(
    web: WebFake,
    *,
    split_series: list[tuple[dict[str, str], float]],
    total_failures: float,
) -> list[dict[str, str]]:
    seen: list[dict[str, str]] = []

    def handler(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path != "/api/v1/query":
            return None
        query = request.url.params.get("query", "")
        at = request.url.params.get("time", "")
        seen.append({"query": query, "time": at})
        if "sum by" in query:
            return _prom_vector(split_series)
        return _prom_vector([({}, total_failures)])

    web.serve(handler)
    return seen


def test_rollup_returns_four_rows_for_two_model_groups_and_two_error_classes(
    web: WebFake,
) -> None:
    """Recorded Prometheus answer for 2026-10-24 yields four sorted rows with day, model_group, error_class, and n."""
    seen = _install_prom_answers(
        web,
        split_series=[
            ({"model_group": "devops-review", "exception_class": "RateLimitError"}, 7.0),
            ({"model_group": "devops-review", "exception_class": "TimeoutError"}, 2.0),
            ({"model_group": "devops-fast", "exception_class": "RateLimitError"}, 4.0),
            ({"model_group": "devops-fast", "exception_class": "TimeoutError"}, 1.0),
        ],
        total_failures=14.0,
    )

    rows, total = collect_gateway_failures(
        date(2026, 10, 24),
        prometheus_url=PROM_URL,
        prometheus_level=EgressLevel.PUBLIC,
    )

    assert total == 14
    assert rows == [
        GatewayFailureRow("2026-10-24", "devops-fast", "RateLimitError", 4),
        GatewayFailureRow("2026-10-24", "devops-fast", "TimeoutError", 1),
        GatewayFailureRow("2026-10-24", "devops-review", "RateLimitError", 7),
        GatewayFailureRow("2026-10-24", "devops-review", "TimeoutError", 2),
    ]
    assert [entry["time"] for entry in seen] == ["2026-10-25T00:00:00Z", "2026-10-25T00:00:00Z"]


def test_rollup_exits_nonzero_and_writes_nothing_when_failures_have_empty_split(
    web: WebFake,
    store_client: InMemoryStoreClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When a day has 5 failures and no split series, CLI exits non-zero, names both label options, and skips PutObject."""
    _install_prom_answers(web, split_series=[], total_failures=5.0)
    monkeypatch.setenv("DEVOPS_CLI_PROMETHEUS_URL", PROM_URL)
    monkeypatch.setenv("DEVOPS_CLI_STORE_S3_ENDPOINT", STORE_URL)

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "ai",
            "gateway",
            "rollup",
            "--day",
            "2026-10-24",
            "--prometheus-url",
            PROM_URL,
            "--store-endpoint",
            STORE_URL,
        ],
    )

    assert result.exit_code != 0
    assert "--model-label" in result.output
    assert "--error-label" in result.output
    assert store_client.calls_for("PutObject") == []


def test_rollup_dry_run_plans_queries_and_put_without_network_or_store_writes(
    web: WebFake,
    store_client: InMemoryStoreClient,
) -> None:
    """`--dry-run` prints the planned Prometheus queries and S3 PUT without executing them."""
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "ai",
            "gateway",
            "rollup",
            "--day",
            "2026-10-24",
            "--prometheus-url",
            PROM_URL,
            "--store-endpoint",
            STORE_URL,
            "--dry-run",
        ],
    )

    assert result.exit_code == 0, result.output
    assert "/api/v1/query" in result.output
    assert "reports-private/gateway-failures/dt=2026-10-24/rows.json" in result.output
    assert web.sent == []
    assert store_client.calls == []


def test_rollup_cli_json_output_returns_written_rows(
    web: WebFake,
    store_client: InMemoryStoreClient,
    keyring_store: FakeKeyring,
) -> None:
    """CLI `--format json` outputs the written bucket, key, and rows."""
    keyring_store.values["store_access_key_id"] = "ak"
    keyring_store.values["store_secret_access_key"] = "sk"
    _install_prom_answers(
        web,
        split_series=[
            ({"model_group": "devops-review", "exception_class": "RateLimitError"}, 3.0),
        ],
        total_failures=3.0,
    )

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "ai",
            "gateway",
            "rollup",
            "--day",
            "2026-10-24",
            "--prometheus-url",
            PROM_URL,
            "--store-endpoint",
            STORE_URL,
            "--format",
            "json",
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["bucket"] == "reports-private"
    assert payload["key"] == "gateway-failures/dt=2026-10-24/rows.json"
    assert payload["rows"] == [
        {
            "day": "2026-10-24",
            "model_group": "devops-review",
            "error_class": "RateLimitError",
            "n": 3,
        }
    ]
    assert len(store_client.calls_for("PutObject")) == 1


def test_rollup_cli_refuses_a_prometheus_url_with_no_host(
    web: WebFake,
    store_client: InMemoryStoreClient,
) -> None:
    """`--prometheus-url https:/example.org` stops before a Prometheus or store request."""
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "ai",
            "gateway",
            "rollup",
            "--day",
            "2026-10-24",
            "--prometheus-url",
            "https:/example.org",
            "--store-endpoint",
            STORE_URL,
        ],
    )

    assert (result.exit_code, web.sent, store_client.calls) == (1, [], [])
    assert "Invalid --prometheus-url" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output


def test_rollup_cli_table_output_and_error_paths(
    web: WebFake,
    store_client: InMemoryStoreClient,
    keyring_store: FakeKeyring,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI prints a table by default and exits 1 on invalid flags or missing Prometheus URL."""
    keyring_store.values["store_access_key_id"] = "ak"
    keyring_store.values["store_secret_access_key"] = "sk"
    _install_prom_answers(
        web,
        split_series=[
            ({"model_group": "devops-review", "exception_class": "RateLimitError"}, 2.0),
        ],
        total_failures=2.0,
    )
    runner = CliRunner()

    ok = runner.invoke(
        app,
        [
            "ai",
            "gateway",
            "rollup",
            "--day",
            "2026-10-24",
            "--prometheus-url",
            PROM_URL,
            "--store-endpoint",
            STORE_URL,
        ],
    )
    assert ok.exit_code == 0, ok.output
    assert "devops-review" in ok.output
    assert "Wrote 1 row(s)" in ok.output

    bad_day = runner.invoke(app, ["ai", "gateway", "rollup", "--day", "not-a-date"])
    assert bad_day.exit_code == 1
    assert "Invalid --day" in bad_day.output

    bad_label = runner.invoke(
        app,
        ["ai", "gateway", "rollup", "--day", "2026-10-24", "--model-label", "bad-label!"],
    )
    assert bad_label.exit_code == 1
    assert "Invalid --model-label" in bad_label.output

    monkeypatch.setenv("DEVOPS_CLI_PROMETHEUS_URL", "")
    no_prom = runner.invoke(
        app,
        ["ai", "gateway", "rollup", "--day", "2026-10-24", "--store-endpoint", STORE_URL],
    )
    assert no_prom.exit_code == 1
    assert "Prometheus URL is not configured" in no_prom.output


def test_rollup_day_default_and_malformed_prometheus_samples() -> None:
    """Omitted day resolves to UTC yesterday and malformed Prometheus samples are ignored."""
    from datetime import UTC, datetime, timedelta

    expected = datetime.now(UTC).date() - timedelta(days=1)
    assert resolve_rollup_day(None) == expected

    assert extract_total_failures({"data": {"result": "not-a-list"}}) == 0
    assert (
        extract_total_failures(
            {
                "data": {
                    "result": [
                        "not-a-mapping",
                        {"value": "not-a-pair"},
                        {"value": [1, "not-a-number"]},
                        {"value": [1, "3.0"]},
                    ]
                }
            }
        )
        == 3
    )

    day = date(2026, 10, 24)
    assert extract_failure_rows({"data": {"result": "not-a-list"}}, day=day) == []
    rows = extract_failure_rows(
        {
            "data": {
                "result": [
                    "not-a-mapping",
                    {"metric": "not-a-mapping", "value": [1, "2"]},
                    {"metric": {"model_group": "a"}, "value": [1, "2"]},
                    {"metric": {"model_group": "a", "exception_class": "E"}, "value": [1, "0"]},
                    {"metric": {"model_group": "a", "exception_class": "E"}, "value": [1, "bad"]},
                    {"metric": {"model_group": "a", "exception_class": "E"}, "value": [1, "4"]},
                ]
            }
        },
        day=day,
    )
    assert rows == [GatewayFailureRow("2026-10-24", "a", "E", 4)]
