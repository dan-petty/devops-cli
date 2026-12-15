"""Clean merged and squash-merged local branches whose upstream is gone (#9998)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, Field

from devops_cli.core import clock
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import get_repo_origin_name
from devops_cli.git.operations import current_branch, delete_merged_branches

_BACKUP_PREFIXES: Final = ("backup/", "bak/", "stale/")
_BACKUP_TOKENS: Final = ("backup", "bak", "stale")
_CONFIG_REMOVE_ATTEMPTS: Final = 3
_LOCK_RETRY_DELAY_SECONDS: Final = 0.2
_PROTECTED_BRANCHES: Final = frozenset({"main", "master"})

MergedPullChecker = Callable[[str, str, str], int | None]


class BranchCleanOutcome(BaseModel):
    """Result for one branch inspected by `clean_branches`."""

    branch: str
    status: Literal["deleted", "would delete", "kept", "failed"]
    reason: str = ""


class BranchCleanReport(BaseModel):
    """Outcomes and config-section warnings for one repository."""

    outcomes: list[BranchCleanOutcome] = Field(default_factory=list)
    config_warnings: list[str] = Field(default_factory=list)


def is_backup_branch(name: str) -> bool:
    """True when `name` looks like a backup or stale branch (`backup/`, `bak/`, `stale`)."""
    lower = name.casefold()
    if any(lower.startswith(prefix) for prefix in _BACKUP_PREFIXES):
        return True
    parts = [part for seg in lower.split("/") for part in seg.replace("_", "-").split("-") if part]
    return any(part in _BACKUP_TOKENS for part in parts)


def merged_pull_for_branch(repo: str, branch: str, sha: str) -> int | None:
    """Return the merged pull request number whose head matches `sha` and `branch`, or None."""
    from devops_cli.github.session import get_github_session

    client = get_github_session().client
    for pull in client.get_commit_pulls(repo, sha):
        if pull.merged_at is None or pull.head_sha != sha:
            continue
        if pull.head_ref and pull.head_ref != branch:
            continue
        return pull.number
    return None


def _worktree_branches(repo_dir: Path) -> set[str]:
    proc = run_subprocess(
        ["git", "-C", str(repo_dir), "worktree", "list", "--porcelain"],
        check=False,
        quiet=True,
        local_read=True,
    )
    if proc.returncode != 0:
        return set()
    held: set[str] = set()
    for line in (proc.stdout or "").splitlines():
        if line.startswith("branch refs/heads/"):
            held.add(line.removeprefix("branch refs/heads/").strip())
    return held


def _gone_branches(repo_dir: Path) -> list[tuple[str, str, bool]]:
    """Return `(branch_name, head_sha, is_current)` for local branches with `[gone]` upstream."""
    proc = run_subprocess(
        [
            "git",
            "-C",
            str(repo_dir),
            "for-each-ref",
            "--format=%(refname:short)\t%(objectname)\t%(upstream:track)\t%(HEAD)",
            "refs/heads",
        ],
        check=False,
        quiet=True,
        local_read=True,
    )
    if proc.returncode != 0:
        return []
    found: list[tuple[str, str, bool]] = []
    for line in (proc.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        name, sha, track, head_mark = parts[0].strip(), parts[1].strip(), parts[2], parts[3].strip()
        if "[gone]" in track and name:
            found.append((name, sha, head_mark == "*"))
    return found


def _default_branch(repo_dir: Path) -> str | None:
    proc = run_subprocess(
        ["git", "-C", str(repo_dir), "for-each-ref", "--format=%(refname:short)", "refs/heads"],
        check=False,
        quiet=True,
        local_read=True,
    )
    if proc.returncode != 0:
        return None
    names = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
    for candidate in ("main", "master"):
        if candidate in names:
            return candidate
    return names[0] if names else None


def _is_ancestor(repo_dir: Path, sha: str, target: str) -> bool:
    if not sha or not target:
        return False
    proc = run_subprocess(
        ["git", "-C", str(repo_dir), "merge-base", "--is-ancestor", sha, target],
        check=False,
        quiet=True,
        local_read=True,
    )
    return proc.returncode == 0


def _remove_branch_config_section(repo_dir: Path, branch: str) -> str | None:
    """Remove `branch.<branch>` config section with retry on config lock; return warning on error."""
    section = f"branch.{branch}"
    last_err = ""
    for attempt in range(_CONFIG_REMOVE_ATTEMPTS):
        proc = run_subprocess(
            ["git", "-C", str(repo_dir), "config", "--remove-section", section],
            check=False,
            quiet=True,
        )
        stderr = (proc.stderr or "").strip()
        if proc.returncode == 0 or "no such section" in stderr.lower():
            return None
        last_err = stderr or f"exit status {proc.returncode}"
        if "lock" not in last_err.lower() or attempt + 1 >= _CONFIG_REMOVE_ATTEMPTS:
            break
        if _LOCK_RETRY_DELAY_SECONDS > 0:
            clock.sleep(_LOCK_RETRY_DELAY_SECONDS)
    return f"could not remove git config section `{section}`: {last_err}"


def _delete_squash_branch(repo_dir: Path, branch: str) -> tuple[bool, str]:
    proc = run_subprocess(
        ["git", "-C", str(repo_dir), "branch", "-D", "--", branch],
        check=False,
        quiet=True,
    )
    if proc.returncode == 0:
        return True, ""
    return False, (proc.stderr or "").strip() or f"exit status {proc.returncode}"


def _evaluate_gone_branch(
    repo_dir: Path,
    *,
    name: str,
    sha: str,
    is_current: bool,
    default: str | None,
    worktree_held: set[str],
    origin: str | None,
    checker: MergedPullChecker,
) -> tuple[bool, str]:
    """Return `(removable, reason)` for one `[gone]` local branch."""
    if is_current or name in worktree_held:
        return False, "worktree"
    if is_backup_branch(name):
        return False, "backup-name"
    if default and _is_ancestor(repo_dir, sha, default):
        return True, f"ancestor of {default}"
    if origin:
        pull_num = checker(origin, name, sha)
        if pull_num is not None:
            return True, f"merged pull request #{pull_num}"
    return False, "not-proven-merged"


def _apply_gone_branch(
    repo_dir: Path,
    *,
    name: str,
    removable: bool,
    reason: str,
    dry_run: bool,
) -> tuple[BranchCleanOutcome, str | None]:
    """Build the outcome (and optional config warning) for one evaluated `[gone]` branch."""
    if not removable:
        return BranchCleanOutcome(branch=name, status="kept", reason=reason), None
    if dry_run:
        return BranchCleanOutcome(branch=name, status="would delete", reason=reason), None
    ok, err = _delete_squash_branch(repo_dir, name)
    if not ok:
        return BranchCleanOutcome(branch=name, status="failed", reason=err), None
    return (
        BranchCleanOutcome(branch=name, status="deleted", reason=reason),
        _remove_branch_config_section(repo_dir, name),
    )


def clean_branches(
    repo_dir: Path,
    *,
    dry_run: bool = False,
    merged_pull_checker: MergedPullChecker | None = None,
) -> BranchCleanReport:
    """Clean merged local branches and proven squash-merged branches with `[gone]` upstreams."""
    outcomes: list[BranchCleanOutcome] = []
    config_warnings: list[str] = []

    merged_deleted = delete_merged_branches(repo_dir, dry_run=dry_run)
    handled: set[str] = set(merged_deleted)
    for branch in merged_deleted:
        outcomes.append(
            BranchCleanOutcome(
                branch=branch,
                status="would delete" if dry_run else "deleted",
                reason="merged",
            )
        )
        if not dry_run and (warning := _remove_branch_config_section(repo_dir, branch)):
            config_warnings.append(warning)

    gone = _gone_branches(repo_dir)
    if not gone:
        return BranchCleanReport(outcomes=outcomes, config_warnings=config_warnings)

    default = _default_branch(repo_dir)
    active_current = current_branch(repo_dir)
    worktree_held = _worktree_branches(repo_dir)
    origin = get_repo_origin_name(repo_dir)
    checker = merged_pull_checker or merged_pull_for_branch

    for name, sha, is_head in gone:
        if name in handled or name in _PROTECTED_BRANCHES or name == default:
            continue
        removable, reason = _evaluate_gone_branch(
            repo_dir,
            name=name,
            sha=sha,
            is_current=is_head or name == active_current,
            default=default,
            worktree_held=worktree_held,
            origin=origin,
            checker=checker,
        )
        outcome, warning = _apply_gone_branch(
            repo_dir, name=name, removable=removable, reason=reason, dry_run=dry_run
        )
        outcomes.append(outcome)
        if warning:
            config_warnings.append(warning)

    return BranchCleanReport(outcomes=outcomes, config_warnings=config_warnings)


__all__ = [
    "BranchCleanOutcome",
    "BranchCleanReport",
    "clean_branches",
    "is_backup_branch",
    "merged_pull_for_branch",
]
