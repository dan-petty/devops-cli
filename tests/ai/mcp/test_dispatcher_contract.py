"""Contract suite for the MCP dispatcher seam (`devops_cli.ai.mcp.dispatcher`) and `DispatcherFake` (#3760).

Each contract case runs against the fake (`mcp_dispatcher` fixture) and against
`SubprocessDispatcher`, which runs the command in a child process. The real side scripts the
answer of the case on `process_fake`, so no child starts: the suite holds the fake to the real
dispatcher over the argv that it records. The cases after the contract hold the fake alone: the
record of calls, the scripted answers, the install and the reset.
"""

from __future__ import annotations

import sys
from typing import Any

import pytest

from devops_cli.ai.mcp.dispatcher import (
    McpDispatcher,
    SubprocessDispatcher,
    devops_sub_args,
    get_mcp_dispatcher,
    install_mcp_dispatcher,
    reset_mcp_dispatcher,
)
from devops_cli.config.constants import CONST_DEVOPS_CLI_ENTRY_MODULE, CONST_MCP_CALL_ENV
from devops_cli.config.defaults import DEFAULT_MCP_TOOL_SHORT_TIMEOUT_SECONDS
from devops_cli.dry_run.state import set_dry_run
from devops_cli.exceptions import ValidationError
from tests.support.fakes.mcp_dispatcher import DispatchCall, DispatcherFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

_MODES = ["fake", "real"]
# The argv that the real dispatcher starts: this interpreter, the entry module and the words.
_ENTRY_ARGV = [sys.executable, "-P", "-W", "ignore", "-m", CONST_DEVOPS_CLI_ENTRY_MODULE]


def _dispatcher(request: pytest.FixtureRequest, mode: str) -> McpDispatcher:
    """The fake behind the `mcp_dispatcher` fixture, or the real child-process dispatcher."""
    if mode == "fake":
        fake: DispatcherFake = request.getfixturevalue("mcp_dispatcher")
        return fake
    return SubprocessDispatcher()


def _script(
    request: pytest.FixtureRequest,
    mode: str,
    *,
    exit_code: int = 0,
    output: str = "",
    command: tuple[str, ...] = (),
    timed_out: bool = False,
    **answer: Any,
) -> tuple[McpDispatcher, ProcessFake | None]:
    """Script the answer of a case on the side of `mode`, and return the dispatcher and the
    process fake of the real side."""
    dispatcher = _dispatcher(request, mode)
    if isinstance(dispatcher, DispatcherFake):
        if timed_out:
            dispatcher.time_out(command)
        else:
            dispatcher.answer(output, exit_code=exit_code, command=command)
        return dispatcher, None
    process_fake: ProcessFake = request.getfixturevalue("process_fake")
    process_fake.answer(_ENTRY_ARGV, ProcessAnswer(returncode=exit_code, stdout=output, **answer))
    return dispatcher, process_fake


def _last_call(process_fake: ProcessFake | None) -> ProcessCall:
    """The process request that the real dispatcher recorded."""
    assert process_fake is not None, "the real mode records its call on the process fake"
    assert process_fake.calls, "the dispatcher started no child"
    return process_fake.calls[-1]


@pytest.mark.parametrize("mode", _MODES)
def test_a_command_that_succeeds_returns_exit_code_zero_and_its_output(
    request: pytest.FixtureRequest, mode: str
) -> None:
    dispatcher, process_fake = _script(request, mode, output="Usage: devops workspace")

    code, output = dispatcher.dispatch(["devops", "workspace", "-h"])

    assert (code, "Usage: devops workspace" in output) == (0, True)
    if process_fake is not None:
        call = _last_call(process_fake)
        assert (
            call.argv,
            call.env,
            call.timeout,
            call.capture_output,
            call.local_read,
            call.stdin,
            call.isolate_env,
        ) == (
            tuple([*_ENTRY_ARGV, "workspace", "-h"]),
            {CONST_MCP_CALL_ENV: "1", "COLUMNS": "160"},
            DEFAULT_MCP_TOOL_SHORT_TIMEOUT_SECONDS,
            True,
            True,
            "",
            False,
        )


