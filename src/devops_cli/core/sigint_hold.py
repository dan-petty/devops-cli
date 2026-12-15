"""A hold of SIGINT for a block that a `KeyboardInterrupt` must not cut short.

It needs only `signal` and `threading`, so the SIGTERM handler can use it in a process that never
loaded the process seam.
"""

from __future__ import annotations

import signal
import threading
from typing import Any


class SigintHold:
    """Hold a Ctrl+C for a block that a `KeyboardInterrupt` must not cut short.

    Python can raise `KeyboardInterrupt` after any bytecode. `core.process._run_child` holds SIGINT
    while it starts a child (#8955): one that comes in `Popen.__init__` after the exec loses the
    `Popen`, so nothing stops the child, and one in `_record_child` goes to `Popen.__exit__`, which
    waits 0.25 s and does not stop it. The SIGTERM stop of `telemetry.sigterm_export` holds SIGINT
    until it has sent SIGKILL, removed the private folders and set the default action (#9816). The
    pattern of the Python signal documentation for code that needs reliability is its own SIGINT
    handler that records the signal and raises nothing. `release` puts the first handler back and
    sends a held signal again, so the first handler acts after the block.

    A worker thread holds nothing: Python runs signal handlers in the main thread only, and
    `signal.signal` raises `ValueError` in another thread. A first handler that Python did not
    install (`signal.getsignal` gives None) cannot be set again, so it is not held either."""

    def __init__(self, previous: Any = None) -> None:
        self._previous = previous
        self._held = False
        self._active = previous is not None

    @classmethod
    def start(cls) -> SigintHold:
        """Hold SIGINT, in the main thread when a handler can be put back.

        When the process already ignores SIGINT (`SIG_IGN`), installing a Python handler would
        cause children started during the hold to reset SIGINT to `SIG_DFL` on exec, so return a
        no-op hold and preserve `SIG_IGN` (#10004)."""
        if threading.current_thread() is not threading.main_thread():
            return cls()
        previous = signal.getsignal(signal.SIGINT)
        if previous is None or previous == signal.SIG_IGN:
            return cls()
        hold = cls(previous)
        signal.signal(signal.SIGINT, hold._note)
        return hold

    def _note(self, signum: int, frame: Any) -> None:
        self._held = True

    def release(self) -> None:
        """Put the first handler back, and send SIGINT again if one came during the hold."""
        if not self._active:
            return
        self._active = False
        signal.signal(signal.SIGINT, self._previous)
        if self._held:
            self._held = False
            signal.raise_signal(signal.SIGINT)

    def restore(self) -> None:
        """Put the first handler back with no new signal: `_run_child` ended, or raised."""
        if self._active:
            self._active = False
            signal.signal(signal.SIGINT, self._previous)
