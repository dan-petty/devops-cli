"""`devops mcp serve --transport streamable-http`: the command refuses what the server refuses,
and its dry run lists the bind (#3219)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any, cast

import pytest

from devops_cli.ai.mcp.dispatcher import SubprocessDispatcher, get_mcp_dispatcher
from devops_cli.config.defaults import DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS
from devops_cli.lang import ERRORS
from tests.support.fakes.server import FakeServerStarter

pytestmark = pytest.mark.usefixtures("keyring_store")

_TOKEN = "t0ken-" + "a" * 40
_ARGV = ["mcp", "serve", "--transport", "streamable-http"]


@pytest.fixture(autouse=True)
def _logger_of_the_server_as_before() -> Iterator[None]:
    """A server gives this logger a handler on `stderr` for the life of its process. The process of
    the tests goes on with another `stderr`, so each test gives the logger back (#11906)."""
    audit = logging.getLogger("devops_cli.ai.mcp.remote")
    handlers, level, propagate = audit.handlers[:], audit.level, audit.propagate
    yield
    audit.handlers[:], audit.propagate = handlers, propagate
    audit.setLevel(level)


def test_serve_refuses_the_remote_transport_without_a_token(
    cli: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DEVOPS_CLI_MCP_TOKEN", raising=False)
    result = cli(_ARGV)
    assert (result.exit_code, ERRORS.mcp.token_required in " ".join(result.output.split())) == (
        1,
        True,
    )


def test_serve_dry_run_refuses_the_remote_transport_without_a_token(
    cli: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DEVOPS_CLI_MCP_TOKEN", raising=False)
    result = cli([*_ARGV, "--dry-run"])
    assert (result.exit_code, "mcp.token" in result.output) == (1, True)


def test_serve_dry_run_lists_the_bind_and_the_start_of_the_remote_transport(
    cli: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", _TOKEN)
    result = cli([*_ARGV, "--port", "9090", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "BIND tcp 127.0.0.1:9090" in result.output
    assert "START mcp server (streamable-http)" in result.output
    assert _TOKEN not in result.output


def test_serve_refuses_a_remote_host_without_allow_remote(
    cli: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", _TOKEN)
    result = cli([*_ARGV, "--host", "192.0.2.10", "--dry-run"])
    assert (result.exit_code, "Refusing to bind streamable HTTP" in result.output) == (1, True)


def test_serve_runs_the_tools_of_the_http_server_on_its_own_slots(
    cli: Any, monkeypatch: pytest.MonkeyPatch, server_starter: FakeServerStarter
) -> None:
    """The streamable-http server serves its tools on `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS`
    slots, so one slow call does not hold back the other clients (#9765). It starts through the
    server-start seam, as `devops serve` does."""
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", _TOKEN)

    result = cli(_ARGV)

    dispatcher = cast(SubprocessDispatcher, get_mcp_dispatcher())
    assert (result.exit_code, len(server_starter.calls), dispatcher.max_commands) == (
        0,
        1,
        DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS,
    )
