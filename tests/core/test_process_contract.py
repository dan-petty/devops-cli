"""Contract suite for the process runner edge: real DefaultProcessRunner and ProcessFake (#775, ADR 0056).

Tests the promises of the process runner edge:
- Subprocess execution returns CompletedProcess with matching fields.
- uv arguments pass unchanged without preview flag injection.
- Dry-run mode intercepts mutating commands, returning PlannedProcessResult without starting child processes.
- Read intents (local_read=True, intent="read" or "local_read") bypass dry-run interception.
- Error handling raises CalledProcessError when check=True and returncode != 0.
- Timeout raises TimeoutExpired.
- A git child gets the same token from the real runner and through the Popen adapter.
"""

from __future__ import annotations

import contextlib
import errno
import os
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

import psutil  # noqa: TID251
import pytest

from devops_cli.config.constants import CONST_CHILD_TMPDIR_PREFIX, CONST_K8S_KUSTOMIZE_OFFLINE_ENV
from devops_cli.core.process import (
    DefaultProcessRunner,
    PlannedProcessResult,
    ProcessRunner,
    refuse_new_children,
    reset_child_stop,
    run_subprocess,
    stop_children,
    terminate_process_group,
)
from devops_cli.dry_run import PlannedRequest, set_dry_run
from devops_cli.exceptions.tools import SubprocessError
from devops_cli.lang import ERRORS
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import (
    FakeChild,
    FakeSandboxProcess,
    ProcessAnswer,
    ProcessCall,
    ProcessFake,
    popen_answering,
)
from tests.support.github_identity import faked_children
from tests.support.hung_children import (
    ESCAPED_GRANDCHILD,
    fake_program,
    hung_with_grandchild,
    records_stop_signals,
    watching,
)
from tests.support.paths import REPO_ROOT
from tests.support.sigterm_children import (
    START_PROGRAM,
    STOP_PROGRAM,
    StopOutcome,
    fresh_interpreter,
    stop_during_removal,
)
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until, wait_while_running

pytestmark = pytest.mark.live("git")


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


@pytest.mark.live("uv")
@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_uv_flag_contract(runner_instance: tuple[ProcessRunner, bool], tmp_path: Path) -> None:
    """Both real and fake runners pass `uv` arguments unchanged without preview flag injection."""
    runner, is_fake = runner_instance
    if is_fake:
        assert isinstance(runner, ProcessFake)
        runner.answer(["uv", "--version"], ProcessAnswer(returncode=0, stdout="uv 0.13.12\n"))
    result = runner.run(["uv", "--version"], cwd=tmp_path)
    assert (result.returncode, result.args) == (0, ["uv", "--version"])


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


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
@pytest.mark.live("sleep")
def test_a_stop_signals_each_recorded_child_and_no_detached_child(
    runner_instance: tuple[ProcessRunner, bool],
) -> None:
    """A stop signals each child that `run`, `spawn_sandbox` and `spawn_attached`
    started, and none that `spawn_detached` started (#8514)."""
    runner, is_fake = runner_instance
    if not is_fake:
        _assert_a_real_stop_ends_the_recorded_children(runner)
        return
    assert isinstance(runner, ProcessFake)
    recorded = [FakeChild(pid=pid) for pid in (101, 104)]
    sandbox = FakeSandboxProcess(pid=103, pipe_stdout_writer=True)
    detached = FakeChild(pid=105)
    for child, words in zip(recorded, (["run"], ["attached"]), strict=True):
        runner.answer(["echo", *words], ProcessAnswer(process=child))
    runner.answer_sandbox(sandbox)
    runner.answer(["echo", "detached"], ProcessAnswer(process=detached))

    runner.run(["echo", "run"])
    runner.spawn_sandbox(["echo", "sandbox"])
    runner.spawn_attached(["echo", "attached"])
    runner.spawn_detached(["echo", "detached"])
    try:
        runner.stop_children(signal.SIGTERM)

        assert (runner.stop_signals, detached.signals) == (
            [
                (101, signal.SIGTERM),
                (103, signal.SIGTERM),
                (104, signal.SIGTERM),
            ],
            [],
        )
    finally:
        sandbox.close()


