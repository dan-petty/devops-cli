"""Contract suite for the process runner edge: real DefaultProcessRunner and ProcessFake (#775, ADR 0056).

Tests the promises of the process runner edge:
- Sync and async subprocess execution return CompletedProcess with matching fields.
- Command argv preparation standardizes uv preview feature flags.
- Dry-run mode intercepts mutating commands, returning PlannedProcessResult without starting child processes.
- Read intents (local_read=True, intent="read" or "local_read") bypass dry-run interception.
- Error handling raises CalledProcessError when check=True and returncode != 0.
- Timeout raises TimeoutExpired.
- A git child gets the same token from the real runner and through the Popen adapter.
"""

from __future__ import annotations

import asyncio
import errno
import os
import signal
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest

from devops_cli.core import process as core_process
from devops_cli.core.process import (
    DefaultProcessRunner,
    PlannedProcessResult,
    ProcessRunner,
    refuse_new_children,
    reset_child_stop,
    run_subprocess,
    terminate_process_group,
)
from devops_cli.dry_run import PlannedRequest
from devops_cli.exceptions.tools import SubprocessError
from devops_cli.lang import ERRORS
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.process import (
    FakeChild,
    FakeSandboxProcess,
    ProcessAnswer,
    ProcessCall,
    ProcessFake,
    RunningChild,
)
from tests.support.github_identity import faked_children
from tests.support.hung_children import (
    ESCAPED_GRANDCHILD,
    fake_program,
    hung_with_grandchild,
    records_stop_signals,
    watching,
)
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until


