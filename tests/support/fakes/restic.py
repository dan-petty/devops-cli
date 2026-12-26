"""restic at the process edge, faked over a record of the real program (#11581, ADR 0056).

`ResticFake` holds one repository in memory. The exit code and the error text of each command come
from `tests/fixtures/restic/runs.json`, which the test `test_the_record_is_what_restic_answers` of
`tests/commands/test_devcontainer_backup_state.py` compares with restic. To record again, for
example after a change of the arguments, delete the file and run that test with restic on PATH:
`uv run pytest -n 0 -m record tests/commands/test_devcontainer_backup_state.py`. A command with
other arguments than the recorded ones fails the test.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest

from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

RECORD = Path(str(files("tests").joinpath("fixtures", "restic", "runs.json")))


def placeholders(argv: Sequence[str]) -> list[str]:
    """The arguments of a restic run, with a placeholder for the interpreter and the workspace."""
    words = ["{python}" if word == sys.executable else word for word in argv]
    if "--workspace" in words:
        words[words.index("--workspace") + 1] = "{workspace}"
    return words


class ResticFake:
    """A restic repository in memory. `export` runs the command that restic reads the archive from,
    and `stop` is an error that ends the next runs, such as the timeout of a store that does not
    answer."""

    def __init__(self, export: Callable[[Sequence[str]], bytes]) -> None:
        self.stop: BaseException | None = None
        self.snapshots: list[bytes] = []
        self.calls: list[ProcessCall] = []
        self._export = export
        self._password: str | None = None
        self._runs: dict[str, Any] = json.loads(RECORD.read_text(encoding="utf-8"))

    def run(self, call: ProcessCall) -> subprocess.CompletedProcess[Any]:
        self.calls.append(call)
        if self.stop is not None:
            raise self.stop
        command, password = call.argv[1], (call.env or {})["RESTIC_PASSWORD"]
        if command == "init":
            self._password = password
        fault = (
            " without a repository"
            if self._password is None
            else " with a wrong password"
            if password != self._password
            else ""
        )
        recorded = self._runs[command + fault]
        assert placeholders(call.argv) == recorded["argv"], "record restic again"
        stdout = b""
        if not fault and command == "backup":
            self.snapshots.append(self._export(call.argv[call.argv.index("--") + 1 :]))
        elif not fault and command == "dump":
            stdout = self.snapshots[-1]
        return subprocess.CompletedProcess(
            list(call.argv), recorded["returncode"], stdout, recorded["stderr"].encode()
        )


@pytest.fixture
def restic_fake(process_fake: ProcessFake, cli: Callable[..., Any]) -> ResticFake:
    """Answer each restic command from one repository in memory."""

    def export(argv: Sequence[str]) -> bytes:
        result = cli(*argv[argv.index("devcontainer") :])
        assert result.exit_code == 0, result.stderr
        return bytes(result.stdout_bytes)

    fake = ResticFake(export)
    process_fake.answer("restic", ProcessAnswer(side_effect=fake.run))
    return fake
