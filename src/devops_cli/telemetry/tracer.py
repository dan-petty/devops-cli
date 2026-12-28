"""Lightweight OpenTelemetry OTLP tracing and metrics emitter for devops-cli."""

from __future__ import annotations

import atexit
import contextlib
import contextvars
import functools
import hashlib
import logging
import math
import os
import platform
import secrets
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Generator

# The base class of ContextPropagatingThreadPoolExecutor.
from concurrent.futures import Future, ThreadPoolExecutor  # noqa: TID251
from concurrent.futures import wait as wait_futures
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, TypeVar

from pydantic import BaseModel, Field

from devops_cli.config.constants import (
    CONST_OTEL_METRIC_UNIT_ONE,
    CONST_OTEL_SCOPE_NAME,
    CONST_OTEL_SERVICE_NAME,
    CONST_OTEL_SPAN_KIND_INTERNAL,
)
from devops_cli.config.defaults import (
    DEFAULT_OTEL_COUNTER_AMOUNT,
    DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS,
    DEFAULT_OTEL_ENDPOINT,
    DEFAULT_OTEL_EXPORT_QUEUE_MAX_PAYLOADS,
    DEFAULT_OTEL_METRIC_EXPORT_INTERVAL_MS,
    DEFAULT_OTEL_SHUTDOWN_TIMEOUT_MS,
    DEFAULT_OTEL_TEST_TIMEOUT,
    DEFAULT_OTEL_WARNING_INTERVAL_SECONDS,
    DEFAULT_SPAN_BUFFER_MAX_SPANS,
)
from devops_cli.exceptions.telemetry import OtlpProtocolError
from devops_cli.telemetry.exporter import (
    PROTOBUF_CONTENT_TYPE,
    OtlpExporter,
    OtlpSignal,
    RefusedExporter,
    otlp_exporter,
)
from devops_cli.telemetry.propagation import (
    TraceContext,
    confine_api_propagation,
    extract_env_context,
    extract_headers,
    extract_headers_context,
    inject_env,
    inject_headers,
    new_trace_context,
    span_context_from_trace_context,
)

if TYPE_CHECKING:
    from devops_cli.config.settings import TelemetryConfig

logger = logging.getLogger(__name__)

# The metric labels that hold the `owner/name` of a GitHub repository.
_REPOSITORY_LABELS: Final = frozenset({"repo", "repository"})

F = TypeVar("F", bound=Callable[..., Any])

_SPAN_HANDLES: contextvars.ContextVar[tuple[SpanHandle, ...]] = contextvars.ContextVar(
    "otel_span_handles", default=()
)


