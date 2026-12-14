"""`devops mcp serve` starts the stdio and SSE transports, and its dry run lists the bind and the start (#2260, #9787)."""

from __future__ import annotations

from typing import Any, cast

import pytest
from typer.testing import CliRunner

from devops_cli.ai.mcp.dispatcher import SubprocessDispatcher, get_mcp_dispatcher
from devops_cli.commands.mcp import app
from devops_cli.config.defaults import DEFAULT_MCP_MAX_CONCURRENT_COMMANDS
from tests.support.fakes.fastmcp import FakeFastMCPRunner, FastMCPCall


def _plan_lines(output: str) -> list[str]:
    """The numbered lines of a request plan, without their numbers."""
    import re

    return [line.split(". ", 1)[1] for line in output.splitlines() if re.match(r"^\s*\d+\. ", line)]


def test_serve_invalid_transport(runner: CliRunner) -> None:
    """devops mcp serve with invalid transport must exit with code 1."""
    result = runner.invoke(app, ["serve", "--transport", "grpc"])
    assert result.exit_code == 1
    assert "Invalid transport" in result.output


def test_serve_stdio_calls_fake_runner(
    runner: CliRunner, fastmcp_runner: FakeFastMCPRunner
) -> None:
    """devops mcp serve --transport stdio starts through the installed FastMCP runner."""
    result = runner.invoke(app, ["serve", "--transport", "stdio"])
    assert result.exit_code == 0
    assert fastmcp_runner.calls == [FastMCPCall(transport="stdio", options={"show_banner": False})]


def test_serve_sse_calls_run_mcp_server(
    runner: CliRunner, fastmcp_runner: FakeFastMCPRunner
) -> None:
    """devops mcp serve --transport sse passes host and port to the FastMCP runner."""
    result = runner.invoke(app, ["serve", "--transport", "sse", "--host", "::1", "--port", "9090"])
    assert result.exit_code == 0
    assert fastmcp_runner.calls == [
        FastMCPCall(transport="sse", options={"host": "::1", "port": 9090})
    ]


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["--transport", "stdio"], ["START mcp server (stdio)"]),
        (
            ["--transport", "sse", "--host", "::1", "--port", "9090"],
            ["BIND tcp ::1:9090", "START mcp server (sse)"],
        ),
    ],
)
@pytest.mark.parametrize("flag_first", [True, False])
def test_mcp_serve_dry_run_lists_the_bind_and_the_start(
    cli: Any,
    fastmcp_runner: FakeFastMCPRunner,
    argv: list[str],
    expected: list[str],
    flag_first: bool,
) -> None:
    """A dry run starts no server and lists what the start would bind and start."""
    full = ["mcp", "serve", *argv]
    result = cli(["--dry-run", *full] if flag_first else [*full, "--dry-run"])

    assert result.exit_code == 0, result.output
    assert _plan_lines(result.output) == expected
    assert fastmcp_runner.calls == []


def test_mcp_serve_dry_run_refuses_what_the_start_refuses(
    cli: Any, fastmcp_runner: FakeFastMCPRunner
) -> None:
    """A bad transport and a remote `sse` host end the dry run as they end the start."""
    bad = cli(["mcp", "serve", "--transport", "grpc", "--dry-run"])
    remote = cli(["mcp", "serve", "--transport", "sse", "--host", "192.0.2.10", "--dry-run"])

    assert (bad.exit_code, remote.exit_code) == (1, 1)
    assert _plan_lines(remote.output) == []
    assert fastmcp_runner.calls == []


def test_mcp_serve_starts_what_its_plan_lists(cli: Any, fastmcp_runner: FakeFastMCPRunner) -> None:
    """The start receives the host, the port and the transport of the plan."""
    argv = ["mcp", "serve", "--transport", "sse", "--host", "::1", "--port", "9090"]
    planned = _plan_lines(cli([*argv, "--dry-run"]).output)
    result = cli(argv)

    assert result.exit_code == 0, result.output
    [call] = fastmcp_runner.calls
    assert planned == [
        f"BIND tcp {call.options['host']}:{call.options['port']}",
        f"START mcp server ({call.transport})",
    ]


def test_serve_runs_the_tools_of_the_stdio_server_on_its_own_slots(
    cli: Any, fastmcp_runner: FakeFastMCPRunner
) -> None:
    """The stdio server serves its tools on `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` slots: one
    command runs at a time on a workstation (#8518, #9765)."""
    served: list[int] = []
    fastmcp_runner.on_run = lambda _call: served.append(
        cast(SubprocessDispatcher, get_mcp_dispatcher()).max_commands
    )

    result = cli(["mcp", "serve"])

    assert (result.exit_code, served) == (0, [DEFAULT_MCP_MAX_CONCURRENT_COMMANDS])


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()
