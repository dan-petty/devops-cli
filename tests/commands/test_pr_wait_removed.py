"""Verify that the removed `wait` path under `pr` and `gh pr` is rejected (#5458)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from devops_cli.main import app

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessFake

runner = CliRunner()


@pytest.mark.parametrize("argv", [["pr", "wait", "1"], ["gh", "pr", "wait", "1"]])
def test_pr_wait_path_is_removed(argv: list[str], process_fake: ProcessFake) -> None:
    """`devops pr wait` and `devops gh pr wait` fail as unknown commands with exit code 2."""
    result = runner.invoke(app, argv)

    assert result.exit_code == 2
    assert "No such command 'wait'" in result.output
    assert process_fake.calls == []


def test_pr_monitor_help_remains_available() -> None:
    """`devops pr monitor --help` remains registered after removing `pr wait`."""
    result = runner.invoke(app, ["pr", "monitor", "--help"])

    assert result.exit_code == 0
    assert "monitor" in result.output.lower()
