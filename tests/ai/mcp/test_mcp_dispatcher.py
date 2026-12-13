"""Unit tests for the FastMCP child-process dispatcher and resource subscriptions."""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
from typing import cast

import pytest
from fastmcp import Client

from devops_cli.ai.mcp.dispatcher import SubprocessDispatcher, get_mcp_dispatcher
from devops_cli.ai.mcp.server import config_show, get_config_resource, mcp
from devops_cli.config.constants import (
    CONST_DEVOPS_CLI_ENTRY_MODULE,
    CONST_MCP_EXPOSURE_TABLE,
)
from devops_cli.config.defaults import (
    DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS,
    DEFAULT_MCP_MAX_CONCURRENT_COMMANDS,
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


def test_two_calls_run_at_the_same_time_on_two_slots(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the slots of the HTTP server, a slow call does not hold back a second call (#9765):
    each child waits on a barrier that opens only when both children run, so with one slot the
    barrier breaks."""
    both_run = threading.Barrier(2, timeout=5)
    dispatcher = SubprocessDispatcher(max_commands=DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS)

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


def test_the_http_server_runs_its_tools_on_the_http_slots(monkeypatch: pytest.MonkeyPatch) -> None:
    """`devops mcp serve --transport streamable-http` installs a dispatcher with
    `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` slots before it serves, and a dispatcher of the
    stdio server keeps `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` (#9765)."""
    from devops_cli.ai.mcp import remote, server

    served: list[int] = []
    monkeypatch.setattr(server, "transport_token", lambda _transport: "t" * 32)
    monkeypatch.setattr(server, "install_library_spans", lambda: None)
    monkeypatch.setattr(
        remote,
        "serve_streamable_http",
        lambda *_args: served.append(cast(SubprocessDispatcher, get_mcp_dispatcher()).max_commands),
    )
    server.run_mcp_server(transport="streamable-http")

    assert (served, SubprocessDispatcher().max_commands) == (
        [DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS],
        DEFAULT_MCP_MAX_CONCURRENT_COMMANDS,
    )


def test_a_call_with_no_free_slot_within_its_timeout_returns_124(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each slot is held, so a third call starts no child and returns 124 at its timeout: the
    wait for a slot counts against the timeout of the call (#9765)."""
    release = threading.Event()
    started: list[list[str]] = []
    dispatcher = SubprocessDispatcher(max_commands=2)

    def run_child(sub_args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        started.append(sub_args)
        release.wait(5)
        return subprocess.CompletedProcess(sub_args, 0, stdout="ok", stderr="")

    monkeypatch.setattr(dispatcher, "_run_child", run_child)
    with ContextPropagatingThreadPoolExecutor(max_workers=2) as pool:
        held = [pool.submit(dispatcher.dispatch, ["devops", "k8s", "status"]) for _ in range(2)]
        while len(started) < 2:
            threading.Event().wait(0.01)
        third = dispatcher.dispatch(["devops", "gh", "issue", "view", "1"], timeout=0.2)
        release.set()
        [call.result() for call in held]

    assert (third, len(started)) == (
        (124, "No command slot was free within 0.2 seconds: devops gh issue view 1"),
        2,
    )


@pytest.mark.parametrize(
    "failure",
    [subprocess.TimeoutExpired(["devops"], 1.0), OSError("exec format error")],
    ids=["timeout", "start_error"],
)
def test_a_call_whose_child_fails_gives_its_slot_back(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    """A child that times out or does not start frees its slot, so the next call on the one slot
    runs at once. A lost slot would make each later call return 124 (#9765)."""
    dispatcher = SubprocessDispatcher(max_commands=1)
    outcomes: list[Exception | subprocess.CompletedProcess[str]] = [
        failure,
        subprocess.CompletedProcess(["devops"], 0, stdout="ok", stderr=""),
    ]

    def run_child(_sub_args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(dispatcher, "_run_child", run_child)
    dispatcher.dispatch(["devops", "k8s", "pods"], timeout=1.0)

    assert dispatcher.dispatch(["devops", "k8s", "pods"], timeout=0.2) == (0, "ok")


def test_the_child_gets_the_part_of_the_timeout_that_the_wait_left(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A call that waited for the one slot runs its child with the rest of its timeout, so no
    call takes longer than its timeout in all (#9765)."""
    first_runs = threading.Event()
    timeouts: list[float] = []
    dispatcher = SubprocessDispatcher()

    def run_child(
        sub_args: list[str], *, timeout: float, **_: object
    ) -> subprocess.CompletedProcess[str]:
        timeouts.append(timeout)
        if len(timeouts) == 1:
            first_runs.set()
            threading.Event().wait(0.5)
        return subprocess.CompletedProcess(sub_args, 0, stdout="ok", stderr="")

    monkeypatch.setattr(dispatcher, "_run_child", run_child)
    with ContextPropagatingThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(dispatcher.dispatch, ["devops", "k8s", "status"], 5.0)
        first_runs.wait(5)
        dispatcher.dispatch(["devops", "k8s", "pods"], timeout=5.0)
        first.result()

    assert (timeouts[0], 0 < timeouts[1] <= 4.6) == (5.0, True)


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
