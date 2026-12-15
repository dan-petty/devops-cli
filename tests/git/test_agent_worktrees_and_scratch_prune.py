"""Tests for merged branch deletion, ancestor detection, scratch aging, and root-file hook (#9999)."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from devops_cli.git.worktree_inventory import inventory_worktrees, prune_worktrees
from devops_cli.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]
ORIGIN_URL = "https://github.com/example-org/app.git"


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


def _init_repo(tmp_path: Path) -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "remote", "add", "origin", ORIGIN_URL)
    (repo / ".gitignore").write_text(".data/\nignored.tmp\n", encoding="utf-8")
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    _git(repo, "add", ".gitignore", "README.md")
    _git(repo, "commit", "-m", "init")
    head = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/origin/main", head)
    managed = repo / ".data" / "agent" / "worktrees"
    managed.mkdir(parents=True)
    return repo, managed


def _branches(repo: Path) -> set[str]:
    out = _git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads")
    return {line.strip() for line in out.splitlines() if line.strip()}


def _add_wt(repo: Path, path: Path, branch: str, *, extra_commit: bool = False) -> str:
    _git(repo, "worktree", "add", "-b", branch, str(path), "origin/main")
    if extra_commit:
        (path / f"{branch.replace('/', '_')}.txt").write_text("work\n", encoding="utf-8")
        _git(path, "add", ".")
        _git(path, "commit", "-m", f"commit on {branch}")
    return _git(path, "rev-parse", "HEAD")


def test_prune_removes_ancestor_merged_worktree_and_branch_keeping_unmerged_and_dirty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Merged ancestor worktree and branch go; unmerged and dirty worktrees and branches stay."""
    repo, managed = _init_repo(tmp_path)
    wt_merged = managed / "w-merged"
    wt_unmerged = managed / "w-unmerged"
    wt_dirty = managed / "w-dirty"

    merged_tip = _add_wt(repo, wt_merged, "feat/1-merged", extra_commit=True)
    # Advance origin/main so merged_tip is an ancestor of origin/main
    _git(repo, "merge", "--ff-only", merged_tip)
    _git(repo, "update-ref", "refs/remotes/origin/main", _git(repo, "rev-parse", "HEAD"))

    _add_wt(repo, wt_unmerged, "feat/2-unmerged", extra_commit=True)
    _add_wt(repo, wt_dirty, "feat/3-dirty", extra_commit=False)
    (wt_dirty / "README.md").write_text("dirty\n", encoding="utf-8")

    monkeypatch.setattr(
        "devops_cli.git.worktree_inventory.merged_pull_of_commit",
        lambda *_a, **_kw: None,
    )
    entries = inventory_worktrees(repo)
    report = prune_worktrees(
        repo,
        entries,
        repo="example-org/app",
        managed_root=managed.resolve(),
        confirm=True,
    )

    branches = _branches(repo)
    assert (
        report.removed_count,
        wt_merged.exists(),
        "feat/1-merged" in branches,
        wt_unmerged.exists(),
        "feat/2-unmerged" in branches,
        wt_dirty.exists(),
        "feat/3-dirty" in branches,
    ) == (1, False, False, True, True, True, True)


