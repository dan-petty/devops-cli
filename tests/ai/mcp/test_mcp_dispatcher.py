"""Unit tests for the FastMCP child-process dispatcher and resource subscriptions."""

from __future__ import annotations

import logging
import subprocess
import sys
import threading

import pytest
from fastmcp import Client

from devops_cli.ai.mcp.dispatcher import SubprocessDispatcher
from devops_cli.ai.mcp.server import config_show, get_config_resource, mcp
from devops_cli.config.constants import (
    CONST_DEVOPS_CLI_ENTRY_MODULE,
    CONST_MCP_EXPOSURE_TABLE,
)
from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor
from tests.support.fakes.mcp_dispatcher import DispatcherFake
from tests.support.fakes.process import ProcessAnswer, ProcessFake

_ENTRY_ARGV = [sys.executable, "-P", "-m", CONST_DEVOPS_CLI_ENTRY_MODULE]


def test_the_real_dispatcher_returns_the_output_of_the_child(
    process_fake: ProcessFake,
) -> None:
    """The real dispatcher starts the entry module and returns the output of that child."""
    process_fake.answer(_ENTRY_ARGV, ProcessAnswer(stdout="Usage: devops workspace"))

    code, output = SubprocessDispatcher().dispatch(["devops", "workspace", "-h"])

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


def test_two_calls_run_at_the_same_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """A slow call does not hold back a second call (#9765): each child waits on a barrier that
    opens only when both children run, so with one command slot the barrier breaks."""
    both_run = threading.Barrier(2, timeout=5)
    dispatcher = SubprocessDispatcher()

    def run_child(sub_args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        both_run.wait()
        return subprocess.CompletedProcess(sub_args, 0, stdout=" ".join(sub_args), stderr="")

    monkeypatch.setattr(dispatcher, "_run_child", run_child)
    with ContextPropagatingThreadPoolExecutor(max_workers=2) as pool:
        calls = [
            pool.submit(dispatcher.dispatch, ["devops", "gh", "issue", "triage"]),
            pool.submit(dispatcher.dispatch, ["devops", "k8s", "status"]),
        ]
        results = [call.result() for call in calls]

    assert results == [(0, "gh issue triage"), (0, "k8s status")]


def test_a_timed_out_call_returns_exit_code_124_and_names_the_tool(
    process_fake: ProcessFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A child that outlasts its timeout returns 124, and the warning names the tool only."""
    process_fake.answer(_ENTRY_ARGV, ProcessAnswer(delay=1.0))

    with caplog.at_level(logging.WARNING, logger="devops_cli.ai.mcp.dispatcher"):
        code, out = SubprocessDispatcher().dispatch(
            ["devops", "gh", "issue", "comment", "1", "--body", "private-comment-text"],
            timeout=0.1,
        )

    warnings = [rec.getMessage() for rec in caplog.records if rec.levelno == logging.WARNING]
    assert (
        code,
        out,
        warnings,
    ) == (
        124,
        "Command timed out after 0.1 seconds: devops gh issue comment 1 --body "
        "private-comment-text",
        ["Dispatch of devops gh issue comment timed out after 0.10s: TimeoutExpired"],
    )
    assert "private-comment-text" not in caplog.text


def test_a_child_that_does_not_start_returns_exit_code_one_and_names_the_tool(
    process_fake: ProcessFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A start that fails returns 1, and its warning names the tool and the class of the error."""
    process_fake.answer(
        _ENTRY_ARGV, ProcessAnswer(side_effect=OSError(7, "Argument list too long"))
    )

    with caplog.at_level(logging.WARNING, logger="devops_cli.ai.mcp.dispatcher"):
        code, out = SubprocessDispatcher().dispatch(["devops", "gh", "pr", "view"])

    warnings = [rec.getMessage() for rec in caplog.records if rec.levelno == logging.WARNING]
    assert (code, "devops gh" in out, "OSError" in out, warnings) == (
        1,
        True,
        True,
        ["Dispatch of devops gh pr view could not start: OSError"],
    )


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
