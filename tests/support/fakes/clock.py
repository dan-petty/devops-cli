"""The wall clock and waiting seam faked for tests, and the `clock` fixture that installs it (#1320).

Wall-clock reads are faked with `time-machine` with ticking turned off, so time moves only when a
test or a wait advances it. Waiting through `devops_cli.core.clock.sleep` or through the stdlib
fallback `time.sleep` shifts `time-machine`'s wall clock and the seam's monotonic reading by the
requested duration, returns at once, and appends `float(seconds)` to `waits`. `asyncio.sleep` is
never replaced, so event loops and libraries that call `asyncio.sleep` to yield keep their
scheduling. `subprocess` keeps a real wait too: `Popen.wait(timeout=)` polls for its child with
`time.sleep`, and a faked poll moves the clock by hours while a real child exits (#8001).
"""

from __future__ import annotations

import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace

import pytest
import time_machine

from devops_cli.core import clock as clock_seam


class ClockFake:
    """In-memory fake for the clock seam: shifts `time-machine` and records every wait.

    `after_each_sleep` and `after_each_reading` set a test action that runs after each wait or
    each read of the monotonic clock, so a test acts when the code under test reaches that point.
    """

    def __init__(self, traveller: time_machine.Traveller) -> None:
        self._traveller = traveller
        self._monotonic = 0.0
        self._lock = threading.Lock()
        self._sleep_barrier: threading.Barrier | None = None
        self._after_sleep: Callable[[], None] | None = None
        self._after_reading: Callable[[], None] | None = None
        self.waits: list[float] = []

    def sleep(self, seconds: float) -> None:
        """Record a synchronous wait, advance the wall and monotonic clocks, and return at once."""
        duration = float(seconds)
        barrier = self._sleep_barrier
        if barrier is not None:
            barrier.wait()
        with self._lock:
            self.waits.append(duration)
            self._traveller.shift(duration)
            self._monotonic += duration
        if self._after_sleep is not None:
            self._after_sleep()

    async def sleep_async(self, seconds: float) -> None:
        """Record an asynchronous wait, advance clocks, run callback, and yield cleanly."""
        import anyio

        duration = float(seconds)
        with self._lock:
            self.waits.append(duration)
            self._traveller.shift(duration)
            self._monotonic += duration
        if self._after_sleep is not None:
            self._after_sleep()
        await anyio.lowlevel.checkpoint()

    def after_each_sleep(self, action: Callable[[], None]) -> None:
        """Run `action` after each wait, once the clocks moved, so the world changes while the
        code under test waits. An exception from `action` leaves the wait, as an interrupt does."""
        self._after_sleep = action

    def after_each_reading(self, action: Callable[[], None]) -> None:
        """Run `action` after each read of the monotonic clock, once the reading is taken, so a
        test sees that a thread of the code under test reached a read, such as the start of a
        budget. `action` runs in the thread that reads the clock."""
        self._after_reading = action

    def monotonic(self) -> float:
        """The monotonic reading the clock seam reads."""
        reading = self._monotonic
        if self._after_reading is not None:
            self._after_reading()
        return reading

    def move_to(self, destination: time_machine.DestinationType) -> None:
        """Move the wall clock to `destination` without ticking or recording a wait."""
        with self._lock:
            self._traveller.move_to(destination, tick=False)

    def shift(self, delta: float | timedelta) -> None:
        """Advance the wall and monotonic clocks by `delta` without recording a wait."""
        seconds = delta.total_seconds() if isinstance(delta, timedelta) else float(delta)
        with self._lock:
            self._traveller.shift(seconds)
            self._monotonic += seconds

    @contextmanager
    def concurrent_sleeps(self, parties: int) -> Iterator[None]:
        """Hold `parties` concurrent `sleep` callers at a barrier before advancing the clock."""
        self._sleep_barrier = threading.Barrier(parties, timeout=5.0)
        try:
            yield
        finally:
            self._sleep_barrier = None


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[ClockFake]:
    """Start `time-machine` without ticking, route the clock seam and `time.sleep` through
    `ClockFake`, and leave `asyncio.sleep` and the waits of `subprocess` untouched."""
    # A wait on an event that nothing sets is a real wait, for the poll of `subprocess` only.
    monkeypatch.setattr(subprocess, "time", SimpleNamespace(sleep=threading.Event().wait))
    travel = time_machine.travel(time.time(), tick=False)
    traveller = travel.start()
    try:
        fake = ClockFake(traveller)
        monkeypatch.setattr(clock_seam, "sleep", fake.sleep)
        monkeypatch.setattr(clock_seam, "sleep_async", fake.sleep_async)
        monkeypatch.setattr(clock_seam, "monotonic", fake.monotonic)
        monkeypatch.setattr(time, "sleep", fake.sleep)
        yield fake
    finally:
        travel.stop()