class ContextPropagatingThreadPoolExecutor(ThreadPoolExecutor):
    """ThreadPoolExecutor that automatically propagates ContextVar snapshots to worker threads."""

    def submit(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Future[Any]:  # type: ignore[override]
        ctx = contextvars.copy_context()
        return super().submit(ctx.run, fn, *args, **kwargs)


def bind_context(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Callable[[], Any]:
    """Bind a callable to a snapshot of the *caller's* context.

    The snapshot has to be taken here, on the thread that still holds the context. A helper
    that copied the context inside the worker would capture the worker's own empty context
    and silently propagate nothing, which is the failure it exists to prevent.

    Intended for handing work to a pool this module does not own::

        pool.submit(bind_context(do_work, arg))
    """
    ctx = contextvars.copy_context()
    return functools.partial(ctx.run, fn, *args, **kwargs)


def _generate_trace_id() -> str:
    return secrets.token_hex(16)


def _generate_span_id() -> str:
    return secrets.token_hex(8)


def _sdk_metric_attributes(
    attributes: dict[str, Any] | None,
) -> dict[str, str | bool | int | float]:
    """Normalize metric attributes to scalar values accepted by the OTel SDK.

    GitHub ignores the case of a repository name, so its label is the casefolded name (ADR 0022).
    Each metric of a command comes here, and thus a sender can give the spelling of the setting."""
    if not attributes:
        return {}
    labels = {
        str(k): v if isinstance(v, (str, bool, int, float)) else str(v)
        for k, v in attributes.items()
        if v is not None
    }
    for name in _REPOSITORY_LABELS & labels.keys():
        labels[name] = str(labels[name]).casefold()
    return labels


def _sdk_attr_value(val: Any) -> Any:
    """Convert an arbitrary attribute value to a type accepted by the OTel SDK."""
    if isinstance(val, (bool, int, float, str)):
        return val
    if isinstance(val, (list, tuple)):
        if not val:
            return []
        if all(isinstance(item, (bool, int, float, str)) for item in val):
            return list(val)
        return [str(item) for item in val]
    return str(val)


def _sdk_attributes(attributes: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize a mapping of attributes to OTel SDK compatible values."""
    if not attributes:
        return {}
    return {str(k): _sdk_attr_value(v) for k, v in attributes.items() if v is not None}


_METRIC_RESOURCE_KEYS = frozenset(
    {"service.name", "service.namespace", "service.instance.id", "os.type"}
)
"""The resource attributes that the metric Resource holds, beside the `telemetry.sdk.*` keys."""


class SpanWaterfallNode(BaseModel):
    """Hierarchical node representing a completed OpenTelemetry span for visual profiling."""

    span_id: str
    trace_id: str
    name: str
    parent_id: str | None = None
    start_time_ns: int
    end_time_ns: int
    duration_ms: float
    status_code: str
    status_message: str = ""
    attributes: dict[str, Any] = Field(default_factory=dict)
    depth: int = 0
    relative_offset_pct: float = 0.0
    relative_duration_pct: float = 0.0
    children: list[SpanWaterfallNode] = Field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize waterfall node into dictionary structure."""
        return {
            "span_id": self.span_id,
            "trace_id": self.trace_id,
            "name": self.name,
            "parent_id": self.parent_id,
            "duration_ms": round(self.duration_ms, 2),
            "status_code": self.status_code,
            "status_message": self.status_message,
            "depth": self.depth,
            "relative_offset_pct": round(self.relative_offset_pct, 2),
            "relative_duration_pct": round(self.relative_duration_pct, 2),
            "attributes": self.attributes,
            "children": [c.to_dict() for c in self.children],
        }


_SPANS_BUFFER_LOCK = threading.Lock()
_MAX_SPANS_BUFFER_SIZE = DEFAULT_SPAN_BUFFER_MAX_SPANS
# A deque evicts in constant time. The list this replaced used pop(0), which shifts every
# retained span on each append once the buffer is full, so the cost of recording a span
# grew with the retention limit exactly when spans were arriving fastest.
_COMPLETED_SPANS_BUFFER: deque[dict[str, Any]] = deque(maxlen=_MAX_SPANS_BUFFER_SIZE)


def record_completed_span(span_data: dict[str, Any]) -> None:
    """Store a completed span in the bounded, thread-safe in-memory ring buffer."""
    with _SPANS_BUFFER_LOCK:
        _COMPLETED_SPANS_BUFFER.append(dict(span_data))


def get_recent_spans() -> list[dict[str, Any]]:
    """Retrieve copy of all buffered completed spans."""
    with _SPANS_BUFFER_LOCK:
        return [dict(s) for s in _COMPLETED_SPANS_BUFFER]


def clear_span_buffer() -> None:
    """Clear in-memory span buffer (used in tests and profiling)."""
    with _SPANS_BUFFER_LOCK:
        _COMPLETED_SPANS_BUFFER.clear()


def get_trace_spans(trace_id: str | None = None) -> list[dict[str, Any]]:
    """Retrieve spans for a specific trace_id, or the latest recorded trace if None."""
    with _SPANS_BUFFER_LOCK:
        if not _COMPLETED_SPANS_BUFFER:
            return []
        if trace_id is None:
            target_trace_id = _COMPLETED_SPANS_BUFFER[-1].get("traceId")
        else:
            target_trace_id = trace_id
        return [s for s in _COMPLETED_SPANS_BUFFER if s.get("traceId") == target_trace_id]


def _decode_any_value(val: Any) -> Any:
    """Extract Python scalar or sequence from an OpenTelemetry AnyValue dict."""
    if not isinstance(val, dict) or not val:
        return val
    kind, inner = next(iter(val.items()))
    if kind.startswith("int"):
        try:
            return int(inner)
        except ValueError:
            return inner
    if kind.startswith("double"):
        return float(inner)
    if kind.startswith("array"):
        return [_decode_any_value(v) for v in inner.get("values", [])]
    if kind.startswith("kvlist"):
        return {
            item["key"]: _decode_any_value(item["value"])
            for item in inner.get("values", [])
            if "key" in item and "value" in item
        }
    return inner


def _extract_span_attributes(raw_attrs: Any) -> dict[str, Any]:
    """Extract attributes dictionary from dict or OTLP key-value list."""
    if isinstance(raw_attrs, dict):
        return dict(raw_attrs)
    if not isinstance(raw_attrs, list):
        return {}
    attrs: dict[str, Any] = {}
    for attr in raw_attrs:
        if not isinstance(attr, dict):
            continue
        k = attr.get("key")
        v = attr.get("value")
        if k and v:
            attrs[k] = _decode_any_value(v)
    return attrs


def _build_waterfall_node(s: dict[str, Any]) -> SpanWaterfallNode:
    """Construct a SpanWaterfallNode from a raw span dictionary."""
    span_id = str(s.get("spanId", ""))
    trace_id = str(s.get("traceId", ""))
    name = str(s.get("name", "unknown"))
    parent_id = s.get("parentSpanId")
    start_ns = int(s.get("startTimeUnixNano", 0))
    end_ns = int(s.get("endTimeUnixNano", start_ns))
    dur_ms = max(0.0, (end_ns - start_ns) / 1e6)
    status_info = s.get("status", {})
    status_code = status_info.get("code", "STATUS_CODE_OK")
    status_msg = status_info.get("message", "")
    attrs = _extract_span_attributes(s.get("attributes", []))

    return SpanWaterfallNode(
        span_id=span_id,
        trace_id=trace_id,
        name=name,
        parent_id=str(parent_id) if parent_id else None,
        start_time_ns=start_ns,
        end_time_ns=end_ns,
        duration_ms=dur_ms,
        status_code=status_code,
        status_message=status_msg,
        attributes=attrs,
    )


def _compute_relative_waterfall_offsets(nodes: dict[str, SpanWaterfallNode]) -> None:
    """Calculate relative offset and duration percentages across all nodes."""
    min_start_ns = min(n.start_time_ns for n in nodes.values())
    max_end_ns = max(n.end_time_ns for n in nodes.values())
    total_span_ns = max(1, max_end_ns - min_start_ns)

    for n in nodes.values():
        offset_ns = max(0, n.start_time_ns - min_start_ns)
        dur_ns = max(0, n.end_time_ns - n.start_time_ns)
        n.relative_offset_pct = (offset_ns / total_span_ns) * 100.0
        n.relative_duration_pct = max(1.0, (dur_ns / total_span_ns) * 100.0)


def _assign_waterfall_depth(node: SpanWaterfallNode, current_depth: int) -> None:
    """Recursively assign depth levels to waterfall nodes."""
    node.depth = current_depth
    node.children.sort(key=lambda x: x.start_time_ns)
    for child in node.children:
        _assign_waterfall_depth(child, current_depth + 1)


def _link_waterfall_hierarchy(
    nodes: dict[str, SpanWaterfallNode],
) -> list[SpanWaterfallNode]:
    """Assemble flat nodes into parent-child tree hierarchy and order by start time."""
    roots: list[SpanWaterfallNode] = []
    for n in nodes.values():
        if n.parent_id and n.parent_id in nodes and n.parent_id != n.span_id:
            nodes[n.parent_id].children.append(n)
        else:
            roots.append(n)

    roots.sort(key=lambda x: x.start_time_ns)
    for root in roots:
        _assign_waterfall_depth(root, 0)
    return roots


def build_span_waterfall_tree(spans: list[dict[str, Any]]) -> list[SpanWaterfallNode]:
    """Convert raw span dicts into a structured hierarchy with relative waterfall offsets and percentage durations."""
    if not spans:
        return []

    nodes: dict[str, SpanWaterfallNode] = {
        str(s.get("spanId", "")): _build_waterfall_node(s) for s in spans
    }
    _compute_relative_waterfall_offsets(nodes)
    return _link_waterfall_hierarchy(nodes)


class SpanHandle(str):
    """Handle yielded by trace_span wrapping an SDK span while behaving as a span_id string."""

    _attributes: dict[str, Any]
    _events: list[dict[str, Any]]
    _links: list[dict[str, Any]]
    _sdk_span: Any
    _status_set: bool
    _ended: bool

    def __new__(
        cls,
        span_id: str,
        attributes: dict[str, Any] | None = None,
        events: list[dict[str, Any]] | None = None,
        links: list[dict[str, Any]] | None = None,
        sdk_span: Any = None,
    ) -> SpanHandle:
        obj = str.__new__(cls, span_id)
        obj._attributes = attributes if attributes is not None else {}
        obj._events = events if events is not None else []
        obj._links = links if links is not None else []
        obj._sdk_span = sdk_span
        obj._status_set = False
        obj._ended = False
        return obj

    def end(self) -> None:
        """End the wrapped span once, so a second caller adds nothing (#9219)."""
        if self._ended:
            return
        self._ended = True
        if self._sdk_span is not None and self._sdk_span.is_recording():
            self._sdk_span.end()

    def set_status(self, code: str, message: str = "") -> None:
        """Set span status code and description."""
        normalized_code = code.upper()
        self._status_set = True
        self._attributes["otel.status_code"] = normalized_code
        if normalized_code == "ERROR":
            self._attributes["error"] = True
            if message:
                self._attributes["otel.status_description"] = message
        if self._sdk_span is not None and self._sdk_span.is_recording():
            from opentelemetry.trace import Status, StatusCode

            sdk_code = StatusCode.ERROR if normalized_code == "ERROR" else StatusCode.OK
            self._sdk_span.set_status(Status(sdk_code, message))

    def set_attribute(self, key: str, value: Any) -> None:
        """Set or update a single attribute on the active span."""
        self._attributes[key] = value
        if self._sdk_span is not None and self._sdk_span.is_recording() and value is not None:
            self._sdk_span.set_attribute(key, _sdk_attr_value(value))

    def set_attributes(self, mapping: dict[str, Any]) -> None:
        """Set or update multiple attributes on the active span."""
        self._attributes.update(mapping)
        if self._sdk_span is not None and self._sdk_span.is_recording():
            self._sdk_span.set_attributes(_sdk_attributes(mapping))

    def add_event(
        self,
        name: str,
        attributes: dict[str, Any] | None = None,
        timestamp_ns: int | None = None,
    ) -> None:
        """Add a timestamped event / log annotation to the active span."""
        t_nano = timestamp_ns if timestamp_ns is not None else time.time_ns()
        self._events.append(
            {
                "timeUnixNano": str(t_nano),
                "name": name,
                "attributes": dict(attributes or {}),
            }
        )
        if self._sdk_span is not None and self._sdk_span.is_recording():
            self._sdk_span.add_event(name, attributes=_sdk_attributes(attributes), timestamp=t_nano)

    def add_link(
        self,
        trace_id: str,
        span_id: str,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        """Add a causal span link to correlate with external or asynchronous trace contexts."""
        self._links.append(
            {
                "traceId": trace_id,
                "spanId": span_id,
                "attributes": dict(attributes or {}),
            }
        )
        if self._sdk_span is not None and self._sdk_span.is_recording():
            from opentelemetry.trace import SpanContext, TraceFlags

            link_ctx = SpanContext(
                trace_id=int(trace_id, 16),
                span_id=int(span_id, 16),
                is_remote=True,
                trace_flags=TraceFlags(TraceFlags.SAMPLED),
            )
            if link_ctx.is_valid:
                self._sdk_span.add_link(link_ctx, attributes=_sdk_attributes(attributes))

    def record_exception(
        self, exc: BaseException, attributes: dict[str, Any] | None = None
    ) -> None:
        """Record structured exception details and event to the active span."""
        import traceback

        from devops_cli.security.sanitizer import mask_secrets

        exc_type = type(exc).__name__
        exc_msg = mask_secrets(str(exc))
        raw_stack = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        exc_stack = mask_secrets(raw_stack)
        self.set_attribute("error", True)
        self.set_attribute("otel.status_code", "ERROR")
        self.set_attribute("exception.type", exc_type)
        self.set_attribute("exception.message", exc_msg)
        self.set_attribute("exception.stacktrace", exc_stack)
        self.set_status("ERROR", exc_msg)
        event_attrs: dict[str, Any] = {
            "exception.type": exc_type,
            "exception.message": exc_msg,
            "exception.stacktrace": exc_stack,
        }
        if attributes:
            sanitized_attrs = {
                k: mask_secrets(v) if isinstance(v, str) else v for k, v in attributes.items()
            }
            event_attrs.update(sanitized_attrs)
        self.add_event("exception", event_attrs)


def _read_packed_refs(git_dir: Path, ref: str) -> str | None:
    """Read commit SHA for a ref from packed-refs file if present."""
    packed_file = git_dir / "packed-refs"
    if not packed_file.is_file():
        return None
    try:
        content = packed_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in content.splitlines():
        line = line.strip()
        if line.endswith(ref) and len(line) >= 40:
            candidate = line.split()[0]
            if len(candidate) == 40:
                return candidate
    return None


def _read_ref_file(git_dir: Path, ref: str) -> str | None:
    """Read commit SHA from individual loose ref file if present."""
    ref_file = git_dir / ref
    if not ref_file.is_file():
        return None
    try:
        val = ref_file.read_text(encoding="utf-8", errors="replace").strip()
        return val if len(val) == 40 else None
    except OSError:
        return None


def _read_git_head_ref(git_dir: Path) -> tuple[str | None, str | None]:
    """Read branch name and commit SHA from git directory HEAD."""
    head_file = git_dir / "HEAD"
    if not head_file.is_file():
        return None, None
    try:
        content = head_file.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None, None
    if not content:
        return None, None
    if not content.startswith("ref:"):
        sha = content if len(content) == 40 else None
        return None, sha

    ref = content.removeprefix("ref:").strip()
    branch = ref.removeprefix("refs/heads/").strip() if ref.startswith("refs/heads/") else ref
    sha = _read_ref_file(git_dir, ref) or _read_packed_refs(git_dir, ref)
    return branch, sha


def _resolve_git_dir_from_file(marker: Path) -> Path | None:
    """Resolve target git directory from a .git file (e.g. worktree or submodule pointer)."""
    try:
        text = marker.read_text(encoding="utf-8", errors="replace").strip()
        if text.startswith("gitdir:"):
            target_str = text.removeprefix("gitdir:").strip()
            if not target_str:
                return None
            target = (marker.parent / target_str).resolve()
            return target if target.is_dir() else None
    except OSError, RuntimeError:
        pass
    return None


def resolve_git_dir(start_dir: Path | None = None) -> Path | None:
    """Traverse upwards from start_dir to locate active .git directory or worktree."""
    try:
        current = (start_dir or Path.cwd()).resolve()
    except OSError:
        return None
    for candidate in [current, *current.parents]:
        marker = candidate / ".git"
        if marker.is_dir():
            return marker
        if marker.is_file():
            resolved = _resolve_git_dir_from_file(marker)
            if resolved:
                return resolved
    return None


_resolve_git_dir = resolve_git_dir


@functools.lru_cache(maxsize=1)
def _detect_vcs_metadata() -> dict[str, str]:
    """Detect current Git branch and revision ID via zero-subprocess inspection."""
    meta: dict[str, str] = {}
    git_dir = _resolve_git_dir()
    if git_dir is not None:
        branch, sha = _read_git_head_ref(git_dir)
        if branch:
            meta["vcs.ref.name"] = branch
        if sha:
            meta["vcs.revision_id"] = sha
    return meta


@functools.lru_cache(maxsize=1)
def _detect_k8s_context() -> tuple[str | None, str | None]:
    """Detect active Kubernetes context and namespace from environment or settings."""
    ctx = os.getenv("K8S_CONTEXT") or os.getenv("KUBECONFIG_CONTEXT")
    ns = os.getenv("K8S_NAMESPACE") or os.getenv("POD_NAMESPACE")
    if ctx and ns:
        return ctx, ns
    try:
        from devops_cli.config.settings import load_settings

        k8s_cfg = getattr(load_settings(), "k8s", None)
        if k8s_cfg and not ctx:
            ctx = getattr(k8s_cfg, "context", None)
    except Exception:  # noqa: BLE001, S110
        pass
    return ctx, ns


def _is_telemetry_internal_frame(frame: Any) -> bool:
    """Check if stack frame belongs to telemetry internals, logging, or contextlib."""
    code = getattr(frame, "f_code", None)
    if not code:
        return True
    filename = getattr(code, "co_filename", "")
    return (
        "telemetry/tracer.py" in filename
        or "contextlib.py" in filename
        or "logging/__init__.py" in filename
    )


def _normalize_code_filepath(filepath: str) -> str:
    """Convert absolute workspace paths to relative paths for clean telemetry tags."""
    try:
        p = Path(filepath).resolve()
        cwd = Path.cwd().resolve()
        if p.is_relative_to(cwd):
            return str(p.relative_to(cwd))
        return str(p)
    except Exception:  # noqa: BLE001
        return filepath


def _detect_caller_code_attributes(depth_offset: int = 1) -> dict[str, Any]:
    """Inspect stack frame to extract caller source file, function name, and line number."""
    attrs: dict[str, Any] = {}
    try:
        frame: Any = sys._getframe(depth_offset)
        while frame is not None and _is_telemetry_internal_frame(frame):
            frame = frame.f_back
        if frame is not None:
            code = getattr(frame, "f_code", None)
            if code is not None:
                filepath = getattr(code, "co_filename", "")
                func_name = getattr(code, "co_name", "")
                lineno = getattr(frame, "f_lineno", 0)
                if filepath:
                    attrs["code.filepath"] = _normalize_code_filepath(filepath)
                if func_name:
                    attrs["code.function"] = func_name
                if lineno:
                    attrs["code.lineno"] = lineno
    except Exception:  # noqa: BLE001, S110
        pass
    return attrs


def _enrich_span_attributes(
    attrs: dict[str, Any], *, name: str | None = None, depth_offset: int = 2
) -> None:
    """Enrich span attributes with the caller location, the thread and the namespace of the pod.

    A value that is the same for each span of the process, such as `process.pid`, the `vcs.*`
    keys and `k8s.cluster.name`, is on the Resource only (#9266). The namespace stays on the
    span: the log records share the Resource, and a new Resource key can change the labels of
    their log streams.
    """
    caller_attrs = _detect_caller_code_attributes(depth_offset=depth_offset)
    for k, v in caller_attrs.items():
        attrs.setdefault(k, v)

    cur_thread = threading.current_thread()
    attrs.setdefault("thread.name", cur_thread.name)
    if cur_thread.ident:
        attrs.setdefault("thread.id", cur_thread.ident)

    _, k8s_ns = _detect_k8s_context()
    if k8s_ns:
        attrs.setdefault("k8s.namespace.name", k8s_ns)


# Each legacy name and its OpenTelemetry semantic convention name. A span holds the value under
# the second name only (#9266). `cli.command` has no alias. The semantic conventions give
# `process.command_line` to the full command line, and a command span holds only the name of the
# command (#2059).
_ATTRIBUTE_NORMALIZATION: dict[str, str] = {
    "cli.function": "code.function",
    "cli.error": "error.message",
    "file_path": "code.filepath",
    "file.path": "code.filepath",
    "subprocess.bin": "process.executable.name",
    "subprocess.args_count": "process.args_count",
    "subprocess.cwd": "process.working_directory",
    "subprocess.exit_code": "process.exit.code",
    "http.method": "http.request.method",
    "http.status_code": "http.response.status_code",
    "http.url": "url.full",
    "http.route": "url.path",
    "git.branch": "vcs.ref.name",
    "git.commit": "vcs.revision_id",
    "vcs.branch": "vcs.ref.name",
    "vcs.commit": "vcs.revision_id",
    "git.operation": "vcs.operation",
    "k8s.context": "k8s.cluster.name",
    "k8s.namespace": "k8s.namespace.name",
    "k8s.pod": "k8s.pod.name",
    "k8s.deployment": "k8s.deployment.name",
    "argo.app": "argo.application.name",
}


def _normalize_and_deduplicate_attributes(attrs: dict[str, Any]) -> None:
    """Move each legacy attribute name to its semantic convention name. A value that the caller
    gave under the semantic convention name stays, and the legacy name goes (#9266)."""
    for legacy_k, otel_k in _ATTRIBUTE_NORMALIZATION.items():
        if legacy_k in attrs:
            attrs.setdefault(otel_k, attrs.pop(legacy_k))


def _active_span_ids() -> tuple[str | None, str | None]:
    """The trace id and span id of the span open in this context, an own span or a library span.

    The OpenTelemetry API context is the one context of the process. An own span puts its ids
    there as a non-recording span, and a library span, such as a pydantic-ai model or tool span,
    is there while it is open. So each kind of span finds the other as its parent.
    """
    from opentelemetry import trace

    context = trace.get_current_span().get_span_context()
    if not context.is_valid:
        return None, None
    return format(context.trace_id, "032x"), format(context.span_id, "016x")


def _sdk_span_kind(kind: str) -> Any:
    from opentelemetry.trace import SpanKind

    mapping = {
        "internal": SpanKind.INTERNAL,
        "server": SpanKind.SERVER,
        "client": SpanKind.CLIENT,
        "producer": SpanKind.PRODUCER,
        "consumer": SpanKind.CONSUMER,
    }
    return mapping.get(kind.lower(), SpanKind.INTERNAL)


def _snake_to_camel(name: str) -> str:
    head, *tail = name.split("_")
    return head + "".join(part.title() for part in tail)


def _pb_any_value(val: Any) -> dict[str, Any]:
    oneof = val.WhichOneof("value")
    if oneof is None:
        return {}
    camel = _snake_to_camel(oneof)
    raw = getattr(val, oneof)
    if oneof == "int_value":
        return {camel: str(raw)}
    if oneof == "array_value":
        return {camel: {"values": [_pb_any_value(v) for v in raw.values]}}
    if oneof == "kvlist_value":
        return {
            camel: {
                "values": [
                    {"key": item.key, "value": _pb_any_value(item.value)} for item in raw.values
                ]
            }
        }
    return {camel: raw}


def _readable_span_to_dict(span: Any) -> dict[str, Any]:
    """Convert an SDK ReadableSpan via `encode_spans` into a buffer entry for `get_recent_spans`."""
    from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans

    req = encode_spans([span])
    span_pb = req.resource_spans[0].scope_spans[0].spans[0]
    status_name = getattr(getattr(span.status, "status_code", None), "name", "OK")
    status: dict[str, str] = {"code": f"STATUS_CODE_{status_name}"}
    if getattr(span.status, "description", ""):
        status["message"] = span.status.description
    kind_name = getattr(span.kind, "name", "INTERNAL")
    record: dict[str, Any] = {
        "traceId": span_pb.trace_id.hex(),
        "spanId": span_pb.span_id.hex(),
        "name": span_pb.name,
        "kind": f"SPAN_KIND_{kind_name}",
        "startTimeUnixNano": str(span_pb.start_time_unix_nano),
        "endTimeUnixNano": str(span_pb.end_time_unix_nano),
        "attributes": [
            {"key": kv.key, "value": _pb_any_value(kv.value)} for kv in span_pb.attributes
        ],
        "status": status,
    }
    if span_pb.parent_span_id:
        record["parentSpanId"] = span_pb.parent_span_id.hex()
    return record


def _flush_library_spans(timeout: float) -> None:
    """Export the library spans that wait in their batch, when this process has library spans.

    The library span module imports the OpenTelemetry SDK, which a command that makes no
    library span does not load (#858), so this reads it only when the process loaded it.
    """
    library_spans = sys.modules.get("devops_cli.telemetry.library_spans")
    if library_spans is not None:
        library_spans.flush_library_spans(timeout)


def _metric_export_interval_seconds() -> float:
    """The seconds between two metric exports of a process that runs on: OpenTelemetry's
    `OTEL_METRIC_EXPORT_INTERVAL` in milliseconds, or the SDK's default of 60000 for a value that
    is not a number of milliseconds above zero."""
    from devops_cli.config.env import ENV_OTEL_METRIC_EXPORT_INTERVAL

    raw = os.getenv(ENV_OTEL_METRIC_EXPORT_INTERVAL)
    if raw is None:
        return DEFAULT_OTEL_METRIC_EXPORT_INTERVAL_MS / 1000
    try:
        millis = float(raw)
    except ValueError:
        millis = math.nan
    if not 0 < millis < math.inf:
        logger.warning(
            "%s=%r is not a number of milliseconds above zero, so the metrics go out every %.0f ms",
            ENV_OTEL_METRIC_EXPORT_INTERVAL,
            raw,
            DEFAULT_OTEL_METRIC_EXPORT_INTERVAL_MS,
        )
        millis = DEFAULT_OTEL_METRIC_EXPORT_INTERVAL_MS
    return millis / 1000


def _make_recent_spans_processor() -> Any:
    """Build a synchronous processor that copies finished spans into the in-memory buffer."""
    from opentelemetry.sdk.trace import SpanProcessor

    class _RecentSpansProcessor(SpanProcessor):
        def on_end(self, span: Any) -> None:
            record_completed_span(_readable_span_to_dict(span))

    return _RecentSpansProcessor()


def _make_dry_run_gated_processor(inner: Any) -> Any:
    """Wrap `inner` so spans finished during dry-run invocations are never buffered for export."""
    from opentelemetry.sdk.trace import SpanProcessor

    from devops_cli.dry_run.state import in_dry_run_invocation

    class _DryRunGatedProcessor(SpanProcessor):
        def __init__(self, target: Any) -> None:
            self._inner = target

        def on_start(self, span: Any, parent_context: Any = None) -> None:
            self._inner.on_start(span, parent_context)

        def on_end(self, span: Any) -> None:
            if in_dry_run_invocation():
                return
            self._inner.on_end(span)

        def shutdown(self) -> None:
            self._inner.shutdown()

        def force_flush(self, timeout_millis: int = 30000) -> bool:
            return bool(self._inner.force_flush(timeout_millis))

    return _DryRunGatedProcessor(inner)


def _make_client_span_exporter(client: OTelTelemetryClient) -> Any:
    """Build an SDK `SpanExporter` that encodes batches as protobuf and sends via `client`."""
    from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
    from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

    from devops_cli.dry_run.state import in_dry_run_invocation

    class _ClientSpanExporter(SpanExporter):
        def export(self, spans: Any) -> SpanExportResult:
            if not spans or not client.enabled or in_dry_run_invocation():
                return SpanExportResult.SUCCESS
            body = encode_spans(spans).SerializeToString()
            if client.export_encoded(OtlpSignal.TRACES, body, PROTOBUF_CONTENT_TYPE):
                return SpanExportResult.SUCCESS
            return SpanExportResult.FAILURE

        def shutdown(self) -> None:
            return None

        def force_flush(self, timeout_millis: int = 30000) -> bool:
            return True

    return _ClientSpanExporter()


def _make_span_processors(client: OTelTelemetryClient) -> tuple[Any, Any]:
    """Build synchronous recent-span capture and gated batch OTLP trace processors."""
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    return _make_recent_spans_processor(), _make_dry_run_gated_processor(
        BatchSpanProcessor(_make_client_span_exporter(client))
    )


class OTelTelemetryClient:
    """Builds OpenTelemetry traces, metrics and logs, and hands them to an OTLP exporter."""

    def __init__(
        self,
        endpoint: str = DEFAULT_OTEL_ENDPOINT,
        *,
        protocol: str | None = None,
        service_name: str = CONST_OTEL_SERVICE_NAME,
        service_version: str | None = None,
        enabled: bool = True,
        capture_command_args: bool = False,
        capture_llm_content: bool = False,
        exporter: OtlpExporter | None = None,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        # The exporter sends what this client builds. `otlp_exporter` refuses a gRPC protocol
        # or endpoint with an `OtlpProtocolError` that names the setting.
        self._exporter: OtlpExporter = (
            exporter if exporter is not None else otlp_exporter(self.endpoint, protocol)
        )
        self.service_name = service_name
        self.service_version = service_version or self._detect_version()
        self.host_name = platform.node() or "localhost"
        self.os_type = platform.system().lower() or "linux"
        self.enabled = enabled
        # Whether a subprocess span records the arguments of its program (`process.command_args`,
        # Opt-In in the semantic conventions): `telemetry.capture_command_args` (#2025).
        self.capture_command_args = capture_command_args
        # Whether an AI inference span records prompt and response preview text:
        # `telemetry.capture_llm_content` (#606).
        self.capture_llm_content = capture_llm_content
        self._executor: ContextPropagatingThreadPoolExecutor | None = None
        self._client_lock = threading.Lock()
        # One flush at a time: the collector drops a delta that is not later than the last one
        # it added to the series, so a flush collects only once the export before it is done.
        self._flush_lock = threading.Lock()
        # Whether `shutdown` closed the client. A closed client sends nothing, also from a thread
        # that outlives the command or the test that owned it (#8495).
        self._closed = False
        # Exports still in flight, drained at shutdown; and how exports have fared, so a
        # collector that never answers is reported rather than silently dropping everything.
        self._pending: set[Future[None]] = set()
        self.export_failures = 0
        self.export_successes = 0
        # Payloads that wait for an export thread, or run in one, are capped: a collector that
        # does not answer must not grow the queue without end (#4116). A payload without a free
        # slot is dropped and counted here.
        self._export_slots = threading.BoundedSemaphore(DEFAULT_OTEL_EXPORT_QUEUE_MAX_PAYLOADS)
        self.export_dropped = 0
        self.last_export_error = ""
        # A process that runs on, such as the one command of a Job pod, exports its metrics every
        # `metric_export_interval` seconds from the first metric on, and not only when it ends
        # (#5916). A shorter command exports only at its flush, as before.
        self.metric_export_interval = _metric_export_interval_seconds()
        self._periodic_export: threading.Thread | None = None
        self._periodic_export_stop = threading.Event()
        # One lock guards the start, the store and the stop of the export thread, so `shutdown`
        # never joins a thread that has not started, and leaves none running (#12025).
        self._periodic_export_lock = threading.Lock()
        # Whether `_stop_periodic_export` stopped the periodic export: a start that comes after it
        # starts no thread, also in the window before `_closed` is true (#12025).
        self._periodic_export_closed = False

        # Pre-computed base resource attributes (without starting a subprocess).
        vcs_meta = _detect_vcs_metadata()
        vcs_res_attrs = {
            k: v for k, v in vcs_meta.items() if k in ("vcs.revision_id", "vcs.ref.name")
        }
        self._base_resource_attrs: dict[str, Any] = {
            "service.name": self.service_name,
            "service.version": self.service_version,
            "host.name": self.host_name,
            "host.arch": platform.machine(),
            "os.type": self.os_type,
            # platform.platform() runs `uname -p` for the processor name; system and release
            # come from os.uname() and start no process.
            "os.description": f"{platform.system()} {platform.release()}",
            "process.pid": str(os.getpid()),
            "process.executable.name": Path(sys.executable).name,
            "process.runtime.name": "cpython",
            "process.runtime.version": platform.python_version(),
            **vcs_res_attrs,
        }
        # The context can come from the settings: a client that is off names no cluster.
        k8s_ctx = _detect_k8s_context()[0] if enabled else None
        if k8s_ctx:
            self._base_resource_attrs["k8s.cluster.name"] = k8s_ctx
        # The resource holds no `process.command_line` and no `process.command_args`. They are
        # Opt-In in the OpenTelemetry semantic conventions, which say not to collect them by
        # default unless sanitization excludes sensitive data. A secret pattern does not: it
        # misses a credential given to `devops config set` (#1996).
        self._tracer_provider: Any = None
        self._logger_provider: Any = None
        self._meter_provider: Any = None
        self._metric_reader: Any = None
        self._meter: Any = None
        self._sdk_instruments: dict[tuple[str, str, str], Any] = {}

    @property
    def exporter(self) -> OtlpExporter:
        """The exporter that sends what this client builds to the collector."""
        return self._exporter

    @staticmethod
    def _detect_version() -> str:
        try:
            from devops_cli import __version__

            return __version__
        except Exception:  # noqa: BLE001
            return "0.0.0"

    def _build_span_resource(self) -> Any:
        """Build the SDK `Resource` merging `OTEL_SERVICE_NAME` and `OTEL_RESOURCE_ATTRIBUTES`."""
        from opentelemetry.sdk.resources import OTELResourceDetector, Resource

        sdk_attrs = {
            k: v
            for k, v in Resource.create({}).attributes.items()
            if k.startswith("telemetry.sdk.")
        }
        return Resource({**self._base_resource_attrs, **sdk_attrs}).merge(
            OTELResourceDetector().detect()
        )

    def resource_attributes(self) -> dict[str, str]:
        """The resource attributes of the own spans, as plain values."""
        return {str(k): str(v) for k, v in self._build_span_resource().attributes.items()}

    def _create_tracer_provider(self) -> Any:
        """Construct the shared OTel SDK `TracerProvider` and batch processors."""
        from opentelemetry.sdk.trace import TracerProvider

        confine_api_propagation()
        # No explicit sampler is passed so the SDK reads OTEL_TRACES_SAMPLER and OTEL_SDK_DISABLED.
        provider = TracerProvider(
            resource=self._build_span_resource(),
            shutdown_on_exit=False,
        )
        for processor in _make_span_processors(self):
            provider.add_span_processor(processor)
        return provider

    def ensure_tracer_provider(self) -> Any:
        """Lazily initialize the shared OTel SDK `TracerProvider` with a `BatchSpanProcessor`."""
        with self._client_lock:
            if self._tracer_provider is None:
                self._tracer_provider = self._create_tracer_provider()
            return self._tracer_provider

    def _ensure_logger_provider(self) -> Any:
        """Lazily initialize the OTel SDK `LoggerProvider` with a `BatchLogRecordProcessor`."""
        with self._client_lock:
            if self._logger_provider is None:
                from opentelemetry.exporter.otlp.proto.common._log_encoder import encode_logs
                from opentelemetry.sdk._logs import LoggerProvider
                from opentelemetry.sdk._logs.export import (
                    BatchLogRecordProcessor,
                    LogRecordExporter,
                    LogRecordExportResult,
                )

                from devops_cli.dry_run.state import in_dry_run_invocation

                client = self

                class _ClientLogExporter(LogRecordExporter):
                    def export(self, batch: Any) -> LogRecordExportResult:
                        if not batch or not client.enabled or in_dry_run_invocation():
                            return LogRecordExportResult.SUCCESS
                        body = encode_logs(batch).SerializeToString()
                        if client.export_encoded(OtlpSignal.LOGS, body, PROTOBUF_CONTENT_TYPE):
                            return LogRecordExportResult.SUCCESS
                        return LogRecordExportResult.FAILURE

                    def shutdown(self) -> None:
                        return None

                    def force_flush(self, timeout_millis: int = 30000) -> bool:
                        return True

                provider = LoggerProvider(
                    resource=self._build_span_resource(),
                    shutdown_on_exit=False,
                )
                provider.add_log_record_processor(BatchLogRecordProcessor(_ClientLogExporter()))
                self._logger_provider = provider
            return self._logger_provider

    @property
    def current_trace_id(self) -> str | None:
        return _active_span_ids()[0]

    @property
    def current_span_id(self) -> str | None:
        return _active_span_ids()[1]

    def current_trace_context(self) -> TraceContext:
        """Return the active trace context, starting a new one if no span is open."""
        trace_id, span_id = _active_span_ids()
        if trace_id and span_id:
            return TraceContext(trace_id=trace_id, span_id=span_id)
        return new_trace_context()

    def inject_trace_context(self, headers: dict[str, str] | None = None) -> dict[str, str]:
        """Return a copy of `headers` carrying the active context as a `traceparent`.

        This is the HTTP carrier and does not mutate its argument. Use
        :meth:`inject_trace_env` for a child process environment.
        """
        out = dict(headers or {})
        if not self.enabled:
            return out
        return inject_headers(self.current_trace_context(), out)

    def inject_trace_env(self, env: dict[str, str]) -> dict[str, str]:
        """Write the active context into a child process environment, in place.

        Mutating is the point: the caller already holds the environment it is about to hand
        to the child, and the previous header-shaped injector returned a copy whose result
        was discarded at both call sites, so no child process ever received a parent span.
        """
        if not self.enabled:
            return env
        return inject_env(self.current_trace_context(), env)

    def extract_trace_context(self, headers: dict[str, str]) -> tuple[str | None, str | None]:
        """Extract trace id and parent span id from an incoming `traceparent`."""
        context = extract_headers(headers)
        if context is None:
            return None, None
        return context.trace_id, context.span_id

    def _ensure_meter(self) -> Any:
        """Lazily initialize the OTel SDK MeterProvider with DELTA temporality and exponential histograms."""
        with self._client_lock:
            if self._meter is None:
                from opentelemetry.sdk.metrics import Counter, Histogram, MeterProvider, _Gauge
                from opentelemetry.sdk.metrics.export import (
                    AggregationTemporality,
                    InMemoryMetricReader,
                )
                from opentelemetry.sdk.metrics.view import (
                    ExponentialBucketHistogramAggregation,
                    View,
                )
                from opentelemetry.sdk.resources import OTELResourceDetector, Resource

                self._metric_reader = InMemoryMetricReader(
                    preferred_temporality={
                        Counter: AggregationTemporality.DELTA,
                        Histogram: AggregationTemporality.DELTA,
                        _Gauge: AggregationTemporality.DELTA,
                    }
                )
                # Metrics identify their source by workload and process unless the environment
                # specifies `service.instance.id`: concurrent processes on the same host get
                # distinct `<host>-<pid>` streams so `delta_to_cumulative` drops no out-of-order
                # deltas (#8463). The SDK's detector of OTEL_RESOURCE_ATTRIBUTES and
                # OTEL_SERVICE_NAME merges last, as in Resource.create, so a Deployment or Job can
                # still set one service.instance.id there (#1629). The metric Resource keeps only
                # the stable attributes: the collector keys a metric stream by every resource
                # attribute, while Prometheus names a series by job and instance alone, so
                # `host.name`, which is the pod name, would split the stream (#4697).
                sdk_attrs = {
                    k: v
                    for k, v in Resource.create({}).attributes.items()
                    if k.startswith("telemetry.sdk.")
                }
                detected = Resource(
                    {
                        "service.name": self.service_name,
                        "service.instance.id": f"{self.host_name}-{os.getpid()}",
                        "os.type": self.os_type,
                        **sdk_attrs,
                    }
                ).merge(OTELResourceDetector().detect())
                resource = Resource(
                    {
                        key: value
                        for key, value in detected.attributes.items()
                        if key in _METRIC_RESOURCE_KEYS or key.startswith("telemetry.sdk.")
                    }
                )
                self._meter_provider = MeterProvider(
                    resource=resource,
                    metric_readers=[self._metric_reader],
                    views=[
                        View(
                            instrument_type=Histogram,
                            aggregation=ExponentialBucketHistogramAggregation(),
                        )
                    ],
                    shutdown_on_exit=False,
                )
                self._meter = self._meter_provider.get_meter("devops-cli.telemetry")
                self._start_periodic_export()
            return self._meter

    def _start_periodic_export(self) -> None:
        """Start the thread that exports the metrics at the interval while the process runs.

        The thread calls `flush`, which collects and waits for the export under the flush lock,
        so its export and the flush of the Service after a round never pass each other. The
        SDK's `PeriodicExportingMetricReader` collects outside such a lock: a later delta can
        then reach the collector first, and `delta_to_cumulative` drops the earlier one as out of
        order.

        One lock guards the check, the start and the store of the thread, so `shutdown` joins a
        thread only after `start` returned. A client whose periodic export stopped, or that is
        closed, starts no export thread (#12025).
        """
        with self._periodic_export_lock:
            if self._closed or self._periodic_export_closed:
                return
            thread = threading.Thread(
                target=self._export_periodically, name="devops-otel-metrics", daemon=True
            )
            thread.start()
            self._periodic_export = thread

    def _export_periodically(self) -> None:
        while not self._periodic_export_stop.wait(self.metric_export_interval):
            self.flush()

    def _stop_periodic_export(self) -> None:
        """Stop the periodic export thread: it waits for the interval, so it ends at once, or
        after the export it runs.

        One lock guards the stop event, the stopped flag and the take of the thread, so a start
        that runs at the same time either finished its store or starts no thread. The join runs
        outside the lock, on a thread that has started (#12025).
        """
        with self._periodic_export_lock:
            self._periodic_export_closed = True
            self._periodic_export_stop.set()
            thread, self._periodic_export = self._periodic_export, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS)

    def _get_sdk_instrument(self, kind: str, name: str, unit: str) -> Any:
        """Return or create a cached OTel SDK metric instrument."""
        meter = self._ensure_meter()
        key = (kind, name, unit)
        with self._client_lock:
            inst = self._sdk_instruments.get(key)
            if inst is None:
                creator = {
                    "counter": meter.create_counter,
                    "histogram": meter.create_histogram,
                    "gauge": meter.create_gauge,
                }[kind]
                inst = creator(name, unit=unit)
                self._sdk_instruments[key] = inst
            return inst

    def export_log_record(self, log_record: Any) -> None:
        """Emit one OTel SDK `LogRecord` for batched protobuf export to /v1/logs.

        A dry run sends nothing: it makes no external request, the collector included (#412).
        A client that `shutdown` closed emits nothing.
        """
        from devops_cli.dry_run.state import in_dry_run_invocation

        if not self.enabled or self._closed or in_dry_run_invocation():
            return
        attrs = getattr(log_record, "attributes", None) or {}
        logger_name = str(attrs.get("log.logger") or CONST_OTEL_SCOPE_NAME)
        self._ensure_logger_provider().get_logger(logger_name).emit(log_record)

    def record_gauge(
        self,
        name: str,
        value: float,
        *,
        unit: str = CONST_OTEL_METRIC_UNIT_ONE,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        """Record a gauge data point in the in-process OTel SDK meter.

        `telemetry.instruments.emit()` is the one caller of the metric methods.
        """
        from devops_cli.dry_run.state import in_dry_run_invocation

        if not self.enabled or in_dry_run_invocation():
            return
        gauge = self._get_sdk_instrument("gauge", name, unit)
        gauge.set(float(value), _sdk_metric_attributes(attributes))

    def increment_counter(
        self,
        name: str,
        amount: float = DEFAULT_OTEL_COUNTER_AMOUNT,
        *,
        unit: str = CONST_OTEL_METRIC_UNIT_ONE,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        """Add to a monotonic counter in the in-process OTel SDK meter."""
        from devops_cli.dry_run.state import in_dry_run_invocation

        if not self.enabled or in_dry_run_invocation():
            return
        counter = self._get_sdk_instrument("counter", name, unit)
        counter.add(float(amount), _sdk_metric_attributes(attributes))

    def record_histogram(
        self,
        name: str,
        value: float,
        *,
        unit: str = CONST_OTEL_METRIC_UNIT_ONE,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        """Observe one value of an exponential histogram in the in-process OTel SDK meter."""
        from devops_cli.dry_run.state import in_dry_run_invocation

        if not self.enabled or in_dry_run_invocation():
            return
        histogram = self._get_sdk_instrument("histogram", name, unit)
        histogram.record(float(value), _sdk_metric_attributes(attributes))

    def _populate_exception_span_attributes(
        self,
        exc: BaseException,
        attrs: dict[str, Any],
        exit_code: int | None,
    ) -> str:
        """Populate span attributes for an exception and return a descriptive error message.

        A usage error of Typer records its class and its exit code and no message: the message
        quotes what the person typed, such as "Got unexpected extra argument (<value>)", and an
        argument can be a credential (#2024).
        """
        import typer

        from devops_cli.security.sanitizer import mask_secrets

        if isinstance(exc, KeyboardInterrupt):
            attrs["error.type"] = "KeyboardInterrupt"
            attrs["cli.interrupted"] = True
            return "Command cancelled by user (SIGINT / KeyboardInterrupt)"

        from devops_cli.core.cli import error_type, wrapped_error

        # An exit, `typer.Exit` or `SystemExit`, holds only its exit code. The span describes the
        # error that the exit wraps. An exit that wraps no error keeps an `error.type` that the
        # caller set, such as the class that the group of a command reads from its run (#9281).
        cause = wrapped_error(exc)
        if cause is None:
            attrs.setdefault("error.type", error_type(exc))
        else:
            attrs["error.type"] = error_type(exc)
        if exit_code is not None:
            attrs["cli.exit_code"] = exit_code
            attrs["process.exit.code"] = exit_code
        if isinstance(exc, typer.TyperException):
            return f"{exc.__class__.__name__}(exit_code={exit_code})"
        clean_msg = mask_secrets(str(cause)) if cause is not None else ""
        if clean_msg:
            attrs["error.message"] = clean_msg
            return clean_msg
        if exit_code is not None:
            return f"{exc.__class__.__name__}(exit_code={exit_code})"
        return exc.__class__.__name__

    def _resolve_parent_context(
        self,
        parent_context: dict[str, str] | None,
        parent_trace_id: str | None,
        parent_span_id: str | None,
        *,
        new_trace: bool = False,
    ) -> Any:
        """Resolve an OTel parent `Context`, or `None` to inherit the active context. For a new
        trace it is the empty `Context`, which holds no span, so the SDK starts a new trace id."""
        from opentelemetry import trace
        from opentelemetry.context import Context

        if new_trace:
            return Context()

        if parent_context:
            supplied = extract_headers_context(parent_context)
            if supplied is not None:
                return supplied

        if parent_trace_id and parent_span_id:
            explicit = span_context_from_trace_context(
                TraceContext(trace_id=parent_trace_id, span_id=parent_span_id)
            )
            if explicit is not None:
                return trace.set_span_in_context(trace.NonRecordingSpan(explicit))

        active_trace, _ = _active_span_ids()
        if active_trace:
            return None

        return extract_env_context()

    @staticmethod
    def _sdk_links(links: list[dict[str, Any]] | None) -> list[Any] | None:
        if not links:
            return None
        from opentelemetry.trace import Link, SpanContext, TraceFlags

        sdk_links: list[Link] = []
        for lnk in links:
            tid = lnk.get("traceId") or lnk.get("trace_id") or ""
            sid = lnk.get("spanId") or lnk.get("span_id") or ""
            if not tid or not sid:
                continue
            sc = SpanContext(
                trace_id=int(tid, 16),
                span_id=int(sid, 16),
                is_remote=True,
                trace_flags=TraceFlags(TraceFlags.SAMPLED),
            )
            if sc.is_valid:
                sdk_links.append(Link(sc, attributes=_sdk_attributes(lnk.get("attributes"))))
        return sdk_links or None

    @contextlib.contextmanager
    def span(
        self,
        name: str,
        attributes: dict[str, Any] | None = None,
        *,
        kind: str = CONST_OTEL_SPAN_KIND_INTERNAL,
        links: list[dict[str, Any]] | None = None,
        parent_context: dict[str, str] | None = None,
        parent_trace_id: str | None = None,
        parent_span_id: str | None = None,
        new_trace: bool = False,
    ) -> Generator[SpanHandle]:
        """Context manager to measure and emit a trace span via the OTel SDK provider.

        With `new_trace`, the span is the root of a new trace, and it holds one link to the span
        that is active, if one is. A unit of batch work, such as a row of a Service round, keeps
        its own trace small this way: Tempo refuses the spans of a trace past its size limit,
        and the root span ends last (#9266).
        """
        if not self.enabled:
            yield SpanHandle("", {})
            return

        from opentelemetry.trace import Status, StatusCode

        provider = self.ensure_tracer_provider()
        if new_trace:
            active_trace, active_span = _active_span_ids()
            if active_trace and active_span:
                links = [*(links or []), {"traceId": active_trace, "spanId": active_span}]
        parent_ctx = self._resolve_parent_context(
            parent_context, parent_trace_id, parent_span_id, new_trace=new_trace
        )
        attrs = dict(attributes or {})
        _normalize_and_deduplicate_attributes(attrs)
        _enrich_span_attributes(attrs, name=name, depth_offset=2)

        sdk_tracer = provider.get_tracer(CONST_OTEL_SCOPE_NAME)
        with sdk_tracer.start_as_current_span(
            name,
            context=parent_ctx,
            kind=_sdk_span_kind(kind),
            attributes=_sdk_attributes(attrs),
            links=self._sdk_links(links),
            end_on_exit=False,
        ) as sdk_span:
            span_ctx = sdk_span.get_span_context()
            span_id = format(span_ctx.span_id, "016x") if span_ctx.is_valid else ""
            handle = SpanHandle(span_id, attrs, sdk_span=sdk_span)
            handles_token = _SPAN_HANDLES.set(
                (handle,) if new_trace else (*_SPAN_HANDLES.get(), handle)
            )
            try:
                yield handle
            except BaseException as exc:
                exit_code = getattr(exc, "exit_code", getattr(exc, "code", None))
                if exit_code == 0:
                    handle.set_attribute("cli.exit_code", 0)
                    handle.set_attribute("process.exit.code", 0)
                    handle.set_status("OK")
                    raise

                error_msg = self._populate_exception_span_attributes(exc, attrs, exit_code)
                if exit_code is None and not isinstance(exc, (SystemExit, KeyboardInterrupt)):
                    handle.record_exception(exc)
                else:
                    handle.set_status("ERROR", error_msg)
                raise
            finally:
                _SPAN_HANDLES.reset(handles_token)
                _normalize_and_deduplicate_attributes(attrs)
                if sdk_span.is_recording():
                    sdk_span.set_attributes(_sdk_attributes(attrs))
                    if not handle._status_set:
                        sdk_span.set_status(Status(StatusCode.OK))
                handle.end()

    def test_connection(
        self, timeout: float = DEFAULT_OTEL_TEST_TIMEOUT
    ) -> tuple[bool, str, float]:
        """Probe the collector through the exporter: whether it answers, how, and in how many
        milliseconds."""
        start = time.perf_counter()
        result = self._exporter.probe(timeout)
        return result.reachable, result.detail, (time.perf_counter() - start) * 1000

    def _get_executor(self) -> ContextPropagatingThreadPoolExecutor:
        """Get or initialize thread-safe background thread executor for non-blocking payload emission."""
        with self._client_lock:
            if self._executor is None:
                self._executor = ContextPropagatingThreadPoolExecutor(
                    max_workers=2,
                    thread_name_prefix="devops-otel",
                )
            return self._executor

    def export_encoded(self, signal: OtlpSignal, body: bytes, content_type: str) -> bool:
        """Hand one encoded export request to the exporter on this thread, count how it fared,
        and return whether the collector took it.

        A client that `shutdown` closed sends nothing: it returns False and counts no failure.
        """
        if not self.enabled or self._closed:
            return False
        try:
            self._exporter.export(signal, body, content_type)
        except Exception as exc:  # noqa: BLE001
            self.export_failures += 1
            self.last_export_error = str(exc) or type(exc).__name__
            logger.debug("OTel payload send failed to %s%s: %s", self.endpoint, signal, exc)
            return False
        self.export_successes += 1
        return True

    def _send_encoded_sync(self, signal: OtlpSignal, body: bytes, content_type: str) -> None:
        """Hand one encoded export request synchronously to the exporter."""
        self.export_encoded(signal, body, content_type)

    def _queue_export(self, signal: OtlpSignal, body: bytes, content_type: str) -> None:
        """Send an encoded payload asynchronously via background executor.

        A client that `shutdown` closed queues nothing, so a thread that outlives its owner
        starts no export and builds no executor.
        """
        from devops_cli.dry_run.state import in_dry_run_invocation

        if not self.enabled or self._closed or in_dry_run_invocation():
            return
        if not self._export_slots.acquire(blocking=False):
            self.export_dropped += 1
            if self.export_dropped == 1:
                logger.warning(
                    "The OTel export queue is full: the collector at %s does not answer in time, "
                    "so payloads are dropped",
                    self.endpoint,
                )
            return
        try:
            executor = self._get_executor()
            future = executor.submit(self._send_encoded_sync, signal, body, content_type)
        except Exception as exc:  # noqa: BLE001
            self._export_slots.release()
            logger.debug("Failed submitting OTel payload to executor: %s", exc)
            return
        self._pending.add(future)
        future.add_done_callback(self._export_done)

    def _export_done(self, future: Future[None]) -> None:
        """Forget an export that ended, and give its slot back."""
        self._pending.discard(future)
        self._export_slots.release()

    def _flush_sdk_metrics(self) -> None:
        """Collect buffered SDK metrics and queue one OTLP /v1/metrics protobuf export."""
        if self._metric_reader is None or not self.enabled:
            return
        from opentelemetry.exporter.otlp.proto.common.metrics_encoder import encode_metrics

        if self._meter_provider is not None:
            self._meter_provider.force_flush()
        metrics_data = self._metric_reader.get_metrics_data()
        if metrics_data is not None and metrics_data.resource_metrics:
            body = encode_metrics(metrics_data).SerializeToString()
            if body:
                self._queue_export(OtlpSignal.METRICS, body, PROTOBUF_CONTENT_TYPE)

    def _shutdown_meter_provider(self) -> None:
        """Close the OTel SDK MeterProvider and reset cached instruments."""
        if self._meter_provider is not None:
            self._meter_provider.shutdown()
            self._meter_provider = None
            self._metric_reader = None
            self._meter = None
            self._sdk_instruments.clear()

    @staticmethod
    def _run_within_deadline(work: Callable[[], Any], deadline: float) -> bool:
        """Run `work` on a daemon thread, waiting at most until monotonic `deadline` (#9992).

        Bounds SDK `force_flush` calls even when `opentelemetry-sdk` ignores `timeout_millis`
        (open-telemetry/opentelemetry-python#4568). Re-raises an error if `work` finishes before
        `deadline`; logs and discards a late error after the caller moves on.
        """
        left = deadline - time.monotonic()
        if left <= 0.0:
            return False
        error: list[BaseException] = []
        abandoned = threading.Event()

        def _target() -> None:
            try:
                work()
            except Exception as exc:  # noqa: BLE001
                if abandoned.is_set():
                    logger.debug("Telemetry flush worker failed after deadline: %s", exc)
                else:
                    error.append(exc)

        worker = threading.Thread(target=_target, name="devops-otel-flush-wait", daemon=True)
        worker.start()
        worker.join(left)
        if worker.is_alive():
            abandoned.set()
            return False
        if error:
            raise error[0]
        return True

    def _flush_with_deadline(self, deadline: float) -> bool:
        """Drain SDK metrics, library spans, providers, and pending futures within `deadline`, and
        return whether all of them ended by then."""
        self._flush_sdk_metrics()
        if (left := deadline - time.monotonic()) <= 0.0:
            return False
        if not self._run_within_deadline(lambda: _flush_library_spans(left), deadline):
            return False
        for provider in (self._tracer_provider, self._logger_provider):
            if provider is None:
                continue
            if (left := deadline - time.monotonic()) <= 0.0:
                return False
            timeout_ms = max(1, int(left * 1000))
            if not self._run_within_deadline(
                functools.partial(provider.force_flush, timeout_ms), deadline
            ):
                return False
        if (left := deadline - time.monotonic()) <= 0.0:
            return False
        pending = [f for f in list(self._pending) if not f.done()]
        if not pending:
            return True
        _, unfinished = wait_futures(pending, timeout=left)
        return not unfinished

    def flush(self, timeout: float = DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS) -> bool:
        """Export buffered SDK spans, metrics, and logs within a single monotonic deadline of
        ``timeout`` seconds across lock acquisition, SDK flushes, and pending futures (#9992).

        Return whether every export ended by the deadline. An export that the collector refused
        ended too: `export_failures` and `last_export_error` hold it. A client that `shutdown`
        closed exports nothing and returns False: `shutdown` flushes before it closes.
        """
        if self._closed:
            return False
        deadline = time.monotonic() + max(0.0, timeout)
        remaining = max(0.0, deadline - time.monotonic())
        if not self._flush_lock.acquire(timeout=remaining):
            return False
        try:
            return self._flush_with_deadline(deadline)
        finally:
            self._flush_lock.release()

    def shutdown(self, timeout_millis: int = DEFAULT_OTEL_SHUTDOWN_TIMEOUT_MS) -> None:
        """Cleanly close the SDK providers, executor, and exporter with a bounded drain timeout.

        The client flushes what it holds first, and then closes: a span, a metric or a log that
        a thread of the closed client asks for afterwards reaches no collector.
        """
        self._stop_periodic_export()
        self.flush()
        self._closed = True
        if self._executor is not None:
            try:
                self._executor.shutdown(wait=True, cancel_futures=True)
            except Exception as exc:  # noqa: BLE001
                logger.debug("Failed closing OTel executor: %s", exc)
            self._executor = None
        with self._client_lock:
            if self._tracer_provider is not None:
                self._tracer_provider.shutdown()
                self._tracer_provider = None
            if self._logger_provider is not None:
                self._logger_provider.shutdown()
                self._logger_provider = None
            self._shutdown_meter_provider()
        self._exporter.close()


_GLOBAL_TRACER: OTelTelemetryClient | None = None
_GLOBAL_TRACER_LOCK = threading.Lock()
# The exporter that `install_exporter` put in place of the configured one, if any.
_INSTALLED_EXPORTER: OtlpExporter | None = None


def _resolve_telemetry_settings() -> TelemetryConfig:
    """The telemetry section of the settings, `DEVOPS_CLI_TELEMETRY_*` already applied.

    Settings that cannot load do not fail the command: the registered variables alone then
    decide, and export stays off unless one turns it on (`telemetry_from_environment`, #956).
    """
    from devops_cli.config.settings import load_settings, telemetry_from_environment

    try:
        return load_settings().telemetry
    except Exception:  # noqa: BLE001
        return telemetry_from_environment()


def _process_exporter(telemetry: TelemetryConfig) -> tuple[OtlpExporter, bool]:
    """The exporter of the process's tracer, and whether export is on: the installed exporter
    with export on, else the configured collector's."""
    if _INSTALLED_EXPORTER is not None:
        return _INSTALLED_EXPORTER, True
    from devops_cli.config.env import ENV_OTEL_EXPORTER_OTLP_ENDPOINT

    endpoint = (
        telemetry.endpoint or os.getenv(ENV_OTEL_EXPORTER_OTLP_ENDPOINT) or DEFAULT_OTEL_ENDPOINT
    )
    try:
        return otlp_exporter(endpoint), telemetry.enabled
    except OtlpProtocolError as exc:
        # The command still runs: export stays off, the warning names the setting, and the
        # collector probe of `devops telemetry status` reports it.
        logger.warning("Telemetry export is off: %s", exc)
        return RefusedExporter(endpoint, str(exc)), False


def otel_service_name() -> str:
    """The process's OTel `service.name`: `OTEL_SERVICE_NAME`, which a workload sets, else
    devops-cli's own. The LLM gateway reads it as the caller of each call (#1668)."""
    return os.getenv("OTEL_SERVICE_NAME", CONST_OTEL_SERVICE_NAME)


# Why the exporter of a tracer that `OTEL_SDK_DISABLED` turned off sends nothing.
_SDK_DISABLED_REASON = "OTEL_SDK_DISABLED is true"


def _sdk_disabled() -> bool:
    """Whether `OTEL_SDK_DISABLED` is `true`, in any case, as the OpenTelemetry specification reads
    it. The tracer of the process is then off, and it reads no settings (#10392)."""
    from devops_cli.config.env import ENV_OTEL_SDK_DISABLED

    return os.getenv(ENV_OTEL_SDK_DISABLED, "").strip().lower() == "true"


def get_tracer() -> OTelTelemetryClient:
    """Retrieve or lazily initialize the singleton OTelTelemetryClient instance."""
    global _GLOBAL_TRACER
    if _GLOBAL_TRACER is not None:
        return _GLOBAL_TRACER

    with _GLOBAL_TRACER_LOCK:
        if _GLOBAL_TRACER is None:
            if _INSTALLED_EXPORTER is None and _sdk_disabled():
                # A refusing exporter: the HTTP one loads the HTTP client to build.
                _GLOBAL_TRACER = OTelTelemetryClient(
                    service_name=otel_service_name(),
                    enabled=False,
                    exporter=RefusedExporter(DEFAULT_OTEL_ENDPOINT, _SDK_DISABLED_REASON),
                )
                return _GLOBAL_TRACER
            telemetry = _resolve_telemetry_settings()
            exporter, enabled = _process_exporter(telemetry)
            _GLOBAL_TRACER = OTelTelemetryClient(
                endpoint=exporter.endpoint,
                service_name=otel_service_name(),
                enabled=enabled,
                capture_command_args=telemetry.capture_command_args,
                capture_llm_content=telemetry.capture_llm_content,
                exporter=exporter,
            )
            if _GLOBAL_TRACER.enabled:
                from devops_cli.telemetry.logging_bridge import attach_otel_logging_handler

                attach_otel_logging_handler()
        return _GLOBAL_TRACER


def install_exporter(exporter: OtlpExporter) -> None:
    """Send the process's telemetry to `exporter`, with export on, until `remove_exporter`.

    The tracer in use is dropped, and each tracer that `get_tracer` builds from then on, also
    after a `reset_tracer`, exports to `exporter`. A test installs the OTLP fake this way.
    """
    global _INSTALLED_EXPORTER
    _INSTALLED_EXPORTER = exporter
    reset_tracer()


def remove_exporter() -> None:
    """Remove the exporter that `install_exporter` installed: the next tracer that `get_tracer`
    builds exports as the settings say."""
    global _INSTALLED_EXPORTER
    if _INSTALLED_EXPORTER is None:
        return
    _INSTALLED_EXPORTER = None
    reset_tracer()


def reset_tracer() -> None:
    """Reset the global tracer instance (used for testing).

    The dropped tracer is shut down first, which waits for its exports in flight: one left
    running carried a test's exports into the next test.
    """
    from devops_cli.telemetry.logging_bridge import detach_otel_logging_handler

    detach_otel_logging_handler()
    global _GLOBAL_TRACER
    if _GLOBAL_TRACER is not None:
        # The library provider exports through the tracer that owns it, so the flush must run
        # before that tracer closes and its client refuses the batch.
        _flush_library_spans(DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS)
    dropped, _GLOBAL_TRACER = _GLOBAL_TRACER, None
    if dropped is not None:
        dropped.shutdown()
    library_spans = sys.modules.get("devops_cli.telemetry.library_spans")
    if library_spans is not None:
        library_spans.reset_library_spans()
    if hasattr(_detect_vcs_metadata, "cache_clear"):
        _detect_vcs_metadata.cache_clear()
    if hasattr(_detect_k8s_context, "cache_clear"):
        _detect_k8s_context.cache_clear()


def set_root_span_attribute(key: str, value: Any) -> None:
    """Set an attribute on the outermost active span of the current context, if any (#5415)."""
    handles = _SPAN_HANDLES.get()
    if handles:
        handles[0].set_attribute(key, value)


@contextlib.contextmanager
def trace_span(
    name: str,
    attributes: dict[str, Any] | None = None,
    *,
    kind: str = CONST_OTEL_SPAN_KIND_INTERNAL,
    links: list[dict[str, Any]] | None = None,
    parent_context: dict[str, str] | None = None,
    parent_trace_id: str | None = None,
    parent_span_id: str | None = None,
    new_trace: bool = False,
) -> Generator[SpanHandle]:
    """Convenience context manager for tracing a block of execution with span kind and optional
    links. `new_trace` starts a new trace that links to the active span (`OTelTelemetryClient.span`)."""
    tracer = get_tracer()
    with tracer.span(
        name,
        attributes=attributes,
        kind=kind,
        links=links,
        parent_context=parent_context,
        parent_trace_id=parent_trace_id,
        parent_span_id=parent_span_id,
        new_trace=new_trace,
    ) as handle:
        yield handle


def inject_trace_context(headers: dict[str, str] | None = None) -> dict[str, str]:
    """Convenience function to inject W3C traceparent into outgoing HTTP headers."""
    return get_tracer().inject_trace_context(headers)


def traced(
    name: str | None = None,
    attributes: dict[str, Any] | None = None,
    *,
    kind: str = CONST_OTEL_SPAN_KIND_INTERNAL,
) -> Callable[[F], F]:
    """Decorator to trace a function execution as an OpenTelemetry span."""

    def decorator(fn: F) -> F:
        span_name = name or f"{fn.__module__}.{fn.__qualname__}"

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            with trace_span(span_name, attributes=attributes, kind=kind):
                return fn(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator


def get_current_span_context() -> dict[str, str | None]:
    """Retrieve the current active span and trace IDs as a dictionary."""
    trace_id, span_id = _active_span_ids()
    return {"trace_id": trace_id, "span_id": span_id}


def flush_tracer(timeout: float = DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS) -> None:
    """Export what the process's tracer holds, when the process built one, and wait up to
    `timeout` seconds for the exports. The SIGTERM handler of the CLI calls it (#5916)."""
    tracer = _GLOBAL_TRACER
    if tracer is not None:
        tracer.flush(timeout)


def shutdown_tracer(timeout_millis: int = DEFAULT_OTEL_SHUTDOWN_TIMEOUT_MS) -> None:
    """Flush and shut down global tracer instance with bounded timeout."""
    global _GLOBAL_TRACER
    if _GLOBAL_TRACER is not None:
        _GLOBAL_TRACER.shutdown(timeout_millis=timeout_millis)
        _warn_if_exports_failed(_GLOBAL_TRACER)


def _warn_if_exports_failed(client: OTelTelemetryClient) -> None:
    """Tell an interactive user, at most once a day per endpoint, that telemetry went nowhere.

    Export failures are otherwise silent, which is how a workstation's traces and metrics were
    dropped for good with nothing to show for it. Non-interactive runs (CI, tests) stay quiet.
    """
    if not client.enabled or not client.export_failures or client.export_successes:
        return
    if not sys.stderr.isatty():
        return
    marker = _export_warning_marker(client.endpoint)
    try:
        if (
            marker.exists()
            and time.time() - marker.stat().st_mtime < DEFAULT_OTEL_WARNING_INTERVAL_SECONDS
        ):
            return
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
    except OSError:
        return
    sys.stderr.write(
        f"Telemetry could not reach {client.endpoint}: {client.export_failures} export(s) failed "
        f"({client.last_export_error}). Run `devops telemetry connect` to find the cluster's "
        "collector, or set telemetry.enabled to false.\n"
    )


def _export_warning_marker(endpoint: str) -> Path:
    from devops_cli.config.settings import load_settings
    from devops_cli.core.repo import resolve_data_path

    digest = hashlib.sha256(endpoint.encode()).hexdigest()[:12]
    return resolve_data_path(load_settings().data.dir) / "telemetry" / f"export-warning-{digest}"


atexit.register(shutdown_tracer)
