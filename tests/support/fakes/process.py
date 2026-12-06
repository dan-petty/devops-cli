"""Process runner fake and recording types for hermetic subprocess testing (#775, ADR 0056).

Provides `ProcessFake` to replace real child process execution across sync and async
interfaces, recording calls and returning scripted answers.

`popen_answering` is the stdlib-edge fallback beneath the seam, for a test that needs the real
process runner: for the work of the runner itself, such as the token pin and the environment, or
for a fake that gives other programs to the real program. It stands in for `subprocess.Popen`,
which the runner and `subprocess.run` start each child with, and answers a child from one
run-shaped call (#8401).
"""

from __future__ import annotations

import itertools
import os
import signal
import subprocess
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pytest

from devops_cli.config.defaults import DEFAULT_SUBPROCESS_TIMEOUT_SECONDS
from devops_cli.core import clock as clock_seam
from devops_cli.core import process as core_process
from devops_cli.core.process import (
    PlannedProcessResult,
    prepare_tool_cmd,
)
from devops_cli.dry_run import is_dry_run
from tests.support.started_programs import started_words


@dataclass(frozen=True)
class ProcessCall:
    """A single process execution recorded by `ProcessFake`."""

    argv: tuple[str, ...]
    cwd: Path | None = None
    env: dict[str, str] | None = None
    timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS
    capture_output: bool = True
    intent: str | None = None
    local_read: bool = False
    stdin: str | bytes | None = None
    check: bool = False
    isolate_env: bool = True
    # Started with `spawn_detached`: in a session of its own, with nothing to wait for.
    detached: bool = False
    # The open file that a detached child writes its output to, or None.
    log: Any = None
    # The names of ambient variables the caller lets the child inherit besides the base set.
    extra_allowed_env: frozenset[str] = frozenset()


@dataclass(frozen=True)
class ProcessAnswer:
    """Scripted response for a matching command."""

    returncode: int = 0
    stdout: str = ""
    stderr: str = ""
    delay: float = 0.0
    side_effect: (
        BaseException
        | type[BaseException]
        | Callable[[ProcessCall], subprocess.CompletedProcess[str]]
        | None
    ) = None
    # The child that `spawn_detached` answers with, such as a process the test started itself,
    # or a callable that takes the call and returns that child.
    process: Any = None


@dataclass(frozen=True)
class EndedProcess:
    """A detached child that ended at once with `returncode`, as a program that fails at start."""

    returncode: int = 0
    pid: int = -1

    def poll(self) -> int | None:
        """The return code: the child has ended."""
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        """The return code at once: the child has ended."""
        return self.returncode

    def terminate(self) -> None:
        """No effect: the child has ended."""

    def kill(self) -> None:
        """No effect: the child has ended."""


class FakeChild:
    """A double for a child that the seam recorded, with no OS pipe: `run`, `run_async` and
    `spawn_attached` answer with it, so a stop of the seam has a child to signal (#8514)."""

    def __init__(self, *, pid: int = 23456, returncode: int | None = None) -> None:
        self.pid = pid
        self.returncode = returncode
        self.signals: list[int] = []

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)
        if self.returncode is None:
            self.returncode = -sig

    def terminate(self) -> None:
        self.send_signal(signal.SIGTERM)

    def kill(self) -> None:
        self.send_signal(signal.SIGKILL)


FIRST_FAKE_PID: Final[int] = 2**22
"""The first pid that `RunningChild` hands out. Linux gives no pid this high (its `PID_MAX_LIMIT` is
2**22), so no real process holds such a pid, and the refusal of the own pid and group never applies
to it."""

_FAKE_PIDS = itertools.count(FIRST_FAKE_PID)


class RunningChild:
    """A child that runs until a signal ends it, with a pid of its own that no process holds.
    `calls` holds each `terminate`, `wait` and `kill` in order, and `signals` each signal."""

    def __init__(self) -> None:
        self.pid = next(_FAKE_PIDS)
        self.returncode: int | None = None
        self.signals: list[int] = []
        self.calls: list[str] = []
        self.waits: list[float | None] = []
        # A child that SIGTERM does not end: only SIGKILL does.
        self.ignores_terminate = False

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self.calls.append("wait")
        self.waits.append(timeout)
        if self.returncode is None:
            raise subprocess.TimeoutExpired(cmd=["running-child"], timeout=timeout or 0.0)
        return self.returncode

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)
        if self.returncode is not None or sig == 0:
            return
        if sig == signal.SIGTERM and self.ignores_terminate:
            return
        self.returncode = -sig

    def terminate(self) -> None:
        self.calls.append("terminate")
        self.send_signal(signal.SIGTERM)

    def kill(self) -> None:
        self.calls.append("kill")
        self.send_signal(signal.SIGKILL)


