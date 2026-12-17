"""Fail a change that breaks an accepted ADR's code-span path without a Status History line (#8473)."""

from __future__ import annotations

import argparse
import functools
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

from devops_cli.config.constants import (
    CONST_GIT_CLI,
    CONST_GIT_LOCAL_ONLY_ENV,
    CONST_ROADMAP_ADR_DIRECTORY,
)
from devops_cli.config.env import ENV_OTEL_SDK_DISABLED
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import find_repo_root

if TYPE_CHECKING:
    from markdown_it import MarkdownIt

    from devops_cli.docs.tracked_paths import TrackedTree

_FRONT_MATTER_TYPE: Final = "front_matter"
_HISTORY_TITLE: Final = "status history"


@functools.cache
def _markdown() -> MarkdownIt:
    """The parser of a record. A commit that deletes no path does not load it (#10392)."""
    from markdown_it import MarkdownIt
    from mdit_py_plugins.front_matter import front_matter_plugin

    return MarkdownIt("commonmark").use(front_matter_plugin)


def _run_git(root: Path, *args: str) -> str:
    proc = run_subprocess(
        [CONST_GIT_CLI, "-C", str(root), *args],
        env=dict(CONST_GIT_LOCAL_ONLY_ENV),
        check=True,
        capture_output=True,
        text=True,
        quiet=True,
    )
    return proc.stdout


def _rev_exists(root: Path, ref: str) -> bool:
    try:
        _run_git(root, "rev-parse", "--verify", f"{ref}^{{commit}}")
    except subprocess.CalledProcessError:
        return False
    return True


def _merge_base(root: Path, base: str) -> str:
    return _run_git(root, "merge-base", base, "HEAD").strip()


def _resolve_base_rev(root: Path, base: str | None, env: Mapping[str, str]) -> str | None:
    if base is not None:
        return _merge_base(root, base)
    base_ref = env.get("GITHUB_BASE_REF", "").strip()
    if not base_ref:
        return None
    candidate = base_ref if base_ref.startswith("origin/") else f"origin/{base_ref}"
    resolved = candidate if _rev_exists(root, candidate) else base_ref
    return _merge_base(root, resolved)


def _has_deleted_paths(root: Path, base_rev: str | None) -> bool:
    args = (
        ["diff", "--no-renames", "--diff-filter=D", "--name-only", "-z", f"{base_rev}..HEAD"]
        if base_rev is not None
        else ["diff", "--cached", "--no-renames", "--diff-filter=D", "--name-only", "-z"]
    )
    return bool(_run_git(root, *args))


def _files_at(root: Path, rev: str | None) -> list[str]:
    out = (
        _run_git(root, "ls-files", "-z")
        if rev is None
        else _run_git(root, "ls-tree", "-r", "--name-only", "-z", rev)
    )
    return [path for path in out.split("\0") if path]


def _parse_cat_file_batch(specs: Sequence[str], raw: bytes) -> dict[str, str]:
    """Decode `git cat-file --batch` output into `{spec: utf8_text}` (`""` when missing)."""
    results: dict[str, str] = {}
    pos = 0
    total = len(raw)
    for spec in specs:
        if pos >= total:
            results[spec] = ""
            continue
        nl = raw.find(b"\n", pos)
        if nl == -1:
            results[spec] = ""
            break
        header = raw[pos:nl]
        pos = nl + 1
        if header.endswith(b" missing"):
            results[spec] = ""
            continue
        parts = header.split()
        if len(parts) < 3 or not parts[2].isdigit():
            results[spec] = ""
            continue
        size = int(parts[2])
        results[spec] = raw[pos : pos + size].decode("utf-8", errors="replace")
        pos += size + 1
    return results


def _read_many_at(root: Path, specs: Sequence[str]) -> dict[str, str]:
    """Read all git blob `specs` as raw bytes in one `git cat-file --batch` subprocess (#9400, #9670)."""
    if not specs:
        return {}
    proc = run_subprocess(
        [CONST_GIT_CLI, "-C", str(root), "cat-file", "--batch"],
        env=dict(CONST_GIT_LOCAL_ONLY_ENV),
        input="\n".join(specs) + "\n",
        check=True,
        capture_output=True,
        text=False,
        quiet=True,
    )
    return _parse_cat_file_batch(specs, cast("bytes", proc.stdout))


def _split_adr_sections(text: str) -> tuple[str, list[str]]:
    """Return `(body_text, history_lines)` excluding front matter and `## Status History`."""
    lines = text.splitlines()
    tokens = _markdown().parse(text)
    body_start = (
        tokens[0].map[1] if tokens and tokens[0].type == _FRONT_MATTER_TYPE and tokens[0].map else 0
    )
    history_start, history_end = _history_span(tokens, len(lines))
    body_lines = [
        line if index < history_start or index >= history_end else ""
        for index, line in enumerate(lines)
        if index >= body_start
    ]
    history_lines = [line.strip() for line in lines[history_start:history_end] if line.strip()]
    return "\n".join(body_lines), history_lines


def _history_span(tokens: Sequence[object], total_lines: int) -> tuple[int, int]:
    history_level: int | None = None
    start = total_lines
    end = total_lines
    for index, token in enumerate(tokens):
        if getattr(token, "type", "") != "heading_open" or getattr(token, "level", -1) != 0:
            continue
        tag = str(getattr(token, "tag", "h9"))
        level = int(tag[1:])
        token_map = getattr(token, "map", None)
        line_no = int(token_map[0]) if token_map else total_lines
        if history_level is not None and level <= history_level:
            end = line_no
            break
        if history_level is None and index + 1 < len(tokens):
            title = str(getattr(tokens[index + 1], "content", "")).strip().casefold()
            if title == _HISTORY_TITLE:
                history_level = level
                start = int(token_map[1]) if token_map else line_no + 1
    return start, end


