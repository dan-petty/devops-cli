"""The rebase of a phased step onto the tip of the default branch, as a developer makes it (#3702,
#6639, #6640).

The agent phases of implement, fix-checks and fix-conflict rebase the branch onto the tip of the
default branch that `prepare` recorded. At each conflict stop, deterministic rules settle generated
documents, `uv.lock`, and archive paths first with the side of the default branch (stage 2):
`git checkout --ours`, or `git rm` when deleted there, plus `uv lock` when `uv.lock` conflicts.
Any remaining unmerged files go to the shared model conflict resolver without GitHub credentials.

A stop that neither the rules nor the model settle ends the rebase with its error, and the rebase
stays in progress: the caller aborts it and stops with the class `conflict`.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, ConfigDict
from pydantic_ai import Agent, capture_run_messages
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior
from pydantic_ai.settings import ModelSettings

from devops_cli.ai.client.models import AICredentialsError
from devops_cli.ai.client.structured import StructuredReply, structured_output_type
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.commands import BIN_UV
from devops_cli.config.constants import (
    CONST_GIT_CLI,
    CONST_GIT_NO_EDITOR_CONFIG,
    CONST_OPENSPEC_ARCHIVE_DIR,
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS,
    CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE,
    CONST_ROADMAP_IMPLEMENT_REASON_PATHS,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import DevOpsCLIError, GitOperationError, RoadmapImplementError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.agent_run import model_call_error, record_run_spend
from devops_cli.roadmap.clone_git import git
from devops_cli.security.sanitizer import mask_secrets

# Runs a program in the checkout, and raises when it fails or runs out of time.
Generate = Callable[[Sequence[str]], None]

_CONFLICT_PROMPT: Final[str] = "roadmap_resolve_conflict.md"
_PLAN_SCOPE_CHARS: Final[int] = 12_000
_GITHUB_CREDENTIAL_ENV_VARS: Final[tuple[str, ...]] = (
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
    "DEVOPS_CLI_GITHUB_APP_PRIVATE_KEY",
)
_CONFLICT_MARKER_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?:<<<<<<< |=======\r?$|>>>>>>> )", re.M
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ConflictSide(_StrictModel):
    """The three index sides (`base`, `ours`=`onto`, `theirs`=branch commit) of one conflicted path."""

    path: str
    base: str | None = None
    ours: str | None = None
    theirs: str | None = None


class ResolvedConflictFile(_StrictModel, StructuredReply):
    """One resolved file returned by the model conflict resolver (`content=None` deletes it)."""

    path: str
    content: str | None = None


class ConflictResolution(_StrictModel, StructuredReply):
    """Structured answer from the shared model conflict resolver (#6640)."""

    resolved: bool = False
    files: tuple[ResolvedConflictFile, ...] = ()
    reason: str = ""


ConflictResolver = Callable[[Sequence[ConflictSide], str], ConflictResolution | None]


def is_archive_path(path: str) -> bool:
    """Whether `path` lies inside the immutable OpenSpec archive directory."""
    return path.startswith(f"{CONST_OPENSPEC_ARCHIVE_DIR}/")


@contextmanager
def _without_github_credentials() -> Iterator[None]:
    """Strip GitHub tokens and App keys from `os.environ` during the model conflict step (#6640)."""
    saved = {key: os.environ.pop(key) for key in _GITHUB_CREDENTIAL_ENV_VARS if key in os.environ}
    try:
        yield
    finally:
        os.environ.update(saved)


def _read_stage_text(path: Path, stage: int, rel: str) -> str | None:
    """Exact text of index stage `stage` (`1`=base, `2`=ours, `3`=theirs) for `rel`, or None."""
    proc = run_subprocess(
        [CONST_GIT_CLI, "-C", str(path), "show", f":{stage}:{rel}"],
        check=False,
        quiet=True,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout


def _find_change_dir(path: Path, issue: int | None) -> Path | None:
    """Locate the active or archived change folder for `issue`, if any."""
    if issue is None:
        return None
    active = sorted((path / CONST_OPENSPEC_CHANGES_DIR).glob(f"{issue}-*"))
    dirs = [entry for entry in active if entry.is_dir() and not entry.is_symlink()]
    if dirs:
        return dirs[0]
    archived = sorted((path / CONST_OPENSPEC_ARCHIVE_DIR).glob(f"*-{issue}-*"))
    dirs = [entry for entry in archived if entry.is_dir() and not entry.is_symlink()]
    return dirs[0] if dirs else None


def read_plan_scope(path: Path, issue: int | None) -> str:
    """Read the `proposal.md` and `tasks.md` plan scope from the change folder for `issue`."""
    change_dir = _find_change_dir(path, issue)
    if change_dir is None:
        return ""
    root = path.resolve()
    parts: list[str] = []
    for name in ("proposal.md", "tasks.md"):
        candidate = change_dir / name
        if candidate.is_symlink() or not candidate.is_file():
            continue
        if not candidate.resolve().is_relative_to(root):
            continue
        text = candidate.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            parts.append(f"## {name}\n{text}")
    joined = "\n\n".join(parts)
    return joined[:_PLAN_SCOPE_CHARS]


def resolve_stop_with_model(
    model: Any,
    conflicts: Sequence[ConflictSide],
    plan_scope: str,
    *,
    row: str = "fix_conflict",
    window: int | None = None,
) -> ConflictResolution | None:
    """Call `model` with each conflicted file's sides and `plan_scope` to resolve remaining stops."""
    instructions = load_task_prompt(_CONFLICT_PROMPT)
    deadline = load_settings().roadmap.implement.request_timeout_seconds
    max_tokens = (window // CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE) if window else None
    settings = ModelSettings(
        **({"max_tokens": max_tokens} if max_tokens else {}),
        request_timeout=deadline,
    )
    from devops_cli.ai.models.gateway import gateway_retry_capability

    retry_cap = gateway_retry_capability(model)
    agent: Agent[None, ConflictResolution] = Agent(
        model,
        name="rebase",
        output_type=structured_output_type(ConflictResolution),
        instructions=instructions,
        model_settings=settings,
        capabilities=[retry_cap] if retry_cap is not None else (),
    )
    payload = json.dumps(
        {
            "plan_scope": plan_scope,
            "conflicts": [side.model_dump() for side in conflicts],
        },
        ensure_ascii=False,
    )
    started = time.monotonic()
    with capture_run_messages() as messages:
        try:
            result = agent.run_sync(payload)
            return result.output
        except ModelAPIError as exc:
            error = model_call_error(exc, "The conflict resolver's")
            if isinstance(error, AICredentialsError):
                raise error from exc
            return None
        except UnexpectedModelBehavior:
            return None
        finally:
            record_run_spend(model, messages, time.monotonic() - started, stage=row)


def _safe_checkout_target(path: Path, rel: str) -> Path | None:
    """Resolve `rel` strictly inside checkout `path`, rejecting symlinks, `.git`, and traversal."""
    if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts or rel.startswith(".git/"):
        return None
    target = path / rel
    if target.is_symlink():
        return None
    root = path.resolve()
    resolved_parent = target.parent.resolve()
    if not resolved_parent.is_relative_to(root):
        return None
    return target


def _validated_resolution(
    expected: Sequence[str], resolution: ConflictResolution
) -> dict[str, str | None] | None:
    """Validate `resolution` covers `expected` cleanly with no conflict markers or release paths."""
    from devops_cli.roadmap.steps.fix_conflict import _RELEASE_PATHS

    if not resolution.resolved:
        return None
    expected_set = set(expected)
    by_path: dict[str, str | None] = {}
    for entry in resolution.files:
        if entry.path not in expected_set or entry.path in by_path or entry.path in _RELEASE_PATHS:
            return None
        if entry.content is not None and _CONFLICT_MARKER_RE.search(entry.content):
            return None
        by_path[entry.path] = entry.content
    return by_path if set(by_path) == expected_set else None


def _apply_resolution(
    path: Path, expected: Sequence[str], resolution: ConflictResolution, *, operation: str
) -> bool:
    """Validate and apply `resolution` for every path in `expected`, then stage with `git`."""
    by_path = _validated_resolution(expected, resolution)
    if by_path is None:
        return False
    targets = {rel: _safe_checkout_target(path, rel) for rel in by_path}
    if any(target is None for target in targets.values()):
        return False

    to_add: list[str] = []
    to_rm: list[str] = []
    for rel, content in by_path.items():
        target = targets[rel]
        if target is None:
            return False
        if content is None:
            to_rm.append(rel)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        to_add.append(rel)

    if to_rm:
        git(path, "rm", "-q", "-f", "--", *to_rm, operation=operation)
    if to_add:
        git(path, "add", "--", *to_add, operation=operation)
    return True


@dataclass(frozen=True)
class RebaseEnd:
    """How a rebase ended. `started` is False when git refused to start it, as in a checkout that
    holds changes: no rebase is in progress then. `error` is the error of git when it refused to
    start, or of the stop that no rule or model settles, with the rebase still in progress. `stuck`
    says that git refused the `--continue` of a settled stop and left the rebase on the same commit,
    so `error` is that refusal. `taken` names the files whose side of the default branch settled a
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


def is_rule_path(name: str) -> bool:
    """Whether tier 1 rules settle `name` with the default branch: generated docs, `uv.lock`, or
    an OpenSpec archive path."""
    from devops_cli.roadmap.steps.fix_conflict import is_generated_docs_path, is_lockfile_path

    return is_generated_docs_path(name) or is_lockfile_path(name) or is_archive_path(name)


def settle_stop(
    path: Path,
    generate: Generate,
    *,
    operation: str,
    model: Any = None,
    issue: int | None = None,
    resolver: ConflictResolver | None = None,
    row: str = "fix_conflict",
    window: int | None = None,
) -> tuple[str, ...] | None:
    """Settle the stop of the rebase: rules run first for generated docs, `uv.lock`, and archive
    paths; remaining unmerged paths go to the model conflict resolver when provided. Returns the
    `rule_paths` whose side of the default branch settled, `()` when settled solely by the model,
    or None when unsettled."""
    from devops_cli.roadmap.steps.fix_conflict import is_lockfile_path

    stopped = unmerged(path, operation=operation)
    if not stopped:
        return None
    rule_paths = [name for name in stopped if is_rule_path(name)]
    remaining = [name for name in stopped if name not in rule_paths]

    if rule_paths:
        # Take the side of the default branch, stage 2 of the index: a file that the default branch
        # deleted has no stage 2, so it goes.
        staged = git(path, "ls-files", "-u", "-z", "--", *rule_paths, operation=operation)
        ours = {entry.split("\t", 1)[1] for entry in staged.split("\0") if " 2\t" in entry}
        if gone := [name for name in rule_paths if name not in ours]:
            git(path, "rm", "-q", "--", *gone, operation=operation)
        if kept := [name for name in rule_paths if name in ours]:
            git(path, "checkout", "--ours", "--", *kept, operation=operation)
        if any(is_lockfile_path(name) for name in rule_paths):
            generate([BIN_UV, "lock"])
        if remaining:
            git(path, "add", "--", *rule_paths, operation=operation)
        else:
            git(path, "add", "-A", operation=operation)
            return tuple(rule_paths)

    if resolver is None and model is None:
        return None

    active_resolver: ConflictResolver = resolver or (
        lambda conflicts, scope: resolve_stop_with_model(
            model, conflicts, scope, row=row, window=window
        )
    )
    sides = tuple(
        ConflictSide(
            path=name,
            base=_read_stage_text(path, 1, name),
            ours=_read_stage_text(path, 2, name),
            theirs=_read_stage_text(path, 3, name),
        )
        for name in remaining
    )
    plan_scope = read_plan_scope(path, issue)
    with _without_github_credentials():
        resolution = active_resolver(sides, plan_scope)
    if resolution is None or not _apply_resolution(
        path, remaining, resolution, operation=operation
    ):
        return None
    return tuple(rule_paths)


def rebase_onto(
    path: Path,
    onto: str,
    generate: Generate,
    *,
    operation: str,
    model: Any = None,
    issue: int | None = None,
    resolver: ConflictResolver | None = None,
    row: str = "fix_conflict",
    window: int | None = None,
) -> RebaseEnd:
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
        settled = settle_stop(
            path,
            generate,
            operation=operation,
            model=model,
            issue=issue,
            resolver=resolver,
            row=row,
            window=window,
        )
        if settled is None:
            return RebaseEnd(error=stopped, taken=tuple(taken))
        taken.update(dict.fromkeys(settled))
        at = _rebase_head(path, operation=operation)
        try:
            git(path, "-c", CONST_GIT_NO_EDITOR_CONFIG, "rebase", "--continue", operation=operation)
        except GitOperationError as exc:
            if _rebase_head(path, operation=operation) == at:
                if not unmerged(path, operation=operation) and not git(
                    path, "diff", "--cached", "--name-only", operation=operation
                ):
                    git(path, "rebase", "--skip", operation=operation)
                    continue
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
    gives its `reason`, and `conflict` says that a conflict stopped it, which an agent or a later
    change settles."""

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


def rebase_or_abort(
    path: Path,
    onto: str,
    *,
    operation: str,
    model: Any = None,
    issue: int | None = None,
    resolver: ConflictResolver | None = None,
    row: str = "fix_conflict",
    window: int | None = None,
) -> Rebased:
    """Rebase the checkout `path` onto `onto` (`rebase_onto`). A rebase that does not end, also
    for a failed `uv lock`, is aborted, and the result names the cause and the conflicted files."""
    texts = MESSAGES.roadmap
    try:
        ended = rebase_onto(
            path,
            onto,
            _program(path),
            operation=operation,
            model=model,
            issue=issue,
            resolver=resolver,
            row=row,
            window=window,
        )
    except DevOpsCLIError as exc:
        if isinstance(exc, AICredentialsError):
            _abort(path, operation=operation)
            raise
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
    "ConflictResolution",
    "ConflictResolver",
    "ConflictSide",
    "Generate",
    "RebaseEnd",
    "Rebased",
    "ResolvedConflictFile",
    "holds",
    "is_archive_path",
    "read_plan_scope",
    "rebase_in_progress",
    "rebase_onto",
    "rebase_or_abort",
    "resolve_stop_with_model",
    "settle_stop",
    "unmerged",
]
