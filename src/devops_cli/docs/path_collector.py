"""Validate code-span paths, variables, settings, and command flags in docs (#4904, #4910)."""

from __future__ import annotations

import fnmatch
import re
import shlex
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import UnionType
from typing import Any, Union, get_args, get_origin
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel

from devops_cli.config.constants import (
    CONST_DOCS_CLASS_PROMPT,
    CONST_DOCS_EXTERNAL_DOTTED_KEYS,
    CONST_GIT_CLI,
)
from devops_cli.config.env import get_all_env_var_specs, keyring_names, secret_keys
from devops_cli.config.settings import Settings
from devops_cli.core.command_resolver import (
    _named_child,
    _top_command,
    cited_command_length,
    resolve_command_path,
)
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import find_repo_root
from devops_cli.docs.defects import (
    RULE_CODE_SPAN_PATH,
    RULE_UNKNOWN_ENV_VAR,
    RULE_UNKNOWN_OPTION,
    RULE_UNKNOWN_SETTING_KEY,
    DocDefect,
)
from devops_cli.docs.inventory import documents_of_class, hand_written_documents

_SAME_NAME_MAX = 5
_FENCE_PREFIXES = ("```", "~~~")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_TARGET_MARK_RE = re.compile(r"^[*_]\(target\b")
# An illustrative span of a prompt document, which is an example and not a tracked path (#7652).
_EXAMPLE_MARK_RE = re.compile(r"^[*_]\(example\b")
_LINE_SUFFIX_RE = re.compile(r":\d+(?:-\d+)?$")
_PLACEHOLDER_RE = re.compile(r"<[^>\n]+>")
_PKG_PREFIX = "src/devops_cli/"
_PKG_MIN_PARTS = 3
_DEVOPS_ENV_VAR_RE = re.compile(r"(?<![A-Za-z0-9_<{$])(DEVOPS_CLI_[A-Z0-9_]+)\b")
_DOTTED_TOKEN_RE = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+$")
_COMMAND_SPAN_RE = re.compile(r"^(?:uv\s+run\s+)?devops(?:\s+(.*)|$)")
_STANDALONE_FLAG_RE = re.compile(r"^(--[a-z][a-z0-9-]*)$")
_NEGATED_FLAG_PREFIX_RE = re.compile(
    r"(?:\bno|\bnot|\bwithout|\blacks?)\s+$",
    re.IGNORECASE,
)
_OTHER_TOOL_RE = re.compile(
    r"\b(?:git|kubectl|helm|pytest|ruff|mypy|openspec|tflint|npm|npx|pip|podman|docker|tar|ssh|uvicorn)\b",
    re.IGNORECASE,
)
_NON_SETTING_SUFFIXES = frozenset(
    {
        ".yml",
        ".yaml",
        ".json",
        ".toml",
        ".conf",
        ".css",
        ".md",
        ".py",
        ".sh",
        ".txt",
        ".log",
        ".com",
        ".org",
        ".net",
        ".io",
        ".dev",
    }
)


@dataclass(frozen=True, slots=True)
class TrackedTree:
    """Git-tracked path index built from one `git ls-files -z` invocation."""

    files: frozenset[str]
    dirs: frozenset[str]
    top_entries: frozenset[str]
    package_suffixes: Mapping[str, frozenset[str]]
    known_extensions: frozenset[str]
    by_basename: Mapping[str, tuple[str, ...]]


def tracked_tree_from_files(files: Iterable[str]) -> TrackedTree:
    """Build a `TrackedTree` from an iterable of repository-relative file paths."""
    sorted_files = sorted(path for path in files if path)
    dirs: set[str] = set()
    pkg_exts: dict[str, set[str]] = defaultdict(set)
    known_extensions: set[str] = set()
    basenames: dict[str, list[str]] = defaultdict(list)

    for rel in sorted_files:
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
        files=frozenset(sorted_files),
        dirs=frozenset(dirs),
        top_entries=frozenset(rel.split("/", 1)[0] for rel in sorted_files),
        package_suffixes={pkg: frozenset(exts) for pkg, exts in pkg_exts.items()},
        known_extensions=frozenset(known_extensions),
        by_basename={name: tuple(paths) for name, paths in basenames.items()},
    )


