"""The implement prompt keeps the agent off the whole test suite (#8338).

The runner Job holds 16Gi. One run of the whole suite of devops-cli (`make test`) needs more
than that when a second command runs beside it, so the kernel killed the container `agent` in 6
of 8 Jobs (`class=oom`). The prompt gives the agent its commands, so the prompt is the cause.
"""

from __future__ import annotations

import re

from devops_cli.ai.task_loader import load_task_prompt

PROMPT = "roadmap_implement.md"
# A target that runs a whole suite or a whole tree of checks, not a part of it.
WHOLE_TARGETS = ("make test", "make lint")


def _step(number: int) -> str:
    text = load_task_prompt(PROMPT)
    match = re.search(rf"^{number}\. .*?(?=^\d+\. |^## )", text, re.MULTILINE | re.DOTALL)
    assert match is not None
    return match.group(0)


def test_the_prompt_names_no_whole_suite_target_as_a_command_to_run() -> None:
    step = _step(4)

    assert [target for target in WHOLE_TARGETS if f"`{target}`" in step] == []


def test_the_prompt_tells_the_agent_to_run_the_narrowest_covering_command() -> None:
    step = _step(4)

    assert "narrowest" in step
    assert "whole" in step


def test_the_prompt_leaves_the_whole_suite_to_the_checks_of_the_pull_request() -> None:
    step = _step(4)

    assert "pull request" in step
