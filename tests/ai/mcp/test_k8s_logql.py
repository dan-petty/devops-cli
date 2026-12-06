"""Unit tests for Kubernetes LogQL stream parser, evaluator, and query engine."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from unittest.mock import patch

import httpx2
import pytest

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any

    from tests.support.fakes.dns import DnsFake
    from tests.support.fakes.http import WebFake
    from tests.support.fakes.process import ProcessFake

from devops_cli.k8s.logql import (
    FilterOp,
    LogQLFilter,
    execute_kubectl_logql,
    execute_logql_query,
    execute_loki_query,
    extract_fields_json,
    extract_fields_logfmt,
    extract_trace_id,
    parse_logql_query,
)


def test_parse_logql_query_basic() -> None:
    """Test parsing simple stream selector and line filters."""
    query_str = '{app="frontend", namespace="default"} |= "error" != "timeout"'
    query = parse_logql_query(query_str)

    assert query.selectors == {"app": "frontend", "namespace": "default"}
    assert len(query.filters) == 2
    assert query.filters[0] == LogQLFilter(op=FilterOp.CONTAINS, pattern="error")
    assert query.filters[1] == LogQLFilter(op=FilterOp.NOT_CONTAINS, pattern="timeout")
    assert query.format_pipeline is None


def test_parse_logql_query_regex_and_pipeline() -> None:
    """Test parsing regex filters and format pipeline stages."""
    query_str = r'{component="ingress"} |~ "5\d\d" !~ "healthz" | json'
    query = parse_logql_query(query_str)

    assert query.selectors == {"component": "ingress"}
    assert len(query.filters) == 2
    assert query.filters[0] == LogQLFilter(op=FilterOp.REGEX_MATCH, pattern=r"5\d\d")
    assert query.filters[1] == LogQLFilter(op=FilterOp.NOT_REGEX_MATCH, pattern="healthz")
    assert query.format_pipeline == "json"


def test_parse_logql_query_logfmt_pipeline() -> None:
    """Test parsing logfmt pipeline stage."""
    query_str = '{app="worker"} | logfmt |= "finished"'
    query = parse_logql_query(query_str)

    assert query.selectors == {"app": "worker"}
    assert query.format_pipeline == "logfmt"
    assert len(query.filters) == 1
    assert query.filters[0] == LogQLFilter(op=FilterOp.CONTAINS, pattern="finished")


def test_parse_logql_query_empty_or_plain() -> None:
    """Test parsing plain text query or empty selector."""
    query = parse_logql_query("error")
    assert query.filters == [LogQLFilter(op=FilterOp.CONTAINS, pattern="error")]

    empty_query = parse_logql_query("{}")
    assert empty_query.selectors == {}
    assert empty_query.filters == []


def test_extract_trace_id() -> None:
    """Test extracting OpenTelemetry trace IDs from diverse log line patterns."""
    assert (
        extract_trace_id(
            "2026-09-10 INFO trace_id=4bf92f3577b34da6a3ce929d0e0e4736 request completed"
        )
        == "4bf92f3577b34da6a3ce929d0e0e4736"
    )
    assert (
        extract_trace_id(
            '{"level":"error","traceId":"0af7651916cd43dd8448eb211c80319c","msg":"failed"}'
        )
        == "0af7651916cd43dd8448eb211c80319c"
    )
    assert (
        extract_trace_id('traceID="1234567890abcdef1234567890abcdef" message="ok"')
        == "1234567890abcdef1234567890abcdef"
    )
    assert extract_trace_id("regular log line without trace") is None


def test_extract_fields_json() -> None:
    """Test structured JSON field extraction."""
    line = '{"level": "warn", "status": 404, "path": "/api/v1/missing"}'
    fields = extract_fields_json(line)
    assert fields == {"level": "warn", "status": 404, "path": "/api/v1/missing"}

    invalid_line = "not a valid json string"
    assert extract_fields_json(invalid_line) == {}


def test_extract_fields_logfmt() -> None:
    """Test logfmt key=value field extraction."""
    line = 'ts=2026-09-10 level=error caller=main.go:42 msg="connection refused" attempt=3'
    fields = extract_fields_logfmt(line)
    assert fields["level"] == "error"
    assert fields["caller"] == "main.go:42"
    assert fields["msg"] == "connection refused"
    assert fields["attempt"] == "3"


def test_execute_kubectl_logql_fallback(process_fake: ProcessFake) -> None:
    """Test fallback querying via kubectl logs when Loki is offline."""
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        "kubectl logs",
        ProcessAnswer(
            returncode=0,
            stdout=(
                "2026-09-10T10:00:00Z [INFO] service ready\n"
                "2026-09-10T10:00:01Z [ERROR] trace_id=4bf92f3577b34da6a3ce929d0e0e4736 connection failed\n"
            ),
        ),
    )
    query = parse_logql_query('{app="my-app"} |= "ERROR"')
    res = execute_kubectl_logql(query, namespace="default", limit=50)

    assert res.source == "k8s_fallback"
    assert len(res.entries) == 1
    assert "connection failed" in res.entries[0].line
    assert res.entries[0].trace_id == "4bf92f3577b34da6a3ce929d0e0e4736"


def test_execute_loki_query_success(web: WebFake) -> None:
    """Test querying Loki REST API successfully."""
    web.serve(
        lambda req: httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "resultType": "streams",
                    "result": [
                        {
                            "stream": {"app": "web", "namespace": "prod"},
                            "values": [
                                [
                                    "1788950400000000000",
                                    "2026-09-10T10:00:00Z ERROR trace_id=11223344556677881122334455667788 fail",
                                ],
                            ],
                        }
                    ],
                },
            },
        )
    )
    query = parse_logql_query('{app="web"} |= "ERROR"')
    res = execute_loki_query(query, loki_url="http://localhost:3100")

    assert res.source == "loki"
    assert len(res.entries) == 1
    assert "fail" in res.entries[0].line
    assert res.entries[0].trace_id == "11223344556677881122334455667788"
    assert res.entries[0].stream_labels == {"app": "web", "namespace": "prod"}


def test_execute_logql_query_dry_run() -> None:
    """Test dry run execution returns mock log entries."""
    query = parse_logql_query('{app="test"} |= "error"')
    res = execute_logql_query(query, dry_run=True)

    assert res.source == "dry_run"
    assert len(res.entries) > 0
    assert res.entries[0].trace_id is not None


def test_execute_loki_query_http_400_raises_domain_exception(web: WebFake) -> None:
    """Test execute_loki_query raises KubernetesLoggingError on HTTP 400 and does not swallow it."""
    from devops_cli.exceptions.k8s import KubernetesLoggingError

    web.serve(lambda req: httpx2.Response(400, text="parse error : syntax error"))
    query = parse_logql_query('{app="bad"}')
    with pytest.raises(KubernetesLoggingError) as exc_info:
        execute_loki_query(query, loki_url="http://localhost:3100")
    assert exc_info.value.status_code == 400
    assert "Invalid LogQL query" in str(exc_info.value)


def test_execute_logql_query_propagates_bad_query_error(web: WebFake) -> None:
    """Test execute_logql_query propagates KubernetesLoggingError and does not mask with kubectl fallback."""
    from devops_cli.exceptions.k8s import KubernetesLoggingError

    web.serve(lambda req: httpx2.Response(400, text="unsupported operation"))
    query = parse_logql_query('{app="bad"}')
    with pytest.raises(KubernetesLoggingError) as raised:
        execute_logql_query(query, loki_url="http://localhost:3100")
    assert raised.value.error_code == "K8S_LOGGING_ERROR"


def test_parse_logql_query_invalid_regex_raises_domain_error() -> None:
    """Test malformed regular expressions in LogQL query raise KubernetesLoggingError."""
    import pytest

    from devops_cli.exceptions.k8s import KubernetesLoggingError

    with pytest.raises(KubernetesLoggingError) as raised:
        parse_logql_query(r'{app="web"} |~ "[unclosed-bracket"')
    assert raised.value.error_code == "K8S_LOGGING_ERROR"


def test_execute_kubectl_logql_nonzero_exit_raises_with_stderr(process_fake: ProcessFake) -> None:
    """Exit code != 0 from kubectl logs raises KubernetesLoggingError with stderr in details (#8440)."""
    import pytest

    from devops_cli.exceptions.k8s import KubernetesLoggingError
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        "kubectl logs",
        ProcessAnswer(
            returncode=1,
            stdout="",
            stderr="error: You must be logged in to the server",
        ),
    )
    query = parse_logql_query('{namespace="devops", pod="api-0"}')
    with pytest.raises(KubernetesLoggingError) as raised:
        execute_kubectl_logql(query, namespace="devops")

    assert (
        raised.value.error_code,
        "error: You must be logged in to the server" in str(raised.value.details),
    ) == ("K8S_LOGGING_ERROR", True)


