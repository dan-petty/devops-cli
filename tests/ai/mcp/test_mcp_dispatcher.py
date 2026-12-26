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
from devops_cli.config.defaults import (
    DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS,
)
from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.mcp_dispatcher import DispatcherFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

_ENTRY_ARGV = [sys.executable, "-P", "-W", "ignore", "-m", CONST_DEVOPS_CLI_ENTRY_MODULE]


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


def _done(call: ProcessCall, stdout: str = "ok") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(list(call.argv), 0, stdout=stdout, stderr="")


def test_two_calls_run_at_the_same_time_on_two_slots(process_fake: ProcessFake) -> None:
    """With the slots of the HTTP server, a slow call does not hold back a second call (#9765):
    each child waits on a barrier that opens only when both children run, so with one slot the
    barrier breaks."""
    both_run = threading.Barrier(2, timeout=THREAD_HANDOFF_BOUND_SECONDS)

    def run_both(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        both_run.wait()
        return _done(call, " ".join(call.argv[len(_ENTRY_ARGV) :]))

    process_fake.answer(_ENTRY_ARGV, ProcessAnswer(side_effect=run_both))
    dispatcher = SubprocessDispatcher(max_commands=DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS)
    with ContextPropagatingThreadPoolExecutor(max_workers=2) as pool:
        calls = [
            pool.submit(dispatcher.dispatch, ["devops", "gh", "issue", "triage"]),
            pool.submit(dispatcher.dispatch, ["devops", "k8s", "status"]),
        ]
        results = [call.result() for call in calls]

    assert results == [(0, "gh issue triage"), (0, "k8s status")]


def test_a_call_with_no_free_slot_within_its_timeout_returns_124(
    process_fake: ProcessFake,
) -> None:
    """While a slow call holds the one slot, a call with a timeout of 0 s starts no child and
    returns 124: the wait for a slot counts against the timeout of the call (#9765)."""
    holding, release = threading.Event(), threading.Event()

    def hold(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        holding.set()
        release.wait(THREAD_HANDOFF_BOUND_SECONDS)
        return _done(call)

    process_fake.answer(_ENTRY_ARGV, ProcessAnswer(side_effect=hold))
    dispatcher = SubprocessDispatcher(max_commands=1)
    with ContextPropagatingThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(dispatcher.dispatch, ["devops", "gh", "issue", "triage"])
        try:
            held = holding.wait(THREAD_HANDOFF_BOUND_SECONDS)
            second = dispatcher.dispatch(["devops", "gh", "issue", "view", "1"], timeout=0)
        finally:
            release.set()

    assert (held, second, first.result(), len(process_fake.calls)) == (
        True,
        (124, "No command slot was free within 0 seconds: devops gh issue view 1"),
        (0, "ok"),
        1,
    )


@pytest.mark.parametrize(
    "failure",
    [ProcessAnswer(delay=1.0), ProcessAnswer(side_effect=OSError(8, "Exec format error"))],
    ids=["timeout", "start_error"],
)
def test_a_call_whose_child_fails_gives_its_slot_back(
    process_fake: ProcessFake, failure: ProcessAnswer
) -> None:
    """A child that times out or does not start frees its slot, so the next call on the one slot
    runs at once, with a timeout of 1 s. A lost slot would make each later call return 124
    (#9765, #9787)."""
    answers = [failure, ProcessAnswer(stdout="ok")]
    process_fake.answer(_ENTRY_ARGV, lambda _call: answers.pop(0))
    dispatcher = SubprocessDispatcher(max_commands=1)
    dispatcher.dispatch(["devops", "k8s", "pods"], timeout=0.5)

    assert dispatcher.dispatch(["devops", "k8s", "pods"], timeout=1) == (0, "ok")


def test_a_waiting_call_with_no_time_left_returns_124_and_starts_no_child(
    process_fake: ProcessFake, clock: ClockFake
) -> None:
    """When a call waits for the one slot and the clock moves past its timeout before it acquires
    the slot, it returns exit code 124 and starts no child (#9787)."""
    holding, release = threading.Event(), threading.Event()

    def child(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        holding.set()
        release.wait(THREAD_HANDOFF_BOUND_SECONDS)
        return _done(call)

    def expire_wait() -> None:
        if not release.is_set():
            clock.shift(10.0)
            release.set()

    process_fake.answer(_ENTRY_ARGV, ProcessAnswer(side_effect=child))
    dispatcher = SubprocessDispatcher(max_commands=1)
    with ContextPropagatingThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(dispatcher.dispatch, ["devops", "gh", "issue", "triage"], 60.0)
        try:
            held = holding.wait(THREAD_HANDOFF_BOUND_SECONDS)
            clock.after_each_reading(expire_wait)
            second = dispatcher.dispatch(["devops", "k8s", "pods"], timeout=5.0)
        finally:
            release.set()

    assert held is True
    assert second == (124, "No command slot was free within 5.0 seconds: devops k8s pods")
    assert first.result() == (0, "ok")
    assert len(process_fake.calls) == 1


def test_the_child_gets_the_part_of_the_timeout_that_the_wait_left(
    process_fake: ProcessFake, clock: ClockFake
) -> None:
    """A call that waited 1 s of its 5 s for the one slot runs its child with the other 4 s, so
    a call takes at most its timeout plus the stop of a timed-out child (#9765). The clock moves
    1 s when the waiting call reads the start of its wait, and the slow call then ends."""
    holding, release = threading.Event(), threading.Event()
    timeouts: list[float] = []

    def child(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        timeouts.append(call.timeout)
        if len(timeouts) == 1:
            holding.set()
            release.wait(THREAD_HANDOFF_BOUND_SECONDS)
        return _done(call)

    def wait_one_second() -> None:
        if not release.is_set():
            clock.shift(1.0)
            release.set()

    process_fake.answer(_ENTRY_ARGV, ProcessAnswer(side_effect=child))
    dispatcher = SubprocessDispatcher(max_commands=1)
    with ContextPropagatingThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(dispatcher.dispatch, ["devops", "gh", "issue", "triage"], 60.0)
        try:
            held = holding.wait(THREAD_HANDOFF_BOUND_SECONDS)
            clock.after_each_reading(wait_one_second)
            second = dispatcher.dispatch(["devops", "k8s", "pods"], timeout=5.0)
        finally:
            release.set()

    assert (held, timeouts, second, first.result()) == (True, [60.0, 4.0], (0, "ok"), (0, "ok"))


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


async def test_generated_tool_child_gets_160_columns_and_strips_trailing_spaces(
    process_fake: ProcessFake,
) -> None:
    """A generated tool passes `COLUMNS=160` so 120-column Rich tables keep whole column heads
    and strips trailing spaces from every output line (#9766)."""
    import io

    from rich.console import Console
    from rich.table import Table

    from devops_cli.ai.mcp.dispatcher import install_mcp_dispatcher

    seen_columns: list[str | None] = []

    def _render_table(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        cols = (call.env or {}).get("COLUMNS")
        seen_columns.append(cols)
        width = int(cols) if cols else 80
        buf = io.StringIO()
        console = Console(file=buf, width=width, force_terminal=False, color_system=None)
        table = Table(title="Cluster Workloads")
        for heading in (
            "Namespace",
            "DeploymentName",
            "ContainerImageTag",
            "ReadinessStatus",
            "MemoryRequestLimit",
            "RestartCounter",
        ):
            table.add_column(heading, no_wrap=True)
        table.add_row(
            "devops",
            "roadmap-service",
            "v0.363.0-prod",
            "Ready 1/1",
            "1536Mi / 6Gi",
            "0",
        )
        console.print(table)
        return subprocess.CompletedProcess(call.argv, 0, stdout=buf.getvalue(), stderr="")

    process_fake.answer(lambda _call: True, ProcessAnswer(side_effect=_render_table))
    install_mcp_dispatcher(SubprocessDispatcher())

    async with Client(mcp) as client:
        res = await client.call_tool("config_show", {})

    text = "\n".join(getattr(b, "text", "") for b in res.content)
    assert seen_columns == ["160"]
    for heading in (
        "Namespace",
        "DeploymentName",
        "ContainerImageTag",
        "ReadinessStatus",
        "MemoryRequestLimit",
        "RestartCounter",
    ):
        assert heading in text
    assert all(line == line.rstrip() for line in text.splitlines())
