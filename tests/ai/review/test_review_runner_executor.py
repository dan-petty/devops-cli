"""A review starts its scanners with the direct executor only in the scan Job (ADR 0076, #8730).

The scan Job pod's `RuntimeDefault` seccomp profile refuses the `unshare` that bubblewrap needs, so
a review in the scan Job runs its tools directly, and the pod is the isolation boundary. Only the
scan Job template sets `roadmap.review.in_scan_job` (`DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB`), and
the admission policy refuses that variable on every other pod. A review in a runner pod starts no
scanner and lists each scanner as not run. Everywhere else a review keeps the bubblewrap sandbox.
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.review.flags import resolve_stage_flags
from devops_cli.ai.review.runner import ReviewClients, execute_review_workflow
from devops_cli.ai.review_schema import ReviewResult
from devops_cli.config.constants import CONST_CANARY_WORKDIR_PREFIX
from devops_cli.exceptions.ai import ReviewScannerMissingError
from devops_cli.security.tool_executor import (
    DirectToolExecutor,
    SandboxToolExecutor,
    review_tool_executor,
)
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.paths import FIXTURES

_ANALYZERS = ("bandit", "gitleaks", "semgrep")
# The report of a scan, with no group analysis, so no model reads the admitted findings.
_NO_GROUP_ANALYSIS = resolve_stage_flags(no_group_analysis=True)


def _recorded_canary_outputs() -> dict[str, str]:
    """The output that the pinned tool printed for its canary, by the tool's name."""
    recorded = FIXTURES / "review_canary" / "recorded_outputs.json"
    entries = json.loads(recorded.read_text(encoding="utf-8"))
    return {
        tool: output if isinstance(output := entry.get("output"), str) else json.dumps(output)
        for tool, entry in entries.items()
    }


_CANARY_OUTPUTS = _recorded_canary_outputs()


@pytest.fixture
def bwrap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in for bubblewrap first on PATH. Nothing starts it: `process_fake` answers it."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stand_in = bin_dir / "bwrap"
    stand_in.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
    stand_in.chmod(0o755)
    monkeypatch.setenv("PATH", os.pathsep.join([str(bin_dir), os.environ.get("PATH", "")]))
    return stand_in


@pytest.fixture
def gitleaks_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    """PATH holds no Gitleaks: the runner image lacks the scanner, so the review cannot run it."""
    installed = shutil.which

    def which(command: str, *args: Any, **kwargs: Any) -> str | None:
        if Path(command).name == "gitleaks":
            return None
        return installed(command, *args, **kwargs)

    monkeypatch.setattr(shutil, "which", which)


@pytest.fixture
def review_tree(tmp_path: Path) -> Path:
    """A tree outside any checkout, with one Python file to review."""
    root = (tmp_path / "tree").resolve()
    root.mkdir()
    (root / "app.py").write_text('print("hello")\n', encoding="utf-8")
    return root


def _bandit_report(tree: Path) -> str:
    """Bandit's JSON report with one HIGH finding on line 1 of `tree`'s Python file."""
    return json.dumps(
        {
            "results": [
                {
                    "filename": str(tree / "app.py"),
                    "line_number": 1,
                    "test_id": "B602",
                    "test_name": "subprocess_popen_with_shell_equals_true",
                    "issue_text": "subprocess shell=True",
                    "issue_severity": "HIGH",
                    "issue_confidence": "HIGH",
                }
            ],
            "errors": [],
        }
    )


def _gitleaks_report(tree: Path) -> str:
    """Gitleaks' JSON report with one leaked secret in `tree`'s Python file."""
    return json.dumps(
        [
            {
                "RuleID": "github-pat",
                "Description": "GitHub Personal Access Token",
                "File": str(tree / "app.py"),
                "StartLine": 1,
                "EndLine": 1,
                "Match": "REDACTED",
                "Secret": "REDACTED",
            }
        ]
    )


def _semgrep_report(tree: Path) -> str:
    """Semgrep's JSON report with one result in `tree`'s Python file."""
    return json.dumps(
        {
            "version": "1.179.0",
            "results": [
                {
                    "check_id": "example.lang.security.first.first",
                    "path": str(tree / "app.py"),
                    "start": {"line": 1, "col": 1},
                    "end": {"line": 1, "col": 6},
                    "extra": {"message": "first", "severity": "ERROR"},
                }
            ],
            "errors": [],
            "paths": {"scanned": []},
        }
    )


def _scan_answer(tool: str, stdout: str) -> Callable[[ProcessCall], ProcessAnswer]:
    """The answer of `tool`: its canary output in the canary's working directory, else `stdout`."""

    def answer(call: ProcessCall) -> ProcessAnswer:
        if call.cwd is not None and call.cwd.name.startswith(CONST_CANARY_WORKDIR_PREFIX):
            return ProcessAnswer(stdout=_CANARY_OUTPUTS[tool])
        return ProcessAnswer(stdout=stdout)

    return answer


def _answer_analyzers(process_fake: ProcessFake, tree: Path) -> None:
    """Answer Bandit, Gitleaks and Semgrep with a report that holds a finding each."""
    for tool, stdout in (
        ("bandit", _bandit_report(tree)),
        ("gitleaks", _gitleaks_report(tree)),
        ("semgrep", _semgrep_report(tree)),
    ):
        process_fake.answer(
            lambda call, name=tool: Path(call.argv[0]).name == name,
            _scan_answer(tool, stdout),
        )