class FakeSandboxProcess:
    """A double for a sandboxed child process with real OS pipes for stdout and stderr (#2149)."""

    def __init__(
        self,
        *,
        pid: int = 12345,
        returncode: int | None = None,
        stdout: bytes = b"",
        stderr: bytes = b"",
        hang_on_first_wait: bool = False,
        pipe_stdout_writer: bool = False,
        wait_error: Exception | None = None,
    ) -> None:
        self.pid = pid
        self._wait_error = wait_error
        self.returncode = (
            returncode if returncode is not None else (None if pipe_stdout_writer else 0)
        )
        self.signals: list[int] = []
        self.waits: list[float | None] = []
        self._hang_on_first_wait = hang_on_first_wait
        self._wait_count = 0
        self._poll_count = 0

        r_out, self._w_out = os.pipe()
        r_err, self._w_err = os.pipe()

        if stdout:
            os.write(self._w_out, stdout)
        if not pipe_stdout_writer:
            os.close(self._w_out)
            self._w_out = -1

        if stderr:
            os.write(self._w_err, stderr)
        os.close(self._w_err)
        self._w_err = -1

        self.stdout = os.fdopen(r_out, "rb", buffering=0)
        self.stderr = os.fdopen(r_err, "rb", buffering=0)

    def write_stdout(self, data: bytes) -> None:
        """Write additional bytes to stdout pipe while open."""
        if self._w_out >= 0:
            os.write(self._w_out, data)

    def close_stdout_writer(self) -> None:
        """Close write end of stdout pipe to signal EOF."""
        if self._w_out >= 0:
            os.close(self._w_out)
            self._w_out = -1

    def poll(self) -> int | None:
        self._poll_count += 1
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self.waits.append(timeout)
        self._wait_count += 1
        if self._wait_error is not None:
            raise self._wait_error
        if self._hang_on_first_wait and self._wait_count == 1:
            raise subprocess.TimeoutExpired(cmd=["bwrap"], timeout=timeout or 1.0)
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)
        if self.returncode is None:
            self.returncode = -sig

    def kill(self) -> None:
        self.send_signal(signal.SIGKILL)

    def terminate(self) -> None:
        self.send_signal(signal.SIGTERM)

    def close(self) -> None:
        self.close_stdout_writer()
        if not self.stdout.closed:
            self.stdout.close()
        if not self.stderr.closed:
            self.stderr.close()


FAKE_START_TICKS: Final[int] = 1000
"""The fake start time of the first child that a `ProcessFake` hands out; the next child has one more."""

ANSWERED_CHILD_PID: Final[int] = 2**22
"""The pid of a child that `popen_answering` answers. Linux gives no pid this high (its
`PID_MAX_LIMIT` is 2**22), so psutil finds no process with it and a signal to its group gets
ESRCH. A small pid could signal a real group, and a mock pid makes psutil raise `TypeError`."""

_STREAMS: Final[frozenset[str]] = frozenset({"stdin", "stdout", "stderr"})

RunAnswer = Callable[..., subprocess.CompletedProcess[Any]]
"""A run-shaped answer: it takes the arguments of a child with the keyword arguments of its start
(`env`, `cwd`, `text` and the others, but no stream), its `input` and its `timeout`, and returns
the finished child or raises, as `subprocess.run` does."""


def _run_kwargs(popen_kwargs: dict[str, Any]) -> dict[str, Any]:
    """The keyword arguments of a start, with no stream: the part of a run-shaped call that the
    start knows."""
    return {key: value for key, value in popen_kwargs.items() if key not in _STREAMS}