@pytest.fixture
def runner_instance(request: pytest.FixtureRequest, tmp_path: Path) -> tuple[ProcessRunner, bool]:
    """Provide a ProcessRunner instance and a flag indicating if it is a fake."""
    runner_type = request.param
    if runner_type == "fake":
        fake = ProcessFake()
        fake.answer(
            ["git", "version"],
            ProcessAnswer(returncode=0, stdout="git version 2.43.0\n", stderr=""),
        )
        fake.answer(
            ["git", "status"],
            ProcessAnswer(returncode=0, stdout="On branch main\nnothing to commit\n", stderr=""),
        )
        fake.answer(
            ["git", "non-existent-subcommand"],
            ProcessAnswer(
                returncode=1,
                stdout="",
                stderr="git: 'non-existent-subcommand' is not a git command.\n",
            ),
        )
        fake.answer(
            ["git", "hash-object", "--stdin"],
            ProcessAnswer(
                side_effect=subprocess.TimeoutExpired(
                    cmd=["git", "hash-object", "--stdin"], timeout=0.05
                )
            ),
        )
        return fake, True
    return DefaultProcessRunner(), False


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_sync_execution_contract(
    runner_instance: tuple[ProcessRunner, bool], tmp_path: Path
) -> None:
    """Both real and fake runners execute sync commands returning CompletedProcess with correct fields."""
    runner, _is_fake = runner_instance
    result = runner.run(["git", "version"], cwd=tmp_path)

    assert isinstance(result, subprocess.CompletedProcess)
    assert result.returncode == 0
    assert "git version" in result.stdout
    assert result.args == ["git", "version"]


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
@pytest.mark.asyncio
async def test_async_execution_contract(
    runner_instance: tuple[ProcessRunner, bool], tmp_path: Path
) -> None:
    """Both real and fake runners execute async commands returning CompletedProcess with correct fields."""
    runner, _is_fake = runner_instance
    result = await runner.run_async(["git", "version"], cwd=tmp_path)

    assert isinstance(result, subprocess.CompletedProcess)
    assert result.returncode == 0
    assert "git version" in result.stdout
    assert result.args == ["git", "version"]


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_uv_flag_injection_contract(
    runner_instance: tuple[ProcessRunner, bool], tmp_path: Path
) -> None:
    """Both real and fake runners inject standardized preview flags into uv command lines."""
    runner, _is_fake = runner_instance
    prepared = runner.prepare_cmd(["uv", "run", "pytest"])
    assert prepared == [
        "uv",
        "--preview-features",
        "malware-check,check-command",
        "run",
        "pytest",
    ]


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_dry_run_mutating_command_contract(
    runner_instance: tuple[ProcessRunner, bool], tmp_path: Path
) -> None:
    """Under dry-run mode, mutating commands return PlannedProcessResult without starting child processes."""
    runner, _is_fake = runner_instance
    from devops_cli.dry_run import set_dry_run

    set_dry_run(True)
    try:
        res = runner.run(["git", "commit", "-m", "feat: new feature"], cwd=tmp_path)
        assert isinstance(res, PlannedProcessResult)
        assert isinstance(res, PlannedRequest)
        assert isinstance(res, subprocess.CompletedProcess)
        assert res.returncode == 0
        assert res.stdout == ""
        assert res.args == ["git", "commit", "-m", "feat: new feature"]
        assert res.method == "git"
        assert res.target == "commit -m feat: new feature"
    finally:
        set_dry_run(False)


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_dry_run_local_read_bypass_contract(
    runner_instance: tuple[ProcessRunner, bool], tmp_path: Path, git: Any
) -> None:
    """Under dry-run mode, commands declared as local reads execute normally."""
    runner, is_fake = runner_instance
    if not is_fake:
        git(tmp_path, "init")
        (tmp_path / "file.txt").write_text("hello", encoding="utf-8")

    from devops_cli.dry_run import set_dry_run

    set_dry_run(True)
    try:
        res = runner.run(["git", "status"], cwd=tmp_path, local_read=True)
        assert not isinstance(res, PlannedRequest)
        assert isinstance(res, subprocess.CompletedProcess)
        assert res.returncode == 0

        res2 = runner.run(["git", "status"], cwd=tmp_path, intent="read")
        assert not isinstance(res2, PlannedRequest)
        assert isinstance(res2, subprocess.CompletedProcess)
        assert res2.returncode == 0
    finally:
        set_dry_run(False)


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_check_flag_raises_called_process_error(
    runner_instance: tuple[ProcessRunner, bool], tmp_path: Path
) -> None:
    """When check=True and command returns non-zero, CalledProcessError is raised."""
    runner, _is_fake = runner_instance
    with pytest.raises(subprocess.CalledProcessError) as exc_info:
        runner.run(["git", "non-existent-subcommand"], cwd=tmp_path, check=True)
    assert exc_info.value.returncode != 0


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_timeout_expired_contract(
    runner_instance: tuple[ProcessRunner, bool], tmp_path: Path
) -> None:
    """When a command exceeds timeout, TimeoutExpired is raised."""
    runner, is_fake = runner_instance
    if is_fake:
        if not isinstance(runner, ProcessFake):
            pytest.fail("expected ProcessFake")
        runner.answer(["git", "slow_test"], ProcessAnswer(delay=1.0))
        with pytest.raises(subprocess.TimeoutExpired) as exc_info:
            runner.run(["git", "slow_test"], cwd=tmp_path, timeout=0.01)
        assert exc_info.value.timeout == 0.01
    else:
        with pytest.raises(subprocess.TimeoutExpired) as exc_info:
            runner.run(["git", "status"], cwd=tmp_path, timeout=1e-9)
        assert exc_info.value.timeout == 1e-9


def test_the_real_runner_replaces_output_bytes_that_are_not_utf8(tmp_path: Path) -> None:
    """A program may print bytes that are not text, such as the diff of a Latin-1 file. The
    runner decodes them with a replacement character and raises no error (#2721)."""
    runner = DefaultProcessRunner()
    runner.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "latin1.txt").write_bytes(b"caf\xe9 ok\n")
    stored = runner.run(["git", "hash-object", "-w", "latin1.txt"], cwd=tmp_path, check=True)

    done = runner.run(["git", "cat-file", "-p", stored.stdout.strip()], cwd=tmp_path)

    assert (done.returncode, done.stdout) == (0, "caf\ufffd ok\n")


def test_process_fake_call_recording(tmp_path: Path) -> None:
    """ProcessFake records detailed ProcessCall metadata for assertions."""
    fake = ProcessFake()
    fake.answer(["git", "status"], ProcessAnswer(returncode=0, stdout="clean\n"))
    res = fake.run(["git", "status"], cwd=tmp_path, intent="read", local_read=True)

    assert res.returncode == 0
    assert fake.call_count == 1
    call = fake.calls[0]
    assert isinstance(call, ProcessCall)
    assert call.argv == ("git", "status")
    assert call.cwd == tmp_path
    assert call.intent == "read"
    assert call.local_read is True


