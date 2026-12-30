"""The setting `roadmap.fix_checks.soft_cap_rounds`: the soft cap of the step fix-checks (#9492)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from devops_cli.config.settings import load_settings
from devops_cli.exceptions import ConfigurationError


def test_a_value_of_0_is_refused(config: Callable[..., Any]) -> None:
    config({"roadmap": {"fix_checks": {"soft_cap_rounds": 0}}})

    with pytest.raises(ConfigurationError, match=r"roadmap\.fix_checks\.soft_cap_rounds"):
        load_settings()


def test_the_variable_sets_the_value(
    config: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS", "4")
    config()

    assert load_settings().roadmap.fix_checks.soft_cap_rounds == 4
