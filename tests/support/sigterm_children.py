"""Fresh interpreters whose SIGTERM stop must end a child that ignores SIGTERM (#9816, #9818).

Each program runs in a fresh interpreter with `PYTHONPATH` on the `src` of this tree, so a replay
on the base runs the base source. The stop keeps its real grace. Before the SIGTERM can come, each
program arms a `faulthandler` watchdog: a handler that hangs ends the interpreter with exit 1 and
the stack of each thread on standard error. So the test waits for the exit with no timeout of its
own (docs/TESTING.md, "Waiting for another thread").

The child is the hung child of `tests.support.hung_children`. It and its grandchild in a session of
its own ignore SIGTERM, and the child records each SIGTERM in a log. The child reads one line of
its standard input before it writes its `TMPDIR` and its pids, and the interpreter gives it that
line. The runner writes the input only after it records the child, so a test that sees the pids
sees a recorded child.

`STOP_PROGRAM` runs the child on the main thread under `install_sigterm_export()`. The test sends
the SIGTERM. `REMOVAL_PROGRAM` runs the child on a worker thread. When the test writes a line to
its standard input, the main thread runs a second child with `private_tmpdir`. That child moves a
tree of `REMOVAL_LINKS` hard links into its private folder and then writes to a FIFO. A thread of
the interpreter reads the FIFO, waits a random time below `REMOVAL_SIGTERM_SECONDS` and sends
SIGTERM. The test does not choose the point of the main thread that the signal interrupts. Most
signals come while the runner removes the tree, and some while the call ends before the removal.
The handler is `SigtermExport` (`export`) or the handler of `sigterm_raises` (`kill`).

`START_PROGRAM` sends itself the SIGTERM while its main thread starts the child, once the child
wrote its pids: after the exec and before the start returns (`exec`), or before the runner records
the child (`record`). So this child reads no line of its standard input. The handler is one of the
two above. The other programs use only the public interface of devops-cli.
"""

from __future__ import annotations

import contextlib
import os
import random
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from devops_cli.config.constants import CONST_CHILD_TMPDIR_PREFIX
from devops_cli.config.defaults import DEFAULT_CHILD_STOP_GRACE_SECONDS
from tests.support.hung_children import (
    ESCAPED_GRANDCHILD,
    HungChildWatch,
    hung_with_grandchild,
    records_stop_signals,
    watching,
)
from tests.support.paths import REPO_ROOT
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until, wait_while_running

HANG_SECONDS: Final[float] = DEFAULT_CHILD_STOP_GRACE_SECONDS + THREAD_HANDOFF_BOUND_SECONDS
"""When the watchdog of a fresh interpreter ends it with exit 1 and the stack of each thread."""

STOP_PROGRAM: Final[str] = """
import faulthandler
import signal
import sys

from devops_cli.core.process import run_subprocess
from devops_cli.telemetry.sigterm_export import install_sigterm_export

# A parent can start the interpreter with SIGINT ignored. A devops in a terminal raises
# KeyboardInterrupt at SIGINT.
signal.signal(signal.SIGINT, signal.default_int_handler)
install_sigterm_export()
faulthandler.dump_traceback_later(float(sys.argv[1]), exit=True)
run_subprocess(sys.argv[2:], input="go\\n", private_tmpdir=True, timeout=700)
"""
"""argv: the watchdog seconds, then the argv of the child."""

REMOVAL_LINKS: Final[int] = 60_000
"""The hard links of the tree that the main thread removes. ext4 allows 65,000 links to one file.
On a 16-CPU host with a load of 28, the runner removed this tree in 0.5 s to 0.9 s."""

REMOVAL_SIGTERM_SECONDS: Final[float] = 0.3
"""The upper end of the random time from the move of the tree to the SIGTERM. It is shorter than
the removal of the tree, so the signal comes before the removal ends."""

