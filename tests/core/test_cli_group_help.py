"""Verify `OTelTyper.add_typer` preserves sub-app help and the CLI tree has no blank entries (#5456)."""

from __future__ import annotations

import importlib

from typer.main import get_command
from typer.testing import CliRunner

from devops_cli.core.cli import new_typer
from devops_cli.main import app


def _empty_help_entries(cmd: object, prefix: str = "devops") -> list[str]:
    """Recursively collect visible command or group paths whose parent-list help text is empty."""
    commands = getattr(cmd, "commands", None)
    if not isinstance(commands, dict):
        return []
    empty: list[str] = []
    for name, sub in sorted(commands.items()):
        if getattr(sub, "hidden", False):
            continue
        full_name = f"{prefix} {name}"
        if not sub.get_short_help_str():
            empty.append(full_name)
        target = getattr(getattr(sub, "callback", None), "target", None)
        if target:
            mod_name, _, attr = target.partition(":")
            sub_typer = getattr(importlib.import_module(mod_name), attr or "app")
            empty.extend(_empty_help_entries(get_command(sub_typer), full_name))
        elif hasattr(sub, "commands"):
            empty.extend(_empty_help_entries(sub, full_name))
    return empty


def test_add_typer_uses_subapp_help_unless_overridden() -> None:
    """`OTelTyper.add_typer` uses `typer_instance.info.help` when `help` is omitted, while explicit `help` wins."""
    root = new_typer(help="Root help.")
    implicit_sub = new_typer(help="Implicit sub-app help.")
    explicit_sub = new_typer(help="Ignored sub-app help.")
    root.add_typer(implicit_sub, name="implicit")
    root.add_typer(explicit_sub, name="explicit", help="Explicit override help.")

    result = CliRunner().invoke(root, ["--help"])

    assert (
        result.exit_code,
        "Implicit sub-app help." in result.output,
        "Explicit override help." in result.output,
        "Ignored sub-app help." not in result.output,
    ) == (0, True, True, True)


def test_cli_tree_has_no_empty_command_list_help_entries() -> None:
    """Walking the full `devops` CLI tree finds zero visible commands or groups with empty help."""
    assert _empty_help_entries(get_command(app)) == []