def test_execute_kubectl_logql_empty_stdout_with_stderr_raises(process_fake: ProcessFake) -> None:
    """Exit code 0 with empty stdout and stderr raises KubernetesLoggingError (#8440)."""
    import pytest

    from devops_cli.exceptions.k8s import KubernetesLoggingError
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        "kubectl logs",
        ProcessAnswer(returncode=0, stdout="", stderr="No resources found in devops namespace."),
    )
    query = parse_logql_query('{namespace="devops", container="service"}')
    with pytest.raises(KubernetesLoggingError) as raised:
        execute_kubectl_logql(query, namespace="devops")

    assert "No resources found in devops namespace." in str(raised.value.details)


def test_execute_kubectl_logql_namespace_only_selector_refused(process_fake: ProcessFake) -> None:
    """A namespace-only selector raises before running kubectl (#8440)."""
    import pytest

    from devops_cli.exceptions.k8s import KubernetesLoggingError

    query = parse_logql_query('{namespace="devops"}')
    with pytest.raises(KubernetesLoggingError) as raised:
        execute_kubectl_logql(query, limit=20)

    msg = str(raised.value)
    assert (
        "pod" in msg,
        "label" in msg,
        "loki.url" in msg,
        "--loki-url" in msg,
        process_fake.calls,
    ) == (True, True, True, True, [])


