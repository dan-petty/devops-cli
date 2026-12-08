"""LLM serving and GPU metrics in Prometheus (#546).

Prometheus scraped no gateway or GPU metric, so #545's imbalance was found by exec-ing
`nvidia-smi` in each pod, and `llm-stack.json` queried `http_requests_total`, which nothing in
the stack exposes.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.ai import pool_load as pool_load_module
from devops_cli.ai.pool_load import pool_load, window_seconds
from devops_cli.http.egress import EgressLevel
from tests.support.fakes.http import WebFake


def _fake_prometheus(expr: str) -> list[tuple[dict[str, str], float]]:
    """Answers shaped like Prometheus's for a pool of two Ollama nodes and two GPU hosts."""
    ollama_0 = "http://ollama-0.ollama-nodes.ollama.svc.cluster.local:11434/v1"
    ollama_1 = "http://ollama-1.ollama-nodes.ollama.svc.cluster.local:11434/v1"
    if "litellm_deployment_total_requests_total[" in expr:
        return [({"api_base": ollama_1}, 120.0), ({"api_base": ollama_0}, 30.0), ({}, 5.0)]
    if "litellm_deployment_failure_responses_total" in expr:
        return [({"api_base": ollama_0}, 2.0)]
    if "litellm_llm_api_latency_metric_sum" in expr:
        return [({"api_base": ollama_1}, 1.8), ({"api_base": ollama_0}, 0.4)]
    if "DCGM_FI_DEV_GPU_UTIL_RATIO" in expr:
        return [
            ({"hostname": "gpu-node", "gpu": "0", "modelName": "RTX 3090"}, 0.42),
            ({"hostname": "gpu-node-2", "gpu": "0", "modelName": "RTX 3090"}, 0.10),
        ]
    if "DCGM_FI_DEV_FB_USED_BYTES" in expr:
        return [
            ({"hostname": "gpu-node", "gpu": "0", "modelName": "RTX 3090"}, 1073741824.0),
            ({"hostname": "gpu-node-2", "gpu": "0", "modelName": "RTX 3090"}, 536870912.0),
        ]
    return []


def _recording(exprs: list[str]) -> Callable[[str], list[tuple[dict[str, str], float]]]:
    """A query that records each expression it is asked for, then answers the fake's series."""

    def query(expr: str) -> list[tuple[dict[str, str], float]]:
        exprs.append(expr)
        return _fake_prometheus(expr)

    return query


def test_pool_load_reports_views_of_each_backend() -> None:
    """Verify each backend's gateway figures land on their respective rows, and each GPU row
    carries its host, its 0-1 utilisation and its peak memory in bytes."""
    load = pool_load(_fake_prometheus, "1h")

    assert (
        [(b.backend, b.requests, b.failures, b.mean_in_flight) for b in load.backends],
        [(g.host, g.gpu, g.model, g.mean_utilisation, g.peak_memory_bytes) for g in load.gpus],
    ) == (
        [("ollama-0", 30.0, 2.0, 0.4), ("ollama-1", 120.0, 0.0, 1.8)],
        [
            ("gpu-node", "0", "RTX 3090", 0.42, 1073741824.0),
            ("gpu-node-2", "0", "RTX 3090", 0.10, 536870912.0),
        ],
    )


def test_the_gpu_queries_read_the_dcgm_4_7_fields_and_the_hostname_label() -> None:
    """Verify the GPU queries name the live fields and group them by `hostname`, and name no old
    field."""
    exprs: list[str] = []

    pool_load(_recording(exprs), "1h")

    assert [expr for expr in exprs if "DCGM_" in expr] == [
        "avg by (hostname, gpu, modelName) (avg_over_time(DCGM_FI_DEV_GPU_UTIL_RATIO[1h]))",
        "max by (hostname, gpu, modelName) (max_over_time(DCGM_FI_DEV_FB_USED_BYTES[1h]))",
    ]


def test_the_backend_join_reads_only_the_deployments_with_an_api_base() -> None:
    """Verify the join selects the deployment series that carry an `api_base`, so each match group
    holds one right-hand series and the report keeps only the named backends."""
    exprs: list[str] = []

    load = pool_load(_recording(exprs), "1h")

    join = [expr for expr in exprs if "litellm_llm_api_latency_metric_sum" in expr]
    assert (
        len(join),
        ['litellm_deployment_total_requests_total{api_base!=""}' in expr for expr in join],
        [b.backend for b in load.backends],
    ) == (1, [True], ["ollama-0", "ollama-1"])


@pytest.mark.parametrize(("window", "seconds"), [("30m", 1800), ("2h", 7200), ("1d", 86400)])
def test_windows_are_promql_durations(window: str, seconds: int) -> None:
    """Verify the window is read as PromQL reads it."""
    assert window_seconds(window) == seconds


@pytest.mark.parametrize("window", ["", "1w", "0h", "1h30m", "1h;drop"])
def test_other_windows_are_refused(window: str) -> None:
    """Verify only a plain duration reaches a query."""
    with pytest.raises(ValueError, match="not a duration"):
        window_seconds(window)