class AnsweredChild:
    """A child that a run-shaped answer stands in for, with each method of `subprocess.Popen` that
    `subprocess.run` and the process runner call. `communicate` calls the answer, and an error that
    the answer raises, such as `TimeoutExpired`, comes out of `communicate`. A signal ends a child
    that has no exit code yet. `wait` returns at once."""

    def __init__(self, args: Any, answer: RunAnswer, call: dict[str, Any]) -> None:
        self.args = args
        self.pid = ANSWERED_CHILD_PID
        self.returncode: int | None = None
        self.signals: list[int] = []
        self.stdin = self.stdout = self.stderr = None
        self._answer = answer
        self._call = call

    def __enter__(self) -> AnsweredChild:
        return self

    def __exit__(self, *_exc_info: object) -> None:
        return None

    def communicate(self, input: Any = None, timeout: float | None = None) -> tuple[Any, Any]:
        """The output of the answer to the child, given its input and its timeout."""
        done = self._answer(self.args, input=input, timeout=timeout, **self._call)
        self.returncode = done.returncode
        return done.stdout, done.stderr

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)
        if self.returncode is None:
            self.returncode = -sig

    def terminate(self) -> None:
        self.send_signal(signal.SIGTERM)

    def kill(self) -> None:
        self.send_signal(signal.SIGKILL)


def _every_program(_words: list[str]) -> bool:
    return True


def popen_answering(
    answer: RunAnswer | None = None,
    *,
    answers: Callable[[list[str]], bool] = _every_program,
    ran: Callable[[subprocess.CompletedProcess[Any], dict[str, Any]], None] | None = None,
) -> Callable[..., Any]:
    """A stand-in for `subprocess.Popen`, to install on the `subprocess` module. `answer` answers
    each child whose words `answers` accepts, through an `AnsweredChild`. The real `Popen` starts
    every other child, and the refusal of the floor still sees it. When `ran` is given, it gets the
    result and the run-shaped keyword arguments of each real child after its `communicate`.
    `subprocess.run` finds `Popen` in the `subprocess` module, so a run through it comes here too.
    """
    real_popen = subprocess.Popen
    start_real = real_popen if ran is None else _reporting(real_popen, ran)

    def start(args: Any, **kwargs: Any) -> Any:
        if answer is not None and answers(started_words(args)):
            return AnsweredChild(args, answer, _run_kwargs(kwargs))
        return start_real(args, **kwargs)

    return start


def _reporting(
    real_popen: type[subprocess.Popen[Any]],
    ran: Callable[[subprocess.CompletedProcess[Any], dict[str, Any]], None],
) -> Callable[..., Any]:
    """A start of a real child that gives the result of its `communicate` to `ran`."""

    class _ReportedChild(real_popen):  # type: ignore[misc,valid-type]
        def communicate(self, input: Any = None, timeout: float | None = None) -> tuple[Any, Any]:
            stdout, stderr = super().communicate(input, timeout)
            ran(subprocess.CompletedProcess(self.args, self.returncode, stdout, stderr), self.call)
            return stdout, stderr

    def start(args: Any, **kwargs: Any) -> Any:
        child = _ReportedChild(args, **kwargs)
        child.call = _run_kwargs(kwargs)
        return child

    return start


