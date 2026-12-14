"""The exposure table names every CLI command that a tool exposes, and each tool matches its command."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from devops_cli.config.constants import CONST_MCP_EXPOSURE_TABLE
from tests.support.mcp_client import registered_tool


@pytest.mark.parametrize(
    ("path", "timeout", "read_only", "format_json"),
    CONST_MCP_EXPOSURE_TABLE,
)
def test_mcp_tool_schema_and_argv_parsing(
    path: tuple[str, ...],
    timeout: float,
    read_only: bool,
    format_json: bool,
) -> None:
    """Walk exposure table, assert schema properties match Click parameters and argv parses."""
    from devops_cli.ai.mcp.generator import (
        _GLOBALLY_DENIED_PARAM_NAMES,
        _IGNORED_PARAM_NAMES,
        _JSON_PARAM_NAMES,
        _PATH_PARAM_RESTRICTIONS,
        _build_command_argv,
        _introspect_command_parameters,
        resolve_click_command,
    )

    tool_name = "_".join(path).replace("-", "_")
    tool = asyncio.run(registered_tool(tool_name))
    assert tool is not None, f"Tool '{tool_name}' not found on server"

    click_cmd = resolve_click_command(path)
    restrictions = _PATH_PARAM_RESTRICTIONS.get(path)
    expected_params = [
        p.name
        for p in click_cmd.params
        if p.name not in _IGNORED_PARAM_NAMES
        and p.name not in _GLOBALLY_DENIED_PARAM_NAMES
        and not (format_json and p.name in _JSON_PARAM_NAMES)
        and (not restrictions or p.name not in restrictions.get("denied", ()))
        and (not restrictions or p.name in restrictions.get("allowed", {p.name}))
    ]
    schema_props = list(tool.parameters.get("properties", {}).keys())
    assert schema_props == expected_params

    parameters, _ = _introspect_command_parameters(click_cmd, format_json, path)
    sample_kwargs: dict[str, Any] = {}
    for p in parameters:
        sample_kwargs[p.name] = p.default if p.default is not p.empty else "sample"

    argv = _build_command_argv(path, click_cmd, format_json, sample_kwargs)
    args = argv[len(path) :]
    ctx = click_cmd.make_context(path[-1], list(args), resilient_parsing=True)
    assert ctx is not None


def test_every_exposed_mcp_command_is_a_command_of_the_tree() -> None:
    """A command of the tree that `CONST_MCP_EXPOSURE_TABLE` does not name is excluded, so a new
    command needs no entry (#3204); an exposure entry that names no command of the tree fails."""
    from devops_cli.config.constants import (
        CONST_MCP_EXPOSURE_TABLE,
    )
    from devops_cli.core.command_resolver import module_click_command
    from devops_cli.main import _COMMAND_SPECS

    exposed_paths = {entry[0] for entry in CONST_MCP_EXPOSURE_TABLE}

    all_cli_commands: set[tuple[str, ...]] = set()
    for top_name, spec in _COMMAND_SPECS.items():
        if top_name in ("format", "lint"):
            all_cli_commands.add((top_name,))
            continue
        top_cmd = module_click_command(spec[0])
        if top_cmd is None:
            continue

        def walk(cmd: Any, path: tuple[str, ...]) -> None:
            if getattr(cmd, "hidden", False):
                return
            if hasattr(cmd, "commands") and cmd.commands:
                for sub_name, sub_cmd in cmd.commands.items():
                    walk(sub_cmd, path + (sub_name,))
            else:
                all_cli_commands.add(path)

        walk(top_cmd, (top_name,))

    assert exposed_paths - all_cli_commands == set()


def test_a_denied_option_leaves_the_tool_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    """A path restriction with `denied` omits that option, with or without an `allowed` set."""
    from devops_cli.ai.mcp import generator

    path = ("sandbox", "deploy")
    command = generator.resolve_click_command(path)
    with_env, _ = generator._introspect_command_parameters(command, False, ())
    monkeypatch.setitem(generator._PATH_PARAM_RESTRICTIONS, path, {"denied": frozenset({"env"})})
    without_env, _ = generator._introspect_command_parameters(command, False, path)

    assert ("env" in {p.name for p in with_env}, "env" in {p.name for p in without_env}) == (
        True,
        False,
    )


@pytest.mark.parametrize("name", ["watch", "follow"])
def test_a_globally_denied_option_leaves_every_tool_schema(name: str) -> None:
    """`watch` and `follow` never run to an end, so the generator skips each of them (#9786)."""
    import click

    from devops_cli.ai.mcp import generator

    command = click.Command(
        "probe",
        params=[
            click.Option(["--watch"], is_flag=True),
            click.Option(["--follow"], is_flag=True),
            click.Option(["--keep"], is_flag=True),
        ],
    )
    parameters, _ = generator._introspect_command_parameters(command, False, ())

    assert (name in {p.name for p in parameters}, "keep" in {p.name for p in parameters}) == (
        False,
        True,
    )


def test_sandbox_deploy_publishes_no_env_and_valkey_set_is_no_tool() -> None:
    """`env` and the `valkey set` value are free text a model could fill with a secret (#3230)."""
    sandbox_deploy = asyncio.run(registered_tool("sandbox_deploy"))
    assert sandbox_deploy is not None
    properties = sandbox_deploy.parameters.get("properties", {})

    assert ("env" in properties, asyncio.run(registered_tool("valkey_set"))) == (False, None)