def _fake_prometheus_http(request: httpx2.Request) -> httpx2.Response | None:
    if "/api/v1/query" not in str(request.url):
        return None
    expr = request.url.params.get("query", "")
    ollama_0 = "http://ollama-0.ollama-nodes.ollama.svc.cluster.local:11434/v1"
    ollama_1 = "http://ollama-1.ollama-nodes.ollama.svc.cluster.local:11434/v1"
    results: list[dict[str, Any]] = []
    if "litellm_deployment_total_requests_total[" in expr:
        results = [
            {"metric": {"api_base": ollama_1}, "value": [1000, "120.0"]},
            {"metric": {"api_base": ollama_0}, "value": [1000, "30.0"]},
            {"metric": {}, "value": [1000, "5.0"]},
        ]
    elif "litellm_deployment_failure_responses_total" in expr:
        results = [{"metric": {"api_base": ollama_0}, "value": [1000, "2.0"]}]
    elif "litellm_llm_api_latency_metric_sum" in expr:
        results = [
            {"metric": {"api_base": ollama_1}, "value": [1000, "1.8"]},
            {"metric": {"api_base": ollama_0}, "value": [1000, "0.4"]},
        ]
    elif "DCGM_FI_DEV_GPU_UTIL_RATIO" in expr:
        results = [
            {
                "metric": {"hostname": "gpu-node", "gpu": "0", "modelName": "RTX 3090"},
                "value": [1000, "0.42"],
            },
            {
                "metric": {"hostname": "gpu-node-2", "gpu": "0", "modelName": "RTX 3090"},
                "value": [1000, "0.1"],
            },
        ]
    elif "DCGM_FI_DEV_FB_USED_BYTES" in expr:
        results = [
            {
                "metric": {"hostname": "gpu-node", "gpu": "0", "modelName": "RTX 3090"},
                "value": [1000, "1073741824"],
            },
            {
                "metric": {"hostname": "gpu-node-2", "gpu": "0", "modelName": "RTX 3090"},
                "value": [1000, "536870912"],
            },
        ]
    return httpx2.Response(
        200,
        json={"status": "success", "data": {"resultType": "vector", "result": results}},
    )


def test_load_reports_the_pool_as_json(
    config: Callable[..., Path], web: WebFake, cli: Callable[..., Any]
) -> None:
    """Verify `devops ai gateway load` reports the window's backends and GPUs, with the host and the
    bytes of each GPU row."""
    config(
        prometheus={"url": "http://prometheus.example:9090"},
        ai={"allow_private_network": True},
    )
    web.serve(_fake_prometheus_http)

    result = cli("ai", "gateway", "load", "--window", "2h", "-f", "json")
    report = json.loads(result.stdout)

    assert (
        result.exit_code,
        report["window"],
        [b["backend"] for b in report["backends"]],
        [(g["host"], g["mean_utilisation"], g["peak_memory_bytes"]) for g in report["gpus"]],
    ) == (
        0,
        "2h",
        ["ollama-0", "ollama-1"],
        [
            ("gpu-node", 0.42, 1073741824.0),
            ("gpu-node-2", 0.1, 536870912.0),
        ],
    )


def test_load_table_and_an_empty_pool(
    config: Callable[..., Path], web: WebFake, cli: Callable[..., Any]
) -> None:
    """Verify the table shows each GPU host, its utilisation as a percentage and its peak memory
    with a unit, and a Prometheus without the pool's metrics is named rather than shown as idle."""
    config(
        prometheus={"url": "http://prometheus.example:9090"},
        ai={"allow_private_network": True},
    )
    web.serve(_fake_prometheus_http)
    table = cli("ai", "gateway", "load")

    web.servers.clear()
    web.serve(
        lambda r: httpx2.Response(
            200,
            json={"status": "success", "data": {"resultType": "vector", "result": []}},
        )
    )
    empty = cli("ai", "gateway", "load")

    assert (
        (
            table.exit_code,
            "gpu-node" in table.stdout,
            "gpu-node-2" in table.stdout,
            "42%" in table.stdout,
            "10%" in table.stdout,
            "1.0 GB" in table.stdout,
            "512.0 MB" in table.stdout,
        ),
        (empty.exit_code, "No LLM pool or GPU metrics" in empty.stdout),
    ) == ((0, True, True, True, True, True, True), (0, True))


def test_load_needs_prometheus_and_a_valid_window(
    config: Callable[..., Path], web: WebFake, cli: Callable[..., Any]
) -> None:
    """Verify a missing Prometheus URL or a malformed window exits non-zero without querying."""
    config(prometheus={"url": ""})
    unconfigured = cli("ai", "gateway", "load")

    config(
        prometheus={"url": "http://prometheus.example:9090"},
        ai={"allow_private_network": True},
    )
    web.serve(_fake_prometheus_http)
    bad_window = cli("ai", "gateway", "load", "--window", "forever")

    assert (
        unconfigured.exit_code,
        bad_window.exit_code,
        "not a duration" in (bad_window.stdout + bad_window.stderr),
    ) == (
        1,
        1,
        True,
    )


def test_prometheus_errors_are_reported(refusing_port: int) -> None:
    """Verify an unreachable Prometheus is reported, not raised."""
    query = pool_load_module.prometheus_query(
        f"http://127.0.0.1:{refusing_port}", timeout=1, level=EgressLevel.LOOPBACK
    )

    with pytest.raises(pool_load_module.PoolLoadError, match="did not answer"):
        query("up")


def test_window_seconds_bounds_and_prometheus_query_validation() -> None:
    """Verify window_seconds enforces 30-day limit and a query refuses a scheme other than http."""
    with pytest.raises(ValueError, match="exceeds maximum permitted limit"):
        window_seconds("31d")

    query = pool_load_module.prometheus_query(
        "ftp://example.com", timeout=1, level=EgressLevel.LOOPBACK
    )
    with pytest.raises(pool_load_module.PoolLoadError, match="unsupported protocol"):
        query("up")

    assert (window_seconds("30d"), window_seconds("1h")) == (30 * 86400, 3600)
