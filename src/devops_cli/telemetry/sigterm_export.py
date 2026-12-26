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
that the export needs. So the export runs in a thread of its own, and the handler waits for it
until `_EXPORT_SECONDS` after its start, well below the grace period of 30 s that a pod has by
default. The count of the command comes first in that thread, so the flush gets the time that is
left until `_EXPORT_MARGIN_SECONDS` before the end of the wait. So a flush that keeps to its bound
ends before the handler stops waiting for it (ARCHITECTURE.md, Nested Time Limits). A flush that
first waits for another flush can run past that point; the handler then stops waiting at its end.

When the handler before is the default action or None, that branch ends the process, and the
children that devops started would run on as orphans (#8514). So the handler refuses a new child
and starts the export on its thread. Then it runs the stop of the recorded children itself: the
walk, SIGTERM, the stop grace, SIGKILL to each survivor and the removal of the private folders.
A child with an `interrupt_grace`, such as `tofu apply`, gets one SIGINT and its own, longer grace.
The stop takes no lock (#9818). Only after the stop does the handler wait for the export, set the
default action and send SIGTERM again. So the steps run in sequence, and the process ends only
after the SIGKILL and the removal (#9816). A stalled export never delays the stop, and a stalled
stop never cuts the export short. A second SIGTERM during the stop starts no second stop. The stop
holds SIGINT, so a Ctrl+C cuts off no step of it. A fault of the export start or of the stop goes
to `sys.excepthook`. The stop still runs when the export thread does not start, and the handler
still sends SIGTERM again. A handler before that ignores
the signal or handles it leaves the process running, so the children stay, and the handler before
owns the next step.
"""

from __future__ import annotations

import signal
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Final

from devops_cli.core.signal_hold import SignalHold
from devops_cli.telemetry.severity import SEVERITY_LABEL, Severity

if TYPE_CHECKING:
    from types import FrameType

# The handler waits for the export thread until this long after its start. A nested devops exports
# for this long inside the stop grace of its parent (`DEFAULT_CHILD_STOP_GRACE_SECONDS`).
_EXPORT_SECONDS: Final[float] = 5.0
# The flush of the export ends this long before the handler stops waiting for it.
_EXPORT_MARGIN_SECONDS: Final[float] = 1.0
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
# Whether the handler runs the stop of the recorded children now. A second SIGTERM during the stop
# returns at once, so it starts no second stop and the first stop still ends (#9816).
_STOP_RUNNING = False


def command_labels(name: str, status: str, severity: str) -> dict[str, str]:
    """The labels of one `devops_cli_command_total` point of the command `name`: its status, its
    severity, the caller of the process and the release of the running build (#9220, #10631).

    The imports stay in the function: the CLI starts with neither module, and this module loads
    before them. The `version` label keeps the series of two releases apart, because a Job gives
    its processes one `service.instance.id`.
    """
    from devops_cli import __version__
    from devops_cli.telemetry.instruments import caller_label

    return {
        "command": name,
        "status": status,
        SEVERITY_LABEL: severity,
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


def _export_buffered_telemetry(flush_until: float) -> None:
    """Export what the tracer holds, until the monotonic time `flush_until`. A process that never
    loaded the tracer has nothing to send, and an import here could wait for the import lock that
    the main thread holds."""
    tracer = sys.modules.get(_TRACER_MODULE)
    if tracer is not None:
        tracer.flush_tracer(max(0.0, flush_until - time.monotonic()))


def _refuse_new_children() -> None:
    """Refuse a child start from now on. A process that never loaded the seam started no child,
    and an import here could wait for the import lock that the main thread holds."""
    process = sys.modules.get(_PROCESS_MODULE)
    if process is not None:
        process.refuse_new_children()


def _stop_seam_children(sig: int) -> None:
    """Stop each child that the process seam recorded, and each of its descendants, and remove
    the private folders, on the thread of the handler (#9816). A process that never loaded the seam
    started no child, and an import here could wait for the import lock."""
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
    instruments.emit(
        instruments.COMMAND_TOTAL,
        1.0,
        command_labels(record.name, "terminated", Severity.HANDLED_ERROR),
    )
    instruments.emit(
        instruments.COMMAND_DURATION,
        time.perf_counter() - record.start_time,
        {"command": record.name},
    )


def _export_sigterm_telemetry(record: CommandInFlight | None, flush_until: float) -> None:
    """Count the command that SIGTERM ends, then export what the tracer holds until the monotonic
    time `flush_until` (#9219). A fault of the count or of the span does not stop the export of
    #5916. The fault then goes on to the exception hook of the thread."""
    try:
        if record is not None:
            _record_terminated_exit(record)
    finally:
        _export_buffered_telemetry(flush_until)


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
            self._stop(signum)
            return
        start = time.monotonic()
        _wait_for_export(_start_export(None, start), start)
        if callable(self.previous):
            self.previous(signum, frame)

    @staticmethod
    def _stop(signum: int) -> None:
        """Refuse new children, start the export, stop the recorded children on this thread, then
        wait for the export and end the process with the default action (#9816). A fault goes to
        `sys.excepthook`. The stop still runs when the export thread does not start, and the
        process still ends."""
        global _STOP_RUNNING
        if _STOP_RUNNING:
            return
        # A Ctrl+C would end the stop before the SIGKILL and the removal of the folders, or skip
        # the default action and the reset of the guard, so each later SIGTERM did nothing. The stop
        # holds SIGINT, and sends a held one again only when the process lives on. A Ctrl+C before
        # the hold is in place leaves no guard set.
        try:
            _STOP_RUNNING = True
            hold = SignalHold.start()
        except BaseException:
            _STOP_RUNNING = False
            raise
        start = time.monotonic()
        export: threading.Thread | None = None
        try:
            try:
                _refuse_new_children()
                # The record is taken here, on the main thread, so a second signal finds none
                # (#9219).
                record = take_command_in_flight()
                try:
                    export = _start_export(record, start)
                finally:
                    _stop_seam_children(signum)
            except BaseException as error:
                sys.excepthook(type(error), error, error.__traceback__)
                raise
            finally:
                if export is not None:
                    _wait_for_export(export, start)
        finally:
            signal.signal(signum, signal.SIG_DFL)
            try:
                signal.raise_signal(signum)
            finally:
                # The send returns only when the process lives on, as PID 1 does.
                _STOP_RUNNING = False
                hold.release()


def _start_export(record: CommandInFlight | None, start: float) -> threading.Thread:
    """Start the export of the telemetry on a daemon thread of its own: the main thread can hold a
    lock that the export needs (#5916). The flush ends `_EXPORT_MARGIN_SECONDS` before the wait of
    the handler, which started at the monotonic time `start`."""
    export = threading.Thread(
        target=_export_sigterm_telemetry,
        args=(record, start + _EXPORT_SECONDS - _EXPORT_MARGIN_SECONDS),
        name="devops-otel-sigterm",
        daemon=True,
    )
    export.start()
    return export


def _wait_for_export(export: threading.Thread, start: float) -> None:
    """Wait for the export until `_EXPORT_SECONDS` after the monotonic time `start`."""
    export.join(max(0.0, start + _EXPORT_SECONDS - time.monotonic()))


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
    """Set back the handler that `install_sigterm_export` replaced, when its handler is in place,
    and clear the guard of a stop that a fault left set."""
    global _STOP_RUNNING
    _reset_sigterm_deferral()
    _STOP_RUNNING = False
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
