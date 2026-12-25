"""SIGTERM ends a roadmap attempt with `AttemptKilled`, and the budget gives the class of the kill
(#5413).

The tests raise a real SIGTERM in the test process only after they see the handler of
`sigterm_raises`, so a defect fails the test and does not end the worker.
"""

from __future__ import annotations

import contextlib
import signal
import threading

import pytest
from pydantic import BaseModel, field_serializer
from pydantic_core import PydanticSerializationError

from devops_cli.core import clock as clock_seam
from devops_cli.exceptions import ServiceStoppingError
from devops_cli.roadmap.attempt_kill import (
    AttemptKill,
    AttemptKilled,
    kill_of,
    raise_if_killed,
    sigterm_raises,
)
from devops_cli.roadmap.time_budget import TimeBudget
from tests.support.fakes.process import FakeSandboxProcess, ProcessFake
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS


def test_sigterm_raises_attempt_killed_in_the_main_thread() -> None:
    before = signal.getsignal(signal.SIGTERM)

    with pytest.raises(AttemptKilled) as killed, sigterm_raises():
        assert signal.getsignal(signal.SIGTERM) not in (before, signal.SIG_DFL, None)
        signal.raise_signal(signal.SIGTERM)

    assert (killed.value.kill, killed.value.exit_status) == (None, 143)
    assert signal.getsignal(signal.SIGTERM) == before


def test_a_second_sigterm_meets_the_default_action() -> None:
    """The handler raises once and sets the default back, so a second SIGTERM in the grace period
    ends the process at once."""
    before = signal.getsignal(signal.SIGTERM)

    with pytest.raises(AttemptKilled) as killed, sigterm_raises():
        assert signal.getsignal(signal.SIGTERM) not in (before, signal.SIG_DFL, None)
        try:
            signal.raise_signal(signal.SIGTERM)
        finally:
            assert signal.getsignal(signal.SIGTERM) == signal.SIG_DFL

    assert killed.value.exit_status == 143
    assert signal.getsignal(signal.SIGTERM) == before


class _StoppedModel(BaseModel):
    """A model that gets SIGTERM while pydantic-core runs its serializer."""

    path: str = "a"

    @field_serializer("path")
    def _write(self, value: str) -> str:
        signal.raise_signal(signal.SIGTERM)
        return value


def test_a_stop_that_a_serializer_changes_ends_the_block_as_a_kill() -> None:
    """pydantic-core changes an exception of a serializer into `PydanticSerializationError`, which
    is an `Exception`. The block still ends with `AttemptKilled`, and names the changed one as the
    cause (#11456)."""
    before = signal.getsignal(signal.SIGTERM)

    with pytest.raises(AttemptKilled) as killed, sigterm_raises():
        assert signal.getsignal(signal.SIGTERM) not in (before, signal.SIG_DFL, None)
        _StoppedModel().model_dump(mode="json")

    assert (killed.value.kill, killed.value.exit_status) == (None, 143)
    assert isinstance(killed.value.__cause__, PydanticSerializationError)
    assert signal.getsignal(signal.SIGTERM) == before


def test_a_block_that_catches_its_stop_still_ends_as_a_kill() -> None:
    """Code of the block that catches each exception hides no stop, and `raise_if_killed` gives it
    before the next part of the block starts (#11456)."""
    with pytest.raises(AttemptKilled) as killed, sigterm_raises():
        assert signal.getsignal(signal.SIGTERM) not in (signal.SIG_DFL, None)
        raise_if_killed()
        with contextlib.suppress(AttemptKilled):
            signal.raise_signal(signal.SIGTERM)
        with pytest.raises(AttemptKilled) as before_the_next_part:
            raise_if_killed()

    assert (before_the_next_part.value.exit_status, killed.value.exit_status) == (143, 143)
    raise_if_killed()
    with sigterm_raises():
        raise_if_killed()