class ProcessFake:
    """A fake process runner that records calls and returns scripted answers."""

    def __init__(self) -> None:
        self.calls: list[ProcessCall] = []
        self._answers: list[
            tuple[
                Callable[[ProcessCall], bool],
                ProcessAnswer | Callable[[ProcessCall], ProcessAnswer],
            ]
        ] = []
        self.sandbox_processes: list[FakeSandboxProcess] = []
        self._sandbox_answers: list[FakeSandboxProcess | Callable[..., FakeSandboxProcess]] = []
        self.terminated_pids: list[tuple[int, int]] = []
        # Each child that a start handed out, for the stop and the start time of a recorded one.
        self._handed_out: list[Any] = []
        # The children that `run`, `run_async`, `spawn_sandbox` and `spawn_attached` started, and
        # the signal that `stop_children` recorded for each of them (#8514).
        self.children: list[Any] = []
        self.stop_signals: list[tuple[int, int]] = []

    def answer_sandbox(
        self,
        answer: FakeSandboxProcess | Callable[..., FakeSandboxProcess],
    ) -> None:
        """Script an answer for sandbox process execution."""
        self._sandbox_answers.append(answer)

    def spawn_sandbox(
        self,
        cmd: Sequence[str] | list[str],
    ) -> FakeSandboxProcess:
        """Spawn a fake sandbox process with piped streams and recorded execution."""
        core_process.require_child_start_allowed()
        call = ProcessCall(argv=tuple(cmd), capture_output=True)
        self.calls.append(call)
        if self._sandbox_answers:
            item = self._sandbox_answers.pop(0)
            proc = item(call) if callable(item) else item
        else:
            proc = FakeSandboxProcess(returncode=0)
        self.sandbox_processes.append(proc)
        self.children.append(proc)
        self.hand_out(proc)
        return proc

    def spawn_attached(
        self,
        cmd: Sequence[str] | list[str],
        *,
        env: dict[str, str] | None = None,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
    ) -> Any:
        """Record an attached start and answer with the scripted answer's `process`.

        With no `process` scripted, the child has ended at once with the answer's return code.
        """
        core_process.require_child_start_allowed()
        call = self._record_checked_call(
            tuple(cmd),
            env=env,
            capture_output=False,
            isolate_env=isolate_env,
            extra_allowed_env=extra_allowed_env,
        )
        ans = self._match_answer(call)
        if isinstance(ans.side_effect, BaseException):
            raise ans.side_effect
        if isinstance(ans.side_effect, type) and issubclass(ans.side_effect, BaseException):
            raise ans.side_effect()
        if ans.process is None:
            return EndedProcess(ans.returncode)
        child = ans.process(call) if callable(ans.process) else ans.process
        self.children.append(child)
        return self.hand_out(child)

    def stop_children(self, sig: int = signal.SIGTERM) -> None:
        """Record `sig` for each child that the seam started and that still runs, and send it."""
        for child in self.children:
            if child.poll() is None:
                self.stop_signals.append((child.pid, sig))
                child.send_signal(sig)

    def hand_out(self, child: Any) -> Any:
        """Count `child` among the children that this fake handed out and return it, so a test that
        writes the record of a forward by hand has a running child to point it at."""
        if not any(known is child for known in self._handed_out):
            self._handed_out.append(child)
        return child

    def _running(self, pid: int) -> Any | None:
        """The child that this fake handed out with `pid` and that still runs, or None."""
        for child in self._handed_out:
            if child.pid == pid and child.poll() is None:
                return child
        return None

    def _ticks_of(self, child: Any) -> int:
        """The fake start time of a child that this fake handed out."""
        return FAKE_START_TICKS + next(
            index for index, known in enumerate(self._handed_out) if known is child
        )

    def process_start_ticks(self, pid: int) -> int | None:
        """The fake start time of a running child that this fake handed out; None for each other
        pid and for a child that has ended. It never reads /proc."""
        child = self._running(pid)
        return None if child is None else self._ticks_of(child)

    def process_is_running(self, pid: int, start_ticks: int | None) -> bool:
        """Whether `pid` is a running child of this fake that started at `start_ticks`."""
        return start_ticks is not None and self.process_start_ticks(pid) == start_ticks

    def terminate_process_group(
        self, pid: int, sig: int = signal.SIGTERM, *, start_ticks: int | None = None
    ) -> bool:
        """Record the stop and signal the child that this fake handed out with `pid`.

        It refuses the pids that the real runner refuses first. It matches only a running child
        that it handed out, and its start time when the call gives one. For each other pid it
        returns False and sends no signal.
        """
        self.terminated_pids.append((pid, sig))
        if pid <= 1 or pid in (os.getpid(), os.getpgrp()):
            return False
        for sandbox in self.sandbox_processes:
            if sandbox.pid == pid:
                sandbox.send_signal(sig)
                return True
        child = self._running(pid)
        if child is None:
            return False
        if start_ticks is not None and start_ticks != self._ticks_of(child):
            return False
        if sig != 0:
            child.send_signal(sig)
        return True

    def reset(self) -> None:
        """Clear the recorded calls and the scripted answers, as a fresh fake holds them.

        A test that runs many examples with one fixture (a Hypothesis test) calls this at the
        start of each example, so no example sees the answers or calls of an earlier one.
        """
        self.calls.clear()
        self._answers.clear()
        self.sandbox_processes.clear()
        self._sandbox_answers.clear()
        self.terminated_pids.clear()
        self._handed_out.clear()
        self.children.clear()
        self.stop_signals.clear()

    @property
    def call_count(self) -> int:
        """The total number of commands executed through this fake."""
        return len(self.calls)

    def answer(
        self,
        matcher: str | Sequence[str] | Callable[[ProcessCall], bool],
        answer: ProcessAnswer | Callable[[ProcessCall], ProcessAnswer],
    ) -> None:
        """Script an answer for commands matching `matcher`.

        `matcher` can be:
        - A string: matches if the first argv word matches or argv starts with words.
        - A sequence of strings: matches if argv starts with this prefix.
        - A callable: called with `ProcessCall`, matches if returning true.
        """
        if callable(matcher):
            pred = matcher
        elif isinstance(matcher, str):
            tokens = tuple(matcher.split())

            def pred(call: ProcessCall, _tokens: tuple[str, ...] = tokens) -> bool:
                return call.argv[: len(_tokens)] == _tokens

        else:
            prefix = tuple(matcher)

            def pred(call: ProcessCall, _prefix: tuple[str, ...] = prefix) -> bool:
                return call.argv[: len(_prefix)] == _prefix

        self._answers.append((pred, answer))

    def _match_answer(self, call: ProcessCall) -> ProcessAnswer:
        for pred, ans in reversed(self._answers):
            if pred(call):
                return ans(call) if callable(ans) else ans
        return ProcessAnswer()

    def prepare_cmd(self, cmd: Sequence[str] | list[str]) -> list[str]:
        """Prepare command arguments list, injecting standardized uv preview features when starting uv."""
        return prepare_tool_cmd(cmd)

    def _record_checked_call(
        self,
        argv: tuple[str, ...],
        *,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        capture_output: bool = True,
        intent: str | None = None,
        local_read: bool = False,
        stdin: str | bytes | None = None,
        check: bool = False,
        isolate_env: bool = True,
        detached: bool = False,
        log: Any = None,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
    ) -> ProcessCall:
        """Validate env overrides through `build_subprocess_env`, record the call, and return it."""
        core_process.build_subprocess_env(
            env=env,
            isolate_env=isolate_env,
            extra_allowed_keys=extra_allowed_env,
        )
        call = ProcessCall(
            argv=argv,
            cwd=cwd,
            env=env,
            timeout=timeout,
            capture_output=capture_output,
            intent=intent,
            local_read=local_read,
            stdin=stdin,
            check=check,
            isolate_env=isolate_env,
            detached=detached,
            log=log,
            extra_allowed_env=frozenset(extra_allowed_env or ()),
        )
        self.calls.append(call)
        return call

    def run(
        self,
        cmd: Sequence[str],
        *,
        input: str | None = None,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        capture_output: bool = True,
        intent: str | None = None,
        local_read: bool = False,
        stdin: str | bytes | None = None,
        check: bool = False,
        **kwargs: Any,
    ) -> subprocess.CompletedProcess[str]:
        """Record and execute a synchronous subprocess command.

        `run_subprocess` sends a body as `input`, as the real runner takes it; the call records it
        as `stdin`.
        """
        core_process.require_child_start_allowed()
        full_cmd = prepare_tool_cmd(cmd)
        call = self._record_checked_call(
            tuple(full_cmd),
            cwd=cwd,
            env=env,
            timeout=timeout,
            capture_output=capture_output,
            intent=intent,
            local_read=local_read,
            stdin=stdin if stdin is not None else input,
            check=check,
            isolate_env=kwargs.get("isolate_env", True),
            extra_allowed_env=kwargs.get("extra_allowed_env"),
        )

        if is_dry_run() and not (local_read or intent in ("read", "local_read")):
            method = call.argv[0] if call.argv else "process"
            target = " ".join(call.argv[1:]) if len(call.argv) > 1 else "workspace"
            return PlannedProcessResult(
                method=method,
                target=target,
                argv=call.argv,
                stdin=call.stdin if isinstance(call.stdin, str) else None,
                env=tuple((k, v) for k, v in sorted((call.env or {}).items())),
            )

        ans = self._match_answer(call)

        if timeout > 0 and ans.delay > timeout:
            raise subprocess.TimeoutExpired(cmd=list(call.argv), timeout=timeout)
        if ans.delay > 0:
            clock_seam.sleep(ans.delay)

        if ans.side_effect is not None:
            if isinstance(ans.side_effect, BaseException):
                raise ans.side_effect
            if isinstance(ans.side_effect, type) and issubclass(ans.side_effect, BaseException):
                raise ans.side_effect()
            if callable(ans.side_effect):
                return ans.side_effect(call)

        if ans.process is not None:
            self.children.append(ans.process)
            self.hand_out(ans.process)

        res = subprocess.CompletedProcess[str](
            args=list(call.argv),
            returncode=ans.returncode,
            stdout=ans.stdout,
            stderr=ans.stderr,
        )
        if check and res.returncode != 0:
            raise subprocess.CalledProcessError(
                res.returncode, res.args, output=res.stdout, stderr=res.stderr
            )
        return res

    def spawn_detached(
        self,
        cmd: Sequence[str] | list[str],
        *,
        cwd: Path | None = None,
        log: Any = None,
        env: dict[str, str] | None = None,
        isolate_env: bool = True,
        extra_allowed_env: set[str] | list[str] | frozenset[str] | None = None,
    ) -> Any:
        """Record a detached start and answer with the scripted answer's `process`.

        With no `process` scripted, the child has ended at once with the answer's return code.
        """
        call = self._record_checked_call(
            tuple(cmd),
            cwd=cwd,
            env=env,
            capture_output=False,
            detached=True,
            log=log,
            isolate_env=isolate_env,
            extra_allowed_env=extra_allowed_env,
        )
        ans = self._match_answer(call)
        if isinstance(ans.side_effect, BaseException):
            raise ans.side_effect
        if isinstance(ans.side_effect, type) and issubclass(ans.side_effect, BaseException):
            raise ans.side_effect()
        if ans.process is None:
            return EndedProcess(ans.returncode)
        return self.hand_out(ans.process(call) if callable(ans.process) else ans.process)

    async def run_async(
        self,
        cmd: Sequence[str],
        *,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        capture_output: bool = True,
        intent: str | None = None,
        local_read: bool = False,
        stdin: str | bytes | None = None,
        check: bool = False,
        **kwargs: Any,
    ) -> subprocess.CompletedProcess[str]:
        """Record and execute an asynchronous subprocess command."""
        core_process.require_child_start_allowed()
        full_cmd = prepare_tool_cmd(cmd)
        call = self._record_checked_call(
            tuple(full_cmd),
            cwd=cwd,
            env=env,
            timeout=timeout,
            capture_output=capture_output,
            intent=intent,
            local_read=local_read,
            stdin=stdin,
            check=check,
            isolate_env=kwargs.get("isolate_env", True),
            extra_allowed_env=kwargs.get("extra_allowed_env"),
        )

        if is_dry_run() and not (local_read or intent in ("read", "local_read")):
            method = call.argv[0] if call.argv else "process"
            target = " ".join(call.argv[1:]) if len(call.argv) > 1 else "workspace"
            return PlannedProcessResult(
                method=method,
                target=target,
                argv=call.argv,
                stdin=call.stdin if isinstance(call.stdin, str) else None,
                env=tuple((k, v) for k, v in sorted((call.env or {}).items())),
            )

        ans = self._match_answer(call)

        if timeout > 0 and ans.delay > timeout:
            raise subprocess.TimeoutExpired(cmd=list(call.argv), timeout=timeout)
        if ans.delay > 0:
            clock_seam.sleep(ans.delay)

        if ans.side_effect is not None:
            if isinstance(ans.side_effect, BaseException):
                raise ans.side_effect
            if isinstance(ans.side_effect, type) and issubclass(ans.side_effect, BaseException):
                raise ans.side_effect()
            if callable(ans.side_effect):
                return ans.side_effect(call)

        if ans.process is not None:
            self.children.append(ans.process)
            self.hand_out(ans.process)

        res = subprocess.CompletedProcess[str](
            args=list(call.argv),
            returncode=ans.returncode,
            stdout=ans.stdout,
            stderr=ans.stderr,
        )
        if check and res.returncode != 0:
            raise subprocess.CalledProcessError(
                res.returncode, res.args, output=res.stdout, stderr=res.stderr
            )
        return res


@pytest.fixture
def process_fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[ProcessFake]:
    """The process runner edge, faked for every command that starts child processes (ADR 0056, #775).

    Installs an in-memory `ProcessFake` into the process runner seam. Any subprocess call
    via `run_subprocess`, `run_subprocess_async`, or `get_process_runner()` routes to this fake.
    Also fakes `shutil.which` for any tool not on the passthrough list (`git`, `bwrap`),
    returning a hermetic fake path `/usr/local/bin/<tool>`.
    """
    import shutil

    from devops_cli.core.process import reset_process_runner, set_process_runner

    fake = ProcessFake()
    set_process_runner(fake)

    real_which = shutil.which

    def fake_which(cmd: str, *args: Any, **kwargs: Any) -> str | None:
        cmd_name = Path(cmd).name
        if cmd_name in {"git", "bwrap"}:
            return real_which(cmd, *args, **kwargs)
        return f"/usr/local/bin/{cmd_name}"

    monkeypatch.setattr(shutil, "which", fake_which)
    try:
        yield fake
    finally:
        for proc in fake.sandbox_processes:
            proc.close()
        reset_process_runner()
