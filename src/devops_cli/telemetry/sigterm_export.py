"""One more export of the process's telemetry when the process gets SIGTERM (#5916).

Kubernetes stops the pod of a Job for its deadline, an eviction or a node drain with SIGTERM, and
with SIGKILL when the grace period of the pod ends. The metrics since the last export of the
tracer were lost then. A process with no handler for SIGTERM stops at once and runs no `atexit`
hook. The kernel drops SIGTERM to a process that is PID 1 in its container and has no handler.
`devops` was PID 1 of the images, so SIGKILL ended it at the end of the grace period. The
entrypoint of each image starts `devops` under `tini`, which sends the SIGTERM on to it
(#8054, #8405).

`install_sigterm_export` sets a handler at the start of the CLI (`devops_cli.entry`). The handler
exports what the tracer holds (`flush_tracer`), then does what the handler before it did: it calls
a Python handler, ignores the signal when that handler ignored it, and else sets the default
action and sends SIGTERM to the process again. So the process stops as it did with no handler: the
signal ends it, or, as PID 1, it runs on until SIGKILL.

A handler that a block sets later replaces this one while the block runs and gives it back after,
such as `sigterm_raises` of a stage Job, whose kill exports at exit, and the stop of uvicorn in the
Service, which sends SIGTERM again when it ends.

A signal handler runs in the main thread between two bytecodes, and that thread can hold a lock
that the export needs. So the export runs in a thread of its own, and the handler waits for it for
at most `_EXPORT_SECONDS`, well below the grace period of 30 s that a pod has by default.

When the handler before is the default action or None, that branch ends the process, and the
children that devops started would run on as orphans (#8514). So the handler refuses a new child,
starts the stop of the recorded children beside the export, and waits for both on one deadline of
`DEFAULT_CHILD_STOP_GRACE_SECONDS`: a stop that stalls never drops the export. The stop runs in a
thread of its own, so it never waits on a lock that the interrupted thread holds. A handler before
that ignores the signal or handles it leaves the process running, so the children stay, and the
handler before owns the next step.
"""

from __future__ import annotations

import signal
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.defaults import DEFAULT_CHILD_STOP_GRACE_SECONDS

if TYPE_CHECKING:
    from types import FrameType

_EXPORT_SECONDS: Final[float] = 5.0
_TRACER_MODULE: Final[str] = "devops_cli.telemetry.tracer"
_PROCESS_MODULE: Final[str] = "devops_cli.core.process"


def _export_buffered_telemetry() -> None:
    """Export what the tracer holds. A process that never loaded the tracer has nothing to send,
    and an import here could wait for the import lock that the main thread holds."""
    tracer = sys.modules.get(_TRACER_MODULE)
    if tracer is not None:
        tracer.flush_tracer(_EXPORT_SECONDS)


def _refuse_new_children() -> None:
    """Refuse a child start from now on. A process that never loaded the seam started no child,
    and an import here could wait for the import lock that the main thread holds."""
    process = sys.modules.get(_PROCESS_MODULE)
    if process is not None:
        process.refuse_new_children()


def _stop_seam_children(sig: int) -> None:
    """Stop each child that the process seam recorded, and each of its descendants. A process that
    never loaded the seam started no child, and an import here could wait for the import lock."""
    process = sys.modules.get(_PROCESS_MODULE)
    if process is not None:
        process.stop_children(sig)


@dataclass(frozen=True)
class SigtermExport:
    """The SIGTERM handler that exports first, then does what `previous` did."""

    previous: Callable[[int, FrameType | None], Any] | int | None

    def __call__(self, signum: int, frame: FrameType | None) -> None:
        stop = self.previous is None or self.previous == signal.SIG_DFL
        if stop:
            _refuse_new_children()
        export = threading.Thread(
            target=_export_buffered_telemetry, name="devops-otel-sigterm", daemon=True
        )
        threads = [export]
        if stop:
            threads.append(
                threading.Thread(
                    target=_stop_seam_children,
                    args=(signum,),
                    name="devops-child-stop",
                    daemon=True,
                )
            )
        for thread in threads:
            thread.start()
        deadline = time.monotonic() + (
            DEFAULT_CHILD_STOP_GRACE_SECONDS if stop else _EXPORT_SECONDS
        )
        for thread in threads:
            thread.join(max(0.0, deadline - time.monotonic()))
        if callable(self.previous):
            self.previous(signum, frame)
        elif self.previous != signal.SIG_IGN:
            signal.signal(signum, signal.SIG_DFL)
            signal.raise_signal(signum)


def install_sigterm_export() -> None:
    """Make SIGTERM export the telemetry first, then do what the handler in place did. A second
    call keeps the one handler. Only the main thread can set a handler, so another thread sets
    none."""
    if threading.current_thread() is not threading.main_thread():
        return
    current = signal.getsignal(signal.SIGTERM)
    if isinstance(current, SigtermExport):
        return
    signal.signal(signal.SIGTERM, SigtermExport(current))


def uninstall_sigterm_export() -> None:
    """Set back the handler that `install_sigterm_export` replaced, when its handler is in place."""
    if threading.current_thread() is not threading.main_thread():
        return
    current = signal.getsignal(signal.SIGTERM)
    if isinstance(current, SigtermExport):
        previous = current.previous
        signal.signal(signal.SIGTERM, signal.SIG_DFL if previous is None else previous)


__all__ = ["SigtermExport", "install_sigterm_export", "uninstall_sigterm_export"]
