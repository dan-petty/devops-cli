"""The rebase of a phased step onto the tip of the default branch, as a developer makes it (#3702,
#6639).

The agent phases of implement, fix-checks and fix-conflict rebase the branch onto the tip of the
default branch that `prepare` recorded. A conflict only in the generated documents and `uv.lock`
is settled with the side of the default branch, stage 2 of the index: `git checkout --ours`, or
`git rm` for a file that the default branch deleted. `uv lock` then runs again. No generator of the
repository runs: `RebaseEnd.taken` names the files of the default branch, so an agent can make them
again.

A stop that no rule settles ends the rebase with its error, and the rebase stays in progress: the
caller aborts it and stops with the class `conflict`.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from devops_cli.config.commands import BIN_UV
from devops_cli.config.constants import (
    CONST_GIT_NO_EDITOR_CONFIG,
    CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS,
    CONST_ROADMAP_IMPLEMENT_REASON_PATHS,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import DevOpsCLIError, GitOperationError, RoadmapImplementError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.clone_git import git
from devops_cli.security.sanitizer import mask_secrets

# Runs a program in the checkout, and raises when it fails or runs out of time.
Generate = Callable[[Sequence[str]], None]


@dataclass(frozen=True)
class RebaseEnd:
    """How a rebase ended. `started` is False when git refused to start it, as in a checkout that
    holds changes: no rebase is in progress then. `error` is the error of git when it refused to
    start, or of the stop that no rule settles, with the rebase still in progress. `stuck` says
    that git refused the `--continue` of a settled stop and left the rebase on the same commit, so
    `error` is that refusal. `taken` names the files whose side of the default branch settled a
    conflict."""

    started: bool = True
    error: GitOperationError | None = None
    stuck: bool = False
    taken: tuple[str, ...] = ()


def unmerged(path: Path, *, operation: str) -> list[str]:
    """The paths that a stopped rebase left unmerged in the checkout `path`."""
    listed = git(path, "diff", "--name-only", "--diff-filter=U", "-z", operation=operation)
    return [name for name in listed.split("\0") if name]


def rebase_in_progress(path: Path, *, operation: str) -> bool:
    """Whether a rebase stopped in the checkout `path` and waits: git keeps the state of the rebase
    in the directory `rebase-merge`, or `rebase-apply` for the apply backend, until it ends. A
    rebase that git refused to start has neither."""
    names = git(
        path,
        "rev-parse",
        "--git-path",
        "rebase-merge",
        "--git-path",
        "rebase-apply",
        operation=operation,
    )
    return any((path / name).is_dir() for name in names.splitlines())


def settle_stop(path: Path, generate: Generate, *, operation: str) -> tuple[str, ...] | None:
    """Settle the stop of the rebase: the files that took the side of the default branch, or None
    when no rule settles the stop."""
    from devops_cli.roadmap.steps.fix_conflict import is_generated_docs_path, is_lockfile_path

    stopped = unmerged(path, operation=operation)
    if not stopped or not all(is_generated_docs_path(n) or is_lockfile_path(n) for n in stopped):
        return None
    # Take the side of the default branch, stage 2 of the index: a file that the default branch
    # deleted has no stage 2, so it goes.
    staged = git(path, "ls-files", "-u", "-z", "--", *stopped, operation=operation)
    ours = {entry.split("\t", 1)[1] for entry in staged.split("\0") if " 2\t" in entry}
    if gone := [name for name in stopped if name not in ours]:
        git(path, "rm", "-q", "--", *gone, operation=operation)
    if kept := [name for name in stopped if name in ours]:
        git(path, "checkout", "--ours", "--", *kept, operation=operation)
    if any(is_lockfile_path(name) for name in stopped):
        generate([BIN_UV, "lock"])
    git(path, "add", "-A", operation=operation)
    return tuple(stopped)


def rebase_onto(path: Path, onto: str, generate: Generate, *, operation: str) -> RebaseEnd:
    """Rebase the checkout `path` onto the commit `onto`, and settle each stop (`settle_stop`). It
    makes no network call: the clone holds `onto`. An error of `settle_stop` or of `generate`
    propagates with the rebase still in progress, so the caller aborts it."""
    try:
        git(path, "rebase", "--quiet", onto, operation=operation)
        return RebaseEnd()
    except GitOperationError as exc:
        if not rebase_in_progress(path, operation=operation):
            return RebaseEnd(started=False, error=exc)
        stopped = exc
    taken: dict[str, None] = {}
    while rebase_in_progress(path, operation=operation):
        settled = settle_stop(path, generate, operation=operation)
        if settled is None:
            return RebaseEnd(error=stopped, taken=tuple(taken))
        taken.update(dict.fromkeys(settled))
        at = _rebase_head(path, operation=operation)
        try:
            git(path, "-c", CONST_GIT_NO_EDITOR_CONFIG, "rebase", "--continue", operation=operation)
        except GitOperationError as exc:
            if _rebase_head(path, operation=operation) == at:
                # git refused to go on and stays on the same commit: no rule moves it on.
                return RebaseEnd(error=exc, stuck=True, taken=tuple(taken))
            stopped = exc
    return RebaseEnd(taken=tuple(taken))


def _rebase_head(path: Path, *, operation: str) -> str:
    """The commit that the rebase stopped on, or empty when it stopped on none."""
    try:
        return git(path, "rev-parse", "-q", "--verify", "REBASE_HEAD", operation=operation)
    except GitOperationError:
        return ""


@dataclass(frozen=True)
class Rebased:
    """What `rebase_or_abort` did: `taken` as `RebaseEnd` has it. A rebase that did not happen
    gives its `reason`, and `conflict` says that a conflict stopped it, which only a person or a
    later change settles."""

    taken: tuple[str, ...] = ()
    reason: str = ""
    conflict: bool = False


def _program(path: Path) -> Generate:
    """Run a program in the checkout `path`. Raises `RoadmapImplementError` when it fails or runs
    out of time."""
    limit = load_settings().roadmap.implement.command_timeout_seconds
    texts = MESSAGES.roadmap

    def run(argv: Sequence[str]) -> None:
        command = " ".join(argv)
        try:
            done = run_subprocess(list(argv), cwd=path, quiet=True, timeout=limit)
        except subprocess.TimeoutExpired as exc:
            reason = texts.agent_command_timeout.format(command=command, seconds=limit)
            raise RoadmapImplementError(reason) from exc
        if done.returncode != 0:
            output = mask_secrets(f"{done.stdout or ''}{done.stderr or ''}").strip()
            raise RoadmapImplementError(
                texts.implement_stop_program_failed.format(
                    command=command,
                    status=done.returncode,
                    output=output[-CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS:],
                )
            )

    return run


def _abort(path: Path, *, operation: str) -> None:
    if rebase_in_progress(path, operation=operation):
        git(path, "rebase", "--abort", operation=operation)


def rebase_or_abort(path: Path, onto: str, *, operation: str) -> Rebased:
    """Rebase the checkout `path` onto `onto` (`rebase_onto`). A rebase that does not end, also
    for a failed `uv lock`, is aborted, and the result names the cause and the conflicted files."""
    texts = MESSAGES.roadmap
    try:
        ended = rebase_onto(path, onto, _program(path), operation=operation)
    except DevOpsCLIError as exc:
        _abort(path, operation=operation)
        output = mask_secrets(str(exc))
        return Rebased(reason=texts.implement_stop_rebase.format(output=output), conflict=True)
    if not ended.started:
        output = mask_secrets(str(ended.error))
        return Rebased(reason=texts.implement_stop_rebase_not_started.format(output=output))
    if ended.error is None:
        return Rebased(taken=ended.taken)
    files = unmerged(path, operation=operation)[:CONST_ROADMAP_IMPLEMENT_REASON_PATHS]
    _abort(path, operation=operation)
    reason = texts.implement_stop_rebase.format(output=mask_secrets(str(ended.error)))
    if files:
        named = "\n".join(f"- {mask_secrets(name)}" for name in files)
        reason += texts.implement_stop_rebase_files.format(files=named)
    return Rebased(reason=reason, conflict=True)


def holds(path: Path, commit: str, tip: str, *, operation: str) -> bool:
    """Whether the history of `tip` holds `commit`: a branch at `tip` needs no rebase onto it."""
    try:
        git(path, "merge-base", "--is-ancestor", commit, tip, operation=operation)
    except GitOperationError:
        return False
    return True


__all__ = [
    "Generate",
    "RebaseEnd",
    "Rebased",
    "holds",
    "rebase_in_progress",
    "rebase_onto",
    "rebase_or_abort",
    "settle_stop",
    "unmerged",
]
