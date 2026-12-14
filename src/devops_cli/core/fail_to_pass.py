"""Fail-to-pass replay verifying that a defect fix's tests fail on its merge base (#844).

`devops test fail-to-pass` resolves the merge base of `--base` and `--head`, lists added or
modified `tests/**/test_*.py` files, checks out
the base tree as a detached git worktree in a temporary directory (#2197) with the head's `tests/`
overlaid, and runs those test files with the current pytest (`-n 0`, `-p no:cacheprovider`,
`--continue-on-collection-errors`, `-o junit_family=legacy`, `--junitxml`), so a test file that
cannot be collected on base is reported as errored and the others still run. The run keeps the
`addopts` of the tree, so a test that reads them passes as in a normal run, and `-n 0` stops only
their xdist workers (#5599). The `legacy` family of the report holds the property of a test that
records one, so a test that uses `record_property` passes as in a normal run (#9786).
A test that fails on base proves a change of code, so only a fix that changes source code
(`is_source_code`: a `.py` file under `src/` outside the knowledge base, whose syntax tree
differs from the merge base) needs one. A change of comments or layout leaves the tree as it is, so
no test can fail on base for it (#8858). A fix that changes no source code passes with no replay
(#6207). The workflow runs it only for a
fix pull request (#1879), so the command reads no title, label or body. A replay whose pytest
was interrupted, stopped with an internal or usage error, or wrote no complete JUnit report
could not run on base, and fails (#1669). A replay with a failure that the host path
guard of the test harness raised, or with a test that the fix does not change and that fails or
errors on base, proves nothing about the fix and fails too (#3124).

A changed test that errors on base at collection or setup proves the fix as a failure in the call
phase does (#6372): the replay tree holds the head's tests, so only `src/` differs, and a test that
imports or sets up the code that the fix adds errors there. An error at teardown comes after the
call phase ran and proves nothing. pytest reports the collection error of a file as one case with
no class name, named by the module path of the file. That case names the whole file, which counts
as changed when its syntax tree differs from the merge base or the file is new.

The run exits non-zero unless no replay fails and at least one changed test fails on base, or
errors there at collection or setup. The report names each changed
test that proves the fix.
"""

from __future__ import annotations

import ast
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from html.parser import HTMLParser
from pathlib import Path, PurePath, PurePosixPath

from pydantic import BaseModel, ConfigDict, Field

from devops_cli.config.constants import (
    CONST_FAIL_TO_PASS_COULD_NOT_RUN_EXIT_STATUSES,
    CONST_FAIL_TO_PASS_HOST_PATH_GUARD_MESSAGE,
    CONST_FAIL_TO_PASS_JUNIT_ROOT_TAG,
    CONST_FAIL_TO_PASS_JUNIT_TAG_STATUS,
    CONST_FAIL_TO_PASS_PROOF_ERROR_MESSAGES,
    CONST_FAIL_TO_PASS_PYTEST_FLAGS,
    CONST_GIT_NAME_STATUS_CHANGE_TYPES,
    CONST_KNOWLEDGE_BASE_DIR,
    CONST_MAX_ERROR_DETAIL_LENGTH,
    CONST_PYTHON_FILE_SUFFIX,
    CONST_SOURCE_ROOT_DIR,
    CONST_TEST_FILE_PREFIX,
    CONST_TESTS_ROOT_DIR,
)
from devops_cli.config.defaults import DEFAULT_SUBPROCESS_TIMEOUT_SECONDS
from devops_cli.core.changed_tests import (
    ParsedTests,
    is_file_changed,
    is_test_changed,
    parse_tests,
)
from devops_cli.core.process import run_subprocess
from devops_cli.dry_run.requests import PlannedRequest, both
from devops_cli.exceptions import GitOperationError
from devops_cli.git.operations import (
    cat_file_argv,
    diff_name_status_argv,
    list_changed_files,
    ls_tree_argv,
    merge_base_argv,
    read_file_at_revision,
    resolve_merge_base,
)
from devops_cli.lang import MESSAGES

_DELETED = CONST_GIT_NAME_STATUS_CHANGE_TYPES["D"]
# The statuses of a test that does not pass on base: a failure in the call phase, or an error at
# collection, setup or teardown (#6372).
_NOT_PASSED = frozenset({"failed", "errored"})
# The JUnit message prefix for each pytest error phase (#6372, #6400).
_ERROR_PHASES: dict[str, str] = {
    **dict(zip(CONST_FAIL_TO_PASS_PROOF_ERROR_MESSAGES, ("collection", "setup"), strict=True)),
    "failed on teardown with": "teardown",
}
_PROOF_ERROR_PHASES = frozenset({"collection", "setup"})


