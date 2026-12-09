"""Collect `devops` command lines in Markdown documentation and resolve them statically.

Extracts command lines from fenced code blocks and inline code spans across the hand-written
and prompt documents of the documentation inventory (the bundled AI knowledge base among them)
and verifies that every command, subcommand, and option resolves against the live Typer command
tree.
"""

from __future__ import annotations

import glob
import re
import shlex
from collections.abc import Sequence
from pathlib import Path

from devops_cli.config.constants import (
    CONST_DOCS_ARGV_KNOWN_PLACEHOLDERS,
    CONST_DOCS_NAME_CHECKED_CLASSES,
)
from devops_cli.core.command_resolver import ArgvPlaceholder, ArgvToken
from devops_cli.core.repo import find_repo_root
from devops_cli.docs.inventory import documents_of_class
from devops_cli.docs.source_argv_collector import (
    DevopsArgvReference,
    describe_unresolved_references,
)

_PREFIX_RE = re.compile(r"^\s*\$?\s*(?:uv\s+run\s+)?devops(?:\s+(.*)|$)")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_QUOTE_OR_ANGLE_RE = re.compile(r"""\\.|'[^']*'|"(?:\\.|[^"\\])*"|(<[^<>'"\n]+>)""")
_FENCE_PREFIXES = ("```", "~~~")
_MARKDOWN_OWNER = "<markdown>"
# A step line of a scenario of a spec, and a code span that the mark `(example)` follows: the
# scenario gives that command as a wrong input on purpose (the mark of the path check, #7652).
_SPEC_STEP_RE = re.compile(r"^\s*[-*]\s*\*\*(?:GIVEN|WHEN|THEN|AND)\*\*")
_EXAMPLE_SPAN_RE = re.compile(r"`[^`\n]*`\s*[*_]\(example\b")
_SPEC_GLOB = "openspec/specs/**/spec.md"


def is_placeholder(token: str) -> bool:
    """Whether a token represents a computed expression or placeholder."""
    if token in CONST_DOCS_ARGV_KNOWN_PLACEHOLDERS:
        return True
    if token.startswith("[") or token.endswith("]"):
        return True
    return (
        ("<" in token and ">" in token)
        or ("{" in token and "}" in token)
        or ("[" in token and "]" in token)
    )


def _is_unquoted_pipeline_cut(char: str, next_char: str | None) -> bool:
    """Check if character initiates an unquoted comment, pipe, or compound operator."""
    return char in ("#", "|", ";") or (char == "&" and next_char == "&")


def cut_trailing_pipeline(line: str) -> str:
    """Strip comments, pipes, and compound shell operators while respecting quotes."""
    in_single = False
    in_double = False
    for i, char in enumerate(line):
        if char == "'" and not in_double:
            in_single = not in_single
            continue
        if char == '"' and not in_single:
            in_double = not in_double
            continue
        if in_single or in_double:
            continue
        next_char = line[i + 1] if i + 1 < len(line) else None
        if _is_unquoted_pipeline_cut(char, next_char):
            return line[:i].strip()
    return line.strip()


def _mask_angle_placeholders(text: str) -> tuple[str, dict[str, str]]:
    """Replace unquoted `<...>` placeholders containing whitespace so splitting keeps them whole."""
    if "<" not in text or ">" not in text:
        return text, {}
    replacements: dict[str, str] = {}

    def _replace(match: re.Match[str]) -> str:
        span = match.group(1)
        if not span or not any(ch.isspace() for ch in span):
            return match.group(0)
        idx = len(replacements)
        marker = f"__DEVOPS_ANGLE_PH_{idx}__"
        while marker in text or marker in replacements:
            idx += 1
            marker = f"__DEVOPS_ANGLE_PH_{idx}__"
        replacements[marker] = span
        return marker

    return _QUOTE_OR_ANGLE_RE.sub(_replace, text), replacements


def _restore_angle_placeholders(parts: Sequence[str], replacements: dict[str, str]) -> list[str]:
    """Restore masked `<...>` placeholders in split shell tokens."""
    if not replacements:
        return list(parts)
    restored: list[str] = []
    for part in parts:
        for marker, original in replacements.items():
            if marker in part:
                part = part.replace(marker, original)
        restored.append(part)
    return restored


def _tokenize_command(raw_args: str) -> tuple[ArgvToken, ...]:
    """Tokenize arguments and map placeholders to ArgvPlaceholder."""
    cleaned = cut_trailing_pipeline(raw_args)
    if not cleaned:
        return ()
    masked, replacements = _mask_angle_placeholders(cleaned)
    try:
        parts = shlex.split(masked, comments=True)
    except ValueError:
        parts = masked.split()
    return tuple(_argv_token(part) for part in _restore_angle_placeholders(parts, replacements))


