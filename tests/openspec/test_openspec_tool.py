"""How the OpenSpec runner and the archive fail when the tool itself does: it exits non-zero or runs
past its timeout (#1844). A recording of the real tool holds none of these, so the fake is told to
answer them."""

from __future__ import annotations

import pytest

from devops_cli.exceptions import ToolExecutionError
from devops_cli.openspec.archive import archive_change
from devops_cli.openspec.tool import isolated_openspec
from tests.support.fakes.openspec import OpenSpecFake


def test_a_setting_the_tool_refuses_stops_the_run_with_the_command_and_its_reason(
    openspec_fake: OpenSpecFake,
) -> None:
    """The isolated configuration is the ground of every run: without it nothing else is read."""
    tree = openspec_fake.tree("empty")
    openspec_fake.script(("config", "set", "profile", "custom"), 2, stderr="unknown setting")

    with pytest.raises(ToolExecutionError) as refused, isolated_openspec(tree):
        pass

    assert (refused.value.exit_code, refused.value.message, len(openspec_fake.calls)) == (
        1,
        "openspec config set profile custom failed with exit code 2: unknown setting",
        2,
    )


def test_a_command_that_runs_past_its_timeout_is_stopped_and_named(
    openspec_fake: OpenSpecFake,
) -> None:
    """An earlier release hung `validate --all` under pre-commit: the archive names the command and
    the bound rather than waiting."""
    tree = openspec_fake.tree("archive-adds-a-spec")
    openspec_fake.hang(("validate", "--all", "--strict"))

    with pytest.raises(ToolExecutionError) as hung, isolated_openspec(tree) as tool:
        archive_change(tool, tree, "1930-export-widgets")

    assert hung.value.message == (
        "openspec validate --all --strict ran past its 120s timeout and was stopped."
    )