class TestCaseOutcome(BaseModel):
    """Per-test result from replaying a test file against the base tree."""

    model_config = ConfigDict(frozen=True)

    classname: str
    name: str
    status: str
    message: str = ""
    # The `time` of the testcase: the seconds of its setup, call and teardown, which only
    # `devops test durations` reads, so the report of a replay leaves it out (#5247).
    seconds: float = Field(default=0.0, exclude=True)

    @property
    def test_id(self) -> str:
        """The test's qualified identifier (`classname::name`, or `name` when ungrouped)."""
        return f"{self.classname}::{self.name}" if self.classname else self.name

    @property
    def error_phase(self) -> str | None:
        """The pytest phase of an errored outcome (`collection`, `setup`, or `teardown`), or
        None (#6400)."""
        if self.status != "errored":
            return None
        return next(
            (phase for prefix, phase in _ERROR_PHASES.items() if self.message.startswith(prefix)),
            None,
        )

    @property
    def proves_fix(self) -> bool:
        """Whether this outcome of a changed test on base proves the fix: a failure in the call
        phase, or an error at collection or setup, where the test cannot import or set up the code
        that the fix adds. An error at teardown comes after the call phase ran, so it proves nothing
        (#6372)."""
        return self.status == "failed" or self.error_phase in _PROOF_ERROR_PHASES


class ReplayCouldNotRun(BaseModel):
    """A replay whose pytest stopped before it reported the changed tests on base (#1669).

    `timeout_seconds` names the process-runner limit when pytest ran out of time, so the report
    says so instead of printing a pytest exit status that pytest did not return (#4938)."""

    model_config = ConfigDict(frozen=True)

    exit_status: int
    output_tail: str = ""
    timeout_seconds: float | None = None


class BaseReplayRun(BaseModel):
    """What pytest reported for the test files of one replay on base: the outcome of each test,
    pytest's exit status, and why the run could not run, when it could not (#3042)."""

    model_config = ConfigDict(frozen=True)

    outcomes: tuple[TestCaseOutcome, ...]
    exit_status: int
    could_not_run: ReplayCouldNotRun | None = None


class FailToPassReport(BaseModel):
    """Outcome of replaying changed tests against the merge-base tree."""

    model_config = ConfigDict(frozen=True)

    merge_base: str
    head: str
    changed_test_files: tuple[str, ...]
    outcomes: tuple[TestCaseOutcome, ...]
    could_not_run: ReplayCouldNotRun | None = None
    unchanged_failed: tuple[str, ...] = ()
    repaired: tuple[TestCaseOutcome, ...] = ()
    head_could_not_run: ReplayCouldNotRun | None = None
    # False when the fix changes no source code, so no test needs to fail on base (#6207).
    needs_proof: bool = True

    @property
    def failed_count(self) -> int:
        """Number of tests that failed in the call phase on base."""
        return sum(1 for outcome in self.outcomes if outcome.status == "failed")

    @property
    def proof(self) -> tuple[str, ...]:
        """The test IDs of the changed tests that fail on base, or that error there at collection
        or setup, which prove the fix (#6372). A test that the fix does not change, or that the head
        repairs, proves nothing."""
        excluded = set(self.unchanged_failed) | {outcome.test_id for outcome in self.repaired}
        return tuple(
            dict.fromkeys(
                outcome.test_id
                for outcome in self.outcomes
                if outcome.proves_fix and outcome.test_id not in excluded
            )
        )

    @property
    def passed_count(self) -> int:
        """Number of tests that passed on base."""
        return sum(1 for outcome in self.outcomes if outcome.status == "passed")

    @property
    def errored_count(self) -> int:
        """Number of collection or fixture setup/teardown errors on base."""
        return sum(1 for outcome in self.outcomes if outcome.status == "errored")

    @property
    def host_path_guard_failures(self) -> tuple[TestCaseOutcome, ...]:
        """The failures and errors that the host path guard of the test harness raised (#3124)."""
        return tuple(
            outcome
            for outcome in self.outcomes
            if outcome.status in _NOT_PASSED
            and CONST_FAIL_TO_PASS_HOST_PATH_GUARD_MESSAGE in outcome.message
        )

    @property
    def tests_refused(self) -> bool:
        """Whether the test replay proves nothing about the fix: it could not run, a failure comes
        from the host path guard of the test harness, or a test that the fix does not change fails
        or errors on base (#3124)."""
        return (
            self.could_not_run is not None
            or self.head_could_not_run is not None
            or bool(self.host_path_guard_failures)
            or bool(self.unchanged_failed)
        )

    @property
    def satisfied(self) -> bool:
        """Whether the fail-to-pass gate is satisfied: no replay refuses the fix, and at least one
        changed test fails on base, or errors there at collection or setup (#6372). A fix that
        changes no source code needs neither (#6207)."""
        if not self.needs_proof:
            return True
        return not self.tests_refused and bool(self.proof)


