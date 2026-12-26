"""Tests for `SignalHold`: the dispositions that it leaves, and the signals that it sends again."""

from __future__ import annotations

import signal
import subprocess
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from devops_cli.core import process
from devops_cli.core.process import get_process_runner, run_subprocess
from devops_cli.core.signal_hold import SignalHold
from tests.support.fakes.process import popen_answering

HELD_SIGNALS = [signal.SIGINT, signal.SIGTERM]
STARTS = ["run", "spawn_sandbox", "spawn_attached"]


class _FirstHandlerRan(Exception):
    """The handler that was in place before the hold ran."""


def _first_handler(signum: int, _frame: Any) -> None:
    raise _FirstHandlerRan(signum)


@pytest.fixture
def disposition() -> Iterator[Callable[[int, Any], Any]]:
    """Set the disposition of a signal for the test."""
    previous = {signum: signal.getsignal(signum) for signum in HELD_SIGNALS}
    yield signal.signal
    for signum, handler in previous.items():
        signal.signal(signum, handler)


def _on_start(monkeypatch: pytest.MonkeyPatch, start: Callable[[], None]) -> None:
    """Run `start` inside each start of a child. The child then ends with the exit code 0."""
    answered = popen_answering(lambda args, **_call: subprocess.CompletedProcess(args, 0, "ok", ""))

    def popen(*args: Any, **kwargs: Any) -> Any:
        start()
        return answered(*args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)


@pytest.mark.parametrize("signum", HELD_SIGNALS)
def test_an_ignored_signal_stays_ignored_for_the_parent_and_the_child(
    monkeypatch: pytest.MonkeyPatch, disposition: Callable[[int, Any], Any], signum: int
) -> None:
    """A Python handler in place of `SIG_IGN` makes the child reset the signal to `SIG_DFL` on exec,
    so the hold leaves `SIG_IGN` in place (#10004, #11672)."""
    seen: list[Any] = []
    _on_start(monkeypatch, lambda: seen.append(signal.getsignal(signum)))
    disposition(signum, signal.SIG_IGN)

    run_subprocess(["demo-cmd"], capture_output=True, text=True, check=True, quiet=True)

    assert [*seen, signal.getsignal(signum)] == [signal.SIG_IGN, signal.SIG_IGN]


@pytest.mark.parametrize("signum", HELD_SIGNALS)
def test_the_start_of_a_child_holds_the_signal_and_puts_the_first_handler_back(
    monkeypatch: pytest.MonkeyPatch, disposition: Callable[[int, Any], Any], signum: int
) -> None:
    """The first handler is the same object after a call that ends normally (#8955, #11672)."""
    seen: list[Any] = []
    _on_start(monkeypatch, lambda: seen.append(signal.getsignal(signum)))
    disposition(signum, _first_handler)

    run_subprocess(["demo-cmd"], capture_output=True, text=True, check=True, quiet=True)

    assert ([handler is _first_handler for handler in seen], signal.getsignal(signum)) == (
        [False],
        _first_handler,
    )


@pytest.mark.parametrize("signum", HELD_SIGNALS)
def test_a_signal_in_a_start_that_fails_reaches_the_first_handler(
    monkeypatch: pytest.MonkeyPatch, disposition: Callable[[int, Any], Any], signum: int
) -> None:
    """The program of a child can be absent. A SIGTERM that is lost there leaves a process that its
    supervisor must kill (#11672)."""

    def fail() -> None:
        signal.raise_signal(signum)
        raise FileNotFoundError("demo-cmd")

    _on_start(monkeypatch, fail)
    disposition(signum, _first_handler)

    with pytest.raises(_FirstHandlerRan) as ran:
        run_subprocess(["demo-cmd"], capture_output=True, text=True, check=False, quiet=True)

    assert (ran.value.args, signal.getsignal(signum)) == ((signum,), _first_handler)


def _noted(came: list[int]) -> Callable[[int, Any], None]:
    """A handler that notes its signal, then raises."""

    def handler(signum: int, _frame: Any) -> None:
        came.append(signum)
        raise _FirstHandlerRan(signum)

    return handler


@pytest.mark.parametrize("order", [HELD_SIGNALS, HELD_SIGNALS[::-1]])
@pytest.mark.parametrize("method", STARTS)
def test_both_signals_in_a_start_that_fails_reach_their_first_handlers(
    monkeypatch: pytest.MonkeyPatch,
    disposition: Callable[[int, Any], Any],
    method: str,
    order: list[int],
) -> None:
    """The handler of the Ctrl+C raises out of the only `release` of this call. The SIGTERM still
    goes, and it goes last, so the caller sees the stop of the process (#11672)."""
    came: list[int] = []
    first = _noted(came)

    def fail() -> None:
        for signum in order:
            signal.raise_signal(signum)
        raise FileNotFoundError("demo-cmd")

    _on_start(monkeypatch, fail)
    for signum in HELD_SIGNALS:
        disposition(signum, first)

    with pytest.raises(_FirstHandlerRan) as ran:
        getattr(get_process_runner(), method)(["demo-cmd"])

    assert (came, ran.value.args, [signal.getsignal(signum) for signum in HELD_SIGNALS]) == (
        HELD_SIGNALS,
        (signal.SIGTERM,),
        [first, first],
    )


