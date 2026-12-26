"""Signals that a test sends to the main thread while that thread waits in a system call."""

from __future__ import annotations

import contextlib
import signal
import threading
from collections.abc import Callable, Iterator
from typing import Final

from tests.support.waits import POLL_INTERVAL_SECONDS, THREAD_HANDOFF_BOUND_SECONDS

WAKE_SIGNAL: Final[signal.Signals] = signal.SIGURG
"""The signal that only ends a system call early. Its default action is to do nothing."""


@contextlib.contextmanager
def signals_to_main_thread(*steps: tuple[Callable[[], bool], signal.Signals]) -> Iterator[None]:
    """Send the signal of each step to the main thread, once and in order, when the condition of
    the step holds. The main thread runs the block at that time.

    CPython runs a handler between two bytecodes, or when a system call ends early. A signal that
    comes after the last check of the interpreter and before the start of the call does neither, so
    its handler waits for the end of the call, such as the whole time limit of a child (#11637).
    So `WAKE_SIGNAL` ends the system calls of the main thread at each poll interval up to the end
    of the block. Python starts such a call again (PEP 475), so the code under test sees no wake."""
    main_thread = threading.main_thread().ident or 0
    over = threading.Event()

    def send() -> None:
        left = list(steps)
        while not over.wait(POLL_INTERVAL_SECONDS):
            due = bool(left) and left[0][0]()
            signal.pthread_kill(main_thread, left.pop(0)[1] if due else WAKE_SIGNAL)

    previous = signal.signal(WAKE_SIGNAL, lambda *_: None)
    sender = threading.Thread(target=send, daemon=True)
    sender.start()
    try:
        yield
    finally:
        over.set()
        sender.join(THREAD_HANDOFF_BOUND_SECONDS)
        signal.signal(WAKE_SIGNAL, previous)