def _assert_a_real_stop_ends_the_recorded_children(runner: ProcessRunner) -> None:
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
    """After `refuse_new_children`, the three seam methods raise `SubprocessError` and start no
    child, and `reset_child_stop` allows a child again (#8514)."""
    runner, is_fake = runner_instance
    refuse_new_children()
    try:
        refusals = []
        for start in (
            lambda: runner.run(["echo", "run"]),
            lambda: runner.spawn_sandbox(["echo", "sandbox"]),
            lambda: runner.spawn_attached(["echo", "attached"]),
        ):
            with pytest.raises(SubprocessError) as refused:
                start()
            refusals.append(refused.value.message)
    finally:
        reset_child_stop()

    started = runner.run(["echo", "after"])

    assert (refusals, started.returncode) == ([ERRORS.tools.child_start_refused] * 3, 0)
    if is_fake:
        assert isinstance(runner, ProcessFake)
        assert [call.argv for call in runner.calls] == [("echo", "after")]


@pytest.mark.live("python3")
def test_subprocess_telemetry_masks_secrets_in_error_sample(otlp: FakeCollector) -> None:
    """Verify run_subprocess masks secrets in error sample recorded to telemetry."""
    cmd = [
        "python3",
        "-c",
        "import sys; sys.stderr.write('Error: password=SuperSecretPassword123\\n'); sys.exit(1)",
    ]
    with pytest.raises(subprocess.CalledProcessError) as raised:
        run_subprocess(cmd, check=True)
    assert str(raised.value) != "" or "outside" in str(raised.value).lower()

    found = False
    for span in otlp.spans:
        if "subprocess.error_sample" in span.attributes:
            attr_val = str(span.attributes["subprocess.error_sample"])
            assert "SuperSecretPassword123" not in attr_val
            assert "<masked" in attr_val.lower() or "[REDACTED" in attr_val
            found = True
    assert found


@pytest.mark.live("sh", "sleep")
def test_terminate_process_group_signals_leader_and_group(tmp_path: Path) -> None:
    """A signal to a group leader ends both the leader and its grandchild (#8510)."""
    runner = DefaultProcessRunner()
    with watching(tmp_path / "pids") as watch:
        child = runner.spawn_sandbox(hung_with_grandchild(watch.pid_file))
        try:
            assert wait_until(watch.started)
            assert runner.terminate_process_group(child.pid, signal.SIGTERM) is True
            assert (
                wait_until(watch.stopped),
                child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS),
            ) == (True, -signal.SIGTERM)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
            child.stdout.close()
            child.stderr.close()


@pytest.mark.live("sh", "sleep")
def test_terminate_process_group_signals_only_non_leader_in_foreign_group(
    tmp_path: Path,
) -> None:
    """A signal to a non-leader in a foreign group ends that pid and spares the leader (#8510)."""
    runner = DefaultProcessRunner()
    script = 'sleep 30 & c=$!; echo "$$ $c" > "$0"; while :; do sleep 1; done'
    with watching(tmp_path / "pids") as watch:
        child = runner.spawn_sandbox(hung_with_grandchild(watch.pid_file, script))
        try:
            assert wait_until(watch.started)
            assert watch.pids is not None
            _leader, grandchild = watch.pids
            assert runner.terminate_process_group(grandchild, signal.SIGTERM) is True
            assert (
                wait_until(watch.grandchild_stopped),
                watch.leader_stopped(),
                child.poll(),
            ) == (True, False, None)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
            child.stdout.close()
            child.stderr.close()


@pytest.mark.live("sh", "sleep")
def test_terminate_process_group_signals_only_non_leader_in_caller_group(
    tmp_path: Path,
) -> None:
    """A child started in the caller's process group is signalled alone by pid (#8510)."""
    runner = DefaultProcessRunner()
    with watching(tmp_path / "pids", escapes=True) as watch:
        child = runner.spawn_attached(hung_with_grandchild(watch.pid_file))
        try:
            assert wait_until(watch.started)
            assert runner.terminate_process_group(child.pid, signal.SIGTERM) is True
            assert (
                wait_until(watch.leader_stopped),
                child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS),
            ) == (True, -signal.SIGTERM)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()