@pytest.mark.parametrize("mode", _MODES)
def test_the_uv_run_prefix_and_the_bare_program_run_the_same_command(
    request: pytest.FixtureRequest, mode: str
) -> None:
    dispatcher, _ = _script(request, mode, output="Usage: devops workspace")

    answers = [
        dispatcher.dispatch(["uv", "run", "devops", "workspace", "-h"]),
        dispatcher.dispatch(["devops", "workspace", "-h"]),
    ]

    assert [(code, "Usage: devops workspace" in output) for code, output in answers] == [
        (0, True),
        (0, True),
    ]


@pytest.mark.parametrize("mode", _MODES)
def test_a_bad_option_returns_a_non_zero_exit_code_and_a_diagnostic(
    request: pytest.FixtureRequest, mode: str
) -> None:
    dispatcher, _ = _script(request, mode, exit_code=2, output="No such option: --no-such-option")

    code, output = dispatcher.dispatch(["devops", "workspace", "--no-such-option"])

    assert (code, "no-such-option" in output) == (2, True)


@pytest.mark.parametrize("mode", _MODES)
def test_an_unknown_command_returns_a_non_zero_exit_code_and_a_diagnostic(
    request: pytest.FixtureRequest, mode: str
) -> None:
    dispatcher, _ = _script(request, mode, exit_code=2, output="No such command 'no-such-command'.")

    code, output = dispatcher.dispatch(["devops", "no-such-command"])

    assert (code, "no-such-command" in output) == (2, True)


@pytest.mark.parametrize("mode", _MODES)
def test_a_command_that_prints_nothing_and_succeeds_returns_success(
    request: pytest.FixtureRequest, mode: str
) -> None:
    dispatcher, _ = _script(request, mode)

    assert dispatcher.dispatch(["devops", "config", "show"]) == (0, "Success")


@pytest.mark.parametrize("mode", _MODES)
def test_a_command_that_prints_nothing_and_fails_returns_no_output_captured(
    request: pytest.FixtureRequest, mode: str
) -> None:
    dispatcher, _ = _script(request, mode, exit_code=1)

    assert dispatcher.dispatch(["devops", "config", "show"]) == (1, "no output captured")


@pytest.mark.parametrize("mode", _MODES)
def test_a_command_that_outlasts_its_timeout_returns_exit_code_124_and_names_the_command(
    request: pytest.FixtureRequest, mode: str
) -> None:
    dispatcher, _ = _script(request, mode, timed_out=True, delay=1.0)

    code, output = dispatcher.dispatch(["devops", "workspace", "-h"], timeout=0.1)

    assert (code, output) == (124, "Command timed out after 0.1 seconds: devops workspace -h")


@pytest.mark.parametrize("mode", _MODES)
def test_a_dry_run_parent_runs_the_child_and_returns_its_output(
    request: pytest.FixtureRequest, mode: str
) -> None:
    dispatcher, process_fake = _script(request, mode, output="dry-run parent output")

    set_dry_run(True)
    try:
        code, output = dispatcher.dispatch(["devops", "config", "show"])
    finally:
        set_dry_run(False)

    assert (code, output) == (0, "dry-run parent output")
    if process_fake is not None:
        assert _last_call(process_fake).local_read is True


def test_a_child_that_does_not_start_returns_a_tool_error_that_names_the_tool(
    process_fake: ProcessFake,
) -> None:
    """An `OSError` of the start, such as `E2BIG` from a long argument, names the command path."""
    process_fake.answer(
        _ENTRY_ARGV, ProcessAnswer(side_effect=OSError(7, "Argument list too long"))
    )

    code, output = SubprocessDispatcher().dispatch(["devops", "gh", "pr", "view"])

    assert (code, "devops gh" in output, "OSError" in output) == (1, True, True)


@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize(
    "argv",
    [["kubectl", "get", "pods"], ["uv", "pip", "list"], ["git", "status"], []],
    ids=["kubectl", "uv-pip", "git", "empty"],
)
def test_a_command_line_that_is_not_a_devops_one_is_refused_and_nothing_runs(
    request: pytest.FixtureRequest, mode: str, argv: list[str]
) -> None:
    dispatcher = _dispatcher(request, mode)
    process_fake: ProcessFake | None = (
        None if mode == "fake" else request.getfixturevalue("process_fake")
    )

    with pytest.raises(ValidationError, match="not one"):
        dispatcher.dispatch(argv)

    if isinstance(dispatcher, DispatcherFake):
        assert dispatcher.calls == []
    else:
        assert process_fake is not None
        assert process_fake.calls == []