def test_prune_removes_squash_merged_worktree_and_branch_by_merged_pull(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Squash-merged worktree tip not on origin/main is removed with its branch via PR #42."""
    repo, managed = _init_repo(tmp_path)
    wt_squash = managed / "w-squash"
    squash_tip = _add_wt(repo, wt_squash, "fix/42-squash", extra_commit=True)

    monkeypatch.setattr(
        "devops_cli.git.worktree_inventory.merged_pull_of_commit",
        lambda _repo, tip, **_kw: 42 if tip == squash_tip else None,
    )
    entries = inventory_worktrees(repo)
    preview = prune_worktrees(
        repo, entries, repo="example-org/app", managed_root=managed.resolve(), confirm=False
    )
    preview_item = next(i for i in preview.items if Path(i.path).resolve() == wt_squash.resolve())
    assert preview_item.status == "would remove"
    assert preview_item.reason is not None
    assert "#42" in preview_item.reason

    report = prune_worktrees(
        repo, entries, repo="example-org/app", managed_root=managed.resolve(), confirm=True
    )
    assert (report.removed_count, wt_squash.exists(), "fix/42-squash" in _branches(repo)) == (
        1,
        False,
        False,
    )


def test_prune_keeps_locked_and_unmerged_worktrees_and_branches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Locked and unmerged worktrees stay with their branches and clear refusal reasons."""
    repo, managed = _init_repo(tmp_path)
    wt_locked = managed / "w-locked"
    wt_unmerged = managed / "w-unmerged"
    _add_wt(repo, wt_locked, "feat/10-locked", extra_commit=False)
    _git(repo, "worktree", "lock", str(wt_locked))
    _add_wt(repo, wt_unmerged, "feat/11-unmerged", extra_commit=True)

    monkeypatch.setattr(
        "devops_cli.git.worktree_inventory.merged_pull_of_commit",
        lambda *_a, **_kw: None,
    )
    report = prune_worktrees(
        repo,
        inventory_worktrees(repo),
        repo="example-org/app",
        managed_root=managed.resolve(),
        confirm=True,
    )

    by_name = {Path(item.path).name: item for item in report.items}
    branches = _branches(repo)
    assert (
        wt_locked.exists(),
        "feat/10-locked" in branches,
        by_name["w-locked"].status,
        "locked" in (by_name["w-locked"].reason or ""),
        wt_unmerged.exists(),
        "feat/11-unmerged" in branches,
        by_name["w-unmerged"].status,
        by_name["w-unmerged"].reason,
    ) == (
        True,
        True,
        "refused",
        True,
        True,
        True,
        "refused",
        "no merged pull request has this commit as its head",
    )


def test_prune_refuses_merged_worktree_outside_managed_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A merged worktree outside `.data/agent/worktrees` is refused and kept."""
    repo, managed = _init_repo(tmp_path)
    outside = tmp_path / "outside-wt"
    _add_wt(repo, outside, "feat/99-outside", extra_commit=False)

    monkeypatch.setattr(
        "devops_cli.git.worktree_inventory.merged_pull_of_commit",
        lambda *_a, **_kw: 99,
    )
    report = prune_worktrees(
        repo,
        inventory_worktrees(repo),
        repo="example-org/app",
        managed_root=managed.resolve(),
        confirm=True,
    )
    outside_item = next(i for i in report.items if Path(i.path).resolve() == outside.resolve())
    assert (
        outside.exists(),
        "feat/99-outside" in _branches(repo),
        outside_item.status,
        str(managed.resolve()) in (outside_item.reason or ""),
    ) == (True, True, "refused", True)


def test_prune_cli_preview_and_scratch_dry_run_and_confirm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI preview prints worktree size without removing; `--dry-run` and `--confirm` age out
    `.data/agent/scratch` older than `--scratch-max-age` while keeping young and sibling entries."""
    repo, managed = _init_repo(tmp_path)
    from devops_cli.config.settings import reset_settings_cache

    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(repo / ".data"))
    reset_settings_cache()
    wt_merged = managed / "w-preview"
    tip = _add_wt(repo, wt_merged, "feat/42-preview", extra_commit=True)
    monkeypatch.setattr(
        "devops_cli.git.worktree_inventory.merged_pull_of_commit",
        lambda _repo, sha, **_kw: 42 if sha == tip else None,
    )

    scratch = repo / ".data" / "agent" / "scratch"
    scratch.mkdir(parents=True)
    old_file = scratch / "old_dump.log"
    old_file.write_bytes(b"x" * 2048)
    old_ts = time.time() - (30 * 86400)
    os.utime(old_file, (old_ts, old_ts))

    young_file = scratch / "fresh.log"
    young_file.write_text("recent\n", encoding="utf-8")

    sibling = repo / ".data" / "agent" / "keep.txt"
    sibling.write_text("sibling\n", encoding="utf-8")
    os.utime(sibling, (old_ts, old_ts))

    runner = CliRunner()

    # Preview without --confirm reads GitHub, prints path and size, leaves worktree & branch intact
    preview = runner.invoke(app, ["repos", "worktrees", "prune", "-r", str(repo)])
    assert preview.exit_code == 0, preview.output
    assert str(wt_merged.resolve()) in preview.output
    assert "B" in preview.output
    assert wt_merged.exists()
    assert "feat/42-preview" in _branches(repo)

    # Dry-run lists old scratch entry with size and changes nothing
    dry = runner.invoke(
        app,
        ["repos", "worktrees", "prune", "-r", str(repo), "--dry-run", "--scratch-max-age", "14d"],
    )
    assert dry.exit_code == 0, dry.output
    assert str(old_file.resolve()) in dry.output
    assert "2.0 KB" in dry.output or "2048" in dry.output
    assert old_file.exists()
    assert young_file.exists()
    assert sibling.exists()

    # Confirm removes old scratch entry and merged worktree+branch, keeps young & sibling
    confirmed = runner.invoke(
        app,
        ["repos", "worktrees", "prune", "-r", str(repo), "--confirm", "--scratch-max-age", "14d"],
    )
    assert confirmed.exit_code == 0, confirmed.output
    assert (
        old_file.exists(),
        young_file.exists(),
        sibling.exists(),
        wt_merged.exists(),
        "feat/42-preview" in _branches(repo),
    ) == (False, True, True, False, False)


@pytest.mark.live("sh")
def test_root_untracked_files_hook_fails_on_planted_root_file_and_passes_when_moved(
    tmp_path: Path,
) -> None:
    """`.pre-commit-config.yaml` hook `root-untracked-files` rejects untracked root files,
    ignores gitignored files, and passes once moved under `.data/agent/scratch/` (#9999)."""
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks: dict[str, dict[str, Any]] = {
        hook["id"]: hook for repo in config["repos"] for hook in repo["hooks"]
    }
    assert "root-untracked-files" in hooks
    hook = hooks["root-untracked-files"]
    script = hook["args"][0]

    repo, _ = _init_repo(tmp_path)
    (repo / "ignored.tmp").write_text("ignored\n", encoding="utf-8")
    probe = repo / "root_probe.txt"
    probe.write_text("stray\n", encoding="utf-8")

    failed = subprocess.run(
        ["sh", "-c", script], cwd=repo, capture_output=True, text=True, check=False
    )
    assert failed.returncode == 1
    assert "root_probe.txt" in failed.stdout
    assert "ignored.tmp" not in failed.stdout

    scratch = repo / ".data" / "agent" / "scratch"
    scratch.mkdir(parents=True)
    probe.rename(scratch / "root_probe.txt")

    passed = subprocess.run(
        ["sh", "-c", script], cwd=repo, capture_output=True, text=True, check=False
    )
    assert passed.returncode == 0, passed.stdout + passed.stderr


def test_parse_scratch_max_age_and_directory_and_error_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`parse_scratch_max_age`, directory removal, OSError reporting, and guard paths (#9999)."""
    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.git import agent_scratch
    from devops_cli.git.worktree_inventory import (
        _delete_worktree_branch,
        _is_ancestor_of_origin_main,
    )

    with pytest.raises(ValidationError, match="Invalid --scratch-max-age"):
        agent_scratch.parse_scratch_max_age("bad")
    with pytest.raises(ValidationError, match="greater than zero"):
        agent_scratch.parse_scratch_max_age("0d")

    assert _is_ancestor_of_origin_main(tmp_path, "") is False
    _delete_worktree_branch(tmp_path, None)
    _delete_worktree_branch(tmp_path, "refs/heads/main")

    # Directory inside scratch is measured and deleted when old
    scratch = tmp_path / ".data" / "agent" / "scratch"
    old_dir = scratch / "old_dir"
    old_dir.mkdir(parents=True)
    (old_dir / "a.bin").write_bytes(b"z" * 128)
    old_ts = time.time() - 20 * 86400
    os.utime(old_dir, (old_ts, old_ts))

    items = agent_scratch.prune_scratch(
        tmp_path, max_age_seconds=7 * 86400, age_label="7d", confirm=True
    )
    assert (len(items), items[0].status, items[0].size_bytes, old_dir.exists()) == (
        1,
        "removed",
        128,
        False,
    )

    # Removal failure is captured as status="failed"
    fail_file = scratch / "locked.log"
    fail_file.write_text("x", encoding="utf-8")
    os.utime(fail_file, (old_ts, old_ts))
    monkeypatch.setattr(
        agent_scratch.os,
        "unlink",
        lambda _p: (_ for _ in ()).throw(PermissionError("denied")),
    )
    failed = agent_scratch.prune_scratch(
        tmp_path, max_age_seconds=7 * 86400, age_label="7d", confirm=True
    )
    assert (len(failed), failed[0].status, "denied" in (failed[0].reason or "")) == (
        1,
        "failed",
        True,
    )