@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_terminate_process_group_refuses_unsafe_and_unknown_pids(
    runner_instance: tuple[ProcessRunner, bool],
) -> None:
    """Both runners refuse pid <= 1, pid -1, the caller's pid, and the caller's group (#8510)."""
    runner, _is_fake = runner_instance
    targets = (0, 1, -1, os.getpid(), os.getpgrp())
    assert [runner.terminate_process_group(pid, 0) for pid in targets] == [False] * 5


@pytest.mark.live("sh")
def test_terminate_process_group_returns_false_for_reaped_pid() -> None:
    """Signalling a reaped pid returns False (#8510)."""
    runner = DefaultProcessRunner()
    child = subprocess.Popen(["sh", "-c", "exit 0"])
    pid = child.pid
    child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    assert runner.terminate_process_group(pid, 0) is False


@pytest.mark.process_table
@pytest.mark.live("sleep")
@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_terminate_process_group_skips_signal_when_start_ticks_disagree(
    runner_instance: tuple[ProcessRunner, bool],
) -> None:
    """When recorded start_ticks do not match, no signal is sent (#8510)."""
    runner, is_fake = runner_instance
    if is_fake:
        assert isinstance(runner, ProcessFake)
        child: Any = FakeChild(pid=4_194_305)
        runner.answer(["sleep", "30"], ProcessAnswer(process=child))
    child = runner.spawn_detached(["sleep", "30"])
    try:
        ticks = runner.process_start_ticks(child.pid)
        assert ticks is not None
        assert (
            runner.terminate_process_group(child.pid, 0, start_ticks=ticks + 1),
            child.poll(),
            runner.terminate_process_group(child.pid, signal.SIGTERM, start_ticks=ticks),
        ) == (False, None, True)
    finally:
        if not is_fake and child.poll() is None:
            child.kill()
            child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)


@pytest.mark.process_table
@pytest.mark.live("sleep")
@pytest.mark.parametrize("runner_instance", ["real", "fake"], indirect=True)
def test_process_start_ticks_and_is_running_contract(
    runner_instance: tuple[ProcessRunner, bool],
) -> None:
    """Both runners report start ticks while a child runs, and None/False after it ends (#8510)."""
    runner, is_fake = runner_instance
    if is_fake:
        assert isinstance(runner, ProcessFake)
        child: Any = FakeChild(pid=4_194_306)
        runner.answer(["sleep", "30"], ProcessAnswer(process=child))
    child = runner.spawn_detached(["sleep", "30"])
    try:
        ticks = runner.process_start_ticks(child.pid)
        assert isinstance(ticks, int)
        running = runner.process_is_running(child.pid, ticks)
        mismatch = runner.process_is_running(child.pid, ticks + 1)
    finally:
        child.kill()
        if not is_fake:
            child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    assert (
        running,
        mismatch,
        runner.process_start_ticks(child.pid),
        runner.process_is_running(child.pid, ticks),
        runner.process_start_ticks(99_999_999),
        runner.process_is_running(99_999_999, 1000),
    ) == (True, False, None, False, None, False)


def test_real_runner_falls_back_to_signal_zero_without_proc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without /proc, DefaultProcessRunner falls back to signal 0 for liveness (#8510)."""
    from devops_cli.core import process as process_mod

    monkeypatch.setattr(process_mod, "_PROC_ROOT", tmp_path / "no-proc")
    runner = DefaultProcessRunner()
    assert (
        runner.process_start_ticks(os.getpid()),
        runner.process_is_running(os.getpid(), None),
        runner.process_is_running(99_999_999, None),
    ) == (None, True, False)


@pytest.mark.live("python3")
def test_spawn_detached_redirects_stdout_to_log_path(tmp_path: Path) -> None:
    """Passing a Path as `stdout` appends child output to that log file (#8510)."""
    log = tmp_path / "detached.log"
    child = DefaultProcessRunner().spawn_detached(
        [sys.executable, "-c", "print('booted')"],
        cwd=tmp_path,
        stdout=log,
        isolate_env=False,
    )
    assert (
        child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS),
        log.read_text(encoding="utf-8").strip(),
    ) == (
        0,
        "booted",
    )