def test_an_argument_with_a_nul_byte_is_refused_and_no_child_starts(
    process_fake: ProcessFake,
) -> None:
    """`subprocess` raises `ValueError` for a NUL byte, so the dispatcher refuses it first (#8518)."""
    with pytest.raises(ValidationError, match="NUL"):
        SubprocessDispatcher().dispatch(["devops", "gh", "issue", "view", "a\x00b"])

    assert process_fake.calls == []


def test_the_arguments_after_devops_are_read_from_both_spellings() -> None:
    assert (
        devops_sub_args(["uv", "run", "devops", "config", "show"]),
        devops_sub_args(["devops", "repos", "list"]),
    ) == (["config", "show"], ["repos", "list"])


def test_the_real_dispatcher_starts_a_child_process() -> None:
    """The real dispatcher of the seam starts the entry module as a child, and no Typer app runs."""
    from devops_cli.ai.mcp import dispatcher as module

    assert isinstance(get_mcp_dispatcher(), SubprocessDispatcher)
    assert not hasattr(module, "InProcessDispatcher")


# ── The fake alone ───────────────────────────────────────────────────────────


def test_the_fake_records_each_call_with_its_timeout_and_environment(
    mcp_dispatcher: DispatcherFake,
) -> None:
    mcp_dispatcher.dispatch(["uv", "run", "devops", "config", "show"], timeout=30.0, env={"A": "b"})
    mcp_dispatcher.dispatch(["devops", "repos", "list"])

    assert mcp_dispatcher.calls == [
        DispatchCall(("uv", "run", "devops", "config", "show"), 30.0, {"A": "b"}),
        DispatchCall(("devops", "repos", "list"), DEFAULT_MCP_TOOL_SHORT_TIMEOUT_SECONDS, None),
    ]
    assert (mcp_dispatcher.call_count, mcp_dispatcher.last.sub_args) == (2, ("repos", "list"))


def test_the_latest_answer_that_matches_wins_and_the_rest_fall_back_to_success(
    mcp_dispatcher: DispatcherFake,
) -> None:
    mcp_dispatcher.answer("any command")
    mcp_dispatcher.answer("pods listed", command=["k8s", "pods"])
    mcp_dispatcher.answer("no pods", exit_code=3, command=["k8s", "pods", "--bad"])

    assert [
        mcp_dispatcher.dispatch(["devops", "k8s", "pods"]),
        mcp_dispatcher.dispatch(["devops", "k8s", "pods", "--bad"]),
        mcp_dispatcher.dispatch(["devops", "k8s", "nodes"]),
    ] == [(0, "pods listed"), (3, "no pods"), (0, "any command")]


def test_a_command_with_no_answer_succeeds_with_the_success_text(
    mcp_dispatcher: DispatcherFake,
) -> None:
    assert mcp_dispatcher.dispatch(["devops", "config"]) == (0, "Success")


def test_a_scripted_error_is_raised_by_the_dispatch_and_the_call_is_recorded(
    mcp_dispatcher: DispatcherFake,
) -> None:
    mcp_dispatcher.fail(RuntimeError("a handler ran"), command=["config"])

    with pytest.raises(RuntimeError, match="a handler ran"):
        mcp_dispatcher.dispatch(["devops", "config"])

    assert mcp_dispatcher.call_count == 1


def test_the_fixture_installs_the_fake_and_the_reset_brings_the_real_dispatcher_back(
    mcp_dispatcher: DispatcherFake,
) -> None:
    installed = get_mcp_dispatcher()
    reset_mcp_dispatcher()

    assert installed is mcp_dispatcher
    assert type(get_mcp_dispatcher()) is SubprocessDispatcher


def test_a_dispatcher_installed_by_hand_is_the_one_the_getter_returns() -> None:
    fake = DispatcherFake()

    install_mcp_dispatcher(fake)

    assert get_mcp_dispatcher() is fake
