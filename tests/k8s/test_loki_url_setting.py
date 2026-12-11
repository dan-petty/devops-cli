"""The Loki address of a query: the option, else the `loki.url` setting, with no localhost fallback (#5481).

Issue #2651: the setting names the address that the command, the dry-run plan and the live
log pane dial, at the private egress level. Issue #5481 removes the `DEFAULT_LOKI_URL` localhost
fallback so unconfigured queries fall back to kubectl or fail naming `loki.url`.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.exceptions import ServiceRequestError, SSRFBlockedError
from devops_cli.exceptions.k8s import KubernetesLoggingError
from devops_cli.k8s.cluster_plans import plan_k8s_logs
from devops_cli.k8s.logql import (
    execute_logql_metrics_query,
    execute_logql_query,
    execute_loki_query,
    resolve_loki_url,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.dns import DnsFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessFake

LOKI_ANSWER = json.dumps(
    {
        "data": {
            "result": [
                {
                    "stream": {"app": "web"},
                    "values": [["1788950400000000000", "LOG-LINE-2651 from the configured loki"]],
                }
            ]
        }
    }
)


def _serve(web: WebFake) -> None:
    web.serve(lambda _request: httpx2.Response(200, text=LOKI_ANSWER))


def _query_target(web: WebFake) -> str:
    """The URL of the one request the fake received, without its query string."""
    assert len(web.recorded) == 1
    return web.recorded[0].url.split("?")[0]


def test_execute_logql_query_dials_the_setting(config: Callable[..., Path], web: WebFake) -> None:
    """`execute_logql_query` uses `loki.url` when it gets no URL argument."""
    config(loki={"url": "http://example.com:3100"})
    _serve(web)

    result = execute_logql_query('{app="web"}')

    assert (_query_target(web), result.source) == (
        "http://example.com:3100/loki/api/v1/query_range",
        "loki",
    )


def test_the_argument_wins_over_the_setting(
    config: Callable[..., Path], web: WebFake, dns: DnsFake
) -> None:
    """An explicit `loki_url` is dialled and the setting's host is not looked up."""
    config(loki={"url": "http://example.com:3100"})
    _serve(web)

    execute_logql_query('{app="web"}', loki_url="http://192.0.2.1:3100")

    assert (_query_target(web), dns.lookups_of("example.com")) == (
        "http://192.0.2.1:3100/loki/api/v1/query_range",
        [],
    )


def test_no_option_and_no_setting_falls_back_to_kubectl_with_no_http(
    web: WebFake, process_fake: ProcessFake
) -> None:
    """With neither the setting nor an argument, `execute_logql_query` uses kubectl and sends no HTTP."""
    process_fake.answer(
        "kubectl logs",
        ProcessAnswer(returncode=0, stdout="2026-09-10T12:00:00Z devops line\n"),
    )

    result = execute_logql_query('{app="web", namespace="devops"}')

    assert (result.source, web.sent) == ("k8s_fallback", [])


def test_resolve_loki_url_and_no_default_constant(config: Callable[..., Path]) -> None:
    """`resolve_loki_url` resolves explicit > setting, raises naming `loki.url` when unset, and `DEFAULT_LOKI_URL` is absent (#5481)."""
    from devops_cli.config import defaults
    from devops_cli.k8s import logql

    assert not hasattr(defaults, "DEFAULT_LOKI_URL")
    assert not hasattr(logql, "DEFAULT_LOKI_URL")
    assert (
        inspect.signature(execute_loki_query).parameters["loki_url"].default
        is inspect.Parameter.empty
    )

    with pytest.raises(KubernetesLoggingError, match=r"loki\.url"):
        resolve_loki_url()

    config(loki={"url": "http://loki.team:3100"})
    assert resolve_loki_url() == "http://loki.team:3100"
    assert resolve_loki_url("http://loki.example:3100") == "http://loki.example:3100"