def _tracked_tree(root: Path) -> TrackedTree:
    """Build a `TrackedTree` using one `git ls-files -z` call under `root`."""
    proc = run_subprocess(
        [CONST_GIT_CLI, "-C", str(root), "ls-files", "-z"],
        check=True,
        capture_output=True,
        text=True,
        quiet=True,
    )
    return tracked_tree_from_files(proc.stdout.split("\0"))


def _inline_code_spans(content: str) -> Iterator[tuple[int, str, bool]]:
    """Yield `(line_no, span_text, is_marked)` for inline code spans outside fenced blocks. A span
    is marked when a `(target)` or an `(example)` mark follows it."""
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
            marked = _TARGET_MARK_RE.match(after) or _EXAMPLE_MARK_RE.match(after)
            yield line_no, match.group(1).strip(), bool(marked)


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


def _missing_path_for_span(tree: TrackedTree, span: str, is_marked: bool) -> str | None:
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


def _strip_token_punctuation(token: str) -> str:
    """Trim sentence delimiters around a token while keeping a trailing directory slash."""
    return token.strip().lstrip("([{\"'").rstrip(",;.)]}\"'")


def _split_span_tokens(span: str) -> list[str]:
    """Split a command span into tokens, falling back to whitespace if quotes are unbalanced."""
    try:
        return shlex.split(span)
    except ValueError:
        return span.split()


def _plain_tokens(text: str) -> Iterator[tuple[str, bool]]:
    """Yield `(token, is_marked)` for non-code-span words in `text`, skipping target/example."""
    cleaned = _INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), text)
    for match in re.finditer(r"\S+", cleaned):
        after = cleaned[match.end() :].lstrip()
        marked = bool(_TARGET_MARK_RE.match(after) or _EXAMPLE_MARK_RE.match(after))
        yield match.group(0), marked


def url_scheme(token: str) -> str | None:
    """Return the URL scheme of `token`, or None when `urlsplit` rejects `token` (#9311)."""
    try:
        return urlsplit(token).scheme
    except ValueError:
        return None


def _check_path_token(tree: TrackedTree, raw_token: str, *, is_marked: bool) -> str | None:
    """Return missing path from `raw_token`, skipping URLs and marked target/example tokens."""
    token = _strip_token_punctuation(raw_token)
    if not token or url_scheme(token) in {"http", "https", None}:
        return None
    return _missing_path_for_span(tree, token, is_marked)


def missing_paths_in_text(tree: TrackedTree, text: str) -> list[str]:
    """Return unique repository-like paths in `text` absent from `tree` (#8934)."""
    missing: list[str] = []
    seen: set[str] = set()

    def _record(found: str | None) -> None:
        if found is not None and found not in seen:
            seen.add(found)
            missing.append(found)

    for _line_no, span, is_marked in _inline_code_spans(text):
        if is_marked:
            continue
        if any(ch.isspace() for ch in span):
            for word in _split_span_tokens(span):
                _record(_check_path_token(tree, word, is_marked=False))
        else:
            _record(_check_path_token(tree, span, is_marked=False))

    for word, marked in _plain_tokens(text):
        _record(_check_path_token(tree, word, is_marked=marked))
    return missing


def missing_paths_in_entries(tree: TrackedTree, entries: Sequence[str]) -> list[str]:
    """Return unique repository-like paths in `entries` (such as `block_paths`) absent from `tree`."""
    missing: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        found = _check_path_token(tree, entry, is_marked=False)
        if found is not None and found not in seen:
            seen.add(found)
            missing.append(found)
    return missing


def check_documented_paths(root_dir: Path | None = None) -> list[DocDefect]:
    """Validate inline code-span file and directory paths across hand-written documents."""
    resolved_root = find_repo_root(root_dir)
    docs = sorted(
        {
            *hand_written_documents(resolved_root),
            *documents_of_class(resolved_root, CONST_DOCS_CLASS_PROMPT),
        }
    )
    if not docs:
        return []
    tree = _tracked_tree(resolved_root)
    findings: list[DocDefect] = []
    for doc in docs:
        rel_doc = doc.relative_to(resolved_root).as_posix()
        content = doc.read_text(encoding="utf-8")
        for line_no, span, is_marked in _inline_code_spans(content):
            missing = _missing_path_for_span(tree, span, is_marked)
            if missing is not None:
                findings.append(
                    DocDefect(
                        path=rel_doc,
                        line=line_no,
                        rule=RULE_CODE_SPAN_PATH,
                        message=_format_finding(rel_doc, line_no, missing, tree),
                    )
                )
    return sorted(findings, key=lambda defect: defect.message)


