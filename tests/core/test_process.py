"""Tests for process execution utilities (sync and async)."""

from __future__ import annotations

import asyncio
import signal
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest

from devops_cli.core.process import run_subprocess, run_subprocess_async
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import EndedProcess
from tests.support.github_identity import faked_children
from tests.support.hung_children import (
    ESCAPED_GRANDCHILD,
    SUMMARY_LINE,
    HungChildWatch,
    fake_program,
    hung_script,
    hung_with_grandchild,
    interrupted_like_pytest,
    mark_second_signal,
    records_after_second_signal,
    records_stop_signals,
    watching,
)
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

pytestmark = pytest.mark.usefixtures("refuse_nested_test_runs", "default_signal_dispositions")

# A run's timeout counts from when it starts waiting for its child. A test that returns the spawn
# only once the child has written its pids needs a short one: the child hangs, so it always fires.
STARTED_RUN_TIMEOUT_SECONDS = 0.2


def _raise_file_not_found(*_args: Any, **_kwargs: Any) -> None:
    raise FileNotFoundError(2, "No such file or directory")


@pytest.mark.live("echo")
def test_run_subprocess_success() -> None:
    proc = run_subprocess(["echo", "hello"])
    assert proc.returncode == 0
    assert proc.stdout.strip() == "hello"


def test_run_subprocess_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess.Popen, "__init__", _raise_file_not_found)
    proc = run_subprocess(["non_existent_binary_12345"])
    assert proc.returncode == 127
    assert "not found" in proc.stderr.lower()


@pytest.mark.live("echo")
@pytest.mark.anyio
async def test_run_subprocess_async_success() -> None:
    proc = await run_subprocess_async(["echo", "hello async"])
    assert proc.returncode == 0
    assert proc.stdout.strip() == "hello async"


@pytest.mark.anyio
async def test_run_subprocess_async_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess.Popen, "__init__", _raise_file_not_found)
    proc = await run_subprocess_async(["non_existent_binary_12345"])
    assert proc.returncode == 127
    assert "not found" in proc.stderr.lower()


@pytest.mark.live("false")
@pytest.mark.anyio
async def test_run_subprocess_async_non_zero() -> None:
    proc = await run_subprocess_async(["false"])
    assert proc.returncode != 0


@pytest.mark.live("false")
def test_run_subprocess_check_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify run_subprocess error handling with check=True and timeouts."""
    import subprocess

    from devops_cli.dry_run import set_dry_run

    # 1. Non-zero exit with check=True
    with pytest.raises(subprocess.CalledProcessError) as raised:
        run_subprocess(["false"], check=True)
    assert raised.value is not None

    # 2. Not found with check=True
    with monkeypatch.context() as mp, pytest.raises(FileNotFoundError) as raised:
        mp.setattr(subprocess.Popen, "__init__", _raise_file_not_found)
        run_subprocess(["non_existent_binary_99999"], check=True)
    assert raised.value.errno == 2 or "No such file" in str(raised.value)

    # 3. Dry run execution
    set_dry_run(True)
    try:
        proc_dry = run_subprocess(["echo", "dry_run_test"])
        assert proc_dry.returncode == 0
    finally:
        set_dry_run(False)


@pytest.mark.live("false", "sleep")
@pytest.mark.anyio
async def test_run_subprocess_async_check_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify run_subprocess_async error handling with check=True and timeouts."""
    import subprocess

    # 1. Non-zero exit with check=True
    with pytest.raises(subprocess.CalledProcessError) as raised:
        await run_subprocess_async(["false"], check=True)
    assert raised.value.returncode == 1

    # 2. Not found with check=True
    with monkeypatch.context() as mp, pytest.raises(FileNotFoundError) as raised:
        mp.setattr(subprocess.Popen, "__init__", _raise_file_not_found)
        await run_subprocess_async(["non_existent_binary_99999"], check=True)
    assert raised.value.errno == 2 or "No such file" in str(raised.value)

    # 3. Timeout expiration
    with pytest.raises(subprocess.TimeoutExpired) as raised:
        await run_subprocess_async(["sleep", "10"], timeout=0.01)
    assert raised.value.timeout == 0.01


def test_run_subprocess_cwd_security() -> None:
    """Verify run_subprocess rejects traversal sequences and forbidden system directories in cwd."""
    from pathlib import Path

    from devops_cli.exceptions.security import SecurityError

    with pytest.raises(SecurityError) as raised:
        run_subprocess(["echo", "hi"], cwd=Path("../../../escaped"))
    assert raised.value.error_code == "SECURITY_ERROR"

    with pytest.raises(SecurityError) as raised:
        run_subprocess(["echo", "hi"], cwd=Path("/etc"))
    assert raised.value.error_code == "SECURITY_ERROR"


@pytest.mark.live("pwd")
def test_run_subprocess_runs_in_the_runtime_root() -> None:
    """Only a sandbox workspace refuses /run (#1115); a subprocess may still run there."""
    proc = run_subprocess(["pwd"], cwd=Path("/run"))
    assert (proc.returncode, proc.stdout.strip()) == (0, "/run")


@pytest.mark.anyio
async def test_run_subprocess_async_cwd_security() -> None:
    """Verify run_subprocess_async rejects traversal sequences and forbidden system directories in cwd."""
    from pathlib import Path

    from devops_cli.exceptions.security import SecurityError

    with pytest.raises(SecurityError) as raised:
        await run_subprocess_async(["echo", "hi"], cwd=Path("../../../escaped"))
    assert raised.value.error_code == "SECURITY_ERROR"

    with pytest.raises(SecurityError) as raised:
        await run_subprocess_async(["echo", "hi"], cwd=Path("/etc"))
    assert raised.value.error_code == "SECURITY_ERROR"


