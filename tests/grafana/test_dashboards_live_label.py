"""The live label rule of `devops grafana dashboards lint` (#9228).

The rule reads the label names of each `devops_cli_` metric from `GET /api/v1/labels` and
reports each `=` or `=~` matcher on a label that the metric does not carry. The `web` fixture
answers the Prometheus API below the HTTP entry point, so a test reads the requests that the fake
received and patches no name.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.prometheus.client import format_unix_timestamp
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake

PROMETHEUS_ENV = {"DEVOPS_CLI_PROMETHEUS_URL": "http://prometheus.example.com:9090"}
# The window of the live read: 7 days before the pinned clock.
WINDOW_SECONDS = 7 * 86400


def _serve_labels(web: WebFake, names: list[str]) -> None:
    """Answer each read of the label names API with `names`."""
    answer = httpx2.Response(200, json={"status": "success", "data": names})
    web.serve(lambda request: answer if request.url.path == "/api/v1/labels" else None)


def _dashboard(*exprs: str) -> dict[str, Any]:
    """A dashboard with one `stat` panel for each expression, in the order given."""
    return {
        "uid": "live-label",
        "title": "Live label",
        "panels": [
            {
                "id": index,
                "type": "stat",
                "title": f"Panel {index}",
                "gridPos": {"h": 4, "w": 6, "x": 6 * (index - 1), "y": 0},
                "datasource": {"type": "prometheus", "uid": "prometheus"},
                "fieldConfig": {"defaults": {"unit": "short"}},
                "targets": [{"expr": expr, "refId": "A", "legendFormat": "status"}],
            }
            for index, expr in enumerate(exprs, start=1)
        ],
    }


def _written(tmp_path: Path, dashboard: dict[str, Any]) -> Path:
    """Write `dashboard` as a dashboard JSON file and return its path."""
    path = tmp_path / "live-label.json"
    path.write_text(json.dumps(dashboard), encoding="utf-8")
    return path


def _start() -> str:
    """The start of the label window at the pinned clock."""
    return format_unix_timestamp(time.time() - WINDOW_SECONDS)


def test_live_label_reports_an_absent_label(
    cli: Callable[..., Any], web: WebFake, clock: ClockFake, tmp_path: Path
) -> None:
    """A matcher on a label that Prometheus does not return gives one finding, and the read
    names the metric and the start of the window (#9228)."""
    dashboard = _written(tmp_path, _dashboard('devops_cli_upstream_service_status{repo="$repo"}'))
    _serve_labels(web, ["job", "service"])

    result = cli("grafana", "dashboards", "lint", str(dashboard), "--live", env=PROMETHEUS_ENV)

    assert result.exit_code == 1
    assert "live-label" in result.output
    assert "Panel 1" in result.output
    assert "devops_cli_upstream_service_status" in result.output
    assert "repo" in result.output
    assert [dict(request.url.params) for request in web.sent] == [
        {"match[]": "devops_cli_upstream_service_status", "start": _start()}
    ]


def test_live_label_accepts_a_returned_label_and_a_negative_matcher(
    cli: Callable[..., Any], web: WebFake, clock: ClockFake, tmp_path: Path
) -> None:
    """A matcher on a returned label, and a `!=` matcher, give no finding."""
    dashboard = _written(
        tmp_path,
        _dashboard(
            'devops_cli_upstream_service_status{job="$job",service="github",service!="none"}'
        ),
    )
    _serve_labels(web, ["job", "service"])

    result = cli("grafana", "dashboards", "lint", str(dashboard), "--live", env=PROMETHEUS_ENV)

    assert (result.exit_code, "has no label" in result.output) == (0, False)


def test_live_label_skips_a_metric_with_no_series(
    cli: Callable[..., Any], web: WebFake, clock: ClockFake, tmp_path: Path
) -> None:
    """A metric with no series in the window gets no finding."""
    dashboard = _written(tmp_path, _dashboard('devops_cli_upstream_service_status{repo="$repo"}'))
    _serve_labels(web, [])

    result = cli("grafana", "dashboards", "lint", str(dashboard), "--live", env=PROMETHEUS_ENV)

    assert (result.exit_code, "has no label" in result.output) == (0, False)


def test_live_label_sends_one_request_for_each_metric(
    cli: Callable[..., Any], web: WebFake, clock: ClockFake, tmp_path: Path
) -> None:
    """Two panels on the same metric cost one read, and each metric costs its own."""
    dashboard = _written(
        tmp_path,
        _dashboard(
            'devops_cli_upstream_service_status{service="github"}',
            'devops_cli_upstream_service_status{service="cloudflare"}',
            "devops_cli_project_commits",
        ),
    )
    _serve_labels(web, ["job", "service"])

    result = cli("grafana", "dashboards", "lint", str(dashboard), "--live", env=PROMETHEUS_ENV)

    assert result.exit_code == 0
    assert [dict(request.url.params)["match[]"] for request in web.sent] == [
        "devops_cli_upstream_service_status",
        "devops_cli_project_commits",
    ]


def test_live_label_sends_no_request_without_the_option(
    cli: Callable[..., Any], web: WebFake, clock: ClockFake, tmp_path: Path
) -> None:
    """The lint without `--live` and the lint with `--dry-run` only send no request and plan
    none, because the static lint reads no series."""
    dashboard = _written(tmp_path, _dashboard('devops_cli_upstream_service_status{repo="$repo"}'))
    _serve_labels(web, ["job", "service"])

    static = cli("grafana", "dashboards", "lint", str(dashboard), env=PROMETHEUS_ENV)
    planned = cli("grafana", "dashboards", "lint", str(dashboard), "--dry-run", env=PROMETHEUS_ENV)

    assert (static.exit_code, planned.exit_code) == (0, 0)
    assert web.recorded == []
    assert "/api/v1/labels" not in planned.output


@pytest.mark.parametrize("dry_run_env", [None, "true"], ids=["flag", "env"])
def test_live_label_dry_run_flag_prints_the_planned_requests(
    cli: Callable[..., Any],
    web: WebFake,
    clock: ClockFake,
    refuse_requests: list[str],
    tmp_path: Path,
    dry_run_env: str | None,
) -> None:
    """`--live --dry-run`, and `DEVOPS_CLI_DRY_RUN=true` with `--live`, print one planned read for
    each metric and send no request."""
    dashboard = _written(
        tmp_path,
        _dashboard("devops_cli_upstream_service_status", "devops_cli_project_commits"),
    )
    argv = ["grafana", "dashboards", "lint", str(dashboard), "--live"]
    env = dict(PROMETHEUS_ENV)
    if dry_run_env is None:
        argv.append("--dry-run")
    else:
        env["DEVOPS_CLI_DRY_RUN"] = dry_run_env

    result = cli(*argv, env=env)

    assert (result.exit_code, web.recorded) == (0, [])
    assert result.output.count("/api/v1/labels") == 2
    assert "match[]=devops_cli_upstream_service_status" in result.output
    assert "match[]=devops_cli_project_commits" in result.output
    assert f"start={_start()}" in result.output


def test_live_label_stops_when_prometheus_url_is_not_set(
    cli: Callable[..., Any], web: WebFake, clock: ClockFake, tmp_path: Path
) -> None:
    """With no `prometheus.url` the command names the setting, exits 1, and sends nothing."""
    dashboard = _written(tmp_path, _dashboard('devops_cli_upstream_service_status{repo="$repo"}'))

    result = cli(
        "grafana",
        "dashboards",
        "lint",
        str(dashboard),
        "--live",
        env={"DEVOPS_CLI_PROMETHEUS_URL": ""},
    )

    assert result.exit_code == 1
    assert "Prometheus URL not configured. Run: devops config set prometheus.url <url>" in (
        result.output
    )
    assert web.recorded == []
