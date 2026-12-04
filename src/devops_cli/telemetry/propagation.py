"""W3C Trace Context propagation across HTTP calls, processes, and threads.

This module delegates W3C `traceparent` and `tracestate` parsing and formatting to
`TraceContextTextMapPropagator`, using dedicated getters and setters to distinguish HTTP
headers (lowercase `traceparent`) from process environments (uppercase `TRACEPARENT`).

Reference: https://www.w3.org/TR/trace-context/
"""

from __future__ import annotations

import os
import secrets
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, override

from opentelemetry import trace
from opentelemetry.propagators import textmap
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from devops_cli.config.constants import (
    CONST_SPAN_ID_HEX_LENGTH,
    CONST_TRACE_FLAG_NOT_SAMPLED,
    CONST_TRACE_FLAG_SAMPLED,
    CONST_TRACE_ID_HEX_LENGTH,
    CONST_TRACEPARENT_ENV_VAR,
    CONST_TRACEPARENT_HEADER,
    CONST_TRACESTATE_ENV_VAR,
    CONST_TRACESTATE_HEADER,
    CONST_TRACESTATE_MAX_MEMBERS,
)

if TYPE_CHECKING:
    from opentelemetry.context import Context
    from opentelemetry.propagators.textmap import TextMapPropagator

_HEX_DIGITS: Final[frozenset[str]] = frozenset("0123456789abcdef")
_TRACECONTEXT_PROPAGATOR: Final[TraceContextTextMapPropagator] = TraceContextTextMapPropagator()

_API_PROPAGATION_LOCK = threading.Lock()
# The global propagator that `confine_api_propagation` replaced, or None before it runs.
_REPLACED_PROPAGATOR: TextMapPropagator | None = None


class _HeaderGetter(textmap.Getter[Mapping[str, str]]):
    """Case-insensitive getter for HTTP header mappings."""

    @override
    def get(self, carrier: Mapping[str, str], key: str) -> list[str] | None:
        folded = key.lower()
        for existing_key, value in carrier.items():
            if existing_key.lower() == folded:
                return [value]
        return None

    @override
    def keys(self, carrier: Mapping[str, str]) -> list[str]:
        return list(carrier.keys())


class _HeaderSetter(textmap.Setter[dict[str, str]]):
    """Lowercase setter that strips conflicting spellings in HTTP header dicts."""

    @override
    def set(self, carrier: dict[str, str], key: str, value: str) -> None:
        folded = key.lower()
        for existing_key in [k for k in carrier if k.lower() == folded]:
            del carrier[existing_key]
        carrier[folded] = value


class _EnvGetter(textmap.Getter[Mapping[str, str]]):
    """Environment variable getter preferring uppercase `TRACEPARENT` and `TRACESTATE`."""

    @override
    def get(self, carrier: Mapping[str, str], key: str) -> list[str] | None:
        folded = key.lower()
        if folded == CONST_TRACEPARENT_HEADER:
            val = carrier.get(CONST_TRACEPARENT_ENV_VAR) or carrier.get(CONST_TRACEPARENT_HEADER)
            return [val] if val is not None else None
        if folded == CONST_TRACESTATE_HEADER:
            val = carrier.get(CONST_TRACESTATE_ENV_VAR) or carrier.get(CONST_TRACESTATE_HEADER)
            return [val] if val is not None else None
        return None

    @override
    def keys(self, carrier: Mapping[str, str]) -> list[str]:
        return list(carrier.keys())


class _EnvSetter(textmap.Setter[dict[str, str]]):
    """Environment variable setter writing uppercase keys and removing lowercase ones."""

    @override
    def set(self, carrier: dict[str, str], key: str, value: str) -> None:
        folded = key.lower()
        if folded == CONST_TRACEPARENT_HEADER:
            carrier[CONST_TRACEPARENT_ENV_VAR] = value
            carrier.pop(CONST_TRACEPARENT_HEADER, None)
        elif folded == CONST_TRACESTATE_HEADER:
            carrier[CONST_TRACESTATE_ENV_VAR] = value
            carrier.pop(CONST_TRACESTATE_HEADER, None)


_HEADER_GETTER: Final[_HeaderGetter] = _HeaderGetter()
_HEADER_SETTER: Final[_HeaderSetter] = _HeaderSetter()
_ENV_GETTER: Final[_EnvGetter] = _EnvGetter()
_ENV_SETTER: Final[_EnvSetter] = _EnvSetter()