def _tool_commands(process_fake: ProcessFake) -> list[tuple[str, ...]]:
    """Each command that the fake answered, less the commands of git."""
    return [call.argv for call in process_fake.calls if Path(call.argv[0]).name != "git"]


def _confined_program(argv: tuple[str, ...]) -> str:
    """The file name of the program that a sandbox command starts. The options of bubblewrap end
    with `--`, and the options of `prlimit` end with the next `--`."""
    under_prlimit = argv[argv.index("--") + 1 :]
    return Path(under_prlimit[under_prlimit.index("--") + 1]).name


def _review(
    tree: Path, *, in_scan_job: bool = False, in_runner: bool = False
) -> list[ReviewResult | str]:
    """A review of `tree`'s Python file, as the command runs it with the executor flags."""
    return execute_review_workflow(
        [f"### File: app.py\n{(tree / 'app.py').read_text(encoding='utf-8')}"],
        "Path review",
        False,
        ReviewClients(),
        target_type="path",
        target_ref=str(tree),
        target_dir=tree,
        stage_flags=_NO_GROUP_ANALYSIS,
        in_runner=in_runner,
        in_scan_job=in_scan_job,
    )


def test_review_tool_executor_selects_direct_only_in_scan_job() -> None:
    """Only `in_scan_job=True` returns `DirectToolExecutor`; a runner pod never gets it."""
    scan_exec = review_tool_executor(in_scan_job=True, in_runner=False)
    runner_exec = review_tool_executor(in_scan_job=False, in_runner=True)
    host_exec = review_tool_executor(in_scan_job=False, in_runner=False)

    assert isinstance(scan_exec, DirectToolExecutor)
    assert not isinstance(runner_exec, DirectToolExecutor)
    assert isinstance(host_exec, SandboxToolExecutor)


def test_a_review_in_the_scan_job_starts_its_scanners_with_the_direct_executor(
    review_tree: Path, process_fake: ProcessFake
) -> None:
    """The review gets `in_scan_job=True`, so each scanner starts directly via `DirectToolExecutor`:
    no command starts bubblewrap, and the report holds the finding of each scanner."""
    _answer_analyzers(process_fake, review_tree)

    results = _review(review_tree, in_scan_job=True)

    commands = _tool_commands(process_fake)
    findings = [finding for result in results for finding in getattr(result, "findings", [])]
    assert (
        {Path(argv[0]).name for argv in commands} & set(_ANALYZERS),
        "bwrap" in {Path(argv[0]).name for argv in commands},
        {finding.producer for finding in findings} & set(_ANALYZERS),
    ) == (set(_ANALYZERS), False, set(_ANALYZERS))


def test_a_review_in_the_runner_pod_starts_no_scanner_and_lists_each_as_not_run(
    review_tree: Path, bwrap: Path, process_fake: ProcessFake, capsys: pytest.CaptureFixture[str]
) -> None:
    """A runner pod never gets `DirectToolExecutor`, starts no scanner, and lists each scanner as
    not run (ADR 0076, #8730)."""
    _answer_analyzers(process_fake, review_tree)

    results = _review(review_tree, in_runner=True, in_scan_job=False)

    commands = _tool_commands(process_fake)
    printed = " ".join(capsys.readouterr().out.split())
    findings = [finding for result in results for finding in getattr(result, "findings", [])]
    assert commands == []
    assert findings == []
    assert "scan Job" in printed or "not run" in printed.lower()


def test_a_review_outside_the_scan_and_runner_pods_keeps_the_sandbox(
    review_tree: Path, bwrap: Path, process_fake: ProcessFake
) -> None:
    """The default keeps the sandbox: each scanner runs inside bubblewrap, as it does on a
    workstation and in the Service pod (#2096, decision 1 of #772)."""
    _answer_analyzers(process_fake, review_tree)

    _review(review_tree, in_scan_job=False, in_runner=False)

    commands = _tool_commands(process_fake)
    assert (
        {argv[0] for argv in commands},
        {"bandit", "gitleaks", "semgrep"} <= {_confined_program(argv) for argv in commands},
    ) == ({str(bwrap)}, True)


def test_a_review_in_the_scan_job_that_lacks_a_scanner_lists_it_as_not_run_and_exits_nonzero(
    review_tree: Path,
    process_fake: ProcessFake,
    gitleaks_absent: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The runner image is the contract: a scanner that the scan Job lacks is listed as not
    installed, the findings of the scanners that ran stay in the report, and the review exits
    nonzero (ADR 0076, #8730)."""
    _answer_analyzers(process_fake, review_tree)

    with pytest.raises(ReviewScannerMissingError) as raised:
        _review(review_tree, in_scan_job=True)

    printed = " ".join(capsys.readouterr().out.split())
    assert (
        raised.value.error_code,
        raised.value.exit_code,
        "Gitleaks" in str(raised.value),
        "Not installed, so not run: Gitleaks" in printed,
        "B602" in printed,
        "example.lang.security.first.first" in printed,
    ) == ("REVIEW_SCANNER_MISSING", 1, True, True, True, True)
