"""Validate inline code-span file and directory paths in hand-written documentation (#4904)."""

from __future__ import annotations

import fnmatch
import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from devops_cli.config.constants import CONST_GIT_CLI
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import find_repo_root
from devops_cli.docs.inventory import hand_written_documents

_SAME_NAME_MAX = 5
_FENCE_PREFIXES = ("```", "~~~")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_TARGET_MARK_RE = re.compile(r"^[*_]\(target\b")
_LINE_SUFFIX_RE = re.compile(r":\d+(?:-\d+)?$")
_PLACEHOLDER_RE = re.compile(r"<[^>\n]+>")
_PKG_PREFIX = "src/devops_cli/"
_PKG_MIN_PARTS = 3


@dataclass(frozen=True, slots=True)
class TrackedTree:
    """Git-tracked path index built from one `git ls-files -z` invocation."""

    files: frozenset[str]
    dirs: frozenset[str]
    top_entries: frozenset[str]
    package_suffixes: Mapping[str, frozenset[str]]
    known_extensions: frozenset[str]
    by_basename: Mapping[str, tuple[str, ...]]


def _tracked_tree(root: Path) -> TrackedTree:
    """Build a `TrackedTree` using one `git ls-files -z` call under `root`."""
    proc = run_subprocess(
        [CONST_GIT_CLI, "-C", str(root), "ls-files", "-z"],
        check=True,
        capture_output=True,
        text=True,
        quiet=True,
    )
    files = sorted(path for path in proc.stdout.split("\0") if path)
    dirs: set[str] = set()
    pkg_exts: dict[str, set[str]] = defaultdict(set)
    known_extensions: set[str] = set()
    basenames: dict[str, list[str]] = defaultdict(list)

    for rel in files:
        posix = PurePosixPath(rel)
        if posix.suffix:
            known_extensions.add(posix.suffix)
        basenames[posix.name].append(rel)
        for parent in posix.parents:
            parent_str = parent.as_posix()
            if parent_str != ".":
                dirs.add(f"{parent_str}/")
        if rel.startswith(_PKG_PREFIX) and rel.count("/") >= _PKG_MIN_PARTS:
            pkg = rel.split("/")[2]
            if posix.suffix:
                pkg_exts[pkg].add(posix.suffix)
            elif pkg not in pkg_exts:
                pkg_exts[pkg] = set()

    return TrackedTree(
        files=frozenset(files),
        dirs=frozenset(dirs),
        top_entries=frozenset(rel.split("/", 1)[0] for rel in files),
        package_suffixes={pkg: frozenset(exts) for pkg, exts in pkg_exts.items()},
        known_extensions=frozenset(known_extensions),
        by_basename={name: tuple(paths) for name, paths in basenames.items()},
    )