def test_execute_kubectl_logql_filter_reads_full_window_and_keeps_newest_matches(
    process_fake: ProcessFake,
) -> None:
    """A query with `|=` sends `--tail=-1`, finds early matches, and caps at newest `limit` (#8440)."""
    from tests.support.fakes.process import ProcessAnswer

    lines_50 = [
        "line 1 Repository not found",
        *(f"line {i} ok" for i in range(2, 51)),
    ]
    process_fake.answer("kubectl logs", ProcessAnswer(returncode=0, stdout="\n".join(lines_50)))
    query = parse_logql_query('{namespace="devops", pod="api-0"} |= "Repository not found"')
    res = execute_kubectl_logql(query, namespace="devops", limit=20)

    assert len(process_fake.calls) == 1
    argv = process_fake.calls[0].argv
    assert ("--tail=-1" in argv, "--tail=20" in argv) == (True, False)
    assert [entry.line for entry in res.entries] == ["line 1 Repository not found"]


def test_execute_kubectl_logql_filter_returns_newest_limit_matches(
    process_fake: ProcessFake,
) -> None:
    """When more than `limit` lines match `|=`, the newest `limit` matches are kept (#8440)."""
    from tests.support.fakes.process import ProcessAnswer

    lines = "\n".join(f"match-{i}" for i in range(1, 31))
    process_fake.answer("kubectl logs", ProcessAnswer(returncode=0, stdout=lines))
    query = parse_logql_query('{namespace="devops", pod="api-0"} |= "match-"')
    res = execute_kubectl_logql(query, namespace="devops", limit=5)

    assert [entry.line for entry in res.entries] == [
        "match-26",
        "match-27",
        "match-28",
        "match-29",
        "match-30",
    ]


def test_execute_kubectl_logql_without_filter_keeps_tail_limit(
    process_fake: ProcessFake,
) -> None:
    """Without a `|=` filter, `kubectl logs` keeps `--tail=<limit>` (#8440)."""
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer("kubectl logs", ProcessAnswer(returncode=0, stdout="line 1\n"))
    query = parse_logql_query('{namespace="devops", pod="api-0"}')
    execute_kubectl_logql(query, namespace="devops", limit=20)

    argv = process_fake.calls[0].argv
    assert ("--tail=20" in argv, "--tail=-1" in argv) == (True, False)