@pytest.mark.process_table
@pytest.mark.live("sleep")
@pytest.mark.parametrize("mode", ["einval", "enosys"])
def test_terminate_process_group_falls_back_when_pidfd_flag_or_open_unsupported(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """pidfd EINVAL/ENOSYS falls back cleanly to getpgid/killpg with start_ticks check (#8510)."""
    runner = DefaultProcessRunner()
    child = runner.spawn_detached(["sleep", "30"])
    try:
        ticks = runner.process_start_ticks(child.pid)
        assert ticks is not None
        if mode == "einval":
            monkeypatch.setattr(
                signal,
                "pidfd_send_signal",
                lambda *_a: (_ for _ in ()).throw(OSError(errno.EINVAL, "einval")),
            )
        else:
            monkeypatch.setattr(
                os,
                "pidfd_open",
                lambda *_a: (_ for _ in ()).throw(OSError(errno.ENOSYS, "enosys")),
            )
        assert (
            runner.terminate_process_group(child.pid, signal.SIGTERM, start_ticks=ticks),
            child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS),
        ) == (True, -signal.SIGTERM)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)


def _private_folders(folder: Path) -> list[str]:
    """The names of the private TMPDIR folders of children in `folder`."""
    return sorted(p.name for p in folder.iterdir() if p.name.startswith(CONST_CHILD_TMPDIR_PREFIX))


@pytest.mark.parametrize("returncode", [0, 3])
def test_a_child_with_a_private_tmpdir_gets_a_folder_that_the_call_removes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, returncode: int
) -> None:
    """A child with `private_tmpdir=True` gets `TMPDIR` set to a folder of its own in the
    temporary folder of the process, beside the keys of the caller, and the folder is gone after a
    normal exit and after a non-zero exit (#9775)."""
    seen: list[tuple[Path, dict[str, str]]] = []

    def answer(args: Any, *, env: dict[str, str], **_call: Any) -> subprocess.CompletedProcess[str]:
        folder = Path(env["TMPDIR"])
        (folder / "kustomize-1").mkdir()
        seen.append((folder, {key: env[key] for key in CONST_K8S_KUSTOMIZE_OFFLINE_ENV}))
        return subprocess.CompletedProcess(args, returncode, "", "")

    monkeypatch.setattr(subprocess, "Popen", popen_answering(answer))

    done = run_subprocess(
        ["kubectl", "kustomize", "app"],
        env=dict(CONST_K8S_KUSTOMIZE_OFFLINE_ENV),
        private_tmpdir=True,
    )

    [(folder, offline)] = seen
    assert (
        done.returncode,
        folder.parent,
        folder.name.startswith(CONST_CHILD_TMPDIR_PREFIX),
        offline,
        folder.exists(),
    ) == (returncode, tmp_path, True, dict(CONST_K8S_KUSTOMIZE_OFFLINE_ENV), False)


def test_the_private_tmpdir_of_a_child_that_times_out_is_gone_after_the_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A child with `private_tmpdir=True` that times out leaves no folder: the runner stops the
    child, removes its folder and raises `TimeoutExpired` (#9775)."""
    seen: list[Path] = []

    def answer(
        args: Any, *, env: dict[str, str], timeout: float | None, **_call: Any
    ) -> subprocess.CompletedProcess[str]:
        folder = Path(env["TMPDIR"])
        (folder / "kustomize-1").mkdir()
        seen.append(folder)
        raise subprocess.TimeoutExpired(args, timeout or 0.0)

    monkeypatch.setattr(subprocess, "Popen", popen_answering(answer))

    with pytest.raises(subprocess.TimeoutExpired) as expired:
        run_subprocess(["kubectl", "kustomize", "app"], timeout=5.0, private_tmpdir=True)

    assert (
        expired.value.timeout,
        [folder.parent for folder in seen],
        _private_folders(tmp_path),
    ) == (5.0, [tmp_path], [])


class _Holder:
    """A process of a fake process table, with the `TMPDIR` that it started with."""

    def __init__(self, tmpdir: str) -> None:
        self.tmpdir, self.signals = tmpdir, []

    def environ(self) -> dict[str, str]:
        return {"TMPDIR": self.tmpdir}

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)


