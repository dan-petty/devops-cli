"""The git commands that the roadmap jobs run in a clone or in a worktree of it (#2654, #2665).

Each runs through the process runner in the process of the job, never in the shell of an agent,
so a job's credential (the helper of its git configuration) is the job's alone.
"""

from __future__ import annotations

from pathlib import Path

from devops_cli.config.constants import CONST_GIT_CLI
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import GitOperationError
from devops_cli.git.branch_authors import LOG_FORMAT, person_authors
from devops_cli.git.network import run_git_network
from devops_cli.git.worktree_inventory import git_message
from devops_cli.lang import MESSAGES
from devops_cli.security.sanitizer import mask_secrets


def git(cwd: Path, *args: str, operation: str) -> str:
    """The output of `git <args>` in `cwd`, stripped. A failure raises `GitOperationError` for
    `operation` with git's reason, credentials masked. A `fetch` or `ls-remote` has the limits and
    retries of `run_git_network` (#10637)."""
    argv = [CONST_GIT_CLI, "-C", str(cwd), *args]
    if args[:1] in (("fetch",), ("ls-remote",)):
        proc = run_git_network(argv, operation=operation)
    else:
        proc = run_subprocess(argv, check=False, quiet=True)
    if proc.returncode != 0:
        raise GitOperationError(
            MESSAGES.roadmap.git_failed.format(
                command=" ".join(args), reason=mask_secrets(git_message(proc))
            ),
            operation=operation,
        )
    return proc.stdout.strip()


def default_branch(source: Path, *, operation: str) -> str:
    """The default branch of the clone, from `refs/remotes/origin/HEAD`."""
    ref = git(source, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", operation=operation)
    return ref.removeprefix("origin/")


def remote_head_exists(source: Path, branch: str, *, operation: str) -> bool:
    """Whether `refs/heads/<branch>` exists on `origin`. Exit status 2 means no matching ref."""
    proc = run_git_network(
        [
            CONST_GIT_CLI,
            "-C",
            str(source),
            "ls-remote",
            "--exit-code",
            "--heads",
            "origin",
            f"refs/heads/{branch}",
        ],
        operation=operation,
    )
    if proc.returncode == 0:
        return True
    if proc.returncode == 2:
        return False
    raise GitOperationError(
        MESSAGES.roadmap.git_failed.format(
            command=f"ls-remote --exit-code --heads origin refs/heads/{branch}",
            reason=mask_secrets(git_message(proc)),
        ),
        operation=operation,
    )


def branch_authors(source: Path, branch: str, *, operation: str, fetch: bool = True) -> list[str]:
    """The author name of each commit that `origin/<branch>` holds past the default branch, after
    a fetch of the branch, except a clean merge (#3392). The name is what `worktrees add` reads
    when it takes a branch over. Without `fetch`, it reads the branch of the last fetch (#11129)."""
    if fetch:
        git(source, "fetch", "-q", "origin", branch, operation=operation)
    default = default_branch(source, operation=operation)
    log = git(source, "log", LOG_FORMAT, f"origin/{default}..origin/{branch}", operation=operation)
    return person_authors([CONST_GIT_CLI, "-C", str(source)], log)