@pytest.mark.asyncio
async def test_process_fake_async_parity(tmp_path: Path) -> None:
    """ProcessFake run_async records calls and honors answers identically to sync run."""
    fake = ProcessFake()
    fake.answer(["git", "branch"], ProcessAnswer(returncode=0, stdout="* main\n"))
    res = await fake.run_async(["git", "branch"], cwd=tmp_path)

    assert res.returncode == 0
    assert res.stdout == "* main\n"
    assert fake.call_count == 1
    assert fake.calls[0].argv == ("git", "branch")


def test_process_fake_fixture_and_which_interception(process_fake: ProcessFake) -> None:
    """The process_fake fixture sets the seam and hermetically fakes shutil.which for non-passthrough tools."""
    import shutil

    from devops_cli.core.process import get_process_runner

    assert shutil.which("git") is not None
    fake_tool = shutil.which("some-arbitrary-cli-tool")
    assert fake_tool == "/usr/local/bin/some-arbitrary-cli-tool"

    assert get_process_runner() is process_fake


def test_process_fake_records_the_input_that_run_subprocess_sends(
    process_fake: ProcessFake,
) -> None:
    """The body that `run_subprocess` sends as `input` is the recorded call's `stdin`."""
    from devops_cli.core.process import run_subprocess

    run_subprocess(["kubectl", "create", "-f", "-"], input='{"kind": "Pod"}')

    assert [call.stdin for call in process_fake.calls] == ['{"kind": "Pod"}']


def test_process_fake_delay_advances_clock(clock: ClockFake, tmp_path: Path) -> None:
    fake = ProcessFake()
    fake.answer(["git", "delay_test"], ProcessAnswer(delay=2.0, returncode=0, stdout="ok\n"))
    res = fake.run(["git", "delay_test"], cwd=tmp_path, timeout=5.0)
    assert res.returncode == 0
    assert clock.waits == [2.0]


def test_process_fake_timeout_raises_at_once_with_no_sleep(
    clock: ClockFake, tmp_path: Path
) -> None:
    fake = ProcessFake()
    fake.answer(["git", "timeout_test"], ProcessAnswer(delay=10.0))
    with pytest.raises(subprocess.TimeoutExpired) as exc_info:
        fake.run(["git", "timeout_test"], cwd=tmp_path, timeout=5.0)
    assert exc_info.value.timeout == 5.0
    assert clock.waits == []


