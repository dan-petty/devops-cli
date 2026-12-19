"""SIGTERM exports the telemetry of the process, and the process then stops as it did before
(#5916).

Kubernetes stops the pod of a Job for its deadline, an eviction or a node drain with SIGTERM. The
metrics since the last export were lost then. The child case starts a real interpreter: the
handler before is the default action there, and that action ends the process. `PYTHONPATH` names
this tree's `src`, so a replay of `devops test fail-to-pass --base origin/main` runs the base source.
Each case imports the handler module in its body, so a replay on the base collects every case.

The process of a `devops` command is not PID 1 since #8414 put `tini` in front of it, so the second
SIGTERM ends it before `main.py` counts the command (#9219). `main.py` records the command in
flight, and this handler counts it with the status `terminated` and ends its span. Three child
cases run the server paths of that issue and read a loopback OTLP collector.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import FrameType
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.core.process import run_subprocess
from devops_cli.entry import main
from devops_cli.lang import MESSAGES
from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.instruments import (
    AI_TOKENS_TOTAL,
    COMMAND_DURATION,
    COMMAND_TOTAL,
    emit,
)
from tests.support.fakes.otlp import (
    FakeCollector,
    decode_export,
    exported_metrics,
    metric_points,
    plain_attributes,
)
from tests.support.fakes.process import FakeChild, ProcessAnswer, ProcessFake
from tests.support.paths import REPO_ROOT
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_while_running

if TYPE_CHECKING:
    from collections.abc import Callable

_TOKENS = {"operation": "chat", "type": "prompt"}


def _command_labels(command: str, status: str) -> dict[str, str]:
    """The labels of a `devops_cli_command_total` point of this process: its caller and its
    version, as `command_labels` sets them (#9220). A child process inherits the environment, so
    it reads the same caller."""
    from devops_cli import __version__
    from devops_cli.telemetry.instruments import caller_label

    return {
        "command": command,
        "status": status,
        "severity": {"ok": "ok", "terminated": "handled_error", "error": "unhandled_error"}[status],
        "caller": caller_label(),
        "version": __version__,
    }


# The child records the signal of each export request in the file that its first argument names,
# then waits for a signal. It runs with no OTLP collector: the recorder is its exporter.
#
# The child waits for SIGTERM on the read end of its wakeup pipe, not in `signal.pause()`. A SIGTERM
# that came after the last check for signals and before the pause system call only set the flag of
# the C handler, and the pause then waited for a second signal that never came, so the test hung to
# the bound of pytest-timeout (#6048). The C handler also writes a byte to the wakeup pipe, so the
# read returns for a signal that came before it, and the Python handler runs as the read returns.
_CHILD = """
import os
import signal
import sys

from devops_cli.telemetry.instruments import AI_TOKENS_TOTAL, emit
from devops_cli.telemetry.sigterm_export import install_sigterm_export
from devops_cli.telemetry.tracer import install_exporter


class Recorder:
    endpoint = "http://otlp.example.com:4318"

    def export(self, otlp_signal, body, content_type):
        with open(sys.argv[1], "a", encoding="utf-8") as record:
            record.write(f"{otlp_signal.value}\\n")

    def probe(self, timeout):
        raise NotImplementedError

    def close(self):
        return None


install_exporter(Recorder())
install_sigterm_export()
emit(AI_TOKENS_TOTAL, 120.0, {"operation": "chat", "type": "prompt"})
wakeup_read, wakeup_write = os.pipe()
os.set_blocking(wakeup_write, False)
signal.set_wakeup_fd(wakeup_write)
print("ready", flush=True)
os.read(wakeup_read, 1)
"""


class _HandlerBefore:
    """A Python handler of SIGTERM that records each call."""

    def __init__(self) -> None:
        self.signals: list[int] = []

    def __call__(self, signum: int, _frame: FrameType | None) -> None:
        self.signals.append(signum)


@pytest.fixture
def handler_before() -> Iterator[_HandlerBefore]:
    """A recording handler of SIGTERM in place of the one before the test, which comes back."""
    handler = _HandlerBefore()
    previous = signal.signal(signal.SIGTERM, handler)
    yield handler
    signal.signal(signal.SIGTERM, previous)


def test_sigterm_exports_the_metrics_then_calls_the_handler_before(
    otlp: FakeCollector, handler_before: _HandlerBefore
) -> None:
    """Verify SIGTERM exports the tokens that the process counted, then runs the handler that was
    in place before."""
    from devops_cli.telemetry.sigterm_export import install_sigterm_export

    install_sigterm_export()
    emit(AI_TOKENS_TOTAL, 120.0, _TOKENS)

    signal.raise_signal(signal.SIGTERM)

    assert (
        metric_points(otlp.received(OtlpSignal.METRICS), AI_TOKENS_TOTAL.name),
        handler_before.signals,
    ) == ([(_TOKENS, 120.0)], [signal.SIGTERM])


def test_one_handler_stays_after_two_installs_and_the_uninstall_gives_back_the_one_before(
    handler_before: _HandlerBefore,
) -> None:
    """Verify a second install wraps no second handler, and the uninstall sets back the handler
    before the first install."""
    from devops_cli.telemetry.sigterm_export import install_sigterm_export, uninstall_sigterm_export

    install_sigterm_export()
    installed = signal.getsignal(signal.SIGTERM)
    install_sigterm_export()
    after_second = signal.getsignal(signal.SIGTERM)

    uninstall_sigterm_export()

    assert (
        installed is not handler_before,
        after_second is installed,
        signal.getsignal(signal.SIGTERM),
    ) == (True, True, handler_before)


def test_the_cli_entry_installs_the_export_at_sigterm(
    otlp: FakeCollector, handler_before: _HandlerBefore
) -> None:
    """Verify the `devops` entry point sets the handler, so SIGTERM exports in each command."""
    with pytest.raises(SystemExit) as exited:
        main(["--version"])
    emit(AI_TOKENS_TOTAL, 120.0, _TOKENS)

    signal.raise_signal(signal.SIGTERM)

    assert (
        exited.value.code,
        metric_points(otlp.received(OtlpSignal.METRICS), AI_TOKENS_TOTAL.name),
        handler_before.signals,
    ) == (0, [(_TOKENS, 120.0)], [signal.SIGTERM])


@pytest.mark.live("python")
@pytest.mark.real_sleep
def test_a_process_with_the_default_action_exports_then_ends_by_sigterm(tmp_path: Path) -> None:
    """Verify a process that had the default action for SIGTERM exports its metrics, and SIGTERM
    still ends it."""
    record = tmp_path / "exports.txt"
    output = tmp_path / "stdout.txt"
    with output.open("w", encoding="utf-8") as stdout:
        child = subprocess.Popen(
            [sys.executable, "-c", _CHILD, str(record)],
            cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
            stdout=stdout,
        )
    try:
        # The child writes its one line once it waits for the signal. SIGTERM goes also after
        # another line, so the assertion names that line and the test does not wait on.
        wait_while_running(lambda: output.read_text(encoding="utf-8").endswith("\n"), child)
        child.send_signal(signal.SIGTERM)
        returncode = child.wait()
    finally:
        # Each path kills and reaps the child; after its exit both calls return at once.
        child.kill()
        child.wait()

    exports = record.read_text(encoding="utf-8").split() if record.exists() else []
    assert (output.read_text(encoding="utf-8"), returncode, exports) == (
        "ready\n",
        -signal.SIGTERM,
        [OtlpSignal.METRICS.value],
    )


_SET_HANDLER = signal.signal


class _Recorder:
    """The calls of `signal.signal` for SIGTERM and of `signal.raise_signal`, so the default-action
    branch of the handler runs without ending the pytest worker (#8514). The handler of another
    signal, such as the SIGINT hold of the stop, is set for real."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int, object]] = []

    def signal(self, signum: int, handler: Any) -> object:
        if signum != signal.SIGTERM:
            return _SET_HANDLER(signum, handler)
        self.calls.append(("signal", signum, handler))
        return handler

    def raise_signal(self, signum: int) -> None:
        self.calls.append(("raise", signum, None))

    def kinds(self) -> list[str]:
        return [kind for kind, _signum, _handler in self.calls]


@pytest.fixture
def signal_recorder(monkeypatch: pytest.MonkeyPatch) -> _Recorder:
    """The recorder of the signal calls that the handler makes, in place of the stdlib ones."""
    recorder = _Recorder()
    monkeypatch.setattr(signal, "signal", recorder.signal)
    monkeypatch.setattr(signal, "raise_signal", recorder.raise_signal)
    return recorder


def _a_live_child(process_fake: ProcessFake) -> FakeChild:
    """Start one child of the seam through `run_subprocess`, and answer with it."""
    child = FakeChild(pid=4321)
    process_fake.answer(["gh", "api", "user"], ProcessAnswer(process=child))
    run_subprocess(["gh", "api", "user"])
    return child


def test_the_default_action_stops_the_recorded_children_and_still_ends_the_process(
    process_fake: ProcessFake, otlp: FakeCollector, signal_recorder: _Recorder
) -> None:
    """A SIGTERM with the default action stops each recorded child before the signal ends the
    process, and the export still runs inside the deadline (#8514)."""
    from devops_cli.telemetry.sigterm_export import SigtermExport

    child = _a_live_child(process_fake)
    emit(AI_TOKENS_TOTAL, 120.0, _TOKENS)

    SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)

    assert (
        process_fake.stop_signals,
        child.returncode,
        signal_recorder.calls,
        metric_points(otlp.received(OtlpSignal.METRICS), AI_TOKENS_TOTAL.name),
    ) == (
        [(4321, signal.SIGTERM)],
        -signal.SIGTERM,
        [("signal", signal.SIGTERM, signal.SIG_DFL), ("raise", signal.SIGTERM, None)],
        [(_TOKENS, 120.0)],
    )


def test_an_ignored_or_handled_sigterm_keeps_the_children(
    process_fake: ProcessFake, signal_recorder: _Recorder
) -> None:
    """`SIG_IGN` and a callable leave the process running, so no child stops and a child start
    after the handler still runs (#8514)."""
    from devops_cli.telemetry.sigterm_export import SigtermExport

    child = _a_live_child(process_fake)
    handled: list[int] = []

    SigtermExport(previous=signal.SIG_IGN)(signal.SIGTERM, None)
    SigtermExport(previous=lambda signum, _frame: handled.append(signum))(signal.SIGTERM, None)
    later = run_subprocess(["gh", "api", "rate_limit"])

    assert (
        process_fake.stop_signals,
        child.signals,
        handled,
        signal_recorder.calls,
        later.returncode,
    ) == ([], [], [signal.SIGTERM], [], 0)


def test_the_handler_stops_the_children_on_the_main_thread_before_it_raises(
    process_fake: ProcessFake, signal_recorder: _Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The handler runs the stop of the recorded children on the thread of the handler, which is
    the main thread. It sets the default action and sends SIGTERM again only after the stop
    returns (#9816)."""
    from devops_cli.telemetry.sigterm_export import SigtermExport

    _a_live_child(process_fake)
    stop = process_fake.stop_children

    def stop_on_the_calling_thread(sig: int = signal.SIGTERM) -> None:
        signal_recorder.calls.append(("stop", sig, threading.current_thread()))
        stop(sig)

    monkeypatch.setattr(process_fake, "stop_children", stop_on_the_calling_thread)

    SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)

    assert (process_fake.stop_signals, signal_recorder.calls) == (
        [(4321, signal.SIGTERM)],
        [
            ("stop", signal.SIGTERM, threading.main_thread()),
            ("signal", signal.SIGTERM, signal.SIG_DFL),
            ("raise", signal.SIGTERM, None),
        ],
    )


@pytest.mark.parametrize(
    "error",
    [RuntimeError("can't start new thread"), OSError("the stop failed")],
    ids=["export_thread_does_not_start", "stop_fails"],
)
def test_a_fault_of_the_handler_still_ends_the_process_and_a_later_sigterm_stops_again(
    process_fake: ProcessFake,
    signal_recorder: _Recorder,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
) -> None:
    """A pod at its limit of pids cannot start the export thread, and a stop can fail. The fault
    goes to `sys.excepthook` and then out of the handler. The handler still stops the children,
    sets the default action, sends SIGTERM again and resets its guard. So a later call of the
    handler runs the whole stop again (#9816)."""
    from devops_cli.telemetry.sigterm_export import SigtermExport

    _a_live_child(process_fake)
    faults = [error]
    hooked: list[BaseException] = []
    start = threading.Thread.start
    stop = process_fake.stop_children

    def start_or_fail(thread: threading.Thread) -> None:
        if isinstance(error, RuntimeError) and faults and thread.name == "devops-otel-sigterm":
            raise faults.pop()
        start(thread)

    def stop_or_fail(sig: int = signal.SIGTERM) -> None:
        signal_recorder.calls.append(("stop", sig, None))
        if isinstance(error, OSError) and faults:
            raise faults.pop()
        stop(sig)

    monkeypatch.setattr(sys, "excepthook", lambda _kind, value, _trace: hooked.append(value))
    monkeypatch.setattr(threading.Thread, "start", start_or_fail)
    monkeypatch.setattr(process_fake, "stop_children", stop_or_fail)
    handler = SigtermExport(previous=signal.SIG_DFL)

    with pytest.raises(type(error)) as raised:
        handler(signal.SIGTERM, None)
    handler(signal.SIGTERM, None)

    stop_call = ("stop", signal.SIGTERM, None)
    end = [("signal", signal.SIGTERM, signal.SIG_DFL), ("raise", signal.SIGTERM, None)]
    assert (raised.value, hooked, process_fake.stop_signals, signal_recorder.calls) == (
        error,
        [error],
        [(4321, signal.SIGTERM)],
        [stop_call, *end, stop_call, *end],
    )


def test_a_sigint_during_the_export_wait_still_ends_the_stop_and_resets_the_guard(
    otlp: FakeCollector,
    signal_recorder: _Recorder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Ctrl+C comes while the handler waits for the export. The stop holds SIGINT, so the handler
    still sets the default action, sends SIGTERM again and resets its guard. It sends the held
    SIGINT again only after that, when the process lives on, so a later call of the handler runs
    the whole stop again."""
    from devops_cli.telemetry.sigterm_export import SigtermExport

    held = threading.Event()
    release = threading.Event()
    export = otlp.export

    def hold_metrics(otlp_signal: OtlpSignal, body: bytes, content_type: str) -> None:
        if otlp_signal == OtlpSignal.METRICS:
            held.set()
            release.wait(THREAD_HANDOFF_BOUND_SECONDS)
        export(otlp_signal, body, content_type)

    def interrupt() -> None:
        if held.wait(THREAD_HANDOFF_BOUND_SECONDS):
            os.kill(os.getpid(), signal.SIGINT)
        release.set()

    monkeypatch.setattr(otlp, "export", hold_metrics)
    emit(AI_TOKENS_TOTAL, 120.0, _TOKENS)
    first_sigint = signal.signal(signal.SIGINT, signal.default_int_handler)
    interrupter = threading.Thread(target=interrupt)
    interrupted: list[BaseException] = []
    handler = SigtermExport(previous=signal.SIG_DFL)
    try:
        interrupter.start()
        # A SIGINT that comes after the hold, on a slow host, fails the test and does not stop
        # the pytest session.
        for _call in range(2):
            try:
                handler(signal.SIGTERM, None)
            except KeyboardInterrupt as error:
                interrupted.append(error)
    finally:
        release.set()
        interrupter.join(THREAD_HANDOFF_BOUND_SECONDS)
        signal.signal(signal.SIGINT, first_sigint)

    end = [("signal", signal.SIGTERM, signal.SIG_DFL), ("raise", signal.SIGTERM, None)]
    assert (held.is_set(), interrupted, signal_recorder.calls) == (
        True,
        [],
        [*end, ("raise", signal.SIGINT, None), *end],
    )


@pytest.mark.parametrize(
    "previous", [signal.SIG_DFL, signal.SIG_IGN], ids=["default_action", "ignored"]
)
def test_the_flush_of_the_export_ends_before_the_handler_stops_waiting_for_it(
    otlp: FakeCollector,
    signal_recorder: _Recorder,
    monkeypatch: pytest.MonkeyPatch,
    previous: int,
) -> None:
    """Another flush holds the tracer for 0.5 s, so the flush of the export starts late. The
    collector holds each metrics export, so each flush waits to its bound. The flush of the export
    still ends before the handler stops waiting for it, so the wait of the handler never cuts off
    a flush that keeps to its bound (ARCHITECTURE.md, Nested Time Limits)."""
    from devops_cli.telemetry.sigterm_export import SigtermExport
    from devops_cli.telemetry.tracer import get_tracer

    held = threading.Event()
    release = threading.Event()
    export = otlp.export

    def hold_metrics(otlp_signal: OtlpSignal, body: bytes, content_type: str) -> None:
        if otlp_signal == OtlpSignal.METRICS:
            held.set()
            release.wait(THREAD_HANDOFF_BOUND_SECONDS)
        export(otlp_signal, body, content_type)

    monkeypatch.setattr(otlp, "export", hold_metrics)
    emit(AI_TOKENS_TOTAL, 120.0, _TOKENS)
    other_flush = threading.Thread(target=get_tracer().flush, args=(0.5,))
    other_flush.start()
    try:
        flush_holds = held.wait(THREAD_HANDOFF_BOUND_SECONDS)
        before = set(threading.enumerate())
        SigtermExport(previous=previous)(signal.SIGTERM, None)
        exporting = [
            thread.name
            for thread in threading.enumerate()
            if thread not in before and thread.name == "devops-otel-sigterm"
        ]
    finally:
        release.set()
        other_flush.join(THREAD_HANDOFF_BOUND_SECONDS)

    assert (flush_holds, exporting) == (True, [])


_STUB = "tests.support.sigterm_commands:app"
_FAILING_STUB = "tests.support.failing_commands:app"


@contextmanager
def _registered_as_stub(module_app: str) -> Iterator[None]:
    """Register the command module `module_app` on the root app as `stub` while the block runs."""
    from devops_cli.main import app

    app.add_typer(module_app, name="stub")
    try:
        yield
    finally:
        app.registered_commands = [c for c in app.registered_commands if c.name != "stub"]


@pytest.fixture
def stub_commands() -> Iterator[None]:
    """Register the stub command module (`tests/support/sigterm_commands.py`) on the root app as
    `stub`."""
    with _registered_as_stub(_STUB):
        yield


@pytest.fixture
def failing_stub_commands() -> Iterator[None]:
    """Register the stub command module (`tests/support/failing_commands.py`) on the root app as
    `stub`."""
    with _registered_as_stub(_FAILING_STUB):
        yield


def test_sigterm_with_no_command_in_flight_records_no_command_total(
    otlp: FakeCollector, signal_recorder: _Recorder
) -> None:
    """A SIGTERM that ends the process with no command in flight, such as a version query, counts
    no command (#9219)."""
    from devops_cli.telemetry.sigterm_export import SigtermExport, clear_command_in_flight

    clear_command_in_flight()

    SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)

    assert (
        metric_points(otlp.received(OtlpSignal.METRICS), COMMAND_TOTAL.name),
        signal_recorder.kinds(),
    ) == ([], ["signal", "raise"])


def test_a_python_handler_or_sig_ign_records_no_terminated_command_total(
    otlp: FakeCollector, signal_recorder: _Recorder
) -> None:
    """A handler before the CLI handler that is a callable or `SIG_IGN` leaves the process running,
    so the command records its own exit and SIGTERM records no terminated count (#9219)."""
    from devops_cli.telemetry.sigterm_export import (
        SigtermExport,
        clear_command_in_flight,
        record_command_in_flight,
    )

    handled: list[int] = []
    for previous in (signal.SIG_IGN, lambda signum, _frame: handled.append(signum)):
        record_command_in_flight("stub", time.perf_counter(), None)

        SigtermExport(previous=previous)(signal.SIGTERM, None)

    clear_command_in_flight()
    assert (
        metric_points(otlp.received(OtlpSignal.METRICS), COMMAND_TOTAL.name),
        handled,
        signal_recorder.calls,
    ) == ([], [signal.SIGTERM], [])


def test_sigterm_of_a_command_in_flight_ends_its_span_terminated(
    otlp: FakeCollector, signal_recorder: _Recorder
) -> None:
    """The handler sets `cli.status` to `terminated` on the open command span and ends it, so the
    collector holds that one span (#9219)."""
    from devops_cli.telemetry import trace_span
    from devops_cli.telemetry.sigterm_export import (
        SigtermExport,
        clear_command_in_flight,
        record_command_in_flight,
    )

    with trace_span("cli.stub") as span_h:
        record_command_in_flight("stub", time.perf_counter(), span_h)
        SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)
    clear_command_in_flight()

    assert [
        (span.name, span.attributes.get("cli.status"))
        for span in otlp.spans
        if span.name == "cli.stub"
    ] == [("cli.stub", "terminated")]


class _SpanThatFails:
    """An open command span whose end raises, as a fault of the span work would."""

    def set_attribute(self, key: str, value: object) -> None:
        """Take the attribute and keep nothing."""

    def end(self) -> None:
        raise RuntimeError("the span cannot end")


def test_a_fault_while_the_handler_ends_the_span_still_exports_the_telemetry(
    otlp: FakeCollector, signal_recorder: _Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fault while the export thread ends the span or counts the command does not stop the
    export of #5916: the tokens that the process counted still reach the collector, and the fault
    still reaches the exception hook of the thread (#9470)."""
    from devops_cli.telemetry.sigterm_export import (
        SigtermExport,
        clear_command_in_flight,
        record_command_in_flight,
    )

    faults: list[type[BaseException]] = []
    monkeypatch.setattr(threading, "excepthook", lambda args: faults.append(args.exc_type))
    emit(AI_TOKENS_TOTAL, 120.0, _TOKENS)
    record_command_in_flight("stub", time.perf_counter(), _SpanThatFails())

    SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)

    clear_command_in_flight()
    assert (
        metric_points(otlp.received(OtlpSignal.METRICS), AI_TOKENS_TOTAL.name),
        faults,
        signal_recorder.kinds(),
    ) == ([(_TOKENS, 120.0)], [RuntimeError], ["signal", "raise"])


@pytest.mark.usefixtures("stub_commands")
def test_the_handler_takes_the_command_in_flight_once_so_the_exit_counts_one_terminated_command_total(
    cli: Callable[..., Any], otlp: FakeCollector, signal_recorder: _Recorder
) -> None:
    """A command whose exit the SIGTERM handler recorded adds no second count, so the collector
    holds exactly one point, with the status `terminated` (#9219)."""
    from devops_cli.telemetry.sigterm_export import command_exit_recorded
    from tests.support.sigterm_commands import RECORDED

    RECORDED.clear()

    result = cli("stub", "terminate")

    assert (
        result.exit_code,
        list(RECORDED),
        command_exit_recorded(),
        metric_points(otlp.payloads(OtlpSignal.METRICS), COMMAND_TOTAL.name),
    ) == (0, [False, True], False, [(dict(_command_labels("stub", "terminated")), 1.0)])


def _duration_observations(payloads: list[dict[str, Any]]) -> list[tuple[dict[str, Any], int]]:
    """Each `devops_cli_command_duration_seconds` point, as (labels, number of observations)."""
    return [
        (plain_attributes(point.get("attributes", [])), int(point["count"]))
        for metric in exported_metrics(payloads)
        if metric["name"] == COMMAND_DURATION.name
        for point in metric["exponentialHistogram"]["dataPoints"]
    ]


@pytest.mark.usefixtures("failing_stub_commands")
def test_a_sigterm_after_the_command_counted_its_exit_adds_no_second_count(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    signal_recorder: _Recorder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A SIGTERM after the command counted its own exit and before the command clears its record
    adds no `terminated` count and no second duration. The handler still ends the open span with
    the status `terminated` (#9470). Here the signal comes as the failure record starts."""
    import devops_cli.main as main_module
    from devops_cli.telemetry.sigterm_export import SigtermExport

    log_failed_command = main_module._log_failed_command

    def sigterm_then_log(*args: Any, **kwargs: Any) -> None:
        SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)
        log_failed_command(*args, **kwargs)

    monkeypatch.setattr(main_module, "_log_failed_command", sigterm_then_log)

    result = cli("stub", "crash")

    metrics = otlp.payloads(OtlpSignal.METRICS)
    assert (
        result.exit_code,
        metric_points(metrics, COMMAND_TOTAL.name),
        _duration_observations(metrics),
        [
            (span.name, span.attributes.get("cli.status"))
            for span in otlp.spans
            if span.name == "cli.stub"
        ],
        signal_recorder.kinds(),
    ) == (
        1,
        [(dict(_command_labels("stub", "error")), 1.0)],
        [({"command": "stub"}, 1)],
        [("cli.stub", "terminated")],
        ["signal", "raise"],
    )


def _copies_at_stop(
    otlp: FakeCollector, signal_recorder: _Recorder
) -> tuple[Callable[[int], None], list[list[dict[str, Any]]]]:
    """A replacement for `signal.raise_signal` that keeps the metrics of the collector at the stop,
    and then records the call as the recorder does (#9487)."""
    at_stop: list[list[dict[str, Any]]] = []

    def raise_signal(signum: int) -> None:
        at_stop.append(otlp.received(OtlpSignal.METRICS))
        signal_recorder.raise_signal(signum)

    return raise_signal, at_stop


@pytest.mark.usefixtures("failing_stub_commands")
def test_a_sigterm_after_claim_still_counts_the_command_once(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    signal_recorder: _Recorder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A SIGTERM that comes after `main.py` claimed the exit of the command waits for the two
    metric points. The command then counts once with its own status, and its span ends with the
    status `terminated` (#9487)."""
    from devops_cli.telemetry import sigterm_export
    from devops_cli.telemetry.sigterm_export import SigtermExport

    claim = sigterm_export.claim_command_exit
    raise_at_stop, stopped = _copies_at_stop(otlp, signal_recorder)

    def claim_then_sigterm() -> bool:
        claimed = claim()
        SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)
        return claimed

    monkeypatch.setattr(sigterm_export, "claim_command_exit", claim_then_sigterm)
    monkeypatch.setattr(signal, "raise_signal", raise_at_stop)

    result = cli("stub", "succeed")

    metrics = otlp.payloads(OtlpSignal.METRICS)
    assert (
        result.exit_code,
        metric_points(metrics, COMMAND_TOTAL.name),
        _duration_observations(metrics),
        [
            (span.name, span.attributes.get("cli.status"))
            for span in otlp.spans
            if span.name == "cli.stub"
        ],
        [metric_points(payloads, COMMAND_TOTAL.name) for payloads in stopped],
        [_duration_observations(payloads) for payloads in stopped],
    ) == (
        0,
        [(dict(_command_labels("stub", "ok")), 1.0)],
        [({"command": "stub"}, 1)],
        [("cli.stub", "terminated")],
        [[(dict(_command_labels("stub", "ok")), 1.0)]],
        [[({"command": "stub"}, 1)]],
    )


@pytest.mark.usefixtures("failing_stub_commands")
def test_a_sigterm_between_emits_still_counts_the_command_once(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    signal_recorder: _Recorder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A SIGTERM that comes after the first of the two command metric points waits for the second.
    The collector then holds both points, and the handler stops the process after them (#9487)."""
    from devops_cli.telemetry import instruments
    from devops_cli.telemetry.sigterm_export import SigtermExport

    emit = instruments.emit
    raise_at_stop, stopped = _copies_at_stop(otlp, signal_recorder)

    def emit_then_sigterm(
        instrument: Any, value: float, attributes: dict[str, Any] | None = None
    ) -> None:
        emit(instrument, value, attributes)
        if instrument is instruments.COMMAND_TOTAL:
            SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)

    monkeypatch.setattr(instruments, "emit", emit_then_sigterm)
    monkeypatch.setattr(signal, "raise_signal", raise_at_stop)

    result = cli("stub", "succeed")

    metrics = otlp.payloads(OtlpSignal.METRICS)
    assert (
        result.exit_code,
        metric_points(metrics, COMMAND_TOTAL.name),
        _duration_observations(metrics),
        [metric_points(payloads, COMMAND_TOTAL.name) for payloads in stopped],
        [_duration_observations(payloads) for payloads in stopped],
        signal_recorder.kinds(),
    ) == (
        0,
        [(dict(_command_labels("stub", "ok")), 1.0)],
        [({"command": "stub"}, 1)],
        [[(dict(_command_labels("stub", "ok")), 1.0)]],
        [[({"command": "stub"}, 1)]],
        ["signal", "raise"],
    )


@pytest.mark.usefixtures("stub_commands")
def test_a_sigterm_before_claim_counts_the_terminated_command_once(
    cli: Callable[..., Any], otlp: FakeCollector, signal_recorder: _Recorder
) -> None:
    """A SIGTERM that comes before `main.py` claims the exit counts the command once with the
    status `terminated`, and the later claim adds no point (#9487)."""
    from devops_cli.telemetry.sigterm_export import command_exit_recorded

    result = cli("stub", "terminate")

    metrics = otlp.payloads(OtlpSignal.METRICS)
    assert (
        result.exit_code,
        metric_points(metrics, COMMAND_TOTAL.name),
        _duration_observations(metrics),
        command_exit_recorded(),
    ) == (
        0,
        [(dict(_command_labels("stub", "terminated")), 1.0)],
        [({"command": "stub"}, 1)],
        False,
    )


@pytest.mark.usefixtures("failing_stub_commands")
def test_a_later_sigterm_adds_no_second_count(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    signal_recorder: _Recorder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The deferral ends before the deferred handler runs, so a SIGTERM that comes after it takes
    the normal stop path and adds no second count (#9487). Here the signal comes after
    `run_deferred_sigterm()` cleared the deferral and before `_delegate` clears the record."""
    from devops_cli.telemetry import sigterm_export
    from devops_cli.telemetry.sigterm_export import SigtermExport

    clear = sigterm_export.clear_command_in_flight

    def run_deferred_then_sigterm() -> None:
        sigterm_export.run_deferred_sigterm()
        SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)
        clear()

    monkeypatch.setattr(sigterm_export, "clear_command_in_flight", run_deferred_then_sigterm)

    result = cli("stub", "succeed")

    metrics = otlp.payloads(OtlpSignal.METRICS)
    assert (
        result.exit_code,
        metric_points(metrics, COMMAND_TOTAL.name),
        _duration_observations(metrics),
        signal_recorder.kinds(),
    ) == (
        0,
        [(dict(_command_labels("stub", "ok")), 1.0)],
        [({"command": "stub"}, 1)],
        ["signal", "raise"],
    )


class _Collector(BaseHTTPRequestHandler):
    """Records each OTLP/HTTP POST as its decoded payload, and answers 200."""

    server: _CollectorServer

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        content_type = self.headers.get("Content-Type", "")
        signal_kind = OtlpSignal(self.path)
        with self.server.lock:
            self.server.received.append(
                (signal_kind, decode_export(signal_kind, body, content_type))
            )
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        """Keep the collector quiet."""


class _CollectorServer(ThreadingHTTPServer):
    """A loopback OTLP/HTTP collector that holds what each child process exported to it."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Collector)
        self.lock = threading.Lock()
        self.received: list[tuple[OtlpSignal, dict[str, Any]]] = []

    @property
    def endpoint(self) -> str:
        """The endpoint that a child process exports to."""
        return f"http://127.0.0.1:{self.server_address[1]}"

    def payloads(self, signal_kind: OtlpSignal) -> list[dict[str, Any]]:
        """Each decoded payload of one signal that came in so far."""
        with self.lock:
            return [payload for kind, payload in self.received if kind is signal_kind]

    def command_total_points(self) -> list[tuple[dict[str, Any], float]]:
        """Each `devops_cli_command_total` point that the collector received."""
        return metric_points(self.payloads(OtlpSignal.METRICS), COMMAND_TOTAL.name)

    def command_duration_labels(self) -> list[dict[str, Any]]:
        """The labels of each `devops_cli_command_duration_seconds` point that the collector
        received. The value of a point is a wall time, so a case compares only its labels."""
        return [
            labels
            for labels, _seconds in metric_points(
                self.payloads(OtlpSignal.METRICS), COMMAND_DURATION.name
            )
        ]


@pytest.fixture
def otlp_collector() -> Iterator[_CollectorServer]:
    """A loopback OTLP/HTTP collector that the child process of a case exports to."""
    server = _CollectorServer()
    # A short poll, so `shutdown` returns at once at teardown.
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


_MCP_TOKEN = "0123456789abcdef" * 4
"""A bearer token of the length that the streamable-http transport requires."""


@pytest.fixture
def served_port() -> Iterator[int]:
    """A loopback port that this process holds, so the floor lets the test reach the server that
    the child binds on it. A socket that is bound and not listening gives the port to the child."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as held:
        held.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        held.bind(("127.0.0.1", 0))
        yield int(held.getsockname()[1])


_HEALTHZ_REQUEST = b"GET /healthz HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n"


def _healthz_answers(port: int) -> bool:
    """Whether the server on `port` answers `/healthz` with 200."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.0) as connection:
            connection.sendall(_HEALTHZ_REQUEST)
            answer = connection.recv(1024)
    except OSError:
        return False
    return answer.startswith(b"HTTP/1.1 200")


def _read(path: Path) -> str:
    """The text of `path`, or "" while it holds none."""
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _start_devops(
    args: list[str], collector: _CollectorServer, cwd: Path, **options: Any
) -> subprocess.Popen[Any]:
    """Start `devops <args>` in a child interpreter of this tree, with export on to `collector`."""
    return subprocess.Popen(
        [sys.executable, "-c", f"from devops_cli.entry import main; main({args!r})"],
        cwd=cwd,
        env={
            **os.environ,
            "PYTHONPATH": str(REPO_ROOT / "src"),
            "DEVOPS_CLI_TELEMETRY_ENABLED": "true",
            "DEVOPS_CLI_TELEMETRY_ENDPOINT": collector.endpoint,
            "DEVOPS_CLI_MCP_TOKEN": _MCP_TOKEN,
        },
        **options,
    )


def _sigterm_child(child: subprocess.Popen[Any]) -> int:
    """Send SIGTERM to `child`, wait for it, and answer its return code."""
    try:
        child.send_signal(signal.SIGTERM)
        return child.wait()
    finally:
        # Each path kills and reaps the child; after its exit both calls return at once.
        if child.stdin is not None:
            child.stdin.close()
        child.kill()
        child.wait()


@pytest.mark.live("python")
@pytest.mark.real_sleep
def test_sigterm_of_the_streamable_http_mcp_server_records_a_terminated_command_total(
    otlp_collector: _CollectorServer, served_port: int, tmp_path: Path
) -> None:
    """A `devops mcp serve --transport streamable-http` process that is not PID 1 and answered
    `/healthz` exports a terminated count and one duration point for `mcp` when SIGTERM ends it
    (#9219)."""
    child = _start_devops(
        ["mcp", "serve", "--transport", "streamable-http", "--port", str(served_port)],
        otlp_collector,
        tmp_path,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    assert wait_while_running(lambda: _healthz_answers(served_port), child)

    returncode = _sigterm_child(child)

    assert (
        returncode,
        otlp_collector.command_total_points(),
        otlp_collector.command_duration_labels(),
    ) == (
        -signal.SIGTERM,
        [(dict(_command_labels("mcp", "terminated")), 1.0)],
        [{"command": "mcp"}],
    )


@pytest.mark.live("python")
@pytest.mark.real_sleep
def test_sigterm_of_the_service_serve_path_records_a_terminated_command_total(
    otlp_collector: _CollectorServer, served_port: int, tmp_path: Path
) -> None:
    """The `UvicornStarter` path of `devops serve` in a process that is not PID 1 and answered
    `/healthz` exports a terminated count and one duration point for `serve` when SIGTERM ends it
    (#9219)."""
    child = _start_devops(
        ["serve", "--port", str(served_port)],
        otlp_collector,
        tmp_path,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    assert wait_while_running(lambda: _healthz_answers(served_port), child)

    returncode = _sigterm_child(child)

    assert (
        returncode,
        otlp_collector.command_total_points(),
        otlp_collector.command_duration_labels(),
    ) == (
        -signal.SIGTERM,
        [(dict(_command_labels("serve", "terminated")), 1.0)],
        [{"command": "serve"}],
    )


@pytest.mark.live("python")
@pytest.mark.real_sleep
def test_sigterm_of_the_stdio_mcp_server_records_one_terminated_command_total(
    otlp_collector: _CollectorServer, tmp_path: Path
) -> None:
    """A `devops mcp serve --transport stdio` process, which uvicorn does not run, exports exactly
    one terminated count and one duration point for `mcp` when SIGTERM ends it (#9219). SIGTERM
    goes after the start line of the server, which the command writes while it is in flight: an
    earlier line on stderr, such as a warning, comes before the record."""
    started = tmp_path / "stdio-stderr.txt"
    with started.open("w", encoding="utf-8") as stderr:
        child = _start_devops(
            ["mcp", "serve", "--transport", "stdio"],
            otlp_collector,
            tmp_path,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=stderr,
        )
    assert wait_while_running(lambda: MESSAGES.mcp.starting_stdio in _read(started), child)

    returncode = _sigterm_child(child)

    assert (
        returncode,
        otlp_collector.command_total_points(),
        otlp_collector.command_duration_labels(),
    ) == (
        -signal.SIGTERM,
        [(dict(_command_labels("mcp", "terminated")), 1.0)],
        [{"command": "mcp"}],
    )
