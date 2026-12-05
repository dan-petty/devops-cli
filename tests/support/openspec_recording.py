"""The real OpenSpec's answers, recorded over the scenarios, which `OpenSpecFake` replays (#1844).

`record_scenarios` builds each scenario of `tests/support/openspec_scenarios.py` in a scratch
directory and runs `devops openspec archive` over it with the real tool for the change the
scenario names; a scenario that names none only makes the isolated configuration. It keeps every `openspec` run: its arguments, exit code, standard output and
standard error. A run's text names the directory it ran in, which differs on every recording, so
the record holds `{cwd}` in its place. A scenario's runs that equal the `empty` scenario's, such as
`config set`, are kept once, in `empty`, and the fake falls back to them.

Record again when a command the archive runs changes, with the pinned `openspec` on
PATH (`npm ci --ignore-scripts`, then put `node_modules/.bin` first on PATH). Record
inside pytest, so that the isolation of the suite applies: a helper of `tests/support/` runs only
through pytest. Add a scratch test marked `live("openspec")` that calls `record_scenarios()`, run
it with `uv run pytest <file> -m live`, and delete it.

No test compares the version of the record with the pin, so a bump of the pin in
`package-lock.json` needs no new record unless a command of the archive answers
otherwise. The fake answers the two runs of `devops openspec regenerate` itself: `--version`, from
the pin, and `update --force`.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any
from unittest.mock import patch

from tests.support.fakes.process import popen_answering
from tests.support.openspec_scenarios import SCENARIOS, OpenSpecScenario, build_scenario

# The scenario every other scenario falls back to for a run it does not hold itself.
BASE_SCENARIO = "empty"
_CWD = "{cwd}"
_RECORD = files("tests").joinpath("fixtures", "openspec_runs", "recorded_runs.json")


@dataclass(frozen=True)
class RecordedRun:
    """One `openspec` run: what it was given after the program name, and what it answered."""

    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


def load_recorded_runs() -> tuple[str, dict[str, dict[tuple[str, ...], RecordedRun]]]:
    """The version of the tool that was recorded, and each scenario's runs by their arguments."""
    record: dict[str, Any] = json.loads(_RECORD.read_text(encoding="utf-8"))
    scenarios = {
        name: {
            tuple(run["argv"]): RecordedRun(
                tuple(run["argv"]), run["returncode"], run["stdout"], run["stderr"]
            )
            for run in runs
        }
        for name, runs in record["scenarios"].items()
    }
    return record["version"], scenarios


def _with_placeholder(text: str, cwd: Path) -> str:
    """`text`, with the directory the run ran in written as the placeholder."""
    return text.replace(str(cwd), _CWD)


def _run_archive(tree: Path, change: str) -> None:
    """Run `devops openspec archive` for `change` over `tree`. The tool refusing the archive, or
    the validation failing after it, is what a scenario records, so it ends the run."""
    from devops_cli.exceptions import ToolExecutionError
    from devops_cli.openspec.archive import archive_change
    from devops_cli.openspec.tool import isolated_openspec

    try:
        with isolated_openspec() as tool:
            archive_change(tool, tree, change)
    except ToolExecutionError:
        return


def run_scenario(scenario: OpenSpecScenario, tree: Path) -> None:
    """Start the commands the record holds over `tree`: `devops openspec archive` for the change
    the scenario names, else only the isolated configuration."""
    from devops_cli.openspec.tool import isolated_openspec

    if scenario.archives is None:
        with isolated_openspec():
            return
    _run_archive(tree, scenario.archives)


def _record_runs(scenario: OpenSpecScenario, tree: Path) -> list[dict[str, Any]]:
    """Every `openspec` run the scenario starts over `tree`, as the record holds it. The real
    `subprocess.Popen` starts each child, and `popen_answering` gives the result of each to the
    record."""
    runs: list[dict[str, Any]] = []

    def record(completed: subprocess.CompletedProcess[Any], call: dict[str, Any]) -> None:
        args = completed.args
        if Path(args[0]).name == "openspec":
            cwd = Path(call["cwd"])
            runs.append(
                {
                    "argv": list(args[1:]),
                    "returncode": completed.returncode,
                    "stdout": _with_placeholder(completed.stdout, cwd),
                    "stderr": _with_placeholder(completed.stderr, cwd),
                }
            )

    with patch.object(subprocess, "Popen", popen_answering(ran=record)):
        run_scenario(scenario, tree)
    return runs


def record_scenarios(destination: Path | None = None) -> None:
    """Run every scenario with the real `openspec` on PATH and write the record to `destination`,
    by default the committed one."""
    version = subprocess.run(
        ["openspec", "--version"], capture_output=True, text=True, check=True
    ).stdout.strip()
    checkout = Path(str(files("tests"))).parent
    recorded: dict[str, list[dict[str, Any]]] = {}
    for name, scenario in SCENARIOS.items():
        with tempfile.TemporaryDirectory(prefix="openspec-scenario-") as scratch:
            tree = Path(scratch) / "tree"
            tree.mkdir()
            build_scenario(name, tree, checkout)
            recorded[name] = _record_runs(scenario, tree)
    base = {tuple(run["argv"]): run for run in recorded[BASE_SCENARIO]}
    scenarios = {
        name: [run for run in runs if name == BASE_SCENARIO or base.get(tuple(run["argv"])) != run]
        for name, runs in recorded.items()
    }
    target = destination or Path(str(_RECORD))
    target.write_text(
        json.dumps({"version": version, "scenarios": scenarios}, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
    )
