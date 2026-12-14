"""SIGTERM ends a roadmap attempt with `AttemptKilled`, and the budget gives the class of the kill
(#5413).

The tests raise a real SIGTERM in the test process only after they see the handler of
`sigterm_raises`, so a defect fails the test and does not end the worker. The test of a kill
during a write of the child registry runs the handler in a fresh interpreter (#9818).
"""

from __future__ import annotations

import signal
import threading
from pathlib import Path

import pytest

from devops_cli.core import clock as clock_seam
from devops_cli.exceptions import ServiceStoppingError
from devops_cli.roadmap.attempt_kill import (
    AttemptKill,
    AttemptKilled,
    kill_of,
    sigterm_raises,
)
from devops_cli.roadmap.time_budget import TimeBudget
from tests.support.fakes.process import FakeSandboxProcess, ProcessFake
from tests.support.sigterm_children import StopOutcome, trapped_stop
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


@pytest.mark.live("python", "sh", "setsid", "sleep")
@pytest.mark.real_sleep
@pytest.mark.parametrize("registry", ["_LIVE_CHILDREN", "_PRIVATE_TMPDIRS"])
def test_a_kill_while_the_main_thread_changes_the_child_registry_still_stops_the_children(
    tmp_path: Path, registry: str
) -> None:
    """SIGTERM comes inside `sigterm_raises` while the main thread removes an entry of a registry
    of the seam. The handler waits on no lock: it stops the child of a worker thread and removes
    each private folder, and `AttemptKilled` ends the command with 143 (#9818)."""
    outcome, stderr = trapped_stop(tmp_path, "kill", registry)

    assert outcome == StopOutcome(
        returncode=128 + signal.SIGTERM,
        children_stopped=True,
        signals=["term"],
        child_tmpdir_left=False,
        tmpdirs_left=[],
    ), stderr
