"""OpenTelemetry log correlation bridge for standard library logging and SIEM audit logs."""

from __future__ import annotations

import logging
import threading
import time
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import TYPE_CHECKING, Any, Final, override

from devops_cli.config.constants import (
    CONST_COMMAND_RESULT_LOGGER,
    CONST_K8S_CONFIGMAP_CHANGED_LOGGER,
)
from devops_cli.security.sanitizer import mask_secrets
from devops_cli.telemetry.repo_context import RepoContextFilter
from devops_cli.telemetry.tracer import (
    _normalize_code_filepath,
    get_current_span_context,
)
from devops_cli.telemetry.usage_errors import USAGE_ERROR_LOGGER

if TYPE_CHECKING:
    from opentelemetry._logs import LogRecord
    from opentelemetry.context import Context

_LOG_RECURSION_GUARD = threading.local()

# Attributes omitted to avoid leaking prompt and reply text into logs (#606).
_PROMPT_REPLY_ATTR_KEYS: frozenset[str] = frozenset(
    {
        "prompt",
        "completion",
        "reply",
        "response",
        "llm_output",
        "gen_ai.input.messages",
        "gen_ai.output.messages",
        "gen_ai.system_instructions",
    }
)

_RECORD_BUILTIN_ATTRS: frozenset[str] = frozenset(
    {
        "name",
        "msg",
        "args",
        "levelname",
        "levelno",
        "pathname",
        "filename",
        "module",
        "exc_info",
        "exc_text",
        "stack_info",
        "lineno",
        "funcName",
        "created",
        "msecs",
        "relativeCreated",
        "thread",
        "threadName",
        "processName",
        "process",
        "trace_id",
        "span_id",
        "message",
    }
)


def _log_level_to_severity(levelno: int) -> tuple[int, str]:
    """Convert standard logging level to OTel (severityNumber, severityText)."""
    if levelno >= logging.CRITICAL:
        return 21, "FATAL"
    if levelno >= logging.ERROR:
        return 17, "ERROR"
    if levelno >= logging.WARNING:
        return 13, "WARN"
    if levelno >= logging.INFO:
        return 9, "INFO"
    return 5, "DEBUG"


class TraceCorrelationFilter(logging.Filter):
    """Logging filter that injects active OpenTelemetry trace_id and span_id into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Enrich LogRecord with active trace_id and span_id attributes."""
        ctx = get_current_span_context() or {}
        setattr(record, "trace_id", ctx.get("trace_id") or "")
        setattr(record, "span_id", ctx.get("span_id") or "")
        return True


def get_current_trace_correlation() -> dict[str, str]:
    """Retrieve current trace correlation identifiers."""
    ctx = get_current_span_context() or {}
    return {
        "trace_id": ctx.get("trace_id") or "",
        "span_id": ctx.get("span_id") or "",
    }


def attach_trace_correlation_filter(logger: logging.Logger | None = None) -> None:
    """Attach TraceCorrelationFilter to the target logger if not already present."""
    target = logger or logging.getLogger()
    for flt in target.filters:
        if isinstance(flt, TraceCorrelationFilter):
            return
    target.addFilter(TraceCorrelationFilter())


def _extract_record_attributes(record: logging.LogRecord) -> dict[str, Any]:
    """Collect standard and extra attributes from a LogRecord."""
    attrs: dict[str, Any] = {"log.logger": record.name}
    if record.pathname:
        attrs["code.filepath"] = _normalize_code_filepath(record.pathname)
    if record.funcName:
        attrs["code.function"] = record.funcName
    if record.lineno:
        attrs["code.lineno"] = int(record.lineno)

    if record.exc_info and record.exc_info[0]:
        attrs["exception.type"] = getattr(record.exc_info[0], "__name__", str(record.exc_info[0]))
        if record.exc_info[1]:
            attrs["exception.message"] = mask_secrets(str(record.exc_info[1]))
        formatted_tb = "".join(traceback.format_exception(*record.exc_info))
        attrs["exception.stacktrace"] = mask_secrets(formatted_tb)

    for key, val in record.__dict__.items():
        if key.startswith("_") or key in attrs or key in _RECORD_BUILTIN_ATTRS:
            continue
        key_lower = key.lower()
        if (
            key in _PROMPT_REPLY_ATTR_KEYS
            or "prompt" in key_lower
            or "reply" in key_lower
            or "completion" in key_lower
        ):
            continue
        if isinstance(val, (str, int, float, bool)):
            attrs[key] = mask_secrets(val) if isinstance(val, str) else val
    return attrs