def _known_devops_env_vars() -> frozenset[str]:
    specs = {spec.env_var for spec in get_all_env_var_specs()}
    rings = {val for val in keyring_names().values()} | set(keyring_names().keys())
    return frozenset(specs | rings)


def _extract_env_candidates(segment: str) -> Iterator[str]:
    if "$" in segment or "<" in segment or "{" in segment or "*" in segment:
        # Still inspect tokens when `$` is unrelated, unless `$NAME` prefixes the match.
        pass
    for match in _DEVOPS_ENV_VAR_RE.finditer(segment):
        start = match.start(1)
        if start > 0 and segment[start - 1] in {"$", "<", "{"}:
            continue
        name = match.group(1)
        if name.endswith("_") or "<" in segment[start : match.end(1) + 4]:
            continue
        yield name


def _doc_env_var_findings(rel_doc: str, text: str, known: frozenset[str]) -> Iterator[DocDefect]:
    in_fence = False
    fence_marker: str | None = None
    for line_no, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith(_FENCE_PREFIXES):
            marker = stripped[:3]
            if not in_fence:
                in_fence, fence_marker = True, marker
            elif marker == fence_marker:
                in_fence, fence_marker = False, None
            continue
        segments = (
            [line]
            if in_fence
            else [match.group(1).strip() for match in _INLINE_CODE_RE.finditer(line)]
        )
        for segment in segments:
            for var in _extract_env_candidates(segment):
                if var not in known:
                    yield DocDefect(
                        path=rel_doc,
                        line=line_no,
                        rule=RULE_UNKNOWN_ENV_VAR,
                        message=f"{rel_doc}:{line_no}: unknown environment variable '{var}'",
                    )


def check_documented_env_vars(root_dir: Path | None = None) -> list[DocDefect]:
    """Validate `DEVOPS_CLI_*` variables in code spans and fences across hand-written docs."""
    resolved_root = find_repo_root(root_dir)
    docs = hand_written_documents(resolved_root)
    if not docs:
        return []
    known = _known_devops_env_vars()
    findings = [
        finding
        for doc in docs
        for finding in _doc_env_var_findings(
            doc.relative_to(resolved_root).as_posix(),
            doc.read_text(encoding="utf-8"),
            known,
        )
    ]
    return sorted(findings, key=lambda defect: defect.message)


def _unwrap_setting_type(annotation: Any) -> Any:
    origin = get_origin(annotation)
    if origin in (Union, UnionType):
        non_none = [arg for arg in get_args(annotation) if arg is not type(None)]
        return non_none[0] if len(non_none) == 1 else annotation
    return annotation


def _is_valid_setting_key(key: str, *, secrets: frozenset[str]) -> bool:
    if key in secrets:
        return True
    parts = key.split(".")
    cur: Any = Settings
    index = 0
    while index < len(parts):
        cur = _unwrap_setting_type(cur)
        origin = get_origin(cur)
        if origin is not None and (origin is dict or issubclass(origin, Mapping)):
            args = get_args(cur)
            cur = args[1] if len(args) >= 2 else Any
            index += 1
            continue
        if not (isinstance(cur, type) and issubclass(cur, BaseModel)):
            return False
        part = parts[index]
        if part in cur.model_fields:
            cur = cur.model_fields[part].annotation
            index += 1
            continue
        if isinstance(getattr(cur, part, None), property) and index == len(parts) - 1:
            return True
        return False
    return True