class _JUnitHTMLParser(HTMLParser):
    """Lightweight JUnit XML testcase reader built on stdlib HTMLParser."""

    def __init__(self) -> None:
        super().__init__()
        self.outcomes: list[TestCaseOutcome] = []
        self._current_case: tuple[str, str] | None = None
        self._current_seconds: str = ""
        self._current_status: str = "passed"
        self._current_message: str = ""
        self.root_closed = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {key: (val or "") for key, val in attrs}
        if tag == "testcase" and self._current_case is None:
            self._current_case = (attr_map.get("classname", ""), attr_map.get("name", ""))
            self._current_seconds = attr_map.get("time", "")
            self._current_status = "passed"
            self._current_message = ""
        elif self._current_case is not None and tag in CONST_FAIL_TO_PASS_JUNIT_TAG_STATUS:
            self._current_status = CONST_FAIL_TO_PASS_JUNIT_TAG_STATUS[tag]
            raw_msg = attr_map.get("message", "").strip()
            self._current_message = raw_msg.splitlines()[0].strip() if raw_msg else ""

    def handle_endtag(self, tag: str) -> None:
        self.root_closed = self.root_closed or tag == CONST_FAIL_TO_PASS_JUNIT_ROOT_TAG
        if tag == "testcase" and self._current_case is not None:
            classname, name = self._current_case
            self.outcomes.append(
                TestCaseOutcome(
                    classname=classname,
                    name=name,
                    status=self._current_status,
                    message=self._current_message,
                    seconds=float(self._current_seconds or 0),
                )
            )
            self._current_case = None


def parse_junit_xml(xml_text: str) -> tuple[TestCaseOutcome, ...]:
    """Parse pytest `--junitxml` output into per-test outcomes."""
    parser = _JUnitHTMLParser()
    parser.feed(xml_text)
    return tuple(parser.outcomes)


def is_test_file(path: PurePosixPath) -> bool:
    """Whether `path` is a `tests/**/test_*.py` file."""
    return (
        path.is_relative_to(CONST_TESTS_ROOT_DIR)
        and path.suffix == CONST_PYTHON_FILE_SUFFIX
        and path.name.startswith(CONST_TEST_FILE_PREFIX)
    )


def is_source_code(path: PurePosixPath) -> bool:
    """Whether `path` is source code: a `.py` file under `src/` outside the knowledge base, whose
    change a test that fails on base can prove (#6207). A prompt, a tool pin or lockfile, a
    template or other data under `src/` is no code: a validator or a check command proves it,
    never a test of its values."""
    return (
        path.is_relative_to(CONST_SOURCE_ROOT_DIR)
        and path.suffix == CONST_PYTHON_FILE_SUFFIX
        and not path.is_relative_to(CONST_KNOWLEDGE_BASE_DIR)
    )


def is_support_file(path: PurePosixPath) -> bool:
    """Whether `path` is a support file under `tests/`, not a test module (#4908)."""
    return path.is_relative_to(CONST_TESTS_ROOT_DIR) and not is_test_file(path)


class ChangedTests(BaseModel):
    """The merge base of a replay, and the changed files that can prove the fix on it."""

    model_config = ConfigDict(frozen=True)

    merge_base: str
    test_files: tuple[str, ...]
    support_files: tuple[str, ...] = ()
    source_files: tuple[str, ...] = ()


def verify_commit_argv(revision: str) -> list[str]:
    """The command that checks that `revision` names a commit."""
    return ["git", "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}"]


def untracked_tests_argv() -> list[str]:
    """The command that lists the untracked files under `tests/`."""
    return ["git", "ls-files", "--others", "--exclude-standard", "-z", "--", CONST_TESTS_ROOT_DIR]


def worktree_add_argv(dest: PurePath | str, revision: str) -> list[str]:
    """The command that checks out `revision` at `dest` as a detached worktree."""
    return ["git", "worktree", "add", "--quiet", "--detach", str(dest), revision]


def archive_argv(tar_path: PurePath | str, archive_args: Sequence[str]) -> list[str]:
    """The command that writes the tar archive of `archive_args` to `tar_path`."""
    return ["git", "archive", "--format=tar", f"--output={tar_path}", *archive_args]


def tests_archive_args(head: str) -> list[str]:
    """What `git archive` takes for the `tests/` tree of `head`."""
    return [head, "--", CONST_TESTS_ROOT_DIR]


def worktree_remove_argv(dest: PurePath | str) -> list[str]:
    """The command that removes the worktree at `dest`."""
    return ["git", "worktree", "remove", "--force", str(dest)]


def worktree_prune_argv() -> list[str]:
    """The command that prunes the records of removed worktrees."""
    return ["git", "worktree", "prune"]


def _verify_commit(root: Path, revision: str) -> None:
    """Verify `revision` resolves to a commit in `root`, raising `GitOperationError` otherwise."""
    if run_subprocess(verify_commit_argv(revision), cwd=root, quiet=True).returncode != 0:
        raise GitOperationError(MESSAGES.test.fail_to_pass_base_missing.format(base=revision))


def _untracked_files(root: Path) -> list[str]:
    """The untracked files under `tests/` in the working tree."""
    listed = run_subprocess(untracked_tests_argv(), cwd=root, quiet=True).stdout
    return list(filter(None, listed.split("\0")))


def changed_tests(root: Path, base: str, head: str = "HEAD") -> ChangedTests:
    """Resolve the merge base of `base` and `head`, and list the added or modified
    `tests/**/test_*.py` files, support files under `tests/` and source files."""
    if (merge_base := resolve_merge_base(root, base, head)) is None:
        raise GitOperationError(MESSAGES.test.fail_to_pass_base_refused.format(base=base))
    _verify_commit(root, base)
    _verify_commit(root, head)
    diff_head = None if head == "HEAD" else head
    changes = list_changed_files(root, merge_base, diff_head)
    tracked = [change.path for change in changes if change.change_type != _DELETED]
    untracked = _untracked_files(root) if head == "HEAD" else []
    paths = sorted(set(tracked) | set(untracked))
    return ChangedTests(
        merge_base=merge_base,
        test_files=tuple(path for path in paths if is_test_file(PurePosixPath(path))),
        support_files=tuple(path for path in paths if is_support_file(PurePosixPath(path))),
        source_files=tuple(
            path
            for path in paths
            if is_source_code(PurePosixPath(path))
            and _source_syntax_changed(root, merge_base, head, path)
        ),
    )


