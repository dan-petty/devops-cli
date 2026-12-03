"""Unit tests for OpenTelemetry log correlation filter and bridge."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

if TYPE_CHECKING:
    from tests.support.fakes.otlp import FakeCollector

from devops_cli.telemetry.logging_bridge import (
    OTelLoggingHandler,
    TraceCorrelationFilter,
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
    sent_records: list[dict[str, Any]] = []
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
    assert log_rec["severityNumber"] == 13
    assert log_rec["severityText"] == "WARN"
    assert log_rec["body"] == {"stringValue": "Warning event: disk high"}
    assert log_rec["traceId"] == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert log_rec["spanId"] == "00f067aa0ba902b7"
    attrs = {a["key"]: a["value"] for a in log_rec["attributes"]}
    assert attrs["log.logger"] == {"stringValue": "test.component"}
    assert attrs["code.function"] == {"stringValue": "run_check"}
    assert attrs["code.lineno"] == {"intValue": "42"}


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
    sent_records: list[dict[str, Any]] = []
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
    assert log_rec["severityNumber"] == 17
    assert log_rec["severityText"] == "ERROR"
    body_text = log_rec["body"]["stringValue"]
    assert FAKE_GITHUB_TOKEN not in body_text
    assert "<masked-github-token>" in body_text

    attr_keys = [a["key"] for a in log_rec["attributes"]]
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
    sent_records: list[dict[str, Any]] = []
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
    assert sent_records[0]["severityText"] == "INFO"
    assert "roadmap job result: job=stage" in sent_records[0]["body"]["stringValue"]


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
