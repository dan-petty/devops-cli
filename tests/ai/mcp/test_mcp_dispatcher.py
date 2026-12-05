"""Unit tests for FastMCP in-process dispatching and resource subscriptions."""

from __future__ import annotations

import logging
import os
import threading

import pytest
from fastmcp import Client

from devops_cli.ai.mcp.dispatcher import InProcessDispatcher
from devops_cli.ai.mcp.server import config_show, get_config_resource, mcp
from devops_cli.config.constants import CONST_MCP_EXPOSURE_TABLE
from devops_cli.main import app
from tests.support.fakes.mcp_dispatcher import DispatcherFake


def test_in_process_dispatcher_typer_dispatch() -> None:
    """Verify in-process execution via Typer CliRunner.

    The hermetic floor refuses to start `devops` as a process, so the output shows that the
    command ran in this process. The test reads no clock (#1902).
    """
    dispatcher = InProcessDispatcher()

    code, output = dispatcher.dispatch(["devops", "workspace", "-h"])

    assert (code, "Usage: devops workspace" in output) == (0, True)


def test_a_tool_returns_the_output_of_its_command_with_secrets_masked(
    mcp_dispatcher: DispatcherFake,
) -> None:
    """A tool hands its `devops` command to the installed dispatcher and returns the output."""
    mcp_dispatcher.answer("Active Configuration: token ghp_secrettoken1234567890abcdefghijklmn")

    result = config_show()

    assert ("Active Configuration: token" in result, "ghp_secrettoken" in result) == (True, False)


