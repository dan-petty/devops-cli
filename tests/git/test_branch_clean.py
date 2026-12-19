"""Tests for cleaning squash-merged local branches with gone upstreams (#9998)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from devops_cli.commands.branches import app as branches_app
from devops_cli.git.branch_clean import clean_branches
from tests.support.fakes.process import ProcessAnswer

pytestmark = pytest.mark.live("git")


def _git(repo: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return proc.stdout.strip()


def _branches(repo: Path) -> set[str]:
    out = _git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads")
    return {line.strip() for line in out.splitlines() if line.strip()}


def _has_branch_config(repo: Path, name: str) -> bool:
    proc = subprocess.run(
        ["git", "-C", str(repo), "config", "--get-regexp", f"^branch\\.{name}\\."],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0 and bool(proc.stdout.strip())


def _setup_repo_with_gone_branches(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    bare = tmp_path / "example-org" / "app.git"
    bare.mkdir(parents=True)
    _git(bare, "init", "--bare", "-b", "main")

    repo = tmp_path / "workspace" / "group" / "app"
    repo.parent.mkdir(parents=True)
    _git(repo.parent, "clone", str(bare), "app")
    (repo / "README.md").write_text("init\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")
    _git(repo, "push", "-u", "origin", "main")

    tips: dict[str, str] = {}
    for branch in (
        "feat/1-squash",
        "feat/2-unmerged",
        "feat/3-worktree",
        "backup/old-work",
        "bak/snap",
        "feat/stale-save",
    ):
        _git(repo, "checkout", "-b", branch, "main")
        (repo / f"{branch.replace('/', '_')}.txt").write_text(f"{branch}\n", encoding="utf-8")
        _git(repo, "add", ".")
        _git(repo, "commit", "-m", f"work on {branch}")
        _git(repo, "push", "-u", "origin", branch)
        tips[branch] = _git(repo, "rev-parse", "HEAD")

    _git(repo, "checkout", "main")
    # Delete all remote branches so upstreams become [gone]
    for branch in tips:
        _git(bare, "branch", "-D", branch)
    _git(repo, "fetch", "--prune", "origin")

    # Check out feat/3-worktree in a linked worktree
    wt = tmp_path / "wt-3"
    _git(repo, "worktree", "add", str(wt), "feat/3-worktree")
    return repo, tips


def test_clean_branches_removes_squash_merged_gone_branch_and_keeps_unmerged_worktree_and_backup(
    tmp_path: Path,
) -> None:
    """Squash-merged gone branch and its config section are removed; unmerged, worktree, and
    backup-named gone branches are kept with clear reasons (#9998)."""
    repo, tips = _setup_repo_with_gone_branches(tmp_path)
    checked: list[tuple[str, str]] = []

    def _checker(_repo: str, branch: str, sha: str) -> int | None:
        checked.append((branch, sha))
        if branch == "feat/1-squash" and sha == tips["feat/1-squash"]:
            return 42
        return None

    dry_report = clean_branches(repo, dry_run=True, merged_pull_checker=_checker)
    dry_by_branch = {o.branch: (o.status, o.reason) for o in dry_report.outcomes}
    assert dry_by_branch["feat/1-squash"][0] == "would delete"
    assert dry_by_branch["feat/2-unmerged"] == ("kept", "not-proven-merged")
    assert dry_by_branch["feat/3-worktree"] == ("kept", "worktree")
    assert dry_by_branch["backup/old-work"] == ("kept", "backup-name")
    assert dry_by_branch["bak/snap"] == ("kept", "backup-name")
    assert dry_by_branch["feat/stale-save"] == ("kept", "backup-name")
    # Backup-looking branches are skipped without querying GitHub
    assert all(b not in {"backup/old-work", "bak/snap", "feat/stale-save"} for b, _ in checked)
    assert "feat/1-squash" in _branches(repo)

    real_report = clean_branches(repo, dry_run=False, merged_pull_checker=_checker)
    real_by_branch = {o.branch: (o.status, o.reason) for o in real_report.outcomes}
    branches_after = _branches(repo)
    assert (
        real_by_branch["feat/1-squash"][0],
        "feat/1-squash" in branches_after,
        _has_branch_config(repo, "feat/1-squash"),
        "feat/2-unmerged" in branches_after,
        "feat/3-worktree" in branches_after,
        "backup/old-work" in branches_after,
        "bak/snap" in branches_after,
        "feat/stale-save" in branches_after,
        real_report.config_warnings,
    ) == ("deleted", False, False, True, True, True, True, True, [])


def test_clean_branches_reports_persistent_config_lock_after_retries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When `git config --remove-section` stays locked across retries, the warning is reported."""
    from devops_cli.git import branch_clean

    calls: list[list[str]] = []

    def _fake_run(cmd: list[str], **_kwargs: object) -> ProcessAnswer:
        calls.append(cmd)
        return ProcessAnswer(
            returncode=255,
            stderr="error: could not lock config file .git/config: File exists",
        )

    monkeypatch.setattr(branch_clean, "run_subprocess", _fake_run)
    monkeypatch.setattr(branch_clean, "_LOCK_RETRY_DELAY_SECONDS", 0.0)

    warning = branch_clean._remove_branch_config_section(tmp_path, "feat/1-squash")
    assert warning is not None
    assert "branch.feat/1-squash" in warning
    assert "lock" in warning.lower()
    assert len(calls) == branch_clean._CONFIG_REMOVE_ATTEMPTS


def test_branches_clean_cli_prints_deleted_and_kept_reasons(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`devops branches clean` prints deleted/would-delete lines and kept reasons (#9998)."""
    repo, tips = _setup_repo_with_gone_branches(tmp_path)
    monkeypatch.setattr(
        "devops_cli.git.branch_clean.merged_pull_for_branch",
        lambda _repo, branch, sha: (
            42 if branch == "feat/1-squash" and sha == tips["feat/1-squash"] else None
        ),
    )

    runner = CliRunner()
    base = repo.parent.parent
    dry = runner.invoke(branches_app, ["clean", "--dry-run", "--base-dir", str(base)])
    assert dry.exit_code == 0, dry.output
    assert "would delete" in dry.output
    assert "feat/1-squash" in dry.output
    assert "not-proven-merged" in dry.output
    assert "worktree" in dry.output
    assert "backup-name" in dry.output

    real = runner.invoke(branches_app, ["clean", "--base-dir", str(base)])
    assert real.exit_code == 0, real.output
    assert "deleted" in real.output
    assert "feat/1-squash" in real.output
    assert "feat/1-squash" not in _branches(repo)


def test_merged_pull_for_branch_matches_merged_head_sha_and_ref(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`merged_pull_for_branch` accepts only merged PRs matching both head SHA and branch ref."""
    from types import SimpleNamespace

    from devops_cli.git.branch_clean import merged_pull_for_branch
    from devops_cli.github.client import CommitPull

    pulls = [
        CommitPull(number=10, merged_at=None, head_sha="aaa", head_ref="feat/x"),
        CommitPull(number=11, merged_at="2026-12-14T00:00:00Z", head_sha="aaa", head_ref="other"),
        CommitPull(number=12, merged_at="2026-12-14T00:00:00Z", head_sha="aaa", head_ref="feat/x"),
    ]
    fake_session = SimpleNamespace(
        client=SimpleNamespace(get_commit_pulls=lambda _repo, _sha: pulls)
    )
    monkeypatch.setattr("devops_cli.github.session.get_github_session", lambda: fake_session)

    assert merged_pull_for_branch("example-org/app", "feat/x", "aaa") == 12
    assert merged_pull_for_branch("example-org/app", "feat/missing", "aaa") is None