def test_plan_k8s_logs_names_the_setting(config: Callable[..., Path]) -> None:
    """The dry-run plan names the same host as the real query."""
    config(loki={"url": "http://example.com:3100"})

    requests = plan_k8s_logs("api-pod", query='{app="web"}')

    assert [request.target.split("?")[0] for request in requests] == [
        "http://example.com:3100/loki/api/v1/query_range"
    ]


def test_plan_k8s_logs_plans_kubectl_when_loki_url_unset() -> None:
    """When `loki.url` is unset and no URL is passed, `plan_k8s_logs` falls back to kubectl (#5481)."""
    requests = plan_k8s_logs("api-pod", query='{app="web"}')

    assert [(request.method, request.target) for request in requests] == [("kubectl", "logs")]


@pytest.mark.parametrize("address", ["127.0.0.1", "192.0.2.10"])
def test_the_setting_dials_a_loopback_or_private_host(
    address: str,
    config: Callable[..., Path],
    web: WebFake,
    dns: DnsFake,
) -> None:
    """A host that answers a loopback or private address is dialled, whatever the AI setting says."""
    config(loki={"url": "http://example.com:3100"}, ai={"allow_private_network": False})
    dns.add("example.com", address)
    _serve(web)

    result = execute_logql_query('{app="web"}')

    assert (_query_target(web), result.source) == (
        "http://example.com:3100/loki/api/v1/query_range",
        "loki",
    )


def test_the_setting_refuses_a_cloud_metadata_host(
    config: Callable[..., Path], web: WebFake, dns: DnsFake
) -> None:
    """A host that answers a cloud metadata address raises `SSRFBlockedError` with no dial."""
    config(loki={"url": "http://example.com:3100"})
    dns.add("example.com", "169.254.169.254")
    _serve(web)

    with pytest.raises(SSRFBlockedError) as raised:
        execute_logql_query('{app="web"}')

    assert (type(raised.value), web.sent) == (SSRFBlockedError, [])


_GRAFANA_BASE = "http://grafana.example.com:3000"
_LOKI_METRIC_ANSWER = json.dumps(
    {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [{"metric": {"app": "web"}, "value": [1788950400, "42"]}],
        },
    }
)


def _serve_grafana_loki(
    web: WebFake,
    datasources: list[dict[str, Any]],
    *,
    query_answer: str = LOKI_ANSWER,
) -> None:
    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/datasources":
            return httpx2.Response(200, json=datasources)
        return httpx2.Response(200, text=query_answer, headers={"content-type": "application/json"})

    web.serve(answer)


def test_the_grafana_proxy_route_queries_with_the_grafana_auth_header(
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    keyring_store: FakeKeyring,
    web: WebFake,
) -> None:
    """With `grafana.url` set and `loki.url` unset, queries route through the Grafana proxy with
    the Grafana Authorization header (#9208)."""
    del keyring_store
    config(grafana={"url": _GRAFANA_BASE})
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_TOKEN", "glsa-test-9208")
    _serve_grafana_loki(web, [{"uid": "loki-1", "name": "Loki", "type": "loki"}])

    result = execute_logql_query('{app="web"}')

    assert [req.url.split("?")[0] for req in web.recorded] == [
        f"{_GRAFANA_BASE}/api/datasources",
        f"{_GRAFANA_BASE}/api/datasources/proxy/uid/loki-1/loki/api/v1/query_range",
    ]
    assert web.recorded[1].headers["authorization"] == "Bearer glsa-test-9208"
    assert result.source == "loki"


def test_the_setting_wins_over_the_grafana_proxy(
    config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch, web: WebFake
) -> None:
    """`loki.url` takes precedence over `grafana.url` without looking up datasources (#9208)."""
    config(loki={"url": "http://example.com:3100"}, grafana={"url": _GRAFANA_BASE})
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_TOKEN", "glsa-test-9208")
    _serve(web)

    result = execute_logql_query('{app="web"}')

    assert (_query_target(web), result.source) == (
        "http://example.com:3100/loki/api/v1/query_range",
        "loki",
    )