REMOVAL_PROGRAM: Final[str] = """
import contextlib
import faulthandler
import os
import signal
import sys
import threading

from devops_cli.core.process import run_subprocess
from devops_cli.roadmap.attempt_kill import AttemptKilled, sigterm_raises
from devops_cli.telemetry.sigterm_export import install_sigterm_export

MOVE = (
    "import os, sys; "
    "os.rename(sys.argv[1], os.path.join(os.environ['TMPDIR'], 'tree')); "
    "os.write(os.open(sys.argv[2], os.O_RDWR), b'moved'); "
    "os._exit(0)"
)

hang, handler, tree, moved, delay, *child = sys.argv[1:]
if handler == "export":
    install_sigterm_export()
threading.Thread(
    target=run_subprocess,
    args=(child,),
    kwargs={"input": "go\\n", "private_tmpdir": True, "timeout": 700},
    daemon=True,
).start()
# A first call on the main thread does the work that only the first end of a call does. So the
# call of the race ends soon after its child moved the tree.
run_subprocess(["sh", "-c", ":"], private_tmpdir=True)
# The interpreter keeps the FIFO open for reading and writing, so neither side waits for the other.
fifo = os.open(moved, os.O_RDWR)
sys.stdin.readline()
faulthandler.dump_traceback_later(float(hang), exit=True)


def send_sigterm():
    os.read(fifo, 5)
    threading.Event().wait(float(delay))
    os.kill(os.getpid(), signal.SIGTERM)


threading.Thread(target=send_sigterm, daemon=True).start()
try:
    with sigterm_raises() if handler == "kill" else contextlib.nullcontext():
        run_subprocess([sys.executable, "-c", MOVE, tree, moved], private_tmpdir=True)
        threading.Event().wait()
except AttemptKilled as killed:
    sys.exit(killed.exit_status)
"""
"""argv: the watchdog seconds, `export` or `kill`, the tree, the FIFO and the seconds from the
move of the tree to the SIGTERM, then the argv of the child."""

START_PROGRAM: Final[str] = """
import contextlib
import faulthandler
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

from devops_cli.core import process
from devops_cli.roadmap.attempt_kill import AttemptKilled, sigterm_raises
from devops_cli.telemetry.sigterm_export import install_sigterm_export

hang, handler, point, *child = sys.argv[1:]
pids = Path(child[-1])
start, record = subprocess.Popen._execute_child, process._record_child


def send_sigterm():
    while not (pids.exists() and pids.read_text().endswith("\\n")):
        threading.Event().wait(0.01)
    os.kill(os.getpid(), signal.SIGTERM)


def late_exec(*args, **kwargs):
    start(*args, **kwargs)
    send_sigterm()


def late_record(started):
    send_sigterm()
    record(started)


if handler == "export":
    install_sigterm_export()
if point == "exec":
    subprocess.Popen._execute_child = late_exec
else:
    process._record_child = late_record
faulthandler.dump_traceback_later(float(hang), exit=True)
try:
    with sigterm_raises() if handler == "kill" else contextlib.nullcontext():
        process.run_subprocess(child, timeout=700)
except AttemptKilled as killed:
    sys.exit(killed.exit_status)
"""
"""argv: the watchdog seconds, `export` or `kill`, `exec` or `record`, then the argv of the child,
which ends with its pid file. The child has no private folder: the removal of such a folder stops
each process that uses it, so it would hide a child that the handler does not find."""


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

    def child_runs(self) -> bool:
        """Whether the hung child still runs. The stop sends it SIGKILL only at the end of the
        stop."""
        return not self.watch.leader_stopped()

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
def fresh_interpreter(
    tmp_path: Path, program: str, *args: str, reads_line: bool = True
) -> Iterator[FreshInterpreter]:
    """Start `program` in a fresh interpreter with the watchdog seconds, `args` and the argv of the
    hung child, which first reads a line of its standard input (`reads_line`). The interpreter and
    the child are killed on the way out."""
    log = tmp_path / "signals.log"
    where = tmp_path / "tmpdir.txt"
    script = f'printf "%s\\n" "$TMPDIR" > "{where}"; ' + records_stop_signals(
        log, ESCAPED_GRANDCHILD
    )
    if reads_line:
        script = f"read -r _; {script}"
    with watching(tmp_path / "pids", escapes=True) as watch:
        argv = [
            sys.executable,
            "-c",
            program,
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


def _link_tree(tree: Path, source: Path) -> None:
    """Make `tree` with `REMOVAL_LINKS` hard links to `source`. A hard link is the entry that is the
    fastest to make, and its removal takes about as long as its link."""
    tree.mkdir()
    source.touch()
    folder = os.open(tree, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for name in range(REMOVAL_LINKS):
            os.link(source, str(name), dst_dir_fd=folder)
    finally:
        os.close(folder)


def stop_during_removal(tmp_path: Path, handler: str) -> tuple[StopOutcome, str]:
    """Run `REMOVAL_PROGRAM` with `handler` until it exits, and read what it left, with the delay
    of the SIGTERM and the standard error of the interpreter. The test links the tree while the
    interpreter starts."""
    tree = tmp_path / "tree"
    moved = tmp_path / "moved"
    os.mkfifo(moved)
    delay = random.uniform(0.0, REMOVAL_SIGTERM_SECONDS)
    with fresh_interpreter(
        tmp_path, REMOVAL_PROGRAM, handler, str(tree), str(moved), str(delay)
    ) as interpreter:
        _link_tree(tree, tmp_path / "linked")
        interpreter.child_started()
        outcome, stderr = interpreter.outcome("go\n")
    return outcome, f"SIGTERM {delay:.3f} s after the move of the tree\n{stderr}"