_HEX_DIGITS: Final[frozenset[str]] = frozenset("0123456789abcdefABCDEF")


def _parse_hex_id(raw: Any) -> int:
    """Parse a hex trace/span id into an integer, returning 0 when absent or non-hex."""
    if not isinstance(raw, str) or not raw:
        return 0
    if not all(ch in _HEX_DIGITS for ch in raw):
        return 0
    return int(raw, 16)


def _context_with_span(trace_id: int, span_id: int) -> Context | None:
    """Return the current OTel context with a span of the two ids, or None when both are 0.

    `LogRecord` reads its trace id, span id and trace flags from this context. The arguments of the
    same names are deprecated, and opentelemetry-api 1.46 has removed them (#11811).
    """
    from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags, set_span_in_context

    if not trace_id and not span_id:
        return None
    flags = TraceFlags(TraceFlags.SAMPLED if trace_id else TraceFlags.DEFAULT)
    span_context = SpanContext(trace_id, span_id, is_remote=False, trace_flags=flags)
    return set_span_in_context(NonRecordingSpan(span_context))


def _build_log_entry(record: logging.LogRecord) -> LogRecord:
    """Construct an OpenTelemetry SDK `LogRecord` from a standard logging LogRecord."""
    from opentelemetry._logs import LogRecord, SeverityNumber

    now_nano = time.time_ns()
    created_nano = int(record.created * 1e9)
    sev_num, sev_txt = _log_level_to_severity(record.levelno)
    body_text = mask_secrets(record.getMessage())
    attrs = _extract_record_attributes(record)

    ctx = get_current_span_context() or {}
    trace_id_hex = getattr(record, "trace_id", None) or ctx.get("trace_id") or ""
    span_id_hex = getattr(record, "span_id", None) or ctx.get("span_id") or ""

    return LogRecord(
        timestamp=created_nano,
        observed_timestamp=now_nano,
        context=_context_with_span(_parse_hex_id(trace_id_hex), _parse_hex_id(span_id_hex)),
        severity_text=sev_txt,
        severity_number=SeverityNumber(sev_num),
        body=body_text,
        attributes=attrs,
    )


def _resolve_exporter(
    configured: Callable[[Any], None] | None,
) -> Callable[[Any], None] | None:
    """Resolve active log exporter callable."""
    if configured is not None:
        return configured
    import devops_cli.telemetry.tracer as tr

    if tr._GLOBAL_TRACER is None or not tr._GLOBAL_TRACER.enabled:
        return None
    return tr._GLOBAL_TRACER.export_log_record


_JOB_RESULT_LOGGER: Final[str] = "devops_cli.roadmap.job_result"
# The loggers whose INFO records are events that the export keeps: the result line of a roadmap
# job, the record of a command that reported its own failure (#8408) and the record of a usage
# error (#8410) and the record of a changed `devops-cli-config` (#8410).
_INFO_EVENT_LOGGERS: Final[frozenset[str]] = frozenset(
    {
        _JOB_RESULT_LOGGER,
        CONST_COMMAND_RESULT_LOGGER,
        USAGE_ERROR_LOGGER,
        CONST_K8S_CONFIGMAP_CHANGED_LOGGER,
    }
)


class OTelLoggingHandler(logging.Handler):
    """Logging handler that translates LogRecords into OTel SDK `LogRecord`s and exports them.
    Its filter names the current repository on each record, as the JSON handler does (#11757)."""

    def __init__(
        self,
        level: int = logging.WARNING,
        exporter: Callable[[Any], None] | None = None,
    ) -> None:
        super().__init__(level)
        self._min_level = self.level
        self.level = min(self._min_level, logging.INFO)
        self._exporter = exporter
        self.addFilter(RepoContextFilter())

    @override
    def setLevel(self, level: int | str) -> None:
        """Set the handler's minimum logging level."""
        super().setLevel(level)
        self._min_level = self.level
        self.level = min(self._min_level, logging.INFO)

    @override
    def emit(self, record: logging.LogRecord) -> None:
        """Translate a LogRecord to an OTLP log record and queue it for export."""
        threshold = logging.INFO if record.name in _INFO_EVENT_LOGGERS else self._min_level
        if record.levelno < threshold:
            return
        if getattr(_LOG_RECURSION_GUARD, "active", False):
            return
        if record.name.startswith("devops_cli.telemetry"):
            return

        exporter = _resolve_exporter(self._exporter)
        if exporter is None:
            return

        _LOG_RECURSION_GUARD.active = True
        try:
            entry = _build_log_entry(record)
            exporter(entry)
        finally:
            _LOG_RECURSION_GUARD.active = False


