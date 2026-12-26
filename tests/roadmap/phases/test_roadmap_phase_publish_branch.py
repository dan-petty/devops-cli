"""Tests for `publish_branch` on a real branch clone (#11068, #10719)."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

import pytest

from devops_cli.exceptions.roadmap import PublishRefusedError
from devops_cli.roadmap.phases.checkout import clone_branch
from devops_cli.roadmap.phases.publish import (
    HeadMovedError,
    NewTree,
    PublishTarget,
    publish_branch,
)
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.git_calls import git_for_real
from tests.support.roadmap_stage import StageRepo, run_git

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

BRANCH = "fix/11068-sample"
BOT = "example-bot[bot]"
BOT_EMAIL = "1+example-bot[bot]@users.noreply.github.com"
WORKFLOW = ".github/workflows/ci.yml"


@pytest.fixture
def real_git(process_fake: ProcessFake) -> ProcessFake:
    process_fake.answer("git", ProcessAnswer(side_effect=git_for_real))
    return process_fake


def _setup_branch(stage_repo: StageRepo, tmp_path: Path) -> tuple[Path, str, str]:
    """Create a real tracking branch clone with one commit, returning (clone_path, default, base)."""
    stage_repo.git("switch", "-q", "-c", BRANCH)
    (stage_repo.clone / "feature.txt").write_text("hello\n", encoding="utf-8")
    stage_repo.git("add", "feature.txt")
    stage_repo.git("commit", "-q", "-m", "feat: add feature")
    stage_repo.git("push", "-q", "origin", BRANCH)
    clone = clone_branch(
        tmp_path / "work",
        url=str(stage_repo.origin),
        issue=11068,
        branch=BRANCH,
        authors=False,
        identity=(BOT, BOT_EMAIL),
    )
    return clone.path, clone.default, clone.base


def _target(
    repo: StageRepo, base: str, lease: str, *, workflows: tuple[str, ...] = ()
) -> PublishTarget:
    return PublishTarget(
        url=str(repo.origin),
        branch=BRANCH,
        base=base,
        lease=lease,
        author=BOT,
        email=BOT_EMAIL,
        workflow_paths=workflows,
    )


def _none(_tree: NewTree) -> None:
    """Claim check that passes."""


def test_publish_branch_rebases_onto_moved_default_and_pushes_with_unpinned_lease(
    stage_repo: StageRepo, real_git: ProcessFake, tmp_path: Path
) -> None:
    """When `origin/<default>` advances during the job, `publish_branch` fetches, rebases onto
    the new default tip, and pushes with `--force-with-lease` (no SHA pin)."""
    clone_path, default, base = _setup_branch(stage_repo, tmp_path)
    (clone_path / "feature.txt").write_text("updated\n", encoding="utf-8")
    run_git(clone_path, "add", "feature.txt")
    run_git(clone_path, "commit", "-q", "-m", "fix: update feature")

    # Advance default branch on origin from another worktree/clone.
    stage_repo.git("switch", "-q", default)
    (stage_repo.clone / "main-change.txt").write_text("from main\n", encoding="utf-8")
    stage_repo.git("add", "main-change.txt")
    stage_repo.git("commit", "-q", "-m", "chore: advance main")
    stage_repo.git("push", "-q", "origin", default)
    new_main = stage_repo.origin_git("rev-parse", default)

    checked: list[tuple[str, ...]] = []
    published = publish_branch(
        _target(stage_repo, base, base),
        clone_path,
        default_branch=default,
        before_push=lambda tree: checked.append(tree.changed),
    )

    assert published is not None
    tip = stage_repo.origin_git("rev-parse", BRANCH)
    assert published.commit == tip
    assert stage_repo.origin_git("show", f"{tip}:feature.txt") == "updated"
    assert stage_repo.origin_git("show", f"{tip}:main-change.txt") == "from main"
    assert stage_repo.origin_git("merge-base", new_main, tip) == new_main
    assert "feature.txt" in checked[0]


def test_publish_branch_refuses_hostile_symlink_and_unauthorized_workflow(
    stage_repo: StageRepo, real_git: ProcessFake, tmp_path: Path
) -> None:
    """`publish_branch` refuses symlinks and workflow files not named by the merged plan."""
    clone_path, default, base = _setup_branch(stage_repo, tmp_path)
    (clone_path / "evil").symlink_to("/etc/passwd")
    run_git(clone_path, "add", "evil")
    run_git(clone_path, "commit", "-q", "-m", "chore: add symlink")

    with pytest.raises(PublishRefusedError, match="link"):
        publish_branch(
            _target(stage_repo, base, base), clone_path, default_branch=default, before_push=_none
        )

    run_git(clone_path, "reset", "-q", "--hard", "HEAD~1")
    wf = clone_path / WORKFLOW
    wf.parent.mkdir(parents=True, exist_ok=True)
    wf.write_text("on: push\n", encoding="utf-8")
    run_git(clone_path, "add", WORKFLOW)
    run_git(clone_path, "commit", "-q", "-m", "chore: add workflow")

    with pytest.raises(PublishRefusedError, match="workflow"):
        publish_branch(
            _target(stage_repo, base, base), clone_path, default_branch=default, before_push=_none
        )


def test_publish_branch_raises_head_moved_when_remote_advances_after_fetch(
    stage_repo: StageRepo, real_git: ProcessFake, tmp_path: Path
) -> None:
    """When `origin/<branch>` moves between the bounded fetch+rebase and push, `publish_branch`
    raises `HeadMovedError` so the caller reports `FailureClass.HEAD_MOVED`."""
    clone_path, default, base = _setup_branch(stage_repo, tmp_path)
    (clone_path / "feature.txt").write_text("agent update\n", encoding="utf-8")
    run_git(clone_path, "add", "feature.txt")
    run_git(clone_path, "commit", "-q", "-m", "fix: agent update")

    def move_remote_branch(_tree: NewTree) -> None:
        stage_repo.git("switch", "-q", BRANCH)
        (stage_repo.clone / "concurrent.txt").write_text("other writer\n", encoding="utf-8")
        stage_repo.git("add", "concurrent.txt")
        stage_repo.git("commit", "-q", "-m", "fix: concurrent commit")
        stage_repo.git("push", "-q", "origin", BRANCH)

    with pytest.raises(HeadMovedError, match="head moved"):
        publish_branch(
            _target(stage_repo, base, base),
            clone_path,
            default_branch=default,
            before_push=move_remote_branch,
        )


def test_publish_branch_handles_missing_clone_equal_tree_empty_diff_and_rebase_conflict(
    stage_repo: StageRepo, real_git: ProcessFake, tmp_path: Path
) -> None:
    """Cover missing clone directory, unchanged remote tree, zero commits ahead, and rebase
    conflict abort (#11068)."""
    clone_path, default, base = _setup_branch(stage_repo, tmp_path)

    with pytest.raises(PublishRefusedError, match="missing"):
        publish_branch(
            _target(stage_repo, base, base),
            tmp_path / "does-not-exist",
            default_branch=default,
            before_push=_none,
        )

    # Identical remote tree returns remote tip without pushing.
    remote_tip = stage_repo.origin_git("rev-parse", BRANCH)
    same = publish_branch(
        _target(stage_repo, base, base),
        clone_path,
        default_branch=default,
        before_push=_none,
    )
    assert same is not None
    assert same.commit == remote_tip

    # Conflicting update on default branch aborts rebase and raises PublishRefusedError.
    stage_repo.git("switch", "-q", default)
    (stage_repo.clone / "feature.txt").write_text("conflicting main\n", encoding="utf-8")
    stage_repo.git("add", "feature.txt")
    stage_repo.git("commit", "-q", "-m", "chore: conflicting main change")
    stage_repo.git("push", "-q", "origin", default)
    with pytest.raises(PublishRefusedError, match="Rebase onto"):
        publish_branch(
            _target(stage_repo, base, base),
            clone_path,
            default_branch=default,
            before_push=_none,
        )

    # Branch at default tip (0 commits ahead) returns None.
    new_default = stage_repo.origin_git("rev-parse", default)
    run_git(clone_path, "fetch", "-q", "origin", default)
    run_git(clone_path, "reset", "-q", "--hard", new_default)
    assert (
        publish_branch(
            _target(stage_repo, base, base),
            clone_path,
            default_branch=default,
            before_push=_none,
        )
        is None
    )


def _commit(clone: Path, message: str) -> None:
    run_git(clone, "add", "-A")
    run_git(clone, "commit", "-q", "-m", message)


def _brain_kept(clone: Path) -> None:
    (clone / ".brain").mkdir()
    (clone / ".brain" / "notes.md").write_text("A text of the agent.\n", encoding="utf-8")
    _commit(clone, "chore: notes")


def _brain_deleted(clone: Path) -> None:
    _brain_kept(clone)
    run_git(clone, "rm", "-q", "-r", ".brain")
    _commit(clone, "chore: no notes")


def _brain_on_a_side_branch(clone: Path) -> None:
    """The merge holds no such file, and the history of its first parent shows none."""
    run_git(clone, "switch", "-q", "-c", "side", "HEAD^")
    _brain_deleted(clone)
    run_git(clone, "switch", "-q", BRANCH)
    run_git(clone, "merge", "-q", "--no-ff", "-m", "chore: merge my notes", "side")


@pytest.mark.parametrize(
    "hold",
    [_brain_kept, _brain_deleted, _brain_on_a_side_branch],
    ids=["kept", "deleted-later", "deleted-before-a-merge"],
)
def test_publish_branch_refuses_each_commit_that_touches_the_brain_folder(
    stage_repo: StageRepo,
    real_git: ProcessFake,
    tmp_path: Path,
    hold: Callable[[Path], None],
) -> None:
    """A push gives every commit to each reader of the branch, so a file that a later commit deletes
    is still public. The reason names the path or the commit, never the text (#9695)."""
    clone_path, default, base = _setup_branch(stage_repo, tmp_path)
    (clone_path / "feature.txt").write_text("updated\n", encoding="utf-8")
    _commit(clone_path, "fix: update feature")
    hold(clone_path)
    before = stage_repo.origin_git("rev-parse", BRANCH)

    with pytest.raises(PublishRefusedError, match="project brain") as refused:
        publish_branch(
            _target(stage_repo, base, base), clone_path, default_branch=default, before_push=_none
        )

    cause = r"`\.brain/notes\.md` is a file" if hold is _brain_kept else r"commit [0-9a-f]{7,} "
    assert re.search(cause, str(refused.value)) is not None
    assert "A text of the agent" not in str(refused.value)
    assert stage_repo.origin_git("rev-parse", BRANCH) == before