def test_sigterm_raises_sets_no_handler_in_another_thread() -> None:
    """Only the main thread can set a handler, and the Service runs the row in a worker thread
    with its own stop, so the context changes nothing there."""
    before = signal.getsignal(signal.SIGTERM)
    seen: list[object] = []

    def worker() -> None:
        with sigterm_raises():
            seen.append(signal.getsignal(signal.SIGTERM))

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(THREAD_HANDOFF_BOUND_SECONDS)

    assert seen == [before]


@pytest.mark.parametrize(
    ("kill", "status"), [(AttemptKill.EVICTED, 75), (AttemptKill.DEADLINE, 143)]
)
def test_the_exit_status_of_each_class(kill: AttemptKill, status: int) -> None:
    assert AttemptKilled(kill).exit_status == status


def test_the_budget_gives_the_class_of_a_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    reading = [0.0]
    monkeypatch.setattr(clock_seam, "monotonic", lambda: reading[0])
    budget = TimeBudget.start(600, "roadmap.stage.time_budget_seconds")

    reading[0] = 599.0
    early = (kill_of(budget, AttemptKilled()), kill_of(budget, ServiceStoppingError("stop")))
    reading[0] = 600.0
    late = (kill_of(budget, AttemptKilled()), kill_of(budget, ServiceStoppingError("stop")))

    assert early == (AttemptKill.EVICTED, AttemptKill.EVICTED)
    assert late == (AttemptKill.DEADLINE, AttemptKill.EVICTED)


def test_a_sigterm_stops_the_children_that_worker_threads_started(
    process_fake: ProcessFake,
) -> None:
    """A child that a worker thread started stops before `AttemptKilled` reaches the caller, and a
    child start after the kill still runs, as the check-in of the stage prepare phase needs
    (#8514)."""
    from devops_cli.core.process import get_process_runner, run_subprocess

    child = FakeSandboxProcess(pid=5151, pipe_stdout_writer=True)
    process_fake.answer_sandbox(child)
    held: list[object] = []

    worker = threading.Thread(
        target=lambda: held.append(get_process_runner().spawn_sandbox(["kubectl", "port-forward"]))
    )
    worker.start()
    worker.join(THREAD_HANDOFF_BOUND_SECONDS)

    with pytest.raises(AttemptKilled) as killed, sigterm_raises():
        signal.raise_signal(signal.SIGTERM)

    later = run_subprocess(["gh", "api", "user"])

    assert (
        len(held),
        process_fake.stop_signals,
        child.returncode,
        killed.value.kill,
        later.returncode,
    ) == (1, [(5151, signal.SIGTERM)], -signal.SIGTERM, None, 0)


def test_sigint_during_attempt_stop_does_not_interrupt_child_cleanup(
    process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Ctrl+C (SIGINT) arriving while `_raise_killed` runs `stop_children` is held until child
    cleanup finishes, so `stop_children` completes and `AttemptKilled` still raises (#10005)."""
    from devops_cli.core import process as process_module

    before_sigint = signal.signal(signal.SIGINT, signal.default_int_handler)
    completed: list[bool] = []
    real_stop = process_fake.stop_children

    def _stop_receiving_sigint(sig: int = signal.SIGTERM) -> None:
        signal.raise_signal(signal.SIGINT)
        real_stop(sig)
        completed.append(True)

    monkeypatch.setattr(process_module, "stop_children", _stop_receiving_sigint)

    try:
        try:
            with pytest.raises(AttemptKilled) as killed, sigterm_raises():
                signal.raise_signal(signal.SIGTERM)
        except KeyboardInterrupt:
            pytest.fail("SIGINT interrupted child cleanup before AttemptKilled was raised")
        assert killed.value.exit_status == 143
        assert completed == [True]
        assert signal.getsignal(signal.SIGINT) == signal.default_int_handler
    finally:
        signal.signal(signal.SIGINT, before_sigint)