def _source_syntax_changed(root: Path, merge_base: str, head: str, path: str) -> bool:
    """Whether the syntax tree of a source file differs between the merge base and the head.

    A change of comments or layout leaves the tree as it is, so no test can fail on base for it
    (#8858). A file that is new, or that does not parse, counts as changed (`_syntax_dump`).
    The head `HEAD` is the working tree, as the diff of `changed_tests` reads it.
    """
    if head == "HEAD":
        head_file = root / path
        head_source = head_file.read_text(encoding="utf-8") if head_file.is_file() else None
    else:
        head_source = read_file_at_revision(root, head, path)
    base_source = read_file_at_revision(root, merge_base, path) if head_source is not None else None
    base_tree, head_tree = _syntax_dump(base_source), _syntax_dump(head_source)
    return base_tree is None or head_tree is None or base_tree != head_tree


def _syntax_dump(source: str | None) -> str | None:
    """The dump of the whole syntax tree of `source`, or None when there is no source or it does
    not parse. `parse_tests` is no fit here: it leaves out a `test_*` function in a block."""
    if source is None:
        return None
    try:
        return ast.dump(ast.parse(source))
    except SyntaxError:
        return None


def _archive_to_dir(root: Path, archive_args: list[str], tar_path: Path, dest: Path) -> None:
    """Write a git tar archive for `archive_args` and extract it safely into `dest`."""
    res = run_subprocess(archive_argv(tar_path, archive_args), cwd=root, quiet=True)
    if res.returncode == 0 and tar_path.is_file():
        with tarfile.open(tar_path) as archive:
            archive.extractall(dest, filter="data")


def _add_worktree(root: Path, revision: str, dest: Path) -> None:
    """Check out `revision` in `dest` as a detached git worktree of `root`."""
    add = worktree_add_argv(dest, revision)
    if (res := run_subprocess(add, cwd=root, quiet=True)).returncode != 0:
        raise GitOperationError(
            MESSAGES.test.fail_to_pass_worktree_failed.format(
                base=revision, detail=(res.stderr or "").strip()
            )
        )


def materialise_base_with_head_tests(
    root: Path,
    merge_base: str,
    head: str,
    dest: Path,
    support_files: Sequence[str] = (),
) -> None:
    """Check out `merge_base` in `dest` as a detached git worktree of `root`, with `head`'s
    `tests/` overlaid, then restore each changed support file to its merge-base version when the
    merge base holds it (#2197, #4908).

    `remove_materialised_base` removes the worktree.
    """
    _add_worktree(root, merge_base, dest)
    _archive_to_dir(root, tests_archive_args(head), dest.parent / "tests.tar", dest)
    if head == "HEAD" and (root / CONST_TESTS_ROOT_DIR).is_dir():
        shutil.copytree(
            root / CONST_TESTS_ROOT_DIR, dest / CONST_TESTS_ROOT_DIR, dirs_exist_ok=True
        )
    for rel_path in support_files:
        if (base_content := read_file_at_revision(root, merge_base, rel_path)) is not None:
            target = dest / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(base_content, encoding="utf-8")


def remove_materialised_base(root: Path, dest: Path) -> None:
    """Remove the worktree `materialise_base_with_head_tests` added at `dest`."""
    run_subprocess(worktree_remove_argv(dest), cwd=root, quiet=True)
    run_subprocess(worktree_prune_argv(), cwd=root, quiet=True)


@contextmanager
def _plain_base_tree(root: Path, merge_base: str, dest: Path) -> Iterator[Path]:
    """A detached git worktree of `merge_base` with no head tests overlaid."""
    _add_worktree(root, merge_base, dest)
    try:
        yield dest
    finally:
        remove_materialised_base(root, dest)


@contextmanager
def _head_tree(root: Path, head: str, dest: Path) -> Iterator[Path]:
    """The head tree: the working tree for `HEAD`, else a detached worktree at `dest`."""
    if head == "HEAD":
        yield root
    else:
        _add_worktree(root, head, dest)
        try:
            yield dest
        finally:
            remove_materialised_base(root, dest)


def pytest_replay_argv(
    junit_path: Path, test_files: Sequence[str], *, python: str = sys.executable
) -> list[str]:
    """Construct the pytest argv for replaying `test_files` against the materialised base tree,
    with the interpreter `python`: this command's, or the venv of the checkout of a runner Job,
    whose own venv holds no pytest (#6688)."""
    return [
        python,
        "-m",
        "pytest",
        *CONST_FAIL_TO_PASS_PYTEST_FLAGS,
        f"--junitxml={junit_path}",
        *test_files,
    ]


