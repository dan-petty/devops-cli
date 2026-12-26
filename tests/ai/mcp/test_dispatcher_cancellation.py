"""Dispatcher cancellation probe and slot release tests (#9787)."""

from __future__ import annotations

import subprocess
import sys
import threading

import anyio

from devops_cli.ai.mcp.dispatcher import SubprocessDispatcher
from devops_cli.config.constants import CONST_DEVOPS_CLI_ENTRY_MODULE
from devops_cli.config.defaults import (
    DEFAULT_SHELL_STOP_GRACE_SECONDS,
    DEFAULT_TF_INTERRUPT_GRACE_SECONDS,
)
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

_ENTRY_ARGV = [sys.executable, "-P", "-W", "ignore", "-m", CONST_DEVOPS_CLI_ENTRY_MODULE]


async def test_stopped_call_cancels_child_and_frees_slot(process_fake: ProcessFake) -> None:
    """A cancelled AnyIO task causes the dispatcher's `cancel_probe` to raise, re-raises the
    cancellation, and frees the slot for the next call."""
    started = anyio.Event()
    raised_in_child: list[BaseException] = []

    def wait_for_cancel(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        assert call.cancel_probe is not None
        anyio.from_thread.run_sync(started.set)
        while True:
            try:
                call.cancel_probe()
            except BaseException as exc:
                raised_in_child.append(exc)
                raise
            threading.Event().wait(0.01)

    answers = [
        ProcessAnswer(side_effect=wait_for_cancel),
        ProcessAnswer(stdout="second ok"),
    ]
    process_fake.answer(_ENTRY_ARGV, lambda _call: answers.pop(0))
    dispatcher = SubprocessDispatcher(max_commands=1)

    async def run_first() -> None:
        await anyio.to_thread.run_sync(
            dispatcher.dispatch,
            ["devops", "gh", "issue", "triage"],
            60.0,
            abandon_on_cancel=False,
        )

    async with anyio.create_task_group() as tg:
        tg.start_soon(run_first)
        await started.wait()
        tg.cancel_scope.cancel()

    assert process_fake.calls[0].cancel_probe is not None
    assert len(raised_in_child) == 1
    assert isinstance(raised_in_child[0], anyio.get_cancelled_exc_class())
    assert dispatcher.dispatch(["devops", "k8s", "status"], timeout=5.0) == (0, "second ok")


def test_normal_child_keeps_its_result_and_frees_slot(process_fake: ProcessFake) -> None:
    """A normal child returns its exit code and combined stdout/stderr, and frees the slot."""
    answers = [
        ProcessAnswer(returncode=7, stdout="out", stderr="err"),
        ProcessAnswer(returncode=0, stdout="next"),
    ]
    process_fake.answer(_ENTRY_ARGV, lambda _call: answers.pop(0))
    dispatcher = SubprocessDispatcher(max_commands=1)

    code, output = dispatcher.dispatch(["devops", "k8s", "status"], timeout=5.0)

    assert code == 7
    assert "out" in output
    assert "err" in output
    assert dispatcher.dispatch(["devops", "k8s", "pods"], timeout=5.0) == (0, "next")


def test_default_probe_in_plain_thread_returns_without_error(process_fake: ProcessFake) -> None:
    """Outside an AnyIO worker thread, the dispatcher's `cancel_probe` catches `RuntimeError` and
    returns cleanly."""
    probed = False

    def invoke_probe(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        nonlocal probed
        assert call.cancel_probe is not None
        call.cancel_probe()
        probed = True
        return subprocess.CompletedProcess(list(call.argv), 0, stdout="plain ok", stderr="")

    process_fake.answer(_ENTRY_ARGV, ProcessAnswer(side_effect=invoke_probe))
    result_box: list[tuple[int, str]] = []

    def worker() -> None:
        result_box.append(
            SubprocessDispatcher(max_commands=1).dispatch(["devops", "k8s", "status"])
        )

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(THREAD_HANDOFF_BOUND_SECONDS)

    assert probed is True
    assert result_box == [(0, "plain ok")]


def test_timeout_slot_returns_124_and_frees_slot(process_fake: ProcessFake) -> None:
    """A child that raises `subprocess.TimeoutExpired` returns 124 and frees the slot for the next
    call."""
    answers = [
        ProcessAnswer(side_effect=subprocess.TimeoutExpired(cmd=_ENTRY_ARGV, timeout=1)),
        ProcessAnswer(stdout="recovered"),
    ]
    process_fake.answer(_ENTRY_ARGV, lambda _call: answers.pop(0))
    dispatcher = SubprocessDispatcher(max_commands=1)

    code, output = dispatcher.dispatch(["devops", "k8s", "pods"], timeout=1)

    assert code == 124
    assert "Command timed out after 1 seconds" in output
    assert dispatcher.dispatch(["devops", "k8s", "pods"], timeout=5) == (0, "recovered")


def test_a_tf_apply_call_waits_until_the_nested_devops_let_tofu_save_its_state(
    process_fake: ProcessFake,
) -> None:
    """The nested `devops` waits up to its own grace for `tofu` after an interrupt, so the grace of
    the call is longer. A command that changes no OpenTofu state keeps the plain stop."""
    dispatcher = SubprocessDispatcher(max_commands=1)

    dispatcher.dispatch(["devops", "tf", "apply", "--auto-approve", "."], timeout=600.0)
    dispatcher.dispatch(["devops", "tf", "plan", "."], timeout=300.0)

    apply, plan = (call.interrupt_grace for call in process_fake.calls)
    assert plan is None
    assert apply is not None
    assert apply > DEFAULT_TF_INTERRUPT_GRACE_SECONDS + DEFAULT_SHELL_STOP_GRACE_SECONDS
