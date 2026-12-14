"""Settings for `roadmap.split.mode` (#8629, ADR 0021 rule 5)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError

from devops_cli.config.settings import RoadmapSplitConfig, Settings, load_settings


def test_default_split_mode_is_plan(config: Callable[..., Path]) -> None:
    """With no `roadmap.split.mode` value, the mode defaults to `plan`."""
    config()

    assert RoadmapSplitConfig().mode == "plan"
    assert load_settings().roadmap.split.mode == "plan"


@pytest.mark.parametrize("mode", ["off", "plan", "on"])
def test_valid_split_modes_load(config: Callable[..., Path], mode: str) -> None:
    """Each of `off`, `plan` and `on` loads cleanly."""
    config(roadmap={"split": {"mode": mode}})

    assert load_settings().roadmap.split.mode == mode


def test_unknown_split_mode_fails_settings_load() -> None:
    """A value other than `off`, `plan` or `on` fails settings validation."""
    with pytest.raises(ValidationError, match=r"off.*plan.*on"):
        Settings(roadmap={"split": {"mode": "sometimes"}})