def _argv_token(part: str) -> ArgvToken:
    """The token a document's word stands for.

    An option written inside a synopsis optional group (`[-v`, `[--json]`) is that option, so
    the check validates it.
    """
    option = part.removeprefix("[").removesuffix("]")
    if option.startswith("-"):
        return option
    return ArgvPlaceholder(expression=part) if is_placeholder(part) else part


def _extract_fenced_references(lines: Sequence[str], path: str) -> list[DevopsArgvReference]:
    """Extract devops command lines from fenced code blocks."""
    references: list[DevopsArgvReference] = []
    in_fence = False
    fence_marker: str | None = None
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith(_FENCE_PREFIXES):
            marker = stripped[:3]
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = None
            i += 1
            continue

        if in_fence:
            match = _PREFIX_RE.match(stripped)
            if match:
                start_line = i + 1
                cmd_chunks = [match.group(1) or ""]
                while cmd_chunks[-1].endswith("\\") and i + 1 < len(lines):
                    cmd_chunks[-1] = cmd_chunks[-1][:-1].strip()
                    i += 1
                    cmd_chunks.append(lines[i].strip())
                tokens = _tokenize_command(" ".join(cmd_chunks))
                references.append(
                    DevopsArgvReference(
                        path=path,
                        line=start_line,
                        owner=_MARKDOWN_OWNER,
                        tokens=tokens,
                    )
                )
        i += 1
    return references


def _extract_inline_references(lines: Sequence[str], path: str) -> list[DevopsArgvReference]:
    """Extract devops command lines from inline code spans outside code fences."""
    references: list[DevopsArgvReference] = []
    in_fence = False
    fence_marker: str | None = None
    for line_idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(_FENCE_PREFIXES):
            marker = stripped[:3]
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = None
            continue

        if in_fence:
            continue

        for match_span in _INLINE_CODE_RE.finditer(line):
            span_text = match_span.group(1).strip()
            match = _PREFIX_RE.match(span_text)
            if match:
                tokens = _tokenize_command(match.group(1) or "")
                references.append(
                    DevopsArgvReference(
                        path=path,
                        line=line_idx + 1,
                        owner=_MARKDOWN_OWNER,
                        tokens=tokens,
                    )
                )
    return references


def collect_markdown_argv_references(content: str, path: str) -> list[DevopsArgvReference]:
    """Collect devops command invocations from fenced blocks and inline spans."""
    lines = content.splitlines()
    fenced = _extract_fenced_references(lines, path)
    inline = _extract_inline_references(lines, path)
    return sorted([*fenced, *inline], key=lambda ref: ref.line)


def collect_spec_scenario_references(content: str, path: str) -> list[DevopsArgvReference]:
    """Collect the `devops` commands of the step lines of the scenarios of one spec (#9189).

    A step line is a proof that a person runs, so its commands must resolve. A requirement line
    that names a command, and a command that a scenario gives as a wrong input on purpose and
    marks with `*(example)*` after its code span, are no proof. Line numbers stay those of the
    spec.
    """
    kept = [
        _EXAMPLE_SPAN_RE.sub(" ", line) if _SPEC_STEP_RE.match(line) else ""
        for line in content.splitlines()
    ]
    return collect_markdown_argv_references("\n".join(kept), path)


def is_pattern_entry(entry: str) -> bool:
    """Whether an inventory entry is a glob pattern, not the path of one document: it holds a
    character `glob` treats as a wildcard (`*`, `?`, `[`)."""
    return glob.escape(entry) != entry


def collect_documented_argv_references(
    root_dir: Path | None = None,
) -> list[DevopsArgvReference]:
    """Collect devops command invocations across every hand-written and prompt document, and the
    step lines of the scenarios of `openspec/specs` (#9189)."""
    resolved_root = find_repo_root(root_dir)
    documents = {
        path
        for name in CONST_DOCS_NAME_CHECKED_CLASSES
        for path in documents_of_class(resolved_root, name)
    }
    references = [
        reference
        for path in documents
        for reference in collect_markdown_argv_references(
            path.read_text(encoding="utf-8"), path.relative_to(resolved_root).as_posix()
        )
    ]
    specs = [
        reference
        for path in sorted(resolved_root.glob(_SPEC_GLOB))
        for reference in collect_spec_scenario_references(
            path.read_text(encoding="utf-8"), path.relative_to(resolved_root).as_posix()
        )
    ]
    return sorted([*references, *specs], key=lambda ref: (ref.path, ref.line))


def check_documented_argv(root_dir: Path | None = None) -> list[str]:
    """Describe every documented command line that fails CLI resolution."""
    resolved_root = find_repo_root(root_dir)
    return describe_unresolved_references(collect_documented_argv_references(resolved_root))