def test_a_resource_refresh_queries_the_command_and_notifies_the_publisher(
    mcp_dispatcher: DispatcherFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A resource runs its command through the dispatcher and notifies its URI."""
    published: list[tuple[str, str, int]] = []
    real_notify = mcp_dispatcher.subscriptions.notify

    def _spy_notify(uri: str, content: str) -> int:
        count = real_notify(uri, content)
        published.append((uri, content, count))
        return count

    monkeypatch.setattr(mcp_dispatcher.subscriptions, "notify", _spy_notify)
    mcp_dispatcher.answer("system ready", command=["config", "show"])

    output = get_config_resource()

    assert (output, published, mcp_dispatcher.last.sub_args) == (
        "system ready",
        [("resource://config/active", "system ready", 0)],
        ("config", "show"),
    )


def test_in_process_dispatch_never_writes_child_output_to_protocol_stream(
    capfd: pytest.CaptureFixture[str],
) -> None:
    """A capfd test asserts that nothing reaches the real stdout while a tool dispatches a command whose child prints."""
    cmd_name = "_test_child_stream_839"

    @app.command(name=cmd_name, hidden=True)
    def _test_cmd() -> None:
        os.write(1, b"child direct stdout diagnostic\n")
        os.write(2, b"child direct stderr diagnostic\n")

    try:
        dispatcher = InProcessDispatcher()
        code, out = dispatcher.dispatch(["devops", cmd_name])
        captured = capfd.readouterr()
        assert (
            captured.out,
            code,
            "child direct stdout diagnostic" in out,
            "child direct stderr diagnostic" in out,
        ) == ("", 0, True, True)
    finally:
        app.registered_commands = [c for c in app.registered_commands if c.name != cmd_name]


async def test_tool_failure_yields_is_error_with_status_and_diagnostic(
    mcp_dispatcher: DispatcherFake,
) -> None:
    """A check that exits 1 after printing a diagnostic yields an isError result containing status and diagnostic."""
    mcp_dispatcher.answer("FAILED tests/test_ci.py::test_gate - Diagnostic details", exit_code=1)

    async with Client(mcp) as client:
        res = await client.call_tool("config_show", {}, raise_on_error=False)

    text = "\n".join(getattr(b, "text", "") for b in res.content)
    assert (
        res.is_error,
        "Command exited with status 1:" in text,
        "FAILED tests/test_ci.py::test_gate - Diagnostic details" in text,
    ) == (True, True, True)


def test_a_tool_argv_names_its_command_and_its_timeout_comes_from_the_exposure_table(
    mcp_dispatcher: DispatcherFake,
) -> None:
    """The argv of `config_show` holds its command words, and its timeout is the one of its
    row in `CONST_MCP_EXPOSURE_TABLE`."""
    config_show()

    call = mcp_dispatcher.last
    timeout = next(row[1] for row in CONST_MCP_EXPOSURE_TABLE if row[0] == ("config", "show"))
    words = call.argv[call.argv.index("config") :]
    assert (tuple(words[:2]), call.timeout) == (("config", "show"), timeout)


def test_in_process_dispatcher_timeout_stops_command_within_budget(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A command that does not return stops at its timeout and returns exit code 124 with a diagnostic."""
    cmd_name = "_test_hang_1356"
    release_event = threading.Event()

    @app.command(name=cmd_name, hidden=True)
    def _test_hang(body: str = "") -> None:
        release_event.wait(10)

    try:
        dispatcher = InProcessDispatcher()
        with caplog.at_level(logging.WARNING, logger="devops_cli.ai.mcp.dispatcher"):
            code, out = dispatcher.dispatch(
                ["devops", cmd_name, "--body", "private-comment-text"], timeout=0.1
            )

        assert (
            code,
            "timed out after 0.1 seconds" in out,
            cmd_name in out,
            [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING],
        ) == (
            124,
            True,
            True,
            ["In-process dispatch of devops timed out after 0.10s"],
        )
        assert "private-comment-text" not in caplog.text
    finally:
        release_event.set()
        app.registered_commands = [c for c in app.registered_commands if c.name != cmd_name]


async def test_mcp_tool_stops_at_timeout_when_command_never_returns(
    mcp_dispatcher: DispatcherFake,
) -> None:
    """A tool whose command outlasts its timeout returns isError with the status 124 and the command."""
    mcp_dispatcher.time_out()

    async with Client(mcp) as client:
        res = await client.call_tool("config_show", {}, raise_on_error=False)

    text = "\n".join(getattr(b, "text", "") for b in res.content)
    assert (
        res.is_error,
        "Command exited with status 124:" in text,
        "timed out after" in text,
        "devops config show" in text,
    ) == (True, True, True, True)


def test_in_process_dispatcher_error_returns_masked_bounded_first_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In-process dispatch errors return `<Class>: <masked_first_line>` capped at 200 chars (#5457)."""
    from typer.testing import CliRunner

    dispatcher = InProcessDispatcher()

    def _raise(exc: BaseException):
        def _fake(*_args: object, **_kwargs: object) -> object:
            raise exc

        return _fake

    monkeypatch.setattr(CliRunner, "invoke", _raise(ValueError("bad path x\nignored second line")))
    code, msg = dispatcher.dispatch(["devops", "gh", "pr", "view"])
    assert (code, msg) == (1, "In-process execution error: ValueError: bad path x")

    monkeypatch.setattr(CliRunner, "invoke", _raise(ValueError("")))
    assert dispatcher.dispatch(["devops", "gh", "pr", "view"]) == (
        1,
        "In-process execution error: ValueError",
    )

    monkeypatch.setattr(CliRunner, "invoke", _raise(ValueError("x" * 300)))
    _, long_msg = dispatcher.dispatch(["devops", "gh", "pr", "view"])
    assert long_msg == f"In-process execution error: ValueError: {'x' * 200}"

    fake_token = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
    monkeypatch.setattr(
        CliRunner,
        "invoke",
        _raise(ValueError(f"{'a' * 190}token={fake_token}")),
    )
    _, masked_msg = dispatcher.dispatch(["devops", "gh", "pr", "view"])
    payload = masked_msg.removeprefix("In-process execution error: ValueError: ")
    assert (len(payload) <= 200, "A1b2C3d4" not in masked_msg, fake_token not in masked_msg) == (
        True,
        True,
        True,
    )
