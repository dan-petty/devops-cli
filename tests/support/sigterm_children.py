"""Fresh interpreters whose SIGTERM stop must end a child that ignores SIGTERM (#9816, #9818).

Each program runs in a fresh interpreter with `PYTHONPATH` on the `src` of this tree, so a replay
on the base runs the base source. Before it imports the process seam and the handlers, it sets
`DEFAULT_CHILD_STOP_GRACE_SECONDS` of `devops_cli.config.defaults` to `STOP_GRACE_SECONDS`. So each
module that copies the grace at import gets the short value. After its imports, it arms a
`faulthandler` watchdog: a handler that hangs ends the interpreter with exit 1 and the stack of
each thread on standard error. So the test waits for the exit with no timeout of its own
(docs/TESTING.md, "Waiting for another thread").

The child is the hung child of `tests.support.hung_children`. It and its grandchild in a session of
its own ignore SIGTERM, and the child records each SIGTERM in a log. The child reads one line of
its standard input before it writes its `TMPDIR` and its pids, and the interpreter gives it that
line. The runner writes the input only after it records the child, so a test that sees the pids
sees a recorded child.

`STOP_PROGRAM` runs the child on the main thread under `install_sigterm_export()`. The test sends
the SIGTERM. `TRAP_PROGRAM` runs the child on a worker thread. When the test writes a line to its
standard input, it puts a `dict` subclass in place of one registry of the seam. The first `pop` of
the main thread removes the entry, then sends SIGTERM, so the handler runs inside a write of the
registry. The handler is `SigtermExport` (`export`) or the handler of `sigterm_raises` (`kill`).
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from devops_cli.config.constants import CONST_CHILD_TMPDIR_PREFIX
from tests.support.hung_children import (
    ESCAPED_GRANDCHILD,
    HungChildWatch,
    hung_with_grandchild,
    records_stop_signals,
    watching,
)
from tests.support.paths import REPO_ROOT
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until, wait_while_running

STOP_GRACE_SECONDS: Final[float] = 2.0
"""The stop grace of each fresh interpreter. The race of #9816 shows at every grace."""

HANG_SECONDS: Final[float] = STOP_GRACE_SECONDS + THREAD_HANDOFF_BOUND_SECONDS
"""When the watchdog of a fresh interpreter ends it with exit 1 and the stack of each thread."""

STOP_PROGRAM: Final[str] = """
import faulthandler
import sys

from devops_cli.config import defaults

defaults.DEFAULT_CHILD_STOP_GRACE_SECONDS = float(sys.argv[1])

from devops_cli.core.process import run_subprocess
from devops_cli.telemetry.sigterm_export import install_sigterm_export

install_sigterm_export()
faulthandler.dump_traceback_later(float(sys.argv[2]), exit=True)
run_subprocess(sys.argv[3:], input="go\\n", private_tmpdir=True, timeout=700)
"""
"""argv: the grace, the watchdog seconds, then the argv of the child."""

TRAP_PROGRAM: Final[str] = """
import contextlib
import faulthandler
import signal
import sys
import threading

from devops_cli.config import defaults

defaults.DEFAULT_CHILD_STOP_GRACE_SECONDS = float(sys.argv[1])

from devops_cli.core import process
from devops_cli.roadmap.attempt_kill import AttemptKilled, sigterm_raises
from devops_cli.telemetry.sigterm_export import install_sigterm_export

hang, handler, registry, *child = sys.argv[2:]
faulthandler.dump_traceback_later(float(hang), exit=True)


class SignalOnFirstPop(dict):
    armed = True

    def pop(self, *args):
        value = super().pop(*args)
        if SignalOnFirstPop.armed and threading.current_thread() is threading.main_thread():
            SignalOnFirstPop.armed = False
            signal.raise_signal(signal.SIGTERM)
        return value


if handler == "export":
    install_sigterm_export()
threading.Thread(
    target=process.run_subprocess,
    args=(child,),
    kwargs={"input": "go\\n", "private_tmpdir": True, "timeout": 700},
    daemon=True,
).start()
sys.stdin.readline()
setattr(process, registry, SignalOnFirstPop(getattr(process, registry)))
try:
    with sigterm_raises() if handler == "kill" else contextlib.nullcontext():
        process.run_subprocess(["sh", "-c", ":"], private_tmpdir=True)
except AttemptKilled as killed:
    sys.exit(killed.exit_status)
"""
"""argv: the grace, the watchdog seconds, `export` or `kill`, the name of the registry, then the
argv of the child."""