@pytest.mark.live("sh")
@pytest.mark.anyio
async def test_run_subprocess_async_timeout_kills_process_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify run_subprocess_async timeout kills entire process group including grandchildren.

    The spawn returns only once the child has written its pids (#1888)."""
    with watching(tmp_path / "pids") as watch:
        _spawn_once_started(monkeypatch, watch)
        with pytest.raises(subprocess.TimeoutExpired) as raised:
            await run_subprocess_async(
                hung_with_grandchild(watch.pid_file), timeout=STARTED_RUN_TIMEOUT_SECONDS
            )
        assert raised.value is not None

        assert await _until(watch.stopped)


def test_process_group_guard_helpers() -> None:
    """Verify process group validation guards against PID 1, 0, negative PIDs, and self."""
    import os

    from devops_cli.core.process import _is_invalid_pgid

    self_pgrp = os.getpgrp() if hasattr(os, "getpgrp") else -1
    assert (
        _is_invalid_pgid(1),
        _is_invalid_pgid(0),
        _is_invalid_pgid(-1),
        _is_invalid_pgid(None),  # type: ignore[arg-type]
        _is_invalid_pgid(self_pgrp) if self_pgrp > 1 else True,
        _is_invalid_pgid(999999),
    ) == (True, True, True, True, True, False)


def test_terminate_process_group_guards_and_lifecycle(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify terminate_process_group guards against PID <= 1, self, and signals group or process."""
    import os
    import signal
    from unittest.mock import MagicMock

    from devops_cli.core.process import terminate_process_group

    assert terminate_process_group(0) is False
    assert terminate_process_group(1) is False
    assert terminate_process_group(-10) is False
    mock_pid: Any = MagicMock()
    assert terminate_process_group(mock_pid) is False
    assert terminate_process_group(os.getpid()) is False

    # The test sets a group number of its own, so the guard does not see the group of the test
    # process. The images start devops under tini (#8059, #8414), but a container with no init
    # still puts devops in group 1, and the guard refuses group 1 (#6340).
    own_pgid = 4242
    mock_kill = MagicMock()
    mock_killpg = MagicMock()
    monkeypatch.setattr(os, "kill", mock_kill)
    monkeypatch.setattr(os, "killpg", mock_killpg)
    monkeypatch.setattr(os, "getpgrp", lambda: own_pgid)
    monkeypatch.setattr(os, "getpgid", lambda pid: own_pgid)

    assert terminate_process_group(42424, signal.SIGTERM) is True
    assert mock_kill.call_count == 1
    assert mock_killpg.call_count == 0

    mock_kill.reset_mock()
    mock_killpg.reset_mock()
    monkeypatch.setattr(os, "getpgid", lambda pid: 99999 if pid != 0 else own_pgid)

    assert terminate_process_group(42424, signal.SIGTERM) is True
    assert mock_kill.call_count == 0
    assert mock_killpg.call_count == 1


def _records(log: Path) -> list[str]:
    """The records in a log the hung child writes, none before it writes one."""
    return log.read_text(encoding="utf-8").split() if log.is_file() else []


async def _until(condition: Any) -> bool:
    """Whether `condition` came to hold within the handoff bound, polled off the event loop."""
    return await asyncio.to_thread(wait_until, condition)


def _spawn_once_started(monkeypatch: pytest.MonkeyPatch, watch: HungChildWatch) -> None:
    """Make each spawn return only once the hung child has written its pids (#1888, #1902).

    A run's timeout counts from when it starts waiting for its child. With this spawn, the timeout
    fires after the child and its grandchild exist, however busy the host is, so no wall-clock
    deadline for them to start remains. The child hangs, so the timeout always fires."""
    real_spawn = asyncio.create_subprocess_exec

    async def spawn_once_started(*argv: Any, **kwargs: Any) -> asyncio.subprocess.Process:
        process = await real_spawn(*argv, **kwargs)
        assert await _until(watch.started), "the child wrote no pids"
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn_once_started)


@pytest.mark.live("sh")
@pytest.mark.anyio
async def test_a_cancelled_run_stops_its_whole_process_group(tmp_path: Path) -> None:
    """Cancelling run_subprocess_async, as Ctrl-C cancels the task `asyncio.run` drives, stops
    its child's whole process group, so the grandchild it started, which ignores SIGINT as a
    background job does, does not outlive the run, as a timeout stops it (#1669)."""
    with watching(tmp_path / "pids") as watch:
        run = asyncio.create_task(run_subprocess_async(hung_with_grandchild(watch.pid_file)))
        started = await _until(watch.started)
        run.cancel()
        with pytest.raises(asyncio.CancelledError) as raised:
            await run
        assert raised.value is not None

        assert (started, await _until(watch.stopped)) == (True, True)


@pytest.mark.live("sh")
@pytest.mark.anyio
async def test_a_cancelled_run_sends_its_group_sigint_first_so_its_teardown_runs(
    tmp_path: Path,
) -> None:
    """A cancelled run first sends its group the SIGINT a terminal would have sent, so a pytest
    in it runs its KeyboardInterrupt teardown, which here records itself and stops the
    grandchild it started, before any SIGTERM (#1669)."""
    marker = tmp_path / "teardown"
    with watching(tmp_path / "pids") as watch:
        hung = hung_with_grandchild(watch.pid_file, interrupted_like_pytest(marker))
        run = asyncio.create_task(run_subprocess_async(hung))
        started = await _until(watch.started)
        run.cancel()
        with pytest.raises(asyncio.CancelledError) as raised:
            await run
        assert raised.value is not None

        assert (started, await _until(watch.stopped), marker.is_file()) == (True, True, True)


@pytest.mark.live("sh")
@pytest.mark.anyio
async def test_a_further_cancellation_during_the_stop_cannot_skip_its_sigkill(
    tmp_path: Path,
) -> None:
    """A second cancellation while the stop waits out its grace, as a second Ctrl-C or SIGTERM
    makes, cuts the grace short and is raised only once the group is killed: a child and
    grandchild that ignore SIGINT and SIGTERM are stopped by SIGKILL, and the child records no
    SIGTERM after the test marked its second cancellation (#1669)."""
    signals = tmp_path / "signals"
    script = records_stop_signals(signals)
    with watching(tmp_path / "pids") as watch:
        run = asyncio.create_task(
            run_subprocess_async(hung_with_grandchild(watch.pid_file, script))
        )
        started = await _until(watch.started)
        run.cancel()
        interrupted = await _until(lambda: "int" in _records(signals))
        mark_second_signal(signals)
        run.cancel()
        with pytest.raises(asyncio.CancelledError) as raised:
            await run
        assert raised.value is not None

        assert (
            started,
            interrupted,
            await _until(watch.stopped),
            "term" in records_after_second_signal(signals),
        ) == (True, True, True, False)


@pytest.mark.live("sh")
@pytest.mark.anyio
async def test_a_cancellation_while_the_child_starts_still_stops_its_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cancellation that lands while `asyncio.create_subprocess_exec` is still returning, here a
    double of it that yields after the real start, still stops the child's whole group once the
    start completes, where asyncio's own clean-up would kill the child alone (#1669)."""
    real_spawn = asyncio.create_subprocess_exec
    spawned, release = asyncio.Event(), asyncio.Event()

    async def slow_spawn(*argv: Any, **kwargs: Any) -> asyncio.subprocess.Process:
        proc = await real_spawn(*argv, **kwargs)
        spawned.set()
        await release.wait()
        return proc

    monkeypatch.setattr(asyncio, "create_subprocess_exec", slow_spawn)
    with watching(tmp_path / "pids") as watch:
        hung = hung_with_grandchild(watch.pid_file, interrupted_like_pytest(tmp_path / "teardown"))
        run = asyncio.create_task(run_subprocess_async(hung))
        await asyncio.wait_for(spawned.wait(), THREAD_HANDOFF_BOUND_SECONDS)
        started = await _until(watch.started)
        run.cancel()
        await asyncio.sleep(0)
        release.set()
        with pytest.raises(asyncio.CancelledError) as raised:
            await run
        assert raised.value is not None

        assert (started, await _until(watch.stopped)) == (True, True)


@pytest.mark.live("sh")
@pytest.mark.anyio
async def test_a_cancellation_after_the_child_exited_still_stops_the_members_left(
    tmp_path: Path,
) -> None:
    """A run cancelled after its child has exited still stops the child's group, since killpg
    reaches the members left: here a grandchild that holds the run's output pipes open. The child
    exits once the test has watched it, so the watch checks it while it still runs (#1669)."""
    go = tmp_path / "go"
    script = hung_script(after_start=f'while [ ! -e "{go}" ]; do sleep 0.01; done; exit 0; ')
    with watching(tmp_path / "pids") as watch:
        hung = hung_with_grandchild(watch.pid_file, script)
        run = asyncio.create_task(run_subprocess_async(hung, capture_output=True))
        started = await _until(watch.started)
        go.touch()
        leader_exited = await _until(watch.leader_stopped)
        run.cancel()
        with pytest.raises(asyncio.CancelledError) as raised:
            await run
        assert raised.value is not None

        assert (started, leader_exited, await _until(watch.grandchild_stopped)) == (
            True,
            True,
            True,
        )


class _ExitedProcess:
    """A process whose output was read to the end and that then never reports done, standing in
    for a run cancelled after its child exited. asyncio's own Process raises ProcessLookupError
    from `kill()` once its transport has closed; this one does too."""

    def __init__(self, proc: asyncio.subprocess.Process) -> None:
        self._proc = proc
        self.pid = proc.pid
        self.exited = asyncio.Event()

    @property
    def returncode(self) -> int | None:
        return self._proc.returncode

    async def communicate(self, input: bytes | None = None) -> tuple[bytes, bytes]:
        await self._proc.communicate()
        self.exited.set()
        await asyncio.Event().wait()
        return b"", b""

    async def wait(self) -> int:
        return await self._proc.wait()

    def kill(self) -> None:
        raise ProcessLookupError


@pytest.mark.live("true")
@pytest.mark.anyio
async def test_a_cancellation_after_the_child_exited_stays_a_cancellation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cancellation that arrives once the child has exited, and its group is gone, stays a
    CancelledError, so `pytest` still exits as cancelled, rather than a
    ProcessLookupError from killing a child already reaped (#1669)."""
    real_spawn = asyncio.create_subprocess_exec
    started: list[_ExitedProcess] = []
    created = asyncio.Event()

    async def spawn(*argv: Any, **kwargs: Any) -> _ExitedProcess:
        started.append(_ExitedProcess(await real_spawn(*argv, **kwargs)))
        created.set()
        return started[-1]

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    run = asyncio.create_task(run_subprocess_async(["true"]))
    await asyncio.wait_for(created.wait(), THREAD_HANDOFF_BOUND_SECONDS)
    await asyncio.wait_for(started[0].exited.wait(), THREAD_HANDOFF_BOUND_SECONDS)
    run.cancel()

    with pytest.raises(asyncio.CancelledError) as raised:
        await run
    assert raised.type is asyncio.CancelledError


@pytest.mark.live("sh")
@pytest.mark.anyio
async def test_a_run_that_hangs_after_its_summary_line_is_stopped_at_its_bound_with_its_group(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A serial narrowed run that prints its summary line and then hangs, here a fake pytest
    with a grandchild, is stopped with its whole group at the run's timeout, which counts from
    the start of the run, not from the summary line (#1669). `pytest` has no timeout
    option, so its 1800 s bound cannot be shortened through it; the test drives the runner it
    uses, `run_subprocess_async`, with a short one. The spawn returns only once the child has
    written its pids, so a loaded host cannot stop the child before it writes them (#1902)."""
    script = hung_script(before=f'echo "{SUMMARY_LINE}"; ')
    with watching(tmp_path / "pids") as watch:
        _spawn_once_started(monkeypatch, watch)
        hung = hung_with_grandchild(watch.pid_file, script)
        with pytest.raises(subprocess.TimeoutExpired) as raised:
            await run_subprocess_async(
                hung, capture_output=False, timeout=STARTED_RUN_TIMEOUT_SECONDS
            )
        assert raised.value is not None

        assert (SUMMARY_LINE in capfd.readouterr().out, await _until(watch.stopped)) == (
            True,
            True,
        )


@pytest.mark.live("sh")
@pytest.mark.anyio
async def test_a_timed_out_check_is_stopped_with_sigterm_first_and_reports_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A timeout, which the checks share, still sends SIGTERM first, never the SIGINT a
    cancellation forwards, and still raises TimeoutExpired with the command and timeout (#1669).
    The spawn returns only once the child has written its pids, so its traps are set before the
    timeout fires, however busy the host is (#1902)."""
    signals = tmp_path / "signals"
    script = hung_script(
        before=f'trap \'echo term >> "{signals}"; kill "$c"; exit 143\' TERM; ',
        on_interrupt=f'echo int >> "{signals}"',
    )
    with watching(tmp_path / "pids") as watch:
        _spawn_once_started(monkeypatch, watch)
        hung = hung_with_grandchild(watch.pid_file, script)
        with pytest.raises(subprocess.TimeoutExpired) as timed_out:
            await run_subprocess_async(hung, timeout=STARTED_RUN_TIMEOUT_SECONDS)

        assert (
            (timed_out.value.cmd, timed_out.value.timeout),
            await _until(watch.stopped),
            signals.read_text(encoding="utf-8"),
        ) == ((hung, STARTED_RUN_TIMEOUT_SECONDS), True, "term\n")


def test_process_runner_seam() -> None:
    """Verify get_process_runner returns the active runner, set replaces it, and reset restores it."""
    from collections.abc import Sequence

    from devops_cli.config.defaults import DEFAULT_SUBPROCESS_TIMEOUT_SECONDS
    from devops_cli.core.process import (
        DefaultProcessRunner,
        get_process_runner,
        reset_process_runner,
        set_process_runner,
    )

    runner = get_process_runner()
    assert isinstance(runner, DefaultProcessRunner)

    class CustomRunner:
        def prepare_cmd(self, cmd: Sequence[str] | list[str]) -> list[str]:
            return list(cmd)

        def run(
            self,
            cmd: Sequence[str] | list[str],
            *,
            input: str | None = None,
            cwd: Path | None = None,
            env: dict[str, str] | None = None,
            capture_output: bool = True,
            text: bool = True,
            check: bool = False,
            quiet: bool = False,
            timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
            isolate_env: bool = True,
            extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
            local_read: bool = False,
            intent: str | None = None,
        ) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(
                args=["custom"], returncode=0, stdout="custom output"
            )

        async def run_async(
            self,
            cmd: Sequence[str] | list[str],
            *,
            cwd: Path | None = None,
            env: dict[str, str] | None = None,
            capture_output: bool = True,
            text: bool = True,
            check: bool = False,
            quiet: bool = False,
            timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
            isolate_env: bool = True,
            extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
            local_read: bool = False,
            intent: str | None = None,
        ) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(
                args=["custom_async"], returncode=0, stdout="custom async"
            )

        def spawn_detached(
            self,
            cmd: Sequence[str] | list[str],
            *,
            isolate_env: bool = True,
            extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
        ) -> EndedProcess:
            return EndedProcess()

    custom = CustomRunner()
    set_process_runner(custom)
    try:
        assert get_process_runner() is custom
        proc = run_subprocess(["echo", "ignored"])
        assert proc.stdout == "custom output"
    finally:
        reset_process_runner()

    assert isinstance(get_process_runner(), DefaultProcessRunner)


def test_uv_preview_flags_injection() -> None:
    """Verify uv commands automatically receive preview features if not present."""
    from devops_cli.core.process import prepare_tool_cmd

    assert prepare_tool_cmd(["uv", "run", "pytest"]) == [
        "uv",
        "--preview-features",
        "malware-check,check-command",
        "run",
        "pytest",
    ]
    assert prepare_tool_cmd(["uv", "--preview-features", "malware-check", "run"]) == [
        "uv",
        "--preview-features",
        "malware-check",
        "run",
    ]
    assert prepare_tool_cmd(["git", "status"]) == ["git", "status"]


def test_default_process_runner_spawn_sandbox() -> None:
    """DefaultProcessRunner.spawn_sandbox starts a process in a new session with piped streams."""
    from devops_cli.core.process import DefaultProcessRunner

    proc = DefaultProcessRunner().spawn_sandbox(["git", "--version"])
    try:
        stdout, _ = proc.communicate(timeout=5)
        assert proc.returncode == 0
        assert b"git version" in stdout
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def test_terminate_process_group_custom_os() -> None:
    """terminate_process_group uses custom os module when passed."""
    import signal
    from unittest.mock import MagicMock

    from devops_cli.core.process import terminate_process_group

    mock_os = MagicMock()
    mock_os.getpid.return_value = 999
    mock_os.getpgrp.return_value = 100
    mock_os.getpgid.side_effect = lambda p: 200 if p == 200 else 100
    assert terminate_process_group(200, os_module=mock_os) is True
    mock_os.killpg.assert_called_once_with(200, signal.SIGTERM)


def test_dry_run_intent_handling() -> None:
    """Under dry run, mutating commands return PlannedProcessResult and do not execute; declared local reads execute."""
    from devops_cli.dry_run import set_dry_run
    from devops_cli.dry_run.requests import PlannedRequest

    set_dry_run(True)
    try:
        res_mutating = run_subprocess(["git", "commit", "-m", "fix"])
        assert isinstance(res_mutating, PlannedRequest)
        assert isinstance(res_mutating, subprocess.CompletedProcess)
        assert res_mutating.method == "git"
        assert res_mutating.argv == ("git", "commit", "-m", "fix")
        assert res_mutating.returncode == 0
        assert res_mutating.stdout == ""

        res_gh = run_subprocess(["gh", "pr", "view", "100"])
        assert isinstance(res_gh, PlannedRequest)
        assert res_gh.method == "gh"

        res_read = run_subprocess(["git", "rev-parse", "--is-inside-work-tree"], local_read=True)
        assert not isinstance(res_read, PlannedRequest)
        assert res_read.returncode == 0
        assert res_read.stdout.strip() == "true"
    finally:
        set_dry_run(False)


# The words of each git child, with the GH_TOKEN and GITHUB_TOKEN of its environment. Each git
# child gets the session's token, also a local one and one after the global options of git (#6691).
GIT_CHILDREN = (
    ["git", "push", "origin", "feat/184-example"],
    ["git", "-C", "work/example", "fetch", "origin", "main"],
    ["git", "ls-remote", "--heads", "origin"],
    ["git", "add", "-A"],
    ["git", "-c", "user.name=example", "commit", "-q", "-m", "fix"],
    ["git", "remote", "get-url", "origin"],
)


def _tokens_of(argv: list[str]) -> tuple[str | None, str | None, str | None]:
    with faked_children(return_value=subprocess.CompletedProcess(argv, 0, "", "")) as run:
        run_subprocess(argv, env={"GITHUB_TOKEN": "caller"})
    env = run.call_args.kwargs["env"]
    return env.get("GH_TOKEN"), env.get("GITHUB_TOKEN"), env.get("GH_CONFIG_DIR")


@pytest.mark.parametrize("argv", GIT_CHILDREN, ids=lambda argv: " ".join(argv[1:3]))
def test_a_git_child_gets_the_session_token(
    argv: list[str], monkeypatch: pytest.MonkeyPatch, pin_github_session: str
) -> None:
    monkeypatch.setenv("GH_TOKEN", "ambient")
    assert _tokens_of(argv) == (pin_github_session, None, None)


def test_a_gh_child_gets_the_session_token_in_its_environment(
    monkeypatch: pytest.MonkeyPatch, pin_github_session: str
) -> None:
    """A gh child gets the session's token as GH_TOKEN, and no other token. The process runner
    makes no configuration folder for it (#6691)."""
    monkeypatch.setenv("GH_TOKEN", "ambient")
    assert _tokens_of(["gh", "api", "rate_limit"]) == (pin_github_session, None, None)


def test_a_gh_child_of_the_app_gets_the_installation_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime, timedelta

    from devops_cli.core import process

    process.reset_github_token()
    monkeypatch.setattr(process, "acts_as_github_app", lambda: True)
    monkeypatch.setattr(
        process,
        "github_identity",
        lambda: process.GitHubIdentity(key="app:1", login="app[bot]", renews=True),
    )
    installation = "ghs_" + "x" * 36
    expires = datetime.now(UTC) + timedelta(hours=1)
    monkeypatch.setattr(process, "_lookup_session_token", lambda: (installation, expires))

    assert _tokens_of(["gh", "api", "rate_limit"]) == (installation, None, None)


def _popen_once_started(monkeypatch: pytest.MonkeyPatch, watch: HungChildWatch) -> None:
    """Make each start of a child return only once the hung child has written its pids, as
    `_spawn_once_started` does for the async run, so the timeout fires after the grandchild
    exists."""

    class _StartedPopen(subprocess.Popen):  # type: ignore[type-arg]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            assert wait_until(watch.started), "the child wrote no pids"

    monkeypatch.setattr(subprocess, "Popen", _StartedPopen)


@pytest.mark.live("sh")
def test_a_token_child_that_times_out_leaves_no_process_of_its_group(
    pin_github_session: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A git child gets the token in its environment, and so does each helper that it starts. The
    child starts in a session of its own, and a timeout kills its whole process group, not only
    the child."""
    with watching(tmp_path / "pids") as watch:
        git = fake_program(tmp_path / "bin" / "git", watch.pid_file)
        _popen_once_started(monkeypatch, watch)
        with pytest.raises(subprocess.TimeoutExpired) as raised:
            run_subprocess([str(git), "fetch", "origin"], timeout=STARTED_RUN_TIMEOUT_SECONDS)

        assert (raised.value.timeout, wait_until(watch.stopped)) == (
            STARTED_RUN_TIMEOUT_SECONDS,
            True,
        )


def _repo_with_a_slow_hook(root: Path, started: Path) -> Path:
    """A repository with a changed tracked file and a `pre-commit` hook that marks `started` and
    sleeps. `git commit -a` holds `.git/index.lock` while the hook runs."""
    repo = root / "repo"

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    git("config", "user.name", "Example")
    git("config", "user.email", "example@example.com")
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    git("add", "a.txt")
    git("commit", "-q", "--no-verify", "-m", "a")
    hooks = root / "hooks"
    hooks.mkdir()
    hook = hooks / "pre-commit"
    hook.write_text(f"#!/bin/sh\ntouch '{started}'\nsleep 30\n", encoding="utf-8")
    hook.chmod(0o755)
    git("config", "core.hooksPath", str(hooks))
    (repo / "a.txt").write_text("b\n", encoding="utf-8")
    return repo


@pytest.mark.real_sleep
@pytest.mark.live("git", "sh", "sleep")
def test_a_ctrl_c_lets_a_git_child_with_the_token_remove_its_lock(
    pin_github_session: str, tmp_path: Path
) -> None:
    """A git child that gets the token runs in a session of its own, so the SIGINT of the terminal
    does not reach it. A Ctrl+C sends that SIGINT to the group of the child and waits as
    `subprocess.run` waits, so git removes `.git/index.lock` before any SIGKILL (#6691). The waits
    of `subprocess` after a Ctrl+C are real sleeps."""
    assert threading.current_thread() is threading.main_thread()
    started = tmp_path / "started"
    repo = _repo_with_a_slow_hook(tmp_path, started)

    def press_ctrl_c() -> None:
        if wait_until(started.exists):
            signal.pthread_kill(threading.main_thread().ident or 0, signal.SIGINT)

    presser = threading.Thread(target=press_ctrl_c, daemon=True)
    presser.start()
    with pytest.raises(KeyboardInterrupt) as interrupted:
        run_subprocess(["git", "-C", str(repo), "commit", "-a", "-q", "-m", "x"], timeout=60)
    presser.join(THREAD_HANDOFF_BOUND_SECONDS)

    assert (interrupted.type, started.exists(), (repo / ".git" / "index.lock").exists()) == (
        KeyboardInterrupt,
        True,
        False,
    )


def _escaped_git(tmp_path: Path, watch: HungChildWatch, script: str = "") -> Path:
    """A stand-in git that gets the token and starts a grandchild in a session of its own, as a
    nested `devops` starts its gh and git children (#8401)."""
    return fake_program(
        tmp_path / "bin" / "git",
        watch.pid_file,
        script or hung_script(grandchild=ESCAPED_GRANDCHILD),
    )


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "setsid", "sleep")
def test_a_token_child_that_times_out_leaves_no_descendant_in_another_session(
    pin_github_session: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A timeout stops the child that gets the token and each of its descendants, also one that
    left the session of the child (#8401)."""
    with watching(tmp_path / "pids", escapes=True) as watch:
        git = _escaped_git(tmp_path, watch)
        _popen_once_started(monkeypatch, watch)
        with pytest.raises(subprocess.TimeoutExpired) as raised:
            run_subprocess([str(git), "fetch", "origin"], timeout=STARTED_RUN_TIMEOUT_SECONDS)

        assert (raised.value.timeout, wait_until(watch.stopped)) == (
            STARTED_RUN_TIMEOUT_SECONDS,
            True,
        )


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "setsid", "sleep")
def test_a_child_in_the_callers_group_that_times_out_leaves_no_descendant(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A child with no token runs in the process group of the caller. A timeout stops it and
    each of its descendants, also one in a session of its own (#8401)."""
    with watching(tmp_path / "pids", escapes=True) as watch:
        _popen_once_started(monkeypatch, watch)
        with pytest.raises(subprocess.TimeoutExpired) as raised:
            run_subprocess(
                hung_with_grandchild(watch.pid_file, hung_script(grandchild=ESCAPED_GRANDCHILD)),
                timeout=STARTED_RUN_TIMEOUT_SECONDS,
            )

        assert (raised.value.timeout, wait_until(watch.stopped)) == (
            STARTED_RUN_TIMEOUT_SECONDS,
            True,
        )


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "setsid", "sleep")
def test_a_ctrl_c_sends_sigint_to_the_group_first_and_then_stops_each_descendant(
    pin_github_session: str, tmp_path: Path
) -> None:
    """A Ctrl+C gives the group of a child with the token SIGINT before any SIGTERM. The child and
    its grandchild in another session ignore both, so SIGKILL stops them after the grace
    (#8401)."""
    assert threading.current_thread() is threading.main_thread()
    log = tmp_path / "signals.log"
    with watching(tmp_path / "pids", escapes=True) as watch:
        git = _escaped_git(tmp_path, watch, records_stop_signals(log, ESCAPED_GRANDCHILD))

        def press_ctrl_c() -> None:
            if wait_until(watch.started):
                signal.pthread_kill(threading.main_thread().ident or 0, signal.SIGINT)

        presser = threading.Thread(target=press_ctrl_c, daemon=True)
        presser.start()
        with pytest.raises(KeyboardInterrupt) as interrupted:
            run_subprocess([str(git), "fetch", "origin"], timeout=60)
        presser.join(THREAD_HANDOFF_BOUND_SECONDS)

        assert (interrupted.type, wait_until(watch.stopped)) == (KeyboardInterrupt, True)
        records = _records(log)
        assert (records[:1], set(records)) == (["int"], {"int", "term"})


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "sleep")
def test_a_child_and_a_grandchild_that_ignore_sigterm_get_sigkill_after_the_grace(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A timeout gives the child and its grandchild SIGTERM first. Both ignore it, so SIGKILL
    stops both after `DEFAULT_SHELL_STOP_GRACE_SECONDS` (#8401)."""
    log = tmp_path / "signals.log"
    with watching(tmp_path / "pids", escapes=True) as watch:
        _popen_once_started(monkeypatch, watch)
        with pytest.raises(subprocess.TimeoutExpired) as raised:
            run_subprocess(
                hung_with_grandchild(watch.pid_file, records_stop_signals(log)),
                timeout=STARTED_RUN_TIMEOUT_SECONDS,
            )

        assert (raised.value.timeout, wait_until(watch.stopped), "term" in _records(log)) == (
            STARTED_RUN_TIMEOUT_SECONDS,
            True,
            True,
        )


def test_a_timed_out_and_a_failed_checked_child_record_their_outcome(
    otlp: FakeCollector,
) -> None:
    """A child that times out and a checked child that fails each leave a span with an error
    status and a `SUBPROCESS_DURATION` point with status `error`. The span of the failed child
    holds its masked error sample (#8401)."""
    token = "ghp_" + "b" * 36
    with faked_children(
        side_effect=[
            subprocess.TimeoutExpired(["kubectl"], 5),
            subprocess.CompletedProcess(["helm"], 1, "", f"error: token {token} refused\n"),
        ]
    ):
        with pytest.raises(subprocess.TimeoutExpired) as timed_out:
            run_subprocess(["kubectl", "get", "pods"], timeout=5)
        with pytest.raises(subprocess.CalledProcessError) as failed:
            run_subprocess(["helm", "upgrade", "example"], check=True)

    spans = sorted(
        (span.name, span.status_code, span.attributes.get("subprocess.error_sample"))
        for span in otlp.spans
        if span.name in {"subprocess.kubectl", "subprocess.helm"}
    )
    points = {
        attributes["bin"]: attributes["status"]
        for attributes, _ in otlp.points("devops_cli_subprocess_duration_seconds")
    }
    assert (timed_out.value.timeout, failed.value.returncode, spans, points) == (
        5,
        1,
        [
            (
                "subprocess.helm",
                "STATUS_CODE_ERROR",
                "error: token <masked-github-token> refused\n",
            ),
            ("subprocess.kubectl", "STATUS_CODE_ERROR", None),
        ],
        {"kubectl": "error", "helm": "error"},
    )


@pytest.mark.live("sh", "setsid", "sleep")
def test_a_child_that_exits_before_its_timeout_leaves_its_daemon_running(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A child that ends before its timeout gets no signal, and a process that it starts on
    purpose in a session of its own runs on (#8401)."""
    with watching(tmp_path / "pids", escapes=True) as watch:
        _popen_once_started(monkeypatch, watch)
        done = run_subprocess(
            hung_with_grandchild(
                watch.pid_file, hung_script(grandchild=ESCAPED_GRANDCHILD, hang=False)
            ),
            timeout=THREAD_HANDOFF_BOUND_SECONDS,
        )

        assert (done.returncode, watch.leader_stopped(), watch.grandchild_stopped()) == (
            0,
            True,
            False,
        )


def test_a_refresh_that_reads_the_token_finishes_while_the_hold_is_waited(
    monkeypatch: pytest.MonkeyPatch, clock: Any, tmp_path: Path
) -> None:
    """A limiter refresh spawning a fake gh child finishes while another caller waits a hold (#7934)."""
    import json
    import time

    # The pool models an independent caller that has no context to carry.
    from concurrent.futures import ThreadPoolExecutor  # noqa: TID251
    from datetime import UTC, datetime, timedelta

    from devops_cli.core import process
    from devops_cli.github.rate_limiter import (
        GitHubRateLimiter,
        reset_github_rate_limiter,
    )

    process.reset_github_token()
    reset_github_rate_limiter()
    identity = process.GitHubIdentity(key="app:901", login="test-app[bot]", renews=True)
    monkeypatch.setattr(process, "acts_as_github_app", lambda: True)
    monkeypatch.setattr(process, "github_identity", lambda: identity)

    limiter = GitHubRateLimiter(persist_path=tmp_path / "ledger.json")
    monkeypatch.setattr(
        "devops_cli.github.rate_limiter.identity_rate_limiter", lambda _key: limiter
    )

    mints: list[float] = []
    valid_expiry = datetime.now(UTC) + timedelta(hours=1)

    def fake_lookup() -> tuple[str, datetime | None]:
        mints.append(clock.monotonic())
        return f"ghs_{len(mints)}", valid_expiry

    monkeypatch.setattr(process, "_lookup_session_token", fake_lookup)

    payload = {
        "resources": {
            "core": {"limit": 5000, "used": 0, "remaining": 5000, "reset": int(time.time()) + 3600}
        }
    }
    refresh_calls: list[list[str]] = []

    def fake_gh(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        argv = list(args[0])
        refresh_calls.append(argv)
        kwargs["env"].get("GH_TOKEN")
        return subprocess.CompletedProcess(argv, 0, json.dumps(payload), "")

    hold = 30.0
    limiter.hold_for_rate_limit(hold, resource="core")
    refresh_waits: list[float] = []
    refreshed = False

    def refresh_in_worker() -> None:
        nonlocal refreshed
        if refreshed:
            return
        refreshed = True
        with ThreadPoolExecutor(max_workers=1) as pool:
            before = clock.monotonic()
            future = pool.submit(limiter.acquire, "core")
            future.result(timeout=THREAD_HANDOFF_BOUND_SECONDS)
            refresh_waits.append(clock.monotonic() - before)

    clock.after_each_sleep(refresh_in_worker)
    with faked_children(side_effect=fake_gh):
        token = process.github_token()

    assert (
        token,
        len(refresh_calls),
        len(mints),
        mints[0] >= hold,
        bool(refresh_waits and refresh_waits[0] <= hold),
    ) == ("ghs_1", 1, 1, True, True)


def test_a_renewal_that_is_rate_limited_holds_the_next_mint_while_the_kept_token_serves(
    monkeypatch: pytest.MonkeyPatch, clock: Any, tmp_path: Path
) -> None:
    """A rate-limited renewal returns the kept token and holds the next exchange (#7934)."""
    from datetime import UTC, datetime, timedelta

    from devops_cli.core import process
    from devops_cli.exceptions.git import GitHubRateLimitError
    from devops_cli.github.rate_limiter import (
        GitHubRateLimiter,
        reset_github_rate_limiter,
    )

    process.reset_github_token()
    reset_github_rate_limiter()
    identity = process.GitHubIdentity(key="app:902", login="test-app[bot]", renews=True)
    monkeypatch.setattr(process, "acts_as_github_app", lambda: True)
    monkeypatch.setattr(process, "github_identity", lambda: identity)

    limiter = GitHubRateLimiter(persist_path=tmp_path / "ledger.json")
    monkeypatch.setattr(
        "devops_cli.github.rate_limiter.identity_rate_limiter", lambda _key: limiter
    )

    calls = 0

    def fake_lookup() -> tuple[str, datetime | None]:
        nonlocal calls
        calls += 1
        if calls == 1:
            return "ghs_first", datetime.now(UTC) + timedelta(minutes=5)
        if calls == 2:
            raise GitHubRateLimitError("limited", details={"status": 429, "retry_after": 30.0})
        return "ghs_second", datetime.now(UTC) + timedelta(hours=1)

    monkeypatch.setattr(process, "_lookup_session_token", fake_lookup)

    first = process.github_token()
    second = process.github_token()
    waits_after_kept = list(clock.waits)
    third = process.github_token()

    assert (first, second, waits_after_kept, third, clock.waits, calls) == (
        "ghs_first",
        "ghs_first",
        [],
        "ghs_second",
        [30.0],
        3,
    )


def test_a_valid_kept_token_waits_no_hold(
    monkeypatch: pytest.MonkeyPatch, clock: Any, tmp_path: Path
) -> None:
    """A valid kept token serves without waiting a hold on the installation ledger (#7934)."""
    from datetime import UTC, datetime, timedelta

    from devops_cli.core import process
    from devops_cli.github.rate_limiter import (
        GitHubRateLimiter,
        reset_github_rate_limiter,
    )

    process.reset_github_token()
    reset_github_rate_limiter()
    identity = process.GitHubIdentity(key="app:903", login="test-app[bot]", renews=True)
    monkeypatch.setattr(process, "acts_as_github_app", lambda: True)
    monkeypatch.setattr(process, "github_identity", lambda: identity)

    limiter = GitHubRateLimiter(persist_path=tmp_path / "ledger.json")
    monkeypatch.setattr(
        "devops_cli.github.rate_limiter.identity_rate_limiter", lambda _key: limiter
    )
    monkeypatch.setattr(
        process,
        "_lookup_session_token",
        lambda: ("ghs_valid", datetime.now(UTC) + timedelta(hours=1)),
    )

    first = process.github_token()
    limiter.hold_for_rate_limit(30.0, resource="core")
    second = process.github_token()

    assert (first, second, clock.waits) == ("ghs_valid", "ghs_valid", [])


def _token_renewal_script(monkeypatch: pytest.MonkeyPatch, outcomes: list[Exception | str]) -> None:
    """Make each lookup of the installation token raise or return the next outcome. A token that
    comes back expires in 5 minutes, so the next call finds its renewal due."""
    from datetime import UTC, datetime, timedelta

    from devops_cli.core import process

    process.reset_github_token()
    identity = process.GitHubIdentity(key="app:904", login="test-app[bot]", renews=True)
    monkeypatch.setattr(process, "acts_as_github_app", lambda: True)
    monkeypatch.setattr(process, "github_identity", lambda: identity)
    monkeypatch.setattr(process, "_wait_github_hold", lambda _token_key, _identity_key: None)
    script = iter(outcomes)

    def lookup() -> tuple[str, Any]:
        outcome = next(script)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome, datetime.now(UTC) + timedelta(minutes=5)

    monkeypatch.setattr(process, "_lookup_session_token", lookup)


def test_a_failed_renewal_logs_its_cause_once_until_a_renewal_works(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The warning names the cause of the refused renewal and its traceback. It comes once for the
    run of failed renewals and again after a renewal that worked, not on each call (#8410)."""
    import logging

    from devops_cli.core import process
    from devops_cli.exceptions.git import GitHubUnreadError

    refused = GitHubUnreadError("GitHub answered the token exchange with HTTP 502")
    _token_renewal_script(
        monkeypatch,
        ["ghs_1", refused, refused, refused, "ghs_2", refused],
    )

    with caplog.at_level(logging.WARNING, logger="devops_cli.core.process"):
        tokens = [process.github_token() for _ in range(6)]

    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert (
        tokens,
        len(warnings),
        all("HTTP 502" in r.getMessage() for r in warnings),
        all(r.exc_info and r.exc_info[1] is refused for r in warnings),
    ) == (["ghs_1", "ghs_1", "ghs_1", "ghs_1", "ghs_2", "ghs_2"], 2, True, True)


def test_a_renewal_that_finds_no_token_logs_the_reason_of_the_lookup(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A renewal that raises `GitHubUnauthenticatedError` keeps the old token and logs the reason."""
    import logging

    from devops_cli.core import process
    from devops_cli.exceptions.git import GitHubUnauthenticatedError

    _token_renewal_script(
        monkeypatch, ["ghs_1", GitHubUnauthenticatedError("the installation was removed")]
    )

    with caplog.at_level(logging.WARNING, logger="devops_cli.core.process"):
        tokens = [process.github_token() for _ in range(2)]

    assert (tokens, [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]) == (
        ["ghs_1", "ghs_1"],
        [
            "The renewal of the GitHub token failed (the installation was removed); the kept "
            "token serves until it expires"
        ],
    )


def test_lookup_session_token_propagates_unauthenticated_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`_lookup_session_token` raises `GitHubUnauthenticatedError` with `_lookup_github_token`'s reason."""
    from devops_cli.core import process
    from devops_cli.exceptions.git import GitHubUnauthenticatedError

    def raise_missing() -> str:
        raise GitHubUnauthenticatedError("gh auth login is required")

    monkeypatch.setattr(process, "acts_as_github_app", lambda: False)
    monkeypatch.setattr(process, "_lookup_github_token", raise_missing)

    with pytest.raises(GitHubUnauthenticatedError, match="gh auth login is required"):
        process._lookup_session_token()


def test_fetch_and_store_session_token_logs_renewal_reason_on_401(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """`_fetch_and_store_session_token` logs a warning holding `HTTP 401` and keeps the cached token."""
    import logging
    from datetime import UTC, datetime, timedelta

    from devops_cli.core import process
    from devops_cli.exceptions.git import GitHubUnauthenticatedError

    process.reset_github_token()
    token_key = ("app:905", ())
    process._github_tokens[token_key] = ("ghs_cached", datetime.now(UTC) + timedelta(minutes=2))
    monkeypatch.setattr(
        process,
        "_lookup_session_token",
        lambda: (_ for _ in ()).throw(GitHubUnauthenticatedError("HTTP 401")),
    )

    with caplog.at_level(logging.WARNING, logger="devops_cli.core.process"):
        kept, rate_limit_error = process._fetch_and_store_session_token(token_key, None)

    assert (kept, rate_limit_error) == ("ghs_cached", None)
    assert [
        "HTTP 401" in r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
    ] == [True]


def test_token_lookup_annotations_keep_token_and_reason_apart() -> None:
    """No GitHub token lookup returns a tuple or union holding more than one `str` member (#8729)."""
    from typing import get_args, get_origin, get_type_hints

    from devops_cli.core import process
    from devops_cli.github import app_installation

    def _str_count(annotation: Any) -> int:
        if annotation is str:
            return 1
        origin = get_origin(annotation)
        if origin is None:
            return 0
        return sum(_str_count(arg) for arg in get_args(annotation))

    for func in (
        process._lookup_github_token,
        process._lookup_session_token,
        process._fetch_and_store_session_token,
        app_installation.mint_installation_token,
        app_installation.mint_row_installation_token,
    ):
        hints = get_type_hints(func)
        assert _str_count(hints["return"]) <= 1, (func.__name__, hints["return"])