MERGE_BASE_PLACEHOLDER = "<merge-base>"
TEMP_DIR_PLACEHOLDER = "<temp-dir>"
CHANGED_TESTS_PLACEHOLDER = "<changed test files>"
BLOB_PLACEHOLDER = "<blob of the changed test file>"
CHANGED_SUPPORT_PLACEHOLDER = "<changed support file>"
SUPPORT_BLOB_PLACEHOLDER = "<blob of the changed support file>"
CHANGED_SOURCE_PLACEHOLDER = "<changed source file>"
SOURCE_BLOB_PLACEHOLDER = "<blob of the changed source file>"
SOURCE_READ = "a changed source file exists"
EACH_SOURCE = "for each changed source file"
HEAD_HOLDS = "the head holds it"
SUPPORT_READ = "a changed support file exists"
EACH_SUPPORT = "for each changed support file"
UNCHANGED_CHECK = "a test that failed or errored on base is in a changed test file"
TEST_REPLAY = "a changed test file exists and the fix changes source code"
UNCHANGED_REPLAY = "a test that failed or errored on base is unchanged"
UNCHANGED_TESTS_PLACEHOLDER = "<unchanged test files>"


def plan_fail_to_pass(base: str, head: str = "HEAD") -> list[PlannedRequest]:
    """The processes that `run_fail_to_pass` starts, in order, with no git call made: the
    merge base, the commits and the changed test files are placeholders. The base tree exists
    only when a changed test file exists and the fix changes source code, and pytest runs only for
    a changed test file."""
    diff_head = None if head == "HEAD" else head
    tmp = PurePosixPath(TEMP_DIR_PLACEHOLDER)
    tree = tmp / "tree"
    replay = "the fix changes source code and a changed test file exists"

    def git(argv: list[str], condition: str = "") -> PlannedRequest:
        return PlannedRequest(method="git", target=argv[1], argv=tuple(argv), condition=condition)

    def head_pytest(target: str) -> PlannedRequest:
        return PlannedRequest(
            method="pytest",
            target=target,
            argv=tuple(pytest_replay_argv(Path(tmp / "junit.xml"), [UNCHANGED_TESTS_PLACEHOLDER])),
            condition=UNCHANGED_REPLAY,
        )

    requests = [
        git(merge_base_argv(base, head)),
        git(verify_commit_argv(base)),
        git(verify_commit_argv(head)),
        git(diff_name_status_argv(MERGE_BASE_PLACEHOLDER, diff_head)),
    ]
    if diff_head is not None:
        requests.append(
            git(
                diff_name_status_argv(MERGE_BASE_PLACEHOLDER, diff_head, fallback=True),
                condition="the three-dot diff fails",
            )
        )
    else:
        requests.append(git(untracked_tests_argv()))
    # `_source_syntax_changed` reads the head from the working tree for `HEAD`, else from its
    # revision, and the merge base only when the head holds the file.
    if diff_head is not None:
        requests += [
            git(ls_tree_argv(diff_head, CHANGED_SOURCE_PLACEHOLDER), SOURCE_READ),
            git(cat_file_argv(SOURCE_BLOB_PLACEHOLDER), both(SOURCE_READ, HEAD_HOLDS)),
        ]
    requests += [
        git(
            ls_tree_argv(MERGE_BASE_PLACEHOLDER, CHANGED_SOURCE_PLACEHOLDER),
            both(SOURCE_READ, HEAD_HOLDS),
        ),
        git(
            cat_file_argv(SOURCE_BLOB_PLACEHOLDER),
            both(SOURCE_READ, HEAD_HOLDS, "the merge base holds it"),
        ),
    ]
    requests += [
        git(worktree_add_argv(tree, MERGE_BASE_PLACEHOLDER), replay),
        git(archive_argv(tmp / "tests.tar", tests_archive_args(head)), replay),
        PlannedRequest(
            method="git",
            target="ls-tree",
            argv=tuple(ls_tree_argv(MERGE_BASE_PLACEHOLDER, CHANGED_SUPPORT_PLACEHOLDER)),
            condition=both(SUPPORT_READ, replay),
            repeat=EACH_SUPPORT,
        ),
        PlannedRequest(
            method="git",
            target="cat-file",
            argv=tuple(cat_file_argv(SUPPORT_BLOB_PLACEHOLDER)),
            condition=both(SUPPORT_READ, replay, "the merge base holds it"),
            repeat=EACH_SUPPORT,
        ),
        PlannedRequest(
            method="pytest",
            target=str(tree),
            argv=tuple(pytest_replay_argv(Path(tmp / "junit.xml"), [CHANGED_TESTS_PLACEHOLDER])),
            condition=TEST_REPLAY,
        ),
        PlannedRequest(
            method="git",
            target="ls-tree",
            argv=tuple(ls_tree_argv(MERGE_BASE_PLACEHOLDER, CHANGED_TESTS_PLACEHOLDER)),
            condition=both(TEST_REPLAY, UNCHANGED_CHECK),
        ),
        git(cat_file_argv(BLOB_PLACEHOLDER), both(TEST_REPLAY, UNCHANGED_CHECK)),
        git(worktree_remove_argv(tree), replay),
        git(worktree_prune_argv(), replay),
    ]
    if diff_head is None:
        return [*requests, head_pytest("the working tree")]
    head_tree = tmp / "head"
    return [
        *requests,
        git(worktree_add_argv(head_tree, diff_head), UNCHANGED_REPLAY),
        head_pytest(str(head_tree)),
        git(worktree_remove_argv(head_tree), UNCHANGED_REPLAY),
        git(worktree_prune_argv(), UNCHANGED_REPLAY),
    ]


