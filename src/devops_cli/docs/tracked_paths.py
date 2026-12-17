"""Resolve the repository paths that Markdown code spans name against the tracked files.

This module imports the standard library alone. The pre-commit hook `adr-path-history` reads it on
each commit that deletes a path, and a settings import would cost that hook more than its check
(#10392). `devops_cli.docs.path_collector` gives these names to the other callers.
"""

from __future__ import annotations

import fnmatch
import re
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from itertools import chain, repeat
from pathlib import PurePosixPath

FENCE_PREFIXES = ("```", "~~~")
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
TARGET_MARK_RE = re.compile(r"^[*_]\(target\b")
# An illustrative span of a prompt document, which is an example and not a tracked path (#7652).
EXAMPLE_MARK_RE = re.compile(r"^[*_]\(example\b")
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


def _suffix_of(path: str) -> str:
    """The extension of the last part of the git path `path`, with its dot, or "" when it has
    none. The dots that start a name are part of the name, as `PurePosixPath.suffix` reads them."""
    name = path.rpartition("/")[2].lstrip(".")
    dot = name.rfind(".")
    return name[dot:] if dot != -1 else ""


def tracked_tree_from_files(files: Iterable[str]) -> TrackedTree:
    """Build a `TrackedTree` from an iterable of repository-relative file paths.

    The paths are as git prints them: `/` between the parts, and no empty, `.` or `..` part. So
    string operations read them, at a fraction of the cost of a `PurePosixPath` for each path.
    """
    sorted_files = sorted(path for path in files if path)
    dirs: set[str] = set()
    pkg_exts: dict[str, set[str]] = defaultdict(set)
    known_extensions: set[str] = set()
    basenames: dict[str, list[str]] = defaultdict(list)

    for rel in sorted_files:
        suffix = _suffix_of(rel)
        if suffix:
            known_extensions.add(suffix)
        basenames[rel.rpartition("/")[2]].append(rel)
        parent = rel.rpartition("/")[0]
        # A directory that the set holds has each of its parents there too.
        while parent and f"{parent}/" not in dirs:
            dirs.add(f"{parent}/")
            parent = parent.rpartition("/")[0]
        if rel.startswith(_PKG_PREFIX) and rel.count("/") >= _PKG_MIN_PARTS:
            pkg = rel.split("/")[2]
            if suffix:
                pkg_exts[pkg].add(suffix)
            elif pkg not in pkg_exts:
                pkg_exts[pkg] = set()

    return TrackedTree(
        files=frozenset(sorted_files),
        dirs=frozenset(dirs),
        top_entries=frozenset(rel.partition("/")[0] for rel in sorted_files),
        package_suffixes={pkg: frozenset(exts) for pkg, exts in pkg_exts.items()},
        known_extensions=frozenset(known_extensions),
        by_basename={name: tuple(paths) for name, paths in basenames.items()},
    )


def inline_code_spans(content: str) -> Iterator[tuple[int, str, bool]]:
    """Yield `(line_no, span_text, is_marked)` for inline code spans outside fenced blocks. A span
    is marked when a `(target)` or an `(example)` mark follows it."""
    in_fence = False
    fence_marker: str | None = None
    for line_no, line in enumerate(content.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith(FENCE_PREFIXES):
            marker = stripped[:3]
            if not in_fence:
                in_fence, fence_marker = True, marker
            elif marker == fence_marker:
                in_fence, fence_marker = False, None
            continue
        if in_fence:
            continue
        for match in INLINE_CODE_RE.finditer(line):
            after = line[match.end() :].lstrip()
            marked = TARGET_MARK_RE.match(after) or EXAMPLE_MARK_RE.match(after)
            yield line_no, match.group(1).strip(), bool(marked)


def _placeholder_exists(tree: TrackedTree, prefix: str, *, include_pkg: bool) -> bool:
    """Whether any tracked file starts with `prefix` (or `src/devops_cli/<prefix>`)."""
    prefixes = (prefix, f"{_PKG_PREFIX}{prefix}") if include_pkg else (prefix,)
    # `map` keeps the scan of every tracked file in C (#10392).
    return any(map(str.startswith, tree.files, repeat(prefixes)))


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
        pools = (tree.dirs,) if has_slash else (tree.files, tree.dirs)
        # As `fnmatch.fnmatchcase` matches, with one compiled pattern for the scan in C (#10392).
        return any(
            any(map(re.compile(fnmatch.translate(pat)).match, chain.from_iterable(pools)))
            for pat in candidates
        )
    if has_slash:
        return any(path in tree.dirs for path in candidates)
    return any(path in tree.files or f"{path}/" in tree.dirs for path in candidates)


def missing_path_for_span(tree: TrackedTree, span: str, is_marked: bool) -> str | None:
    """Return the normalized missing path for `span`, or None if skipped or resolved."""
    if is_marked or not span or any(ch.isspace() for ch in span) or "/" not in span:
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
    in_pkg = seg0 in tree.package_suffixes
    if seg0 in tree.top_entries:
        return None if _placeholder_exists(tree, prefix, include_pkg=in_pkg) else candidate
    if in_pkg:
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
    in_top = seg0 in tree.top_entries
    if in_top and _path_matches(
        tree, candidate, has_glob=has_glob, has_slash=has_slash, include_pkg=False
    ):
        return None
    if seg0 in tree.package_suffixes:
        if ext and ext not in tree.package_suffixes[seg0]:
            return candidate if in_top else None
        ok = _path_matches(
            tree, candidate, has_glob=has_glob, has_slash=has_slash, include_pkg=True
        )
        return None if ok else candidate
    return candidate if in_top else None
