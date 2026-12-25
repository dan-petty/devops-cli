"""Unit and CLI tests for devops telemetry subcommands."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from typer.testing import CliRunner

from devops_cli.commands import telemetry as telemetry_module
from devops_cli.commands.telemetry import app
from devops_cli.dry_run import set_dry_run
from devops_cli.telemetry.tracer import get_tracer
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

runner = CliRunner()

_TOOK_THE_SPAN = "The collector took the test span"
_EMPTY_LOKI_RESPONSE = json.dumps(
    {"status": "success", "data": {"resultType": "streams", "result": []}}
)


def test_telemetry_status_dry_run() -> None:
    """devops telemetry status --dry-run returns planned requests."""
    set_dry_run(True)
    try:
        result = runner.invoke(app, ["status"])
        assert result.exit_code == 0
        assert "devops telemetry status" in result.output
        assert "v1/traces" in result.output
    finally:
        set_dry_run(False)


def test_telemetry_test_dry_run() -> None:
    """devops telemetry test --dry-run returns planned requests."""
    set_dry_run(True)
    try:
        result = runner.invoke(app, ["test", "--name", "unit_test_span"])
        assert result.exit_code == 0
        assert "devops telemetry test" in result.output
        assert "v1/traces" in result.output
    finally:
        set_dry_run(False)


def test_telemetry_status_live(cli: Any, otlp: FakeCollector) -> None:
    """devops telemetry status displays formatted table."""
    otlp.answer(200)

    result = cli("telemetry", "status")

    assert result.exit_code == 0
    assert "OpenTelemetry Observability Status" in result.output
    assert "OTLP Endpoint" in result.output
    assert "Connected" in result.output


def test_telemetry_test_says_that_the_collector_took_the_span(
    cli: Any, otlp: FakeCollector
) -> None:
    """The success line comes after the flush, so the collector holds the span by then."""
    result = cli("telemetry", "test", "--name", "custom_test_span")

    assert result.exit_code == 0
    assert _TOOK_THE_SPAN in result.output
    assert "custom_test_span" in [span.name for span in otlp.spans]


@pytest.mark.parametrize(
    ("arrange", "error"),
    [
        pytest.param(FakeCollector.refuse, "Cannot connect to the collector", id="no-listener"),
        pytest.param(lambda collector: collector.answer(503), "HTTP 503", id="refused"),
    ],
)
def test_telemetry_test_reports_a_failed_export(
    cli: Any, otlp: FakeCollector, arrange: Callable[[FakeCollector], None], error: str
) -> None:
    """An export that the collector does not take gives the export error and exit 1 (#11388)."""
    arrange(otlp)

    result = cli("telemetry", "test")

    assert result.exit_code == 1
    assert error in result.output
    assert _TOOK_THE_SPAN not in result.output


def test_telemetry_test_reports_only_the_failures_of_its_own_export(
    cli: Any, otlp: FakeCollector
) -> None:
    """An export that failed earlier in the process, such as in the MCP server, does not count."""
    get_tracer().export_failures = 3

    assert cli("telemetry", "test").exit_code == 0


def test_telemetry_test_fails_when_the_flush_reaches_its_deadline(
    cli: Any, otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An export still in flight at the deadline is no success, and there is no error to print."""
    monkeypatch.setattr(telemetry_module, "DEFAULT_TELEMETRY_TEST_FLUSH_SECONDS", 0.05)
    release = threading.Event()
    monkeypatch.setattr(
        otlp, "export", lambda *_args: release.wait(THREAD_HANDOFF_BOUND_SECONDS * 2)
    )

    try:
        result = cli("telemetry", "test")
    finally:
        release.set()

    assert result.exit_code == 1
    assert "did not end within 0.05 s" in result.output
    assert _TOOK_THE_SPAN not in result.output


def test_telemetry_test_says_that_telemetry_is_off(cli: Any) -> None:
    """With telemetry off, the command says that it sent no span and names the setting."""
    result = cli("telemetry", "test")

    assert result.exit_code == 1
    assert "sent no span" in result.output
    assert "telemetry.enabled" in result.output
    assert _TOOK_THE_SPAN not in result.output


def test_telemetry_test_says_that_the_sampler_dropped_the_span(
    cli: Any, otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The collector takes the metric, but no span reaches it when the sampler drops the span."""
    monkeypatch.setenv("OTEL_TRACES_SAMPLER", "always_off")

    result = cli("telemetry", "test")

    assert result.exit_code == 1
    assert "sent no span" in result.output
    assert "OTEL_TRACES_SAMPLER" in result.output
    assert otlp.spans == []


def test_telemetry_open_ui() -> None:
    """devops telemetry open-ui prints Tempo URL."""
    result = runner.invoke(app, ["open-ui"])
    assert result.exit_code == 0
    assert "Tempo HTTP API" in result.output


def test_usage_errors_help_names_loki_url_and_setting(cli: Any) -> None:
    """`devops telemetry usage-errors --help` shows `--loki-url` and names `loki.url`."""
    result = cli("telemetry", "usage-errors", "--help")

    assert result.exit_code == 0
    assert "--loki-url" in result.output
    assert "loki.url" in result.output


def test_usage_errors_dry_run_uses_loki_url_option_when_setting_empty(
    cli: Any, web: WebFake
) -> None:
    """With `loki.url` empty, `--source loki --dry-run` stops naming `--loki-url` and succeeds with it."""
    refused = cli("telemetry", "usage-errors", "--source", "loki", "--dry-run")
    given = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--loki-url",
        "http://192.0.2.10:3100",
        "--dry-run",
    )

    assert (refused.exit_code, given.exit_code) == (1, 0)
    assert "--loki-url" in refused.output
    assert "GET" in given.output
    assert "http://192.0.2.10:3100/loki/api/v1/query_range" in given.output
    assert web.sent == []


def test_usage_errors_queries_loki_url_option_when_setting_empty(cli: Any, web: WebFake) -> None:
    """With `loki.url` empty, `--loki-url` reaches the Loki query of `usage-errors`."""
    web.serve(lambda _request: httpx2.Response(200, text=_EMPTY_LOKI_RESPONSE))

    result = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--loki-url",
        "http://192.0.2.10:3100",
        "--format",
        "json",
    )

    assert (result.exit_code, [request.url.split("?")[0] for request in web.recorded]) == (
        0,
        ["http://192.0.2.10:3100/loki/api/v1/query_range"],
    )


