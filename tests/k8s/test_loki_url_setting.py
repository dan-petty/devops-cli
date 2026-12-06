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

import httpx2
import pytest

from devops_cli.exceptions import SSRFBlockedError
from devops_cli.exceptions.k8s import KubernetesLoggingError
from devops_cli.k8s.cluster_plans import plan_k8s_logs
from devops_cli.k8s.logql import execute_logql_query, execute_loki_query, resolve_loki_url
from tests.support.fakes.dns import DnsFake
from tests.support.fakes.http import WebFake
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