def test_the_option_wins_over_the_setting_and_the_grafana_proxy(
    config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch, web: WebFake
) -> None:
    """`--loki-url` takes precedence over both `loki.url` and `grafana.url` (#9208)."""
    config(loki={"url": "http://example.com:3100"}, grafana={"url": _GRAFANA_BASE})
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_TOKEN", "glsa-test-9208")
    _serve(web)

    result = execute_logql_query('{app="web"}', loki_url="http://192.0.2.1:3100")

    assert (_query_target(web), result.source) == (
        "http://192.0.2.1:3100/loki/api/v1/query_range",
        "loki",
    )


def test_the_grafana_proxy_route_dials_the_level_of_devops_grafana(
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
) -> None:
    """With `ai.allow_private_network` false, a private Grafana address raises `SSRFBlockedError` (#9208)."""
    del keyring_store
    config(grafana={"url": _GRAFANA_BASE}, ai={"allow_private_network": False})
    monkeypatch.setenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", "false")
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_TOKEN", "glsa-test-9208")
    dns.add("grafana.example.com", "192.0.2.10")
    _serve_grafana_loki(web, [{"uid": "loki-1", "name": "Loki", "type": "loki"}])

    with pytest.raises(SSRFBlockedError, match="egress level refuses"):
        execute_logql_query('{app="web"}')

    assert web.recorded == []


def test_the_grafana_proxy_route_dials_a_private_address_with_the_flag(
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    keyring_store: FakeKeyring,
    web: WebFake,
    dns: DnsFake,
) -> None:
    """With `ai.allow_private_network` true, a private Grafana address is dialled (#9208)."""
    del keyring_store
    config(grafana={"url": _GRAFANA_BASE}, ai={"allow_private_network": True})
    monkeypatch.setenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", "true")
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_TOKEN", "glsa-test-9208")
    dns.add("grafana.example.com", "192.0.2.10")
    _serve_grafana_loki(web, [{"uid": "loki-1", "name": "Loki", "type": "loki"}])

    result = execute_logql_query('{app="web"}')

    assert result.source == "loki"
    assert len(web.recorded) == 2


def test_the_grafana_proxy_route_errors_with_no_loki_datasource(
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    keyring_store: FakeKeyring,
    web: WebFake,
    cli: Callable[..., Any],
) -> None:
    """A Grafana with zero Loki datasources exits 1 naming `loki.url` and sends no query (#9208)."""
    del keyring_store
    config(grafana={"url": _GRAFANA_BASE})
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_TOKEN", "glsa-test-9208")
    _serve_grafana_loki(web, [{"uid": "prom-1", "name": "Prometheus", "type": "prometheus"}])

    result = cli("k8s", "logs", '{namespace="devops"}')

    assert result.exit_code == 1
    assert "loki.url" in result.output
    assert [req.url.split("?")[0] for req in web.recorded] == [f"{_GRAFANA_BASE}/api/datasources"]


def test_the_grafana_proxy_route_errors_with_two_loki_datasources(
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    keyring_store: FakeKeyring,
    web: WebFake,
    cli: Callable[..., Any],
) -> None:
    """A Grafana with two Loki datasources exits 1 naming `loki.url` and sends no query (#9208)."""
    del keyring_store
    config(grafana={"url": _GRAFANA_BASE})
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_TOKEN", "glsa-test-9208")
    _serve_grafana_loki(
        web,
        [
            {"uid": "loki-1", "name": "Loki 1", "type": "loki"},
            {"uid": "loki-2", "name": "Loki 2", "type": "loki"},
        ],
    )

    result = cli("k8s", "logs", '{namespace="devops"}')

    assert result.exit_code == 1
    assert "loki.url" in result.output
    assert [req.url.split("?")[0] for req in web.recorded] == [f"{_GRAFANA_BASE}/api/datasources"]


