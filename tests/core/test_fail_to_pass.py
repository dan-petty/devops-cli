"""Unit tests for `devops test fail-to-pass` replay and defect PR gating (#844)."""

from __future__ import annotations

import shlex
import shutil
import subprocess
import sys
import tarfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.test_cmd import app
from devops_cli.config.defaults import DEFAULT_SUBPROCESS_TIMEOUT_SECONDS
from devops_cli.core import fail_to_pass
from devops_cli.core.fail_to_pass import TestCaseOutcome as CaseOutcome
from devops_cli.core.fail_to_pass import (
    format_fail_to_pass_report,
    materialise_base_with_head_tests,
    parse_junit_xml,
    plan_fail_to_pass,
    pytest_replay_argv,
    run_fail_to_pass,
)
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import GitOperationError
from tests.support.fakes.git import GitFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

if TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

runner = CliRunner()

JUNIT_ONE_FAILURE = """\
<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" errors="0" failures="1" skipped="0" tests="2">
    <testcase classname="tests.test_sample" name="test_regression_fails" time="0.001">
      <failure message="AssertionError: expected 2">AssertionError</failure>
    </testcase>
    <testcase classname="tests.test_sample" name="test_existing_passes" time="0.001" />
  </testsuite>
</testsuites>
"""

JUNIT_ALL_PASS = """\
<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" errors="0" failures="0" skipped="0" tests="1">
    <testcase classname="tests.test_sample" name="test_unchanged_passes" time="0.001" />
  </testsuite>
</testsuites>
"""

JUNIT_COLLECTION_ERROR = """\
<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" errors="1" failures="0" skipped="0" tests="1">
    <testcase classname="" name="tests.test_sample" time="0.000">
      <error message="collection failure">ModuleNotFoundError: No module named 'missing'</error>
    </testcase>
  </testsuite>
</testsuites>
"""

JUNIT_ONE_FAILURE_ONE_ERROR = """\
<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" errors="1" failures="1" skipped="0" tests="2">
    <testcase classname="tests.test_mod" name="test_value" time="0.001">
      <failure message="AssertionError: assert 1 == 2">AssertionError</failure>
    </testcase>
    <testcase classname="" name="tests.test_newmod" time="0.000">
      <error message="collection failure">ModuleNotFoundError: No module named 'newmod'</error>
    </testcase>
  </testsuite>
</testsuites>
"""

JUNIT_NO_TESTS = """\
<?xml version="1.0" encoding="utf-8"?>
<testsuites name="pytest tests">
  <testsuite name="pytest" errors="0" failures="0" skipped="0" tests="0" time="0.015" />
</testsuites>
"""

INTERNAL_ERROR_OUTPUT = """\
INTERNALERROR> Traceback (most recent call last):
INTERNALERROR>   File "tests/support/bootstrap.py", line 9, in pytest_configure
INTERNALERROR> ImportError: cannot import name 'defines_fixture_or_hook'
"""

USAGE_ERROR_OUTPUT = """\
ERROR: usage: __main__.py [options] [file_or_dir] [file_or_dir] [...]
__main__.py: error: unrecognized arguments: --bogus
"""

# Rich reads `:x:` and `:b:` as emoji codes unless told not to.
EMOJI_CODE_OUTPUT = "INTERNALERROR> PATH=src:x:tests and a:b:c\n"

# The report pytest writes when an internal error ends a session it had begun to report.
JUNIT_INTERNAL_ERROR = """\
<?xml version="1.0" encoding="utf-8"?>
<testsuites name="pytest tests">
  <testsuite name="pytest" errors="1" failures="0" skipped="0" tests="1" time="0.020">
    <testcase classname="pytest" name="internal" time="0.000">
      <error message="internal error">RuntimeError: boom</error>
    </testcase>
  </testsuite>
</testsuites>
"""

# A report cut short after its first test case, as a write that ran out of space leaves it.
JUNIT_TRUNCATED = JUNIT_ALL_PASS[: JUNIT_ALL_PASS.index("</testsuite>")]

PASSED_OUTCOME = {
    "classname": "tests.test_sample",
    "name": "test_unchanged_passes",
    "status": "passed",
    "message": "",
}
INTERNAL_ERROR_OUTCOME = {
    "classname": "pytest",
    "name": "internal",
    "status": "errored",
    "message": "internal error",
}


@dataclass
class _FailToPassState:
    exit_status: int = 0
    junit_xml: str | None = None
    stdout: str = ""
    stderr: str = ""
    plain_base_junit_xml: str | None = None
    plain_base_exit_status: int = 0
    head_junit_xml: str | None = None
    head_exit_status: int = 0
    changed_test_files: tuple[str, ...] = ("tests/test_mod.py",)
    # The source code that the fix changes: a fix that changes none needs no proof (#6207).
    changed_source_files: tuple[str, ...] = ("src/devops_cli/sample.py",)
    base_files: dict[str, str] = field(default_factory=dict)
    base_tests: dict[str, str] = field(default_factory=dict)
    # The files that a revision other than the merge base holds, such as `--head feature`.
    head_tests: dict[str, str] = field(default_factory=dict)
    # The files that the fix deletes (#6456).
    deleted_files: tuple[str, ...] = ()
    active_worktrees: set[Path] = field(default_factory=set)
    satisfied: bool | None = None
    pytest_timeout: bool = False
    plain_base_timeout: bool = False


@pytest.fixture
def replay_state() -> _FailToPassState:
    return _FailToPassState()


def _handle_worktree_add(replay_state: _FailToPassState, argv: list[str]) -> ProcessAnswer:
    dest = Path(argv[argv.index("add") + 3])
    dest.mkdir(parents=True, exist_ok=True)
    replay_state.active_worktrees.add(dest.resolve())
    for rel, text in {**replay_state.base_files, **replay_state.base_tests}.items():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return ProcessAnswer(returncode=0, stdout="")


def _handle_archive(call: ProcessCall) -> ProcessAnswer:
    for arg in call.argv:
        if arg.startswith("--output="):
            tar_path = Path(arg.removeprefix("--output="))
            tar_path.parent.mkdir(parents=True, exist_ok=True)
            tests_dir = Path(call.cwd or ".") / "tests"
            if tests_dir.is_dir():
                with tarfile.open(tar_path, "w") as tar:
                    tar.add(tests_dir, arcname="tests")
    return ProcessAnswer(returncode=0, stdout="")


def _handle_worktree_remove(replay_state: _FailToPassState, argv: list[str]) -> ProcessAnswer:
    dest = Path(argv[-1])
    replay_state.active_worktrees.discard(dest.resolve())
    shutil.rmtree(dest, ignore_errors=True)
    return ProcessAnswer(returncode=0, stdout="")


def _worktree_answer(replay_state: _FailToPassState, call: ProcessCall) -> ProcessAnswer:
    argv = call.argv
    if "add" in argv:
        return _handle_worktree_add(replay_state, argv)
    if "remove" in argv:
        return _handle_worktree_remove(replay_state, argv)
    if "list" in argv:
        cwd_str = str(call.cwd or "")
        lines = [f"worktree {cwd_str}"] + [
            f"worktree {d}" for d in sorted(replay_state.active_worktrees)
        ]
        return ProcessAnswer(returncode=0, stdout="\n\n".join(lines) + "\n\n")
    return ProcessAnswer(returncode=0, stdout="")


def _pytest_answer(replay_state: _FailToPassState, call: ProcessCall) -> ProcessAnswer:
    cwd_name = Path(call.cwd).name if call.cwd else ""
    if replay_state.pytest_timeout or (
        replay_state.plain_base_timeout and cwd_name == "plain_base"
    ):
        return ProcessAnswer(
            side_effect=subprocess.TimeoutExpired(call.argv, DEFAULT_SUBPROCESS_TIMEOUT_SECONDS)
        )
    if cwd_name == "plain_base":
        xml = (
            replay_state.plain_base_junit_xml
            if replay_state.plain_base_junit_xml is not None
            else replay_state.junit_xml
        )
        status = replay_state.plain_base_exit_status
    elif cwd_name != "tree":
        xml = (
            replay_state.head_junit_xml
            if replay_state.head_junit_xml is not None
            else replay_state.junit_xml
        )
        status = replay_state.head_exit_status
    else:
        xml = replay_state.junit_xml
        status = replay_state.exit_status

    for arg in call.argv:
        if arg.startswith("--junitxml="):
            report_path = Path(arg.removeprefix("--junitxml="))
            report_path.parent.mkdir(parents=True, exist_ok=True)
            if xml is not None:
                report_path.write_text(xml, encoding="utf-8")
    return ProcessAnswer(
        returncode=status,
        stdout=replay_state.stdout,
        stderr=replay_state.stderr,
    )