@pytest.mark.parametrize("signum", HELD_SIGNALS)
@pytest.mark.parametrize("fails", [False, True])
@pytest.mark.parametrize("method", STARTS)
def test_a_signal_while_the_first_handlers_go_back_leaves_no_handler_of_the_hold(
    monkeypatch: pytest.MonkeyPatch,
    disposition: Callable[[int, Any], Any],
    method: str,
    fails: bool,
    signum: int,
) -> None:
    """The signal comes just before the first handler of SIGTERM is back. A handler of the hold that
    stays there makes the process ignore each later SIGTERM (#11672)."""
    came: list[int] = []
    first = _noted(came)

    def start() -> None:
        if fails:
            raise FileNotFoundError("demo-cmd")

    def put(number: int, handler: Any) -> Any:
        if number == signal.SIGTERM and handler is first and not came:
            signal.raise_signal(signum)
        return disposition(number, handler)

    _on_start(monkeypatch, start)
    for number in HELD_SIGNALS:
        disposition(number, first)
    monkeypatch.setattr(signal, "signal", put)

    with pytest.raises(_FirstHandlerRan) as ran:
        getattr(get_process_runner(), method)(["demo-cmd"])

    assert (came, ran.value.args, [signal.getsignal(number) for number in HELD_SIGNALS]) == (
        [signum],
        (signum,),
        [first, first],
    )


@pytest.mark.parametrize("method", STARTS)
def test_two_ctrl_c_while_the_first_handlers_go_back_leave_no_handler_of_the_hold(
    monkeypatch: pytest.MonkeyPatch, disposition: Callable[[int, Any], Any], method: str
) -> None:
    """The second Ctrl+C comes when `restore` goes on after the first one, before its `try`. So the
    handler of SIGTERM must be back before the one of SIGINT can raise (#11672)."""
    came: list[int] = []
    first = _noted(came)
    restore = SignalHold.restore

    def fail() -> None:
        raise FileNotFoundError("demo-cmd")

    def put(number: int, handler: Any) -> Any:
        if number == signal.SIGTERM and handler is first and not came:
            signal.raise_signal(signal.SIGINT)
        return disposition(number, handler)

    def interrupted(hold: SignalHold) -> None:
        if came:
            signal.raise_signal(signal.SIGINT)
        restore(hold)

    _on_start(monkeypatch, fail)
    for number in HELD_SIGNALS:
        disposition(number, first)
    monkeypatch.setattr(signal, "signal", put)
    monkeypatch.setattr(SignalHold, "restore", interrupted)

    with pytest.raises(_FirstHandlerRan) as ran:
        getattr(get_process_runner(), method)(["demo-cmd"])

    assert (ran.value.args, [signal.getsignal(number) for number in HELD_SIGNALS]) == (
        (signal.SIGINT,),
        [first, first],
    )


def test_a_signal_while_the_hold_starts_reaches_its_first_handler_and_starts_no_child(
    monkeypatch: pytest.MonkeyPatch, disposition: Callable[[int, Any], Any]
) -> None:
    """The SIGTERM comes when SIGINT is held and SIGTERM is not yet. A handler of the hold that stays
    on SIGINT makes the process ignore each later Ctrl+C (#11672)."""
    came: list[int] = []
    first = _noted(came)
    started: list[bool] = []

    def put(number: int, handler: Any) -> Any:
        if number == signal.SIGTERM and not came:
            signal.raise_signal(number)
        return disposition(number, handler)

    _on_start(monkeypatch, lambda: started.append(True))
    for number in HELD_SIGNALS:
        disposition(number, first)
    monkeypatch.setattr(signal, "signal", put)

    with pytest.raises(_FirstHandlerRan) as ran:
        run_subprocess(["demo-cmd"], capture_output=True, text=True, check=True, quiet=True)

    assert (ran.value.args, started, [signal.getsignal(number) for number in HELD_SIGNALS]) == (
        (signal.SIGTERM,),
        [],
        [first, first],
    )


def test_a_first_handler_that_sets_another_one_keeps_it(
    monkeypatch: pytest.MonkeyPatch, disposition: Callable[[int, Any], Any]
) -> None:
    """`_raise_killed` sets the default action, so a second SIGTERM ends the process. The signal can
    come as soon as this handler is back, before the hold drops its record. The handler of SIGINT
    still goes back (#11672)."""
    came: list[int] = []

    def first(signum: int, _frame: Any) -> None:
        came.append(signum)
        disposition(signum, signal.SIG_DFL)
        raise _FirstHandlerRan(signum)

    def fail() -> None:
        raise FileNotFoundError("demo-cmd")

    def put(number: int, handler: Any) -> Any:
        previous = disposition(number, handler)
        if handler is first and not came:
            signal.raise_signal(number)
        return previous

    _on_start(monkeypatch, fail)
    disposition(signal.SIGINT, _first_handler)
    disposition(signal.SIGTERM, first)
    monkeypatch.setattr(signal, "signal", put)

    with pytest.raises(_FirstHandlerRan) as ran:
        run_subprocess(["demo-cmd"], capture_output=True, text=True, check=True, quiet=True)

    assert (ran.value.args, [signal.getsignal(number) for number in HELD_SIGNALS]) == (
        (signal.SIGTERM,),
        [_first_handler, signal.SIG_DFL],
    )


@pytest.mark.parametrize("method", STARTS)
def test_a_sigterm_in_the_start_of_a_child_finds_the_child_recorded(
    monkeypatch: pytest.MonkeyPatch, disposition: Callable[[int, Any], Any], method: str
) -> None:
    """A handler of SIGTERM stops the recorded children, so it runs after the record (#11672)."""
    recorded: list[int] = []
    _on_start(monkeypatch, lambda: signal.raise_signal(signal.SIGTERM))
    disposition(signal.SIGTERM, lambda *_: recorded.append(len(process._LIVE_CHILDREN)))
    monkeypatch.setattr(process, "_LIVE_CHILDREN", {})

    getattr(get_process_runner(), method)(["demo-cmd"])

    assert recorded == [1]