def test_cli_k8s_logs_reports_kubectl_fallback_error(
    cli: Callable[..., Any], process_fake: ProcessFake
) -> None:
    """`devops k8s logs` exits 1 and prints stderr when the fallback raises (#8440)."""
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        "kubectl logs",
        ProcessAnswer(returncode=1, stdout="", stderr="error: You must be logged in to the server"),
    )
    res = cli("k8s", "logs", "--query", '{namespace="devops", pod="api-0"}')

    assert (res.exit_code, "error: You must be logged in to the server" in res.output) == (
        1,
        True,
    )


def test_mcp_k8s_logs_flag_injection_rejected() -> None:
    """Test FastMCP k8s_logs tool flag injection rejection."""
    import pytest

    from devops_cli.ai.mcp.server import k8s_logs
    from devops_cli.exceptions import ValidationError

    with pytest.raises(ValidationError) as raised:
        k8s_logs(query="--injected-flag")
    assert raised.value.error_code == "VALIDATION_ERROR"


def test_execute_kubectl_logql_since_parameter(process_fake: ProcessFake) -> None:
    """Test execute_kubectl_logql forwards --since to kubectl logs."""
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        "kubectl logs",
        ProcessAnswer(returncode=0, stdout="2026-09-10T12:00:00Z app log line\n"),
    )
    query = parse_logql_query('{app="web"}')
    execute_kubectl_logql(query, namespace="prod", limit=20, since="45m")

    assert len(process_fake.calls) == 1
    cmd = process_fake.calls[0].argv
    assert "--since=45m" in cmd
    assert "-n" in cmd
    assert "prod" in cmd


def test_execute_logql_query_conflicting_namespace_raises_error() -> None:
    """Test execute_logql_query raises KubernetesLoggingError when query namespace conflicts with --namespace."""
    import pytest

    from devops_cli.exceptions.k8s import KubernetesLoggingError

    with pytest.raises(KubernetesLoggingError) as exc_info:
        execute_logql_query('{namespace="staging", app="web"}', namespace="production")
    assert "Conflicting namespace selector" in str(exc_info.value)


def test_execute_logql_query_fallback_passes_since(process_fake: ProcessFake) -> None:
    """Test execute_logql_query passes since duration to kubectl fallback on connection failure."""
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        "kubectl logs",
        ProcessAnswer(returncode=0, stdout="2026-09-10T12:00:00Z line\n"),
    )
    with patch("devops_cli.k8s.logql.execute_loki_query", side_effect=ConnectionError("Loki down")):
        query = parse_logql_query('{app="worker", namespace="default"}')
        execute_logql_query(query, namespace="default", since="2h", limit=50)

    assert len(process_fake.calls) == 1
    cmd = process_fake.calls[0].argv
    assert "--since=2h" in cmd
    assert "--tail=50" in cmd


def test_execute_kubectl_logql_rejects_invalid_namespace_or_pod() -> None:
    """Test execute_kubectl_logql rejects argument injection in namespace or pod."""
    from devops_cli.exceptions import ValidationError

    query = parse_logql_query('{app="web"}')
    with pytest.raises(ValidationError, match="Invalid Kubernetes namespace identifier"):
        execute_kubectl_logql(query, namespace="--all-namespaces")

    bad_pod_query = parse_logql_query('{pod="--field-selector=foo"}')
    with pytest.raises(ValidationError, match="Invalid Kubernetes pod identifier"):
        execute_kubectl_logql(bad_pod_query, namespace="default")


def test_execute_loki_query_byte_for_byte_passthrough_and_since(web: WebFake) -> None:
    """The query and duration parameters recorded at the HTTP fake reach Loki unchanged."""
    web.serve(
        lambda req: httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {"resultType": "streams", "result": []},
            },
        )
    )
    raw_query = '{app=~"api.*"} |= "error" | json | level="error"'
    parsed = parse_logql_query(raw_query)
    execute_loki_query(parsed, loki_url="http://localhost:3100", since="1h30m", limit=75)

    assert len(web.sent) == 1
    req = web.sent[0]
    assert req.url.params["query"] == raw_query
    assert req.url.params["since"] == "1h30m"
    assert req.url.params["limit"] == "75"
    assert req.url.params["direction"] == "BACKWARD"
    assert "start" not in req.url.params
    assert "end" not in req.url.params


