"""Review environment exports and branch base resolution tests."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
import typer

from devops_cli.ai.review import review_environment
from devops_cli.ai.review.review_environment import reviewed_tree, validate_criteria_command
from devops_cli.ai.review.runner import prepare_branch_content
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.paths import REPO_ROOT

if TYPE_CHECKING:
    from tests.support.fakes.git import GitFake


@pytest.fixture(autouse=True)
def _no_rag() -> object:
    with patch("devops_cli.ai.rag.investigator.investigate_rag_context", return_value=None):
        yield


class _BranchGit:
    """In-memory git simulation for branch content reviews."""

    def __init__(self, root: Path, git_fake: GitFake) -> None:
        self.root = root.resolve()
        self.git_fake = git_fake
        self.branches: dict[str, str] = {"main": ""}
        self.current_branch: str = "main"
        self.commits: dict[str, dict[str, tuple[str, str]]] = {}
        self.merge_bases: dict[tuple[str, str], str] = {}
        self._commit_counter = 0

    def run_cmd(self, *args: str) -> None:
        cmd = list(args)
        if not cmd:
            return
        if cmd[0] == "init":
            branch = cmd[cmd.index("-b") + 1] if "-b" in cmd else "main"
            self.current_branch = branch
            self.branches[branch] = ""
        elif cmd[0] in ("switch", "checkout"):
            branch = cmd[-1]
            self.current_branch = branch
            if branch not in self.branches:
                self.branches[branch] = self.branches.get("main", "")
        elif cmd[0] == "commit":
            self._do_commit()
        elif cmd[0] == "update-ref":
            ref = cmd[1].replace("refs/remotes/", "").replace("refs/heads/", "")
            target = cmd[2]
            self.branches[ref] = self.branches.get(target, target)
        elif cmd[0] == "branch" and "-qD" in cmd:
            self.branches.pop(cmd[-1], None)

    def _do_commit(self) -> None:
        self._commit_counter += 1
        sha = hashlib.sha1(str(self._commit_counter).encode(), usedforsecurity=False).hexdigest()
        snapshot: dict[str, tuple[str, str]] = {}
        for p in self.root.rglob("*"):
            if p.is_relative_to(self.root / ".git"):
                continue
            rel = p.relative_to(self.root).as_posix()
            if p.is_symlink():
                snapshot[rel] = ("120000", os.readlink(p))
            elif p.is_file():
                snapshot[rel] = ("100644", p.read_text(encoding="utf-8"))
        self.commits[sha] = snapshot
        prev_sha = self.branches.get(self.current_branch, "")
        self.branches[self.current_branch] = sha
        if prev_sha:
            self.merge_bases[(prev_sha, sha)] = prev_sha
            self.merge_bases[(sha, prev_sha)] = prev_sha
            if "main" in self.branches and self.current_branch != "main":
                main_sha = self.branches["main"]
                self.merge_bases[(main_sha, sha)] = main_sha
                self.merge_bases[(sha, main_sha)] = main_sha

    def _handle_rev_parse(self, argv: tuple[str, ...]) -> ProcessAnswer:
        if "--abbrev-ref" in argv and "HEAD" in argv:
            return ProcessAnswer(stdout=self.current_branch + "\n")
        if "--show-toplevel" in argv:
            return ProcessAnswer(stdout=str(self.root) + "\n")
        if "--verify" in argv:
            ref = argv[-1].replace("refs/heads/", "")
            if ref in self.branches:
                return ProcessAnswer(stdout=self.branches[ref] + "\n")
            return ProcessAnswer(returncode=1)
        return ProcessAnswer(stdout=self.branches.get(self.current_branch, "a" * 40) + "\n")

    def _handle_merge_base(self, argv: tuple[str, ...]) -> ProcessAnswer:
        base, head = argv[-2], argv[-1]
        base_sha = self.branches.get(base, base)
        head_sha = self.branches.get(head, head)
        mb = self.merge_bases.get((base_sha, head_sha), base_sha)
        return ProcessAnswer(stdout=mb + "\n")

    def _handle_diff(self, argv: tuple[str, ...]) -> ProcessAnswer:
        if "HEAD" in argv:
            return ProcessAnswer(stdout="")
        for arg in argv:
            if "..." in arg:
                b, _, t = arg.partition("...")
                if b not in self.branches and f"origin/{b}" not in self.branches:
                    return ProcessAnswer(returncode=1)
                if t not in self.branches and f"origin/{t}" not in self.branches:
                    return ProcessAnswer(returncode=1)
                return ProcessAnswer(stdout="diff --git a/app.go b/app.go\n")
        if len(argv) >= 4 and argv[1] == "diff":
            b, t = argv[2], argv[3]
            has_b = b in self.branches or f"origin/{b}" in self.branches
            has_t = t in self.branches or f"origin/{t}" in self.branches
            if has_b and has_t:
                return ProcessAnswer(stdout="diff --git a/app.go b/app.go\n")
            return ProcessAnswer(returncode=1)
        return ProcessAnswer(returncode=1)

    def handle_call(self, call: ProcessCall) -> ProcessAnswer:
        argv = call.argv
        if "rev-parse" in argv:
            return self._handle_rev_parse(argv)
        if "for-each-ref" in argv:
            return ProcessAnswer(stdout="\n".join(self.branches.keys()) + "\n")
        if "merge-base" in argv:
            return self._handle_merge_base(argv)
        if "diff" in argv:
            return self._handle_diff(argv)
        return ProcessAnswer()


@pytest.fixture
def git(git_fake: GitFake) -> Callable[..., None]:
    state_by_root: dict[Path, _BranchGit] = {}

    def _get_state(root: Path) -> _BranchGit:
        resolved = root.resolve()
        if resolved not in state_by_root:
            state = _BranchGit(root, git_fake)
            state_by_root[resolved] = state
            (root / ".git").mkdir(parents=True, exist_ok=True)
            git_fake.answer(lambda _: True, state.handle_call)
        return state_by_root[resolved]

    def run(repo: Path, *args: str) -> None:
        state = _get_state(repo)
        state.run_cmd(*args)

    return run


def test_review_environment_has_no_conventions_reader(tmp_path: Path) -> None:
    """Verify review_environment removes conventions discovery while keeping live helpers."""
    (tmp_path / ".git").mkdir()
    sub = tmp_path / "sub"
    sub.mkdir()
    ok, err, args = validate_criteria_command("git status")

    assert "nearest_conventions" not in vars(review_environment)
    assert "_TARGET_CONVENTIONS_CANDIDATES" not in vars(review_environment)
    assert (reviewed_tree(sub), ok, err, args) == (
        tmp_path.resolve(),
        True,
        None,
        ["git", "status"],
    )


def test_review_task_prompt_and_docs_match_code() -> None:
    """Verify review task prompt and SELF_IMPROVEMENT.md drop removed conventions claims."""
    prompt_text = (REPO_ROOT / "src/devops_cli/ai/tasks/review.md").read_text(encoding="utf-8")
    doc_text = (REPO_ROOT / "docs/SELF_IMPROVEMENT.md").read_text(encoding="utf-8")

    assert (
        "AGENTS.md" in prompt_text,
        "CLAUDE.md" in prompt_text,
        "conventions_digest" in doc_text,
    ) == (False, False, False)


def _feature_with_two_commits(root: Path, git: Callable[..., None]) -> None:
    """A repository whose checked-out `feature` adds two commits after `main`."""
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / "app.go").write_text("package main\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base")
    git(root, "switch", "-qc", "feature")
    (root / "notes.txt").write_text("first\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "first feature commit")
    (root / "app.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
    git(root, "commit", "-qam", "change app.go")


def test_a_ci_checkout_reviews_the_branch_against_origin_main(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """Verify a checkout with no local base diffs against `origin/main` (#946)."""
    root = tmp_path / "project"
    _feature_with_two_commits(root, git)
    git(root, "update-ref", "refs/remotes/origin/main", "main")
    git(root, "branch", "-qD", "main")

    pages, title, _target, _base_revision = prepare_branch_content(
        None, "main", root, working_directory=root
    )

    assert (title, bool(pages)) == ("Branch `feature` vs `origin/main`", True)


def test_a_checkout_with_no_base_at_all_is_not_reviewed_against_itself(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """Verify a single-branch clone without its base fails to diff rather than reviewing the
    branch against its own history (#946)."""
    root = tmp_path / "project"
    _feature_with_two_commits(root, git)
    git(root, "branch", "-qD", "main")

    with pytest.raises(typer.Exit) as exited:
        prepare_branch_content(None, "main", root, working_directory=root)

    assert exited.value.exit_code == 1
