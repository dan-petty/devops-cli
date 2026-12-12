"""The result lines that the roadmap jobs logged in a test (#4845)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from devops_cli.roadmap.job_result import LINE_PREFIX

if TYPE_CHECKING:
    import pytest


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


def stderr_result_fields(stderr: str) -> list[dict[str, str]]:
    """The fields of each `roadmap job result` line that a command wrote to `stderr` as a JSON log
    line inside `job_lines_to_stderr`, in order, by name, with no version (#8889)."""
    fields: list[dict[str, str]] = []
    for text in stderr.splitlines():
        try:
            record = json.loads(text)
        except ValueError:
            continue
        message = record.get("message", "") if isinstance(record, dict) else ""
        if message.startswith(LINE_PREFIX):
            line = dict(field.split("=", 1) for field in message.removeprefix(LINE_PREFIX).split())
            line.pop("version")
            fields.append(line)
    return fields