@pytest.mark.parametrize("held", [True, False])
def test_a_private_tmpdir_that_a_leftover_process_fills_is_removed_after_that_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, held: bool
) -> None:
    """A child can end and leave a process that still writes to its `TMPDIR`, as `kustomize` can
    leave a `git`. The call stops that process and no other one before it removes the folder,
    and it gives the exit code of the child. With no such process, the error of a removal stays
    (#10439)."""
    holders: list[_Holder] = []
    left: list[tempfile.TemporaryDirectory[str]] = []
    other = _Holder(str(tmp_path))
    real_cleanup = tempfile.TemporaryDirectory.cleanup

    def answer(args: Any, *, env: dict[str, str], **_call: Any) -> subprocess.CompletedProcess[str]:
        holders.extend([_Holder(env["TMPDIR"])] if held else [])
        return subprocess.CompletedProcess(args, 3, "", "broken")

    def cleanup(folder: tempfile.TemporaryDirectory[str]) -> None:
        assert all(holder.signals for holder in holders), "removed while a process writes"
        if not held:
            left.append(folder)
            raise OSError(errno.ENOTEMPTY, "Directory not empty", folder.name)
        real_cleanup(folder)

    monkeypatch.setattr(subprocess, "Popen", popen_answering(answer))
    monkeypatch.setattr(tempfile.TemporaryDirectory, "cleanup", cleanup)
    monkeypatch.setattr(
        psutil, "process_iter", lambda: [other, *(h for h in holders if not h.signals)]
    )

    if held:
        done = run_subprocess(["kubectl", "kustomize", "app"], private_tmpdir=True, check=False)
        assert (done.returncode, done.stderr, _private_folders(tmp_path)) == (3, "broken", [])
        assert [holder.signals for holder in holders] == [[signal.SIGKILL]]
    else:
        with pytest.raises(OSError, match="Directory not empty"):
            run_subprocess(["kubectl", "kustomize", "app"], private_tmpdir=True, check=False)
        real_cleanup(left[-1])
    assert other.signals == []


def test_a_dry_run_with_a_private_tmpdir_makes_no_folder(tmp_path: Path) -> None:
    """A dry run plans a write with `private_tmpdir=True` and makes no folder (#9775)."""
    set_dry_run(True)
    try:
        planned = run_subprocess(["kubectl", "apply", "-k", "app"], private_tmpdir=True)
    finally:
        set_dry_run(False)

    assert (isinstance(planned, PlannedProcessResult), _private_folders(tmp_path)) == (True, [])


