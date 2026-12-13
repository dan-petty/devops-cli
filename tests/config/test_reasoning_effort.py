"""A reasoning effort setting refuses a value that is not a level of the gateway (#9465).

`ai.reasoning_effort` and each `ai.tasks.<task>.reasoning_effort` were free text, and the bridge
cast the text to `ReasoningEffort` with no check. A value such as `lwo` therefore loaded and
reached each gateway request of the task. The two fields now take a `Literal` of the levels of
`openai.types.shared.ReasoningEffort`, so the settings refuse the value when they load, and the
error names the dotted key.
"""

from __future__ import annotations

from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from devops_cli.config.settings import (
    AIReasoningEffort,
    Settings,
    load_settings,
    reset_settings_cache,
)
from devops_cli.exceptions import ConfigurationError

_LEVELS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
_UNKNOWN = "lwo"
_WITH_GLOBAL = """\
ai:
  reasoning_effort: lwo
"""
_WITH_TASK = """\
ai:
  tasks:
    refine:
      reasoning_effort: lwo
"""


def _refused(settings: dict[str, object]) -> ValidationError:
    """The validation error that the settings give for `settings`."""
    with pytest.raises(ValidationError) as raised:
        Settings.model_validate(settings)
    return raised.value


def test_an_unknown_global_reasoning_effort_is_refused() -> None:
    """Verify the global setting refuses `lwo`, and the error names the key and the levels."""
    error = _refused({"ai": {"reasoning_effort": _UNKNOWN}})

    message = str(error)
    assert (
        [item["loc"] for item in error.errors()],
        all(level in message for level in _LEVELS),
    ) == ([("ai", "reasoning_effort")], True)


def test_an_unknown_task_reasoning_effort_is_refused() -> None:
    """Verify a task setting refuses `lwo`, and the error names the key and the levels."""
    error = _refused({"ai": {"tasks": {"refine": {"reasoning_effort": _UNKNOWN}}}})

    message = str(error)
    assert (
        [item["loc"] for item in error.errors()],
        all(level in message for level in _LEVELS),
    ) == ([("ai", "tasks", "refine", "reasoning_effort")], True)


@pytest.mark.parametrize(
    ("key", "text"),
    [
        ("ai.reasoning_effort", _WITH_GLOBAL),
        ("ai.tasks.refine.reasoning_effort", _WITH_TASK),
    ],
)
def test_a_config_file_with_an_unknown_reasoning_effort_names_the_key(
    isolate_devops_cli_config: Path, key: str, text: str
) -> None:
    """Verify the settings of a config file refuse the value, and the error names its key."""
    isolate_devops_cli_config.write_text(text, encoding="utf-8")
    reset_settings_cache()

    with pytest.raises(ConfigurationError) as raised:
        load_settings()

    assert (raised.value.key, key in str(raised.value)) == (key, True)


def test_the_accepted_levels_are_the_members_of_the_sdk_type() -> None:
    """Verify the local literal holds exactly the levels of `openai.types.shared.ReasoningEffort`,
    so a member that the SDK adds or removes fails this test (#9465)."""
    from openai.types.shared import ReasoningEffort

    sdk_levels = get_args(get_args(ReasoningEffort)[0])

    assert set(get_args(AIReasoningEffort)) == set(sdk_levels)
