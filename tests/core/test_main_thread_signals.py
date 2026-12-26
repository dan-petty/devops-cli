"""Tests for the signals that a test sends to the main thread (`tests.support`)."""

from __future__ import annotations

import os
import select
import signal
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from tests.support.main_thread_signals import WAKE_SIGNAL, signals_to_main_thread
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS


@pytest.fixture
def handled() -> Iterator[list[int]]:
    """The signals that the main thread handled. Each handler writes one byte to a pipe, whose
    read end is the first entry, so a `poll` of the pipe ends when a handler ran."""
    read_end, write_end = os.pipe()
    numbers = [read_end]

    def handler(number: int, _frame: object) -> None:
        numbers.append(number)
        os.write(write_end, b"x")

    previous = {
        number: signal.signal(number, handler) for number in (signal.SIGUSR1, signal.SIGINT)
    }
    yield numbers
    for number, before in previous.items():
        signal.signal(number, before)
    os.close(read_end)
    os.close(write_end)


def _wait_for_a_handler(read_end: int) -> bool:
    """Whether a handler wrote its byte before the time limit of one `poll`, which is the call that
    `subprocess` waits in."""
    poller = select.poll()
    poller.register(read_end, select.POLLIN)
    if not poller.poll(THREAD_HANDOFF_BOUND_SECONDS * 1000):
        return False
    os.read(read_end, 1)
    return True


def _main_thread_is_blocked() -> Callable[[], bool]:
    """A condition that holds once the main thread slept at five reads in a row. A thread that only
    waits for the interpreter lock gets it between two reads, so the thread is in a system call."""
    status = Path(f"/proc/{os.getpid()}/stat")
    asleep: list[bool] = []

    def holds() -> bool:
        asleep.append(status.read_text().rpartition(")")[2].split()[0] == "S")
        return len(asleep) >= 5 and all(asleep[-5:])

    return holds


@pytest.mark.process_table
def test_a_signal_that_ends_no_system_call_still_gets_its_handler(
    handled: list[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A signal that another thread receives sets the flag of its handler and does not end the
    system call of the main thread. That is the state after a signal that comes just before the
    call starts (#11637)."""
    send = signal.pthread_kill

    def before_the_call(thread: int, number: int) -> None:
        send(thread if number == WAKE_SIGNAL else threading.get_ident(), number)

    monkeypatch.setattr(signal, "pthread_kill", before_the_call)

    with signals_to_main_thread((_main_thread_is_blocked(), signal.SIGUSR1)):
        in_time = _wait_for_a_handler(handled[0])

    assert (in_time, handled[1:]) == (True, [signal.SIGUSR1])


def test_each_signal_arrives_once_and_after_its_condition(handled: list[int]) -> None:
    """The second signal waits for the handler of the first one, and a wake adds no signal."""
    steps = (
        (lambda: True, signal.SIGUSR1),
        (lambda: handled[1:] == [signal.SIGUSR1], signal.SIGINT),
    )

    with signals_to_main_thread(*steps):
        in_time = [_wait_for_a_handler(handled[0]) for _ in steps]

    assert (in_time, handled[1:]) == ([True, True], [signal.SIGUSR1, signal.SIGINT])


def test_the_wake_handler_ends_with_the_block() -> None:
    """The block restores the handler that was in place, also when it sent no signal."""
    before = signal.getsignal(WAKE_SIGNAL)

    with signals_to_main_thread():
        inside = signal.getsignal(WAKE_SIGNAL)

    assert (inside == before, signal.getsignal(WAKE_SIGNAL)) == (False, before)
