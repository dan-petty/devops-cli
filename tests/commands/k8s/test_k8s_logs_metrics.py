"""Tests for `devops k8s logs --metrics` LogQL instant metric queries (#5486)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx2
import pytest

from devops_cli.exceptions.k8s import KubernetesLoggingError
from devops_cli.k8s.cluster_plans import plan_k8s_logs
from devops_cli.k8s.logql import execute_logql_metrics_query
from tests.support.fakes.http import WebFake
from tests.support.fakes.process import ProcessFake


def test_k8s_logs_metrics_queries_instant_endpoint_and_prints_series(
    config: Callable[..., Path], web: WebFake, cli: Callable[..., Any]
) -> None:
    """`devops k8s logs --metrics` sends `/loki/api/v1/query` without `limit` and prints labels and values (#5486)."""
    config(loki={"url": "http://example.com:3100"})
    payload = {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [
                {"metric": {"reason": "Pulled"}, "value": [1700000000, "3"]},
                {"metric": {"reason": "Failed"}, "value": [1700000000, "1"]},
            ],
        },
    }
    web.serve(lambda _req: httpx2.Response(200, json=payload))

    expr = 'sum by (reason) (count_over_time({namespace="default"}[1h]))'
    result = cli("k8s", "logs", "--metrics", "-q", expr)

    assert result.exit_code == 0, result.output
    assert len(web.recorded) == 1
    parsed = urlparse(web.recorded[0].url)
    params = parse_qs(parsed.query)
    assert (
        f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        == "http://example.com:3100/loki/api/v1/query"
    )
    assert params.get("query") == [expr]
    assert "limit" not in params
    assert "reason=Pulled" in result.output
    assert "3" in result.output
    assert "reason=Failed" in result.output
    assert "1" in result.output


def test_k8s_logs_metrics_json_output_includes_labels_and_values(
    config: Callable[..., Path], web: WebFake, cli: Callable[..., Any]
) -> None:
    """`devops k8s logs --metrics --format json` returns structured series with labels and values (#5486)."""
    config(loki={"url": "http://example.com:3100"})
    payload = {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [{"metric": {"reason": "Pulled"}, "value": [1700000000, "3"]}],
        },
    }
    web.serve(lambda _req: httpx2.Response(200, json=payload))

    expr = 'sum by (reason) (count_over_time({namespace="default"}[1h]))'
    result = cli("k8s", "logs", "--metrics", "--format", "json", expr)

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["status"] == "success"
    assert data["series"] == [{"labels": {"reason": "Pulled"}, "value": "3"}]


def test_k8s_logs_stream_query_keeps_current_output(
    config: Callable[..., Path], web: WebFake, cli: Callable[..., Any]
) -> None:
    """Without `--metrics`, stream queries hit `/loki/api/v1/query_range` and keep log ordering (#5486)."""
    config(loki={"url": "http://example.com:3100"})
    stream_payload = {
        "data": {
            "result": [
                {
                    "stream": {"app": "web"},
                    "values": [
                        ["1788950400000000000", "first-log-entry"],
                        ["1788950401000000000", "second-log-entry"],
                    ],
                }
            ]
        }
    }
    web.serve(lambda _req: httpx2.Response(200, json=stream_payload))

    result = cli("k8s", "logs", '{app="web"}')

    assert result.exit_code == 0, result.output
    assert web.recorded[0].url.split("?")[0] == "http://example.com:3100/loki/api/v1/query_range"
    first_pos = result.output.find("first-log-entry")
    second_pos = result.output.find("second-log-entry")
    assert 0 <= first_pos < second_pos


def test_k8s_logs_metrics_refuses_kubectl_fallback_naming_loki_url(
    web: WebFake, process_fake: ProcessFake, cli: Callable[..., Any]
) -> None:
    """Metric queries without `loki.url` refuse the kubectl fallback and name `loki.url` (#5486)."""
    with pytest.raises(KubernetesLoggingError, match=r"loki\.url"):
        execute_logql_metrics_query('count_over_time({app="x"}[1h])')

    result = cli("k8s", "logs", "--metrics", "-q", 'count_over_time({app="x"}[1h])')
    assert result.exit_code != 0
    assert "loki.url" in result.output.lower()
    assert web.sent == []
    assert process_fake.calls == []


def test_plan_k8s_logs_metrics_targets_instant_query_endpoint(config: Callable[..., Path]) -> None:
    """`plan_k8s_logs(..., metrics=True)` plans GET `/loki/api/v1/query` with no `limit` (#5486)."""
    config(loki={"url": "http://example.com:3100"})
    requests = plan_k8s_logs(
        "",
        query='count_over_time({app="web"}[1h])',
        metrics=True,
    )
    assert len(requests) == 1
    assert requests[0].method == "GET"
    assert requests[0].target.startswith("http://example.com:3100/loki/api/v1/query?")


def test_k8s_logs_metrics_table_warns_on_empty_series(
    web: WebFake, config: Callable[..., Path], cli: Callable[..., Any]
) -> None:
    """Table rendering warns when a Loki instant query returns an empty vector (#5486)."""
    config(loki={"url": "http://example.com:3100"})
    web.serve(
        lambda _req: httpx2.Response(
            200,
            json={"status": "success", "data": {"resultType": "vector", "result": []}},
        )
    )
    empty_res = cli("k8s", "logs", "--metrics", "-q", 'count_over_time({app="x"}[1h])')
    assert empty_res.exit_code == 0, empty_res.output
    assert "no" in empty_res.output.lower()


def test_k8s_logs_metrics_table_exits_on_error_status(
    web: WebFake, config: Callable[..., Path], cli: Callable[..., Any]
) -> None:
    """Table rendering exits 1 when Loki returns a non-success query status (#5486)."""
    config(loki={"url": "http://example.com:3100"})
    web.serve(
        lambda _req: httpx2.Response(
            200,
            json={
                "status": "error",
                "error": "parse error at line 1",
                "data": {"resultType": "vector", "result": []},
            },
        )
    )
    err_res = cli("k8s", "logs", "--metrics", "-q", "bad_metric_query(")
    assert err_res.exit_code == 1
    assert "parse error at line 1" in err_res.output