def _files_at(replay_state: _FailToPassState, revision: str) -> dict[str, str]:
    """The files that `revision` holds: the merge base holds `base_tests`, another revision
    `head_tests`."""
    return replay_state.base_tests if revision == "deadbeef" else replay_state.head_tests


def _ls_tree_answer(replay_state: _FailToPassState, call: ProcessCall) -> ProcessAnswer:
    """The tree entry of a file that the revision holds, or none (exit 128)."""
    revision, path = call.argv[-3], call.argv[-1]
    if path not in _files_at(replay_state, revision):
        return ProcessAnswer(returncode=128, stdout="")
    return ProcessAnswer(returncode=0, stdout=f"100644 blob blob:{revision}:{path}\t{path}\0")


def _cat_file_answer(replay_state: _FailToPassState, call: ProcessCall) -> ProcessAnswer:
    """The text of the file that `_ls_tree_answer` named."""
    revision, _, path = call.argv[-1].removeprefix("blob:").partition(":")
    return ProcessAnswer(returncode=0, stdout=_files_at(replay_state, revision)[path])


@pytest.fixture(autouse=True)
def _setup_fail_to_pass_fake(git_fake: GitFake, replay_state: _FailToPassState) -> None:
    git_fake.answer(
        lambda call: "merge-base" in call.argv, ProcessAnswer(returncode=0, stdout="deadbeef\n")
    )
    git_fake.answer(
        lambda call: "rev-parse" in call.argv, ProcessAnswer(returncode=0, stdout="deadbeef\n")
    )
    git_fake.answer(
        lambda call: "diff" in call.argv,
        lambda _call: ProcessAnswer(
            returncode=0,
            stdout="".join(
                f"M\0{f}\0"
                for f in (*replay_state.changed_source_files, *replay_state.changed_test_files)
            )
            + "".join(f"D\0{f}\0" for f in replay_state.deleted_files),
        ),
    )
    git_fake.answer(lambda call: "ls-files" in call.argv, ProcessAnswer(returncode=0, stdout=""))
    git_fake.answer(
        lambda call: "ls-tree" in call.argv, lambda call: _ls_tree_answer(replay_state, call)
    )
    git_fake.answer(
        lambda call: "cat-file" in call.argv, lambda call: _cat_file_answer(replay_state, call)
    )
    git_fake.answer(lambda call: "archive" in call.argv, _handle_archive)
    git_fake.answer(
        lambda call: "worktree" in call.argv,
        lambda call: _worktree_answer(replay_state, call),
    )
    git_fake.answer(
        lambda call: "-m" in call.argv and "pytest" in call.argv,
        lambda call: _pytest_answer(replay_state, call),
    )


def _mock_replay_repo(replay_state: _FailToPassState, junit_xml: str, exit_status: int = 0) -> None:
    """Configure the git fake to report `tests/test_sample.py` and write `junit_xml`."""
    replay_state.changed_test_files = ("tests/test_sample.py",)
    replay_state.junit_xml = junit_xml
    replay_state.exit_status = exit_status


def _branch_changing_a_test(repo: Path) -> Path:
    """A repository whose checked-out `fix/bug` branch changes `tests/test_mod.py` from `main`."""
    test_file = repo / "tests" / "test_mod.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("def test_v():\n    assert 1 == 1\n", encoding="utf-8")
    (repo / ".git").mkdir(parents=True, exist_ok=True)
    (repo / ".git" / "HEAD").write_text("ref: refs/heads/fix/bug\n", encoding="utf-8")
    return repo


def _replay_report(
    repo: Path,
    *,
    outcomes: tuple[dict[str, str], ...] = (),
    could_not_run: dict[str, object] | None = None,
    repaired: tuple[dict[str, str], ...] = (),
    head_could_not_run: dict[str, object] | None = None,
) -> dict[str, object]:
    """The whole dump of a feature's report replaying `tests/test_mod.py` in `repo`, whose
    merge base is the commit `main` names."""
    if could_not_run is not None:
        could_not_run = {"timeout_seconds": None, **could_not_run}
    return {
        "merge_base": "deadbeef",
        "head": "HEAD",
        "changed_test_files": ("tests/test_mod.py",),
        "outcomes": outcomes,
        "could_not_run": could_not_run,
        "unchanged_failed": (),
        "repaired": repaired,
        "head_could_not_run": head_could_not_run,
        "needs_proof": True,
    }


def _replayed_pytest(
    replay_state: _FailToPassState,
    *,
    exit_status: int,
    junit_xml: str | None = None,
    stdout: str = "",
    stderr: str = "",
) -> None:
    """Answer the replay's pytest child with `exit_status`, its output and `junit_xml`."""
    replay_state.exit_status = exit_status
    replay_state.junit_xml = junit_xml
    replay_state.stdout = stdout
    replay_state.stderr = stderr


def test_fail_to_pass_failing_test_on_base_exits_0(
    replay_state: _FailToPassState, git_fake: GitFake
) -> None:
    """A test that fails on base exits 0 and reports '1 failed on base'."""
    _mock_replay_repo(replay_state, JUNIT_ONE_FAILURE, exit_status=1)
    result = runner.invoke(
        app,
        ["fail-to-pass", "--base", "main"],
    )
    pytest_calls = [c for c in git_fake.calls if "-m" in c.argv and "pytest" in c.argv]
    assert (
        result.exit_code,
        len(pytest_calls),
        "1 failed on base" in result.output,
        "tests.test_sample::test_regression_fails" in result.output,
    ) == (0, 1, True, True)


def test_fail_to_pass_passing_test_on_base_exits_1_and_names_test(
    replay_state: _FailToPassState,
) -> None:
    """A test that passes on base exits 1 and names the test."""
    _mock_replay_repo(replay_state, JUNIT_ALL_PASS)
    result = runner.invoke(
        app,
        ["fail-to-pass", "--base", "main"],
    )
    assert (
        result.exit_code,
        "0 failed on base" in result.output,
        "tests.test_sample::test_unchanged_passes" in result.output,
    ) == (1, True, True)


def test_a_replay_whose_only_changed_test_file_fails_to_collect_on_base_exits_0(
    replay_state: _FailToPassState,
) -> None:
    """A changed test file that cannot import the code of the fix on base errors at collection,
    and that error proves the fix as a failure in the call phase does (#6372)."""
    _mock_replay_repo(replay_state, JUNIT_COLLECTION_ERROR, exit_status=1)
    result = runner.invoke(
        app,
        ["fail-to-pass", "--base", "main"],
    )
    assert (
        result.exit_code,
        "errored on base: tests.test_sample (collection failure)" in result.output,
        "1 errored" in result.output,
        "These changed tests fail or error on base and prove the fix: tests.test_sample."
        in result.output,
    ) == (0, True, True, True)


def test_a_base_replay_timeout_is_a_could_not_run_result(
    replay_state: _FailToPassState, git_fake: GitFake
) -> None:
    """A base replay that passes the process-runner limit names the limit, not a pytest status
    that pytest did not return, and exits with the interrupted-replay status (#4938)."""
    replay_state.pytest_timeout = True
    _mock_replay_repo(replay_state, JUNIT_ONE_FAILURE, exit_status=1)

    result = runner.invoke(app, ["fail-to-pass", "--base", "main"])

    assert (
        result.exit_code,
        f"{DEFAULT_SUBPROCESS_TIMEOUT_SECONDS:g}" in result.output,
        "tests/test_sample.py" in result.output,
        "pytest exited with status" in result.output,
        "Traceback" in result.output,
    ) == (1, True, True, False, False)


def test_a_head_timeout_names_the_limit_and_files_without_a_status() -> None:
    report = fail_to_pass.FailToPassReport(
        merge_base="deadbeef",
        head="HEAD",
        changed_test_files=("tests/test_mod.py",),
        outcomes=(),
        unchanged_failed=("tests.test_mod::test_x",),
        head_could_not_run=fail_to_pass.ReplayCouldNotRun(
            exit_status=1, timeout_seconds=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS
        ),
    )

    output = format_fail_to_pass_report(report)

    assert (
        f"{DEFAULT_SUBPROCESS_TIMEOUT_SECONDS:g}" in output,
        "tests/test_mod.py" in output,
        "pytest exited with status" in output,
    ) == (True, True, False)


