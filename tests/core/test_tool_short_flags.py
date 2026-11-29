"""Tests for tool short-flag collision detection and wrapper command alignment (#5229)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import click
import pytest

from devops_cli.core.command_resolver import module_click_command
from devops_cli.core.tool_short_flags import (
    TOOL_SHORT_FLAGS,
    WRAPPER_TOOL_SPECS,
    WrapperToolSpec,
    check_command_short_flag_collisions,
    find_short_flag_collisions,
)

Cli = Callable[..., Any]


def _click_param_opts(module_path: str, subcommand: str, param_name: str) -> tuple[str, ...]:
    group = module_click_command(module_path)
    assert group is not None
    cmd = group.commands[subcommand]
    param = next(p for p in cmd.params if p.name == param_name)
    return tuple(param.opts)


def test_tool_short_flags_registry_versions_and_key_mappings() -> None:
    """`TOOL_SHORT_FLAGS` records versions and canonical short flags for all five tools."""
    assert set(TOOL_SHORT_FLAGS) == {"trivy", "pytest", "k6", "stern", "gh"}
    for tool_name, spec in TOOL_SHORT_FLAGS.items():
        assert spec.tool == tool_name
        assert spec.version
        assert spec.short_flags

    assert TOOL_SHORT_FLAGS["trivy"].short_flags["-t"] == "--template"
    assert TOOL_SHORT_FLAGS["trivy"].short_flags["-f"] == "--format"
    assert TOOL_SHORT_FLAGS["pytest"].short_flags["-c"] == "--config-file"
    assert TOOL_SHORT_FLAGS["k6"].short_flags["-s"] == "--stage"
    assert TOOL_SHORT_FLAGS["stern"].short_flags["-t"] == "--timestamps"
    assert TOOL_SHORT_FLAGS["stern"].short_flags["-n"] == "--namespace"
    assert TOOL_SHORT_FLAGS["gh"].short_flags["-l"] == "--label"
    assert TOOL_SHORT_FLAGS["gh"].short_flags["-L"] == "--limit"


@pytest.mark.parametrize(
    ("module_path", "subcommand", "param_name", "long_opt", "removed_short", "kept"),
    [
        ("devops_cli.commands.scan", "trivy", "scan_type", "--type", "-t", ("-s",)),
        ("devops_cli.commands.scan", "trivy", "output_format", "--format", "-f", ("-s",)),
        ("devops_cli.commands.test_cmd", "run", "changed", "--changed", "-c", ("-x", "-v", "-k")),
        (
            "devops_cli.commands.test_cmd",
            "load",
            "summary_export",
            "--summary-export",
            "-s",
            ("-u", "-d"),
        ),
        (
            "devops_cli.commands.k8s",
            "stream-logs",
            "tail",
            "--tail",
            "-t",
            ("-n", "-c", "-f"),
        ),
        (
            "devops_cli.commands.gh",
            "metrics",
            "limit",
            "--limit",
            "-l",
            ("-R", "-m", "-f"),
        ),
    ],
)
def test_wrapper_commands_drop_conflicting_short_flags_and_keep_long_options(
    cli: Cli,
    module_path: str,
    subcommand: str,
    param_name: str,
    long_opt: str,
    removed_short: str,
    kept: tuple[str, ...],
) -> None:
    """Wrapper Click options and `--help` omit conflicting short flags while keeping long names."""
    opts = _click_param_opts(module_path, subcommand, param_name)
    assert long_opt in opts
    assert removed_short not in opts

    # Derive CLI path from command group module suffix (test_cmd -> test).
    group_name = module_path.rsplit(".", 1)[-1].removesuffix("_cmd")
    help_res = cli(group_name, subcommand, "--help")
    assert help_res.exit_code == 0
    assert long_opt in help_res.output
    for kept_short in kept:
        assert kept_short in help_res.output


def test_live_cli_has_no_short_flag_collisions() -> None:
    """The live `devops` CLI command tree passes all short-flag collision checks."""
    assert len(WRAPPER_TOOL_SPECS) >= 5
    assert find_short_flag_collisions() == ()


def test_collision_check_flags_mismatched_and_devops_owned_short_flags() -> None:
    """Mismatched short flags and devops-owned tool short flags both fail checks."""
    # Case 1: stern `-t` bound to `--tail` (stern `-t` is `--timestamps`)
    stern_cmd = click.Command(
        "stream-logs",
        params=[click.Option(["--tail", "-t"], type=int, default=100)],
    )
    stern_wrapper = WrapperToolSpec(
        command_path="devops k8s stream-logs",
        module_path="devops_cli.commands.k8s",
        subcommand="stream-logs",
        tool="stern",
    )
    stern_collisions = check_command_short_flag_collisions(
        stern_cmd, stern_wrapper, TOOL_SHORT_FLAGS["stern"]
    )
    assert len(stern_collisions) == 1
    assert stern_collisions[0].short_flag == "-t"
    assert stern_collisions[0].wrapper_long_option == "--tail"
    assert stern_collisions[0].tool_long_option == "--timestamps"

    # Case 2: trivy `-f` claimed on devops-owned `--format` render flag
    trivy_cmd = click.Command(
        "trivy",
        params=[click.Option(["--format", "-f"], type=str, default="table")],
    )
    trivy_wrapper = WrapperToolSpec(
        command_path="devops scan trivy",
        module_path="devops_cli.commands.scan",
        subcommand="trivy",
        tool="trivy",
        devops_owned_options=frozenset({"--format"}),
    )
    trivy_collisions = check_command_short_flag_collisions(
        trivy_cmd, trivy_wrapper, TOOL_SHORT_FLAGS["trivy"]
    )
    assert len(trivy_collisions) == 1
    assert trivy_collisions[0].short_flag == "-f"
    assert trivy_collisions[0].wrapper_long_option == "--format"


def test_collision_check_allows_aligned_unmapped_and_aliased_short_flags() -> None:
    """Aligned (`stern -n`), tool-unmapped (`stern -f`), and aliased (`pytest -x`) flags pass."""
    stern_cmd = click.Command(
        "stream-logs",
        params=[
            click.Option(["--namespace", "-n"], type=str),
            click.Option(["--container", "-c"], type=str),
            click.Option(["--follow/--no-follow", "-f"], is_flag=True, default=False),
        ],
    )
    stern_wrapper = WrapperToolSpec(
        command_path="devops k8s stream-logs",
        module_path="devops_cli.commands.k8s",
        subcommand="stream-logs",
        tool="stern",
    )
    assert (
        check_command_short_flag_collisions(stern_cmd, stern_wrapper, TOOL_SHORT_FLAGS["stern"])
        == ()
    )

    pytest_cmd = click.Command(
        "run",
        params=[click.Option(["--fail-fast", "-x"], is_flag=True, default=False)],
    )
    pytest_wrapper = WrapperToolSpec(
        command_path="devops test run",
        module_path="devops_cli.commands.test_cmd",
        subcommand="run",
        tool="pytest",
        option_aliases={"--fail-fast": "--exitfirst"},
    )
    assert (
        check_command_short_flag_collisions(pytest_cmd, pytest_wrapper, TOOL_SHORT_FLAGS["pytest"])
        == ()
    )
