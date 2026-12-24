"""The result lines that the roadmap jobs logged in a test (#4845)."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING

from devops_cli.roadmap import job_result
from devops_cli.roadmap.job_result import LINE_PREFIX

if TYPE_CHECKING:
    import pytest


class _ResultLines(logging.Handler):
    """The text of each `roadmap job result` record, in order."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.getMessage().startswith(LINE_PREFIX):
            self.lines.append(record.getMessage())


@contextmanager
def logged_result_lines() -> Iterator[list[str]]:
    """Each `roadmap job result` line that the block logs, in order, on stderr or not."""
    handler = _ResultLines()
    logger = logging.getLogger(job_result.__name__)
    logger.addHandler(handler)
    try:
        yield handler.lines
    finally:
        logger.removeHandler(handler)


def result_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Each `roadmap job result` line that `caplog` holds, in order."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.getMessage().startswith(LINE_PREFIX)
    ]


def result_fields(caplog: pytest.LogCaptureFixture) -> list[dict[str, str]]:
    """The fields of each `roadmap job result` line that `caplog` holds, in order, by name. The
    version, which each line ends with, is left out."""
    fields = [
        dict(field.split("=", 1) for field in line.removeprefix(LINE_PREFIX).split())
        for line in result_lines(caplog)
    ]
    for each in fields:
        each.pop("version")
    return fields


def stderr_result_lines(stderr: str) -> list[str]:
    """Each `roadmap job result` line that a command wrote to `stderr` as a JSON log line inside
    `job_lines_to_stderr`, in order."""
    lines: list[str] = []
    for text in stderr.splitlines():
        try:
            record = json.loads(text)
        except ValueError:
            continue
        message = record.get("message", "") if isinstance(record, dict) else ""
        if message.startswith(LINE_PREFIX):
            lines.append(message)
    return lines


def stderr_result_fields(stderr: str) -> list[dict[str, str]]:
    """The fields of each line of `stderr_result_lines`, by name, with no version (#8889)."""
    fields: list[dict[str, str]] = []
    for text in stderr_result_lines(stderr):
        line = dict(field.split("=", 1) for field in text.removeprefix(LINE_PREFIX).split())
        line.pop("version")
        fields.append(line)
    return fields