_TELEMETRY_LOGGER: Final[str] = "devops_cli.telemetry"


class _TelemetryLastResortHandler(logging.Handler):
    """Print a record of `devops_cli.telemetry` where `logging.lastResort` would.

    The bridge drops these records, so that a failed export cannot log into itself. A handler of
    the root logger also stops `logging.lastResort`, so with the bridge alone on the root no reader
    got a warning of the telemetry code, such as a full export queue (#8410). When another handler
    of the logger chain, such as the JSON handler of the Service, writes the record, this handler
    writes nothing.
    """

    @override
    def emit(self, record: logging.LogRecord) -> None:
        if logging.lastResort is None or record.levelno < logging.lastResort.level:
            return
        if not self._another_handler_writes(record):
            logging.lastResort.handle(record)

    def _another_handler_writes(self, record: logging.LogRecord) -> bool:
        """Whether a handler of the chain from the logger of `record` up, other than this one, the
        bridge and a null handler, takes the record at its level."""
        current: logging.Logger | None = logging.getLogger(record.name)
        while current is not None:
            for each in current.handlers:
                if (
                    each is not self
                    and not isinstance(
                        each, OTelLoggingHandler | WarningCountHandler | logging.NullHandler
                    )
                    and record.levelno >= each.level
                ):
                    return True
            current = current.parent if current.propagate else None
        return False


# The records at WARNING that the run of this context has logged, in one cell that the handler
# adds to. None outside a run (#10631).
_RUN_WARNINGS: ContextVar[list[int] | None] = ContextVar("devops_run_warnings", default=None)


class WarningCountHandler(logging.Handler):
    """Count the records at WARNING into the run that logs them (#10631).

    A record at ERROR or above does not count: `_log_failed_command` writes the failure of a
    command at ERROR, and the severity of that failure comes from its cause. A record logs in the
    context of its run, so a run counts only its own warnings.
    """

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)

    @override
    def emit(self, record: logging.LogRecord) -> None:
        cell = _RUN_WARNINGS.get()
        if cell is not None and logging.WARNING <= record.levelno < logging.ERROR:
            cell[0] += 1


def _ensure_warning_handler() -> None:
    """Put one `WarningCountHandler` on the root logger."""
    root = logging.getLogger()
    if not any(isinstance(h, WarningCountHandler) for h in root.handlers):
        root.addHandler(WarningCountHandler())


def start_warning_count() -> Token[list[int] | None]:
    """Start to count the warnings of one run in this context. Give the token to
    `end_warning_count` when the run ends."""
    _ensure_warning_handler()
    return _RUN_WARNINGS.set([0])


def warning_count() -> int:
    """The records at WARNING that the run of this context has logged."""
    cell = _RUN_WARNINGS.get()
    return cell[0] if cell is not None else 0


def end_warning_count(token: Token[list[int] | None]) -> None:
    """End the count of the run that `start_warning_count` started."""
    _RUN_WARNINGS.reset(token)


@contextmanager
def counted_warnings() -> Iterator[Callable[[], int]]:
    """Run a block that counts its own warnings. The value is a function that gives the count."""
    token = start_warning_count()
    try:
        yield warning_count
    finally:
        end_warning_count(token)


def attach_otel_logging_handler(
    logger: logging.Logger | None = None,
    handler: OTelLoggingHandler | None = None,
) -> OTelLoggingHandler:
    """Attach OTelLoggingHandler and TraceCorrelationFilter to the specified logger."""
    target = logger or logging.getLogger()
    attach_trace_correlation_filter(target)
    telemetry = logging.getLogger(_TELEMETRY_LOGGER)
    if not any(isinstance(h, _TelemetryLastResortHandler) for h in telemetry.handlers):
        telemetry.addHandler(_TelemetryLastResortHandler())
    for h in target.handlers:
        if isinstance(h, OTelLoggingHandler):
            return h
    inst = handler if handler is not None else OTelLoggingHandler()
    target.addHandler(inst)
    return inst


def detach_otel_logging_handler(logger: logging.Logger | None = None) -> None:
    """Detach OTelLoggingHandler from the specified logger."""
    target = logger or logging.getLogger()
    for h in list(target.handlers):
        if isinstance(h, OTelLoggingHandler):
            target.removeHandler(h)