@dataclass(frozen=True)
class StopOutcome:
    """What a fresh interpreter left: its exit code, whether its child and grandchild ended, the
    signals that the child recorded, whether the private folder of the child stays, and the names
    of the private folders in the temporary folder of the test."""

    returncode: int
    children_stopped: bool
    signals: list[str]
    child_tmpdir_left: bool
    tmpdirs_left: list[str]


@dataclass
class FreshInterpreter:
    """A fresh interpreter that runs a program with the hung child, and the watch of that child."""

    process: subprocess.Popen[str]
    watch: HungChildWatch
    log: Path
    where: Path
    tmp_path: Path

    def child_started(self) -> bool:
        """Whether the child wrote its pids while the interpreter ran."""
        return wait_while_running(self.watch.started, self.process)

    def sigterm_recorded(self) -> bool:
        """Whether the child recorded a SIGTERM while the interpreter ran."""
        return wait_while_running(lambda: "term" in self.signals(), self.process)

    def signals(self) -> list[str]:
        """The signals that the child recorded."""
        return self.log.read_text(encoding="utf-8").split() if self.log.exists() else []

    def outcome(self, line: str | None = None) -> tuple[StopOutcome, str]:
        """Give the interpreter `line` on its standard input, wait for its exit with no timeout of
        its own, and read what it left, with its standard error."""
        _stdout, stderr = self.process.communicate(line)
        child_tmpdir = self.where.read_text(encoding="utf-8").strip() if self.where.exists() else ""
        outcome = StopOutcome(
            returncode=self.process.returncode,
            children_stopped=wait_until(self.watch.stopped),
            signals=self.signals(),
            child_tmpdir_left=bool(child_tmpdir) and Path(child_tmpdir).exists(),
            tmpdirs_left=sorted(
                entry.name
                for entry in self.tmp_path.iterdir()
                if entry.name.startswith(CONST_CHILD_TMPDIR_PREFIX)
            ),
        )
        return outcome, stderr


@contextlib.contextmanager
def fresh_interpreter(tmp_path: Path, program: str, *args: str) -> Iterator[FreshInterpreter]:
    """Start `program` in a fresh interpreter with the grace, the watchdog seconds, `args` and the
    argv of the hung child. The interpreter and the child are killed on the way out."""
    log = tmp_path / "signals.log"
    where = tmp_path / "tmpdir.txt"
    script = f'read -r _; printf "%s\\n" "$TMPDIR" > "{where}"; ' + records_stop_signals(
        log, ESCAPED_GRANDCHILD
    )
    with watching(tmp_path / "pids", escapes=True) as watch:
        argv = [
            sys.executable,
            "-c",
            program,
            str(STOP_GRACE_SECONDS),
            str(HANG_SECONDS),
            *args,
            *hung_with_grandchild(watch.pid_file, script),
        ]
        with subprocess.Popen(
            argv,
            cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        ) as process:
            try:
                yield FreshInterpreter(process, watch, log, where, tmp_path)
            finally:
                # After the exit of the interpreter, the kill does nothing.
                process.kill()


def trapped_stop(tmp_path: Path, handler: str, registry: str) -> tuple[StopOutcome, str]:
    """Run `TRAP_PROGRAM` with `handler` and `registry` until it exits, and read what it left."""
    with fresh_interpreter(tmp_path, TRAP_PROGRAM, handler, registry) as interpreter:
        interpreter.child_started()
        return interpreter.outcome("go\n")
