"""Tests for process execution utilities."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.core import clock
from devops_cli.core.process import run_subprocess, stop_children, stopped_child_stdout
from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import EndedProcess
from tests.support.github_identity import faked_children
from tests.support.hung_children import (
    ESCAPED_GRANDCHILD,
    HungChildWatch,
    fake_program,
    hung_script,
    hung_with_grandchild,
    records_stop_signals,
    watching,
)
from tests.support.main_thread_signals import signals_to_main_thread
from tests.support.paths import REPO_ROOT
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

pytestmark = [pytest.mark.usefixtures("default_signal_dispositions"), pytest.mark.live("git")]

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


def test_run_subprocess_in_a_missing_folder_names_the_folder_and_not_the_program(
    tmp_path: Path,
) -> None:
    """The start of a child gives the same error for a missing program and for a missing working
    directory (#11129)."""
    folder = tmp_path / "gone"
    proc = run_subprocess(["git", "tag"], cwd=folder)
    assert (proc.returncode, proc.stderr) == (127, f"Working directory '{folder}' not found")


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


def test_run_encodes_a_text_input_when_text_is_false() -> None:
    """A caller that starts a child in bytes mode gives its text `input` as it is, and the runner
    encodes it, because `Popen.communicate` takes bytes in that mode (#9476)."""
    with faked_children(return_value=subprocess.CompletedProcess(["cat"], 0, b"a\r\n", b"")) as run:
        proc = run_subprocess(["cat"], input="a\r\n", text=False)

    assert (proc.stdout, run.call_args.kwargs["input"]) == (b"a\r\n", b"a\r\n")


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
    assert mock_kill.call_count == 1
    assert mock_killpg.call_count == 0

    mock_kill.reset_mock()
    mock_killpg.reset_mock()
    assert terminate_process_group(99999, signal.SIGTERM) is True
    assert mock_kill.call_count == 0
    assert mock_killpg.call_count == 1


def _records(log: Path) -> list[str]:
    """The records in a log the hung child writes, none before it writes one."""
    return log.read_text(encoding="utf-8").split() if log.is_file() else []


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
            private_tmpdir: bool = False,
        ) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(
                args=["custom"], returncode=0, stdout="custom output"
            )

        def spawn_detached(
            self,
            cmd: Sequence[str] | list[str],
            *,
            cwd: Path | None = None,
            stdout: Any = None,
            isolate_env: bool = True,
            extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
            new_session: bool = True,
        ) -> EndedProcess:
            return EndedProcess()

        def spawn_sandbox(self, cmd: Sequence[str] | list[str]) -> EndedProcess:
            return EndedProcess()

        def spawn_attached(
            self,
            cmd: Sequence[str] | list[str],
            *,
            isolate_env: bool = True,
            extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
        ) -> Any:
            return EndedProcess()

        def stop_children(self, sig: int = 15) -> None:
            return None

        def process_start_ticks(self, pid: int) -> int | None:
            return None

        def process_is_running(self, pid: int, start_ticks: int | None) -> bool:
            return False

        def terminate_process_group(
            self, pid: int, sig: int = 15, *, start_ticks: int | None = None
        ) -> bool:
            return False

    custom = CustomRunner()
    set_process_runner(custom)
    try:
        assert get_process_runner() is custom
        proc = run_subprocess(["echo", "ignored"])
        assert proc.stdout == "custom output"
    finally:
        reset_process_runner()

    assert isinstance(get_process_runner(), DefaultProcessRunner)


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


def _resolve_token_file(monkeypatch: pytest.MonkeyPatch, path: Path | None) -> None:
    """Set `roadmap.resolve.github_token_file` to `path` (unset it for None), and forget the
    session's token, so the next lookup reads the setting."""
    from devops_cli.config.constants import CONST_GITHUB_APP_PRIVATE_KEY_ENV
    from devops_cli.config.settings import reset_settings_cache
    from devops_cli.core import process

    monkeypatch.delenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, raising=False)
    if path is None:
        monkeypatch.delenv("DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE", raising=False)
    else:
        monkeypatch.setenv("DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE", str(path))
    reset_settings_cache()
    process.reset_github_token()


