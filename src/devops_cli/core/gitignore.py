"""In-memory evaluation of git's ignore rules.

Ignore checks previously loaded only the repository root's `.gitignore` and, on a miss,
spawned `git check-ignore` for the file. A miss is the common case -- most files in a
repository are *not* ignored -- so the fast path was the rare one and the slow path ran per
file. Measured over this repository's own sources: 39.5 ms per tracked file, essentially
all of it process spawn.

Reading only the root file is also incorrect. Git consults a `.gitignore` in every
directory between the repository root and the file, plus `.git/info/exclude`, with deeper
files overriding shallower ones and `!` re-including. A nested rule was therefore invisible
to the in-memory path and could only ever be resolved by the subprocess.

This module implements the real rules against `pathspec`, which already provides git's
wildmatch semantics, so no ignore check needs a subprocess.

Reference: gitignore(5).
"""

from __future__ import annotations

import logging
import os
import os.path
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devops_cli.config.constants import (
    CONST_GIT_DIR_NAME,
    CONST_GIT_INFO_EXCLUDE_RELATIVE,
    CONST_GITIGNORE_FILENAME,
    CONST_GITIGNORE_PATTERN_STYLE,
)
from devops_cli.config.defaults import DEFAULT_GITIGNORE_REVALIDATE_SECONDS

logger = logging.getLogger(__name__)


def _load_patterns(path: Path | str) -> list[str]:
    """Read ignore patterns from a file, returning nothing when it cannot be read."""
    try:
        raw = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        logger.debug("Cannot read ignore file '%s': %s", path, exc)
        return []
    return [
        line for line in (raw_line.rstrip("\n") for raw_line in raw.splitlines()) if line.strip()
    ]


def _compile(patterns: list[str]) -> Any | None:
    """Compile ignore patterns, or return ``None`` when there are none."""
    if not patterns:
        return None
    import pathspec

    try:
        return pathspec.PathSpec.from_lines(CONST_GITIGNORE_PATTERN_STYLE, patterns)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Failed compiling ignore patterns as a list: %s", exc)
    valid_patterns: list[str] = []
    for pattern in patterns:
        try:
            # "gitignore", not the deprecated "gitwildmatch" alias; identical semantics.
            pathspec.PathSpec.from_lines(CONST_GITIGNORE_PATTERN_STYLE, [pattern])
        except Exception as exc:  # noqa: BLE001
            # One malformed pattern must not make the whole directory unevaluable.
            logger.debug("Skipping invalid ignore pattern %r: %s", pattern, exc)
            continue
        valid_patterns.append(pattern)
    if not valid_patterns:
        return None
    try:
        return pathspec.PathSpec.from_lines(CONST_GITIGNORE_PATTERN_STYLE, valid_patterns)
    except Exception as exc:  # noqa: BLE001
        # The engine can refuse the whole list even when each line compiles alone.
        logger.debug("Failed compiling ignore patterns: %s", exc)
        return None


@dataclass
class _CachedSpec:
    """One compiled ignore file, with enough state to revalidate it cheaply."""

    mtime: float
    spec: Any | None
    checked_at: float