def test_a_stop_removes_the_private_tmpdir_of_a_call_that_has_not_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`stop_children()` removes the private folder of a call that has not ended, so a stop that
    ends the process leaves no folder. The answer of the worker blocks, and the fake child has no
    live process, so this stop signals nothing. The SIGTERM test below stops a real child. The
    call of the worker ends after the release (#9775)."""
    started = threading.Event()
    release = threading.Event()
    seen: list[Path] = []
    released: list[bool] = []

    def answer(args: Any, *, env: dict[str, str], **_call: Any) -> subprocess.CompletedProcess[str]:
        seen.append(Path(env["TMPDIR"]))
        started.set()
        released.append(release.wait(THREAD_HANDOFF_BOUND_SECONDS))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(subprocess, "Popen", popen_answering(answer))
    worker = threading.Thread(
        target=run_subprocess,
        args=(["kubectl", "kustomize", "app"],),
        kwargs={"private_tmpdir": True},
        daemon=True,
    )
    worker.start()
    try:
        assert started.wait(THREAD_HANDOFF_BOUND_SECONDS)
        stop_children(signal.SIGTERM)
        kept_after_stop = seen[0].exists()
    finally:
        release.set()
        worker.join(THREAD_HANDOFF_BOUND_SECONDS)

    assert (kept_after_stop, worker.is_alive(), released, _private_folders(tmp_path)) == (
        False,
        False,
        [True],
        [],
    )


def test_a_failed_private_tmpdir_still_removes_the_other_folders_and_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One folder raising `OSError` (such as `ENOTEMPTY`) during `_remove_private_tmpdirs` does
    not prevent removing the remaining folders, and the first error still raises (#9991)."""
    import errno
    import tempfile

    from devops_cli.core import process as process_module

    first = tempfile.TemporaryDirectory(dir=tmp_path)
    second = tempfile.TemporaryDirectory(dir=tmp_path)
    first_path = Path(first.name)
    second_path = Path(second.name)
    real_first_cleanup = first.cleanup

    def _fail_first() -> None:
        raise OSError(errno.ENOTEMPTY, "Directory not empty", first.name)

    monkeypatch.setattr(first, "cleanup", _fail_first)
    monkeypatch.setattr(
        process_module, "_PRIVATE_TMPDIRS", {first.name: first, second.name: second}
    )

    try:
        with pytest.raises(OSError, match="Directory not empty"):
            process_module._remove_private_tmpdirs()
        assert second_path.exists() is False
        assert first_path.exists() is True
    finally:
        real_first_cleanup()
        second.cleanup()


def test_the_stop_kills_the_holder_of_a_private_tmpdir_before_it_removes_the_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stop of the recorded children does the same as a call that ends (#10439)."""
    from devops_cli.core import process as process_module

    folder = tempfile.TemporaryDirectory(dir=tmp_path)
    holder = _Holder(folder.name)
    monkeypatch.setattr(psutil, "process_iter", lambda: [] if holder.signals else [holder])
    monkeypatch.setattr(process_module, "_PRIVATE_TMPDIRS", {folder.name: folder})

    process_module._remove_private_tmpdirs()

    assert (holder.signals, Path(folder.name).exists()) == ([signal.SIGKILL], False)


# The child ends with an error and leaves a shell that makes and fills a folder below its `TMPDIR`
# until something stops it.
_LEFTOVER_CHILD = """
import sys

from devops_cli.core.process import run_subprocess

script = (
    '(while :; do mkdir -p "$TMPDIR/k" && touch "$TMPDIR/k/f"; done) >/dev/null 2>&1 & '
    'echo $! > "$0"; until [ -e "$TMPDIR/k/f" ]; do :; done; echo broken >&2; exit 3'
)
done = run_subprocess(["sh", "-c", script, sys.argv[1]], private_tmpdir=True, check=False)
print(done.returncode, done.stderr, end="")
"""


@pytest.mark.live("python", "sh")
@pytest.mark.real_sleep
def test_a_child_that_leaves_a_writing_grandchild_gives_its_error_and_no_folder_stays(
    tmp_path: Path,
) -> None:
    """A fresh interpreter, which reads the process table of the host, runs the child (#10439)."""
    pid_file = tmp_path / "pid"
    try:
        done = subprocess.run(
            [sys.executable, "-c", _LEFTOVER_CHILD, str(pid_file)],
            cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert (done.stdout, _private_folders(tmp_path)) == ("3 broken\n", []), done.stderr
    finally:
        # A grandchild that the runner did not stop must not outlive the test.
        if pid_file.exists():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(pid_file.read_text(encoding="utf-8")), signal.SIGKILL)


# The child reads one line of its standard input before it writes its `TMPDIR`. The runner writes
# the input only after it records the child, so the SIGTERM of the test finds a recorded child.
_SIGTERM_CHILD = """
import sys

from devops_cli.core.process import run_subprocess
from devops_cli.telemetry.sigterm_export import install_sigterm_export

install_sigterm_export()
run_subprocess(
    ["sh", "-c", 'read -r _; printf "%s\\n" "$TMPDIR" > "$1"; exec sleep 600', "sh", sys.argv[1]],
    input="go\\n",
    private_tmpdir=True,
)
"""


@pytest.mark.live("python", "sh", "sleep")
@pytest.mark.real_sleep
def test_sigterm_of_a_devops_process_removes_the_private_tmpdir_of_its_child(
    tmp_path: Path,
) -> None:
    """A devops-cli process whose SIGTERM handler is `SigtermExport` stops its child and removes
    the private folder of the child before SIGTERM ends it. A Python `with` block does not run
    then, so the stop of the recorded children does the removal (#9775)."""
    where = tmp_path / "tmpdir.txt"
    child = subprocess.Popen(
        [sys.executable, "-c", _SIGTERM_CHILD, str(where)],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
    )
    try:
        wait_while_running(
            lambda: where.exists() and where.read_text(encoding="utf-8").endswith("\n"), child
        )
        folder = Path(where.read_text(encoding="utf-8").strip())
        held = folder.is_dir()
        child.send_signal(signal.SIGTERM)
        returncode = child.wait()
    finally:
        # Each path kills and reaps the child; after its exit both calls return at once.
        child.kill()
        child.wait()

    assert (returncode, held, folder.parent, folder.exists()) == (
        -signal.SIGTERM,
        True,
        tmp_path,
        False,
    )


@pytest.mark.live("python", "sh", "setsid", "sleep")
@pytest.mark.real_sleep
@pytest.mark.parametrize(
    "later_signal",
    [None, signal.SIGTERM, signal.SIGINT],
    ids=["one_sigterm", "second_sigterm", "sigint_during_stop"],
)
def test_a_child_that_ignores_sigterm_does_not_outlive_the_interpreter(
    tmp_path: Path, later_signal: signal.Signals | None
) -> None:
    """A fresh interpreter with the handler runs a child that ignores SIGTERM. SIGTERM ends the
    interpreter only after the stop sent SIGKILL to the child and its grandchild and removed the
    private folder of the child. A second SIGTERM during the stop starts no second stop, so the
    child records one SIGTERM (#9816). A Ctrl+C during the stop does not cut it short: the stop
    holds SIGINT."""
    during_stop = True
    with fresh_interpreter(tmp_path, STOP_PROGRAM) as interpreter:
        interpreter.child_started()
        interpreter.process.send_signal(signal.SIGTERM)
        if later_signal is not None:
            interpreter.sigterm_recorded()
            interpreter.process.send_signal(later_signal)
            # The stop sends SIGKILL to the child only at its end. A child that still runs after
            # the send shows that the later signal came during the stop.
            during_stop = interpreter.child_runs()
        outcome, stderr = interpreter.outcome()

    assert (during_stop, outcome) == (
        True,
        StopOutcome(
            returncode=-signal.SIGTERM,
            children_stopped=True,
            signals=["term"],
            child_tmpdir_left=False,
            tmpdirs_left=[],
        ),
    ), stderr


@pytest.mark.live("python", "sh", "setsid", "sleep")
@pytest.mark.real_sleep
def test_a_sigterm_while_the_main_thread_removes_a_private_folder_leaves_no_child_and_no_folder(
    tmp_path: Path,
) -> None:
    """SIGTERM comes at a random point while a call of the main thread ends, mostly while the
    runner removes the private folder of the call. The handler stops the child of a worker thread
    and removes each private folder, also the folder of the main thread, before SIGTERM ends the
    interpreter (#9816, #9818)."""
    outcome, message = stop_during_removal(tmp_path, "export")

    assert outcome == StopOutcome(
        returncode=-signal.SIGTERM,
        children_stopped=True,
        signals=["term"],
        child_tmpdir_left=False,
        tmpdirs_left=[],
    ), message


@pytest.mark.live("python", "sh", "setsid", "sleep")
@pytest.mark.real_sleep
def test_a_kill_while_the_main_thread_removes_a_private_folder_leaves_no_child_and_no_folder(
    tmp_path: Path,
) -> None:
    """SIGTERM comes inside `sigterm_raises` at a random point while a call of the main thread
    ends, mostly while the runner removes the private folder of the call. The handler stops the
    child of a worker thread and removes each private folder, also the folder of the main thread,
    and `AttemptKilled` ends the command with 143 (#9818)."""
    outcome, message = stop_during_removal(tmp_path, "kill")

    assert outcome == StopOutcome(
        returncode=128 + signal.SIGTERM,
        children_stopped=True,
        signals=["term"],
        child_tmpdir_left=False,
        tmpdirs_left=[],
    ), message


@pytest.mark.live("python", "sh", "setsid", "sleep")
@pytest.mark.real_sleep
@pytest.mark.parametrize("point", ["exec", "record"])
@pytest.mark.parametrize(
    ("handler", "returncode"), [("export", -signal.SIGTERM), ("kill", 128 + signal.SIGTERM)]
)
def test_a_sigterm_while_a_child_starts_stops_the_child_tree(
    tmp_path: Path, handler: str, returncode: int, point: str
) -> None:
    """SIGTERM comes after the exec of the child and before the runner has its record. Each handler
    stops the recorded children only, so the runner holds the signal until the record, and the
    handler then stops this child and its grandchild (#11672)."""
    with fresh_interpreter(
        tmp_path, START_PROGRAM, handler, point, reads_line=False
    ) as interpreter:
        interpreter.child_started()
        outcome, stderr = interpreter.outcome()

    assert (outcome.returncode, outcome.children_stopped, outcome.signals) == (
        returncode,
        True,
        ["term"],
    ), stderr


def test_process_fake_records_the_private_tmpdir_option(process_fake: ProcessFake) -> None:
    """`ProcessFake` records `private_tmpdir` of each call, so a test of a caller reads it
    (#9775)."""
    process_fake.answer(["kubectl", "kustomize"], ProcessAnswer(stdout="kind: ConfigMap\n"))
    process_fake.answer(["kubectl", "version"], ProcessAnswer(stdout="v1\n"))

    run_subprocess(["kubectl", "kustomize", "app"], private_tmpdir=True)
    run_subprocess(["kubectl", "version"])

    assert [(call.argv[1], call.private_tmpdir) for call in process_fake.calls] == [
        ("kustomize", True),
        ("version", False),
    ]


class _CancelProbeError(BaseException):
    """Sentinel BaseException raised by a cancellation probe in contract tests (#9787)."""


@pytest.mark.real_sleep
@pytest.mark.process_table
@pytest.mark.live("sh", "sleep")
def test_cancel_probe_stops_real_child_tree(tmp_path: Path) -> None:
    """When `cancel_probe` raises after two polls while a real child sleeps, the runner stops the
    child tree and re-raises the probe error (#9787)."""
    polls = 0

    def probe() -> None:
        nonlocal polls
        polls += 1
        if polls >= 2:
            raise _CancelProbeError("stopped by caller")

    with watching(tmp_path / "pids") as watch:
        with pytest.raises(_CancelProbeError) as exc_info:
            DefaultProcessRunner().run(
                hung_with_grandchild(watch.pid_file),
                timeout=10.0,
                cancel_probe=probe,
            )

        assert "stopped by caller" in str(exc_info.value)
        assert polls == 2
        assert wait_until(watch.stopped)


def test_cancel_probe_with_process_fake(process_fake: ProcessFake) -> None:
    """`ProcessFake` records `cancel_probe` on the call and invokes it once before answering
    (#9787)."""
    calls = 0

    def probe() -> None:
        nonlocal calls
        calls += 1
        raise _CancelProbeError("fake cancelled")

    process_fake.answer(["git", "status"], ProcessAnswer(stdout="clean\n"))

    with pytest.raises(_CancelProbeError) as exc_info:
        run_subprocess(["git", "status"], cancel_probe=probe)

    assert "fake cancelled" in str(exc_info.value)
    assert calls == 1
    assert process_fake.calls[-1].cancel_probe is probe