def _output_tail(output: str) -> str:
    """The last whole lines of `output` that fit in `CONST_MAX_ERROR_DETAIL_LENGTH` characters,
    or the end of its last line when that line alone is longer."""
    printed = "\n".join(line.rstrip() for line in output.splitlines() if line.strip())
    if len(printed) <= CONST_MAX_ERROR_DETAIL_LENGTH:
        return printed
    whole_lines = printed[-CONST_MAX_ERROR_DETAIL_LENGTH - 1 :].partition("\n")[2]
    return whole_lines or printed[-CONST_MAX_ERROR_DETAIL_LENGTH:]


def _read_junit_report(junit_path: Path) -> tuple[TestCaseOutcome, ...] | None:
    """The outcomes of the JUnit report at `junit_path`, or None when pytest wrote none, or left
    one empty or cut short, never closing its root element (#1669)."""
    if not junit_path.is_file():
        return None
    parser = _JUnitHTMLParser()
    parser.feed(junit_path.read_text(encoding="utf-8", errors="replace"))
    return tuple(parser.outcomes) if parser.root_closed else None


def _run_pytest_replay(
    tree_dir: Path, junit_path: Path, test_files: Sequence[str], *, python: str = sys.executable
) -> BaseReplayRun:
    """Run pytest on `test_files` inside `tree_dir` and parse its JUnit XML report.

    A run pytest interrupted, stopped with an internal or usage error, or that wrote no complete
    report could not run, and keeps pytest's exit status and the tail of its output (#1669). A run
    that passes the process-runner limit could not run either, and names that limit (#4938).
    """
    argv = pytest_replay_argv(junit_path, test_files, python=python)
    try:
        result = run_subprocess(argv, cwd=tree_dir, capture_output=True)
    except subprocess.TimeoutExpired:
        return BaseReplayRun(
            outcomes=(),
            exit_status=1,
            could_not_run=ReplayCouldNotRun(
                exit_status=1,
                timeout_seconds=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
            ),
        )
    outcomes = _read_junit_report(junit_path)
    if (
        outcomes is not None
        and result.returncode not in CONST_FAIL_TO_PASS_COULD_NOT_RUN_EXIT_STATUSES
    ):
        return BaseReplayRun(outcomes=outcomes, exit_status=result.returncode)
    output = _output_tail(f"{result.stdout or ''}\n{result.stderr or ''}")
    return BaseReplayRun(
        outcomes=outcomes or (),
        exit_status=result.returncode,
        could_not_run=ReplayCouldNotRun(exit_status=result.returncode, output_tail=output),
    )


def _test_location(
    outcome: TestCaseOutcome, files: Sequence[str]
) -> tuple[str, tuple[str, ...], str] | None:
    """The changed test file, the class names and the function name that `outcome` names, or
    None when it names no changed test file. The JUnit class name is the file's module path, then
    the classes of the test, and a parametrized test's name ends in its case id. A collection
    error of a file has no class name and the file's module path as its name: it names the whole
    file, with no class and an empty function name (#6372)."""
    name = outcome.name.partition("[")[0]
    for path in files:
        module = PurePosixPath(path).with_suffix("").as_posix().replace("/", ".")
        if not outcome.classname and outcome.name == module:
            return path, (), ""
        if outcome.classname == module:
            return path, (), name
        if outcome.classname.startswith(f"{module}."):
            return path, tuple(outcome.classname.removeprefix(f"{module}.").split(".")), name
    return None


def _unchanged_failures(
    root: Path,
    merge_base: str,
    tree_dir: Path,
    files: Sequence[str],
    outcomes: Sequence[TestCaseOutcome],
) -> tuple[str, ...]:
    """The test ids of the tests that failed or errored on base though the fix leaves them alone
    (#3124).

    A test is unchanged when its function in the replay tree, which holds the head's tests, has the
    syntax tree of the function in the merge base. A collection error names its whole file, which
    is unchanged when the file has the syntax tree of the file in the merge base (#6372). A test
    that is not in a changed file, or that either source does not show, counts as changed.
    """
    parses: dict[str, tuple[ParsedTests | None, ParsedTests | None]] = {}
    unchanged: list[str] = []
    for outcome in outcomes:
        if (
            outcome.status not in _NOT_PASSED
            or (location := _test_location(outcome, files)) is None
        ):
            continue
        path, classes, name = location
        if path not in parses:
            head_file = tree_dir / path
            head_source = head_file.read_text(encoding="utf-8") if head_file.is_file() else None
            base_source = (
                read_file_at_revision(root, merge_base, path) if head_source is not None else None
            )
            parses[path] = (parse_tests(base_source), parse_tests(head_source))
        changed = (
            is_test_changed(classes, name, *parses[path])
            if name
            else is_file_changed(*parses[path])
        )
        if not changed:
            unchanged.append(outcome.test_id)
    return tuple(dict.fromkeys(unchanged))