@pytest.mark.live("sh")
def test_a_git_child_gets_the_same_token_from_the_real_runner_and_through_the_popen_adapter(
    pin_github_session: str, tmp_path: Path
) -> None:
    """The real runner gives a git child the pinned token. The same call through the Popen
    adapter of `faked_children` records that token in `env`, so a test that reads the token
    there reads what the real child gets (#8401)."""
    git = fake_program(tmp_path / "bin" / "git", tmp_path / "unused", 'printf %s "$GH_TOKEN"')
    real = DefaultProcessRunner().run([str(git), "status"], cwd=tmp_path)
    with faked_children(return_value=subprocess.CompletedProcess([str(git)], 0, "", "")) as run:
        DefaultProcessRunner().run([str(git), "status"], cwd=tmp_path)

    assert (real.stdout, run.call_args.kwargs["env"]["GH_TOKEN"]) == (
        pin_github_session,
        pin_github_session,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
@pytest.mark.live("sleep")
async def test_a_stop_signals_each_recorded_child_and_no_detached_child(
    runner_instance: tuple[ProcessRunner, bool],
) -> None:
    """A stop signals each child that `run`, `run_async`, `spawn_sandbox` and `spawn_attached`
    started, and none that `spawn_detached` started (#8514)."""
    runner, is_fake = runner_instance
    if not is_fake:
        await _assert_a_real_stop_ends_the_recorded_children(runner)
        return
    assert isinstance(runner, ProcessFake)
    recorded = [FakeChild(pid=pid) for pid in (101, 102, 104)]
    sandbox = FakeSandboxProcess(pid=103, pipe_stdout_writer=True)
    detached = FakeChild(pid=105)
    for child, words in zip(recorded, (["run"], ["async"], ["attached"]), strict=True):
        runner.answer(["echo", *words], ProcessAnswer(process=child))
    runner.answer_sandbox(sandbox)
    runner.answer(["echo", "detached"], ProcessAnswer(process=detached))

    runner.run(["echo", "run"])
    await runner.run_async(["echo", "async"])
    runner.spawn_sandbox(["echo", "sandbox"])
    runner.spawn_attached(["echo", "attached"])
    runner.spawn_detached(["echo", "detached"])
    try:
        runner.stop_children(signal.SIGTERM)

        assert (runner.stop_signals, detached.signals) == (
            [
                (101, signal.SIGTERM),
                (102, signal.SIGTERM),
                (103, signal.SIGTERM),
                (104, signal.SIGTERM),
            ],
            [],
        )
    finally:
        sandbox.close()


async def _assert_a_real_stop_ends_the_recorded_children(runner: ProcessRunner) -> None:
    """The real sandbox and attached children end with return code -15, and the detached child
    still runs."""
    sandbox = runner.spawn_sandbox(["sleep", "30"])
    attached = runner.spawn_attached(["sleep", "30"])
    detached = runner.spawn_detached(["sleep", "30"])
    try:
        runner.stop_children(signal.SIGTERM)

        assert (
            wait_until(lambda: sandbox.poll() is not None),
            wait_until(lambda: attached.poll() is not None),
            (sandbox.returncode, attached.returncode),
            detached.poll(),
        ) == (True, True, (-signal.SIGTERM, -signal.SIGTERM), None)
    finally:
        sandbox.kill()
        sandbox.wait()
        sandbox.stdout.close()
        sandbox.stderr.close()
        attached.kill()
        attached.wait()
        terminate_process_group(detached.pid, signal.SIGKILL)
        detached.wait()


@pytest.mark.live("sleep")
def test_the_owner_of_a_child_keeps_its_exit_code() -> None:
    """A worker thread runs a real child, and a stop from this thread signals it through its own
    object and reads its end without reaping it. The worker reads -15 or -9, never 0 (#8514)."""
    runner = DefaultProcessRunner()
    done: list[subprocess.CompletedProcess[str]] = []

    def run_child() -> None:
        done.append(run_subprocess(["sleep", "30"], timeout=THREAD_HANDOFF_BOUND_SECONDS * 2))

    worker = threading.Thread(target=run_child, daemon=True)
    worker.start()
    try:
        assert wait_until(lambda: _stopped(runner, worker))
    finally:
        worker.join(THREAD_HANDOFF_BOUND_SECONDS)

    assert [proc.returncode in (-signal.SIGTERM, -signal.SIGKILL) for proc in done] == [True]


def _stopped(runner: ProcessRunner, worker: threading.Thread) -> bool:
    """Stop the recorded children again, and report whether the worker thread has ended."""
    runner.stop_children(signal.SIGTERM)
    return not worker.is_alive()


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "setsid", "sleep")
def test_a_survivor_and_its_grandchild_in_another_session_get_sigkill_after_the_stop_grace(
    tmp_path: Path,
) -> None:
    """A child that ignores SIGTERM records the signal, and SIGKILL ends it and its grandchild in
    another session after the stop grace (#8514)."""
    log = tmp_path / "signals.log"
    runner = DefaultProcessRunner()
    with watching(tmp_path / "pids", escapes=True) as watch:
        child = runner.spawn_sandbox(
            hung_with_grandchild(watch.pid_file, records_stop_signals(log, ESCAPED_GRANDCHILD))
        )
        try:
            assert wait_until(watch.started)
            runner.stop_children(signal.SIGTERM)

            assert (
                wait_until(watch.stopped),
                child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS),
                log.read_text(encoding="utf-8").split(),
            ) == (True, -signal.SIGKILL, ["term"])
        finally:
            child.kill()
            child.wait()
            child.stdout.close()
            child.stderr.close()


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
@pytest.mark.live("echo")
def test_a_child_start_after_the_stop_begins_is_refused(
    runner_instance: tuple[ProcessRunner, bool],
) -> None:
    """After `refuse_new_children`, the four seam methods raise `SubprocessError` and start no
    child, and `reset_child_stop` allows a child again (#8514)."""
    runner, is_fake = runner_instance
    refuse_new_children()
    try:
        refusals = []
        for start in (
            lambda: runner.run(["echo", "run"]),
            lambda: asyncio.run(runner.run_async(["echo", "async"])),
            lambda: runner.spawn_sandbox(["echo", "sandbox"]),
            lambda: runner.spawn_attached(["echo", "attached"]),
        ):
            with pytest.raises(SubprocessError) as refused:
                start()
            refusals.append(refused.value.message)
    finally:
        reset_child_stop()

    started = runner.run(["echo", "after"])

    assert (refusals, started.returncode) == ([ERRORS.tools.child_start_refused] * 4, 0)
    if is_fake:
        assert isinstance(runner, ProcessFake)
        assert [call.argv for call in runner.calls] == [("echo", "after")]


