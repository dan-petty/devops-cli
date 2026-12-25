"""The implement prompt keeps the agent off the whole test suite (#8338) and off invented values.

The runner Job holds 16Gi. One run of the whole suite of devops-cli (`make test`) needs more
than that when a second command runs beside it, so the kernel killed the container `agent` in 6
of 8 Jobs (`class=oom`). The prompt gives the agent its commands, so the prompt is the cause.

An implement Job can also tick a task that needs a live read and write a value that no command
printed (#11561). The pull request then states a false cause, and its checks pass. The prompt
therefore forbids an unmeasured value and tells the agent to stop on an unreachable service.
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


def _plain_prompt() -> str:
    return " ".join(load_task_prompt(PROMPT).split())


def test_the_prompt_forbids_an_unmeasured_value_date_or_command_output() -> None:
    """#11561: the agent wrote two totals and 15 values that no command of the run printed."""
    rule = (
        "Write no measured value, no date and no command output that no command of this run "
        "printed and that the task text does not give."
    )

    assert rule in _plain_prompt(), f"missing rule: {rule}"


def test_the_prompt_tells_the_agent_to_write_only_a_printed_or_given_value() -> None:
    rule = "Write only a value that a command of this run printed or that the task text gives."

    assert rule in _plain_prompt(), f"missing rule: {rule}"


def test_the_prompt_leaves_the_box_empty_and_skips_archive_on_an_unreachable_service() -> None:
    """The publish step refuses a draft with an unticked box, so the empty box stops the run."""
    rule = (
        "When a task needs a service that the pod cannot reach, leave its task box empty, "
        "do not archive the change, and name the command and its error in your last message."
    )

    assert rule in _plain_prompt(), f"missing rule: {rule}"


def test_the_prompt_points_the_tick_rule_at_the_unreachable_service_rule() -> None:
    assert "stays unticked" in _step(5), "missing rule: step 5 names no task that stays unticked"