def test_a_plain_base_timeout_refuses_the_replay_without_a_traceback(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    replay_state.plain_base_timeout = True
    replay_state.head_junit_xml = _junit(("test_fixed", "passed", ""), ("test_kept", "passed", ""))

    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(
            ("test_fixed", "failure", "assert 1 == 2"), ("test_kept", "failure", "assert 0")
        ),
    )

    assert (
        replay_state.satisfied is False,
        f"{DEFAULT_SUBPROCESS_TIMEOUT_SECONDS:g}" in text,
        "pytest exited with status" in text,
    ) == (True, True, False)


def test_no_title_label_or_body_changes_the_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replay_state: _FailToPassState
) -> None:
    """The replay reads no pull request title, label or body (#1879): the workflow runs it only
    for a fix, so a run whose changed tests all pass on base fails, whatever the environment says,
    and the options that took a title, labels or a body are gone."""
    summary_file = tmp_path / "step_summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
    monkeypatch.setenv("PR_TITLE", "feat(ci): add a check")
    monkeypatch.setenv("PR_LABELS", '["type/feature"]')
    monkeypatch.setenv("PR_BODY", "Fail-to-pass: not applicable: the tests pass on base\n")
    _mock_replay_repo(replay_state, JUNIT_ALL_PASS)

    result = runner.invoke(app, ["fail-to-pass", "--base", "main"])
    old_options = [
        runner.invoke(app, ["fail-to-pass", "--base", "main", option, "x"]).exit_code
        for option in ("--title", "--labels", "--body")
    ]

    assert (
        result.exit_code,
        "0 failed on base" in result.output,
        "not applicable" in result.output,
        old_options,
    ) == (1, True, False, [2, 2, 2])


@pytest.mark.parametrize(
    "changed",
    [
        ("src/devops_cli/ai/tasks/roadmap_stage_verify.md",),
        ("src/devops_cli/review/rules/rules.lock",),
        ("src/devops_cli/ai/knowledge_base/devops_cli/sample.py",),
        (".github/workflows/ci.yml", "k8s/devops/roadmap-service/deployment.yaml"),
    ],
    ids=["prompt", "rule-lock", "knowledge-base", "outside-src"],
)
def test_a_fix_that_changes_no_source_code_needs_no_test_that_fails_on_base(
    replay_state: _FailToPassState, git_fake: GitFake, changed: tuple[str, ...]
) -> None:
    """A test that fails on base proves a change of code (#6207). A fix that changes only a prompt,
    a tool pin, the knowledge base or files outside src/ passes with no replay, and says why, so
    no one writes a test of a value to satisfy the check."""
    _mock_replay_repo(replay_state, JUNIT_ALL_PASS)
    replay_state.changed_source_files = changed

    result = runner.invoke(app, ["fail-to-pass", "--base", "main"])

    pytest_calls = [c for c in git_fake.calls if "-m" in c.argv and "pytest" in c.argv]
    assert (result.exit_code, len(pytest_calls), "changes no source code" in result.output) == (
        0,
        0,
        True,
    )


@pytest.mark.parametrize(
    ("base_source", "head_source", "needs_proof"),
    [
        ("VALUE = 1\n", "# why\nVALUE = 1  # noqa: E501\n\n\n", False),
        ("def f(a):\n    return a\n", "def f(\n    a,\n):\n    return a  # keep\n", False),
        ("VALUE = 1\n", "VALUE = 2\n", True),
        ('def f():\n    """Old."""\n', 'def f():\n    """New."""\n', True),
        ("VALUE = 1\n", "VALUE = (\n", True),
        (None, "# only a comment\n", True),
        (
            "if FLAG:\n    def test_x():\n        return 1\n",
            "if FLAG:\n    def test_x():\n        return 2\n",
            True,
        ),
    ],
    ids=["comments", "layout", "code", "docstring", "no-parse", "new-file", "guarded-test-name"],
)
def test_a_fix_that_changes_only_comments_or_layout_of_source_needs_no_test_that_fails_on_base(
    tmp_path: Path,
    replay_state: _FailToPassState,
    base_source: str | None,
    head_source: str,
    needs_proof: bool,
) -> None:
    """A test cannot fail on base for a change that leaves the syntax tree of each source file as
    it is. A change of code, a new file and a file that does not parse still need a test."""
    (tmp_path / ".git").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "mod.py").write_text(head_source, encoding="utf-8")
    if base_source is not None:
        replay_state.base_tests["src/mod.py"] = base_source
    replay_state.changed_source_files = ("src/mod.py",)
    replay_state.changed_test_files = ()

    report = run_fail_to_pass(tmp_path, base="main")

    assert (report.needs_proof, report.satisfied) == (needs_proof, not needs_proof)