def test_execute_logql_query_preserves_query_with_and_without_namespace(web: WebFake) -> None:
    """The query recorded at the HTTP fake equals the input byte for byte with and without --namespace."""
    web.serve(
        lambda req: httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {"resultType": "streams", "result": []},
            },
        )
    )
    query_without_ns = '{app=~"api.*"} |= "error"'
    execute_logql_query(query_without_ns, loki_url="http://localhost:3100")
    assert web.sent[-1].url.params["query"] == query_without_ns

    query_with_ns = '{app=~"api.*", namespace="prod"} |= "error"'
    execute_logql_query(query_with_ns, namespace="prod", loki_url="http://localhost:3100")
    assert web.sent[-1].url.params["query"] == query_with_ns


def test_execute_logql_query_missing_namespace_fails_before_request(web: WebFake) -> None:
    """A missing namespace fails before any request and prints the selector to use."""
    from devops_cli.exceptions.k8s import KubernetesLoggingError

    with pytest.raises(KubernetesLoggingError) as exc_info:
        execute_logql_query(
            '{app="api"} |= "error"', namespace="prod", loki_url="http://localhost:3100"
        )

    assert len(web.sent) == 0
    message = str(exc_info.value)
    assert "prod" in message
    assert '{app="api", namespace="prod"}' in message


def test_execute_kubectl_logql_fallback_supported_query(process_fake: ProcessFake) -> None:
    """In fallback mode, {app="api"} |= "error" runs kubectl logs with -l app=api."""
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        "kubectl logs",
        ProcessAnswer(
            stdout="2026-09-10T10:00:00Z app log with error\n2026-09-10T10:00:01Z app log ok\n"
        ),
    )
    query = parse_logql_query('{app="api"} |= "error"')
    res = execute_kubectl_logql(query, namespace="prod", limit=50, since="30m")

    assert len(process_fake.calls) == 1
    call = process_fake.calls[0]
    cmd_str = " ".join(call.argv)
    assert "-l app=api" in cmd_str or ("-l" in call.argv and "app=api" in call.argv)
    assert "-n" in call.argv
    assert "prod" in call.argv
    assert "--since=30m" in call.argv
    assert "--tail=-1" in call.argv

    assert res.source == "k8s_fallback"
    assert len(res.entries) == 1
    assert "with error" in res.entries[0].line


@pytest.mark.parametrize(
    "unsupported_query",
    [
        '{app=~"api.*"}',
        '{app!="api"}',
        '{app="api"} != "error"',
        '{app="api"} | level="error"',
        '{app="api"} | json',
        '{app="api"} | logfmt',
        r'{app="api"} |~ "5\d\d"',
        '{app="api"} !~ "healthz"',
    ],
)
def test_execute_kubectl_logql_fallback_refuses_unsupported_queries(
    unsupported_query: str,
) -> None:
    """In fallback mode, queries with regex matchers, !=, label filters, or pipelines fail with an error naming loki.url."""
    from devops_cli.exceptions.k8s import KubernetesLoggingError

    query = parse_logql_query(unsupported_query)
    with pytest.raises(KubernetesLoggingError) as exc_info:
        execute_kubectl_logql(query, namespace="default")

    assert "loki.url" in str(exc_info.value)


LOGS_TOOL_PARAMETERS = [
    "pod",
    "query_arg",
    "query",
    "container",
    "namespace",
    "follow",
    "tail",
    "limit",
    "since",
    "dry_run",
]
"""The parameters that the MCP tool of `devops k8s logs` publishes: no Loki URL."""

LOKI_ANSWER = json.dumps(
    {
        "data": {
            "result": [
                {
                    "stream": {"app": "web", "namespace": "prod"},
                    "values": [["1788950400000000000", "LOG-LINE-2635 from the default loki"]],
                }
            ]
        }
    }
)


async def _call_logs_tool(arguments: dict[str, object]) -> tuple[bool, str]:
    """Call `k8s_logs` the way an MCP client does: whether the call failed, and its reply."""
    from fastmcp import Client

    from devops_cli.ai.mcp.server import mcp

    async with Client(mcp) as client:
        await client.call_tool("hydrate_tool_domain", {"domain": "k8s"})
        result = await client.call_tool("k8s_logs", arguments, raise_on_error=False)
    return bool(result.is_error), "\n".join(getattr(block, "text", "") for block in result.content)