def _iter_yaml_fence_blocks(lines: Sequence[str]) -> Iterator[tuple[int, str]]:
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if not stripped.startswith(_FENCE_PREFIXES):
            i += 1
            continue
        marker = stripped[:3]
        info = stripped[3:].strip().lower()
        start_line = i + 1
        j = i + 1
        while j < len(lines) and not lines[j].strip().startswith(marker):
            j += 1
        block = "\n".join(lines[i + 1 : j])
        prev = lines[i - 1].lower() if i > 0 else ""
        if "yaml" in info or "yml" in info or "config.yaml" in info or "config.yaml" in prev:
            yield start_line + 1, block
        i = j + 1


def _walk_yaml_settings(
    mapping: Mapping[object, object],
    prefix: list[str],
    *,
    secrets: frozenset[str],
) -> Iterator[str]:
    for key, val in mapping.items():
        if not isinstance(key, str) or any(ch in key for ch in "<>{}*"):
            continue
        path = [*prefix, key]
        dotted = ".".join(path)
        if not _is_valid_setting_key(dotted, secrets=secrets):
            yield dotted
            continue
        if isinstance(val, Mapping):
            yield from _walk_yaml_settings(val, path, secrets=secrets)


def _yaml_block_setting_findings(
    rel_doc: str,
    start_line: int,
    block: str,
    *,
    top_fields: frozenset[str],
    secrets: frozenset[str],
) -> Iterator[DocDefect]:
    if "config.yaml" not in block.lower() and not any(
        line.lstrip().startswith(tuple(f"{field}:" for field in top_fields))
        for line in block.splitlines()
    ):
        return
    try:
        loaded = yaml.safe_load(block)
    except yaml.YAMLError:
        return
    if not isinstance(loaded, Mapping):
        return
    for top_key, sub_val in loaded.items():
        if isinstance(top_key, str) and top_key in top_fields and isinstance(sub_val, Mapping):
            for missing in _walk_yaml_settings(sub_val, [top_key], secrets=secrets):
                yield DocDefect(
                    path=rel_doc,
                    line=start_line,
                    rule=RULE_UNKNOWN_SETTING_KEY,
                    message=f"{rel_doc}:{start_line}: unknown setting key '{missing}'",
                )


def _doc_setting_findings(
    rel_doc: str,
    text: str,
    *,
    top_fields: frozenset[str],
    secrets: frozenset[str],
) -> Iterator[DocDefect]:
    for line_no, span, is_marked in _inline_code_spans(text):
        if is_marked or not _DOTTED_TOKEN_RE.match(span):
            continue
        first = span.split(".", 1)[0]
        if first not in top_fields or span in CONST_DOCS_EXTERNAL_DOTTED_KEYS:
            continue
        if PurePosixPath(span).suffix in _NON_SETTING_SUFFIXES:
            continue
        if not _is_valid_setting_key(span, secrets=secrets):
            yield DocDefect(
                path=rel_doc,
                line=line_no,
                rule=RULE_UNKNOWN_SETTING_KEY,
                message=f"{rel_doc}:{line_no}: unknown setting key '{span}'",
            )
    lines = text.splitlines()
    for start_line, block in _iter_yaml_fence_blocks(lines):
        yield from _yaml_block_setting_findings(
            rel_doc, start_line, block, top_fields=top_fields, secrets=secrets
        )


def check_documented_settings(root_dir: Path | None = None) -> list[DocDefect]:
    """Validate dotted `Settings` keys in code spans and `config.yaml` YAML fences."""
    resolved_root = find_repo_root(root_dir)
    docs = hand_written_documents(resolved_root)
    if not docs:
        return []
    top_fields = frozenset(Settings.model_fields)
    secrets = secret_keys()
    findings = [
        finding
        for doc in docs
        for finding in _doc_setting_findings(
            doc.relative_to(resolved_root).as_posix(),
            doc.read_text(encoding="utf-8"),
            top_fields=top_fields,
            secrets=secrets,
        )
    ]
    return sorted(findings, key=lambda defect: defect.message)


def _node_for_path(cmd_path: str) -> Any | None:
    parts = cmd_path.split()[1:]
    if not parts:
        return None
    node = _top_command(parts[0])
    for part in parts[1:]:
        if node is None:
            return None
        node = _named_child(node, part)
    return node


