"""Unit tests for OpenTelemetry log correlation filter and bridge."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest

if TYPE_CHECKING:
    from tests.support.fakes.otlp import FakeCollector

from devops_cli.telemetry.logging_bridge import (
    OTelLoggingHandler,
    TraceCorrelationFilter,
    attach_otel_logging_handler,
    attach_trace_correlation_filter,
    get_current_trace_correlation,
)

# A token of the form of a GitHub token, built from parts so that no secret scan reads it as one.
FAKE_GITHUB_TOKEN = "ghp_" + "1234567890" * 3 + "123456"


def test_trace_correlation_filter_no_context() -> None:
    filt = TraceCorrelationFilter()
    record = logging.LogRecord("test", logging.INFO, "test.py", 10, "Test message", (), None)
    assert filt.filter(record) is True
    assert getattr(record, "trace_id", None) == ""
    assert getattr(record, "span_id", None) == ""


@patch("devops_cli.telemetry.logging_bridge.get_current_span_context")
def test_trace_correlation_filter_with_context(mock_ctx: MagicMock) -> None:
    mock_ctx.return_value = {
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
    }
    filt = TraceCorrelationFilter()
    record = logging.LogRecord("test", logging.INFO, "test.py", 10, "Test message", (), None)
    assert filt.filter(record) is True
    assert getattr(record, "trace_id") == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert getattr(record, "span_id") == "00f067aa0ba902b7"


@patch("devops_cli.telemetry.logging_bridge.get_current_span_context")
def test_get_current_trace_correlation(mock_ctx: MagicMock) -> None:
    mock_ctx.return_value = {"trace_id": "123", "span_id": "456"}
    res = get_current_trace_correlation()
    assert res == {"trace_id": "123", "span_id": "456"}


def test_attach_trace_correlation_filter() -> None:
    test_logger = logging.getLogger("test_logger_unique")
    attach_trace_correlation_filter(test_logger)
    assert any(isinstance(f, TraceCorrelationFilter) for f in test_logger.filters)
    # Double attach is idempotent
    attach_trace_correlation_filter(test_logger)
    count = sum(1 for f in test_logger.filters if isinstance(f, TraceCorrelationFilter))
    assert count == 1


def test_otel_logging_handler_formats_otlp_log_record() -> None:
    sent_records: list[Any] = []
    exporter = MagicMock(side_effect=lambda record: sent_records.append(record))
    handler = OTelLoggingHandler(exporter=exporter)
    handler.setLevel(logging.WARNING)

    record = logging.LogRecord(
        name="test.component",
        level=logging.WARNING,
        pathname="/workspace/src/foo.py",
        lineno=42,
        msg="Warning event: %s",
        args=("disk high",),
        exc_info=None,
        func="run_check",
    )
    record.trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    record.span_id = "00f067aa0ba902b7"

    handler.emit(record)

    assert len(sent_records) == 1
    log_rec = sent_records[0]
    assert log_rec.severity_number.value == 13
    assert log_rec.severity_text == "WARN"
    assert log_rec.body == "Warning event: disk high"
    assert format(log_rec.trace_id, "032x") == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert format(log_rec.span_id, "016x") == "00f067aa0ba902b7"
    attrs = dict(log_rec.attributes or {})
    assert attrs["log.logger"] == "test.component"
    assert attrs["code.function"] == "run_check"
    assert attrs["code.lineno"] == 42


@pytest.mark.parametrize(
    ("trace_id", "span_id", "flags"),
    [
        ("4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7", 1),
        ("4bf92f3577b34da6a3ce929d0e0e4736", "", 1),
        ("", "", 0),
    ],
    ids=["trace-and-span", "trace-only", "no-span"],
)
def test_the_log_entry_holds_its_span_in_the_context(
    trace_id: str, span_id: str, flags: int
) -> None:
    """opentelemetry-api 1.46 takes the ids of a log record from its context only (#11811)."""
    from opentelemetry.trace import get_current_span

    entries: list[Any] = []
    record = logging.LogRecord("test", logging.WARNING, "test.py", 10, "message", (), None)
    record.trace_id = trace_id
    record.span_id = span_id

    OTelLoggingHandler(exporter=entries.append).emit(record)

    span = get_current_span(entries[0].context).get_span_context()
    expected = (int(trace_id or "0", 16), int(span_id or "0", 16), flags)
    assert (span.trace_id, span.span_id, span.trace_flags) == expected
    assert (entries[0].trace_id, entries[0].span_id, entries[0].trace_flags) == expected


def test_otel_logging_handler_filters_below_warning() -> None:
    sent_records: list[dict[str, Any]] = []
    exporter = MagicMock(side_effect=lambda record: sent_records.append(record))
    handler = OTelLoggingHandler(exporter=exporter)

    info_record = logging.LogRecord("test", logging.INFO, "test.py", 10, "info message", (), None)
    debug_record = logging.LogRecord(
        "test", logging.DEBUG, "test.py", 10, "debug message", (), None
    )

    handler.handle(info_record)
    handler.handle(debug_record)

    assert len(sent_records) == 0


def test_otel_logging_handler_masks_secrets_and_omits_prompt_reply() -> None:
    sent_records: list[Any] = []
    exporter = MagicMock(side_effect=lambda record: sent_records.append(record))
    handler = OTelLoggingHandler(exporter=exporter)

    record = logging.LogRecord(
        name="test.ai",
        level=logging.ERROR,
        pathname="ai.py",
        lineno=100,
        msg=f"Failed with key: {FAKE_GITHUB_TOKEN}",
        args=(),
        exc_info=None,
    )
    setattr(record, "gen_ai.prompt", "Secret prompt text")
    setattr(record, "prompt", "User prompt")
    setattr(record, "reply", "AI completion")

    handler.emit(record)

    assert len(sent_records) == 1
    log_rec = sent_records[0]
    assert log_rec.severity_number.value == 17
    assert log_rec.severity_text == "ERROR"
    body_text = str(log_rec.body)
    assert FAKE_GITHUB_TOKEN not in body_text
    assert "<masked-github-token>" in body_text

    attr_keys = list((log_rec.attributes or {}).keys())
    assert "gen_ai.prompt" not in attr_keys
    assert "prompt" not in attr_keys
    assert "reply" not in attr_keys


def test_otel_logging_handler_prevents_telemetry_recursion() -> None:
    sent_records: list[dict[str, Any]] = []
    exporter = MagicMock(side_effect=lambda record: sent_records.append(record))
    handler = OTelLoggingHandler(exporter=exporter)

    record = logging.LogRecord(
        name="devops_cli.telemetry.tracer",
        level=logging.WARNING,
        pathname="tracer.py",
        lineno=50,
        msg="Internal telemetry warning",
        args=(),
        exc_info=None,
    )

    handler.emit(record)
    assert len(sent_records) == 0


def test_otel_logging_handler_exports_job_result_at_info() -> None:
    """OTelLoggingHandler exports devops_cli.roadmap.job_result records at INFO."""
    sent_records: list[Any] = []
    exporter = MagicMock(side_effect=lambda record: sent_records.append(record))
    handler = OTelLoggingHandler(exporter=exporter)

    record = logging.LogRecord(
        name="devops_cli.roadmap.job_result",
        level=logging.INFO,
        pathname="job_result.py",
        lineno=100,
        msg="roadmap job result: job=stage result=staged",
        args=(),
        exc_info=None,
    )
    handler.handle(record)
    assert len(sent_records) == 1
    assert sent_records[0].severity_text == "INFO"
    assert "roadmap job result: job=stage" in str(sent_records[0].body)


def test_job_result_line_exported_when_root_logger_at_warning(otlp: FakeCollector) -> None:
    """A test with the root logger at WARNING finds the result line on the handler and in the OTLP export."""
    from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
    from devops_cli.telemetry.tracer import get_tracer, reset_tracer

    reset_tracer()
    get_tracer()

    root = logging.getLogger()
    original_level = root.level
    root.setLevel(logging.WARNING)
    try:
        log_job_result(
            RoadmapJob.STAGE,
            repo="owner/repo",
            item=123,
            result="staged",
            counts={"plan_calls": 1},
        )
        records = otlp.log_records
        assert len(records) == 1
        assert "roadmap job result: job=stage" in records[0]["body"]["stringValue"]
        assert records[0]["severityText"] == "INFO"
    finally:
        root.setLevel(original_level)


def test_other_info_records_not_exported_when_root_logger_at_warning(
    otlp: FakeCollector,
) -> None:
    """A test finds that another INFO record does not go to the OTLP export."""
    from devops_cli.telemetry.tracer import get_tracer, reset_tracer

    reset_tracer()
    get_tracer()

    root = logging.getLogger()
    original_level = root.level
    root.setLevel(logging.WARNING)
    other_logger = logging.getLogger("devops_cli.other_module")
    other_logger.setLevel(logging.INFO)
    try:
        other_logger.info("This is an info record from another logger")
        assert otlp.log_records == []
    finally:
        root.setLevel(original_level)


def _bridge_on_a_bare_root(monkeypatch: pytest.MonkeyPatch, *others: logging.Handler) -> None:
    """Put the bridge and `others` on a root logger that holds no other handler, as in the CLI."""
    root = logging.getLogger()
    monkeypatch.setattr(root, "handlers", list(others))
    monkeypatch.setattr(root, "filters", [])
    monkeypatch.setattr(logging.getLogger("devops_cli.telemetry"), "handlers", [])
    attach_otel_logging_handler(root, OTelLoggingHandler(exporter=MagicMock()))


def test_a_telemetry_warning_reaches_stderr_when_only_the_bridge_is_on_the_root(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The bridge drops each record of `devops_cli.telemetry`, and a handler on the root stops
    `logging.lastResort`: with no other reader, a warning of the telemetry code was lost (#8410)."""
    _bridge_on_a_bare_root(monkeypatch)

    logging.getLogger("devops_cli.telemetry.tracer").warning("The OTel export queue is full")

    assert capsys.readouterr().err == "The OTel export queue is full\n"


def test_a_telemetry_warning_is_not_printed_twice_when_a_handler_of_the_root_writes_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    kept = logging.Handler()
    seen: list[str] = []
    kept.emit = lambda record: seen.append(record.getMessage())  # type: ignore[method-assign]
    _bridge_on_a_bare_root(monkeypatch, kept)

    logging.getLogger("devops_cli.telemetry.tracer").warning("The OTel export queue is full")

    assert (capsys.readouterr().err, seen) == ("", ["The OTel export queue is full"])


def test_a_telemetry_warning_is_printed_when_the_handler_of_the_root_takes_only_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A handler that drops the record at its own level does not write it, so the fallback must."""
    kept = logging.Handler(level=logging.ERROR)
    seen: list[str] = []
    kept.emit = lambda record: seen.append(record.getMessage())  # type: ignore[method-assign]
    _bridge_on_a_bare_root(monkeypatch, kept)

    logging.getLogger("devops_cli.telemetry.tracer").warning("The OTel export queue is full")

    assert (capsys.readouterr().err, seen) == ("The OTel export queue is full\n", [])


def test_the_fallback_is_attached_when_the_bridge_is_already_on_the_logger(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = logging.getLogger()
    bridge = OTelLoggingHandler(exporter=MagicMock())
    monkeypatch.setattr(root, "handlers", [bridge])
    monkeypatch.setattr(root, "filters", [])
    telemetry = logging.getLogger("devops_cli.telemetry")
    monkeypatch.setattr(telemetry, "handlers", [])

    attach_otel_logging_handler(root)
    attach_otel_logging_handler(root)

    assert [type(h).__name__ for h in telemetry.handlers] == ["_TelemetryLastResortHandler"]


def test_a_telemetry_warning_inside_job_lines_to_stderr_has_level_and_time(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Inside `job_lines_to_stderr`, telemetry last-resort warnings write JSON with level and time
    (#8573), and `logging.lastResort` is restored afterward."""
    import json

    from devops_cli.roadmap.job_result import job_lines_to_stderr

    before = logging.lastResort
    _bridge_on_a_bare_root(monkeypatch)

    with job_lines_to_stderr():
        logging.getLogger("devops_cli.telemetry.tracer").warning("The OTel export queue is full")

    (line,) = capsys.readouterr().err.splitlines()
    record = json.loads(line)
    assert (
        logging.lastResort is before,
        record["level"],
        bool(record["time"]),
        record["logger"],
        record["message"],
    ) == (
        True,
        "WARNING",
        True,
        "devops_cli.telemetry.tracer",
        "The OTel export queue is full",
    )