class TestLogsToolTakesNoLokiUrlFromTheModel:
    """The MCP tool `k8s_logs` queries the default Loki, never a URL that the calling model gives
    (#2635)."""

    async def test_the_tool_publishes_no_loki_url_parameter(self) -> None:
        """The schema holds the options of a log query and no Loki URL."""
        from fastmcp import Client

        from devops_cli.ai.mcp.server import mcp

        async with Client(mcp) as client:
            await client.call_tool("hydrate_tool_domain", {"domain": "k8s"})
            tools = await client.list_tools()

        assert [
            list(tool.input_schema["properties"]) for tool in tools if tool.name == "k8s_logs"
        ] == [LOGS_TOOL_PARAMETERS]

    @pytest.mark.parametrize(
        "loki_url",
        [
            "http://127.0.0.1:8200/v1/sys/seal-status?x=",
            "http://example.com:8200/v1/sys/seal-status?x=",
        ],
        ids=["loopback", "host in a private range"],
    )
    async def test_a_loki_url_argument_is_refused_and_reaches_no_socket(
        self, web: WebFake, dns: DnsFake, loki_url: str
    ) -> None:
        """A call that gives a URL fails, no request is sent, and no answer text comes back.

        On `origin/main` the client dialled port 8200 at the private level, wrote
        `GET /v1/sys/seal-status?query=...`, and the tool error held the text of the answer.
        """
        dns.add("example.com", "192.0.2.10")
        web.serve(lambda _request: httpx2.Response(500, text="MARKER-2635-answer-text"))

        failed, reply = await _call_logs_tool({"query": '{namespace="a"}', "loki_url": loki_url})

        assert (
            failed,
            "1. Parameter: `loki_url`\n   Kind: HALLUCINATED_PARAM\n" in reply,
            "MARKER-2635-answer-text" in reply,
            [request.url for request in web.recorded if ":8200" in request.url],
        ) == (True, True, False, [])

    async def test_a_call_with_no_url_falls_back_to_kubectl_with_no_http(
        self, web: WebFake, process_fake: ProcessFake
    ) -> None:
        """With `loki.url` unset, `k8s_logs` falls back to kubectl and sends no localhost HTTP request (#5481)."""
        from tests.support.fakes.process import ProcessAnswer

        process_fake.answer(
            "kubectl logs",
            ProcessAnswer(returncode=0, stdout="2026-09-10T12:00:00Z LOG-LINE-kubectl\n"),
        )

        failed, reply = await _call_logs_tool({"query": '{app="web"}'})

        assert (failed, web.recorded, "LOG-LINE-kubectl" in reply) == (False, [], True)

    async def test_a_call_queries_the_configured_loki(
        self, web: WebFake, config: Callable[..., Any]
    ) -> None:
        """With `loki.url` set, the tool dials that address and not the localhost default."""
        config(loki={"url": "http://example.com:3100"})
        web.serve(lambda _request: httpx2.Response(200, text=LOKI_ANSWER))

        failed, reply = await _call_logs_tool({"query": '{app="web"}'})

        assert (
            failed,
            [request.url.split("?")[0] for request in web.recorded],
            "LOG-LINE-2635 from the default loki" in reply,
        ) == (False, ["http://example.com:3100/loki/api/v1/query_range"], True)

    async def test_a_loki_url_argument_is_refused_when_the_setting_is_set(
        self, web: WebFake, config: Callable[..., Any]
    ) -> None:
        """A URL from the model still fails, and no socket is reached, when `loki.url` is set."""
        config(loki={"url": "http://example.com:3100"})

        failed, reply = await _call_logs_tool(
            {"query": '{app="web"}', "loki_url": "http://127.0.0.1:3100"}
        )

        assert (failed, "HALLUCINATED_PARAM" in reply, web.recorded) == (True, True, [])


def test_the_command_keeps_its_loki_url_option(web: WebFake, cli: Callable[..., Any]) -> None:
    """A person who types `--loki-url` still names the Loki that the command queries."""
    web.serve(lambda _request: httpx2.Response(200, text=LOKI_ANSWER))

    result = cli("k8s", "logs", '{app="web"}', "--loki-url", "http://example.com:3100")

    assert (result.exit_code, [request.url.split("?")[0] for request in web.recorded]) == (
        0,
        ["http://example.com:3100/loki/api/v1/query_range"],
    )