def _breaker(base_tree: TrackedTree, after_tree: TrackedTree) -> Callable[[str, bool], str | None]:
    """A reader that gives the path that a code span names at the base and no longer after, or None.
    Records repeat their spans, so it keeps each answer."""
    from devops_cli.docs.tracked_paths import missing_path_for_span

    @functools.cache
    def broken_by(span: str, is_marked: bool) -> str | None:
        after_missing = missing_path_for_span(after_tree, span, is_marked)
        if after_missing is None or missing_path_for_span(base_tree, span, is_marked) is not None:
            return None
        return after_missing

    return broken_by


def _may_break(text: str, broken_by: Callable[[str, bool], str | None]) -> bool:
    """Whether a code span of any line of `text` names a broken path. The body of a record holds
    some of these lines, so a record with no such span needs no Markdown parse (#10392)."""
    from devops_cli.docs.tracked_paths import INLINE_CODE_RE

    return any(broken_by(span.strip(), False) for span in INLINE_CODE_RE.findall(text))


def _broken_paths(body_text: str, broken_by: Callable[[str, bool], str | None]) -> list[str]:
    from devops_cli.docs.tracked_paths import inline_code_spans

    found = (broken_by(span, is_marked) for _, span, is_marked in inline_code_spans(body_text))
    return sorted({path for path in found if path is not None})


def _is_accepted_record(rel_path: str, text: str) -> bool:
    """Whether the file `rel_path` holds `text` as an ADR with the status accepted."""
    from devops_cli.roadmap.adr import AdrStatus, adr_of

    adr = adr_of(rel_path, text)
    return adr is not None and adr.front_matter.status is AdrStatus.ACCEPTED


def adr_path_history_problems(
    root: Path | None = None,
    *,
    base: str | None = None,
    env: Mapping[str, str] | None = None,
) -> list[str]:
    """Return one problem per accepted ADR whose body names a moved/deleted path with no added
    line under `## Status History`."""
    resolved_root = find_repo_root(root)
    if not _rev_exists(resolved_root, "HEAD"):
        return []
    active_env = os.environ if env is None else env
    base_rev = _resolve_base_rev(resolved_root, base, active_env)
    if not _has_deleted_paths(resolved_root, base_rev):
        return []

    # The check stays inside its limit of 10 s on a busy host (#9305, #10392): a commit that deletes
    # no path stops above. The Markdown parser and the ADR reader load only for a record that names
    # a broken path.
    from devops_cli.docs.tracked_paths import tracked_tree_from_files

    base_ref = base_rev or "HEAD"
    base_tree = tracked_tree_from_files(_files_at(resolved_root, base_ref))
    after_files = _files_at(resolved_root, "HEAD" if base_rev is not None else None)
    raw_after_tree = tracked_tree_from_files(after_files)
    after_tree = replace(
        raw_after_tree,
        top_entries=raw_after_tree.top_entries | base_tree.top_entries,
        known_extensions=raw_after_tree.known_extensions | base_tree.known_extensions,
    )

    adr_prefix = f"{CONST_ROADMAP_ADR_DIRECTORY}/"
    adr_paths = sorted(
        path for path in after_files if path.startswith(adr_prefix) and path.endswith(".md")
    )
    after_prefix = "HEAD" if base_rev is not None else ""
    after_specs = [f"{after_prefix}:{rel_path}" for rel_path in adr_paths]
    after_blobs = _read_many_at(resolved_root, after_specs)

    broken_by = _breaker(base_tree, after_tree)
    candidates: list[tuple[str, list[str], list[str]]] = []
    for rel_path, after_spec in zip(adr_paths, after_specs, strict=True):
        after_text = after_blobs.get(after_spec, "")
        if not _may_break(after_text, broken_by):
            continue
        body_text, after_history = _split_adr_sections(after_text)
        broken = _broken_paths(body_text, broken_by)
        if broken and _is_accepted_record(rel_path, after_text):
            candidates.append((rel_path, broken, after_history))

    if not candidates:
        return []

    base_specs = [f"{base_ref}:{rel_path}" for rel_path, _, _ in candidates]
    base_blobs = _read_many_at(resolved_root, base_specs)
    problems: list[str] = []
    for (rel_path, broken, after_history), base_spec in zip(candidates, base_specs, strict=True):
        _, base_history = _split_adr_sections(base_blobs.get(base_spec, ""))
        if Counter(after_history) - Counter(base_history):
            continue
        problems.append(
            f"{rel_path}: broken code-span path(s) without Status History line: {', '.join(broken)}"
        )
    return problems


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=None, help="Repository root directory.")
    parser.add_argument("--base", default=None, help="Base revision to compare against HEAD.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ADR path history check and write problems to stderr."""
    args = _build_parser().parse_args(argv)
    problems = adr_path_history_problems(args.root, base=args.base)
    for problem in problems:
        sys.stderr.write(f"{problem}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    # The hook is a check of the local repository. A telemetry client would read the settings and
    # export a span for each git child, which costs more than the check (#10392). A person can turn
    # it on with `OTEL_SDK_DISABLED=false`.
    os.environ.setdefault(ENV_OTEL_SDK_DISABLED, "true")
    raise SystemExit(main())

__all__ = ["adr_path_history_problems", "main"]