def _start_running_child(runner: ProcessRunner) -> Any:
    """A child that runs until a signal ends it: a real `sleep` on the real runner, and a
    `RunningChild` on the fake."""
    if isinstance(runner, ProcessFake):
        runner.answer(["sleep", "30"], ProcessAnswer(process=RunningChild()))
    return runner.spawn_detached(["sleep", "30"])


def _end(runner: ProcessRunner, child: Any) -> None:
    """End a child that `_start_running_child` started, and reap it."""
    runner.terminate_process_group(child.pid, signal.SIGKILL)
    if child.poll() is None:
        child.kill()
    child.wait()


def _process_state(pid: int) -> str | None:
    """The state letter of `pid` in /proc (`Z` for a zombie), or None when it does not exist."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_bytes()
    except OSError:
        return None
    return stat[stat.rindex(b")") + 2 :].split()[0].decode()


def _gone(pid: int) -> bool:
    return _process_state(pid) in (None, "Z")


def _grandchild_pid(pid_file: Path) -> int:
    """The pid that a script wrote to `pid_file`, once it wrote one."""
    assert wait_until(lambda: pid_file.is_file() and bool(pid_file.read_text().strip()))
    return int(pid_file.read_text())


_LEADER_WITH_GRANDCHILD = 'sleep 30 & echo $! > "{pid_file}"; exec sleep 30'
"""A script whose shell leaves a `sleep` child in its own group and becomes a `sleep` itself."""


@pytest.mark.live("sleep")
def test_a_stop_signals_the_group_of_a_leader() -> None:
    """The stop of a group leader ends the leader (#8510)."""
    runner = DefaultProcessRunner()
    child = _start_running_child(runner)
    try:
        stopped = runner.terminate_process_group(child.pid, signal.SIGTERM)

        assert (stopped, child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)) == (
            True,
            -signal.SIGTERM,
        )
    finally:
        _end(runner, child)


@pytest.mark.process_table
@pytest.mark.live("sh", "sleep")
def test_a_stop_of_a_non_leader_in_a_foreign_group_leaves_the_leader_running(
    tmp_path: Path,
) -> None:
    """A grandchild in the group of a detached leader gets the signal alone: the leader of its
    group stays alive (#8510)."""
    runner = DefaultProcessRunner()
    pid_file = tmp_path / "grandchild.pid"
    leader = runner.spawn_detached(["sh", "-c", _LEADER_WITH_GRANDCHILD.format(pid_file=pid_file)])
    try:
        grandchild = _grandchild_pid(pid_file)

        stopped = runner.terminate_process_group(grandchild, signal.SIGTERM)

        assert (stopped, wait_until(lambda: _gone(grandchild)), leader.poll()) == (
            True,
            True,
            None,
        )
    finally:
        _end(runner, leader)


