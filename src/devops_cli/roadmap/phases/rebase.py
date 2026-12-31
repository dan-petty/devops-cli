"""The rebase of a phased step onto the tip of the default branch, as a developer makes it (#3702,
#6639, #6640).

The agent phases of implement, fix-checks and fix-conflict rebase the branch onto the tip of the
default branch that `prepare` recorded. At each conflict stop, deterministic rules settle generated
documents, `uv.lock`, and archive paths first with the side of the default branch (stage 2):
`git checkout --ours`, or `git rm` when deleted there, plus `uv lock` when `uv.lock` conflicts.
Any remaining unmerged files go to the shared model conflict resolver without GitHub credentials.
Each of them is a text with a numbered block at each conflict (`conflict_blocks.py`), and the model
gives back the blocks, so a small conflict in a long file needs a short reply (#12292).

A stop that neither the rules nor the model settle ends the rebase with its error and the reason,
and the rebase stays in progress: the caller aborts it and stops with the class `conflict`.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from pydantic_ai import Agent, capture_run_messages
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior
from pydantic_ai.settings import ModelSettings

from devops_cli.ai.client.models import AICredentialsError
from devops_cli.ai.client.structured import structured_output_type
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.commands import BIN_UV
from devops_cli.config.constants import (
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
from devops_cli.exceptions.ai import ModelRetry
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.agent_run import model_call_error, record_run_spend
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.phases.conflict_blocks import (
    ConflictedFile,
    ConflictResolution,
    conflicted_files,
    fill_blocks,
)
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

ConflictResolver = Callable[[Sequence[ConflictedFile], str], ConflictResolution]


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
    conflicts: Sequence[ConflictedFile],
    plan_scope: str,
    *,
    row: str = "fix_conflict",
    window: int | None = None,
) -> ConflictResolution:
    """Ask `model` for the text of each conflict block, with `plan_scope`. A reply whose blocks do
    not fit the files goes back to the model one time with the reason. A call that gives no usable
    reply gives an unresolved answer with its cause as the `reason`."""
    instructions = load_task_prompt(_CONFLICT_PROMPT)
    deadline = load_settings().roadmap.implement.request_timeout_seconds
    max_tokens = (window // CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE) if window else None
    settings = ModelSettings(
        **({"max_tokens": max_tokens} if max_tokens else {}),
        request_timeout=deadline,
    )
    from devops_cli.ai.models.gateway import gateway_retry_capabilities

    agent: Agent[None, ConflictResolution] = Agent(
        model,
        name="rebase",
        output_type=structured_output_type(ConflictResolution),
        instructions=instructions,
        model_settings=settings,
        capabilities=gateway_retry_capabilities(model),
        retries={"output": 1},
    )

    refused: list[str] = []

    @agent.output_validator
    def fits(resolution: ConflictResolution) -> ConflictResolution:
        if resolution.resolved:
            try:
                fill_blocks(conflicts, resolution)
            except ModelRetry as exc:
                refused.append(str(exc))
                raise
        return resolution

    payload = json.dumps(
        {
            "plan_scope": plan_scope,
            "conflicts": [file.request() for file in conflicts],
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
            return ConflictResolution(reason=str(error))
        except UnexpectedModelBehavior as exc:
            return ConflictResolution(reason=" ".join([exc.message, *refused[-1:]]))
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


def _write_files(path: Path, files: Mapping[str, str | None], *, operation: str) -> str | None:
    """Write each file of `files`, or delete it for None, and stage it with `git`. The name of a
    file that is a link or is not in the checkout, with nothing written, else None."""
    targets = {name: _safe_checkout_target(path, name) for name in files}
    for name, target in targets.items():
        if target is None:
            return name
    to_add = [name for name, text in files.items() if text is not None]
    to_rm = [name for name, text in files.items() if text is None]
    for name in to_add:
        target, text = targets[name], files[name]
        if target is not None and text is not None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8", "surrogateescape"))
    if to_rm:
        git(path, "--literal-pathspecs", "rm", "-q", "-f", "--", *to_rm, operation=operation)
    if to_add:
        git(path, "--literal-pathspecs", "add", "--", *to_add, operation=operation)
    return None


@dataclass(frozen=True)
class Settlement:
    """What `settle_stop` did with a stop: `taken` names the files whose side of the default branch
    settled a conflict, and `reason` says why the stop is not settled, or is empty."""

    taken: tuple[str, ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class RebaseEnd:
    """How a rebase ended. `started` is False when git refused to start it, as in a checkout that
    holds changes: no rebase is in progress then. `error` is the error of git when it refused to
    start, or of the stop that no rule or model settles, with the rebase still in progress. `stuck`
    says that git refused the `--continue` of a settled stop and left the rebase on the same commit,
    so `error` is that refusal. `reason` says why no rule and no model settled the stop. `taken`
    names the files whose side of the default branch settled a conflict."""

    started: bool = True
    error: GitOperationError | None = None
    stuck: bool = False
    taken: tuple[str, ...] = ()
    reason: str = ""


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
) -> Settlement:
    """Settle the stop of the rebase: rules run first for generated docs, `uv.lock`, and archive
    paths; remaining unmerged paths go to the model conflict resolver when provided."""
    from devops_cli.roadmap.steps.fix_conflict import is_lockfile_path

    texts = MESSAGES.roadmap
    stopped = unmerged(path, operation=operation)
    if not stopped:
        return Settlement(reason=texts.conflict_no_file)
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
            # git adds no path that the default branch deleted.
            if present := [name for name in rule_paths if os.path.lexists(path / name)]:
                git(path, "add", "--", *present, operation=operation)
        else:
            git(path, "add", "-A", operation=operation)
            return Settlement(taken=tuple(rule_paths))

    if resolver is None and model is not None:

        def resolver(conflicts: Sequence[ConflictedFile], scope: str) -> ConflictResolution:
            return resolve_stop_with_model(model, conflicts, scope, row=row, window=window)

    reason = _settle_by_blocks(path, remaining, resolver, issue, operation=operation)
    return Settlement(reason=reason) if reason else Settlement(taken=tuple(rule_paths))


def _settle_by_blocks(
    path: Path,
    names: Sequence[str],
    resolver: ConflictResolver | None,
    issue: int | None,
    *,
    operation: str,
) -> str:
    """Settle the files `names` with the text that `resolver` gives for each conflict block. Returns
    the reason when it does not settle them, else an empty text."""
    from devops_cli.roadmap.steps.fix_conflict import _RELEASE_PATHS

    texts = MESSAGES.roadmap
    if release := [name for name in names if name in _RELEASE_PATHS]:
        return texts.conflict_release_file.format(path=release[0])
    if resolver is None:
        return texts.conflict_no_model
    plan_scope = read_plan_scope(path, issue)
    try:
        conflicts = conflicted_files(path, names, operation=operation)
        with _without_github_credentials():
            resolution = resolver(conflicts, plan_scope)
        if not resolution.resolved:
            return resolution.reason or texts.conflict_no_reason
        refused = _write_files(path, fill_blocks(conflicts, resolution), operation=operation)
    except (GitOperationError, ModelRetry) as exc:
        return str(exc)
    return "" if refused is None else texts.conflict_file_refused.format(path=refused)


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
        if settled.reason:
            return RebaseEnd(error=stopped, taken=tuple(taken), reason=settled.reason)
        taken.update(dict.fromkeys(settled.taken))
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
    if ended.reason:
        reason += texts.implement_stop_rebase_unsettled.format(reason=mask_secrets(ended.reason))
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
    "ConflictResolver",
    "Generate",
    "RebaseEnd",
    "Rebased",
    "Settlement",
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