def test_the_grafana_proxy_route_serves_a_metric_query(
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    keyring_store: FakeKeyring,
    web: WebFake,
) -> None:
    """A metric query routes to `/api/datasources/proxy/uid/<uid>/loki/api/v1/query` with auth (#9208)."""
    del keyring_store
    config(grafana={"url": _GRAFANA_BASE})
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_TOKEN", "glsa-test-9208")
    _serve_grafana_loki(
        web,
        [{"uid": "loki-1", "name": "Loki", "type": "loki"}],
        query_answer=_LOKI_METRIC_ANSWER,
    )

    result = execute_logql_metrics_query('count_over_time({app="web"}[1h])')

    assert result.status == "success"
    assert result.series[0].value == "42"
    assert web.recorded[1].url.split("?")[0] == (
        f"{_GRAFANA_BASE}/api/datasources/proxy/uid/loki-1/loki/api/v1/query"
    )
    assert web.recorded[1].headers["authorization"] == "Bearer glsa-test-9208"
    assert "limit=" not in web.recorded[1].url


def test_the_grafana_proxy_route_dry_run_plans_the_grafana_host_with_no_request(
    config: Callable[..., Path], web: WebFake, cli: Callable[..., Any]
) -> None:
    """`--dry-run` plans the Grafana proxy log target without making any HTTP request (#9208)."""
    config(grafana={"url": _GRAFANA_BASE})

    result = cli("k8s", "logs", '{namespace="devops"}', "--dry-run")

    assert result.exit_code == 0
    assert f"{_GRAFANA_BASE}/api/datasources/proxy/uid/" in result.output
    assert "/loki/api/v1/query_range" in result.output
    assert web.sent == []


def test_the_grafana_metric_route_dry_run_plans_the_instant_endpoint(
    config: Callable[..., Path], web: WebFake, cli: Callable[..., Any]
) -> None:
    """`--dry-run --metrics` plans the Grafana proxy instant query target without HTTP (#9208)."""
    config(grafana={"url": _GRAFANA_BASE})

    result = cli("k8s", "logs", "--metrics", 'count_over_time({app="web"}[1h])', "--dry-run")

    assert result.exit_code == 0
    assert f"{_GRAFANA_BASE}/api/datasources/proxy/uid/" in result.output
    assert "/loki/api/v1/query" in result.output
    assert web.sent == []


def test_the_grafana_proxy_route_wraps_a_datasource_failure(
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    keyring_store: FakeKeyring,
    clock: ClockFake,
    web: WebFake,
    process_fake: ProcessFake,
) -> None:
    """A 5xx on `/api/datasources` raises `KubernetesLoggingError` (not `LokiRouteNotConfiguredError`)
    chained from `ServiceRequestError` without falling back to kubectl (#9208)."""
    from devops_cli.exceptions.k8s import LokiRouteNotConfiguredError

    del keyring_store, clock
    config(grafana={"url": _GRAFANA_BASE})
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_TOKEN", "glsa-test-9208")
    web.serve(lambda _request: httpx2.Response(502, text="Bad Gateway"))

    with pytest.raises(KubernetesLoggingError) as raised:
        execute_logql_query('{namespace="devops"}')

    assert not isinstance(raised.value, LokiRouteNotConfiguredError)
    assert isinstance(raised.value.__cause__, ServiceRequestError)
    assert process_fake.calls == []


def test_a_query_with_no_route_names_loki_url_and_grafana_url(
    cli: Callable[..., Any],
) -> None:
    """With neither `loki.url` nor `grafana.url`, a namespace-only query exits 1 naming both (#9208)."""
    result = cli("k8s", "logs", '{namespace="devops"}')

    assert result.exit_code == 1
    assert "loki.url" in result.output
    assert "grafana.url" in result.output