def _direct_option_names(command: Any) -> Iterator[str]:
    for param in getattr(command, "params", []):
        if getattr(param, "param_type_name", None) == "option":
            yield from getattr(param, "opts", ())
            yield from getattr(param, "secondary_opts", ())


def _collect_node_options(node: Any) -> set[str]:
    opts: set[str] = {"--help", "--version"}
    if node is None:
        return opts
    opts.update(_direct_option_names(node))
    list_commands = getattr(node, "list_commands", None)
    if not callable(list_commands):
        return opts
    ctx = node.make_context(node.name or "devops", [], resilient_parsing=True)
    for child_name in list_commands(ctx):
        child = _named_child(node, child_name)
        if child is not None:
            opts.update(_direct_option_names(child))
    return opts


def _resolve_command_span(span: str) -> tuple[str, set[str]] | None:
    match = _COMMAND_SPAN_RE.match(span)
    if not match:
        return None
    words = (match.group(1) or "").split()
    cmd_len = cited_command_length(words)
    cmd_path, _ = resolve_command_path(words[:cmd_len])
    node = _node_for_path(cmd_path)
    if node is None:
        return None
    return cmd_path, _collect_node_options(node)


def _implied_doc_command(rel_doc: str) -> tuple[str, set[str]] | None:
    parts = PurePosixPath(rel_doc).with_suffix("").parts
    if len(parts) < 3 or parts[0] != "docs":
        return None
    candidate = "devops " + " ".join(parts[1:])
    return _resolve_command_span(candidate)


def _line_flag_findings(
    rel_doc: str,
    line_no: int,
    line: str,
    implied_cmd: tuple[str, set[str]] | None,
) -> Iterator[DocDefect]:
    is_table = line.lstrip().startswith("|")
    segments = [line] if is_table else re.split(r"(?<=[.!?])\s+", line)
    for segment in segments:
        spans = [(m.start(), m.group(1).strip()) for m in _INLINE_CODE_RE.finditer(segment)]
        cmd_resolutions = [
            resolved for _, span in spans if (resolved := _resolve_command_span(span)) is not None
        ]
        if not cmd_resolutions or _OTHER_TOOL_RE.search(segment):
            continue
        allowed: set[str] = set()
        for _, opts in cmd_resolutions:
            allowed.update(opts)
        if implied_cmd is not None:
            allowed.update(implied_cmd[1])
        longest_cmd = max(cmd_resolutions, key=lambda item: len(item[0]))[0]
        for pos, span in spans:
            first = span.split()[0] if span else ""
            if not (_STANDALONE_FLAG_RE.match(first) and first not in allowed):
                continue
            if _NEGATED_FLAG_PREFIX_RE.search(segment[:pos]):
                continue
            yield DocDefect(
                path=rel_doc,
                line=line_no,
                rule=RULE_UNKNOWN_OPTION,
                message=f"{rel_doc}:{line_no}: unknown option '{first}' for '{longest_cmd}'",
            )


def check_documented_flags(root_dir: Path | None = None) -> list[DocDefect]:
    """Validate standalone `--flag` spans on table rows and single-tool `devops` clauses."""
    resolved_root = find_repo_root(root_dir)
    docs = hand_written_documents(resolved_root)
    if not docs:
        return []
    findings: list[DocDefect] = []
    for doc in docs:
        rel_doc = doc.relative_to(resolved_root).as_posix()
        implied_cmd = _implied_doc_command(rel_doc)
        in_fence = False
        fence_marker: str | None = None
        for line_no, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith(_FENCE_PREFIXES):
                marker = stripped[:3]
                if not in_fence:
                    in_fence, fence_marker = True, marker
                elif marker == fence_marker:
                    in_fence, fence_marker = False, None
                continue
            if not in_fence:
                findings.extend(_line_flag_findings(rel_doc, line_no, line, implied_cmd))
    return sorted(findings, key=lambda defect: defect.message)


inline_code_spans = _inline_code_spans
missing_path_for_span = _missing_path_for_span

__all__ = [
    "TrackedTree",
    "check_documented_env_vars",
    "check_documented_flags",
    "check_documented_paths",
    "check_documented_settings",
    "inline_code_spans",
    "missing_path_for_span",
    "tracked_tree_from_files",
    "url_scheme",
]