@pytest.mark.process_table
@pytest.mark.live("sh", "sleep")
def test_a_stop_of_a_non_leader_in_the_group_of_the_caller_signals_that_pid_only(
    tmp_path: Path,
) -> None:
    """A grandchild in the group of the caller gets the signal, and its parent and the caller
    keep running (#8510)."""
    runner = DefaultProcessRunner()
    pid_file = tmp_path / "grandchild.pid"
    parent = runner.spawn_attached(["sh", "-c", _LEADER_WITH_GRANDCHILD.format(pid_file=pid_file)])
    try:
        grandchild = _grandchild_pid(pid_file)

        stopped = runner.terminate_process_group(grandchild, signal.SIGTERM)

        assert (stopped, wait_until(lambda: _gone(grandchild)), parent.poll()) == (
            True,
            True,
            None,
        )
    finally:
        parent.kill()
        parent.wait()


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_a_stop_refuses_pid_zero_one_and_below_the_caller_and_its_group(
    runner_instance: tuple[ProcessRunner, bool],
) -> None:
    """The stop refuses pid 0, pid 1, pid -1, the pid of the caller and the group of the caller,
    and sends no signal. The signal is 0 so that a refusal that fails sends no harm (#8510)."""
    runner, _is_fake = runner_instance

    refused = [
        runner.terminate_process_group(pid, 0) for pid in (0, 1, -1, os.getpid(), os.getpgrp())
    ]

    assert refused == [False] * 5


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
@pytest.mark.live("sleep")
def test_a_stop_of_an_ended_child_sends_nothing(
    runner_instance: tuple[ProcessRunner, bool],
) -> None:
    """A child that ended and that its owner reaped is no target: the stop returns False (#8510)."""
    runner, _is_fake = runner_instance
    child = _start_running_child(runner)
    _end(runner, child)

    assert runner.terminate_process_group(child.pid, 0) is False


@pytest.mark.process_table
@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
@pytest.mark.live("sleep")
def test_a_stop_sends_no_signal_when_the_recorded_start_time_does_not_agree(
    runner_instance: tuple[ProcessRunner, bool],
) -> None:
    """With the start time of the child the stop goes through, and with another time it does
    not (#8510)."""
    runner, _is_fake = runner_instance
    child = _start_running_child(runner)
    try:
        ticks = runner.process_start_ticks(child.pid)
        assert ticks is not None

        answers = (
            runner.terminate_process_group(child.pid, 0, start_ticks=ticks + 1),
            runner.terminate_process_group(child.pid, 0, start_ticks=ticks),
        )

        assert answers == (False, True)
    finally:
        _end(runner, child)


@pytest.mark.process_table
@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
@pytest.mark.live("sleep")
def test_the_start_time_and_the_liveness_of_a_child_come_from_the_runner(
    runner_instance: tuple[ProcessRunner, bool],
) -> None:
    """A running child has a start time and runs; after it ends it has none and does not run. A
    pid that the runner did not start has no start time (#8510)."""
    runner, _is_fake = runner_instance
    child = _start_running_child(runner)
    try:
        ticks = runner.process_start_ticks(child.pid)
        assert ticks is not None
        running = (
            runner.process_is_running(child.pid, ticks),
            runner.process_is_running(child.pid, ticks + 1),
            runner.process_is_running(child.pid, None),
        )
    finally:
        _end(runner, child)

    assert (
        running,
        runner.process_start_ticks(child.pid),
        runner.process_is_running(child.pid, ticks),
        runner.process_start_ticks(-1),
    ) == ((True, False, False), None, False, None)