def _files_holding(
    ids: Sequence[str], outcomes: Sequence[TestCaseOutcome], files: Sequence[str]
) -> tuple[str, ...]:
    """The changed test files that hold the tests named by `ids`."""
    id_set = set(ids)
    holding: list[str] = []
    for outcome in outcomes:
        if outcome.test_id in id_set and (location := _test_location(outcome, files)) is not None:
            path, _, _ = location
            if path not in holding:
                holding.append(path)
    return tuple(holding)


def _file_outcomes(outcomes: Sequence[TestCaseOutcome], module: str) -> list[TestCaseOutcome]:
    """Every outcome in `outcomes` that belongs to the module `module` (#6400)."""
    prefix = f"{module}."
    return [
        outcome
        for outcome in outcomes
        if outcome.classname == module
        or outcome.classname.startswith(prefix)
        or (not outcome.classname and outcome.name == module)
    ]


def _repaired_and_refused(
    unchanged: Sequence[str],
    plain_base_outcomes: Sequence[TestCaseOutcome],
    head_outcomes: Sequence[TestCaseOutcome],
) -> tuple[tuple[TestCaseOutcome, ...], tuple[str, ...]]:
    """Split the `unchanged` test IDs that do not pass on base into repaired outcomes and refused
    test IDs.

    A test is repaired only when it fails or errors on the plain merge base and passes on the head.
    A file-level collection error on the plain merge base is repaired when the head report holds at
    least one case for that module and every head case of that module passes (#6400). An unchanged
    test that passes on the plain merge base or that does not pass on the head is refused.
    """
    plain_map = {o.test_id: o for o in plain_base_outcomes}
    head_map = {o.test_id: o for o in head_outcomes}
    repaired: list[TestCaseOutcome] = []
    refused: list[str] = []
    for test_id in unchanged:
        pb = plain_map.get(test_id)
        if pb is None or pb.status not in _NOT_PASSED:
            refused.append(test_id)
            continue
        if "::" not in test_id and not pb.classname:
            file_head = _file_outcomes(head_outcomes, test_id)
            if file_head and all(outcome.status == "passed" for outcome in file_head):
                repaired.append(pb.model_copy(update={"status": "passed", "message": ""}))
            else:
                refused.append(test_id)
            continue
        h = head_map.get(test_id)
        if h is not None and h.status == "passed":
            repaired.append(h)
        else:
            refused.append(test_id)
    return tuple(repaired), tuple(refused)


def _replay_tests(
    root: Path, merge_base: str, tree_dir: Path, test_files: Sequence[str]
) -> tuple[BaseReplayRun | None, tuple[str, ...]]:
    """Run pytest on `test_files` in the base tree, and list the tests that fail on base though
    the fix does not change them. No changed test file starts no pytest."""
    if not test_files:
        return None, ()
    run = _run_pytest_replay(tree_dir, tree_dir.parent / "junit.xml", test_files)
    if run.could_not_run is not None:
        return run, ()
    return run, _unchanged_failures(root, merge_base, tree_dir, test_files, run.outcomes)


def _replay_plain_and_head(
    root: Path,
    merge_base: str,
    head: str,
    tmp_path: Path,
    changed_test_files: Sequence[str],
    unchanged_failed: tuple[str, ...],
    run: BaseReplayRun,
) -> tuple[
    tuple[TestCaseOutcome, ...],
    ReplayCouldNotRun | None,
    ReplayCouldNotRun | None,
    tuple[str, ...],
]:
    """Replay the files that hold an unchanged failure on the plain base and the head. A timeout on the plain base or the head keeps the could-not-run result (#4938)."""
    repaired: tuple[TestCaseOutcome, ...] = ()
    head_could_not_run: ReplayCouldNotRun | None = None
    base_could_not_run = run.could_not_run
    replay_files = _files_holding(unchanged_failed, run.outcomes, changed_test_files)
    with _plain_base_tree(root, merge_base, tmp_path / "plain_base") as plain_dir:
        plain_run = _run_pytest_replay(plain_dir, tmp_path / "plain_junit.xml", replay_files)
    if plain_run.could_not_run is not None:
        return repaired, head_could_not_run, plain_run.could_not_run, unchanged_failed
    with _head_tree(root, head, tmp_path / "head") as head_dir:
        head_run = _run_pytest_replay(head_dir, tmp_path / "head_junit.xml", replay_files)
        if head_run.could_not_run is not None:
            head_could_not_run = head_run.could_not_run
            refused = unchanged_failed
        else:
            repaired, refused = _repaired_and_refused(
                unchanged_failed, plain_run.outcomes, head_run.outcomes
            )
    return repaired, head_could_not_run, base_could_not_run, refused


