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

`tini` starts `devops`, so the process is not PID 1 and the kernel delivers the second SIGTERM.
The process then stops inside the handler, and `main.py` never counts the command (#9219). So
`main.py` records the command in flight here, and this handler takes that record when the handler
before it is the default action. The export thread counts the command with the status
`terminated`, ends its open span, and then exports. When `main.py` claimed the count of its exit
before the signal, the export thread only ends the span, so the command counts once. A signal
between the claim and the two `emit` calls of `main.py` defers this handler: `main.py` runs it
after both calls, so the command counts once and its span ends with `terminated` (#9470, #9487).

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
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.defaults import DEFAULT_CHILD_STOP_GRACE_SECONDS

if TYPE_CHECKING:
    from types import FrameType

_EXPORT_SECONDS: Final[float] = 5.0
_TRACER_MODULE: Final[str] = "devops_cli.telemetry.tracer"
_PROCESS_MODULE: Final[str] = "devops_cli.core.process"
_INSTRUMENTS_MODULE: Final[str] = "devops_cli.telemetry.instruments"


@dataclass(frozen=True)
class CommandInFlight:
    """The command that runs now: its name, the time it started and its open span. `counted` is
    true when `main.py` already counted its exit, so the handler only ends the span."""

    name: str
    start_time: float
    span: Any
    counted: bool = False


# The command of `_delegate` that runs now, whether this handler took it, and whether `main.py`
# claimed the count of its exit first (#9470). `_DEFER_SIGTERM` holds a signal that came while
# `main.py` counts, and `_PENDING_SIGTERM` holds the handler that `main.py` runs after both points
# (#9487).
_COMMAND_IN_FLIGHT: CommandInFlight | None = None
_COMMAND_EXIT_RECORDED = False
_COMMAND_EXIT_COUNTED = False
_DEFER_SIGTERM = False
_PENDING_SIGTERM: tuple[SigtermExport, int, FrameType | None] | None = None


def command_labels(name: str, status: str) -> dict[str, str]:
    """The labels of one `devops_cli_command_total` point of the command `name`: its status, the
    caller of the process and the release of the running build (#9220).

    The imports stay in the function: the CLI starts with neither module, and this module loads
    before them. The `version` label keeps the series of two releases apart, because a Job gives
    its processes one `service.instance.id`.
    """
    from devops_cli import __version__
    from devops_cli.telemetry.instruments import caller_label

    return {
        "command": name,
        "status": status,
        "caller": caller_label(),
        "version": __version__,
    }


def record_command_in_flight(name: str, start_time: float, span: Any) -> None:
    """Record the command that runs now, so the SIGTERM handler can count its exit (#9219)."""
    global _COMMAND_IN_FLIGHT, _COMMAND_EXIT_RECORDED, _COMMAND_EXIT_COUNTED
    _COMMAND_IN_FLIGHT = CommandInFlight(name=name, start_time=start_time, span=span)
    _COMMAND_EXIT_RECORDED = False
    _COMMAND_EXIT_COUNTED = False
    _reset_sigterm_deferral()


def take_command_in_flight() -> CommandInFlight | None:
    """The command in flight, cleared. `command_exit_recorded` then names that one command. When
    `main.py` claimed the count first, the record has `counted` set."""
    global _COMMAND_IN_FLIGHT, _COMMAND_EXIT_RECORDED
    record = _COMMAND_IN_FLIGHT
    if record is not None:
        _COMMAND_IN_FLIGHT = None
        _COMMAND_EXIT_RECORDED = True
        if _COMMAND_EXIT_COUNTED:
            record = replace(record, counted=True)
    return record


def claim_command_exit() -> bool:
    """Claim the count of the command in flight for its own exit. False when the SIGTERM handler
    counted it first. After a claim the handler still ends the open span and counts nothing
    (#9470). The claim defers a SIGTERM until `run_deferred_sigterm()` (#9487)."""
    global _COMMAND_EXIT_COUNTED, _DEFER_SIGTERM
    # No call and no loop between the flag, the read and the write: CPython runs a Python signal
    # handler only at such a point, so the handler cannot take the record between them.
    _DEFER_SIGTERM = True
    claimed = not _COMMAND_EXIT_RECORDED
    _COMMAND_EXIT_COUNTED = claimed
    return claimed


def run_deferred_sigterm() -> None:
    """Run the SIGTERM handler that waited while `main.py` counted the exit (#9487). The deferral
    ends first, so a later signal takes the normal stop path."""
    global _DEFER_SIGTERM, _PENDING_SIGTERM
    _DEFER_SIGTERM = False
    pending = _PENDING_SIGTERM
    _PENDING_SIGTERM = None
    if pending is not None:
        handler, signum, frame = pending
        handler(signum, frame)


def _reset_sigterm_deferral() -> None:
    """Forget the deferral and the handler that waited for it."""
    global _DEFER_SIGTERM, _PENDING_SIGTERM
    _DEFER_SIGTERM = False
    _PENDING_SIGTERM = None


def command_exit_recorded() -> bool:
    """Whether the SIGTERM handler already counted the exit of the command in flight."""
    return _COMMAND_EXIT_RECORDED


def clear_command_in_flight() -> None:
    """Forget the command in flight, so no later exit counts it."""
    global _COMMAND_IN_FLIGHT, _COMMAND_EXIT_RECORDED, _COMMAND_EXIT_COUNTED
    _COMMAND_IN_FLIGHT = None
    _COMMAND_EXIT_RECORDED = False
    _COMMAND_EXIT_COUNTED = False
    _reset_sigterm_deferral()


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


def _end_terminated_span(span: Any) -> None:
    """Set `cli.status` to `terminated` on the open command span and end it once (#9219)."""
    if span is None:
        return
    span.set_attribute("cli.status", "terminated")
    span.end()


def _record_terminated_exit(record: CommandInFlight) -> None:
    """Count the command that the signal ends and end its span. The span work comes first: an
    `emit` can wait on a lock that the stopped main thread holds (#9219)."""
    _end_terminated_span(record.span)
    instruments = sys.modules.get(_INSTRUMENTS_MODULE)
    if record.counted or instruments is None:
        return
    instruments.emit(instruments.COMMAND_TOTAL, 1.0, command_labels(record.name, "terminated"))
    instruments.emit(
        instruments.COMMAND_DURATION,
        time.perf_counter() - record.start_time,
        {"command": record.name},
    )


def _export_sigterm_telemetry(record: CommandInFlight | None) -> None:
    """Count the command that SIGTERM ends, then export what the tracer holds (#9219). A fault of
    the count or of the span does not stop the export of #5916. The fault then goes on to the
    exception hook of the thread."""
    try:
        if record is not None:
            _record_terminated_exit(record)
    finally:
        _export_buffered_telemetry()


@dataclass(frozen=True)
class SigtermExport:
    """The SIGTERM handler that exports first, then does what `previous` did."""

    previous: Callable[[int, FrameType | None], Any] | int | None

    def __call__(self, signum: int, frame: FrameType | None) -> None:
        global _PENDING_SIGTERM
        stop = self.previous is None or self.previous == signal.SIG_DFL
        if stop and _DEFER_SIGTERM:
            # `main.py` counts the exit now, so this handler waits for both points (#9487).
            _PENDING_SIGTERM = (self, signum, frame)
            return
        if stop:
            _refuse_new_children()
        # The record is taken here, on the main thread, so a second signal finds none (#9219).
        record = take_command_in_flight() if stop else None
        export = threading.Thread(
            target=_export_sigterm_telemetry,
            args=(record,),
            name="devops-otel-sigterm",
            daemon=True,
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
    _reset_sigterm_deferral()
    if threading.current_thread() is not threading.main_thread():
        return
    current = signal.getsignal(signal.SIGTERM)
    if isinstance(current, SigtermExport):
        previous = current.previous
        signal.signal(signal.SIGTERM, signal.SIG_DFL if previous is None else previous)


__all__ = [
    "CommandInFlight",
    "SigtermExport",
    "claim_command_exit",
    "clear_command_in_flight",
    "command_exit_recorded",
    "command_labels",
    "install_sigterm_export",
    "record_command_in_flight",
    "run_deferred_sigterm",
    "take_command_in_flight",
    "uninstall_sigterm_export",
]
