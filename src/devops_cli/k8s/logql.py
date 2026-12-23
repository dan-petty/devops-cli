"""Native LogQL stream parser, evaluator, and cluster logging engine."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final

import httpx2

from devops_cli.config.constants import CONST_K8S_IN_CLUSTER_API_SERVER_ENV, CONST_LOKI_PAGE_LIMIT
from devops_cli.config.defaults import (
    DEFAULT_K8S_NAMESPACE,
    DEFAULT_LOG_QUERY_LIMIT,
    DEFAULT_LOG_QUERY_SINCE,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import run_subprocess
from devops_cli.core.validation import is_valid_k8s_name
from devops_cli.dry_run import is_dry_run, render_dry_run_result
from devops_cli.exceptions import ServiceRequestError, ValidationError
from devops_cli.exceptions.k8s import KubernetesLoggingError, LokiRouteNotConfiguredError
from devops_cli.grafana.client import GrafanaClient
from devops_cli.grafana.endpoint import (
    datasource_proxy_base,
    datasource_proxy_url,
    resolve_grafana_endpoint,
)
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.http.retry import SERVICE_READ_RETRY, service_error
from devops_cli.http.urls import service_base_url
from devops_cli.lang import ERRORS
from devops_cli.models.prometheus import PrometheusQueryResult
from devops_cli.telemetry.tracer import trace_span

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings

logger = logging.getLogger(__name__)

# The read timeout of one metric query. A 7-day count over the result lines takes about 1 s.
_METRIC_QUERY_TIMEOUT_SECONDS: Final = 60.0


_TRACE_ID_REGEX = re.compile(
    r'(?:trace_id|traceId|traceID)[=:"\s]+([0-9a-fA-F]{16,32})', re.IGNORECASE
)
_LOGFMT_REGEX = re.compile(r'([a-zA-Z0-9_\-\.]+)=(?:"([^"]*)"|([^\s]+))')
_MATCHER_TOKEN_REGEX = re.compile(
    r'([a-zA-Z0-9_\-\.]+)\s*(=~|!~|!=|=)\s*(?:"([^"\\]*(?:\\.[^"\\]*)*)"|\'([^\'\\]*(?:\\.[^\'\\]*)*)\')'
)
_CONTAINS_FILTER_REGEX = re.compile(
    r'\|=\s*(?:"([^"\\]*(?:\\.[^"\\]*)*)"|\'([^\'\\]*(?:\\.[^\'\\]*)*)\')'
)
_FILTER_REGEX = re.compile(r'(\|=|\!=|\|~|!~)\s*"([^"]*)"')


class FilterOp(StrEnum):
    """LogQL line filter operations."""

    CONTAINS = "|="
    NOT_CONTAINS = "!="
    REGEX_MATCH = "|~"
    NOT_REGEX_MATCH = "!~"


@dataclass(frozen=True)
class LogQLFilter:
    """A single LogQL line filter."""

    op: FilterOp
    pattern: str


@dataclass
class LogQLQuery:
    """Parsed LogQL expression containing selectors, filters, and pipeline format."""

    raw_query: str
    selectors: dict[str, str] = field(default_factory=dict)
    filters: list[LogQLFilter] = field(default_factory=list)
    format_pipeline: str | None = None


@dataclass
class LogEntry:
    """A single parsed and correlated log entry."""

    timestamp: str
    line: str
    stream_labels: dict[str, str] = field(default_factory=dict)
    fields: dict[str, Any] = field(default_factory=dict)
    trace_id: str | None = None


@dataclass
class LogQueryResult:
    """Result of evaluating a LogQL query against Loki or Kubernetes fallback."""

    query: LogQLQuery
    entries: list[LogEntry] = field(default_factory=list)
    source: str = "loki"
    duration_ms: float = 0.0


def extract_trace_id(line: str) -> str | None:
    """Extract OpenTelemetry trace ID from log line if present."""
    match = _TRACE_ID_REGEX.search(line)
    return match.group(1).lower() if match else None


def extract_fields_json(line: str) -> dict[str, Any]:
    """Safely parse JSON formatted log line into dictionary."""
    start = line.find("{")
    end = line.rfind("}")
    if start == -1 or end == -1 or start >= end:
        return {}
    try:
        data = json.loads(line[start : end + 1])
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def extract_fields_logfmt(line: str) -> dict[str, str]:
    """Parse logfmt key=value pairs into dictionary."""
    matches = _LOGFMT_REGEX.findall(line)
    return {k: v1 if v1 else v2 for k, v1, v2 in matches}


def _parse_stream_selectors(selector_part: str) -> dict[str, str]:
    """Extract stream label selectors from LogQL braces block {app="x", ...}."""
    content = selector_part.strip().lstrip("{").rstrip("}").strip()
    if not content:
        return {}
    return {
        m.group(1): m.group(3) if m.group(3) is not None else m.group(4)
        for m in _MATCHER_TOKEN_REGEX.finditer(content)
        if m.group(2) == "="
    }


def _parse_filters_and_pipeline(
    remaining_text: str,
) -> tuple[list[LogQLFilter], str | None]:
    """Parse line filters and pipeline stages from query body."""
    filters: list[LogQLFilter] = []
    pipeline: str | None = None

    if "| json" in remaining_text:
        pipeline = "json"
        remaining_text = remaining_text.replace("| json", "")
    elif "| logfmt" in remaining_text:
        pipeline = "logfmt"
        remaining_text = remaining_text.replace("| logfmt", "")

    for op_str, pattern in _FILTER_REGEX.findall(remaining_text):
        try:
            op = FilterOp(op_str)
            if op in (FilterOp.REGEX_MATCH, FilterOp.NOT_REGEX_MATCH):
                try:
                    re.compile(pattern)
                except re.error as exc:
                    raise KubernetesLoggingError(
                        f"Invalid LogQL regular expression '{pattern}': {exc}",
                        query=pattern,
                    ) from exc
            filters.append(LogQLFilter(op=op, pattern=pattern))
        except ValueError:
            continue

    return filters, pipeline


def parse_logql_query(query_str: str) -> LogQLQuery:
    """Parse raw LogQL string into structured LogQLQuery model."""
    cleaned = query_str.strip()
    if not cleaned:
        return LogQLQuery(raw_query=query_str)

    if cleaned.startswith("{") and "}" in cleaned:
        brace_end = cleaned.find("}")
        selector_part = cleaned[: brace_end + 1]
        remaining = cleaned[brace_end + 1 :].strip()
        selectors = _parse_stream_selectors(selector_part)
        filters, pipeline = _parse_filters_and_pipeline(remaining)
        return LogQLQuery(
            raw_query=query_str,
            selectors=selectors,
            filters=filters,
            format_pipeline=pipeline,
        )

    # Plain text search without stream selector
    filters, pipeline = _parse_filters_and_pipeline(cleaned)
    if not filters and cleaned:
        filters = [LogQLFilter(op=FilterOp.CONTAINS, pattern=cleaned)]
    return LogQLQuery(
        raw_query=query_str,
        selectors={},
        filters=filters,
        format_pipeline=pipeline,
    )


def _extract_entry_fields(line: str, pipeline: str | None) -> dict[str, Any]:
    """Extract structured fields based on configured format pipeline."""
    if pipeline == "json":
        return extract_fields_json(line)
    if pipeline == "logfmt":
        return extract_fields_logfmt(line)
    # Automatic fallback if line starts with {
    if line.strip().startswith("{"):
        return extract_fields_json(line)
    return {}


def _validate_fallback_query(raw_query: str) -> tuple[dict[str, str], list[str]]:
    """Verify that the query is supported by kubectl fallback, returning selectors and |= filters."""
    raw = raw_query.strip()
    err_msg = (
        'The kubectl fallback supports only label="value" matchers and |= filters. '
        "Configure loki.url to evaluate this query."
    )
    if not (raw.startswith("{") and "}" in raw):
        raise KubernetesLoggingError(err_msg, query=raw_query)

    brace_end = raw.find("}")
    selector_content = raw[1:brace_end].strip()
    remaining = raw[brace_end + 1 :].strip()

    if not selector_content:
        raise KubernetesLoggingError(err_msg, query=raw_query)

    selectors: dict[str, str] = {}
    for m in _MATCHER_TOKEN_REGEX.finditer(selector_content):
        if m.group(2) != "=":
            raise KubernetesLoggingError(err_msg, query=raw_query)
        selectors[m.group(1)] = m.group(3) if m.group(3) is not None else m.group(4)

    if not selectors:
        raise KubernetesLoggingError(err_msg, query=raw_query)

    reconstructed = _MATCHER_TOKEN_REGEX.sub("", selector_content)
    if reconstructed.replace(",", "").strip():
        raise KubernetesLoggingError(err_msg, query=raw_query)

    if remaining:
        cleaned_remaining = _CONTAINS_FILTER_REGEX.sub("", remaining).strip()
        if cleaned_remaining:
            raise KubernetesLoggingError(err_msg, query=raw_query)

    substring_filters = [
        m.group(1) if m.group(1) is not None else m.group(2)
        for m in _CONTAINS_FILTER_REGEX.finditer(remaining)
    ]
    return selectors, substring_filters


def _build_kubectl_logs_cmd(
    ns: str,
    selectors: dict[str, str],
    limit: int,
    since: str | None,
    *,
    has_filter: bool = False,
    raw_query: str | None = None,
) -> list[str]:
    """Construct argument list for kubectl logs execution."""
    cmd = ["kubectl", "logs", "-n", ns]
    if "pod" in selectors:
        pod = selectors["pod"].removeprefix("pod/")
        if not is_valid_k8s_name(pod):
            raise ValidationError(f"Invalid Kubernetes pod identifier: '{pod}'")
        cmd.append(pod)
    else:
        label_parts = [f"{k}={v}" for k, v in selectors.items() if k != "namespace"]
        if not label_parts:
            raise KubernetesLoggingError(
                "kubectl fallback requires a pod or pod label selector; set `loki.url`, `grafana.url`, or pass `--loki-url`.",
                query=raw_query,
            )
        cmd.extend(["-l", ",".join(label_parts)])

    tail_value = -1 if has_filter else limit
    cmd.append(f"--tail={tail_value}")
    if since:
        cmd.append(f"--since={since}")
    return cmd


def _kubectl_failure_error(query: str, stderr: str, returncode: int) -> KubernetesLoggingError:
    """Build KubernetesLoggingError with masked, bounded stderr in details and message."""
    err = KubernetesLoggingError(
        "kubectl logs failed",
        query=query,
        details={"stderr": stderr, "returncode": returncode},
    )
    bound_stderr = err.details.get("stderr") or f"exit code {returncode}"
    err.message = f"kubectl logs failed: {bound_stderr}"
    return err


def execute_kubectl_logql(
    query: LogQLQuery,
    namespace: str = DEFAULT_K8S_NAMESPACE,
    limit: int = DEFAULT_LOG_QUERY_LIMIT,
    since: str | None = None,
) -> LogQueryResult:
    """Query logs via kubectl across matching pods using native label selectors."""
    selectors, substring_filters = _validate_fallback_query(query.raw_query)
    ns = selectors.get("namespace", namespace)
    if not is_valid_k8s_name(ns, namespace=True):
        raise ValidationError(f"Invalid Kubernetes namespace identifier: '{ns}'")

    cmd = _build_kubectl_logs_cmd(
        ns,
        selectors,
        limit,
        since,
        has_filter=bool(substring_filters),
        raw_query=query.raw_query,
    )
    proc = run_subprocess(cmd, check=False, extra_allowed_env=CONST_K8S_IN_CLUSTER_API_SERVER_ENV)
    stderr_text = proc.stderr.strip()
    if proc.returncode != 0 or (not proc.stdout.strip() and stderr_text):
        raise _kubectl_failure_error(query.raw_query, stderr_text, proc.returncode)
    if not proc.stdout.strip():
        return LogQueryResult(
            query=query,
            entries=[],
            source="k8s_fallback",
            duration_ms=0.0,
        )

    all_entries: list[LogEntry] = []
    for line in proc.stdout.splitlines():
        stripped = line.strip()
        if not stripped or not all(pattern in stripped for pattern in substring_filters):
            continue
        all_entries.append(
            LogEntry(
                timestamp="",
                line=stripped,
                stream_labels={"namespace": ns, **selectors},
                fields={},
                trace_id=extract_trace_id(stripped),
            )
        )

    bounded_entries = all_entries[-limit:] if limit > 0 else []

    return LogQueryResult(
        query=query,
        entries=bounded_entries,
        source="k8s_fallback",
        duration_ms=0.0,
    )


def execute_loki_query(
    query: LogQLQuery,
    loki_url: str,
    limit: int = DEFAULT_LOG_QUERY_LIMIT,
    since: str = DEFAULT_LOG_QUERY_SINCE,
    *,
    start: str | None = None,
    end: str | None = None,
    headers: Mapping[str, str] | None = None,
    level: EgressLevel = EgressLevel.PRIVATE,
    timeout: float = 10.0,
) -> LogQueryResult:
    """Execute LogQL query against Loki REST API (/loki/api/v1/query_range).

    The client dials `level` (private by default) and resolves the host once, at the connect.
    httpx2 refuses a scheme other than http and https with UnsupportedProtocol before any lookup.
    """
    endpoint = f"{loki_url.strip().rstrip('/')}/loki/api/v1/query_range"
    params: dict[str, Any] = (
        {
            "query": query.raw_query,
            "limit": limit,
            "start": start,
            "end": end,
            "direction": "BACKWARD",
        }
        if start is not None and end is not None
        else {
            "query": query.raw_query,
            "limit": limit,
            "since": since,
            "direction": "BACKWARD",
        }
    )
    try:
        with http_client(level, timeout=timeout) as client:
            resp = client.get(endpoint, params=params, headers=headers)
    except (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.NetworkError) as conn_err:
        raise ConnectionError(f"Loki connection failed: {conn_err}") from conn_err

    if resp.status_code == 400:
        raise KubernetesLoggingError(
            f"Invalid LogQL query: {resp.text.strip()}",
            status_code=400,
            query=query.raw_query,
        )
    if resp.status_code != 200:
        raise KubernetesLoggingError(
            f"Loki query failed with HTTP {resp.status_code}: {resp.text.strip()}",
            status_code=resp.status_code,
            query=query.raw_query,
        )

    payload = resp.json()
    entries: list[LogEntry] = []
    data = payload.get("data", {})
    streams = data.get("result", [])

    for s in streams:
        stream_labels = s.get("stream", {})
        values = s.get("values", [])
        for val in values:
            if len(val) >= 2:
                ts, raw_line = val[0], val[1]
                trace_id = extract_trace_id(raw_line)
                fields = _extract_entry_fields(raw_line, query.format_pipeline)
                entries.append(
                    LogEntry(
                        timestamp=ts,
                        line=raw_line,
                        stream_labels=stream_labels,
                        fields=fields,
                        trace_id=trace_id,
                    )
                )

    return LogQueryResult(
        query=query,
        entries=entries[:limit],
        source="loki",
        duration_ms=0.0,
    )


def _to_ns(moment: datetime) -> int:
    """Return the nanosecond Unix epoch of `moment`, without losing the sub-second part."""
    utc = moment.astimezone(UTC)
    return int(utc.timestamp()) * 1_000_000_000 + utc.microsecond * 1000


def read_loki_window(
    query: LogQLQuery,
    loki_url: str,
    *,
    start: datetime,
    end: datetime,
    page_limit: int = CONST_LOKI_PAGE_LIMIT,
    end_inclusive: bool = False,
    headers: Mapping[str, str] | None = None,
    level: EgressLevel = EgressLevel.PRIVATE,
    timeout: float = 10.0,
) -> Iterator[LogEntry]:
    """Read every entry of `start` .. `end` from Loki in backward pages (#8977).

    Each request sends `start` and `end` as nanosecond Unix epochs, so no request resolves the
    window against the time of the run. Loki returns only the entries below `end`, so the next
    `end` of a full page is the oldest timestamp of that page plus 1 ns: the rest of a group of
    entries that share that timestamp is then read, and the entries already returned are dropped.
    The read stops at a page shorter than `page_limit`, or at a page that adds no new entry.

    `end_inclusive` sends `end` plus 1 ns, for a caller whose own filter keeps `end` inclusive.
    """
    start_ns = _to_ns(start)
    cursor_end_ns = _to_ns(end) + 1 if end_inclusive else _to_ns(end)
    seen: set[tuple[str, str]] = set()

    while cursor_end_ns >= start_ns:
        page = execute_loki_query(
            query,
            loki_url=loki_url,
            limit=page_limit,
            start=str(start_ns),
            end=str(cursor_end_ns),
            headers=headers,
            level=level,
            timeout=timeout,
        )
        if not page.entries:
            return
        added = 0
        for entry in page.entries:
            key = (entry.timestamp, entry.line)
            if key in seen:
                continue
            seen.add(key)
            added += 1
            yield entry
        if len(page.entries) < page_limit or added == 0:
            return
        cursor_end_ns = min(int(entry.timestamp) for entry in page.entries) + 1


def query_loki_metrics(
    expressions: Sequence[str],
    loki_url: str,
    *,
    at: str | None = None,
    headers: Mapping[str, str] | None = None,
    level: EgressLevel = EgressLevel.PRIVATE,
) -> list[PrometheusQueryResult]:
    """Run each LogQL metric expression as an instant query (`/loki/api/v1/query`) and return the
    vector of each, in order. The query runs at the time `at` (RFC 3339 or Unix seconds), which
    is sent as `time`, else at the current time: the project review reads a past window at its
    end (#4692).

    A metric query counts the lines in Loki, so no line limit applies. One client at `level`
    (private by default) sends all the queries, with the retry policy of a cluster service, so a
    Loki that starts again gets more attempts. A Loki that does not answer, or that refuses a
    query, raises `ServiceRequestError`, and an answer that is not JSON raises
    `KubernetesLoggingError`.
    """
    endpoint = f"{loki_url.strip().rstrip('/')}/loki/api/v1/query"
    results: list[PrometheusQueryResult] = []
    with http_client(
        level, timeout=_METRIC_QUERY_TIMEOUT_SECONDS, retries=SERVICE_READ_RETRY
    ) as client:
        for expression in expressions:
            try:
                params = {"query": expression} if at is None else {"query": expression, "time": at}
                resp = client.get(endpoint, params=params, headers=headers)
                resp.raise_for_status()
            except httpx2.HTTPError as exc:
                raise service_error("Loki", exc, setting="loki.url") from exc
            results.append(PrometheusQueryResult.from_instant_response(_json(resp, expression)))
    return results


def _json(resp: httpx2.Response, expression: str) -> Any:
    """The JSON of a Loki answer. An answer that is not JSON, such as the sign-in page of a proxy
    or a page of Grafana at `loki.url`, raises `KubernetesLoggingError`, so a caller that reads
    many queries can mark one query failed and read the others (#4692)."""
    content_type = resp.headers.get("content-type", "") or "none"
    refusal = KubernetesLoggingError(
        ERRORS.k8s.loki_not_json.format(content_type=content_type), query=expression
    )
    if "json" not in content_type:
        raise refusal
    try:
        return resp.json()
    except ValueError as exc:
        raise refusal from exc


@dataclass(frozen=True)
class LokiEndpoint:
    """Resolved Loki HTTP route: direct URL or Grafana datasource proxy (#9208)."""

    base_url: str
    headers: dict[str, str]
    level: EgressLevel


def resolve_loki_url(loki_url: str | None = None) -> str:
    """The Loki address: the option, else the `loki.url` setting; raise when neither is set."""
    if loki_url:
        return loki_url
    configured = load_settings().loki.url
    if configured:
        return configured
    raise LokiRouteNotConfiguredError(
        "Loki URL is not configured. Set `loki.url`, or pass `--loki-url`."
    )


def _grafana_loki_endpoint(settings: Settings) -> LokiEndpoint:
    """Resolve the Loki proxy route through the configured Grafana server (#9208)."""
    grafana_ep = resolve_grafana_endpoint(settings)
    try:
        with GrafanaClient(grafana_ep.base_url, grafana_ep.headers, grafana_ep.level) as grafana:
            uid = grafana.loki_datasource_uid()
    except ServiceRequestError as exc:
        raise KubernetesLoggingError(str(exc)) from exc
    return LokiEndpoint(
        base_url=datasource_proxy_url(grafana_ep.base_url, uid),
        headers=grafana_ep.headers,
        level=grafana_ep.level,
    )


def resolve_loki_endpoint(loki_url: str | None = None) -> LokiEndpoint:
    """Resolve Loki route in order: `--loki-url`, `loki.url`, then `grafana.url` proxy (#9208)."""
    try:
        url = resolve_loki_url(loki_url)
    except LokiRouteNotConfiguredError:
        settings = load_settings()
        if settings.grafana.url:
            return _grafana_loki_endpoint(settings)
        raise
    return LokiEndpoint(base_url=url, headers={}, level=EgressLevel.PRIVATE)


def plan_loki_query_target(loki_url: str | None = None, *, metrics: bool = False) -> str | None:
    """Return the planned Loki query URL without sending HTTP requests, or None for kubectl (#9208)."""
    path = "query" if metrics else "query_range"
    try:
        url = resolve_loki_url(loki_url)
    except LokiRouteNotConfiguredError:
        settings = load_settings()
        if not settings.grafana.url:
            return None
        try:
            base = service_base_url(settings.grafana.url, "grafana.url")
        except ValueError:
            return None
        return f"{datasource_proxy_base(base)}/<uid>/loki/api/v1/{path}"
    return f"{url.strip().rstrip('/')}/loki/api/v1/{path}"


def execute_logql_metrics_query(
    query: str,
    *,
    loki_url: str | None = None,
    at: str | None = None,
) -> PrometheusQueryResult:
    """Run an instant LogQL metric query against Loki; refuse kubectl fallback when unset (#5486)."""
    try:
        endpoint = resolve_loki_endpoint(loki_url)
    except LokiRouteNotConfiguredError as exc:
        raise KubernetesLoggingError(
            "The kubectl fallback cannot run a LogQL metric query. "
            "Configure `loki.url`, `grafana.url`, or pass `--loki-url`.",
            query=query,
        ) from exc
    with trace_span("k8s.logql.metrics", attributes={"query": query}):
        return query_loki_metrics(
            [query],
            endpoint.base_url,
            at=at,
            headers=endpoint.headers,
            level=endpoint.level,
        )[0]


def execute_logql_query(
    query: LogQLQuery | str,
    namespace: str | None = None,
    loki_url: str | None = None,
    limit: int = DEFAULT_LOG_QUERY_LIMIT,
    since: str = DEFAULT_LOG_QUERY_SINCE,
    dry_run: bool = False,
) -> LogQueryResult:
    """High-level query entrypoint with automatic Loki to kubectl fallback."""
    parsed = query if isinstance(query, LogQLQuery) else parse_logql_query(query)

    if namespace:
        current_ns = parsed.selectors.get("namespace")
        if current_ns and current_ns != namespace:
            raise KubernetesLoggingError(
                f"Conflicting namespace selector: query specifies '{current_ns}' but --namespace is '{namespace}'",
                query=parsed.raw_query,
            )
        if not current_ns:
            suggested_selectors = dict(parsed.selectors)
            suggested_selectors["namespace"] = namespace
            suggested = "{" + ", ".join(f'{k}="{v}"' for k, v in suggested_selectors.items()) + "}"
            raise KubernetesLoggingError(
                f"Query selector lacks namespace '{namespace}'. Use selector '{suggested}'.",
                query=parsed.raw_query,
            )

    target_ns = parsed.selectors.get("namespace", namespace or "default")

    if dry_run or is_dry_run():
        render_dry_run_result(
            command="devops k8s logs",
            action="logql_query",
            details={
                "query": parsed.raw_query,
                "namespace": target_ns,
                "limit": limit,
                "since": since,
            },
        )
        mock_entry = LogEntry(
            timestamp="2026-09-10T10:00:00Z",
            line=f"[DRY-RUN] Sample log entry matching query '{parsed.raw_query}' trace_id=4bf92f3577b34da6a3ce929d0e0e4736",
            stream_labels={"app": "demo", "namespace": target_ns},
            trace_id="4bf92f3577b34da6a3ce929d0e0e4736",
        )
        return LogQueryResult(query=parsed, entries=[mock_entry], source="dry_run")

    try:
        endpoint = resolve_loki_endpoint(loki_url)
    except LokiRouteNotConfiguredError:
        logger.info("No Loki URL configured; falling back to kubectl logs stream")
        return execute_kubectl_logql(parsed, namespace=target_ns, limit=limit, since=since)

    with trace_span("k8s.logql.query", attributes={"query": parsed.raw_query}):
        try:
            return execute_loki_query(
                parsed,
                loki_url=endpoint.base_url,
                limit=limit,
                since=since,
                headers=endpoint.headers,
                level=endpoint.level,
            )
        except (ConnectionError, httpx2.ConnectError, httpx2.TimeoutException) as exc:
            logger.info("Loki unreachable (%s); falling back to kubectl logs stream", exc)
            return execute_kubectl_logql(parsed, namespace=target_ns, limit=limit, since=since)
        except KubernetesLoggingError:
            raise