@dataclass
class GitignoreIndex:
    """Evaluates git ignore rules for a repository without spawning git.

    Two things dominate the cost of an ignore check, and neither is pattern matching:
    resolving paths and stat-ing ignore files. A profile of the first implementation showed
    2404 `stat` and 2396 `lstat` calls for 150 files -- four path resolutions and ten
    ignore-file stats each -- so it evaluated rules correctly and still spent all its time
    in the filesystem.

    Paths are therefore taken as given rather than resolved, which also matches git, and a
    compiled ignore file is revalidated at most once per interval instead of on every
    check. A walk over thousands of files pays for one stat per directory per interval.
    """

    repo_root: Path
    revalidate_after: float = DEFAULT_GITIGNORE_REVALIDATE_SECONDS
    _specs: dict[str, _CachedSpec] = field(default_factory=dict)
    _root_str: str = field(init=False, repr=False)
    _root_prefix: str = field(init=False, repr=False)
    _exclude_path: str = field(init=False, repr=False)
    _root_ignore_path: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.repo_root = self.repo_root.resolve()
        self._root_str = os.fspath(self.repo_root)
        self._root_prefix = (
            self._root_str if self._root_str.endswith(os.sep) else f"{self._root_str}{os.sep}"
        )
        self._exclude_path = os.path.join(self._root_str, CONST_GIT_INFO_EXCLUDE_RELATIVE)
        self._root_ignore_path = os.path.join(self._root_str, CONST_GITIGNORE_FILENAME)

    def _cached_spec(self, ignore_file: Path | str) -> Any | None:
        """Return the compiled spec for an ignore file, revalidating periodically."""
        ignore_key = ignore_file if isinstance(ignore_file, str) else os.fspath(ignore_file)
        now = time.monotonic()
        cached = self._specs.get(ignore_key)
        if cached is not None and now - cached.checked_at < self.revalidate_after:
            return cached.spec

        try:
            mtime = os.stat(ignore_key).st_mtime
        except OSError:
            self._specs[ignore_key] = _CachedSpec(mtime=0.0, spec=None, checked_at=now)
            return None

        if cached is not None and cached.mtime == mtime:
            cached.checked_at = now
            return cached.spec

        spec = _compile(_load_patterns(ignore_key))
        self._specs[ignore_key] = _CachedSpec(mtime=mtime, spec=spec, checked_at=now)
        return spec

    def _relative_posix(self, target: Path) -> tuple[str, str] | None:
        """Return normalized absolute path and root-relative POSIX string, or None outside root."""
        raw_target = os.fspath(target)
        abs_target = (
            raw_target if os.path.isabs(raw_target) else os.path.join(self._root_str, raw_target)
        )
        normalized = os.path.normpath(abs_target)
        if normalized == self._root_str or not normalized.startswith(self._root_prefix):
            return None
        rel_str = normalized[len(self._root_prefix) :]
        if not rel_str:
            return None
        rel_posix = rel_str if os.sep == "/" else rel_str.replace(os.sep, "/")
        return normalized, rel_posix

    def is_ignored(self, target: Path, is_dir: bool | None = None) -> bool:
        """Report whether git would ignore a path.

        Walks from the repository root downwards, evaluating each directory against the
        rules that are in scope for it before descending. A directory that is ignored ends
        the walk immediately: git does not descend into an excluded directory, so no rule
        underneath it can re-include anything, and stopping there is both correct and the
        cheapest outcome.
        """
        resolved = self._relative_posix(target)
        if resolved is None:
            return False
        normalized, rel_posix = resolved

        # Rules in scope, shallowest first: (compiled spec, offset in `rel_posix`).
        scope: list[tuple[Any, int]] = []
        exclude_spec = self._cached_spec(self._exclude_path)
        if exclude_spec is not None:
            scope.append((exclude_spec, 0))
        root_spec = self._cached_spec(self._root_ignore_path)
        if root_spec is not None:
            scope.append((root_spec, 0))

        pos = 0
        while (slash_pos := rel_posix.find("/", pos)) != -1:
            dir_rel = rel_posix[:slash_pos]
            if _verdict(scope, dir_rel, is_dir=True) is True:
                return True
            dir_fs = dir_rel if os.sep == "/" else dir_rel.replace("/", os.sep)
            nested = self._cached_spec(
                os.path.join(self._root_str, dir_fs, CONST_GITIGNORE_FILENAME)
            )
            if nested is not None:
                scope.append((nested, slash_pos + 1))
            pos = slash_pos + 1

        directory_flag = os.path.isdir(normalized) if is_dir is None else is_dir
        return _verdict(scope, rel_posix, is_dir=directory_flag) is True

    def invalidate(self) -> None:
        """Discard every compiled spec, forcing a reload on the next check."""
        self._specs.clear()


def _verdict(scope: list[tuple[Any, int]], rel_posix: str, is_dir: bool) -> bool | None:
    """Apply every in-scope ignore file, returning the last matching verdict."""
    verdict: bool | None = None
    for spec, offset in scope:
        verdict = _match(spec, rel_posix, offset, is_dir, verdict)
    return verdict


def _match(
    spec: Any, rel_posix: str, offset: int, is_dir: bool, current: bool | None
) -> bool | None:
    """Match a relative path against one ignore file, keeping the previous verdict on no match."""
    candidate = rel_posix[offset:] if offset else rel_posix
    if not candidate:
        return current
    # A trailing slash is how a directory is offered to a `dir/`-style pattern.
    if is_dir:
        candidate = f"{candidate}/"

    try:
        result = spec.check_file(candidate)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Ignore match failed for '%s': %s", candidate, exc)
        return current
    return current if result.include is None else bool(result.include)


_INDEXES: dict[Path, GitignoreIndex] = {}


def get_index(repo_root: Path) -> GitignoreIndex:
    """Return the cached evaluator for a repository root."""
    resolved = repo_root.resolve()
    index = _INDEXES.get(resolved)
    if index is None:
        index = GitignoreIndex(repo_root=resolved)
        _INDEXES[resolved] = index
    return index


def reset_indexes() -> None:
    """Discard every cached evaluator."""
    _INDEXES.clear()


def is_within_git_dir(repo_root: Path, target: Path) -> bool:
    """Report whether a path lies inside *this* repository's own `.git` directory.

    A path outside the repository is not inside its `.git`, however it is spelled. Falling
    back to the target's own components answered a different question -- whether any
    ancestor anywhere is named `.git` -- so an unrelated checkout under a temporary
    directory reported as part of this repository.
    """
    try:
        parts = target.resolve().relative_to(repo_root.resolve()).parts
    except ValueError:
        return False
    return CONST_GIT_DIR_NAME in parts


__all__ = [
    "GitignoreIndex",
    "get_index",
    "is_within_git_dir",
    "reset_indexes",
]
