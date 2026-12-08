"""The real-sleep budget of a test, and the poll exemption of `wait_until` (#4669, #6696, #9079).

The floor charges each real `time.sleep` and `clock.sleep_async` to the test that started the
thread that made it, and fails a test whose charge passes `REAL_SLEEP_BUDGET_SECONDS`. A thread
keeps the test that started it, so a thread that a test leaves running charges that test and not
the test that happens to run later. A charge that arrives after its owner test ended goes to the
late ledger, which the session reports at its end. A thread that no test started charges nothing.

`tests/conftest.py` records the owner of a new thread from its `threading.Thread.start` wrapper,
and opens and closes the window of each test. A new thread gets the owner of the thread that calls
`start`, so a thread that a leaked thread starts keeps the test of the leaked thread. The windows
are a stack, because an inner `pytester` session runs in the process of the test that starts it:
the inner test charges its own sleeps, and the outer test keeps the total it had.

A poll of `wait_until` waits for another thread, and a loaded host can keep that thread waiting for
longer than the budget, so the poll sleeps of the current thread are charged nothing: `wait_until`
enters `poll_sleep()` around each poll, and a real sleep outside a poll is charged as before. The
exemption is thread-local, so a sleep of another thread is charged as before.
"""

from __future__ import annotations

import threading
import weakref
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Final

REAL_SLEEP_BUDGET_SECONDS: Final[float] = 0.25
"""How much real sleep a test may take before the floor fails it."""

_LOCK = threading.RLock()
_POLL_DEPTH = threading.local()
_OWNERS: weakref.WeakKeyDictionary[threading.Thread, str] = weakref.WeakKeyDictionary()


@dataclass(eq=False)
class TestWindow:
    """The charge of one test, open between `begin_test` and `end_test`. Two windows compare by
    identity, so the window of an inner test and the window of the test that started it stay
    apart even when both carry the same charge."""

    nodeid: str
    seconds: float = 0.0
    replaced_owner: str | None = None


@dataclass
class _LateCharge:
    """The sleep that arrived after its owner test ended, and the thread that made it last."""

    seconds: float = 0.0
    thread_name: str = ""


_WINDOWS: list[TestWindow] = []
_LATE_CHARGES: dict[str, _LateCharge] = {}


def begin_test(nodeid: str) -> TestWindow:
    """Open the window of the test `nodeid`, record the current thread as owned by that test, and
    drop an earlier late charge of the nodeid: a charge of a session that ran before this one in
    the same process must not add to the charge of this one (#9079)."""
    window = TestWindow(nodeid=nodeid)
    current = threading.current_thread()
    with _LOCK:
        _LATE_CHARGES.pop(nodeid, None)
        window.replaced_owner = _OWNERS.get(current)
        _OWNERS[current] = nodeid
        _WINDOWS.append(window)
    return window


def end_test(window: TestWindow) -> None:
    """Close the window that `begin_test` opened, and put the owner of the current thread back."""
    current = threading.current_thread()
    with _LOCK:
        if window in _WINDOWS:
            _WINDOWS.remove(window)
        if window.replaced_owner is None:
            _OWNERS.pop(current, None)
        else:
            _OWNERS[current] = window.replaced_owner


def owner_of_current_thread() -> str | None:
    """The nodeid of the test that owns the current thread, or None for a thread that no test
    started."""
    with _LOCK:
        return _OWNERS.get(threading.current_thread())


def own_thread(thread: threading.Thread, nodeid: str) -> None:
    """Record the test `nodeid` as the owner of `thread`, so a sleep of the thread is charged to
    that test."""
    with _LOCK:
        _OWNERS[thread] = nodeid


def disown_thread(thread: threading.Thread) -> None:
    """Forget the owner of `thread`, for a thread that never started."""
    with _LOCK:
        _OWNERS.pop(thread, None)


def charge(seconds: float) -> None:
    """Charge the real sleep of `seconds` to the test that started the current thread: to the open
    window of that test at any level of the stack, or to the late ledger when that window is
    closed. Charge nothing to a thread that no test started, and nothing inside a poll of
    `wait_until`."""
    if seconds <= 0 or poll_depth() > 0:
        return
    current = threading.current_thread()
    with _LOCK:
        nodeid = _OWNERS.get(current)
        if nodeid is None:
            return
        for window in reversed(_WINDOWS):
            if window.nodeid == nodeid:
                window.seconds += seconds
                return
        late = _LATE_CHARGES.setdefault(nodeid, _LateCharge())
        late.seconds += seconds
        late.thread_name = current.name


def charged_seconds() -> float:
    """The real sleep, in seconds, that the test whose window is on top of the stack is charged;
    0.0 outside a test."""
    with _LOCK:
        return _WINDOWS[-1].seconds if _WINDOWS else 0.0


def take_late_charges(nodeids: Iterable[str]) -> dict[str, tuple[float, str]]:
    """Remove and return the late charge of each nodeid in `nodeids` that has one, as
    `{nodeid: (seconds, thread name)}`."""
    with _LOCK:
        taken: dict[str, tuple[float, str]] = {}
        for nodeid in nodeids:
            late = _LATE_CHARGES.pop(nodeid, None)
            if late is not None:
                taken[nodeid] = (late.seconds, late.thread_name)
        return taken


def poll_depth() -> int:
    """How many polls of `wait_until` the current thread is inside."""
    return int(getattr(_POLL_DEPTH, "depth", 0))


@contextmanager
def poll_sleep() -> Iterator[None]:
    """Charge no real sleep that the current thread makes inside the block, as a poll of
    `wait_until` does: the thread waits for another thread, which a loaded host stretches."""
    depth = poll_depth()
    _POLL_DEPTH.depth = depth + 1
    try:
        yield
    finally:
        _POLL_DEPTH.depth = depth
