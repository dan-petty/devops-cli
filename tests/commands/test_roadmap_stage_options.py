"""`devops roadmap stage` runs one phase of the stage Job of one item (#8039): it takes the item
with `--job-item` and the phase with `--phase prepare|agent|publish` and `--work`, and it has no
round mode and no phase `all`."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

Cli = Callable[..., Any]

REMOVED = ("--item", "--filter", "--limit", "--step-tokens", "--dry-run", "--plan", "--why")
KEPT = ("--repo", "--job-item", "--confirm", "--phase", "--work", "--source")


def test_the_command_lists_only_the_options_of_a_phase(cli: Cli) -> None:
    result = cli("roadmap", "stage", "--help")

    assert result.exit_code == 0, result.output
    options = {word for word in result.output.split() if word.startswith("--")}
    assert (set(KEPT) <= options, options & set(REMOVED)) == (True, set())


@pytest.mark.parametrize(
    "args",
    [
        pytest.param(("--item", "1", "--confirm"), id="round-item"),
        pytest.param(("--filter", "status=ready", "--confirm"), id="round-filter"),
        pytest.param(("--plan",), id="round-plan"),
        pytest.param(("--job-item", "1", "--confirm", "--phase", "all"), id="phase-all"),
    ],
)
def test_the_round_mode_and_the_phase_all_are_gone(cli: Cli, args: tuple[str, ...]) -> None:
    result = cli("roadmap", "stage", "--repo", "example/project", *args)

    assert result.exit_code == 2, result.output


def test_a_job_item_with_no_phase_is_refused(cli: Cli) -> None:
    result = cli("roadmap", "stage", "--repo", "example/project", "--job-item", "1", "--confirm")

    assert result.exit_code != 0, result.output
    assert "--phase" in result.output