def test_usage_errors_loki_url_option_wins_over_setting(
    config: Callable[..., Path], cli: Any, web: WebFake
) -> None:
    """`--loki-url` is queried even when `loki.url` holds another address."""
    config(loki={"url": "http://example.com:3100"})
    web.serve(lambda _request: httpx2.Response(200, text=_EMPTY_LOKI_RESPONSE))

    result = cli(
        "telemetry",
        "usage-errors",
        "--source",
        "loki",
        "--loki-url",
        "http://192.0.2.10:3100",
        "--format",
        "json",
    )

    assert (result.exit_code, [request.url.split("?")[0] for request in web.recorded]) == (
        0,
        ["http://192.0.2.10:3100/loki/api/v1/query_range"],
    )


def test_the_span_of_a_connect_failure_names_the_collector(
    cli: Any, otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the collector does not answer, connect fails with TelemetryError on both spans."""
    from devops_cli.telemetry import collector as collector_mod
    from devops_cli.telemetry.tracer import OTelTelemetryClient

    endpoint = "http://collector.example.com:4318"
    expected_message = f"The collector at {endpoint} does not answer: HTTP 503 Service Unavailable"
    monkeypatch.setattr(collector_mod, "collector_endpoint", lambda *_args, **_kwargs: endpoint)
    monkeypatch.setattr(
        OTelTelemetryClient,
        "test_connection",
        lambda _self, **_kwargs: (False, "HTTP 503 Service Unavailable", 0.0),
    )

    result = cli("telemetry", "connect")

    spans = {span.name: span for span in otlp.spans}
    assert result.exit_code == 1
    assert expected_message in result.output
    assert [
        (
            name,
            spans[name].attributes.get("error.type"),
            spans[name].attributes.get("error.message"),
        )
        for name in ("cli.telemetry-connect-cmd", "cli.telemetry")
    ] == [
        ("cli.telemetry-connect-cmd", "TelemetryError", expected_message),
        ("cli.telemetry", "TelemetryError", None),
    ]
