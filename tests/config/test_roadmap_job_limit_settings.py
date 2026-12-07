"""The limits that end an attempt of the stage and implement jobs are settings (#5440).

Each limit was a constant, so a person could not change it without a release. Now each one is a
setting of its job section, with the old constant as its default, so the behavior with no
configuration does not change. The settings load refuses a value above 4 times the default, with
the name of the setting, and it refuses a pair of values that breaks the order of an inner limit
and its outer limit.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.settings import Settings, load_settings, setting_default
from devops_cli.exceptions import ConfigurationError

# Each new setting and the value of the constant that it replaces.
OLD_VALUES: dict[str, int] = {
    "roadmap.stage.plan_defect_limit": 3,
    "roadmap.implement.max_requests": 500,
    "roadmap.implement.max_tool_calls": 1500,
    "roadmap.finding_issues.issue_limit": 3,
    "roadmap.finding_issues.weekly_issue_limit": 10,
    "roadmap.finding_issues.findings_limit": 20,
}
# The highest value of each setting: 4 times its default.
CEILINGS: dict[str, int] = {
    **{path: 4 * value for path, value in OLD_VALUES.items()},
}


def _value(settings: Settings, path: str) -> Any:
    found: Any = settings
    for part in path.split("."):
        found = getattr(found, part)
    return found


def _nested(values: dict[str, int]) -> dict[str, Any]:
    """The config sections that set each dotted path of `values`."""
    tree: dict[str, Any] = {}
    for path, value in values.items():
        *sections, leaf = path.split(".")
        node = tree
        for section in sections:
            node = node.setdefault(section, {})
        node[leaf] = value
    return tree


@pytest.mark.parametrize("path", sorted(OLD_VALUES))
def test_each_new_setting_has_the_old_constant_as_its_default(path: str) -> None:
    assert (setting_default(path), _value(load_settings(), path)) == (
        OLD_VALUES[path],
        OLD_VALUES[path],
    )


def test_every_setting_loads_at_its_ceiling(config: Callable[..., Path]) -> None:
    config(_nested(CEILINGS))

    settings = load_settings()

    assert {path: _value(settings, path) for path in CEILINGS} == CEILINGS


@pytest.mark.parametrize("path", sorted(CEILINGS))
def test_a_value_above_the_ceiling_is_refused_with_the_name_of_the_setting(
    config: Callable[..., Path], path: str
) -> None:
    config(_nested({path: CEILINGS[path] + 1}))

    with pytest.raises(ConfigurationError) as refused:
        load_settings()

    assert path in str(refused.value)


def test_the_live_doubled_values_load(config: Callable[..., Path]) -> None:
    """The doubled values that the owner set on 2026-11-13 pass the order checks."""
    doubled = {path: 2 * value for path, value in OLD_VALUES.items()}
    config(_nested(doubled))

    settings = load_settings()

    assert {path: _value(settings, path) for path in doubled} == doubled


def test_the_implement_settings_hold_no_refusal_count(config: Callable[..., Path]) -> None:
    """Group 9 (#6527): the three refusal settings are gone and unknown keys still load."""
    config(
        roadmap={
            "implement": {
                "max_refusals": 30,
                "max_consecutive_refusals": 3,
                "extension_max_refused": 3,
            }
        }
    )

    implement = load_settings().roadmap.implement

    assert not hasattr(implement, "max_refusals")
    assert not hasattr(implement, "max_consecutive_refusals")
    assert not hasattr(implement, "extension_max_refused")