def generate_trace_id() -> str:
    """Generate a 16-byte random trace id as 32 lowercase hex characters."""
    return secrets.token_hex(CONST_TRACE_ID_HEX_LENGTH // 2)


def generate_span_id() -> str:
    """Generate an 8-byte random span id as 16 lowercase hex characters."""
    return secrets.token_hex(CONST_SPAN_ID_HEX_LENGTH // 2)


@dataclass(frozen=True)
class TraceContext:
    """A validated W3C trace context."""

    trace_id: str
    span_id: str
    trace_flags: str = CONST_TRACE_FLAG_SAMPLED
    trace_state: str | None = None

    @property
    def sampled(self) -> bool:
        """Report whether the sampled bit is set."""
        try:
            return bool(int(self.trace_flags, 16) & 0x01)
        except ValueError:
            return False

    def child(self, span_id: str | None = None) -> TraceContext:
        """Derive a context for a child span within the same trace."""
        return TraceContext(
            trace_id=self.trace_id,
            span_id=span_id or generate_span_id(),
            trace_flags=self.trace_flags,
            trace_state=self.trace_state,
        )


def new_trace_context(sampled: bool = True) -> TraceContext:
    """Start a fresh root trace context."""
    return TraceContext(
        trace_id=generate_trace_id(),
        span_id=generate_span_id(),
        trace_flags=CONST_TRACE_FLAG_SAMPLED if sampled else CONST_TRACE_FLAG_NOT_SAMPLED,
    )


def sanitize_tracestate(value: str | None) -> str | None:
    """Trim a `tracestate` value to the list members the specification permits.

    An oversized or empty header is dropped rather than forwarded: vendors are required to
    truncate, and passing one through unchanged breaks the next hop instead of this one.
    """
    if not value:
        return None
    members = [member.strip() for member in value.split(",") if member.strip()]
    if not members:
        return None
    return ",".join(members[:CONST_TRACESTATE_MAX_MEMBERS])


def span_context_from_trace_context(context: TraceContext) -> trace.SpanContext | None:
    """Convert a `TraceContext` into an OpenTelemetry `SpanContext`, or ``None`` if invalid."""
    tid, sid, flags = context.trace_id, context.span_id, context.trace_flags
    if not (
        len(tid) == CONST_TRACE_ID_HEX_LENGTH
        and len(sid) == CONST_SPAN_ID_HEX_LENGTH
        and len(flags) == 2
        and all(ch in _HEX_DIGITS for ch in f"{tid}{sid}{flags}")
    ):
        return None
    clean_state = sanitize_tracestate(context.trace_state)
    otel_state = trace.TraceState.from_header([clean_state]) if clean_state else trace.TraceState()
    span_ctx = trace.SpanContext(
        trace_id=int(tid, 16),
        span_id=int(sid, 16),
        is_remote=False,
        trace_flags=trace.TraceFlags(int(flags, 16)),
        trace_state=otel_state,
    )
    return span_ctx if span_ctx.is_valid else None


def _trace_context_from_span_context(span_ctx: trace.SpanContext) -> TraceContext | None:
    if not span_ctx.is_valid:
        return None
    raw_state = span_ctx.trace_state.to_header() if span_ctx.trace_state else None
    return TraceContext(
        trace_id=format(span_ctx.trace_id, "032x"),
        span_id=format(span_ctx.span_id, "016x"),
        trace_flags=f"{int(span_ctx.trace_flags):02x}",
        trace_state=sanitize_tracestate(raw_state),
    )


def _otel_context_for_injection(context: TraceContext) -> Context | None:
    span_ctx = span_context_from_trace_context(context)
    if span_ctx is None:
        return None
    return trace.set_span_in_context(trace.NonRecordingSpan(span_ctx))


# =============================================================================
# HTTP header carrier
# =============================================================================


def inject_headers(context: TraceContext, headers: dict[str, str] | None = None) -> dict[str, str]:
    """Return a copy of `headers` carrying this context, using lowercase header names."""
    result = dict(headers or {})
    otel_ctx = _otel_context_for_injection(context)
    if otel_ctx is not None:
        _TRACECONTEXT_PROPAGATOR.inject(result, context=otel_ctx, setter=_HEADER_SETTER)
    return result


def extract_headers_context(headers: Mapping[str, str]) -> Context | None:
    """Extract a valid OpenTelemetry parent `Context` from HTTP headers."""
    otel_ctx = _TRACECONTEXT_PROPAGATOR.extract(headers, getter=_HEADER_GETTER)
    span_ctx = trace.get_current_span(otel_ctx).get_span_context()
    return otel_ctx if span_ctx.is_valid else None


def extract_headers(headers: Mapping[str, str]) -> TraceContext | None:
    """Extract a trace context from HTTP headers, matching names case-insensitively."""
    otel_ctx = _TRACECONTEXT_PROPAGATOR.extract(headers, getter=_HEADER_GETTER)
    return _trace_context_from_span_context(trace.get_current_span(otel_ctx).get_span_context())


# =============================================================================
# Process environment carrier
# =============================================================================


def inject_env(context: TraceContext, env: dict[str, str]) -> dict[str, str]:
    """Write this context into a child process environment, in place."""
    otel_ctx = _otel_context_for_injection(context)
    if otel_ctx is not None:
        _TRACECONTEXT_PROPAGATOR.inject(env, context=otel_ctx, setter=_ENV_SETTER)
    if not context.trace_state:
        env.pop(CONST_TRACESTATE_ENV_VAR, None)
    env.pop(CONST_TRACEPARENT_HEADER, None)
    env.pop(CONST_TRACESTATE_HEADER, None)
    return env


def extract_env_context(env: Mapping[str, str] | None = None) -> Context | None:
    """Extract a valid OpenTelemetry parent `Context` from a process environment."""
    source = os.environ if env is None else env
    otel_ctx = _TRACECONTEXT_PROPAGATOR.extract(source, getter=_ENV_GETTER)
    span_ctx = trace.get_current_span(otel_ctx).get_span_context()
    return otel_ctx if span_ctx.is_valid else None


def extract_env(env: Mapping[str, str] | None = None) -> TraceContext | None:
    """Extract the trace context a parent process passed to this one."""
    source = os.environ if env is None else env
    otel_ctx = _TRACECONTEXT_PROPAGATOR.extract(source, getter=_ENV_GETTER)
    return _trace_context_from_span_context(trace.get_current_span(otel_ctx).get_span_context())


def confine_api_propagation() -> None:
    """Make the global propagator of the OpenTelemetry API inject nothing, once."""
    global _REPLACED_PROPAGATOR
    if _REPLACED_PROPAGATOR is not None:
        return
    from opentelemetry import propagate

    with _API_PROPAGATION_LOCK:
        if _REPLACED_PROPAGATOR is not None:
            return
        incoming = propagate.get_global_textmap()

        class _ExtractOnlyPropagator(textmap.TextMapPropagator):
            """Extract with the replaced propagator; inject nothing."""

            def extract(
                self,
                carrier: textmap.CarrierT,
                context: Context | None = None,
                getter: textmap.Getter[textmap.CarrierT] = textmap.default_getter,
            ) -> Context:
                return incoming.extract(carrier, context, getter=getter)

            def inject(
                self,
                carrier: textmap.CarrierT,
                context: Context | None = None,
                setter: textmap.Setter[textmap.CarrierT] = textmap.default_setter,
            ) -> None:
                return None

            @property
            def fields(self) -> set[str]:
                return set()

        propagate.set_global_textmap(_ExtractOnlyPropagator())
        _REPLACED_PROPAGATOR = incoming


def reset_api_propagation() -> None:
    """Put back the global propagator that `confine_api_propagation` replaced (used for testing)."""
    global _REPLACED_PROPAGATOR
    with _API_PROPAGATION_LOCK:
        replaced, _REPLACED_PROPAGATOR = _REPLACED_PROPAGATOR, None
    if replaced is not None:
        from opentelemetry import propagate

        propagate.set_global_textmap(replaced)


__all__ = [
    "TraceContext",
    "confine_api_propagation",
    "extract_env",
    "extract_env_context",
    "extract_headers",
    "extract_headers_context",
    "generate_span_id",
    "generate_trace_id",
    "inject_env",
    "inject_headers",
    "new_trace_context",
    "reset_api_propagation",
    "sanitize_tracestate",
    "span_context_from_trace_context",
]