def run_fail_to_pass(root: Path, *, base: str, head: str = "HEAD") -> FailToPassReport:
    """Replay the changed `tests/**/test_*.py` files against the merge-base tree."""
    changed = changed_tests(root, base, head)
    if not changed.source_files:
        return FailToPassReport(
            merge_base=changed.merge_base,
            head=head,
            changed_test_files=changed.test_files,
            outcomes=(),
            needs_proof=False,
        )
    if not changed.test_files:
        return FailToPassReport(
            merge_base=changed.merge_base,
            head=head,
            changed_test_files=(),
            outcomes=(),
        )
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        tree_dir = tmp_path / "tree"
        try:
            materialise_base_with_head_tests(
                root,
                changed.merge_base,
                head,
                tree_dir,
                support_files=changed.support_files,
            )
            run, unchanged_failed = _replay_tests(
                root, changed.merge_base, tree_dir, changed.test_files
            )
        finally:
            remove_materialised_base(root, tree_dir)

        repaired: tuple[TestCaseOutcome, ...] = ()
        head_could_not_run: ReplayCouldNotRun | None = None
        base_could_not_run = run.could_not_run if run is not None else None
        has_guard_failure = run is not None and any(
            outcome.status in _NOT_PASSED
            and CONST_FAIL_TO_PASS_HOST_PATH_GUARD_MESSAGE in outcome.message
            for outcome in run.outcomes
        )
        if run is not None and unchanged_failed and not has_guard_failure:
            (
                repaired,
                head_could_not_run,
                base_could_not_run,
                unchanged_failed,
            ) = _replay_plain_and_head(
                root,
                changed.merge_base,
                head,
                tmp_path,
                changed.test_files,
                unchanged_failed,
                run,
            )

    return FailToPassReport(
        merge_base=changed.merge_base,
        head=head,
        changed_test_files=changed.test_files,
        outcomes=run.outcomes if run else (),
        could_not_run=base_could_not_run,
        unchanged_failed=unchanged_failed,
        repaired=repaired,
        head_could_not_run=head_could_not_run,
    )


def _could_not_run_lines(could_not_run: ReplayCouldNotRun, files: str) -> list[str]:
    """The report's lines for a replay of `files` that could not run on base (#1669, #4938)."""
    if could_not_run.timeout_seconds is not None:
        reason = MESSAGES.test.fail_to_pass_replay_timeout.format(
            seconds=could_not_run.timeout_seconds, files=files
        )
    else:
        reason = MESSAGES.test.fail_to_pass_could_not_run.format(
            status=could_not_run.exit_status, files=files
        )
    if not could_not_run.output_tail:
        return [reason]
    return [
        reason,
        MESSAGES.test.fail_to_pass_replay_output.format(output=could_not_run.output_tail),
    ]


def _unsatisfied_reasons(report: FailToPassReport, files_label: str) -> list[str]:
    """The sentences that tell the author why a replay that ran does not satisfy the gate. A
    replay that could not run has its own lines, and adds no sentence."""
    if not report.changed_test_files:
        return [MESSAGES.test.fail_to_pass_no_tests]
    if report.could_not_run is not None:
        return []
    if report.host_path_guard_failures:
        guarded = dict.fromkeys(outcome.test_id for outcome in report.host_path_guard_failures)
        return [MESSAGES.test.fail_to_pass_guard_failed.format(tests=", ".join(guarded))]
    if report.head_could_not_run is not None:
        if report.head_could_not_run.timeout_seconds is not None:
            return [
                MESSAGES.test.fail_to_pass_head_timeout.format(
                    seconds=report.head_could_not_run.timeout_seconds, files=files_label
                )
            ]
        return [
            MESSAGES.test.fail_to_pass_head_could_not_run.format(
                status=report.head_could_not_run.exit_status
            )
        ]
    if report.unchanged_failed:
        return [
            MESSAGES.test.fail_to_pass_unchanged_failed.format(
                tests=", ".join(report.unchanged_failed)
            )
        ]
    tests_str = ", ".join(outcome.test_id for outcome in report.outcomes) or files_label
    return [MESSAGES.test.fail_to_pass_none_failed.format(tests=tests_str)]


def format_fail_to_pass_report(report: FailToPassReport) -> str:
    """Format a human-readable per-test and summary report for `devops test fail-to-pass`."""
    if not report.needs_proof:
        return MESSAGES.test.fail_to_pass_no_source
    lines = [
        MESSAGES.test.fail_to_pass_test_line.format(
            status=outcome.status,
            test_id=outcome.test_id,
            detail=f" ({outcome.message})" if outcome.message else "",
        )
        for outcome in report.outcomes
    ]
    if report.repaired:
        lines.append(
            MESSAGES.test.fail_to_pass_repaired.format(
                tests=", ".join(outcome.test_id for outcome in report.repaired)
            )
        )
    files_label = (
        ", ".join(report.changed_test_files)
        if report.changed_test_files
        else "no changed test files"
    )
    if report.could_not_run is not None:
        lines += _could_not_run_lines(report.could_not_run, files_label)
    else:
        lines.append(
            MESSAGES.test.fail_to_pass_summary.format(
                failed=report.failed_count,
                passed=report.passed_count,
                errored=report.errored_count,
                files=files_label,
            )
        )
    if not report.satisfied:
        lines += _unsatisfied_reasons(report, files_label)
    elif report.proof:
        lines.append(MESSAGES.test.fail_to_pass_proof.format(tests=", ".join(report.proof)))
    return "\n".join(lines)
