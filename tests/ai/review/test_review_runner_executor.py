"""A review starts its scanners in the bubblewrap sandbox, or not at all (ADR 0081, #11298).

A workstation and the Service pod start each scanner in the sandbox. The `RuntimeDefault` seccomp
profile of a runner pod refuses the `unshare` that bubblewrap needs, so a review there starts no
scanner and lists each one as not run. No setting and no parameter gives a review the executor that
starts a tool with no sandbox.
"""

from __future__ import annotations

import inspect
import json
import os
from collections.abc import Callable
from pathlib import Path

import pytest

from devops_cli.ai.review.flags import resolve_stage_flags
from devops_cli.ai.review.runner import ReviewClients, execute_review_workflow
from devops_cli.ai.review_schema import ReviewResult
from devops_cli.config.constants import CONST_CANARY_WORKDIR_PREFIX
from devops_cli.config.settings import RoadmapReviewConfig
from devops_cli.security.tool_executor import (
    RunnerPodRefusedToolExecutor,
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


def _review(tree: Path, *, in_runner: bool = False) -> list[ReviewResult | str]:
    """A review of `tree`'s Python file, as the command runs it with the executor flag."""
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
    )


def test_review_tool_executor_selects_the_sandbox_or_the_refusal() -> None:
    """The runner pod is the only input of the choice, so no input gives a review the executor
    that starts a tool with no sandbox."""
    assert list(inspect.signature(review_tool_executor).parameters) == ["in_runner"]
    assert isinstance(review_tool_executor(in_runner=True), RunnerPodRefusedToolExecutor)
    assert isinstance(review_tool_executor(in_runner=False), SandboxToolExecutor)
    assert [name for name in RoadmapReviewConfig.model_fields if "scan" in name] == []


def test_a_review_in_the_runner_pod_starts_no_scanner_and_lists_each_as_not_run(
    review_tree: Path, bwrap: Path, process_fake: ProcessFake, capsys: pytest.CaptureFixture[str]
) -> None:
    """A review in a runner pod starts no command, reports no finding, and says that the scanners
    did not run and where they do run. It does not call its result clean."""
    _answer_analyzers(process_fake, review_tree)

    results = _review(review_tree, in_runner=True)

    commands = _tool_commands(process_fake)
    printed = " ".join(capsys.readouterr().out.split())
    findings = [finding for result in results for finding in getattr(result, "findings", [])]
    assert commands == []
    assert findings == []
    assert "Review scanners do not run in a runner pod" in printed
    assert "ADR 0081" in printed
    assert "No reportable findings across reviewed files. No static analyzer ran." in printed
    assert "clean" not in printed.lower()


def test_a_review_outside_the_runner_pod_keeps_the_sandbox(
    review_tree: Path, bwrap: Path, process_fake: ProcessFake
) -> None:
    """The default keeps the sandbox: each scanner runs inside bubblewrap, as it does on a
    workstation and in the Service pod (#2096, decision 1 of #772)."""
    _answer_analyzers(process_fake, review_tree)

    _review(review_tree)

    commands = _tool_commands(process_fake)
    assert {argv[0] for argv in commands} == {str(bwrap)}
    assert set(_ANALYZERS) <= {_confined_program(argv) for argv in commands}