@pytest.mark.live("sleep")
def test_without_proc_the_liveness_is_a_signal_zero_to_the_pid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Where /proc cannot be read, a pid only has to exist, and the child has no start time (#8510)."""
    monkeypatch.setattr(core_process, "_PROC_ROOT", tmp_path / "no-proc")
    runner = DefaultProcessRunner()
    child = _start_running_child(runner)
    try:
        running = runner.process_is_running(child.pid, None)
    finally:
        _end(runner, child)

    assert (
        running,
        runner.process_start_ticks(child.pid),
        runner.process_is_running(child.pid, None),
    ) == (True, None, False)


def _raise_einval_for_the_group_flag(
    pidfd: int, sig: int, siginfo: Any = None, flags: int = 0
) -> None:
    """A kernel before Linux 6.9: the group flag of `pidfd_send_signal` gives EINVAL."""
    raise OSError(errno.EINVAL, "Invalid argument")


@pytest.mark.process_table
@pytest.mark.live("sleep")
def test_a_stop_with_a_start_time_still_works_when_the_pidfd_open_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With EPERM or ENOSYS from `os.pidfd_open`, the runner checks the start time and signals in
    two steps: a real child still ends, and a time that does not agree sends nothing (#8510)."""

    def refuse(pid: int, flags: int = 0) -> int:
        raise PermissionError(errno.EPERM, "Operation not permitted")

    monkeypatch.setattr(os, "pidfd_open", refuse)
    runner = DefaultProcessRunner()
    child = _start_running_child(runner)
    try:
        ticks = runner.process_start_ticks(child.pid)
        assert ticks is not None
        wrong = runner.terminate_process_group(child.pid, signal.SIGTERM, start_ticks=ticks + 1)
        right = runner.terminate_process_group(child.pid, signal.SIGTERM, start_ticks=ticks)

        assert (wrong, right, child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)) == (
            False,
            True,
            -signal.SIGTERM,
        )
    finally:
        _end(runner, child)


@pytest.mark.process_table
@pytest.mark.live("sleep")
def test_a_stop_with_a_start_time_works_where_there_is_no_pidfd_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Where `os.pidfd_open` does not exist, as on macOS, the stop checks the start time and
    signals in two steps (#8510)."""
    monkeypatch.delattr(os, "pidfd_open")
    runner = DefaultProcessRunner()
    child = _start_running_child(runner)
    try:
        ticks = runner.process_start_ticks(child.pid)
        assert ticks is not None
        wrong = runner.terminate_process_group(child.pid, signal.SIGTERM, start_ticks=ticks + 1)
        right = runner.terminate_process_group(child.pid, signal.SIGTERM, start_ticks=ticks)

        assert (wrong, right, child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)) == (
            False,
            True,
            -signal.SIGTERM,
        )
    finally:
        _end(runner, child)


@pytest.mark.process_table
@pytest.mark.live("sh", "sleep")
def test_a_stop_of_a_non_leader_with_a_start_time_signals_only_a_matching_one(
    tmp_path: Path,
) -> None:
    """A grandchild that is no group leader gets the signal through its pidfd when its start time
    agrees, and gets none when it does not (#8510)."""
    runner = DefaultProcessRunner()
    pid_file = tmp_path / "grandchild.pid"
    parent = runner.spawn_attached(["sh", "-c", _LEADER_WITH_GRANDCHILD.format(pid_file=pid_file)])
    try:
        grandchild = _grandchild_pid(pid_file)
        ticks = runner.process_start_ticks(grandchild)
        assert ticks is not None

        wrong = runner.terminate_process_group(grandchild, signal.SIGTERM, start_ticks=ticks + 1)
        alive_after_wrong = not _gone(grandchild)
        right = runner.terminate_process_group(grandchild, signal.SIGTERM, start_ticks=ticks)

        assert (wrong, alive_after_wrong, right, wait_until(lambda: _gone(grandchild))) == (
            False,
            True,
            True,
            True,
        )
    finally:
        parent.kill()
        parent.wait()


@pytest.mark.process_table
@pytest.mark.live("sleep")
def test_the_group_flag_that_a_kernel_refuses_falls_back_to_killpg_after_a_second_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """EINVAL for the group flag sends the signal through `killpg` for a leader, and the start
    time is read again just before it: a time that changed sends nothing (#8510)."""
    monkeypatch.setattr(signal, "pidfd_send_signal", _raise_einval_for_the_group_flag)
    runner = DefaultProcessRunner()
    child = _start_running_child(runner)
    try:
        ticks = runner.process_start_ticks(child.pid)
        assert ticks is not None
        real_ticks = runner.process_start_ticks
        reads = iter([ticks, ticks + 1])
        monkeypatch.setattr(runner, "process_start_ticks", lambda pid: next(reads))
        changed = runner.terminate_process_group(child.pid, signal.SIGTERM, start_ticks=ticks)
        alive_after_change = child.poll() is None
        monkeypatch.setattr(runner, "process_start_ticks", real_ticks)
        agreed = runner.terminate_process_group(child.pid, signal.SIGTERM, start_ticks=ticks)

        assert (
            changed,
            alive_after_change,
            agreed,
            child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS),
        ) == (False, True, True, -signal.SIGTERM)
    finally:
        _end(runner, child)


@pytest.mark.parametrize("pid", [0, 1, -1])
def test_liveness_of_pid_one_and_below_is_false_also_with_no_proc(
    pid: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Where /proc cannot be read, signal 0 to pid 0 or -1 would succeed: the runner says False
    for each pid of 1 and below (#8510)."""
    monkeypatch.setattr(core_process, "_PROC_ROOT", tmp_path / "no-proc")

    assert DefaultProcessRunner().process_is_running(pid, None) is False
