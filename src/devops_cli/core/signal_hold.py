"""A hold of signals for a block that their handlers must not cut short.

It needs only `signal` and `threading`, so the SIGTERM handler can use it in a process that never
loaded the process seam.
"""

from __future__ import annotations

import signal
import threading
from typing import Any


class SignalHold:
    """Hold signals for a block that their handlers must not cut short.

    Python can run a signal handler after any bytecode. `core.process._run_child` holds SIGINT and
    SIGTERM while it starts a child: a `KeyboardInterrupt` in `Popen.__init__` after the exec loses
    the `Popen`, so nothing stops the child, and one in `_record_child` goes to `Popen.__exit__`,
    which waits 0.25 s and does not stop it (#8955). A handler of SIGTERM stops only the recorded
    children, so before the record it leaves this one (#11672). The SIGTERM stop of
    `telemetry.sigterm_export` holds SIGINT until it has sent SIGKILL, removed the private folders
    and set the default action (#9816). The pattern of the Python signal documentation for code that
    needs reliability is its own handler that records the signal and raises nothing. `release` puts
    the first handlers back and sends each held signal again, so the first handler acts after the
    block.

    A worker thread holds nothing: Python runs signal handlers in the main thread only, and
    `signal.signal` raises `ValueError` in another thread. A first handler that Python did not
    install (`signal.getsignal` gives None) cannot be set again, so it is not held either."""

    def __init__(self) -> None:
        self._first: dict[int, Any] = {}
        self._came: dict[int, bool] = {}

    @classmethod
    def start(cls, *signals: int) -> SignalHold:
        """Hold `signals`, SIGINT by default, in the main thread when a handler can be put back.

        When the process already ignores a signal (`SIG_IGN`), installing a Python handler would
        cause children started during the hold to reset the signal to `SIG_DFL` on exec, so the hold
        leaves `SIG_IGN` in place (#10004)."""
        hold = cls()
        if threading.current_thread() is not threading.main_thread():
            return hold
        try:
            for signum in signals or (signal.SIGINT,):
                first = signal.getsignal(signum)
                if first is not None and first != signal.SIG_IGN:
                    hold._first[signum], hold._came[signum] = first, False
                    signal.signal(signum, hold._note)
        except BaseException:
            # The handler of a signal that is not held yet can raise here.
            hold.restore()
            raise
        return hold

    def _note(self, signum: int, _frame: Any) -> None:
        self._came[signum] = True

    def release(self) -> None:
        """Put the first handlers back, and send each signal that came during the hold again, one
        time and in the order of `start`. A first handler can raise out of this call, but only
        after each handler is back and each held signal is sent."""
        try:
            self.restore()
            for signum, came in self._came.items():
                if came:
                    self._came[signum] = False
                    signal.raise_signal(signum)
        finally:
            if any(self._came.values()):
                self.release()

    def restore(self) -> None:
        """Put the first handlers back with no new signal, the last one first: SIGINT can then not
        raise before the handler of SIGTERM is back, also when it comes two times. A first handler
        that is back can raise in this call, and the others still go back. A handler that changed
        since stays."""
        try:
            while self._first:
                signum = next(reversed(self._first))
                if signal.getsignal(signum) == self._note:
                    signal.signal(signum, self._first[signum])
                del self._first[signum]
        finally:
            if self._first:
                self.restore()