def _started(run: Any) -> list[list[str]]:
    return [list(call.args[0]) for call in run.call_args_list]


def test_the_token_file_of_the_resolve_pod_is_the_token_of_each_gh_child(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The file that the init container of the resolve pod writes gives the session's token: a gh
    child gets it as GH_TOKEN, and no `gh auth token` child starts (#8884)."""
    from devops_cli.core import process

    token = "ghs_" + "r" * 36
    token_file = tmp_path / "github-token"
    token_file.write_text(token + "\n", encoding="utf-8")
    _resolve_token_file(monkeypatch, token_file)

    with faked_children(return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
        found = process.github_token()
        run_subprocess(["gh", "api", "rate_limit"])

    assert found == token
    assert _started(run) == [["gh", "api", "rate_limit"]]
    assert run.call_args.kwargs["env"]["GH_TOKEN"] == token


@pytest.mark.parametrize("has_setting", [False, True], ids=["unset", "file-absent"])
def test_without_the_token_file_the_lookup_runs_gh_auth_token(
    has_setting: bool, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """With the setting unset, or naming no file, the lookup runs `gh auth token` as before."""
    from devops_cli.core import process

    _resolve_token_file(monkeypatch, tmp_path / "absent" if has_setting else None)

    with faked_children(
        return_value=subprocess.CompletedProcess([], 0, "ghp_" + "p" * 36 + "\n", "")
    ) as run:
        found = process.github_token()

    assert found == "ghp_" + "p" * 36
    assert _started(run) == [["gh", "auth", "token"]]


def _popen_once_started(monkeypatch: pytest.MonkeyPatch, watch: HungChildWatch) -> None:
    """Make each start of a child return only once the hung child has written its pids, so the
    timeout fires after the grandchild exists."""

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

    with (
        signals_to_main_thread((started.exists, signal.SIGINT)),
        pytest.raises(KeyboardInterrupt) as interrupted,
    ):
        run_subprocess(["git", "-C", str(repo), "commit", "-a", "-q", "-m", "x"], timeout=60)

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
        with (
            signals_to_main_thread((watch.started, signal.SIGINT)),
            pytest.raises(KeyboardInterrupt) as interrupted,
        ):
            run_subprocess([str(git), "fetch", "origin"], timeout=60)

        assert (interrupted.type, wait_until(watch.stopped)) == (KeyboardInterrupt, True)
        records = _records(log)
        assert (records[:1], set(records)) == (["int"], {"int", "term"})


LATE_START_SECONDS = 0.5
"""How long the start of a child returns late, so a Ctrl+C lands in the start (#8955)."""


def _late_exec(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the start of a child return `LATE_START_SECONDS` after the exec of the child."""
    start = subprocess.Popen._execute_child  # type: ignore[attr-defined]

    def late(self: Any, *args: Any, **kwargs: Any) -> None:
        start(self, *args, **kwargs)
        clock.sleep(LATE_START_SECONDS)

    monkeypatch.setattr(subprocess.Popen, "_execute_child", late)


def _late_record(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the record of a started child return `LATE_START_SECONDS` late."""
    from devops_cli.core import process

    record = process._record_child

    def late(child: Any) -> None:
        clock.sleep(LATE_START_SECONDS)
        record(child)

    monkeypatch.setattr(process, "_record_child", late)


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "setsid", "sleep")
@pytest.mark.parametrize("late", [_late_exec, _late_record], ids=["exec", "record"])
def test_a_ctrl_c_while_the_child_starts_still_stops_the_child_tree(
    pin_github_session: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    late: Callable[[pytest.MonkeyPatch], None],
) -> None:
    """A Ctrl+C that comes after the exec of the child and before `_run_child` holds the child
    stops the child tree like a Ctrl+C later does. Python can raise `KeyboardInterrupt` after any
    bytecode, so `_run_child` holds the signal during the start and re-sends it once the child is
    recorded (#8955)."""
    assert threading.current_thread() is threading.main_thread()
    log = tmp_path / "signals.log"
    with watching(tmp_path / "pids", escapes=True) as watch:
        git = _escaped_git(tmp_path, watch, records_stop_signals(log, ESCAPED_GRANDCHILD))
        late(monkeypatch)
        with (
            signals_to_main_thread((watch.started, signal.SIGINT)),
            pytest.raises(KeyboardInterrupt) as interrupted,
        ):
            run_subprocess([str(git), "fetch", "origin"], timeout=60)

        assert (interrupted.type, wait_until(watch.stopped)) == (KeyboardInterrupt, True)
        records = _records(log)
        assert (records[:1], set(records)) == (["int"], {"int", "term"})


@pytest.mark.real_sleep
@pytest.mark.live("sh", "sleep")
def test_the_sigint_handler_is_the_same_after_a_normal_run_and_after_a_ctrl_c(
    pin_github_session: str, tmp_path: Path
) -> None:
    """The hold of the signal restores the handler that was in place, for a run that ends and for
    one that a Ctrl+C stops (#8955)."""
    before = signal.getsignal(signal.SIGINT)
    with watching(tmp_path / "pids") as watch:
        run_subprocess(["sleep", "0"], timeout=STARTED_RUN_TIMEOUT_SECONDS)
        after_a_run = signal.getsignal(signal.SIGINT)
        git = fake_program(tmp_path / "bin" / "git", watch.pid_file)
        with (
            signals_to_main_thread((watch.started, signal.SIGINT)),
            pytest.raises(KeyboardInterrupt) as interrupted,
        ):
            run_subprocess([str(git), "fetch", "origin"], timeout=60)
        after_a_ctrl_c = signal.getsignal(signal.SIGINT)

    assert (interrupted.type, after_a_run, after_a_ctrl_c) == (KeyboardInterrupt, before, before)


@pytest.mark.live("sleep")
def test_a_child_runs_from_a_worker_thread_with_no_handler_change() -> None:
    """Python runs signal handlers in the main thread only, and `signal.signal` raises
    `ValueError` in another thread, so a worker thread holds nothing (#8955)."""
    with ContextPropagatingThreadPoolExecutor(max_workers=1) as pool:
        done = pool.submit(
            run_subprocess, ["sleep", "0"], timeout=STARTED_RUN_TIMEOUT_SECONDS
        ).result()

    assert done.returncode == 0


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


def _saves_after_an_interrupt(log: Path, *, chatter: bool = True) -> str:
    """A script that saves its work after one SIGINT, as `tofu` does. It writes more than a pipe
    holds, goes on for longer than the wait that a Ctrl+C gives any other child, and records
    `saved` when its grandchild still runs, as `tofu` needs its provider plugin. The grandchild
    ignores SIGINT, as a plugin does. Each SIGTERM is recorded as `term`."""
    return hung_script(
        before=f"trap 'echo term >> \"{log}\"' TERM; ",
        on_interrupt=(
            f'echo int >> "{log}"; {"printf %0100000d 0; " if chatter else ""}sleep 0.5; '
            f'kill -0 $c && echo saved >> "{log}"; kill $c; exit 0'
        ),
    )


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "sleep")
@pytest.mark.parametrize(
    ("stop", "expected"),
    [
        ("ctrl-c", KeyboardInterrupt),
        ("limit", subprocess.TimeoutExpired),
        ("cancelled", InterruptedError),
    ],
)
def test_a_child_with_an_interrupt_grace_gets_one_interrupt_and_the_time_to_save(
    stop: str,
    expected: type[BaseException],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A Ctrl+C, the time limit and a cancelled call send one SIGINT. The child ends by itself and
    gets no second signal, its plugin gets none, and the runner reads its output up to its end."""
    log = tmp_path / "signals.log"

    def cancelled() -> None:
        if watch.started():
            raise InterruptedError

    with watching(tmp_path / "pids") as watch:
        if stop == "limit":
            _popen_once_started(monkeypatch, watch)
        presses = [(watch.started, signal.SIGINT)] if stop == "ctrl-c" else []
        with signals_to_main_thread(*presses), pytest.raises(expected) as stopped:
            run_subprocess(
                hung_with_grandchild(watch.pid_file, _saves_after_an_interrupt(log)),
                timeout=STARTED_RUN_TIMEOUT_SECONDS if stop == "limit" else 60,
                cancel_probe=cancelled if stop == "cancelled" else None,
                interrupt_grace=THREAD_HANDOFF_BOUND_SECONDS,
            )

        assert (_records(log), wait_until(watch.stopped)) == (["int", "saved"], True)
    assert stopped_child_stdout(stopped.value) == "0" * 100_000


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("ps", "sh", "sleep")
def test_a_child_on_the_terminal_stays_in_the_session_of_the_caller_and_gets_one_interrupt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A child whose output is not captured can need the terminal, which it loses in a session of
    its own. So the SIGINT of a limit goes to the child alone, not to the group of the caller."""
    log = tmp_path / "signals.log"
    session = tmp_path / "session"
    script = f'ps -o sid= -p $$ > "{session}"; {_saves_after_an_interrupt(log, chatter=False)}'
    with watching(tmp_path / "pids", escapes=True) as watch:
        _popen_once_started(monkeypatch, watch)
        with pytest.raises(subprocess.TimeoutExpired, match="timed out"):
            run_subprocess(
                hung_with_grandchild(watch.pid_file, script),
                capture_output=False,
                timeout=STARTED_RUN_TIMEOUT_SECONDS,
                interrupt_grace=THREAD_HANDOFF_BOUND_SECONDS,
            )

        assert (_records(log), wait_until(watch.stopped)) == (["int", "saved"], True)
    assert int(session.read_text(encoding="utf-8")) == os.getsid(0)


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "setsid", "sleep")
@pytest.mark.parametrize("second", ["during-the-grace", "before-the-interrupt"])
def test_a_second_ctrl_c_ends_the_interrupt_grace(
    second: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A person who does not wait presses Ctrl+C again. The child tree then gets the SIGTERM and
    the SIGKILL of any other child, also when the second press comes before the stop sent its
    SIGINT."""
    from devops_cli.core import process

    log = tmp_path / "signals.log"
    walk = process._descendants

    def press_and_walk(child: Any) -> Any:
        signal.raise_signal(signal.SIGINT)
        return walk(child)

    with watching(tmp_path / "pids", escapes=True) as watch:
        presses: list[tuple[Callable[[], bool], signal.Signals]] = [(watch.started, signal.SIGINT)]
        if second == "before-the-interrupt":
            monkeypatch.setattr(process, "_descendants", press_and_walk)
        else:
            presses.append((lambda: _records(log) == ["int"], signal.SIGINT))
        with (
            signals_to_main_thread(*presses),
            pytest.raises(KeyboardInterrupt) as interrupted,
        ):
            run_subprocess(
                hung_with_grandchild(watch.pid_file, records_stop_signals(log, ESCAPED_GRANDCHILD)),
                timeout=60,
                interrupt_grace=600,
            )

        assert (interrupted.type, wait_until(watch.stopped)) == (KeyboardInterrupt, True)
    # The shell can run the traps of two signals of one moment in any order.
    records = _records(log)
    assert (records.count("int"), set(records)) == (1, {"int", "term"})


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "setsid", "sleep")
def test_a_child_that_does_not_end_in_its_interrupt_grace_is_stopped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The grace is bounded, so a run with nobody at it still ends."""
    log = tmp_path / "signals.log"
    with watching(tmp_path / "pids", escapes=True) as watch:
        _popen_once_started(monkeypatch, watch)
        with pytest.raises(subprocess.TimeoutExpired, match="timed out"):
            run_subprocess(
                hung_with_grandchild(watch.pid_file, records_stop_signals(log, ESCAPED_GRANDCHILD)),
                timeout=STARTED_RUN_TIMEOUT_SECONDS,
                interrupt_grace=STARTED_RUN_TIMEOUT_SECONDS,
            )

        assert wait_until(watch.stopped)
    records = _records(log)
    assert (records[:1], set(records)) == (["int"], {"int", "term"})


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "sleep")
def test_the_stop_of_the_process_interrupts_a_child_with_a_grace_and_ends_the_others_as_before(
    tmp_path: Path,
) -> None:
    """The SIGTERM handler stops the recorded children (#8514). The child with a grace gets one
    SIGINT and saves its work. Its plugin gets no SIGTERM, and each other child gets it."""
    soft_log, hard_log = tmp_path / "soft.log", tmp_path / "hard.log"

    def run(watch: HungChildWatch, script: str, grace: float | None) -> int:
        # The runner writes the input after it records the child, so a child that wrote its pids
        # is one that the stop finds.
        argv = hung_with_grandchild(watch.pid_file, f"read go; {script}")
        return run_subprocess(argv, input="go\n", timeout=60, interrupt_grace=grace).returncode

    with (
        watching(tmp_path / "soft") as soft,
        watching(tmp_path / "hard", escapes=True) as hard,
        ContextPropagatingThreadPoolExecutor(max_workers=2) as pool,
    ):
        saves = _saves_after_an_interrupt(soft_log)
        ends = hung_script(before=f"trap 'echo term >> \"{hard_log}\"; exit 7' TERM; ")
        soft_run = pool.submit(run, soft, saves, THREAD_HANDOFF_BOUND_SECONDS)
        hard_run = pool.submit(run, hard, ends, None)
        assert wait_until(soft.started)
        assert wait_until(hard.started)
        stop_children(signal.SIGTERM)

        codes = [each.result(THREAD_HANDOFF_BOUND_SECONDS) for each in (soft_run, hard_run)]
        assert (codes, wait_until(soft.stopped), wait_until(hard.stopped)) == ([0, 7], True, True)
    assert (_records(soft_log), _records(hard_log)) == (["int", "saved"], ["term"])


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "sleep")
def test_a_stop_of_the_process_in_the_grace_of_a_child_sends_no_second_interrupt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A pod can stop while the child saves its work after a limit."""
    log = tmp_path / "signals.log"

    def stop_in_the_grace() -> None:
        if wait_until(lambda: _records(log) == ["int"]):
            stop_children(signal.SIGTERM)

    with watching(tmp_path / "pids") as watch:
        _popen_once_started(monkeypatch, watch)
        stopper = threading.Thread(target=stop_in_the_grace, daemon=True)
        stopper.start()
        with pytest.raises(subprocess.TimeoutExpired, match="timed out"):
            run_subprocess(
                hung_with_grandchild(watch.pid_file, _saves_after_an_interrupt(log)),
                timeout=STARTED_RUN_TIMEOUT_SECONDS,
                interrupt_grace=THREAD_HANDOFF_BOUND_SECONDS,
            )
        stopper.join(THREAD_HANDOFF_BOUND_SECONDS)

        assert (_records(log), wait_until(watch.stopped)) == (["int", "saved"], True)


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh", "sleep")
def test_a_stop_on_the_thread_that_waits_for_the_child_does_not_block_its_output(
    tmp_path: Path,
) -> None:
    """The SIGTERM handler runs on the main thread, which then reads no pipe. A child that writes
    more than a pipe holds after its interrupt must still get to the end of its work."""
    log = tmp_path / "signals.log"

    previous = signal.signal(signal.SIGUSR1, lambda *_: stop_children(signal.SIGTERM))
    try:
        with (
            watching(tmp_path / "pids") as watch,
            signals_to_main_thread((watch.started, signal.SIGUSR1)),
        ):
            # The runner writes the input after it records the child, so a child that wrote its pids
            # is one that the stop finds.
            script = f"read go; {_saves_after_an_interrupt(log)}"
            ended = run_subprocess(
                hung_with_grandchild(watch.pid_file, script),
                input="go\n",
                timeout=60,
                interrupt_grace=THREAD_HANDOFF_BOUND_SECONDS,
            )
            assert wait_until(watch.stopped)
    finally:
        signal.signal(signal.SIGUSR1, previous)

    assert (_records(log), ended.returncode) == (["int", "saved"], 0)
    assert ended.stdout == "0" * 100_000


@pytest.mark.live("python", "sh", "sleep")
def test_a_child_with_an_interrupt_grace_goes_on_when_the_runner_is_killed(tmp_path: Path) -> None:
    """A closed terminal or a SIGKILL ends devops and not its child. The next line of the child
    must not end it with SIGPIPE before it has saved its work."""
    log = tmp_path / "work.log"
    child = (
        "kill -9 $PPID; while kill -0 $PPID 2>/dev/null; do sleep 0.02; done; "
        f"echo still creating; echo still creating >&2; echo saved >> '{log}'"
    )
    runner = (
        "from devops_cli.core.process import run_subprocess; "
        f"run_subprocess(['sh', '-c', {child!r}], interrupt_grace=60)"
    )

    killed = subprocess.run(
        [sys.executable, "-c", runner],
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        check=False,
    )

    assert killed.returncode == -signal.SIGKILL
    assert wait_until(lambda: _records(log) == ["saved"])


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


def test_an_unchecked_child_that_fails_records_its_masked_stderr_sample(
    otlp: FakeCollector,
) -> None:
    """A child that exits non-zero with `check=False` leaves the masked sample of its stderr in
    `subprocess.error_sample`, and the event `subprocess_failed` holds only the exit code. Its span
    keeps the status OK and no `error` attribute, because the caller can expect the exit. The
    sample holds no stdout (#9281)."""
    token = "ghp_" + "d" * 36
    with faked_children(
        return_value=subprocess.CompletedProcess(
            ["gh"], 1, "a full plan on stdout\n", f"error: token {token} refused\n"
        )
    ):
        result = run_subprocess(["gh", "api", "repos/example/example"])

    (span,) = [span for span in otlp.spans if span.name == "subprocess.gh"]
    assert (
        result.returncode,
        span.status_code,
        span.attributes.get("error"),
        span.attributes.get("subprocess.error_sample"),
        otlp.event_attributes("subprocess_failed"),
    ) == (
        1,
        "STATUS_CODE_OK",
        None,
        "error: token <masked-github-token> refused\n",
        [{"exit_code": "1"}],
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


@pytest.mark.parametrize(
    ("cmd", "expected"),
    [
        (["git", "-C", "repo", "fetch", "origin"], "fetch"),
        (["git", "-c", "core.pager=cat", "log"], "log"),
        (
            ["/usr/bin/git", "--git-dir", "/var/repo/.git", "--work-tree", "/var/repo", "status"],
            "status",
        ),
        (["git", "--namespace", "ns", "--no-pager", "diff"], "diff"),
        (["git", "checkout", "secret-branch"], "checkout"),
        (["git", "gc", "--auto"], "other"),
        (["git", "--version"], "other"),
        (["gh", "-R", "owner/repo", "pr", "view", "1"], "pr"),
        (["/usr/local/bin/gh", "api", "repos/example/app"], "api"),
        (["gh", "gist", "list"], "other"),
        (["ls", "-la"], None),
        ([], None),
    ],
)
def test_subprocess_operation_classifies_git_and_gh(cmd: list[str], expected: str | None) -> None:
    """`subprocess_operation` returns a bounded git/gh operation word, `other`, or `None` (#9221)."""
    from devops_cli.core.process import subprocess_operation

    assert subprocess_operation(cmd) == expected


def test_subprocess_span_attributes_sets_subcommand_only_for_git_and_gh() -> None:
    """`_subprocess_span_attributes` sets `subprocess.subcommand` for git/gh and omits it otherwise."""
    from devops_cli.core.process import _subprocess_span_attributes

    git_attrs = _subprocess_span_attributes(
        ["git", "-C", "repo", "fetch", "origin"], "git", None, 30.0
    )
    gh_attrs = _subprocess_span_attributes(
        ["gh", "-R", "owner/repo", "pr", "view", "1"], "gh", None, 30.0
    )
    ls_attrs = _subprocess_span_attributes(["ls", "-la"], "ls", None, 30.0)

    assert git_attrs["subprocess.subcommand"] == "fetch"
    assert gh_attrs["subprocess.subcommand"] == "pr"
    assert "subprocess.subcommand" not in ls_attrs


def test_subprocess_duration_metric_records_bounded_operation_label(
    monkeypatch: pytest.MonkeyPatch, otlp: Any
) -> None:
    """`run_subprocess` records bounded `op` on `devops_cli_subprocess_duration_seconds` for git/gh (#9221)."""
    from devops_cli.core import process
    from devops_cli.telemetry.instruments import SUBPROCESS_DURATION

    assert "op" in SUBPROCESS_DURATION.description

    def _fake_run_child(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd[0] == "git" and "timeout-cmd" in cmd:
            raise subprocess.TimeoutExpired(cmd, 1.0)
        return subprocess.CompletedProcess(cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(process, "_run_child", _fake_run_child)

    process.run_subprocess(["git", "fetch", "origin"])
    process.run_subprocess(["git", "checkout", "secret-branch"])
    process.run_subprocess(["gh", "-R", "owner/repo", "pr", "view", "1"])
    process.run_subprocess(["ls", "-la"])
    with pytest.raises(subprocess.TimeoutExpired, match="timeout-cmd"):
        process.run_subprocess(["git", "timeout-cmd"])

    points = otlp.points("devops_cli_subprocess_duration_seconds")
    by_bin_and_status = [
        (attrs.get("bin"), attrs.get("op"), attrs.get("status")) for attrs, _ in points
    ]
    assert ("git", "fetch", "ok") in by_bin_and_status
    assert ("git", "checkout", "ok") in by_bin_and_status
    assert ("gh", "pr", "ok") in by_bin_and_status
    assert ("ls", None, "ok") in by_bin_and_status
    assert ("git", "other", "error") in by_bin_and_status
    for attrs, _ in points:
        assert "secret-branch" not in str(attrs)
        if attrs.get("bin") == "ls":
            assert "op" not in attrs


class _SignalStop(BaseException):
    """A signal stop that is no `Exception`, as `AttemptKilled` is."""


def _raise_signal_stop(_signum: int, _frame: object) -> None:
    raise _SignalStop


@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh")
def test_a_signal_stop_keeps_the_output_when_a_lost_grandchild_holds_the_pipe(
    tmp_path: Path,
) -> None:
    """The stop does not find a grandchild whose parent ended, so it holds the pipe open. The
    runner waits a fixed time and keeps what the child wrote (#10355). The child sends the signal
    after it reads a line, so the runner has started its wait (#11658)."""
    pid_file = tmp_path / "grandchild.pid"
    script = (
        f"read go; (sleep 30 & echo $! > '{pid_file}'); echo written; sleep 0.2; "
        "kill -USR1 $PPID; exec sleep 30"
    )
    previous = signal.signal(signal.SIGUSR1, _raise_signal_stop)
    try:
        with pytest.raises(_SignalStop) as stopped:
            run_subprocess(["sh", "-c", script], input="go\n", timeout=60)
    finally:
        signal.signal(signal.SIGUSR1, previous)
        if pid_file.exists():
            os.kill(int(pid_file.read_text(encoding="utf-8")), signal.SIGKILL)

    assert stopped_child_stdout(stopped.value) == b"written\n"


@pytest.mark.process_table
@pytest.mark.live("sh", "sleep")
def test_the_watch_accepts_a_child_that_ends_just_before_its_signal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A watched child that is reaped before the SIGKILL of the watch is a stopped child (#11612).
    The watch then still kills the grandchild that runs, and closes each pidfd."""
    pidfds: list[int] = []
    send = signal.pidfd_send_signal

    def after_the_end_of_the_child(pidfd: int, sig: int) -> None:
        pidfds.append(pidfd)
        if child.returncode is None:
            child.kill()
            child.wait(THREAD_HANDOFF_BOUND_SECONDS)
        send(pidfd, sig)

    monkeypatch.setattr(signal, "pidfd_send_signal", after_the_end_of_the_child)
    with watching(tmp_path / "pids") as observer:
        with watching(tmp_path / "pids") as watch:
            child = subprocess.Popen(hung_with_grandchild(watch.pid_file), start_new_session=True)
            assert wait_until(observer.started)
            assert watch.started()

        assert wait_until(observer.stopped)
        assert len(pidfds) == 2
        for pidfd in pidfds:
            with pytest.raises(OSError, match="Bad file descriptor"):
                os.fstat(pidfd)
