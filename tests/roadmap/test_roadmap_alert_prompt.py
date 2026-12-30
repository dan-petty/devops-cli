"""The prompt of an alert investigation names where a failed row writes its error (#12215)."""

from __future__ import annotations

import re

import pytest

from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.lang import MESSAGES

_ROW_QUERY = re.compile(
    r'\{service_name=~"roadmap-sweep\|roadmap-metrics"\} \|~ "(?P<pattern>[^"]+)"'
)


def _row_pattern() -> str:
    found = _ROW_QUERY.search(load_task_prompt("roadmap_alert.md"))
    assert found is not None
    return found["pattern"]


@pytest.mark.parametrize("part", ["watch of example/app", "row stage of example/app"])
@pytest.mark.parametrize(
    "message",
    [MESSAGES.roadmap.run_part_failed, MESSAGES.roadmap.run_part_ended_run],
    ids=["failed", "ended"],
)
def test_the_query_of_the_prompt_finds_the_error_of_a_row(message: str, part: str) -> None:
    line = message.format(part=part, error="GitHub gave HTTP 502")

    assert re.search(_row_pattern(), line) is not None


def test_the_query_of_the_prompt_leaves_out_other_lines() -> None:
    assert re.search(_row_pattern(), "The sweep of example/app starts") is None


def test_the_prompt_says_that_ci_infra_is_the_default_class() -> None:
    assert "`ci_infra` is the default" in load_task_prompt("roadmap_alert.md")