def _inline_code_spans(content: str) -> Iterator[tuple[int, str, bool]]:
    """Yield `(line_no, span_text, is_target)` for inline code spans outside fenced blocks."""
    in_fence = False
    fence_marker: str | None = None
    for line_no, line in enumerate(content.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith(_FENCE_PREFIXES):
            marker = stripped[:3]
            if not in_fence:
                in_fence, fence_marker = True, marker
            elif marker == fence_marker:
                in_fence, fence_marker = False, None
            continue
        if in_fence:
            continue
        for match in _INLINE_CODE_RE.finditer(line):
            after = line[match.end() :].lstrip()
            yield line_no, match.group(1).strip(), bool(_TARGET_MARK_RE.match(after))


def _placeholder_exists(tree: TrackedTree, prefix: str, *, include_pkg: bool) -> bool:
    """Whether any tracked file starts with `prefix` (or `src/devops_cli/<prefix>`)."""
    prefixes = (prefix, f"{_PKG_PREFIX}{prefix}") if include_pkg else (prefix,)
    return any(tracked.startswith(prefixes) for tracked in tree.files)


def _path_matches(
    tree: TrackedTree,
    candidate: str,
    *,
    has_glob: bool,
    has_slash: bool,
    include_pkg: bool,
) -> bool:
    """Whether `candidate` (or `src/devops_cli/<candidate>`) resolves in `tree`."""
    candidates = (candidate, f"{_PKG_PREFIX}{candidate}") if include_pkg else (candidate,)
    if has_glob:
        pool = tree.dirs if has_slash else (tree.files | tree.dirs)
        return any(fnmatch.fnmatchcase(path, pat) for pat in candidates for path in pool)
    if has_slash:
        return any(path in tree.dirs for path in candidates)
    return any(path in tree.files or f"{path}/" in tree.dirs for path in candidates)


def _missing_path_for_span(tree: TrackedTree, span: str, is_target: bool) -> str | None:
    """Return the normalized missing path for `span`, or None if skipped or resolved."""
    if is_target or not span or any(ch.isspace() for ch in span) or "/" not in span:
        return None
    candidate = _LINE_SUFFIX_RE.sub("", span)
    if ":" in candidate:
        return None
    placeholders = _PLACEHOLDER_RE.findall(candidate)
    if len(placeholders) > 1:
        return None
    if placeholders:
        return _missing_placeholder_path(tree, candidate)
    has_glob = "*" in candidate or "?" in candidate
    has_slash = candidate.endswith("/")
    ext = PurePosixPath(candidate.rstrip("/")).suffix
    if not has_glob and not has_slash and ext not in tree.known_extensions:
        return None
    return _missing_concrete_path(tree, candidate, ext=ext, has_glob=has_glob, has_slash=has_slash)


def _missing_placeholder_path(tree: TrackedTree, candidate: str) -> str | None:
    """Resolve text before `<placeholder>` against tracked top-level or package paths."""
    prefix = candidate.split("<", 1)[0]
    if not prefix:
        return None
    seg0 = prefix.split("/", 1)[0]
    if seg0 in tree.top_entries:
        return None if _placeholder_exists(tree, prefix, include_pkg=False) else candidate
    if seg0 in tree.package_suffixes:
        return None if _placeholder_exists(tree, prefix, include_pkg=True) else candidate
    return None


def _missing_concrete_path(
    tree: TrackedTree,
    candidate: str,
    *,
    ext: str,
    has_glob: bool,
    has_slash: bool,
) -> str | None:
    """Resolve concrete or glob path `candidate` against tracked top-level or package paths."""
    seg0 = candidate.split("/", 1)[0]
    if seg0 in tree.top_entries:
        ok = _path_matches(
            tree, candidate, has_glob=has_glob, has_slash=has_slash, include_pkg=False
        )
        return None if ok else candidate
    if seg0 in tree.package_suffixes:
        if ext and ext not in tree.package_suffixes[seg0]:
            return None
        ok = _path_matches(
            tree, candidate, has_glob=has_glob, has_slash=has_slash, include_pkg=True
        )
        return None if ok else candidate
    return None


def _format_finding(rel_doc: str, line_no: int, missing: str, tree: TrackedTree) -> str:
    """Format one missing path finding with up to five sorted matching basename hints."""
    basename = PurePosixPath(missing.rstrip("/")).name
    hints = tree.by_basename.get(basename, ())[:_SAME_NAME_MAX]
    if hints:
        return (
            f"{rel_doc}:{line_no}: code-span path '{missing}' does not exist in git "
            f"(probable new path: {', '.join(hints)})"
        )
    return f"{rel_doc}:{line_no}: code-span path '{missing}' does not exist in git"


def check_documented_paths(root_dir: Path | None = None) -> list[str]:
    """Validate inline code-span file and directory paths across hand-written documents."""
    resolved_root = find_repo_root(root_dir)
    docs = hand_written_documents(resolved_root)
    if not docs:
        return []
    tree = _tracked_tree(resolved_root)
    findings: list[str] = []
    for doc in docs:
        rel_doc = doc.relative_to(resolved_root).as_posix()
        content = doc.read_text(encoding="utf-8")
        for line_no, span, is_target in _inline_code_spans(content):
            missing = _missing_path_for_span(tree, span, is_target)
            if missing is not None:
                findings.append(_format_finding(rel_doc, line_no, missing, tree))
    return sorted(findings)