def test_a_named_head_that_changes_only_comments_of_source_needs_no_test_that_fails_on_base(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """The head that `--head` names is read from its revision, never from the working tree."""
    (tmp_path / ".git").mkdir()
    replay_state.base_tests["src/mod.py"] = "VALUE = 1\n"
    replay_state.head_tests["src/mod.py"] = "VALUE = 1  # note\n"
    replay_state.changed_source_files = ("src/mod.py",)
    replay_state.changed_test_files = ()

    report = run_fail_to_pass(tmp_path, base="main", head="feature")

    assert (report.needs_proof, report.satisfied) == (False, True)


def test_fail_to_pass_materialises_base_and_overlays_head_tests(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """Materialising overlays the head's tests/ onto the merge-base source tree."""
    (tmp_path / ".git").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tests").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "mod.py").write_text("VALUE = 2\n", encoding="utf-8")
    (tmp_path / "tests" / "test_mod.py").write_text(
        "def test_v():\n    assert 2 == 2\n", encoding="utf-8"
    )
    replay_state.base_files["src/mod.py"] = "VALUE = 1\n"
    replay_state.changed_test_files = ("tests/test_mod.py",)

    changed = fail_to_pass.changed_tests(tmp_path, "main", "HEAD")
    dest = tmp_path / "materialised"
    materialise_base_with_head_tests(tmp_path, changed.merge_base, "HEAD", dest)

    assert (
        changed.test_files,
        (dest / "src" / "mod.py").read_text(encoding="utf-8"),
        (dest / "tests" / "test_mod.py").read_text(encoding="utf-8"),
    ) == (
        ("tests/test_mod.py",),
        "VALUE = 1\n",
        "def test_v():\n    assert 2 == 2\n",
    )


def test_a_new_module_s_test_that_cannot_import_on_base_leaves_the_other_tests_counted(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A fix that adds a module and its test file cannot import that file on base; pytest then
    stops at collection unless told to continue, and the fix's other failing test goes unseen."""
    (tmp_path / ".git").mkdir(parents=True, exist_ok=True)
    replay_state.changed_test_files = ("tests/test_mod.py", "tests/test_newmod.py")
    replay_state.junit_xml = JUNIT_ONE_FAILURE_ONE_ERROR
    replay_state.exit_status = 1

    report = run_fail_to_pass(tmp_path, base="main")

    assert (report.failed_count, report.errored_count, report.satisfied) == (1, 1, True)


def test_a_test_that_runs_git_ls_files_passes_on_base_in_the_replay(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """The replay tree is a git work tree (#2197): a test that lists tracked files passes on
    base there, as it does in the checkout, and the replay does not fail for its own setup."""
    (tmp_path / ".git").mkdir(parents=True, exist_ok=True)
    replay_state.changed_test_files = ("tests/test_git.py",)
    replay_state.junit_xml = JUNIT_ALL_PASS
    replay_state.exit_status = 0

    report = run_fail_to_pass(tmp_path, base="main")

    assert (report.passed_count, report.failed_count, report.could_not_run) == (1, 0, None)


# A test that reads the pytest configuration of its project, as
# `tests/commands/test_test_selection.py::test_the_full_gate_collects_every_test_module` does.
_READS_ITS_CONFIGURATION = """\
def test_reads_its_configuration(pytestconfig):
    assert (pytestconfig.getini("addopts"), pytestconfig.getoption("numprocesses")) == (
        ["-p", "xdist", "-n", "2", "-p", "no:randomly"],
        0,
    )
"""


def test_a_test_that_reads_addopts_passes_in_the_replay_and_starts_no_workers(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The replay keeps the `addopts` of the project (#5599): a test that reads them passes in
    the replay as in a normal run, so the replay gives no false failure on base. The replay
    stops only the xdist workers, so it runs in one process."""
    # The inner run loads no installed plugin: autoloading each plugin costs seconds.
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    pytester.makepyprojecttoml(
        '[tool.pytest.ini_options]\naddopts = "-p xdist -n 2 -p no:randomly"\n'
    )
    pytester.makepyfile(test_reads=_READS_ITS_CONFIGURATION)
    argv = pytest_replay_argv(pytester.path / "junit.xml", ["test_reads.py"])

    pytester.runpytest(*argv[argv.index("pytest") + 1 :])

    report = parse_junit_xml((pytester.path / "junit.xml").read_text(encoding="utf-8"))
    assert [(case.test_id, case.status) for case in report] == [
        ("test_reads::test_reads_its_configuration", "passed")
    ]


# A test that records a property in the JUnit report, as
# `tests/ai/mcp/test_mcp_tool_schemas.py` does to report how many numeric parameters publish a
# bound (#9786).
_RECORDS_A_PROPERTY = """\
def test_records_a_property(record_property):
    record_property("numeric_parameters_with_a_published_bound", "3/4")
"""


def test_a_test_that_records_a_property_passes_in_the_replay(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The replay writes its JUnit report in a family that `record_property` supports (#9786).

    The suite turns every warning into an error, and pytest warns that `record_property` records
    into no `xunit2` report. A test that passes in a normal run then errors at setup in the replay,
    on base and on the head, and the gate refuses the fix for a test that it does not change.
    """
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    pytester.makepyprojecttoml(
        '[tool.pytest.ini_options]\naddopts = "-p xdist -n 2"\nfilterwarnings = ["error"]\n'
    )
    pytester.makepyfile(test_records=_RECORDS_A_PROPERTY)
    argv = pytest_replay_argv(pytester.path / "junit.xml", ["test_records.py"])

    pytester.runpytest(*argv[argv.index("pytest") + 1 :])

    report = parse_junit_xml((pytester.path / "junit.xml").read_text(encoding="utf-8"))
    assert [(case.test_id, case.status) for case in report] == [
        ("test_records::test_records_a_property", "passed")
    ]


def test_the_replay_leaves_no_worktree_behind(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """The replay removes the worktree it adds, so the checkout lists no extra worktree."""
    repo = _branch_changing_a_test(tmp_path)
    _replayed_pytest(replay_state, exit_status=0, junit_xml=JUNIT_ALL_PASS)

    run_fail_to_pass(repo, base="main")

    listed = run_subprocess(["git", "-C", str(repo), "worktree", "list", "--porcelain"]).stdout
    assert listed.count("worktree ") == 1


def test_fail_to_pass_helpers_parse_xml_and_instructions(tmp_path: Path) -> None:
    """The helpers parse the JUnit XML and build the pytest instructions."""
    outcomes = parse_junit_xml(JUNIT_ONE_FAILURE)
    argv = pytest_replay_argv(tmp_path / "j.xml", ["tests/test_a.py"])
    assert (
        [(o.test_id, o.status) for o in outcomes],
        ("-p" in argv and "no:cacheprovider" in argv),
    ) == (
        [
            ("tests.test_sample::test_regression_fails", "failed"),
            ("tests.test_sample::test_existing_passes", "passed"),
        ],
        True,
    )


def test_fail_to_pass_dry_run_and_no_changed_tests(replay_state: _FailToPassState) -> None:
    """Dry-run exits 0 without git calls, and a fix with no changed tests exits 1."""
    dry_res = runner.invoke(app, ["fail-to-pass", "--base", "main", "--dry-run"])
    replay_state.changed_test_files = ()
    empty_defect = runner.invoke(
        app,
        ["fail-to-pass", "--base", "main"],
    )
    assert (
        dry_res.exit_code,
        empty_defect.exit_code,
        "The fix changes no tests/**/test_*.py file." in empty_defect.output.replace("\n", " "),
    ) == (0, 1, True)


def test_fail_to_pass_outcome_model_properties() -> None:
    """TestCaseOutcome formats test_id with and without classname."""
    grouped = CaseOutcome(classname="tests.test_x", name="test_one", status="failed")
    ungrouped = CaseOutcome(classname="", name="tests.test_x", status="errored")
    assert (grouped.test_id, ungrouped.test_id) == ("tests.test_x::test_one", "tests.test_x")


def test_a_replay_pytest_could_not_start_fails_the_check(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    replay_state: _FailToPassState,
    snapshot: SnapshotAssertion,
) -> None:
    """A replay whose pytest stops with an internal error and writes no JUnit report fails the
    check, names the exit status and the replay, and tells the author to merge the harness change
    first in a pull request that is not a fix (#1669, #1879)."""
    monkeypatch.chdir(_branch_changing_a_test(tmp_path))
    _replayed_pytest(replay_state, exit_status=3, stderr=INTERNAL_ERROR_OUTPUT)

    result = runner.invoke(app, ["fail-to-pass", "--base", "main"])

    assert result.exit_code == 1
    assert result.output.replace(str(tmp_path.resolve()), "<tmp_path>") == snapshot


@pytest.mark.parametrize(
    ("exit_status", "junit_xml", "stderr"),
    [(4, JUNIT_NO_TESTS, USAGE_ERROR_OUTPUT), (3, None, EMOJI_CODE_OUTPUT)],
    ids=["markup-brackets", "emoji-codes"],
)
def test_a_replay_that_could_not_run_prints_pytest_s_output_as_it_is(
    exit_status: int,
    junit_xml: str | None,
    stderr: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    replay_state: _FailToPassState,
    snapshot: SnapshotAssertion,
) -> None:
    """pytest's last output reaches the terminal as pytest wrote it: its brackets are not read
    as markup, nor its colon-wrapped words as emoji codes."""
    monkeypatch.chdir(_branch_changing_a_test(tmp_path))
    _replayed_pytest(replay_state, exit_status=exit_status, junit_xml=junit_xml, stderr=stderr)

    result = runner.invoke(app, ["fail-to-pass", "--base", "main"])

    assert (result.exit_code, result.output.endswith(f"pytest's last output: {stderr}")) == (
        1,
        True,
    )
    assert result.output.replace(str(tmp_path.resolve()), "<tmp_path>") == snapshot


@pytest.mark.parametrize(
    ("exit_status", "junit_xml", "stdout", "stderr", "outcomes", "output_tail"),
    [
        (
            2,
            JUNIT_ALL_PASS,
            "!!! KeyboardInterrupt !!!\n",
            "",
            (PASSED_OUTCOME,),
            "!!! KeyboardInterrupt !!!",
        ),
        (
            3,
            JUNIT_INTERNAL_ERROR,
            "INTERNALERROR> RuntimeError: boom\n",
            "",
            (INTERNAL_ERROR_OUTCOME,),
            "INTERNALERROR> RuntimeError: boom",
        ),
        (
            4,
            JUNIT_NO_TESTS,
            "no tests ran\n",
            USAGE_ERROR_OUTPUT,
            (),
            f"no tests ran\n{USAGE_ERROR_OUTPUT}".rstrip(),
        ),
        (-9, None, "", "", (), ""),
        (
            1,
            "",
            "",
            "OSError: [Errno 27] File too large\n",
            (),
            "OSError: [Errno 27] File too large",
        ),
        (
            1,
            JUNIT_TRUNCATED,
            "",
            "OSError: [Errno 28] No space left on device\n",
            (),
            "OSError: [Errno 28] No space left on device",
        ),
    ],
    ids=[
        "interrupted",
        "internal-error-with-report",
        "usage-error",
        "killed-without-report",
        "empty-report",
        "truncated-report",
    ],
)
def test_a_replay_that_stopped_or_wrote_no_report_could_not_run(
    exit_status: int,
    junit_xml: str | None,
    stdout: str,
    stderr: str,
    outcomes: tuple[dict[str, str], ...],
    output_tail: str,
    tmp_path: Path,
    replay_state: _FailToPassState,
    snapshot: SnapshotAssertion,
) -> None:
    """An interrupted (2), internally failed (3) or refused (4) pytest, or one that wrote no
    complete JUnit report, means the replay could not run, whatever outcomes the report holds;
    a report that is empty or never closes its root is no report."""
    repo = _branch_changing_a_test(tmp_path)
    could_not_run = {"exit_status": exit_status, "output_tail": output_tail}
    expected = _replay_report(repo, outcomes=outcomes, could_not_run=could_not_run)
    _replayed_pytest(
        replay_state,
        exit_status=exit_status,
        junit_xml=junit_xml,
        stdout=stdout,
        stderr=stderr,
    )

    report = run_fail_to_pass(repo, base="main")

    assert (report.satisfied, report.model_dump()) == (False, expected)
    assert format_fail_to_pass_report(report) == snapshot


_FRAMES = [f"INTERNALERROR> frame {number:02d} of the import" for number in range(40)]
_LONG_LINE = "INTERNALERROR> " + "x" * 300
# The last three lines fill the bound exactly: 84 + 1 + 84 + 1 + 86 = 256 characters.
_FILLING_LINES = ["z" * 10, "a" * 84, "b" * 84, "c" * 86]


@pytest.mark.parametrize(
    ("stderr", "output_tail"),
    [
        ("\n".join(_FRAMES), "\n".join(_FRAMES[-6:])),
        (_LONG_LINE, _LONG_LINE[-256:]),
        ("\n".join(_FILLING_LINES), "\n".join(_FILLING_LINES[1:])),
    ],
    ids=["whole-lines", "one-long-line", "lines-filling-the-bound"],
)
def test_a_replay_that_could_not_run_keeps_the_last_whole_lines_within_the_bound(
    stderr: str,
    output_tail: str,
    tmp_path: Path,
    replay_state: _FailToPassState,
) -> None:
    """The report keeps the last whole lines of pytest's output that fit in 256 characters, all
    of them when they fill it exactly, or the end of the last line when that line alone is
    longer."""
    repo = _branch_changing_a_test(tmp_path)
    expected = _replay_report(repo, could_not_run={"exit_status": 3, "output_tail": output_tail})
    _replayed_pytest(replay_state, exit_status=3, stderr=stderr)

    report = run_fail_to_pass(repo, base="main")

    assert report.model_dump() == expected


@pytest.mark.parametrize(
    ("exit_status", "junit_xml", "satisfied", "text"),
    [
        (
            1,
            JUNIT_ONE_FAILURE,
            True,
            "  failed on base: tests.test_sample::test_regression_fails"
            " (AssertionError: expected 2)\n"
            "  passed on base: tests.test_sample::test_existing_passes\n"
            "1 failed on base (1 failed and 1 passed in tests/test_mod.py; 0 errored).\n"
            "These changed tests fail or error on base and prove the fix: "
            "tests.test_sample::test_regression_fails.",
        ),
        (
            0,
            JUNIT_ALL_PASS,
            False,
            "  passed on base: tests.test_sample::test_unchanged_passes\n"
            "0 failed on base (0 failed and 1 passed in tests/test_mod.py; 0 errored).\n"
            "A fix needs at least one changed test that fails on base, or that errors there at "
            "collection or setup (tests.test_sample::test_unchanged_passes).",
        ),
        (
            1,
            JUNIT_COLLECTION_ERROR,
            True,
            "  errored on base: tests.test_sample (collection failure)\n"
            "0 failed on base (0 failed and 0 passed in tests/test_mod.py; 1 errored).\n"
            "These changed tests fail or error on base and prove the fix: tests.test_sample.",
        ),
    ],
    ids=["failing", "passing", "collection-error"],
)
def test_a_replay_that_collects_and_runs_reports_its_outcomes(
    exit_status: int,
    junit_xml: str,
    satisfied: bool,
    text: str,
    tmp_path: Path,
    replay_state: _FailToPassState,
) -> None:
    """A replay whose tests collect and run, failing, passing or erroring, reports its outcomes."""
    repo = _branch_changing_a_test(tmp_path)
    _replayed_pytest(replay_state, exit_status=exit_status, junit_xml=junit_xml)

    report = run_fail_to_pass(repo, base="main")

    assert (report.satisfied, format_fail_to_pass_report(report)) == (satisfied, text)


def test_a_replay_that_collects_no_tests_is_an_empty_replay(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """pytest's exit 5, no tests collected, is an empty replay, not one that could not run, and
    an empty replay does not satisfy the check."""
    repo = _branch_changing_a_test(tmp_path)
    _replayed_pytest(replay_state, exit_status=5, junit_xml=JUNIT_NO_TESTS, stdout="no tests ran")

    report = run_fail_to_pass(repo, base="main")

    assert (report.satisfied, format_fail_to_pass_report(report)) == (
        False,
        "0 failed on base (0 failed and 0 passed in tests/test_mod.py; 0 errored).\n"
        "A fix needs at least one changed test that fails on base, or that errors there at "
        "collection or setup (tests/test_mod.py).",
    )


# =============================================================================
# A replay that proves nothing (#3124)
# =============================================================================

BASE_TESTS = """\
def test_kept():
    assert 1 == 1


def test_fixed():
    assert 1 == 1
"""

HEAD_TESTS = """\
def test_kept():
    assert 1 == 1


def test_fixed():
    assert 1 == 2
"""


def _junit(*cases: tuple[str, str, str]) -> str:
    """A JUnit report of `tests/test_mod.py` with one case per (name, tag, message): a tag of
    `failure` or `error` gives the case that child, and an empty tag a passing case."""
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<testsuites>", '<testsuite name="pytest">']
    for name, tag, message in cases:
        case = f'<testcase classname="tests.test_mod" name="{name}" time="0.001"'
        lines.append(
            f'{case}><{tag} message="{message}">x</{tag}></testcase>' if tag else f"{case} />"
        )
    return "\n".join([*lines, "</testsuite>", "</testsuites>"])


def _replay_of_test_mod(
    tmp_path: Path, replay_state: _FailToPassState, *, base: str | None, head: str, junit: str
) -> str:
    """Replay `tests/test_mod.py`, which holds `head` and which `base` held at the merge base
    (None when the merge base had no such file), and return the report text."""
    repo = _branch_changing_a_test(tmp_path)
    (repo / "tests" / "test_mod.py").write_text(head, encoding="utf-8")
    if base is not None:
        replay_state.base_tests["tests/test_mod.py"] = base
    _replayed_pytest(replay_state, exit_status=1, junit_xml=junit)
    report = run_fail_to_pass(repo, base="main")
    replay_state.satisfied = report.satisfied
    return format_fail_to_pass_report(report)


@pytest.mark.parametrize("tag", ["failure", "error"], ids=["call", "teardown"])
def test_a_host_path_guard_message_in_a_replay_failure_refuses_the_replay(
    tag: str, tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A failure of the host path guard is no fail-to-pass result (#3124): the guard can fail
    every test of the replay tree, so a replay that holds one proves nothing, though a changed
    test failed in it."""
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(
            ("test_fixed", "failure", "assert 1 == 2"),
            (
                "test_kept",
                tag,
                "Failed: host path reached without a fake: "
                "/home/runner/work/devops-cli/.git/worktrees/tree/HEAD",
            ),
        ),
    )

    assert (replay_state.satisfied, text.splitlines()[-1]) == (
        False,
        "The host path guard of the test harness stopped the replay on base "
        "(tests.test_mod::test_kept). The replay proves nothing about the fix. The cause is one "
        "of two. The harness does not allow a path that every checkout reads: merge the change to "
        "the harness first, in a pull request that is not a fix, and replay this fix against the "
        "new base. Or a test reads a host path with no fake: fake that path in the test.",
    )


@pytest.mark.parametrize(
    "edge_message",
    [
        "Failed: network edge reached without a fake: 127.0.0.1:6379",
        "Failed: process edge reached without a fake: gh api user",
        "Failed: keyring edge reached without a fake: devops-cli/token",
    ],
    ids=["network-edge", "process-edge", "keyring-edge"],
)
def test_an_edge_guard_message_in_a_changed_test_keeps_the_replay_satisfied(
    edge_message: str, tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A fix that stops code from reaching an edge proves itself by a changed test that fails on
    base at that edge, as docs/TESTING.md teaches, so the gate counts that failure (#3124)."""
    _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(("test_fixed", "failure", edge_message)),
    )

    assert replay_state.satisfied is True


def test_an_unchanged_test_that_the_head_repairs_does_not_refuse_the_replay(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """An unchanged test that was red on the plain merge base and passes on head is repaired."""
    replay_state.plain_base_junit_xml = _junit(("test_kept", "failure", "assert 0"))
    replay_state.head_junit_xml = _junit(("test_fixed", "passed", ""), ("test_kept", "passed", ""))
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(
            ("test_fixed", "failure", "assert 1 == 2"), ("test_kept", "failure", "assert 0")
        ),
    )

    assert replay_state.satisfied is True
    assert "The head repairs tests.test_mod::test_kept." in text


def test_a_test_that_the_fix_leaves_alone_and_that_fails_on_base_refuses_the_replay(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A changed test file can hold a test that the fix does not change (#3124). That test must
    pass on base: its failure there is not the fix's."""
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(
            ("test_fixed", "failure", "assert 1 == 2"), ("test_kept", "failure", "assert 0")
        ),
    )

    assert (replay_state.satisfied, text.splitlines()[-1]) == (
        False,
        "A test that the fix does not change does not pass on the head (tests.test_mod::test_kept). "
        "A test that fails or errors on base must be one that the fix adds or changes.",
    )


def test_an_unchanged_failure_that_passes_on_the_plain_merge_base_refuses_the_replay(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """An unchanged failure that passes on the plain merge base was broken by head tests."""
    replay_state.plain_base_junit_xml = _junit(("test_kept", "passed", ""))
    replay_state.head_junit_xml = _junit(("test_fixed", "passed", ""), ("test_kept", "passed", ""))
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(
            ("test_fixed", "failure", "assert 1 == 2"), ("test_kept", "failure", "assert 0")
        ),
    )

    assert replay_state.satisfied is False
    assert (
        "A test that the fix does not change does not pass on the head (tests.test_mod::test_kept)."
        in text
    )


# The report pytest writes when `tests/test_mod.py` cannot be imported: one case with no class
# name, named by the module path of the file (#6372).
JUNIT_TEST_MOD_COLLECTION_ERROR = """\
<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" errors="1" failures="0" skipped="0" tests="1">
    <testcase classname="" name="tests.test_mod" time="0.000">
      <error message="collection failure">ImportError: cannot import name 'fixed'</error>
    </testcase>
  </testsuite>
</testsuites>
"""

SETUP_ERROR = "failed on setup with &quot;AttributeError: module has no attribute 'new_field'&quot;"


def test_a_changed_test_file_that_fails_to_collect_on_base_proves_the_fix(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """The head's tests import the code that the fix adds, so the base cannot collect the file.
    The error names the file and no test, and the changed file proves the fix (#6372)."""
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=f"from devops_cli.sample import fixed\n\n\n{HEAD_TESTS}",
        junit=JUNIT_TEST_MOD_COLLECTION_ERROR,
    )

    assert (replay_state.satisfied, text.splitlines()[-1]) == (
        True,
        "These changed tests fail or error on base and prove the fix: tests.test_mod.",
    )


def test_a_changed_test_that_errors_on_setup_proves_the_fix(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A fixture of a changed test reads a field that only the fix adds, so the test errors on
    setup on base, and that error proves the fix (#6372)."""
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(("test_fixed", "error", SETUP_ERROR), ("test_kept", "", "")),
    )

    assert (replay_state.satisfied, text.splitlines()[-1]) == (
        True,
        "These changed tests fail or error on base and prove the fix: tests.test_mod::test_fixed.",
    )


TEARDOWN_ERROR = (
    "failed on teardown with &quot;AttributeError: fixture has no attribute 'close'&quot;"
)


def test_a_changed_test_that_passes_and_errors_on_teardown_does_not_prove_the_fix(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A changed test whose assertions pass on base and whose fixture errors at teardown ran on the
    code before the fix and passed, so its error proves nothing about the fix (#6372)."""
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(("test_fixed", "error", TEARDOWN_ERROR), ("test_kept", "", "")),
    )

    assert (replay_state.satisfied, text.splitlines()[-1]) == (
        False,
        "A fix needs at least one changed test that fails on base, or that errors there at "
        "collection or setup (tests.test_mod::test_fixed, tests.test_mod::test_kept).",
    )


def test_an_unchanged_test_that_errors_on_base_refuses_the_replay(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """An error of a test that the fix does not change proves nothing about the fix, as its
    failure does, though a changed test errors too (#6372)."""
    replay_state.plain_base_junit_xml = _junit(("test_kept", "", ""))
    replay_state.head_junit_xml = _junit(("test_fixed", "", ""), ("test_kept", "", ""))
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(("test_fixed", "error", SETUP_ERROR), ("test_kept", "error", SETUP_ERROR)),
    )

    assert (replay_state.satisfied, text.splitlines()[-1]) == (
        False,
        "A test that the fix does not change does not pass on the head (tests.test_mod::test_kept). "
        "A test that fails or errors on base must be one that the fix adds or changes.",
    )


def test_a_file_that_gains_only_a_comment_and_fails_to_collect_on_base_refuses_the_replay(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A comment changes no syntax tree, so the fix changes no test of a file that only gains
    one, and the collection error of that file proves nothing (#3124, #6372)."""
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=f"# A comment.\n{BASE_TESTS}",
        junit=JUNIT_TEST_MOD_COLLECTION_ERROR,
    )

    assert (replay_state.satisfied, text.splitlines()[-1]) == (
        False,
        "A test that the fix does not change does not pass on the head (tests.test_mod). "
        "A test that fails or errors on base must be one that the fix adds or changes.",
    )


def test_a_repair_alone_does_not_satisfy_the_replay(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A repaired test removes its refusal, but alone does not satisfy the replay."""
    replay_state.plain_base_junit_xml = _junit(("test_kept", "failure", "assert 0"))
    replay_state.head_junit_xml = _junit(("test_fixed", "passed", ""), ("test_kept", "passed", ""))
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(("test_fixed", "passed", ""), ("test_kept", "failure", "assert 0")),
    )

    assert replay_state.satisfied is False
    assert "The head repairs tests.test_mod::test_kept." in text
    assert "A fix needs at least one changed test that fails on base" in text


def test_file_collection_error_repaired_when_all_head_cases_pass() -> None:
    """A file-level collection error on the plain merge base counts as repaired when head holds at
    least one case for that module and every head case passes (#6400)."""
    base = (
        CaseOutcome(
            classname="", name="tests.test_mod", status="errored", message="collection failure"
        ),
    )
    head = (
        CaseOutcome(classname="tests.test_mod", name="test_one", status="passed"),
        CaseOutcome(classname="tests.test_mod.TestSuite", name="test_two", status="passed"),
    )

    repaired, refused = fail_to_pass._repaired_and_refused(("tests.test_mod",), base, head)

    assert ([o.test_id for o in repaired], refused) == (["tests.test_mod"], ())


def test_unchanged_file_collection_error_repaired_does_not_prove_fix_alone(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """Even when head repairs an unchanged file's collection error, that repair removes only the
    refusal and does not count as proof without a changed failing test (#6400)."""
    replay_state.plain_base_junit_xml = JUNIT_TEST_MOD_COLLECTION_ERROR
    replay_state.head_junit_xml = _junit(("test_kept", "passed", ""), ("test_fixed", "passed", ""))
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=f"# A comment.\n{BASE_TESTS}",
        junit=JUNIT_TEST_MOD_COLLECTION_ERROR,
    )

    assert replay_state.satisfied is False
    assert "The head repairs tests.test_mod." in text


@pytest.mark.parametrize(
    "head",
    [
        pytest.param(
            (
                CaseOutcome(classname="tests.test_mod", name="test_one", status="passed"),
                CaseOutcome(classname="tests.test_mod", name="test_two", status="failed"),
            ),
            id="head-case-failed",
        ),
        pytest.param(
            (CaseOutcome(classname="tests.test_mod_other", name="test_one", status="passed"),),
            id="no-head-case-for-file",
        ),
        pytest.param(
            (CaseOutcome(classname="", name="tests.test_mod", status="errored"),),
            id="head-still-errors-collection",
        ),
    ],
)
def test_file_collection_error_refused_when_head_cases_do_not_all_pass(
    head: tuple[CaseOutcome, ...],
) -> None:
    """A file-level collection error is refused when any head case fails or none match (#6400)."""
    base = (
        CaseOutcome(
            classname="", name="tests.test_mod", status="errored", message="collection failure"
        ),
    )

    repaired, refused = fail_to_pass._repaired_and_refused(("tests.test_mod",), base, head)

    assert (repaired, refused) == ((), ("tests.test_mod",))


@pytest.mark.live("python")
def test_error_phase_reader_follows_real_pytest(tmp_path: Path) -> None:
    """Run real pytest and assert `error_phase` reads pytest's JUnit phase strings (#6400)."""
    collect_file = tmp_path / "test_collect_err.py"
    collect_file.write_text("import missing_module_for_6400_phase_check\n", encoding="utf-8")
    fixture_file = tmp_path / "test_fixture_err.py"
    fixture_file.write_text(
        "import pytest\n\n"
        "@pytest.fixture\n"
        "def bad_setup():\n"
        "    raise RuntimeError('setup boom')\n\n"
        "@pytest.fixture\n"
        "def bad_teardown():\n"
        "    yield\n"
        "    raise RuntimeError('teardown boom')\n\n"
        "def test_setup_err(bad_setup):\n"
        "    assert True\n\n"
        "def test_teardown_err(bad_teardown):\n"
        "    assert True\n",
        encoding="utf-8",
    )
    junit = tmp_path / "junit.xml"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--continue-on-collection-errors",
            "--noconftest",
            "-o",
            "addopts=",
            f"--junitxml={junit}",
            str(collect_file),
            str(fixture_file),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    outcomes = parse_junit_xml(junit.read_text(encoding="utf-8"))
    by_name = {o.name: o for o in outcomes}
    assert (by_name["test_collect_err"].error_phase, by_name["test_collect_err"].proves_fix) == (
        "collection",
        True,
    )
    assert (by_name["test_setup_err"].error_phase, by_name["test_setup_err"].proves_fix) == (
        "setup",
        True,
    )
    assert (
        by_name["test_teardown_err"].error_phase,
        by_name["test_teardown_err"].proves_fix,
    ) == ("teardown", False)


def test_a_head_replay_that_could_not_run_refuses_the_replay(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A head replay that could not run on head refuses the replay."""
    replay_state.plain_base_junit_xml = _junit(("test_kept", "failure", "assert 0"))
    replay_state.head_exit_status = 2
    replay_state.head_junit_xml = None
    text = _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(
            ("test_fixed", "failure", "assert 1 == 2"), ("test_kept", "failure", "assert 0")
        ),
    )

    assert replay_state.satisfied is False
    assert "The fail-to-pass replay could not run on the head: pytest exited with status 2." in text


def test_a_named_head_with_an_unchanged_failure_runs_the_replay_in_a_worktree_of_that_head(
    tmp_path: Path, replay_state: _FailToPassState, git_fake: GitFake
) -> None:
    """A named head runs the head replay in a detached worktree of that head."""
    repo = _branch_changing_a_test(tmp_path)
    (repo / "tests" / "test_mod.py").write_text(HEAD_TESTS, encoding="utf-8")
    replay_state.base_tests["tests/test_mod.py"] = BASE_TESTS
    replay_state.junit_xml = _junit(
        ("test_fixed", "failure", "assert 1 == 2"), ("test_kept", "failure", "assert 0")
    )
    replay_state.plain_base_junit_xml = _junit(("test_kept", "failure", "assert 0"))
    replay_state.head_junit_xml = _junit(("test_fixed", "passed", ""), ("test_kept", "passed", ""))
    replay_state.exit_status = 1

    report = run_fail_to_pass(repo, base="main", head="feature")

    pytest_calls = [c for c in git_fake.calls if "-m" in c.argv and "pytest" in c.argv]
    head_calls = [c for c in pytest_calls if c.cwd and Path(c.cwd).name == "head"]
    assert report.satisfied is True
    assert len(head_calls) == 1
    worktree_adds = [
        c
        for c in git_fake.calls
        if tuple(c.argv[:3]) == ("git", "worktree", "add") and "feature" in c.argv
    ]
    assert len(worktree_adds) == 1


def test_the_default_head_with_an_unchanged_failure_runs_the_replay_in_the_working_tree(
    tmp_path: Path, replay_state: _FailToPassState, git_fake: GitFake
) -> None:
    """The default HEAD runs the head replay in the working tree and adds no worktree."""
    repo = _branch_changing_a_test(tmp_path)
    (repo / "tests" / "test_mod.py").write_text(HEAD_TESTS, encoding="utf-8")
    replay_state.base_tests["tests/test_mod.py"] = BASE_TESTS
    replay_state.junit_xml = _junit(
        ("test_fixed", "failure", "assert 1 == 2"), ("test_kept", "failure", "assert 0")
    )
    replay_state.plain_base_junit_xml = _junit(("test_kept", "failure", "assert 0"))
    replay_state.head_junit_xml = _junit(("test_fixed", "passed", ""), ("test_kept", "passed", ""))
    replay_state.exit_status = 1

    report = run_fail_to_pass(repo, base="main", head="HEAD")

    pytest_calls = [c for c in git_fake.calls if "-m" in c.argv and "pytest" in c.argv]
    head_calls = [c for c in pytest_calls if c.cwd == repo]
    assert report.satisfied is True
    assert len(head_calls) == 1
    head_worktree_adds = [
        c
        for c in git_fake.calls
        if tuple(c.argv[:3]) == ("git", "worktree", "add") and "HEAD" in c.argv
    ]
    assert len(head_worktree_adds) == 0


def test_a_test_that_fails_on_base_after_a_changed_helper_does_not_refuse_the_replay(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A fix can change a helper that a test of the file runs. That test fails on base for a
    reason that the fix adds, so the replay stays valid (#3124)."""
    _replay_of_test_mod(
        tmp_path,
        replay_state,
        base="def helper():\n    return 1\n\n\n" + BASE_TESTS,
        head="def helper():\n    return 2\n\n\n" + HEAD_TESTS,
        junit=_junit(
            ("test_fixed", "failure", "assert 1 == 2"), ("test_kept", "failure", "assert 0")
        ),
    )

    assert replay_state.satisfied is True


def test_a_parametrized_test_that_the_fix_changes_stays_changed_in_each_case(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """The case ids of a parametrized test are no part of its function name."""
    _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=BASE_TESTS,
        head=HEAD_TESTS,
        junit=_junit(("test_fixed[a]", "failure", "x"), ("test_fixed[b]", "failure", "x")),
    )

    assert replay_state.satisfied is True


@pytest.mark.parametrize(
    "base", [None, "def test_other():\n    pass\n"], ids=["new-file", "new-test"]
)
def test_a_fix_with_one_new_test_that_fails_in_full_on_base_stays_satisfied(
    base: str | None, tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """A fix that adds one test, alone in its file or beside another test it does not touch, fails
    every test of that file on base, and the replay is valid: a new test is a changed test."""
    _replay_of_test_mod(
        tmp_path,
        replay_state,
        base=base,
        head="def test_fixed():\n    assert 1 == 2\n",
        junit=_junit(("test_fixed", "failure", "assert 1 == 2")),
    )

    assert replay_state.satisfied is True


# =============================================================================
# Dry runs (#2260)
# =============================================================================


def _plan_lines(output: str) -> list[str]:
    """The numbered lines of a request plan, without their numbers."""
    import re

    return [line.split(". ", 1)[1] for line in output.splitlines() if re.match(r"^\s*\d+\. ", line)]


def test_fail_to_pass_dry_run_lists_the_head_replay(cli: Any, process_fake: ProcessFake) -> None:
    """The dry run lists the head pytest run for unchanged failures and starts no process."""
    result = cli(["test", "fail-to-pass", "--base", "main", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert process_fake.calls == []
    head_pytest = [
        line
        for line in _plan_lines(result.output)
        if " -m pytest " in line
        and "only if a test that failed or errored on base is unchanged" in line
    ]
    assert len(head_pytest) == 1


@pytest.mark.parametrize("flag_first", [True, False])
def test_fail_to_pass_dry_run_lists_the_replay_and_starts_nothing(
    cli: Any, process_fake: ProcessFake, flag_first: bool
) -> None:
    """A dry run starts no git and no pytest, and lists each process of the run in order."""
    argv = ["test", "fail-to-pass", "--base", "main"]
    result = cli(["--dry-run", *argv] if flag_first else [*argv, "--dry-run"])

    assert result.exit_code == 0, result.output
    assert process_fake.calls == []
    lines = [line.split("  [")[0] for line in _plan_lines(result.output)]
    assert lines[:5] == [
        "git merge-base -- main HEAD",
        "git rev-parse --verify --quiet 'main^{commit}'",
        "git rev-parse --verify --quiet 'HEAD^{commit}'",
        "git diff --name-status -z --find-renames '<merge-base>' --",
        "git ls-files --others --exclude-standard -z -- tests",
    ]
    assert lines[5:7] == [
        "git --literal-pathspecs ls-tree -z --full-tree '<merge-base>' -- '<changed source file>'",
        "git cat-file blob '<blob of the changed source file>'",
    ]
    conditions = [line.split("  [", 1)[1] for line in _plan_lines(result.output)[7:]]
    # The reads of the changed source files come before the replay, which the rest lists.
    lines = [*lines[:5], *lines[7:]]
    assert lines[5] == "git worktree add --quiet --detach '<temp-dir>/tree' '<merge-base>'"
    assert lines[6] == "git archive --format=tar '--output=<temp-dir>/tests.tar' HEAD -- tests"
    assert lines[7:9] == [
        "git --literal-pathspecs ls-tree -z --full-tree '<merge-base>' -- '<changed support file>'",
        "git cat-file blob '<blob of the changed support file>'",
    ]
    assert " -m pytest " in lines[9]
    assert lines[9].endswith("'<changed test files>'")
    assert lines[10:] == [
        "git --literal-pathspecs ls-tree -z --full-tree '<merge-base>' -- '<changed test files>'",
        "git cat-file blob '<blob of the changed test file>'",
        "git worktree remove --force '<temp-dir>/tree'",
        "git worktree prune",
        lines[14],
    ]
    assert " -m pytest " in lines[14]
    assert lines[14].endswith("'<unchanged test files>'")
    replay = "only if the fix changes source code and a changed test file exists]"
    assert [conditions[index] for index in (0, 1, 7, 8)] == [replay] * 4
    assert all("a changed support file exists" in c for c in conditions[2:4])
    assert all(
        condition.startswith("only if a changed test file exists") for condition in conditions[4:7]
    )
    assert conditions[9] == "only if a test that failed or errored on base is unchanged]"


def test_fail_to_pass_dry_run_of_a_head_lists_the_fallback_diff(
    cli: Any, process_fake: ProcessFake
) -> None:
    """With `--head`, the plan lists the two-dot diff that follows a failed three-dot diff."""
    result = cli(["test", "fail-to-pass", "--base", "main", "--head", "feature", "--dry-run"])

    lines = _plan_lines(result.output)
    assert result.exit_code == 0, result.output
    assert lines[3] == "git diff --name-status -z --find-renames '<merge-base>...feature' --"
    assert lines[4] == (
        "git diff --name-status -z --find-renames '<merge-base>' feature --"
        "  [only if the three-dot diff fails]"
    )
    assert not [line for line in lines if "ls-files" in line]
    unchanged = "  [only if a test that failed or errored on base is unchanged]"
    assert lines[-4:] == [
        f"git worktree add --quiet --detach '<temp-dir>/head' feature{unchanged}",
        lines[-3],
        f"git worktree remove --force '<temp-dir>/head'{unchanged}",
        f"git worktree prune{unchanged}",
    ]
    assert " -m pytest " in lines[-3]
    assert lines[-3].endswith(f"'<unchanged test files>'{unchanged}")


def test_fail_to_pass_runs_the_processes_of_its_plan(
    tmp_path: Path, cli: Any, process_fake: ProcessFake
) -> None:
    """The real replay starts the commands of the plan, in the same order, once the
    placeholders hold the values that the run reads."""
    process_fake.answer(["git", "merge-base"], ProcessAnswer(stdout="abc123\n"))
    process_fake.answer(
        ["git", "diff", "--name-status"],
        ProcessAnswer(stdout="M\0src/devops_cli/sample.py\0M\0tests/test_x.py\0"),
    )

    run_fail_to_pass(tmp_path, base="main")

    recorded = [call.argv for call in process_fake.calls]
    tree = next(Path(argv[5]) for argv in recorded if argv[1:3] == ("worktree", "add"))
    values = {
        "<merge-base>": "abc123",
        "<temp-dir>": str(tree.parent),
        "<changed test files>": "tests/test_x.py",
    }
    planned = []
    for request in plan_fail_to_pass("main"):
        if (
            "failed or errored on base" in request.condition
            or "holds it" in request.condition
            or request.condition.startswith("a changed support file exists")
        ):
            # Read only when a test failed or errored on base, or when the merge base holds the
            # file: this replay ran no test, and the merge base of the fake holds no file.
            continue
        line = shlex.join(request.argv)
        for placeholder, value in values.items():
            line = line.replace(shlex.quote(placeholder), value).replace(placeholder, value)
        planned.append(shlex.split(line))
    assert [list(argv) for argv in recorded] == planned


def test_changed_support_files_restore_base_and_preserve_expected_head_and_deleted_files(
    tmp_path: Path, replay_state: _FailToPassState
) -> None:
    """Changed support files (including tests/conftest.py) restore their merge-base content when
    base holds them, while test and new support files keep head and deleted support files stay at
    base (#4908)."""
    (tmp_path / ".git").mkdir(parents=True, exist_ok=True)
    head_files = {
        "src/mod.py": "VALUE = 2\n",
        "tests/test_mod.py": "def test_v():\n    assert 2 == 2\n",
        "tests/conftest.py": "HEAD_CONF\n",
        "tests/support/base_replay.py": "HEAD_SUP\n",
        "tests/support/new_helper.py": "NEW_HELPER\n",
    }
    for rel, content in head_files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    replay_state.base_files = {"src/mod.py": "VALUE = 1\n"}
    replay_state.base_tests = {
        "tests/conftest.py": "BASE_CONF\n",
        "tests/support/base_replay.py": "BASE_SUP\n",
        "tests/support/old_helper.py": "OLD_HELPER\n",
    }
    replay_state.changed_source_files = ("src/mod.py",)
    replay_state.changed_test_files = (
        "tests/test_mod.py",
        "tests/conftest.py",
        "tests/support/base_replay.py",
        "tests/support/new_helper.py",
    )
    replay_state.deleted_files = ("tests/support/old_helper.py",)

    changed = fail_to_pass.changed_tests(tmp_path, "main", "HEAD")
    dest = tmp_path / "materialised"
    materialise_base_with_head_tests(
        tmp_path, changed.merge_base, "HEAD", dest, support_files=changed.support_files
    )

    assert (
        changed.support_files,
        (dest / "tests" / "conftest.py").read_text(encoding="utf-8"),
        (dest / "tests" / "support" / "base_replay.py").read_text(encoding="utf-8"),
        (dest / "tests" / "support" / "new_helper.py").read_text(encoding="utf-8"),
        (dest / "tests" / "support" / "old_helper.py").read_text(encoding="utf-8"),
        (dest / "tests" / "test_mod.py").read_text(encoding="utf-8"),
    ) == (
        (
            "tests/conftest.py",
            "tests/support/base_replay.py",
            "tests/support/new_helper.py",
        ),
        "BASE_CONF\n",
        "BASE_SUP\n",
        "NEW_HELPER\n",
        "OLD_HELPER\n",
        "def test_v():\n    assert 2 == 2\n",
    )


def test_fail_to_pass_dry_run_lists_base_support_file_reads(
    cli: Any, process_fake: ProcessFake
) -> None:
    """The dry run lists `ls-tree` and `cat-file` reads for changed support files with no process (#4908)."""
    result = cli(["test", "fail-to-pass", "--base", "main", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert process_fake.calls == []
    support_reads = [
        line for line in _plan_lines(result.output) if "a changed support file exists" in line
    ]
    assert (
        len(support_reads),
        any("ls-tree" in line and "<changed support file>" in line for line in support_reads),
        any("cat-file" in line and "the merge base holds it" in line for line in support_reads),
    ) == (2, True, True)


def test_fail_to_pass_dry_run_lists_the_reads_of_changed_source_files(
    cli: Any, process_fake: ProcessFake
) -> None:
    """The dry run lists the reads that compare the syntax tree of a changed source file, with no
    process (#8858): the head from its revision when `--head` names one, the merge base only when
    the head holds the file."""
    result = cli(["test", "fail-to-pass", "--base", "main", "--head", "feature", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert process_fake.calls == []
    reads = [line for line in _plan_lines(result.output) if "a changed source file exists" in line]
    assert (
        len(reads),
        sum("ls-tree" in line and "<changed source file>" in line for line in reads),
        sum("cat-file" in line and "the merge base holds it" in line for line in reads),
    ) == (4, 2, 1)


def test_changed_tests_refuses_a_base_that_is_no_revision_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A base that is not a revision name stops the replay before any git call that reads it."""
    monkeypatch.setattr(fail_to_pass, "resolve_merge_base", lambda *_args: None)

    with pytest.raises(GitOperationError, match="not a git revision name"):
        fail_to_pass.changed_tests(tmp_path, "--upload-pack=x")


def test_changed_tests_refuses_a_revision_that_names_no_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A revision that the clone does not hold names the fetch step instead of a git error."""
    monkeypatch.setattr(fail_to_pass, "resolve_merge_base", lambda *_args: "abc123")
    monkeypatch.setattr(
        fail_to_pass,
        "run_subprocess",
        lambda *_args, **_kwargs: subprocess.CompletedProcess([], 1, "", ""),
    )

    with pytest.raises(GitOperationError, match="names no commit in this clone"):
        fail_to_pass.changed_tests(tmp_path, "main")
